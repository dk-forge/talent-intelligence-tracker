"""The 2027 look for the hub: on by default, one option rolls it back, light only, drawn tokens, live figures."""
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1] / "wordpress-plugin" / "talent-intelligence-tracker"
CSS = (PLUGIN / "assets" / "look-2027.css").read_text()
PHP = (PLUGIN / "includes" / "look-2027.php").read_text()
BOOT = (PLUGIN / "talent-intelligence-tracker.php").read_text()
BASE = (PLUGIN / "assets" / "dashboard.css").read_text()


def lum(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def tokens():
    block = CSS.split("\nbody.tit-look-2027 { font-family", 1)[0]
    return dict(re.findall(r"(--[a-z0-9-]+):\s*([^;]+);", block))


def test_it_is_on_unless_the_option_is_off():
    assert "get_option('tit_look_2027', 'on') !== 'off'" in PHP
    assert "$_GET['look'] === '2027'" in PHP
    assert "!tit_look_2027_on()" in PHP


def test_only_the_hub_gets_it():
    assert "if (!tit_look_2027_is_hub_page()) return false;" in PHP
    assert "strpos($content, '[talent_intelligence_dashboard')" in PHP


def test_the_include_is_guarded_like_every_include():
    assert "tit_require('includes/look-2027.php');" in BOOT


def test_dark_keeps_todays_palette():
    code = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    for sel in re.findall(r"([^{}]+)\{", code):
        if "dark" in sel and "not([data-theme=\"dark\"])" not in sel:
            pytest.fail("a dark selector in the look: " + sel)
    assert "prefers-color-scheme: light" in CSS


def test_every_overridden_tit_token_exists_in_the_base_palette():
    for name in tokens():
        if name.startswith("--tit-"):
            assert re.search(re.escape(name) + r"\s*:", BASE), name


def test_tokens_equal_the_drawn_values():
    t = tokens()
    assert t["--tit-ground"] == "#FBF7F0"
    assert t["--look-butter"] == "#FDF0C4" and t["--look-coral"] == "#FDE3DD"
    assert t["--look-sky"] == "#DCEBFC" and t["--look-lilac"] == "#ECE6FB"
    assert t["--look-radius"] == "22px"


def test_text_is_readable_on_the_page_and_on_every_tint():
    t = tokens()
    for ground in (t["--tit-ground"], t["--look-butter"], t["--look-coral"], t["--look-sky"], t["--look-lilac"], t["--tit-surface"]):
        for ink in (t["--tit-fg"], t["--tit-mut"], t["--tit-faint"]):
            assert ratio(ink, ground) >= 4.5, (ink, ground)


def test_no_figure_is_typed_into_the_look():
    assert not re.search(r"\b\d{1,3},\d{3}\b", CSS + PHP)


def test_figures_are_sized_to_their_card_so_long_totals_are_not_clipped():
    assert CSS.count("container-type: inline-size") >= 2
    assert re.search(r"font-size:\s*clamp\(\d+px,\s*\d+cqw,", CSS)


@pytest.mark.skipif(shutil.which("php") is None, reason="php not installed")
def test_cards_are_built_from_the_given_facts_and_left_out_when_unreadable(tmp_path):
    script = tmp_path / "t.php"
    script.write_text(textwrap.dedent("""<?php
        define('ABSPATH', '/'); 
        function esc_html($s){return htmlspecialchars($s);} function esc_attr($s){return htmlspecialchars($s);}
        function add_filter(){} function add_action(){}
        require $argv[1];
        $f = array('y'=>2026,'upd_y'=>1000,'emp_y'=>400,'ver_y'=>250);
        echo tit_look_2027_tiles_html($f), "\\n";
        echo tit_look_2027_tiles_html(array('y'=>2026,'upd_y'=>0,'emp_y'=>5,'ver_y'=>5)) === '' ? 'EMPTY' : 'BAD', "\\n";
        echo substr_count(tit_look_2027_tiles_html(array('y'=>2026,'upd_y'=>1000,'emp_y'=>0,'ver_y'=>0)), 'tit-look-stat"'), "\\n";
    """))
    out = subprocess.run(["php", str(script), str(PLUGIN / "includes" / "look-2027.php")], capture_output=True, text=True, check=True).stdout
    assert ">1,000<" in out and ">400<" in out and ">250<" in out and ">25.0%<" in out
    assert "hiring updates in 2026" in out and "of updates are primary-sourced" in out
    assert "EMPTY" in out
    assert out.strip().splitlines()[-1] == "1"


def test_round_two_one_left_edge_one_black_button_numbers_once():
    assert "main.wp-block-group { margin-top: 24px !important; }" in CSS
    assert re.search(r"h1\.wp-block-post-title,[^{]*\{[^}]*max-width: 1180px !important", CSS)
    assert ".tit-fresh-stats:not(.tit-fresh-filtered) .tit-fstat:not(.tit-fstat-money) { display: none; }" in CSS
    assert ".tit-cta-search" in CSS and "background: #1d1a16" in CSS
    assert 'html:not([data-theme="dark"]) body.tit-look-2027 .tit-wrap .tit-cta-search' in CSS
    assert "tit-fresh-filtered" in (PLUGIN / "assets" / "dashboard.js").read_text()


def test_round_two_phone_uses_two_by_two_cards_on_one_edge():
    m = re.search(r"@media \(max-width: 782px\) \{(.*?)\n\}", CSS, re.S)
    assert m, "phone block missing"
    assert "repeat(2, minmax(0, 1fr))" in m.group(1)
    assert "padding-left: 0" in m.group(1)


def test_round_two_hides_no_source_or_method_text():
    # only the repeated stat pairs go; the money figure, the byline and every link stay
    assert "tit-fstat-money" in CSS
    assert not re.search(r"tit-(ribbon|byline|trust|fine)[^{]*\{[^}]*display:\s*none", CSS)


def test_round_three_drops_the_page_theme_switch_and_keeps_plain_links():
    assert ".tit-theme-row { display: none; }" in CSS
    assert re.search(r"\.tit-cta-how,[^{]*\.tit-cta-digest[^{]*\{[^}]*text-decoration: underline", CSS)
    assert "flex-direction: column" in CSS


def test_round_three_phone_bar_waits_for_the_updates_list():
    js = (PLUGIN / "assets" / "dashboard.js").read_text()
    assert "tit-look-2027" in js and "root.querySelector('.tit-detail')" in js


@pytest.mark.skipif(shutil.which("php") is None, reason="php not installed")
def test_round_three_intro_keeps_only_its_first_sentence():
    out = subprocess.run(["php", "-r", "define('ABSPATH', '/'); function add_filter(){} function add_action(){} require $argv[1];"
                          " echo tit_look_2027_first_sentence($argv[2]);",
                          str(PLUGIN / "includes" / "look-2027.php"),
                          "This tracker follows hiring: new roles, funding. So far in 2026, it holds 46,424 updates. 21,195 are primary."],
                         capture_output=True, text=True)
    assert out.stdout == "This tracker follows hiring: new roles, funding."


def test_page_theme_switch_is_not_built_in_the_new_look():
    js = (PLUGIN / "assets" / "dashboard.js").read_text()
    assert re.search(r"if \(!document\.body\.classList\.contains\('tit-look-2027'\)\) host\.insertBefore\(row", js)


def test_phone_bar_sits_left_clear_of_the_feedback_button():
    assert re.search(r"body\.tit-look-2027 \.tit-jump \{ left: 12px; transform: none; \}", CSS)


def test_methodology_promises_a_link_per_update_not_per_number():
    text = (PLUGIN / "includes" / "methodology.php").read_text()
    assert "Every published update links to a document" in text
    assert "Every published number traces back" not in text
