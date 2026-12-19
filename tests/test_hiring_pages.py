"""Fixture-only tests for the public weekly editions and their indexing gates."""

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import json
import re
import subprocess
import xml.etree.ElementTree as ET

import pytest

from build_hiring_pages import build, expansion_allowed

BASE = "https://example.test/blog/talent-intelligence-tracker/hiring/"
NOW = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
MARKET = "places/harbor/technology/"
ARCHIVE = MARKET + "2026-12-14/"
EMPLOYER = "employers/harbor-labs/"
PLUGIN = Path(__file__).resolve().parents[1] / "wordpress-plugin/talent-intelligence-tracker/includes"
ROLES = (
    "Engineer for distributed systems and reliable service deployments",
    "Research scientist for experimental optics and precision measurement",
    "Database specialist for query planning and storage reliability",
    "Technical writer for developer guides and reference documentation",
    "Design lead for accessible products and usability studies",
    "Coordinator for candidate interviews and workforce operations",
    "Security analyst for incident response and infrastructure monitoring",
    "Developer for mobile applications and device testing",
    "Accountant for payroll reconciliation and financial reporting",
    "Product manager for identity services and customer onboarding",
)


def market(place="harbor", count=500, new=43, employers=15):
    return {
        "place": place, "place_name": place.title(),
        "industry": "technology", "industry_name": "Technology",
        "edition": "2026-12-14", "as_of": "2026-12-14T06:00:00Z",
        "roles": [
            {
                "title": f"{ROLES[i % len(ROLES)]} ({i})",
                "employer": "harbor-labs" if i < 10 else f"employer-{i % (employers - 1)}",
                "employer_name": "Harbor Labs" if i < 10 else f"Employer {i % (employers - 1)}",
                "url": f"https://careers.example.test/{place}/{i}",
                "first_seen": "2026-12-13" if i < new else "2026-11-14",
            }
            for i in range(count)
        ],
        "signals": [{
            "employer": "harbor-labs", "employer_name": "Harbor Labs",
            "text": "Harbor Labs announced a new apprenticeship programme for engineering graduates.",
            "url": "https://news.example.test/apprenticeships", "date": "2026-12-10",
        }],
    }


@pytest.fixture
def feed():
    return {"markets": [market()], "launch": {
        "started_on": "2026-12-14", "cohort": [MARKET, ARCHIVE, EMPLOYER],
    }}


def pages(feed, now=NOW):
    return build(feed, base_url=BASE, now=now)["pages"]


def test_living_archive_employer_and_twins_share_the_dated_content(feed):
    result = pages(feed)
    assert set(result) == {MARKET, ARCHIVE, EMPLOYER}
    for path, page in result.items():
        assert page["fact"] in page["markdown"]
        assert "2026-12-14" in page["fact"]
        assert "Method" in page["html"] and "Sources" in page["html"]
        assert f'{BASE}{path}' in page["html"]
        schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>',
                                      page["html"]).group(1))
        assert {obj["@type"] for obj in schema["@graph"]} == {"Dataset", "FAQPage"}
        assert "https://careers.example.test/harbor/0" in page["html"]
    assert BASE + ARCHIVE in result[MARKET]["html"]
    assert BASE + MARKET in result[ARCHIVE]["html"]
    assert result[MARKET]["reasons"] == []
    assert result[ARCHIVE]["reasons"] == ["shared_sentences"]


@pytest.mark.parametrize(("field", "value", "reason"), [
    ("count", 499, "place_volume"),
    ("new", 39, "place_volume"),
    ("employers", 14, "place_volume"),
    ("as_of", "2026-12-07T12:00:00Z", "freshness"),
    ("as_of", "2026-12-14T12:00:01Z", "freshness"),
    ("role_source", "", "sources"),
    ("signal_source", "", "sources"),
    ("short_titles", True, "thin"),
])
def test_each_failed_gate_holds_market(feed, field, value, reason):
    if field in {"count", "new", "employers"}:
        feed["markets"][0] = market(**{field: value})
    snapshot = feed["markets"][0]
    if field == "as_of":
        snapshot[field] = value
        snapshot["edition"] = value[:10]
        for row in snapshot["roles"]:
            row["first_seen"] = "2026-12-06" if row["first_seen"] == "2026-12-13" else row["first_seen"]
        snapshot["signals"][0]["date"] = "2026-12-06"
    if field == "role_source":
        snapshot["roles"][0]["url"] = value
    if field == "signal_source":
        snapshot["signals"][0]["url"] = value
    if field == "short_titles":
        for row in snapshot["roles"]:
            row["title"] = "Writer"
        snapshot["signals"] = []
    page = pages(feed)[MARKET]
    assert reason in page["reasons"]
    assert 'content="noindex, follow"' in page["html"]
    if field == "signal_source":
        assert "announced a new apprenticeship" not in page["html"]


