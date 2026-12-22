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



class HostedReview(unittest.TestCase):
    def evaluate(self, comments, permission):
        import json
        from unittest.mock import patch

        def api(*args):
            if "--paginate" in args:
                self.assertIn("user", args[-1])
                return "\n".join(json.dumps(c) for c in comments)
            self.assertEqual(args, ("repos/org/project/collaborators/alice/permission",))
            if isinstance(permission, Exception):
                raise permission
            return json.dumps(permission)

        with patch.object(ir, "_api", side_effect=api):
            return ir.hosted_verdict("org/project", "42", pr())[0]

    user = {"login": "alice", "id": 17, "type": "User"}
    writer = {"permission": "write", "user": user}

    def test_verified_writer_with_hidden_membership(self):
        review = dict(stamp(assoc="NONE"), user=self.user)
        self.assertEqual(self.evaluate([review], self.writer), "success")
        own = dict(stamp(assoc="NONE", reviewer="codex"), user=self.user)
        self.assertEqual(self.evaluate([own], self.writer), "failure")
        block = dict(stamp("changes-requested", assoc="NONE"), user=self.user)
        self.assertEqual(self.evaluate([stamp(), block], self.writer), "failure")

    def test_unverified_login_and_read_only_access_do_not_approve(self):
        review = dict(stamp(assoc="NONE"), user=self.user)
        for permission in (dict(self.writer, permission="read"),
                           dict(self.writer, user=dict(self.user, id=23)),
                           dict(self.writer, user=dict(self.user, login="other"))):
            with self.subTest(permission=permission):
                self.assertEqual(self.evaluate([review], permission), "pending")

    def test_unknown_permission_cannot_resurrect_an_earlier_approval(self):
        unknown = dict(stamp("changes-requested", assoc="NONE"), user=self.user)
        self.assertEqual(self.evaluate([stamp(), unknown], ir.subprocess.CalledProcessError(1, "gh")), "pending")

    def test_a_failed_comment_listing_is_pending_not_a_crash(self):
        from unittest.mock import patch

        def api(*args):
            raise ir.subprocess.CalledProcessError(1, "gh")

        with patch.object(ir, "_api", side_effect=api):
            self.assertEqual(ir.hosted_verdict("org/project", "42", pr())[0], "pending")

    def test_no_permission_lookup_for_old_stamps_prose_bots_or_known_members(self):
        comments = [dict(stamp(assoc="NONE", sha=OTHER), user=self.user),
                    dict(stamp(assoc="NONE"), user=self.user, body="quoted " + stamp()["body"]),
                    dict(stamp(assoc="NONE"), user=dict(self.user, type="Bot")),
                    dict(stamp(assoc="NONE"), user=dict(self.user, login="../alice"))]
        self.assertEqual(self.evaluate(comments, AssertionError()), "pending")
        self.assertEqual(self.evaluate(comments + [stamp()], AssertionError()), "success")


if __name__ == "__main__":
    unittest.main()
