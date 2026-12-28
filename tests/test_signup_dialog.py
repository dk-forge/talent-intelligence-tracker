"""Exercise the launcher with a local REST response and a real browser."""
import base64
import json
import os
from pathlib import Path
import subprocess

import pytest

import contrast_audit
from cdp import Browser
from test_signup_contrast import render_signup, signup_markup  # noqa: F401


LOCATIONS = (Path(__file__).parent.parent / "wordpress-plugin" / "talent-intelligence-tracker"
             / "assets" / "locations.v1.json").read_text(encoding="utf-8")


def click(page, x, y):
    for event_type in ("mousePressed", "mouseReleased"):
        page.call("Input.dispatchMouseEvent", {
            "type": event_type, "x": x, "y": y, "button": "left", "clickCount": 1,
        })


def key(page, name, code, modifiers=0):
    for event_type in ("rawKeyDown", "keyUp"):
        page.call("Input.dispatchKeyEvent", {
            "type": event_type, "key": name, "code": name,
            "windowsVirtualKeyCode": code, "modifiers": modifiers,
        })


def settle(page):
    page.eval_js("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))",
                 await_promise=True)


def open_dialog(page, signup_markup, placement):
    fixture = Path(__file__).with_name("php") / "signup_form.php"
    placements = json.loads(subprocess.check_output(["php", str(fixture), "placements"], text=True))
    render_signup(page, placements[placement] + '<div style="height:160vh"></div>',
                  "light", None, "entry-content", tracker=placement == "tracker")
    page.eval_js(f"""
        // This about:blank fixture has no secure origin.
        crypto.randomUUID ??= () => '00000000-0000-4000-8000-000000000001';
        window.signupSubmissions = 0;
        window.fetch = async (url, options) => {{
            if (String(url).includes('locations.v1.json')) return {{ok: true, json: async () => ({LOCATIONS})}};
            if (options.method === 'POST') {{
                window.signupSubmissions++;
                return {{ok: true, json: async () => ({{code: 'requested'}})}};
            }}
            if (!url.includes('/signup-form')) throw new Error('Unexpected request');
            return {{ok: true, json: async () => ({{html: {json.dumps(signup_markup)}}})}};
        }};
        document.querySelector('[data-signup-view] > button').click();
    """)
    settle(page)
    assert page.eval_js("document.querySelector('.tit-signup-dialog').matches(':modal')")


