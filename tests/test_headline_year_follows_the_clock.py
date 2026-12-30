"""The talent page leads with the full previous year in January and flips to
the new year on 1 February with no manual step. The helper is run for real
with a stubbed clock; the page JS and the aggregate query are pinned to it."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent / "wordpress-plugin" / "talent-intelligence-tracker"


def _helper_source():
    src = (PLUGIN / "includes" / "shortcodes.php").read_text()
    m = re.search(r"function tit_headline_year\(\) \{.*?\n\}\n", src, re.S)
    assert m, "tit_headline_year() is missing"
    return m.group(0)


@unittest.skipUnless(shutil.which("php"), "php unavailable")
class HeadlineYearFollowsTheClock(unittest.TestCase):
    def _year_on(self, y, n):
        code = (
            "function current_time($f){ return $f==='Y' ? %d : %d; }\n%s\n"
            "echo tit_headline_year();" % (y, n, _helper_source())
        )
        out = subprocess.run(["php", "-r", code], capture_output=True, text=True, check=True)
        return int(out.stdout)

    def test_december_leads_with_the_current_year(self):
        self.assertEqual(self._year_on(2026, 12), 2026)

    def test_january_leads_with_the_year_just_ended(self):
        self.assertEqual(self._year_on(2027, 1), 2026)

    def test_february_leads_with_the_new_year(self):
        self.assertEqual(self._year_on(2027, 2), 2027)


class PageAndQueryUseTheHelper(unittest.TestCase):
    def test_server_year_and_js_year_come_from_the_helper(self):
        php = (PLUGIN / "includes" / "shortcodes.php").read_text()
        js = (PLUGIN / "assets" / "dashboard.js").read_text()
        self.assertIn("$ytd_year = tit_headline_year();", php)
        self.assertIn("'headlineYear' => tit_headline_year()", php)
        self.assertIn("TIT.headlineYear", js)
        self.assertNotIn("var year = new Date().getFullYear();", js)

    def test_the_autoptimize_fallback_keeps_the_headline_year(self):
        php = (PLUGIN / "includes" / "shortcodes.php").read_text()
        js = (PLUGIN / "assets" / "dashboard.js").read_text()
        self.assertIn('data-headline-year="<?php echo (int) tit_headline_year(); ?>"', php)
        self.assertIn("root.getAttribute('data-headline-year')", js)
        self.assertIn("String((TIT && TIT.headlineYear)", js)

    def test_a_finished_year_is_closed_on_31_december(self):
        php = (PLUGIN / "includes" / "shortcodes.php").read_text()
        js = (PLUGIN / "assets" / "dashboard.js").read_text()
        self.assertIn("-12-31'", php)
        self.assertIn("HEADLINE_YEAR + '-12-31'", js)


if __name__ == "__main__":
    unittest.main()
