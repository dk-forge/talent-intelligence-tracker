"""Verify attribution through the rendered links, signup REST view and consent record."""
import base64
from html import unescape
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import parse_qs, urlsplit

import pytest

from cdp import Browser
from test_signup_contrast import render_signup
from test_signup_form import run


@pytest.mark.parametrize("path,campaign,placement,page_type", [
    ("", "tracker_home", "tracker", "tracker_home"),
    ("company/example/", "company_top", "company", "company"),
    ("country/netherlands/", "place_top", "country", "country"),
    ("city/amsterdam/", "place_top", "city", "city"),
    ("region/europe/", "place_top", "region", "region"),
    ("industry/technology/", "place_top", "industry", "industry"),
    ("signal-type/leadership/", "place_top", "signal-type", "signal-type"),
    ("places/", "places_top", "places", "places"),
    ("role/engineering/", "role", "role", "role"),
    ("role/engineering/amsterdam/", "role", "role-city", "role-city"),
    ("roles/", "roles", "roles", "roles"),
    ("funded-this-week/", "funded-week", "funded-week", "funded-week"),
    ("funded-this-week/2026-12-07/", "funded-week", "funded-week", "funded-week"),
    ("sources/", "sources", "sources", "sources"),
    ("press/", "press", "press", "press"),
    ("recall/", "recall", "recall", "recall"),
    ("corrections/", "corrections", "corrections", "corrections"),
    ("methodology/", "methodology", "methodology", "methodology"),
    ("update-log/", "update_log", "update-log", "update-log"),
])
def test_tracker_routes_carry_matching_attribution(path, campaign, placement, page_type):
    markup = run("revenue", "/blog/talent-intelligence-tracker/" + path + "?ref=fixture", campaign, placement)
    cta = urlsplit(unescape(re.search(r'href="([^"]+)"', markup["cta"])[1]))
    signup = urlsplit(unescape(re.search(r'data-signup-view="([^"]+)"', markup["signup"])[1]))
    assert (cta.netloc, cta.path) == ("asktherecruiter.com", "/resume-score")
    assert signup.path == "/wp-json/talent/v1/signup-form"
    for link, medium in ((cta, "cta"), (signup, "newsletter")):
        query = parse_qs(link.query)
        assert query["utm_source"] == ["talent_tracker"]
        assert query["utm_medium"] == [medium]
        assert query["utm_campaign"] == [page_type]
    query = parse_qs(signup.query)
    fragment = run("revenue_fragment", query.get("placement", [""])[0])
    assert f'data-placement="{placement}"' in fragment["html"]
    response = run("revenue_submit", '["talent"]', "configured", placement)
    assert response["status"] == 200 and response["rows"][0]["placement"] == placement


def test_unknown_placement_cannot_create_an_attributed_signup():
    assert 'data-placement="tracker"' in run("revenue_fragment", "custom")["html"]
    response = run("revenue_submit", '["talent"]', "configured", "custom")
    assert response["status"] == 400
    assert response["rows"] == response["calls"] == []


@pytest.mark.parametrize("fixture,mode,page_type", [
    ("render_dashboard", "revenue", "tracker_home"),
    ("render_place_pages", "revenue", "country"),
    ("render_place_pages", "revenue_company", "company"),
])
@pytest.mark.parametrize("width", [375, 1280])
def test_rendered_cta_is_visible_in_flow_and_signup_is_tagged(fixture, mode, page_type, width):
    script = Path(__file__).with_name("php") / (fixture + ".php")
    markup = subprocess.check_output(["php", str(script), mode], text=True)
    with Browser(width=width, height=812) as page:
        render_signup(page, markup, "light", None, "entry-content")
        proof = page.eval_js("""
            const cta = document.querySelector('.tit-atr-cta');
            const link = cta.querySelector('a');
            const next = cta.nextElementSibling;
            const rect = link.getBoundingClientRect();
            const clicked = document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2);
            const launchers = [...document.querySelectorAll('[data-signup-view]')];
            ({
                visible: rect.top >= 0 && rect.bottom <= innerHeight && rect.left >= 0 && rect.right <= innerWidth
                    && clicked === link,
                inFlow: getComputedStyle(cta).position === 'static' && next
                    && cta.getBoundingClientRect().bottom <= next.getBoundingClientRect().top,
                fixedBar: Boolean(document.querySelector('#tit-atr-bar')),
                ctaType: new URL(link.href).searchParams.get('utm_campaign'),
                signupTypes: launchers.map(node => new URL(node.dataset.signupView).searchParams.get('utm_campaign')),
            });
        """)
        assert proof == dict(visible=True, inFlow=True, fixedBar=False, ctaType=page_type, signupTypes=[page_type])
        if screenshots := os.environ.get("REVENUE_SCREENSHOTS"):
            directory = Path(screenshots)
            for kind in ("cta", "newsletter"):
                if kind == "newsletter":
                    page.eval_js("document.querySelector('[data-signup-view]').scrollIntoView({block: 'center'})")
                    page.eval_js("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))",
                                 await_promise=True)
                capture = page.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
                (directory / f"{page_type}-{kind}-{width}.png").write_bytes(base64.b64decode(capture["data"]))
        placement = "tracker" if page_type == "tracker_home" else page_type
        fragment = run("revenue_fragment", placement)
        dialog_placement = page.eval_js(f"""
            window.fetch = async (url) => new URL(url).pathname.endsWith('/signup-form')
                ? {{ok: true, json: async () => ({json.dumps(fragment)})}}
                : Promise.reject(Error('Unexpected request'));
            document.querySelector('[data-signup-view] button').click();
            new Promise(resolve => requestAnimationFrame(() => {{
                resolve(document.querySelector('dialog[open] [data-placement]')?.dataset.placement);
            }}));
        """, await_promise=True)
        assert dialog_placement == placement