@pytest.mark.parametrize("method", ["close", "escape", "click-outside", "tap-outside"])
def test_signup_dialog_closes_and_keeps_draft(signup_markup, method):
    with Browser(width=375, height=812) as page:
        open_dialog(page, signup_markup, "tracker")
        page.eval_js("""
            const dialog = document.querySelector('dialog');
            const email = dialog.querySelector('input[type=email]');
            email.value = 'draft@';
            dialog.querySelector('input[type=checkbox]').checked = true;
        """)
        if method == "close":
            x, y = page.eval_js("""
                const box = dialog.querySelector('[aria-label=Close]').getBoundingClientRect();
                [box.x + box.width / 2, box.y + box.height / 2];
            """)
            click(page, x, y)
        elif method == "escape":
            key(page, "Escape", 27)
        elif method == "click-outside":
            click(page, 2, 2)
        else:
            page.call("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": 2, "y": 2}]})
            page.call("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        settle(page)
        assert page.eval_js("""
            !dialog.open && document.activeElement === document.querySelector('[data-signup-view] > button')
                && getComputedStyle(document.documentElement).overflowY !== 'hidden';
        """)
        page.eval_js("document.activeElement.click()")
        assert page.eval_js("""
            dialog.open && email.value === 'draft@' && dialog.querySelector('input[type=checkbox]').checked;
        """)


@pytest.mark.parametrize("width,height,placement", [(1280, 900, "tracker"), (375, 812, "tracker")])
def test_signup_dialog_layout_focus_and_submit(signup_markup, width, height, placement):
    with Browser(width=width, height=height) as page:
        open_dialog(page, signup_markup, placement)
        assert page.eval_js("""
            const dialog = document.querySelector('dialog');
            const close = dialog.querySelector('[aria-label=Close]');
            const content = dialog.querySelector('.tit-signup-dialog-content');
            const box = close.getBoundingClientRect();
            const email = dialog.querySelector('input[type=email]');
            document.activeElement === close && box.width >= 44 && box.height >= 44
                && document.documentElement.scrollWidth <= innerWidth
                && content.scrollWidth <= content.clientWidth
                && getComputedStyle(document.documentElement).overflowY === 'hidden';
        """)
        page.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": 2, "y": 2, "deltaX": 0, "deltaY": 400})
        settle(page)
        assert page.eval_js("scrollY === 0")
        rows = page.eval_js(contrast_audit.PROBE_JS)
        assert any(row["sel"] == "button" and row["text"] == "×" for row in rows)
        assert not [row for row in rows if row["ratio"] < (
            contrast_audit.AA_LARGE if row["large"] else contrast_audit.AA_NORMAL)]
        if screenshots := os.environ.get("SIGNUP_SCREENSHOTS"):
            image = page.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
            (Path(screenshots) / f"tit-{width}.png").write_bytes(base64.b64decode(image["data"]))
        key(page, "Tab", 9, modifiers=8)
        assert page.eval_js("document.activeElement === dialog.querySelector('button[type=submit]')")
        key(page, "Tab", 9)
        assert page.eval_js("document.activeElement === close")
        if width == 375:
            # Simulate the visual viewport resize and pan caused by a soft keyboard.
            page.eval_js("""
                Object.defineProperties(visualViewport, {height: {value: 330}, offsetTop: {value: 40}});
                visualViewport.dispatchEvent(new Event('resize'));
                email.focus();
            """)
            assert page.eval_js("""
                const resized = dialog.getBoundingClientRect();
                const field = email.getBoundingClientRect();
                resized.top >= 40 && resized.bottom <= 370 && content.scrollHeight > content.clientHeight
                    && field.top >= resized.top && field.bottom <= resized.bottom;
            """)
        page.eval_js("""
            const form = email.form;
            const [placeSelect, ...others] = [...form.querySelectorAll('select')].slice(0, 3);
            placeSelect.add(new Option('Seattle, Washington, United States', 'gn:5809844'));
            placeSelect.value = 'gn:5809844';
            placeSelect.dispatchEvent(new Event('change'));
            for (const select of others) {
                select.selectedIndex = 1;
                select.dispatchEvent(new Event('change'));
            }
            email.value = 'reader@example.test';
            form.querySelector('input[type=checkbox]').checked = true;
            form.requestSubmit();
        """)
        settle(page)
        assert page.eval_js("""
            window.signupSubmissions === 1 && dialog.open
                && dialog.querySelector('.tit-signup-result').textContent.includes('Check your inbox');
        """)

        key(page, "Escape", 27)
        settle(page)
        assert page.eval_js("!dialog.open && document.activeElement.matches('[data-signup-view] > button')")


@pytest.mark.parametrize("width,height", [(1280, 900), (375, 812)])
@pytest.mark.parametrize("placement", ["tracker", "legacy", "footer"])
def test_searchable_signup_picker(signup_markup, width, height, placement):
    with Browser(width=width, height=height) as page:
        if placement == "tracker":
            open_dialog(page, signup_markup, placement)
        else:
            fixture = Path(__file__).with_name("php") / "signup_form.php"
            placements = json.loads(subprocess.check_output(["php", str(fixture), "placements"], text=True))
            render_signup(page, placements[placement], "light", None, "entry-content", tracker=False)
            if placement == "footer":
                page.eval_js("document.querySelector('footer').style.maxWidth = '300px'")
        page.eval_js("window.LOCATIONS = " + LOCATIONS)
        page.eval_js("""
            crypto.randomUUID ??= () => '00000000-0000-4000-8000-000000000001';
            window.fetch = async (url, options) => {
                if (String(url).includes('locations.v1.json')) return {ok: true, json: async () => LOCATIONS};
                if (!url.endsWith('/signup') || options.method !== 'POST') throw new Error('Unexpected request');
                window.signupPayload = JSON.parse(options.body);
                return {ok: true, json: async () => ({code: 'requested'})};
            };
            const form = document.querySelector('.tit-signup form');
            const [place, industry, role, other] = form.querySelectorAll('[role=combobox]');
            const list = document.getElementById(place.getAttribute('aria-controls'));
            place.scrollIntoView({block: 'nearest'});
        """)
        x, y = page.eval_js("""
            const field = place.getBoundingClientRect();
            [field.x + field.width / 2, field.y + field.height / 2];
        """)
        click(page, x, y)
        settle(page)
        assert page.eval_js("""
            list.hidden && place.getAttribute('aria-expanded') === 'false'
                && document.documentElement.scrollWidth <= innerWidth
                && (!place.closest('footer') || place.closest('footer').scrollWidth <= place.closest('footer').clientWidth)
                && place.closest('.tit-signup-picker').querySelector('[role=status]').textContent
                    === 'Type a city, state or country';
        """)
        if screenshots := os.environ.get("SIGNUP_SCREENSHOTS"):
            image = page.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
            (Path(screenshots) / f"tit-{placement}-picker-{width}.png").write_bytes(base64.b64decode(image["data"]))

        page.eval_js("place.focus()")
        page.call("Input.insertText", {"text": "ger"})
        page.eval_js("new Promise(resolve => setTimeout(resolve, 300))", await_promise=True)
        assert page.eval_js("!list.hidden")
        key(page, "Escape", 27)
        assert page.eval_js("list.hidden && (!place.closest('dialog') || place.closest('dialog').open)")
        page.call("Input.insertText", {"text": "ger"})
        key(page, "ArrowDown", 40)
        assert page.eval_js("""
            const active = document.getElementById(place.getAttribute('aria-activedescendant'));
            active.textContent === 'Germany' && getComputedStyle(active.lastElementChild).color === 'rgb(255, 255, 255)'
                && getComputedStyle(active).backgroundColor === 'rgb(31, 77, 58)';
        """)
        key(page, "Enter", 13)
        assert page.eval_js("place.value === 'Germany' && list.hidden")
        page.eval_js("""
            industry.click();
            industry.focus();
        """)
        page.call("Input.insertText", {"text": "agr"})
        key(page, "ArrowDown", 40)
        key(page, "Enter", 13)
        assert page.eval_js("industry.value === 'Agriculture'")
        page.eval_js("role.click(); role.focus();")
        page.call("Input.insertText", {"text": "unmatched"})
        key(page, "ArrowDown", 40)
        key(page, "Enter", 13)
        assert page.eval_js("role.value === 'Not listed' && document.activeElement.matches('.tit-signup-tell input')")
        page.eval_js("""
            document.activeElement.value = 'Custom role';
            form.elements.email.value = 'fixture@example.test';
            form.querySelector('[name=consent]').checked = true;
            form.requestSubmit();
        """)
        settle(page)
        assert page.eval_js("""
            signupPayload.place.value === 'DE' && signupPayload.industry.value === 'agriculture'
                && signupPayload.role.value === 'other' && signupPayload.role.suggestion === 'Custom role'
                && signupPayload.placement === (place.closest('dialog') ? 'tracker' :
                    place.closest('footer') ? 'footer' : 'legacy-shortcode')
                && form.querySelector('.tit-signup-result').textContent.includes('Check your inbox')
                && place.value === '' && role.value === '';
        """)


NAMED_PLACES = [
    ("seattle", "Seattle, Washington, United States"),
    ("paris", "Paris, France"),
    ("texas", "Texas, United States"),
    ("amsterdam", "Amsterdam, Netherlands"),
    ("rotterdam", "Rotterdam, Netherlands"),
    ("lyon", "Lyon, France"),
    ("nyc", "New York City, New York, United States"),
    ("sf", "San Francisco, California, United States"),
]


@pytest.mark.parametrize("width,height", [(1280, 900), (375, 812)])
def test_place_search_finds_cities_states_and_keeps_not_listed_last(signup_markup, width, height):
    with Browser(width=width, height=height) as page:
        fixture = Path(__file__).with_name("php") / "signup_form.php"
        legacy = json.loads(subprocess.check_output(["php", str(fixture), "placements"], text=True))["legacy"]
        render_signup(page, legacy, "light", None, "entry-content", tracker=False)
        page.eval_js("window.LOCATIONS = " + LOCATIONS)
        page.eval_js("""
            window.fetch = async (url) => {
                if (String(url).includes('locations.v1.json')) return {ok: true, json: async () => LOCATIONS};
                throw new Error('Unexpected request');
            };
            const form = document.querySelector('.tit-signup form');
            const place = form.querySelectorAll('[role=combobox]')[0];
            const list = document.getElementById(place.getAttribute('aria-controls'));
            place.scrollIntoView({block: 'nearest'});
            place.focus();
        """)
        for query, label in NAMED_PLACES:
            page.eval_js("place.value = ''")
            page.call("Input.insertText", {"text": query})
            page.eval_js("new Promise(resolve => setTimeout(resolve, 400))", await_promise=True)
            rows = page.eval_js("[...list.children].map(item => item.textContent)")
            assert rows[0] == label, (query, rows)
            assert len(rows) <= 6 and rows[-1] == "Not listed", (query, rows)
            page.eval_js("place.select()")
        # Unlisted town: offer its country instead of dropping the place.
        page.eval_js("place.value = ''")
        page.call("Input.insertText", {"text": "Zandvoortx, Netherlands"})
        page.eval_js("new Promise(resolve => setTimeout(resolve, 300))", await_promise=True)
        rows = page.eval_js("[...list.children].map(item => item.textContent)")
        assert rows[0] == "Not listed? Use Netherlands" and rows[-1] == "Not listed", rows
        assert page.eval_js("!list.firstElementChild.querySelector('.tit-signup-pin')")
        page.eval_js("place.value = ''")
        page.call("Input.insertText", {"text": "seat"})
        page.eval_js("new Promise(resolve => setTimeout(resolve, 300))", await_promise=True)
        assert page.eval_js("""
            const city = list.firstElementChild;
            const flag = city.querySelector('.tit-signup-flag');
            const pin = city.querySelector('.tit-signup-pin');
            flag && getComputedStyle(flag).backgroundImage.startsWith('url("data:image/png;')
                && pin && !pin.hidden && pin.getAttribute('aria-hidden') === 'true'
                && document.documentElement.scrollWidth <= innerWidth;
        """)
        if screenshots := os.environ.get("SIGNUP_SCREENSHOTS"):
            image = page.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
            (Path(screenshots) / f"tit-place-search-{width}.png").write_bytes(base64.b64decode(image["data"]))
        page.eval_js("list.firstElementChild.click()")
        assert page.eval_js("!place.parentElement.querySelector('.tit-signup-pin').hidden")
        page.eval_js("""
            form.querySelector('[data-add-place]').click();
            const other = form.querySelector('[data-other] [role=combobox]');
            other.value = 'paris';
            other.dispatchEvent(new Event('input'));
            document.getElementById(other.getAttribute('aria-controls')).firstElementChild.click();
            form.querySelector('[data-save-place]').click();
        """)
        assert page.eval_js("""
            const chip = form.querySelector('.tit-signup-chips li');
            chip.textContent.includes('Paris, France')
                && chip.querySelector('.tit-signup-flag') && chip.querySelector('.tit-signup-pin')
                && document.documentElement.scrollWidth <= innerWidth;
        """)


@pytest.mark.parametrize("width,height", [(1280, 900), (375, 812)])
def test_profile_fields_are_optional_for_every_consent_state(width, height):
    with Browser(width=width, height=height) as page:
        fixture = Path(__file__).with_name("php") / "signup_form.php"
        legacy = json.loads(subprocess.check_output(["php", str(fixture), "placements"], text=True))["legacy"]
        render_signup(page, legacy, "light", None, "entry-content", tracker=False)
        page.eval_js("""
            const form = document.querySelector('.tit-signup form');
            const boxes = Object.fromEntries([...form.querySelectorAll('[name=consent]')].map(box => [box.value, box]));
            const required = () => [...form.querySelectorAll('[role=combobox]')].slice(0, 3).map(field => field.required);
            const flip = (box, on) => { box.checked = on; box.dispatchEvent(new Event('change', {bubbles: true})); };
        """)
        assert page.eval_js("required().every(value => value === false)")
        page.eval_js("form.requestSubmit()")
        assert page.eval_js("!form.querySelector('.tit-signup-error').hidden")
        page.eval_js("flip(boxes.articles, true)")
        assert page.eval_js("required().every(value => value === false) && form.querySelector('.tit-signup-error').hidden")
        page.eval_js("flip(boxes.layoff, true)")
        assert page.eval_js("required().every(value => value === false)")
        page.eval_js("flip(boxes.layoff, false); flip(boxes.talent, true)")
        assert page.eval_js("required().every(value => value === false)")
        page.eval_js("flip(boxes.talent, false)")
        assert page.eval_js("required().every(value => value === false)")
        page.eval_js("form.scrollIntoView(); window.scrollBy(0, 560)")
        if screenshots := os.environ.get("SIGNUP_SCREENSHOTS"):
            image = page.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
            (Path(screenshots) / f"tit-consent-rows-{width}.png").write_bytes(base64.b64decode(image["data"]))