def test_place_only_clones_and_sixty_percent_overlap_fail(feed):
    other = deepcopy(feed["markets"][0])
    other.update(place="ridge", place_name="Ridge")
    for row in other["roles"]:
        row["url"] = row["url"].replace("/harbor/", "/ridge/")
        row["title"] = row["title"].replace("Harbor", "Ridge")
    other_path = "places/ridge/technology/"
    feed["markets"].append(other)
    feed["launch"]["cohort"].append(other_path)
    assert pages(feed)[other_path]["reasons"] == ["shared_sentences"]
    for row in other["roles"][300:]:
        row["title"] = f"Specialist managing field logistics and coordinating supplier visits {row['title'].split()[-1]}"
    feed["markets"][0]["signals"] = []
    other["signals"] = []
    # Exactly 300 matching role sentences out of 500 (every rendered row counts).
    assert "shared_sentences" in pages(feed)[other_path]["reasons"]
    other["roles"][299]["title"] = "Designer leading field studies for interactive educational exhibits"
    assert pages(feed)[other_path]["reasons"] == []


def test_normalized_place_names_do_not_count_as_unique_content(feed):
    feed["markets"][0]["place_name"] = "Harbor City"
    source = feed["markets"][0]
    for row in source["roles"]:
        row["title"] += " in Harbor City"
    sibling = deepcopy(source)
    sibling.update(place="ridge", place_name="Ridge Town")
    for row in sibling["roles"]:
        row["title"] = row["title"].replace("Harbor City", "Ridge Town")
    path = "places/ridge/technology/"
    feed["markets"].append(sibling)
    feed["launch"]["cohort"].append(path)
    assert "shared_sentences" in pages(feed)[path]["reasons"]


def test_weekly_update_keeps_old_edition_behind_living_page(feed):
    old = feed["markets"][0]
    previous = deepcopy(old)
    previous.update(edition="2026-12-07", as_of="2026-12-07T06:00:00Z")
    for role in previous["roles"]:
        role["first_seen"] = "2026-12-06"
    previous["signals"] = []
    path = MARKET + "2026-12-07/"
    feed["markets"].append(previous)
    feed["launch"]["cohort"].append(path)
    result = pages(feed)
    assert result[MARKET]["as_of"] == old["as_of"]
    assert BASE + path in result[MARKET]["html"]
    assert "freshness" in result[path]["reasons"]
    assert "freshness" not in result[MARKET]["reasons"]


def test_employer_needs_ten_roles_or_a_dated_signal(feed):
    snapshot = feed["markets"][0]
    snapshot["roles"] = snapshot["roles"][1:16]
    assert EMPLOYER in pages(feed)
    snapshot["signals"] = []
    assert EMPLOYER not in pages(feed)


def test_place_volume_exact_thresholds_and_duplicate_postings(feed):
    feed["markets"] = [market(count=500, new=40, employers=15)]
    snapshot = feed["markets"][0]
    assert pages(feed)[MARKET]["reasons"] == []
    snapshot["roles"][-1] = deepcopy(snapshot["roles"][0])
    page = pages(feed)[MARKET]
    assert "499 open roles" in page["fact"]
    assert "place_volume" in page["reasons"]


def test_freshness_accepts_one_second_under_a_week(feed):
    assert "freshness" not in pages(
        feed, datetime(2026, 12, 21, 5, 59, 59, tzinfo=timezone.utc)
    )[MARKET]["reasons"]
    assert "freshness" in pages(
        feed, datetime(2026, 12, 21, 6, 0, 0, tzinfo=timezone.utc)
    )[MARKET]["reasons"]


def test_combined_public_edition_uses_its_own_scope_and_checks_each_place(feed):
    ridge = market(place="ridge")
    feed["markets"].append(ridge)
    ridge_path = "places/ridge/technology/"
    combined = "editions/world/2026-12-14/"
    feed["launch"]["cohort"] += [ridge_path, combined]
    feed["editions"] = [{"slug": "world", "title": "Worldwide hiring",
                         "edition": "2026-12-14", "markets": [MARKET, ridge_path]}]
    page = pages(feed)[combined]
    assert "1,000 open roles" in page["fact"]
    assert BASE + ridge_path in page["html"]
    ridge["roles"].pop()
    assert "place_volume" in pages(feed)[combined]["reasons"]


def test_new_week_is_archived_without_changing_the_cohort(feed):
    next_week = market()
    next_week.update(edition="2026-12-21", as_of="2026-12-21T06:00:00Z")
    for row in next_week["roles"][:43]:
        row["first_seen"] = "2026-12-20"
    feed["markets"].append(next_week)
    page = pages(feed, datetime(2026, 12, 21, 12, tzinfo=timezone.utc))[MARKET]
    assert BASE + MARKET + "2026-12-21/" in page["html"]
    assert BASE + ARCHIVE in page["html"]



