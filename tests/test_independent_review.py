import unittest

import independent_review as ir

H = "a" * 40
OTHER = "b" * 40


def pr(ref="codex/x", body="", draft=False, sha=H):
    return {"head": {"sha": sha, "ref": ref}, "body": body, "draft": draft}


def stamp(verdict="approved", reviewer="claude:session_B", sha=H, assoc="OWNER", author=""):
    a = f" author={author}" if author else ""
    return {"author_association": assoc,
            "body": f"<!-- independent-review:v1 sha={sha} verdict={verdict} reviewer={reviewer}{a} -->"}


class IndependentReview(unittest.TestCase):
    def test_any_provider_may_review_another_providers_work(self):
        for ref, reviewer in (("codex/a", "claude:s1"), ("claude/a", "codex"),
                              ("chatgpt/a", "claude"), ("codex/a", "chatgpt")):
            with self.subTest(ref=ref, reviewer=reviewer):
                self.assertEqual(ir.evaluate(pr(ref), [stamp(reviewer=reviewer)])[0], "success")

    def test_claude_is_not_required(self):
        self.assertEqual(ir.evaluate(pr("claude/a", "claude.ai/code/session_A"), [stamp(reviewer="codex")])[0], "success")
        self.assertEqual(ir.evaluate(pr("codex/a"), [stamp(reviewer="chatgpt")])[0], "success")

    def test_the_author_cannot_review_its_own_work(self):
        self.assertEqual(ir.evaluate(pr("codex/a"), [stamp(reviewer="codex")])[0], "failure")
        self.assertEqual(ir.evaluate(pr("claude/a"), [stamp(reviewer="claude")])[0], "failure")

    def test_same_provider_needs_two_known_different_sessions(self):
        body = "https://claude.ai/code/session_A"
        self.assertEqual(ir.evaluate(pr("claude/a", body), [stamp(reviewer="claude:session_A")])[0], "failure")
        self.assertEqual(ir.evaluate(pr("claude/a", body), [stamp(reviewer="claude:session_B")])[0], "success")

    def test_a_stamp_for_an_older_head_is_ignored(self):
        self.assertEqual(ir.evaluate(pr(), [stamp(sha=OTHER)])[0], "pending")

    def test_untrusted_commenters_do_not_count(self):
        self.assertEqual(ir.evaluate(pr(), [stamp(assoc="NONE")])[0], "pending")
        self.assertEqual(ir.evaluate(pr(), [stamp(assoc="CONTRIBUTOR")])[0], "pending")

    def test_latest_stamp_wins_and_changes_requested_blocks(self):
        self.assertEqual(ir.evaluate(pr(), [stamp(), stamp("changes-requested")])[0], "failure")
        self.assertEqual(ir.evaluate(pr(), [stamp("changes-requested"), stamp()])[0], "success")

    def test_drafts_wait(self):
        self.assertEqual(ir.evaluate(pr(draft=True), [stamp()])[0], "pending")

    def test_legacy_claude_stamp_still_counts_for_a_codex_pr(self):
        legacy = {"author_association": "OWNER", "body": f"<!-- claude-review:v1 sha={H} verdict=approved -->"}
        self.assertEqual(ir.evaluate(pr("codex/a"), [legacy])[0], "success")
        self.assertEqual(ir.evaluate(pr("claude/a"), [legacy])[0], "failure")

    def test_unknown_author_needs_a_marker_or_a_claimed_author(self):
        self.assertEqual(ir.evaluate(pr("feature/x"), [stamp()])[0], "pending")
        self.assertEqual(ir.evaluate(pr("feature/x", "<!-- author-agent: codex -->"), [stamp()])[0], "success")
        self.assertEqual(ir.evaluate(pr("feature/x"), [stamp(author="codex")])[0], "success")
        self.assertEqual(ir.evaluate(pr("feature/x"), [stamp(reviewer="codex", author="codex")])[0], "failure")

    def test_a_marker_quoted_in_prose_is_inert(self):
        quoted = {"author_association": "OWNER",
                  "body": "Review notes.\n\nTo approve write <!-- independent-review:v1 sha=" + H +
                          " verdict=approved reviewer=claude:s9 -->"}
        self.assertEqual(ir.evaluate(pr(), [quoted])[0], "pending")
        fenced = {"author_association": "OWNER",
                  "body": "```\n<!-- independent-review:v1 sha=" + H + " verdict=approved reviewer=claude:s9 -->\n```"}
        self.assertEqual(ir.evaluate(pr(), [fenced])[0], "pending")

    def test_two_leading_markers_both_count(self):
        both = {"author_association": "OWNER",
                "body": f"<!-- independent-review:v1 sha={H} verdict=approved reviewer=claude:s9 -->\n"
                        f"<!-- claude-review:v1 sha={H} verdict=approved -->\nbody"}
        self.assertEqual(ir.evaluate(pr("codex/x"), [both])[0], "success")

    def test_no_stamp_is_pending(self):
        self.assertEqual(ir.evaluate(pr(), [])[0], "pending")

    def test_a_later_changes_requested_beats_an_earlier_legacy_approval(self):
        both = {"author_association": "OWNER",
                "body": f"<!-- claude-review:v1 sha={H} verdict=approved -->\n"
                        f"<!-- independent-review:v1 sha={H} verdict=changes-requested reviewer=claude:s9 -->"}
        self.assertEqual(ir.evaluate(pr("codex/x"), [both])[0], "failure")
        reverse = {"author_association": "OWNER",
                   "body": f"<!-- independent-review:v1 sha={H} verdict=changes-requested reviewer=claude:s9 -->\n"
                           f"<!-- claude-review:v1 sha={H} verdict=approved -->"}
        self.assertEqual(ir.evaluate(pr("codex/x"), [reverse])[0], "success")

    def test_a_claude_branch_without_a_session_uses_the_stamps_author_session(self):
        author_s = "claude:session_A"
        self.assertEqual(ir.evaluate(pr("claude/x"), [stamp(reviewer="claude:session_B", author=author_s)])[0], "success")
        self.assertEqual(ir.evaluate(pr("claude/x"), [stamp(reviewer="claude:session_A", author=author_s)])[0], "failure")
        self.assertEqual(ir.evaluate(pr("claude/x"), [stamp(reviewer="claude:session_B")])[0], "failure")


if __name__ == "__main__":
    unittest.main()
