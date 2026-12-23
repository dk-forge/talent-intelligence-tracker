"""A team of 30 workers is not 30 new roles (todo#4333)."""
import shutil
import subprocess
import unittest
from pathlib import Path

from tests.phpsource import balanced_block

INCLUDES = Path(__file__).resolve().parents[1] / "wordpress-plugin/talent-intelligence-tracker/includes"


class EventHeadcount(unittest.TestCase):
    def test_both_event_lists_fetch_and_render_scope(self):
        for page in ("company.php", "places.php"):
            with self.subTest(page=page):
                source = (INCLUDES / page).read_text()
                self.assertRegex(source, r"headcount,\s+headcount_scope,")
                self.assertIn("echo tit_event_headcount_html($r)", source)
                self.assertNotIn("</strong> roles ·", source)

    @unittest.skipUnless(shutil.which("php"), "PHP CLI unavailable")
    def test_labels_and_legacy_rows(self):
        opener = "function tit_event_headcount_html($row) {"
        body = balanced_block((INCLUDES / "shortcodes.php").read_text(), opener)
        code = opener + body + """}
        foreach (['total_workforce','new_roles','single_site','affected','unknown',null] as $s) {
            $r = ['headcount'=>30];
            if ($s !== null) $r['headcount_scope'] = $s;
            echo tit_event_headcount_html($r), PHP_EOL;
        }
        echo tit_event_headcount_html(['headcount_scope'=>'new_roles']);
        """
        result = subprocess.run(["php", "-r", code], check=True, capture_output=True, text=True)
        self.assertEqual(result.stdout.splitlines(), [
            "<strong>30</strong> total workforce · ", "<strong>30</strong> new roles · ",
            "<strong>30</strong> at one site · ", "<strong>30</strong> roles affected · ",
            "", "",
        ])
