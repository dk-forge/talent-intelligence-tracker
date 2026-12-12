"""recall_url_check: pure page check, input refusal, and a read-only workflow."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import recall_url_check as r

PAGE = "<html><script>x</script><p>Acme Inc. raised $12 million on November 12, 2026.</p></html>"


class PageCheck(unittest.TestCase):
    def test_finds_company_date_and_amount(self):
        row = {"company": "Acme Inc.", "date": "2026-11-12", "amount": "$12 million"}
        self.assertEqual(r.check_page(row, PAGE), (True, True, True))

    def test_reports_what_is_missing(self):
        row = {"company": "Other Co", "date": "2026-11-13", "amount": "$99 million"}
        self.assertEqual(r.check_page(row, PAGE), (False, False, False))

    def test_amount_is_optional(self):
        row = {"company": "Acme", "date": "2026-11-12"}
        self.assertIsNone(r.check_page(row, PAGE)[2])

    def test_other_date_styles(self):
        self.assertIn("12 nov 2026", r.date_forms("2026-11-12"))
        self.assertIn("12.11.2026", r.date_forms("2026-11-12"))

    def test_iso_timestamps_ordinals_and_abbreviations_match(self):
        row = {"company": "Acme", "date": "2026-11-12"}
        for text in ("Acme published 2026-11-12T10:30:00Z", "Acme, Nov. 12, 2026", "Acme on 12th November 2026"):
            self.assertTrue(r.check_page(row, text)[1], text)
        self.assertFalse(r.check_page(row, "Acme 2026-11-123")[1])

    def test_a_different_year_or_a_day_prefix_is_not_a_date_match(self):
        row = {"company": "Acme", "date": "2026-11-12"}
        self.assertFalse(r.check_page(row, "Acme raised cash on November 12, 2025.")[1])
        row1 = {"company": "Acme", "date": "2026-11-01"}
        self.assertFalse(r.check_page(row1, "Acme raised cash on November 11, 2026.")[1])
        self.assertTrue(r.check_page(row1, "Acme raised cash on November 1, 2026.")[1])


class Localised(unittest.TestCase):
    def test_portuguese_and_polish_month_names_match_with_the_right_year(self):
        row = {"company": "Granter", "date": "2026-11-03"}
        self.assertTrue(r.check_page(row, "Granter levanta. 3 de novembro de 2026")[1])
        self.assertTrue(r.check_page({"company": "W", "date": "2026-11-26"}, "W, 26 listopada 2026")[1])
        self.assertFalse(r.check_page(row, "Granter, 3 de novembro de 2025")[1])

    def test_zero_padded_day_matches(self):
        self.assertTrue(r.check_page({"company": "A", "date": "2026-11-04"}, "A, 04 November 2026")[1])

    def test_date_hints_show_what_the_page_does_say(self):
        self.assertIn("2026-11-12", r.date_hints("posted 2026-11-12 by staff"))


class Refusals(unittest.TestCase):
    def test_non_https_and_private_hosts_are_refused(self):
        for u in ("http://example.com/x", "https://127.0.0.1/x", "https://user:p@example.com/x"):
            self.assertFalse(r.public_https(u), u)

    def test_a_refused_row_is_dead_and_never_fetched(self):
        with mock.patch.object(r, "fetch") as f:
            line = r.run_row({"id": "a", "url": "http://example.com", "company": "A", "date": "2026-11-01"})
        f.assert_not_called()
        self.assertTrue(line.startswith("DEAD a"))

    def test_bad_input_exits_2(self):
        self.assertEqual(r.main(["x", "not json"]), 2)
        self.assertEqual(r.main(["x", json.dumps([{"url": "u"}])]), 2)


class Redirects(unittest.TestCase):
    def test_a_redirect_into_a_private_or_http_host_is_refused(self):
        h = r._PublicHttpsOnly()
        req = r.urllib.request.Request("https://example.com/a")
        for target in ("https://127.0.0.1/x", "http://example.com/x", "https://10.0.0.5/x"):
            with self.assertRaises(OSError):
                h.redirect_request(req, None, 302, "Found", {}, target)


class WorkflowIsReadOnly(unittest.TestCase):
    def test_dispatch_only_read_permissions_no_secrets(self):
        wf = (ROOT / ".github/workflows/recall-url-check.yml").read_text()
        self.assertIn("workflow_dispatch:", wf)
        self.assertNotIn("schedule:", wf)
        self.assertIn("contents: read", wf)
        self.assertNotIn("secrets.", wf)
        self.assertNotIn("contents: write", wf)
        self.assertIn("persist-credentials: false", wf)


if __name__ == "__main__":
    unittest.main()
