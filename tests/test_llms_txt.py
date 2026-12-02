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
    hub = "https://example.org/blog/talent-intelligence-tracker/"
    assert f"[Live tracker]({hub})" in out
    assert f"[Methodology]({hub}methodology/)" in out
    assert not any(char.isdecimal() for char in out)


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
    assert 'aria-labelledby="tit-key-numbers-h"' in html


@needs_php
def test_hub_key_numbers_block_is_empty_without_a_corpus():
    assert _php("echo tit_key_numbers_html(array('notable' => 0));") == ""


def test_hub_renders_the_block_under_the_dashboard():
    sc = (PLUGIN / "includes" / "shortcodes.php").read_text()
    assert "$html .= tit_key_numbers_html(tit_dashboard_facts(tit_table_name()));" in sc
