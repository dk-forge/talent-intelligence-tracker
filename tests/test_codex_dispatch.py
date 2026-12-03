"""Tests for codex_dispatch.py: dormant flag, PR cap, hold, once-per-brief marker."""
import datetime
import importlib.util
import tempfile
import unittest
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "./codex_dispatch.py"
_spec = importlib.util.spec_from_file_location("codex_dispatch", _SRC)
cd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cd)

B1 = ("01-a.md", "# Brief 1\nTodo: dk-forge/todo#10. Read RULES.md.")
B2 = ("02-b.md", "# Brief 2\nTodo: dk-forge/todo#20.")
B3 = ("03-c.md", "# Brief 3\nHold: waits for #5139.\nTodo: dk-forge/todo#30.")


def pr(n, body="", labels=()):
    return {"number": n, "body": body, "title": "", "labels": [{"name": l} for l in labels]}


class Choose(unittest.TestCase):
    def test_picks_first_ready_brief(self):
        self.assertEqual(cd.choose([B1, B2], [], [], 1, 4)[0], ["01-a.md"])

    def test_skips_held_brief(self):
        self.assertEqual(cd.choose([B3, B2], [], [], 1, 4)[0], ["02-b.md"])

    def test_skips_brief_with_open_pr(self):
        self.assertEqual(cd.choose([B1, B2], [pr(1, "Closes dk-forge/todo#10")], [], 1, 4)[0], ["02-b.md"])

    def test_requests_each_brief_once(self):
        c = [{"body": cd.marker("01-a.md"), "user": {"login": cd.BOT}}]
        self.assertEqual(cd.choose([B1, B2], [], c, 1, 4)[0], ["02-b.md"])

    def test_forged_marker_from_a_person_does_not_count(self):
        c = [{"body": cd.marker("01-a.md"), "user": {"login": "someone"}}]
        self.assertEqual(cd.choose([B1], [], c, 1, 4)[0], ["01-a.md"])

    def test_stops_at_the_pr_cap_but_hold_prs_do_not_count(self):
        prs = [pr(i) for i in range(4)]
        self.assertEqual(cd.choose([B1], prs, [], 1, 4)[0], [])
        prs[0] = pr(0, labels=["hold"])
        self.assertEqual(cd.choose([B1], prs, [], 1, 4)[0], ["01-a.md"])

    def test_cap_is_four_for_trackers(self):
        self.assertEqual(cd.pr_cap(datetime.date(2026, 12, 3)), 4)


class Run(unittest.TestCase):
    def test_dormant_without_the_flag_makes_no_calls(self):
        def boom(*a, **k):
            raise AssertionError("must not call GitHub")
        self.assertEqual(cd.run({}, get_all=boom, post=boom), "dormant")
        self.assertEqual(cd.run({"CODEX_DISPATCH_ENABLED": "false"}, get_all=boom, post=boom), "dormant")

    def test_posts_one_comment_when_enabled(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "01-a.md").write_text(B1[1])
            (Path(d) / "02-b.md").write_text(B2[1])
            posted = []
            env = {"CODEX_DISPATCH_ENABLED": "true", "GITHUB_REPOSITORY": "o/r", "GH_TOKEN": "t",
                   "CODEX_DISPATCH_ISSUE": "7", "DRY_RUN": "false"}
            res = cd.run(env, get_all=lambda u, t: [], post=lambda u, t, b: posted.append((u, b)),
                         queue=Path(d))
            self.assertEqual(res, "posted")
            self.assertEqual(len(posted), 1)
            self.assertTrue(posted[0][1].startswith("@codex"))
            self.assertIn(cd.marker("01-a.md"), posted[0][1])

    def test_dry_run_posts_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "01-a.md").write_text(B1[1])
            env = {"CODEX_DISPATCH_ENABLED": "true", "GITHUB_REPOSITORY": "o/r", "GH_TOKEN": "t",
                   "CODEX_DISPATCH_ISSUE": "7", "DRY_RUN": "true"}
            def boom(*a, **k):
                raise AssertionError("dry run must not post")
            self.assertEqual(cd.run(env, get_all=lambda u, t: [], post=boom, queue=Path(d)), "dry")


if __name__ == "__main__":
    unittest.main()
