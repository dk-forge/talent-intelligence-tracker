"""gitleaks scans a PR's own commits on pull_request and the full history everywhere else."""
import unittest
from pathlib import Path

WORKFLOW = (Path(__file__).resolve().parents[1] / ".github/workflows/gitleaks.yml").read_text()


class GitleaksScope(unittest.TestCase):
    def test_pull_requests_scan_only_their_own_commits(self):
        self.assertIn("if: github.event_name == 'pull_request'", WORKFLOW)
        self.assertIn('--log-opts "${BASE_SHA}..${HEAD_SHA}"', WORKFLOW)

    def test_full_history_still_scans_on_main_and_on_schedule(self):
        self.assertIn("if: github.event_name != 'pull_request'", WORKFLOW)
        self.assertIn("cron:", WORKFLOW)
        self.assertIn("branches: [main]", WORKFLOW)

    def test_the_failure_report_step_covers_both_scans(self):
        self.assertIn("- if: failure()", WORKFLOW)


if __name__ == "__main__":
    unittest.main()
