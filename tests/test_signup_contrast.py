"""Check the S1 card in Chrome against the dashboard and site cascade."""

import base64
import json
import subprocess
from pathlib import Path

import pytest

import contrast_audit
from cdp import Browser
from test_rendered_contrast import SITE_OVERRIDE, THEME_SHIM

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "wordpress-plugin/talent-intelligence-tracker/assets"

# Reproduce the reported dashboard inks on top of the older site rules used
# by the general dashboard fixture. Load site CSS after the plugin CSS.
SIGNUP_SITE_OVERRIDE = """
.entry-content .tit-wrap .tit-signup h2, .wp-block-post-content .tit-wrap .tit-signup h2 {
    color: var(--tit-fg) !important;
}
.entry-content .tit-wrap a, .wp-block-post-content .tit-wrap a {
    color: var(--tit-fg) !important;
}
"""

# WordPress loads these heading colours on the blog, including outside posts.
BLOG_HEADING_OVERRIDE = """
h1, h2, .wp-block-post-title, .wp-block-query-title {
    color: #1a1a1a !important;
}
html body .entry-content h2, html body .wp-block-post-content h2 {
    color: #1a1a1a !important;
}
"""


@pytest.fixture(scope="module")
def signup_markup():
    response = subprocess.check_output(
        ["php", str(ROOT / "tests/php/signup_form.php"), "fragment"], text=True
    )
    return json.loads(response)["html"]


def render_signup(page, markup, scheme, choice, scope, *, tracker=True):
    if tracker:
        markup = f'<main class="{scope}"><div class="tit-wrap">{markup}</div></main>'
    else:
        markup = f'<div class="{scope}"><div class="tit-signup-launch">{markup}</div></div>'
    atlas = base64.b64encode((ASSETS / 'signup-flags/iso-atlas.png').read_bytes()).decode()
    signup_css = (ASSETS / 'signup.css').read_text().replace('signup-flags/iso-atlas.png', f'data:image/png;base64,{atlas}')
    html = f"""<!doctype html>
    <html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="Content-Security-Policy"
          content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:">
    <style>{THEME_SHIM}</style>
    <style>{signup_css}</style>
    <style>{(ASSETS / 'dashboard.css').read_text()}</style>
    <style>{SITE_OVERRIDE}{SIGNUP_SITE_OVERRIDE}{BLOG_HEADING_OVERRIDE}</style>
    </head><body>
    {markup}
    <script>{(ASSETS / 'signup.js').read_text()}</script></body></html>"""
    page.call("Emulation.setEmulatedMedia", {
        "features": [{"name": "prefers-color-scheme", "value": scheme}],
    })
    page.eval_js(f"document.open(); document.write({json.dumps(html)}); document.close();")
    contrast_audit._freeze(page)
    contrast_audit._apply_theme(page, choice)


@pytest.mark.parametrize("theme,scheme,choice", contrast_audit.THEMES, ids=contrast_audit.THEME_NAMES)
@pytest.mark.parametrize("width,height,scope", [
    (1280, 900, "entry-content"),
    (375, 812, "wp-block-post-content"),
])
def test_s1_signup_text_meets_aa(signup_markup, theme, scheme, choice, width, height, scope):
    with Browser(width=width, height=height) as page:
        render_signup(page, signup_markup, scheme, choice, scope)
        page.eval_js("""
            const form = document.querySelector('.tit-signup form');
            form.querySelector('[data-add-place]').click();
            const other = form.querySelector('[data-other] select');
            other.value = 'other';
            other.dispatchEvent(new Event('change'));
            form.querySelector('[data-other] .tit-signup-tell input').value = 'Fixture City';
            form.querySelector('[data-save-place]').click();
            form.querySelector('[data-add-place]').click();
            form.querySelector('[data-save-place]').click();
            form.dispatchEvent(new Event('submit', {cancelable: true}));
        """)
        rows = page.eval_js(contrast_audit.PROBE_JS)

    measured = {row["sel"] for row in rows}
    assert {
        "h2#tit-signup-1-heading", "a", "label", "legend", "span",
        "button", "button.tit-signup-link", "button.tit-signup-submit",
        "p#tit-signup-1-consent-error", "p.tit-signup-result",
    } <= measured
    violations = [
        row for row in rows
        if row["ratio"] < (contrast_audit.AA_LARGE if row["large"] else contrast_audit.AA_NORMAL)
    ]
    assert not violations, (theme, width, violations)


@pytest.mark.parametrize("width,height", contrast_audit.VIEWPORTS)
def test_blog_signup_heading_meets_aa_outside_post_content(signup_markup, width, height):
    with Browser(width=width, height=height) as page:
        render_signup(page, signup_markup, "light", None, "wp-site-blocks", tracker=False)
        rows = page.eval_js(contrast_audit.PROBE_JS)

    heading = next(row for row in rows if row["sel"] == "h2#tit-signup-1-heading")
    assert heading["ratio"] >= contrast_audit.AA_NORMAL, heading
    assert heading["color"] == "rgb(255,255,255)", heading