def test_rollout_requires_two_weeks_and_seventy_percent_from_the_fixed_cohort():
    paths = [f"employers/employer-{i}/" for i in range(40)]
    launch = {
        "started_on": "2026-11-30", "cohort": paths,
        "inspection": {"checked_on": "2026-12-14", "urls": {
            BASE + path: ({"verdict": "PASS", "googleCanonical": BASE + path} if i < 28 else {})
            for i, path in enumerate(paths)
        }},
    }
    assert expansion_allowed(launch, BASE, NOW.date())
    launch["inspection"]["checked_on"] = "2026-12-13"
    assert not expansion_allowed(launch, BASE, NOW.date())
    launch["inspection"]["checked_on"] = "2026-12-14"
    launch["inspection"]["urls"][BASE + paths[0]]["googleCanonical"] = BASE + paths[-1]
    assert not expansion_allowed(launch, BASE, NOW.date())


def test_launch_cap_is_enforced(feed):
    feed["launch"]["cohort"] += [f"employers/extra-{i}/" for i in range(38)]
    with pytest.raises(ValueError, match="40"):
        pages(feed)


def test_unapproved_expansion_stays_out(feed):
    feed["launch"]["cohort"].remove(EMPLOYER)
    feed["launch"]["expansion"] = [EMPLOYER]
    assert EMPLOYER not in pages(feed)


def test_wordpress_sitemap_llms_and_robots_share_the_bundle(feed, tmp_path):
    bundle = tmp_path / "hiring.json"
    bundle.write_text(json.dumps(build(feed, base_url=BASE, now=NOW)))
    stub = f"""
    define('ABSPATH', '/');
    define('TIT_HIRING_PAGES_FILE', {json.dumps(str(bundle))});
    function add_action() {{}}
    function add_filter() {{}}
    function home_url($path) {{ return 'https://example.test/blog' . $path; }}
    function esc_url($url) {{ return $url; }}
    require {json.dumps(str(PLUGIN / 'hiring_pages.php'))};
    require {json.dumps(str(PLUGIN / 'llms.php'))};
    require {json.dumps(str(PLUGIN / 'sitemap_index.php'))};
    """
    when = int(NOW.timestamp())
    result = subprocess.run(["php", "-r", stub + f"""
        echo json_encode([
            tit_hiring_sitemap_xml({when}), tit_hiring_sitemap_xml({when} + 604800),
            tit_llms_txt_content(), tit_sitemap_index_entries(''),
            tit_hiring_response('/blog/talent-intelligence-tracker/hiring/{MARKET}', {when}),
            tit_hiring_response('/blog/talent-intelligence-tracker/hiring/{MARKET}', {when} + 604800),
            tit_hiring_response('/blog/talent-intelligence-tracker/hiring/{MARKET.rstrip('/')}.md', {when}),
            tit_hiring_response('/blog/talent-intelligence-tracker/hiring/missing/', {when}),
        ]);
    """], capture_output=True, text=True, check=True)
    sitemap, expired, llms, index, fresh, stale, markdown, missing = json.loads(result.stdout)
    assert BASE + "sitemap.xml" in index
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    tree = ET.fromstring(sitemap)
    assert [loc.text for loc in tree.findall("s:url/s:loc", ns)] == [BASE + MARKET, BASE + EMPLOYER]
    assert tree.find("s:url/s:lastmod", ns).text == "2026-12-14T06:00:00Z"
    assert not ET.fromstring(expired).findall("s:url", ns)
    assert all(BASE + path.rstrip("/") + ".md" in llms for path in (MARKET, ARCHIVE, EMPLOYER))
    assert fresh["status"] == 200 and not fresh["noindex"]
    assert stale["status"] == 200 and stale["noindex"] and 'content="noindex, follow"' in stale["body"]
    assert markdown["status"] == 200 and markdown["noindex"] and markdown["body"].startswith("# ")
    assert missing["status"] == 404 and missing["noindex"]


def test_overlap_gate_counts_every_source_row_not_only_the_visible_ten(feed):
    other = deepcopy(feed["markets"][0])
    other.update(place="ridge", place_name="Ridge")
    for row in other["roles"]:
        row["url"] = row["url"].replace("/harbor/", "/ridge/")
        row["title"] = row["title"].replace("Harbor", "Ridge")
    # Only the first ten titles differ; every other rendered row is shared.
    for i, row in enumerate(other["roles"][:10]):
        row["title"] = f"Unrelated bespoke opening number {i} for artisans of glassblowing and ceramics"
    other_path = "places/ridge/technology/"
    feed["markets"].append(other)
    feed["launch"]["cohort"].append(other_path)
    assert "shared_sentences" in pages(feed)[other_path]["reasons"]


def test_replacing_the_bundle_keeps_the_live_file_mode(feed, tmp_path):
    source = tmp_path / "feed.json"
    source.write_text(json.dumps(feed))
    target = tmp_path / "hiring.json"
    target.write_text("{}")
    target.chmod(0o640)
    root = Path(__file__).resolve().parents[1]
    run = lambda: subprocess.run(
        ["python3", str(root / "build_hiring_pages.py"), str(source), "--base-url", BASE, "--output", str(target)],
        capture_output=True, text=True, check=True, cwd=root)
    run()
    assert target.stat().st_mode & 0o777 == 0o640
    target.unlink()
    run()
    assert target.stat().st_mode & 0o777 == 0o644
