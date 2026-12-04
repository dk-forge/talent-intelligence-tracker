"""Offline checks for the sitemap index, robots discovery, and URL inventory."""
import subprocess
from pathlib import Path

import pytest

from robots_sitemaps import EXISTING_SITEMAP, NEW_SITEMAPS

ROOT = Path(__file__).resolve().parents[1]
BLOG = EXISTING_SITEMAP.rsplit("/", 1)[0]
TRACKER = f"{BLOG}/talent-intelligence-tracker"
NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
SCRIPT = ROOT / "sitemap_inventory.py"


@pytest.fixture
def snapshot(tmp_path):
    def xml(filename, root, entry, urls):
        body = "".join(f"<{entry}><loc>{url}</loc></{entry}>" for url in urls)
        (tmp_path / filename).write_text(f'<{root} xmlns="{NS}">{body}</{root}>')

    maps = {
        "page-sitemap.xml": [f"{TRACKER}/", f"{BLOG}/contact/"],
        "company-sitemap.xml": [f"{TRACKER}/company/acme/"],
        "places-sitemap.xml": [f"{TRACKER}/{path}/" for path in
                               ["places", "city/london", "country/uk", "industry/software", "methodology"]],
        "roles-sitemap.xml": [f"{TRACKER}/{path}/" for path in
                              ["roles", "role/engineering", "role/engineering/london"]],
        "tracker-pages-sitemap.xml": [f"{TRACKER}/{path}/" for path in
                                      ["press", "sources", "recall", "corrections", "update-log",
                                       "funded-this-week/2026-07-06"]],
    }
    xml("sitemap_index.xml", "sitemapindex", "sitemap", [
        f"{BLOG if name.startswith('page-') else TRACKER}/{name}" for name in maps
    ])
    for name, urls in maps.items():
        xml(name, "urlset", "url", urls)
    (tmp_path / "robots.txt").write_text(
        f"User-agent: *\nSitemap: {EXISTING_SITEMAP}\n"
        + "".join(f"Sitemap: {loc}\n" for loc in NEW_SITEMAPS)
    )
    return tmp_path


def run_inventory(snapshot):
    return subprocess.run(
        ["python3", str(SCRIPT), str(snapshot)], text=True, capture_output=True,
    )


def test_lists_indexed_sitemap_entries_by_page_type(snapshot):
    result = run_inventory(snapshot)
    assert result.returncode == 0, result.stderr
    rows = dict(line.split("\t")[::-1] for line in result.stdout.splitlines()[1:])
    assert len(rows) == 16
    assert rows[f"{TRACKER}/"] == "hub"
    assert rows[f"{TRACKER}/role/engineering/london/"] == "role-city"
    assert rows[f"{TRACKER}/funded-this-week/2026-07-06/"] == "funded-week"


@pytest.mark.parametrize(("filename", "old", "new", "error"), [
    ("robots.txt", EXISTING_SITEMAP, f"{BLOG}/another.xml", "robots.txt"),
    ("sitemap_index.xml", "roles-sitemap.xml", "missing-sitemap.xml", "roles-sitemap.xml"),
    ("sitemap_index.xml", f"{BLOG}/page-sitemap.xml", "https://example.test/page-sitemap.xml", "same site"),
    ("sitemap_index.xml", "sitemapindex", "urlset", "sitemapindex"),
    ("roles-sitemap.xml", "urlset", "sitemapindex", "urlset"),
    ("company-sitemap.xml", "</loc>", "</loc><lastmod>2026-02-30</lastmod>", "lastmod"),
    ("page-sitemap.xml", f"{TRACKER}/</loc>", f"{TRACKER}/embed/</loc>", "embed"),
    ("tracker-pages-sitemap.xml", f"<url><loc>{TRACKER}/press/</loc></url>", "", "press"),
])
def test_bad_snapshot_fails_without_emitting_an_inventory(snapshot, filename, old, new, error):
    path = snapshot / filename
    path.write_text(path.read_text().replace(old, new))
    result = run_inventory(snapshot)
    assert result.returncode == 1
    assert error in result.stderr
    assert result.stdout == ""
