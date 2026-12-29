#!/usr/bin/env python3
"""Rebuild `seen_urls` as a WITHOUT ROWID table, in place, losslessly. Once.

    python3 rebuild_seen_urls.py --check     # report the plan, write nothing
    python3 rebuild_seen_urls.py --apply     # rebuild, verify, then replace the file

WHY. `backup_check.py` reds at 90 MiB so a full file arrives as an email rather
than as a push error (GitHub refuses any file over 100 MiB). On 2026-12-29 the
cache file reached 90.1 MiB, growing about 1.2 MB a day. `seen_urls` is 67 of
those MiB, and `url TEXT PRIMARY KEY` on an ordinary table stores every URL
TWICE: once in the table and once in the 30 MiB autoindex SQLite builds for the
key. A WITHOUT ROWID table keeps the row in the key's own b-tree, once.

WHAT CHANGES AND WHAT DOES NOT. Same columns, same key, same rows, same
`INSERT OR IGNORE` and lookup behaviour. Only the storage layout changes. Nothing
reads `rowid` on this table (checked: no non-test code names it). Measured on a
copy of the committed blob: 229,743 rows, 90.1 MiB -> 57.3 MiB.

HOW IT STAYS SAFE. It never edits the real file. It copies the file, rebuilds in
the copy, and only replaces the original when ALL of these hold:
  * the new table has the same row count,
  * the CONTENT is identical (an ordered sha256 over every column of every row,
    taken before and after, plus an EXCEPT in both directions), because a count
    can match while a value changed,
  * every other table's row count is unchanged,
  * `PRAGMA integrity_check` is ok on the rebuilt file,
  * the file actually got smaller.
Any failure exits non-zero and leaves the original untouched. Running it again
on an already rebuilt file is a no-op that says so.

NOT A PERMANENT FIX. `seen_urls` still grows. It buys about 26 days at today's
rate. The durable answer is a dated frozen shard of old `seen_urls` rows, which
needs the lookup to read an attached shard; see docs/RECOVERY.md.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

from pipeline import schema

TABLE = "seen_urls"


class RebuildFailed(RuntimeError):
    """The rebuilt file is not provably the same data; nothing was replaced."""


def _size(path: Path) -> int:
    return os.path.getsize(path)


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def is_without_rowid(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
                       (TABLE,)).fetchone()
    return bool(row and re.search(r"WITHOUT\s+ROWID\s*;?\s*$", row[0] or "", re.I))


def table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    names = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    return {n: conn.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0] for n in names}


def digest(conn: sqlite3.Connection, table: str = TABLE) -> str:
    """sha256 over every column of every row in key order. Order-independent of
    storage layout, so a rowid table and a WITHOUT ROWID table agree."""
    cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
    key = [r[1] for r in sorted((r for r in conn.execute(f'PRAGMA table_info("{table}")') if r[5]),
                                key=lambda r: r[5])] or cols[:1]
    order = ", ".join(f'"{k}"' for k in key)
    h = hashlib.sha256()
    for row in conn.execute(f'SELECT {", ".join(chr(34) + c + chr(34) for c in cols)} '
                            f'FROM "{table}" ORDER BY {order}'):
        h.update(repr(row).encode("utf-8", "surrogatepass"))
        h.update(b"\n")
    return h.hexdigest()


def inspect(cache: Path) -> dict:
    conn = _ro(cache)
    try:
        return {"bytes": cache.stat().st_size, "rows": conn.execute(
                    f'SELECT COUNT(*) FROM "{TABLE}"').fetchone()[0],
                "done": is_without_rowid(conn)}
    finally:
        conn.close()


def rebuild(cache: Path) -> dict:
    """Rebuild a COPY, verify it, and replace `cache` only if every check holds."""
    before = _size(cache)
    src = _ro(cache)
    try:
        if is_without_rowid(src):
            return {"changed": False, "before": before, "after": before}
        counts_before = table_counts(src)
        digest_before = digest(src)
        legacy_sql = src.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
                                 (TABLE,)).fetchone()[0]
    finally:
        src.close()

    tmpdir = tempfile.mkdtemp(prefix="seen-urls-rebuild-", dir=str(cache.parent))
    work = Path(tmpdir) / cache.name
    try:
        shutil.copyfile(cache, work)
        conn = sqlite3.connect(work)
        try:
            # The stored CREATE, verbatim, plus the one clause that changes. Never the
            # current CACHE_TABLES text: a shape that differs would be coerced silently.
            new_sql = re.sub(r"CREATE\s+TABLE\s+\"?%s\"?" % TABLE, f"CREATE TABLE {TABLE}_new",
                             legacy_sql, count=1, flags=re.I).rstrip().rstrip(";") + " WITHOUT ROWID"
            if f"{TABLE}_new" not in new_sql:
                raise RebuildFailed("could not derive the new CREATE from the stored one")
            conn.execute(new_sql)
            conn.execute(f'INSERT INTO "{TABLE}_new" SELECT * FROM "{TABLE}"')  # no OR IGNORE
            for a, b in ((TABLE, f"{TABLE}_new"), (f"{TABLE}_new", TABLE)):
                missing = conn.execute(f'SELECT COUNT(*) FROM (SELECT * FROM "{a}" '
                                       f'EXCEPT SELECT * FROM "{b}")').fetchone()[0]
                if missing:
                    raise RebuildFailed(f"{missing} row(s) differ between {a} and {b}")
            conn.execute(f'DROP TABLE "{TABLE}"')
            conn.execute(f'ALTER TABLE "{TABLE}_new" RENAME TO "{TABLE}"')
            conn.commit()
        finally:
            conn.close()
        vac = sqlite3.connect(work)  # VACUUM is what returns the bytes
        try:
            vac.execute("VACUUM")
        finally:
            vac.close()

        chk = _ro(work)
        try:
            integrity = chk.execute("PRAGMA integrity_check").fetchone()[0]
            counts_after = table_counts(chk)
            digest_after = digest(chk)
            done = is_without_rowid(chk)
        finally:
            chk.close()
        if integrity != "ok":
            raise RebuildFailed(f"integrity_check: {integrity}")
        if not done:
            raise RebuildFailed("the rebuilt table is not WITHOUT ROWID")
        if counts_after != counts_before:
            raise RebuildFailed(f"table row counts changed: {counts_before} -> {counts_after}")
        if digest_after != digest_before:
            raise RebuildFailed("row CONTENT differs after the rebuild (counts matched)")
        after = _size(work)
        if after >= before:
            raise RebuildFailed(f"the file did not get smaller ({before} -> {after} bytes)")
        os.replace(work, cache)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return {"changed": True, "before": before, "after": after, "rows": counts_before[TABLE],
            "digest": digest_before}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", type=Path, default=schema.DB_PATH,
                    help="the product file; the cache file next to it is rebuilt")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    cache = schema.cache_path_for(args.db)
    if not cache.exists():
        print(f"no cache file at {cache}")
        return 2
    state = inspect(cache)
    print(f"{cache.name}: {state['bytes'] / 1048576:.1f} MiB, {TABLE} {state['rows']:,} row(s), "
          f"{'already WITHOUT ROWID' if state['done'] else 'ordinary table (key stored twice)'}")
    if state["done"]:
        print("nothing to do.")
        return 0
    if args.check:
        print("--check: nothing written. Re-run with --apply.")
        return 0
    try:
        result = rebuild(cache)
    except RebuildFailed as exc:
        print(f"REBUILD REFUSED, the original file is untouched: {exc}")
        return 2
    print(f"{cache.name}: {result['before'] / 1048576:.1f} MiB -> {result['after'] / 1048576:.1f} MiB; "
          f"{result['rows']:,} rows, content digest identical ({result['digest'][:16]}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
