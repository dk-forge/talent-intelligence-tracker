#!/usr/bin/env python3
"""Build a public hiring-page bundle from reviewed, non-personal weekly editions."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from html import escape
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

LAUNCH_LIMIT = 40
FRESH_FOR = timedelta(days=7)
HTML_ROBOTS = '<meta name="robots" content="index, follow">'
METHOD = (
    "Counts use employer postings open in the supplied edition snapshot, deduplicated by posting URL. "
    "Counts use cited rows. New roles were first seen in the seven calendar days through the snapshot date, in UTC. "
    "Hiring signals link to the original announcement or filing."
)
CSS = """
:root{color:#26352d;background:#f1f5f1;font:16px/1.55 system-ui,sans-serif}
*{box-sizing:border-box}body{margin:0}header,main{max-width:950px;margin:auto;padding:1rem clamp(1rem,4vw,2rem)}
header{background:#1d4433;color:white;font-weight:650}header a{color:inherit}
main{background:white;padding-bottom:2rem}a{color:#205d3b;overflow-wrap:anywhere}
h1,h2,h3{color:#1d4433;line-height:1.2;text-wrap:balance}h1{font-size:clamp(1.7rem,5vw,2.4rem)}
p,li{text-wrap:pretty;overflow-wrap:anywhere}.meta{color:#435a4e;display:flex;flex-wrap:wrap;gap:.25rem .85rem}
blockquote{margin:1rem 0;padding:1rem;background:#e7f0e9;border-inline-start:5px solid #2e7d50;border-radius:.35rem}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1.25rem}
ul{padding-inline-start:1.25rem}li+li{margin-block-start:.45rem}summary{cursor:pointer;color:#205d3b}
@media(max-width:700px){.grid{grid-template-columns:minmax(0,1fr);gap:0}}
"""
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
PAGE_PATH = re.compile(
    r"(?:places/[a-z0-9-]+/[a-z0-9-]+/(?:\d{4}-\d{2}-\d{2}/)?|"
    r"employers/[a-z0-9-]+/|editions/[a-z0-9-]+/\d{4}-\d{2}-\d{2}/)\Z"
)


def slug(value):
    if not isinstance(value, str) or not SLUG.fullmatch(value):
        raise ValueError(f"Invalid edition slug: {value!r}")
    return value


def line(value):
    if not isinstance(value, str) or not value.strip() or any(ord(char) < 32 for char in value):
        raise ValueError("Edition text must be a non-empty single line")
    return value.strip()


def day(value):
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError(f"Expected a calendar date: {value!r}")
    return result


def timestamp(value):
    result = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    return result.replace(tzinfo=timezone.utc)


def source_url(value):
    if not isinstance(value, str) or re.search(r'[\s<>"\\\x00-\x1f]', value):
        return False
    try:
        parts = urlsplit(value)
        return parts.scheme == "https" and bool(parts.hostname) and parts.username is None and not parts.fragment
    except ValueError:
        return False


def expansion_allowed(launch, base_url, today):
    """Use Search Console URL Inspection outcomes for the original cohort."""
    report = launch.get("inspection")
    cohort = set(launch["cohort"])
    if not report or not cohort:
        return False
    started, checked = day(launch["started_on"]), day(report["checked_on"])
    if not started + timedelta(days=14) <= checked <= today:
        return False
    inspected = report["urls"]
    indexed = 0
    for path in cohort:
        url = base_url + path
        result = inspected.get(url, {})
        indexed += result.get("verdict") == "PASS" and result.get("googleCanonical") == url
    return indexed * 10 >= len(cohort) * 7


def distinct(rows):
    by_url = {}
    for row in rows:
        by_url.setdefault(row["url"], row)
    return list(by_url.values())


def new_roles(roles, as_of):
    since = as_of.date() - timedelta(days=7)
    return [role for role in roles if since < day(role["first_seen"]) <= as_of.date()]


def place_volume(roles, as_of):
    return (len(roles) >= 500 and len(new_roles(roles, as_of)) >= 40
            and len({role["employer"] for role in roles}) >= 15)


def load_snapshot(raw):
    as_of = timestamp(raw["as_of"])
    edition = day(raw["edition"])
    if edition < as_of.date():
        raise ValueError("Edition date precedes the snapshot")
    path = f'places/{slug(raw["place"])}/{slug(raw["industry"])}/'
    roles = []
    signals = []
    for key, output, text_field, date_field in (
        ("roles", roles, "title", "first_seen"), ("signals", signals, "text", "date")
    ):
        for row in raw[key]:
            if day(row[date_field]) > as_of.date():
                raise ValueError("Entry date is later than the snapshot")
            output.append({
                text_field: line(row[text_field]), date_field: row[date_field],
                "employer": slug(row["employer"]), "employer_name": line(row["employer_name"]),
                "url": row.get("url"),
            })
    return {
        "path": path, "archive": f"{path}{edition}/", "edition": edition,
        "as_of": as_of, "place": raw["place"], "place_name": line(raw["place_name"]),
        "industry": line(raw["industry_name"]), "roles": roles, "signals": signals,
    }


def content_sentences(texts, places):
    """Measure reader-facing detail with geography and punctuation normalized."""
    sentences = set()
    for entry in texts:
        text = entry.casefold()
        for place in sorted(places, key=len, reverse=True):
            text = re.sub(r"(?<!\w)" + re.escape(place.casefold()) + r"(?!\w)", "", text)
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            normalized = " ".join(re.findall(r"[^\W_]+", sentence))
            if normalized:
                sentences.add(normalized)
    return sentences


def quality_reasons(page, today, siblings):
    reasons = []
    if not page["volume"]:
        reasons.append("place_volume")
    if not timedelta() <= today - page["as_of"] < FRESH_FOR or page["edition"] > today.date():
        reasons.append("freshness")
    if not page["sourced"]:
        reasons.append("sources")
    words = {word for sentence in page["sentences"] for word in sentence.split() if word.isalpha()}
    if page["entries"] < 3 or len(words) < 25 or len(set(page["figures"])) < 2:
        reasons.append("thin")
    own = page["sentences"]
    for sibling in siblings:
        if page["family"] != sibling["family"]:
            continue
        other = sibling["sentences"]
        smaller = min(len(own), len(other))
        if smaller and len(own & other) * 5 >= smaller * 3:
            reasons.append("shared_sentences")
            break
    return reasons


def make_page(path, title, rows, *, kind, as_of, edition, volume, scope, related=()):
    raw_roles, raw_signals = rows
    roles = distinct([row for row in raw_roles if source_url(row["url"])])
    signals = distinct([row for row in raw_signals if source_url(row["url"])])
    added = new_roles(roles, as_of)
    visible = sorted(roles, key=lambda row: row["first_seen"], reverse=True)[:10]
    visible_signals = sorted(signals, key=lambda row: row["date"], reverse=True)[:10]
    counts = len(roles), len(added), len({role["employer"] for role in roles}), len(signals)
    open_count, new_count, employer_count, _ = counts
    employer_label = "employer" if employer_count == 1 else "employers"
    breadth = "" if kind == "employer" else f", across {employer_count:,} {employer_label}"
    fact = (
        f"As of {as_of.date()}, the snapshot records {open_count:,} open roles {scope}{breadth}. "
        f"Of those roles, {new_count:,} were first seen in the seven days through that date."
    )
    if kind == "employer" and signals and not roles:
        fact = f'As of {as_of.date()}, the latest sourced hiring signal is dated {visible_signals[0]["date"]}. {visible_signals[0]["text"]}'
    return {
        "path": path, "title": title, "kind": kind, "family": "employer" if kind == "employer" else "market",
        "as_of": as_of, "edition": edition, "volume": volume,
        "sourced": bool(roles or signals) and all(source_url(row["url"]) for row in raw_roles + raw_signals),
        "rows": (visible, visible_signals), "source_rows": (roles, signals), "fact": fact,
        "figures": counts, "entries": len({row["url"] for row in visible + visible_signals}),
        "related": related,
    }


def candidates(snapshots, editions):
    markets, by_place, employers, index = defaultdict(list), defaultdict(list), defaultdict(list), {}
    for snapshot in snapshots:
        key = snapshot["path"], snapshot["edition"]
        if key in index:
            raise ValueError(f"Duplicate weekly edition: {snapshot['archive']}")
        index[key] = snapshot
        markets[snapshot["path"]].append(snapshot)
        by_place[snapshot["place"], snapshot["edition"]].append(snapshot)

    def has_volume(snapshot):
        observed = snapshot["as_of"]
        peers = by_place[snapshot["place"], snapshot["edition"]]
        roles = distinct([
            row for peer in peers if peer["as_of"].date() == observed.date()
            for row in peer["roles"] if source_url(row["url"])
        ])
        return place_volume(roles, observed)

    result, archived = [], []
    for path, snapshots in sorted(markets.items()):
        weeks = sorted(snapshots, key=lambda item: item["edition"], reverse=True)
        latest = weeks[0]
        title = f'Who is hiring in {latest["place_name"]} · {latest["industry"]}'
        related = [(week["archive"], f'Week of {week["edition"]}') for week in weeks]
        volume = has_volume(latest)
        result.append(make_page(path, title, (latest["roles"], latest["signals"]),
                                kind="living", as_of=latest["as_of"], edition=latest["edition"],
                                related=related, volume=volume, scope=f'in {latest["place_name"]} for {latest["industry"]}'))
        for week in weeks:
            week_title = f'{week["place_name"]} · {week["industry"]}, week of {week["edition"]}'
            archived.append(make_page(
                week["archive"], week_title, (week["roles"], week["signals"]), kind="archive",
                as_of=week["as_of"], edition=week["edition"], volume=has_volume(week),
                scope=f'in {week["place_name"]} for {week["industry"]}', related=[(path, "Latest edition")],
            ))
        groups = defaultdict(lambda: ([], []))
        for rows, bucket in ((latest["roles"], 0), (latest["signals"], 1)):
            for row in rows:
                groups[row["employer"]][bucket].append(row)
        for key, rows in groups.items():
            employers[key].append((latest, rows, volume))

    for key, groups in sorted(employers.items()):
        # Only combine markets observed on the latest capture date for this employer.
        capture = max(snapshot["as_of"].date() for snapshot, _, _ in groups)
        groups = [(snapshot, rows, volume) for snapshot, rows, volume in groups
                  if snapshot["as_of"].date() == capture]
        roles = [role for _, (rows, _), _ in groups for role in rows]
        signals = [signal for _, (_, rows), _ in groups for signal in rows]
        if len({row["url"] for row in roles if source_url(row["url"])}) < 10 and not any(
            source_url(row["url"]) for row in signals
        ):
            continue
        name = (roles or signals)[0]["employer_name"]
        result.append(make_page(
            f"employers/{key}/", f"Hiring at {name}", (roles, signals), kind="employer",
            as_of=min(snapshot["as_of"] for snapshot, _, _ in groups),
            edition=max(snapshot["edition"] for snapshot, _, _ in groups),
            volume=all(volume for _, _, volume in groups),
            scope=f"at {name}",
            related=[(snapshot["path"], f'{snapshot["place_name"]} · {snapshot["industry"]}')
                     for snapshot, _, _ in groups],
        ))

    for raw in editions:
        edition = day(raw["edition"])
        scopes = sorted(set(raw["markets"]))
        if len(scopes) < 2:
            raise ValueError("A combined edition needs at least two market snapshots")
        weeks = [index[path, edition] for path in scopes]
        if len({week["as_of"].date() for week in weeks}) != 1:
            raise ValueError("A combined edition requires snapshots captured on the same UTC day")
        archived.append(make_page(
            f'editions/{slug(raw["slug"])}/{edition}/', f'{line(raw["title"])}, week of {edition}',
            ([row for week in weeks for row in week["roles"]],
             [row for week in weeks for row in week["signals"]]),
            kind="archive", as_of=min(week["as_of"] for week in weeks), edition=edition,
            volume=all(has_volume(week) for week in weeks),
            scope=f'in the {line(raw["title"])} edition',
            related=[(week["path"], f'{week["place_name"]} · {week["industry"]}') for week in weeks],
        ))
    return result + sorted(archived, key=lambda page: page["edition"], reverse=True)


def md(value):
    return re.sub(r'([\\`*_{}\[\]<>#!|])', r"\\\1", value)


def markdown_url(url):
    return "<" + url + ">"


def render(page, base, available, reasons):
    title, fact = page["title"], page["fact"]
    path = page["path"]
    canonical = base + path
    twin = canonical.rstrip("/") + ".md"
    date_label = page["as_of"].date().isoformat()
    exact_time = page["as_of"].strftime("%Y-%m-%dT%H:%M:%SZ")
    displayed_roles, displayed_signals = page["rows"]
    roles, signals = page["source_rows"]
    related = [(base + target, label) for target, label in page["related"] if target in available]
    faq = [
        ("How are the role counts calculated?", METHOD),
        ("What does a hiring signal show?", "Each signal describes the dated source linked beside it."),
    ]

    def link(url, label):
        return f'<a href="{escape(url, quote=True)}">{escape(label)}</a>'

    def listing(items):
        return "<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>"

    def role_label(row):
        return f'{row["title"]} · {row["employer_name"]}'

    def signal_label(row):
        return f'{row["date"]} · {row["text"]}'

    citations = [(row["url"], role_label(row)) for row in roles]
    citations += [(row["url"], signal_label(row)) for row in signals]
    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "Dataset", "@id": canonical + "#dataset", "name": title, "url": canonical,
             "description": fact, "dateModified": exact_time, "measurementTechnique": METHOD,
             "creator": {"@type": "Organization", "name": "Ask The Recruiter"},
             "citation": list(dict.fromkeys(url for url, _ in citations)),
             "distribution": {"@type": "DataDownload", "contentUrl": twin, "encodingFormat": "text/markdown"}},
            {"@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": question,
                 "acceptedAnswer": {"@type": "Answer", "text": answer}}
                for question, answer in faq
            ]},
        ],
    }
    structured = json.dumps(schema, ensure_ascii=False).replace("<", "\\u003c")
    robots = HTML_ROBOTS.replace("index, follow", "noindex, follow") if reasons else HTML_ROBOTS
    archive_jump = '<a href="#related-editions">Weekly archive</a>' if related and page["kind"] == "living" else ""
    markup = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        robots, f"<title>{escape(title)}</title>",
        f'<link rel="canonical" href="{escape(canonical, quote=True)}">',
        f'<link rel="alternate" type="text/markdown" href="{escape(twin, quote=True)}">',
        f"<style>{CSS}</style>",
        f'<script type="application/ld+json">{structured}</script></head><body>',
        f'<header>{link(base.rsplit("hiring/", 1)[0], "Ask The Recruiter · Hiring signals")}</header>',
        f'<main><h1>{escape(title)}</h1><p class="meta"><span>Data checked <time datetime="{exact_time}">{date_label}</time></span>{archive_jump}</p>',
        f'<blockquote>{escape(fact)} <a href="#sources">Sources</a></blockquote>',
        '<div class="grid">',
    ]
    markdown = [f"# {md(title)}", f"Data checked {date_label}.", md(fact)]
    if displayed_roles:
        markup += ["<section><h2>Open roles</h2>", listing(
            [link(row["url"], role_label(row)) for row in displayed_roles]), "</section>"]
        markdown += ["## Open roles", "\n".join(
            f'- [{md(role_label(row))}]({markdown_url(row["url"])})' for row in displayed_roles)]
    if displayed_signals:
        markup += ["<section><h2>Dated hiring signals</h2>", listing(
            [link(row["url"], signal_label(row)) for row in displayed_signals]), "</section>"]
        markdown += ["## Dated hiring signals", "\n".join(
            f'- [{md(signal_label(row))}]({markdown_url(row["url"])})' for row in displayed_signals)]
    markup += ["</div>"]
    if page["kind"] != "employer":
        by_employer = defaultdict(list)
        for role in new_roles(roles, page["as_of"]):
            by_employer[role["employer"]].append(role)
        leaders = sorted(by_employer.items(), key=lambda item: (-len(item[1]), item[0]))[:3]
        if leaders:
            markup += ["<section><h2>Employers adding the most roles</h2>"]
            markdown += ["## Employers adding the most roles"]
            for employer, added in leaders:
                name = added[0]["employer_name"]
                employer_path = f"employers/{employer}/"
                employer_url = base + employer_path if employer_path in available else None
                label = f"{len(added):,} new roles"
                name_html = link(employer_url, name) if employer_url else escape(name)
                name_md = f"[{md(name)}]({markdown_url(employer_url)})" if employer_url else md(name)
                markup += [
                    f"<h3>{name_html}</h3><details><summary>{label}</summary>",
                    listing([link(row["url"], row["title"]) for row in added]), "</details>",
                ]
                markdown += [f"### {name_md} · {label}", "\n".join(
                    f'- [{md(row["title"])}]({markdown_url(row["url"])})' for row in added
                )]
            markup += ["</section>"]
    if related:
        heading = "Weekly archive" if page["kind"] == "living" else "Related editions"
        markup += [f"<nav id=\"related-editions\" aria-label=\"{heading}\"><h2>{heading}</h2>",
                   listing([link(url, label) for url, label in related]), "</nav>"]
        markdown += [f"## {heading}", "\n".join(f"- [{md(label)}]({markdown_url(url)})" for url, label in related)]
    markup += [
        f"<section><h2>Method</h2><p>{escape(METHOD)}</p></section>",
        '<section id="sources"><h2>Sources</h2>',
        f'<details><summary>Documents and employer postings</summary>{listing([link(url, label) for url, label in citations])}</details>'
        if citations else "<p>No source documents available for this edition.</p>",
        "</section><section><h2>Frequently asked questions</h2>",
    ]
    markup += [f"<h3>{escape(question)}</h3><p>{escape(answer)}</p>" for question, answer in faq]
    markup += [f'</section><p>{link(twin, "Read in Markdown")}</p></main></body></html>']
    markdown += ["## Method", METHOD, "## Sources",
                 "\n".join(f"- [{md(label)}]({markdown_url(url)})" for url, label in citations)
                 or "No source documents available for this edition.",
                 "## Frequently asked questions"]
    markdown += [f"### {md(question)}\n\n{md(answer)}" for question, answer in faq]
    markdown += [f"[Web edition]({markdown_url(canonical)})"]
    return {
        "kind": page["kind"], "title": title, "fact": fact, "as_of": exact_time, "reasons": reasons,
        "html": "\n".join(markup) + "\n", "markdown": "\n\n".join(markdown) + "\n",
    }


def build(feed, *, base_url, now):
    if not source_url(base_url) or urlsplit(base_url).query or not base_url.endswith("/talent-intelligence-tracker/hiring/"):
        raise ValueError("Base URL must be the HTTPS tracker hiring directory")
    launch = feed["launch"]
    cohort = launch["cohort"]
    if len(cohort) > LAUNCH_LIMIT or len(cohort) != len(set(cohort)):
        raise ValueError("The launch cohort must contain at most 40 distinct pages")
    started = day(launch["started_on"])
    if started > now.date():
        raise ValueError("The launch date is in the future")
    expansion = launch.get("expansion", [])
    if not all(PAGE_PATH.fullmatch(path) for path in cohort + expansion):
        raise ValueError("Invalid public page path in the launch plan")
    widened = expansion_allowed(launch, base_url, now.date())
    allowed = set(cohort + (expansion if widened else []))
    snapshots = [load_snapshot(raw) for raw in feed["markets"]]
    all_pages = candidates(snapshots, feed.get("editions", []))
    places = {snapshot["place_name"] for snapshot in snapshots}
    # Each subsequent week is archived behind its admitted living page. A
    # combined edition series can continue after one of its editions is admitted.
    archive_parents = {path.rsplit("/", 2)[0] + "/" for path in allowed if re.search(r"/\d{4}-\d{2}-\d{2}/$", path)}
    selected = {}
    for page in all_pages:
        path = page["path"]
        if page["kind"] == "archive" and page["edition"] > started:
            parent = path.rsplit("/", 2)[0] + "/"
            if parent in allowed or parent in archive_parents:
                allowed.add(path)
        if path not in allowed:
            continue
        if path in selected:
            raise ValueError(f"Duplicate public page: {path}")
        selected[path] = page

    accepted = []
    output = {}
    for path, page in selected.items():
        roles, signals = page["source_rows"]  # every row render() prints, not the visible ten
        page["sentences"] = content_sentences(
            [row["title"] for row in roles] + [row["text"] for row in signals], places
        )
        reasons = quality_reasons(page, now, accepted)
        if not reasons:
            accepted.append(page)
        output[path] = render(page, base_url, selected, reasons)
    return {"version": 1, "base_url": base_url, "pages": output, "expansion_allowed": widened}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--base-url", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="print counts per page type without writing anything")
    mode.add_argument("--output", type=Path, help="write the bundle atomically")
    args = parser.parse_args()
    bundle = build(json.loads(args.input.read_text()), base_url=args.base_url, now=datetime.now(timezone.utc))
    report = defaultdict(lambda: {"indexable": 0, "noindex": 0})
    for page in bundle["pages"].values():
        report[page["kind"]]["noindex" if page["reasons"] else "indexable"] += 1
    print(json.dumps({"pages": report, "expansion_allowed": bundle["expansion_allowed"]}, indent=2))
    if args.output is not None:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.output.parent, delete=False) as handle:
            pending = Path(handle.name)
            try:
                json.dump(bundle, handle, ensure_ascii=False)
                handle.close()
                # NamedTemporaryFile is 0600; keep the live file's mode (or a
                # world-readable default) so the PHP worker can still read it.
                mode = args.output.stat().st_mode & 0o777 if args.output.exists() else 0o644
                pending.chmod(mode)
                pending.replace(args.output)
            finally:
                pending.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
