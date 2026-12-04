#!/usr/bin/env python3
"""Validate a local sitemap snapshot and print tracker URLs by page type."""

from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from robots_sitemaps import EXISTING_SITEMAP, sitemap_urls

NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
INDEX = urlsplit(EXISTING_SITEMAP)
BLOG = INDEX.path.rsplit("/", 1)[0]
TRACKER = f"{BLOG}/talent-intelligence-tracker"
TRACKER_SITEMAPS = {
    f"{TRACKER}/{name}-sitemap.xml" for name in ("company", "places", "roles", "tracker-pages")
}
SECTIONS = frozenset({
    "places", "roles", "methodology", "sources", "press", "recall", "corrections", "update-log",
})
PAGE_SITEMAP = re.compile(rf"{re.escape(BLOG)}/page-sitemap\d*\.xml")
LASTMOD = re.compile(r"\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2}))?")


def sitemap_locations(file: Path, root_tag: str, entry_tag: str) -> list[str]:
    root = ET.parse(file).getroot()
    if root.tag != NS + root_tag:
        raise ValueError(f"{file.name} must be a namespaced {root_tag}")
    urls = []
    for entry in root:
        locs = entry.findall(NS + "loc")
        if entry.tag != NS + entry_tag or len(locs) != 1 or not locs[0].text:
            raise ValueError(f"{file.name} has an invalid {entry_tag} entry")
        url = locs[0].text.strip()
        parts = urlsplit(url)
        if (parts.scheme, parts.netloc) != (INDEX.scheme, INDEX.netloc):
            raise ValueError(f"{file.name} contains a URL outside the same site: {url}")
        if (not parts.path.startswith(f"{BLOG}/") or parts.fragment or parts.query
                or any(c.isspace() for c in url)):
            raise ValueError(f"{file.name} contains an invalid canonical URL: {url}")
        mods = entry.findall(NS + "lastmod")
        if len(mods) > 1:
            raise ValueError(f"{file.name} contains duplicate lastmod values for {url}")
        for mod in mods:
            value = (mod.text or "").strip()
            try:
                if not LASTMOD.fullmatch(value):
                    raise ValueError
                timestamp = datetime.fromisoformat(value)
                if timestamp.tzinfo:
                    timestamp = timestamp.astimezone(timezone.utc)
                if timestamp.date() > datetime.now(timezone.utc).date():
                    raise ValueError
            except ValueError as exc:
                raise ValueError(f"{file.name} contains invalid lastmod {value!r} for {url}") from exc
        urls.append(url)
    if len(set(urls)) != len(urls):
        raise ValueError(f"{file.name} contains duplicate URLs")
    return urls


def tracker_page_type(path: str) -> str | None:
    if path == TRACKER + "/":
        return "hub"
    if path == TRACKER:
        raise ValueError(f"noncanonical tracker hub URL in sitemap: {path}")
    if not path.startswith(TRACKER + "/"):
        return None
    parts = path.removeprefix(TRACKER + "/").split("/")
    if parts[-1] == "" and all(parts[:-1]):
        if len(parts) == 2 and parts[0] in SECTIONS:
            return parts[0]
        if len(parts) == 3 and parts[0] in {"company", "country", "city", "industry", "role"}:
            return parts[0]
        if len(parts) == 4 and parts[0] == "role":
            return "role-city"
        if len(parts) == 3 and parts[0] == "funded-this-week" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[1]):
            return "funded-week"
    raise ValueError(f"unrecognised or noncanonical tracker URL in sitemap: {path}")


def inventory(directory: Path) -> list[tuple[str, str]]:
    robots = (directory / "robots.txt").read_text(encoding="utf-8")
    if EXISTING_SITEMAP not in sitemap_urls(robots):
        raise ValueError(f"robots.txt does not advertise {EXISTING_SITEMAP}")

    index = directory / Path(INDEX.path).name
    paths = {urlsplit(url).path for url in sitemap_locations(index, "sitemapindex", "sitemap")}
    missing = TRACKER_SITEMAPS - paths
    if missing:
        raise ValueError(f"{index.name} is missing: {', '.join(sorted(missing))}")
    page_maps = {path for path in paths if PAGE_SITEMAP.fullmatch(path)}
    if not page_maps:
        raise ValueError(f"{index.name} is missing the WordPress page sitemap")

    rows = {}
    for path in sorted(TRACKER_SITEMAPS | page_maps):
        for url in sitemap_locations(directory / Path(path).name, "urlset", "url"):
            page_type = tracker_page_type(urlsplit(url).path)
            if page_type is None:
                continue
            if url in rows:
                raise ValueError(f"{url} occurs in multiple sitemaps")
            rows[url] = page_type
    missing_types = (SECTIONS | {"hub"}) - set(rows.values())
    if missing_types:
        raise ValueError(f"the sitemap inventory is missing: {', '.join(sorted(missing_types))}")
    return sorted((page_type, url) for url, page_type in rows.items())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory containing robots.txt and sitemap XML files")
    args = parser.parse_args()
    try:
        rows = inventory(args.directory)
    except (OSError, ValueError, ET.ParseError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print("page_type\turl")
    for page_type, url in rows:
        print(f"{page_type}\t{url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
