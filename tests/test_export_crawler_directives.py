"""The export downloads ask search engines to stay out of results; the RSS
feed and Dataset discovery are left alone."""

import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent / "wordpress-plugin" / "talent-intelligence-tracker"
INC = PLUGIN / "includes"
HEADER = "header('X-Robots-Tag: noindex, nofollow', true);"


def _link(source: str, link_id: str) -> str:
    match = re.search(r'<a [^>]*id="%s"[^>]*>' % re.escape(link_id), source)
    assert match, link_id
    return match.group(0)


def test_four_download_links_are_nofollow():
    source = (INC / "shortcodes.php").read_text(encoding="utf-8")
    for name in ("csv", "json", "hubspot", "salesforce"):
        assert 'rel="nofollow"' in _link(source, "tit-export-" + name), name


def test_rss_link_is_not_nofollow():
    source = (INC / "shortcodes.php").read_text(encoding="utf-8")
    assert "nofollow" not in _link(source, "tit-export-rss")


def test_download_responses_send_the_directive_before_the_file_headers():
    export = (INC / "export.php").read_text(encoding="utf-8")
    crm = (INC / "export_crm.php").read_text(encoding="utf-8")
    assert export.count(HEADER) == 2 and crm.count(HEADER) == 1
    for source, content_type in ((export, "text/csv"), (export, "application/json"), (crm, "text/csv")):
        assert re.search(re.escape(HEADER) + r"\s*header\('Content-Type: %s" % re.escape(content_type), source)


def test_dataset_discovery_keeps_the_csv_url():
    schema = (INC / "dataset_schema.php").read_text(encoding="utf-8")
    assert "admin-post.php?action=tit_export_csv" in schema
