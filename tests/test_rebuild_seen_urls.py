"""rebuild_seen_urls.py: the same rows in less space, or no change at all.

`url TEXT PRIMARY KEY` on an ordinary table stores every URL twice, once in the
table and once in the key's autoindex. That took the cache file past backup_check's
90 MiB alarm on 2026-12-29 (todo#4437). The rebuild must be provably lossless,
because a cache that silently lost rows makes the next run re-pay the LLM for
every story it already read.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

import rebuild_seen_urls as rb
from pipeline import schema

LEGACY = """CREATE TABLE seen_urls (
    url         TEXT PRIMARY KEY,
    first_seen  TEXT NOT NULL,
    collector   TEXT NOT NULL,
    outcome     TEXT NOT NULL
)"""


def make_cache(tmp_path: Path, rows: int = 3000) -> tuple[Path, Path]:
    db = tmp_path / "t.db"
    cache = schema.cache_path_for(db)
    conn = sqlite3.connect(cache)
    conn.execute(LEGACY)
    conn.executemany("INSERT INTO seen_urls VALUES (?,?,?,?)", [
        (f"https://example.com/story/{i:06d}-é-{'x' * 40}", f"2026-07-{1 + i % 28:02d}T05:10:15+00:00",
         "google_news", ("stored", "rejected", "duplicate")[i % 3]) for i in range(rows)])
    conn.execute("CREATE TABLE source_links (source_url TEXT PRIMARY KEY, state TEXT)")
    conn.execute("INSERT INTO source_links VALUES ('https://a.example/x', 'live')")
    conn.commit()
    conn.close()
    return db, cache


def dump(path: Path):
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return c.execute("SELECT url, first_seen, collector, outcome FROM seen_urls ORDER BY url").fetchall()
    finally:
        c.close()


def test_the_rebuild_keeps_every_row_and_value_and_shrinks_the_file(tmp_path):
    _, cache = make_cache(tmp_path)
    before_rows, before_size = dump(cache), cache.stat().st_size

    result = rb.rebuild(cache)

    assert result["changed"] is True
    assert dump(cache) == before_rows
    assert cache.stat().st_size < before_size
    conn = sqlite3.connect(cache)
    assert rb.is_without_rowid(conn)
    assert conn.execute("SELECT COUNT(*) FROM source_links").fetchone()[0] == 1  # other tables untouched
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_a_second_run_is_a_no_op(tmp_path):
    _, cache = make_cache(tmp_path)
    rb.rebuild(cache)
    size = cache.stat().st_size
    assert rb.rebuild(cache)["changed"] is False
    assert cache.stat().st_size == size


def test_lookups_and_insert_or_ignore_behave_as_before(tmp_path):
    _, cache = make_cache(tmp_path, rows=50)
    rb.rebuild(cache)
    conn = sqlite3.connect(cache)
    url = "https://example.com/story/000007-é-" + "x" * 40
    conn.execute("INSERT OR IGNORE INTO seen_urls VALUES (?,?,?,?)", (url, "2099-01-01T00:00:00+00:00", "x", "stored"))
    assert conn.execute("SELECT first_seen FROM seen_urls WHERE url=?", (url,)).fetchone()[0].startswith("2026-07")
    assert conn.execute("SELECT COUNT(*) FROM seen_urls").fetchone()[0] == 50


def test_a_changed_row_count_refuses_and_leaves_the_original_untouched(tmp_path, monkeypatch):
    _, cache = make_cache(tmp_path)
    original = cache.read_bytes()
    real = rb.table_counts
    calls = {"n": 0}

    def one_row_short_on_the_rebuilt_copy(conn):
        calls["n"] += 1
        counts = real(conn)
        if calls["n"] == 2:  # the rebuilt copy
            counts[rb.TABLE] -= 1
        return counts

    monkeypatch.setattr(rb, "table_counts", one_row_short_on_the_rebuilt_copy)
    with pytest.raises(rb.RebuildFailed, match="row counts changed"):
        rb.rebuild(cache)
    assert cache.read_bytes() == original
    assert not list(cache.parent.glob("seen-urls-rebuild-*"))


def test_changed_content_with_the_same_count_is_caught(tmp_path, monkeypatch):
    """A count can match while a value changed. The content digest is what notices."""
    _, cache = make_cache(tmp_path)
    original = cache.read_bytes()
    real_copy = rb.shutil.copyfile

    def corrupt_the_copy(src, dst):
        real_copy(src, dst)
        c = sqlite3.connect(dst)
        c.execute("UPDATE seen_urls SET outcome='stored' WHERE outcome='rejected' AND url=(SELECT MIN(url) FROM seen_urls WHERE outcome='rejected')")
        c.commit()
        c.close()

    monkeypatch.setattr(rb.shutil, "copyfile", corrupt_the_copy)
    with pytest.raises(rb.RebuildFailed, match="CONTENT differs"):
        rb.rebuild(cache)
    assert cache.read_bytes() == original


def test_fresh_databases_are_created_without_rowid(tmp_path):
    conn = schema.connect(tmp_path / "fresh.db")
    sql = conn.execute("SELECT sql FROM cache.sqlite_master WHERE name='seen_urls'").fetchone()[0]
    assert "WITHOUT ROWID" in sql.upper()
    conn.close()


def test_the_workflow_is_registered_with_the_drainer_and_holds_the_writer_lock():
    import yaml
    root = Path(__file__).resolve().parent.parent / ".github" / "workflows"
    wf = yaml.safe_load((root / "rebuild-seen-urls.yml").read_text())
    assert wf["concurrency"]["group"] == "talent-collect"
    assert "schedule" not in (wf.get("on") or wf.get(True))
    drainer = yaml.safe_load((root / "drain-writers.yml").read_text())
    assert "rebuild-seen-urls" in (drainer.get("on") or drainer.get(True))["workflow_run"]["workflows"]
    steps = "\n".join(s.get("run", "") for s in wf["jobs"]["rebuild"]["steps"])
    assert "ROLLBACK BASE" in steps and "git add data/talent_intel_cache.db" in steps
    assert "merge_db" not in steps.replace("never merge_db.py", "")


def test_a_rebuild_that_saves_nothing_is_refused_and_changes_nothing(tmp_path, monkeypatch):
    """The point is bytes. A file that did not get smaller is not worth a commit of 57 MiB."""
    _, cache = make_cache(tmp_path)
    original = cache.read_bytes()
    monkeypatch.setattr(rb, "_size", lambda path: len(original))  # the rebuilt copy reports no saving
    with pytest.raises(rb.RebuildFailed, match="did not get smaller"):
        rb.rebuild(cache)
    assert cache.read_bytes() == original
