"""The tracker-specific, figure-free llms.txt and the hub’s dated figures."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
PLUGIN = ROOT / "wordpress-plugin" / "talent-intelligence-tracker"
MODS = [PLUGIN / "includes" / "dataset_schema.php", PLUGIN / "includes" / "atr_signup_cta.php",
        PLUGIN / "includes" / "llms.php"]
STUBS = (
    "define('ABSPATH', '/');\n"
    "function home_url($p = '') { return 'https://example.org/blog' . $p; }\n"
    "function rest_url($p) { return home_url('/wp-json/' . $p); }\n"
    "function admin_url($p = '') { return 'https://example.org/blog/wp-admin/' . $p; }\n"
    "function esc_url($s) { return (string) $s; }\n"
         "function esc_attr($s) { return htmlspecialchars((string) $s, ENT_QUOTES); }\n"
    "function esc_html($s) { return htmlspecialchars((string) $s, ENT_QUOTES); }\n"
    "function number_format_i18n($n) { return number_format($n); }\n"
    "function wp_json_encode($v, $f = 0) { return json_encode($v, $f); }\n"
    "function add_action() {}\n"
)
needs_php = pytest.mark.skipif(not shutil.which("php"), reason="UNKNOWN, NOT RUN: php not installed")
FACTS = {"notable": 4000, "verified": 1234, "companies": 900, "countries": 57,
         "span_lo": "2024-03-01", "span_hi": "2026-10-12",
         "view_lo": "2025-01-02", "view_hi": "2026-10-11", "newest_run": "2026-10-12 22:10:00"}


def _php(expr: str) -> str:
    src = "\n".join(m.read_text().replace("<?php", "", 1) for m in MODS)
    p = subprocess.run(["php", "-r", STUBS + src + "\n" + expr], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr + p.stdout
    return p.stdout


@needs_php
def test_map_links_to_live_tracker_and_methodology_without_figures():
    out = _php("echo tit_llms_txt_content();")
    assert out.count("https://example.org/blog/contact/") == 1
    hub = "https://example.org/blog/talent-intelligence-tracker/"
    assert f"[Live tracker]({hub})" in out
    assert f"[Methodology]({hub}methodology/)" in out
    assert not any(char.isdecimal() for char in out)
    assert f"({hub}llms-full.txt)" in out


@needs_php
@pytest.mark.parametrize("uri,want", [
    ("/blog/talent-intelligence-tracker/llms.txt", True),
    ("/blog/talent-intelligence-tracker/llms.txt?x=1", True),
    ("/blog/llms.txt", False),
    ("/blog/ai-layoff-tracker/llms.txt", False),
])
def test_only_this_trackers_path_is_claimed(uri, want):
    assert _php("var_export(tit_llms_is_request(%s));" % json.dumps(uri)) == ("true" if want else "false")


def test_handler_runs_before_the_layoff_trackers_catch_all():
    src = (PLUGIN / "includes" / "llms.php").read_text()
    assert "add_action('init', 'tit_serve_llms_txt', -1);" in src
    assert "tit_require('includes/llms.php');" in (PLUGIN / "talent-intelligence-tracker.php").read_text()


@needs_php
def test_hub_key_numbers_block_uses_dated_facts():
    html = _php("echo tit_key_numbers_html(json_decode(%s, true));" % json.dumps(json.dumps(FACTS)))
    assert 'Key numbers (updated <time datetime="2026-10-12">October 12, 2026</time>)' in html
    lines = _php("echo json_encode(tit_key_number_lines(json_decode(%s, true)));" % json.dumps(json.dumps(FACTS)))
    for line in json.loads(lines):
        assert line in html.replace("&#039;", "'")
    assert "57 countries" in html
    assert "headquarters country" in html
    assert "hiring locations" in html
    assert 'aria-labelledby="tit-key-numbers-h"' in html


@needs_php
def test_hub_key_numbers_block_is_empty_without_a_corpus():
    assert _php("echo tit_key_numbers_html(array('notable' => 0));") == ""


def test_hub_renders_the_block_under_the_dashboard():
    sc = (PLUGIN / "includes" / "shortcodes.php").read_text()
    # Straight under the hero, not appended after the whole dashboard.
    assert "tit_key_numbers_html(tit_dashboard_facts(tit_table_name()))" in sc
    assert "$html .= tit_key_numbers_html" not in sc
    assert sc.count("<!--tit-key-numbers-slot-->") == 2  # the slot, and the one replace
    links = sc.index('<p class="tit-hero-links">')
    slot = sc.index("\n        <!--tit-key-numbers-slot-->")
    assert links < slot < links + 3000  # right under the hero links, before the filters


@needs_php
def test_full_map_uses_dashboard_figures_only_on_exact_path():
    stub = "function tit_table_name(){return 'items';} function tit_dashboard_facts($t){return json_decode(%s,true);}"
    for uri in ("/blog/talent-intelligence-tracker/llms-full.txt?x=1",
                "/blog/ai-layoff-tracker/llms-full.txt", "/blog/llms-full.txt",
                "/blog/x/talent-intelligence-tracker/llms-full.txt"):
        out = _php(stub % json.dumps(json.dumps(FACTS)) +
                   "$_SERVER['REQUEST_URI']=" + json.dumps(uri) + ";tit_serve_llms_txt();")
        if uri.startswith("/blog/talent-intelligence-tracker/"):
            assert "As of 2026-10-12" in out and "4,000 sourced employer signals" in out
            assert "headquarters country" in out and "hiring locations" in out
            assert "https://example.org/blog/talent-intelligence-tracker/#tit-key-numbers-h" in out
            assert out.count("https://example.org/blog/contact/") == 1
            assert "https://example.org/blog/wp-json/talent/v1/" in out
        else:
            assert out == ""


@needs_php
def test_full_map_with_no_snapshot_keeps_links_and_omits_totals():
    out = _php("function tit_table_name(){return 'items';} function tit_dashboard_facts($t){return [];}"
               "$_SERVER['REQUEST_URI']='/blog/talent-intelligence-tracker/llms-full.txt';tit_serve_llms_txt();")
    assert "How to cite" in out and "As of" not in out
    assert out.count("https://example.org/blog/contact/") == 1


@needs_php
def test_figure_links_keep_identity_when_optional_geography_drops_out():
    for facts in (FACTS, dict(FACTS, countries=0, newest_run="2026-10-13")):
        html = _php("echo tit_key_numbers_html(json_decode(%s, true));" % json.dumps(json.dumps(facts)))
        for slug in ("signals", "reach", "primary"):
            count = int(slug != "reach" or facts["countries"] > 0)
            target = "tit-figure-" + slug
            assert html.count('id="' + target + '"') == count
            assert html.count('href="https://example.org/blog/talent-intelligence-tracker/#' + target + '"') == count
        assert "primary source" in html.split('id="tit-figure-primary">')[1].split("</li>")[0]


@needs_php
@pytest.mark.parametrize("verified, floor", [(1234, 30), (4000, 100)])
def test_primary_share_does_not_assign_a_source_to_the_remainder(verified, floor):
    facts = json.dumps(json.dumps(dict(FACTS, verified=verified)))
    hero, figure = json.loads(_php(
        "$f = json_decode(%s, true); echo json_encode(array("
        "tit_primary_source_line_html($f), tit_key_number_map($f)['primary']));" % facts
    ))
    for line in (hero, figure):
        assert f"at least {floor}%" in line.lower()
        assert "primary source" in line
        assert "the rest" not in line.lower()


@needs_php
def test_quarter_coverage_has_same_citation_and_evidence_on_hub_and_full_map():
    quarter = dict(start="2026-10-01", through="2026-10-12", total=12, city=3,
                   hq_city=2, country=8, hq_country=1)
    encoded = json.dumps(json.dumps(dict(FACTS, quarter_hiring=quarter)))
    hub = _php("echo tit_key_numbers_html(json_decode(%s, true));" % encoded)
    full = _php("function tit_table_name(){return 'items';}"
                "function tit_dashboard_facts($t){return json_decode(%s,true);}" % encoded +
                "$_SERVER['REQUEST_URI']='/blog/talent-intelligence-tracker/llms-full.txt';tit_serve_llms_txt();")
    for output in (hub, full):
        assert output.count("https://example.org/blog/talent-intelligence-tracker/#tit-quarter-hiring") == 1
        assert "12 hiring updates from 2026-10-01 through 2026-10-12" in output
        assert "City: 3 reported, 2 headquarters only, 7 unknown" in output
        assert "Country: 8 reported, 1 headquarters only, 3 unknown" in output
        assert "Headquarters may differ from the hiring location" in output
        assert "query?direction=hiring&since=2026-10-01&until=2026-10-12&detail=notable&per_page=200" in output
    assert "<li" not in full and "<a " not in full
    assert "\n## Quarterly hiring\n12 hiring updates" in full


@needs_php
@pytest.mark.parametrize("total", [0, 1])
def test_key_numbers_closes_after_press_citation_with_or_without_quarter(total):
    quarter = dict(start="2026-10-01", through="2026-10-12", total=total,
                   city=total, country=total, hq_city=0, hq_country=0)
    facts = json.dumps(json.dumps(dict(FACTS, quarter_hiring=quarter)))
    hub = _php("echo tit_key_numbers_html(json_decode(%s, true));" % facts)
    assert hub.count("</ul><p>Cite as:") == 1
    assert hub.endswith('<a href="https://example.org/blog/talent-intelligence-tracker/press/">'
                        'Press page</a></p></section>')
    assert hub.count('id="tit-quarter-hiring"') == total
