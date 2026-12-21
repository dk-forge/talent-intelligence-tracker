import unittest
from pathlib import Path

import plugin_deploy_reconcile as pr


def test_equal_versions_do_nothing():
    assert pr.decide("1.2.3", {"1.2.3"}, True, 0, False)[0] == "ok"


def test_a_newer_main_with_green_tests_deploys():
    assert pr.decide("1.2.4", {"1.2.3"}, True, 0, False)[0] == "deploy"


def test_never_deploys_on_red_unknown_or_running():
    assert pr.decide("1.2.4", {"1.2.3"}, False, 0, False)[0] == "wait"
    assert pr.decide("1.2.4", {"1.2.3"}, None, 0, False)[0] == "wait"
    assert pr.decide("1.2.4", {"1.2.3"}, True, 0, True)[0] == "wait"


def test_an_unreadable_live_page_is_a_wait_not_a_deploy():
    assert pr.decide("1.2.4", set(), True, 0, False)[0] == "wait"


def test_two_failed_attempts_alert_instead_of_looping():
    assert pr.decide("1.2.4", {"1.2.3"}, True, 1, False)[0] == "deploy"
    assert pr.decide("1.2.4", {"1.2.3"}, True, 2, False)[0] == "alert"


def test_mixed_live_versions_do_not_count_as_deployed():
    assert pr.decide("1.2.4", {"1.2.3", "1.2.4"}, True, 0, False)[0] == "deploy"


def test_version_parsing():
    assert pr.main_version("define('TIT_VERSION', '1.122.36');") == "1.122.36"
    html = '<link href="/blog/wp-content/plugins/talent-intelligence-tracker/assets/a.css?ver=1.122.36.1797416432"><script src="/plugins/talent-intelligence-tracker/assets/signup.css?ver=1.122.36">'
    assert pr.live_versions(html) == {"1.122.36"}
    assert pr.main_version("nothing") is None


def test_failed_deploys_count_toward_the_limit():
    # three finished attempts, however they ended, must alert rather than redeploy
    assert pr.decide("1.2.4", {"1.2.3"}, True, 2, False)[0] == "alert"
    assert pr.decide("1.2.4", {"1.2.3"}, True, 3, False)[0] == "alert"


def test_a_moved_main_is_never_deployed_on_the_old_commits_tests():
    assert pr.main_moved("a" * 40, "b" * 40) is True
    assert pr.main_moved("a" * 40, "a" * 40) is False


def test_reconcile_checks_the_reader_before_reporting_success(monkeypatch, capsys):
    from io import BytesIO

    monkeypatch.setenv("GITHUB_REPOSITORY", "test/tit")
    def api(*args):
        assert "POST" not in args
        if args[-1].endswith("/commits/main"):
            return '{"sha":"abcd"}'
        if "/contents/" in args[-1]:
            return "define('TIT_VERSION', '1.2.4');"
        return '{"workflow_runs":[]}'

    monkeypatch.setattr(pr, "_gh", api)
    sleeps = []
    monkeypatch.setattr("time.sleep", sleeps.append)
    for reader, expected in (("1.2.3", "wait"), ("", "wait"), ("1.2.4", "ok")):
        samples = iter([reader, "1.2.4"])
        sleeps.clear()
        def page(req, timeout):
            version = next(samples) if req.full_url == pr.LIVE_URL else "1.2.4"
            if not version:
                raise OSError("reader unavailable")
            return BytesIO(f'/plugins/talent-intelligence-tracker/a.css?ver={version}'.encode())

        monkeypatch.setattr(pr.urllib.request, "urlopen", page)
        assert pr.main() == 0
        output = capsys.readouterr().out
        assert f"deploy-reconcile: {expected}:" in output
        assert output.count("deploy-reconcile: ok:") == 1
        assert sleeps == ([30] if expected == "wait" else [])


def test_persistent_reader_problem_fails_for_ci_alert_without_dispatch(monkeypatch, capsys):
    from io import BytesIO

    monkeypatch.setenv("GITHUB_REPOSITORY", "test/tit")

    def api(*args):
        assert "POST" not in args
        if args[-1].endswith("/commits/main"):
            return '{"sha":"abcd"}'
        if "/contents/" in args[-1]:
            return "define('TIT_VERSION', '1.2.4');"
        return '{"workflow_runs":[]}'

    monkeypatch.setattr(pr, "_gh", api)
    for problem in ("stale", "unavailable", "missing"):
        sleeps, reads = [], []
        monkeypatch.setattr("time.sleep", sleeps.append)

        def page(req, timeout):
            if req.full_url != pr.LIVE_URL:
                return BytesIO(b"/plugins/talent-intelligence-tracker/a.css?ver=1.2.4")
            reads.append(req.full_url)
            if problem == "unavailable":
                raise OSError("reader unavailable")
            if problem == "missing":
                return BytesIO(b"no plugin")
            return BytesIO(b"/plugins/talent-intelligence-tracker/a.css?ver=1.2.3")

        monkeypatch.setattr(pr.urllib.request, "urlopen", page)
        assert pr.main() == 1
        output = capsys.readouterr().out
        assert "deploy-reconcile: ok:" not in output
        assert "::error::" in output
        assert sleeps == [30, 30]
        assert reads == [pr.LIVE_URL] * 3


class DeployReceiverTests(unittest.TestCase):
    """Run the actual Python workflow step offline, never an upload."""
    SHA = "a" * 40

    def setUp(self):
        import yaml
        wf = Path(pr.__file__).resolve().parents[0] / ".github/workflows/deploy-plugin.yml"
        workflow = yaml.safe_load(wf.read_text())
        jobs = workflow["jobs"]
        self.assertEqual(jobs["deploy"]["needs"], "verify-revision")
        self.assertIn("expected_sha", workflow[True]["workflow_dispatch"]["inputs"])
        step = jobs["verify-revision"]["steps"][0]
        self.assertEqual(step["shell"], "python")
        self.assertIn("inputs.expected_sha", step["env"]["EXPECTED_SHA"])
        self.step_env = step["env"]
        self.code = compile(step["run"], str(wf), "exec")

    def check_receiver(self, runs, *, sha=SHA, expected=SHA, actor="github-actions[bot]",
                       event="workflow_dispatch", current=SHA, token="fixture"):
        import json
        from io import BytesIO
        from unittest.mock import patch

        env = dict(GH_TOKEN=token, GITHUB_REPOSITORY="org/repo", GITHUB_SHA=sha, EXPECTED_SHA=expected,
                   GITHUB_EVENT_NAME=event, GITHUB_ACTOR=actor, GITHUB_REF="refs/heads/main")
        with patch.dict(pr.os.environ, env), patch("urllib.request.urlopen") as fetch:
            fetch.side_effect = [
                BytesIO(json.dumps({"workflow_runs": runs}).encode()),
                BytesIO(json.dumps({"object": {"sha": current}}).encode()),
            ]
            exec(self.code, {})
            for call in fetch.call_args_list:
                req = call.args[0]
                self.assertEqual(req.host, "api.github.com")
                self.assertEqual(req.unredirected_hdrs.get("Authorization"), "Bearer fixture")
            if fetch.call_count > 1:
                self.assertEqual(fetch.call_args.args[0].full_url,
                                 "https://api.github.com/repos/org/repo/git/ref/heads/main")
            return fetch.call_count

    def test_missing_token_cannot_fall_back_to_anonymous_reads(self):
        with self.assertRaisesRegex(SystemExit, "Missing GitHub token"):
            self.check_receiver([], token="")

    def test_verification_uses_the_workflow_token(self):
        self.assertEqual(self.step_env.get("GH_TOKEN"), "${{ github.token }}")

    def test_delayed_green_deploy_cannot_replace_newer_main(self):
        green = dict(head_sha=self.SHA, head_branch="main", status="completed", conclusion="success")
        for tip in ("b" * 40, None):
            with self.subTest(tip=tip), self.assertRaisesRegex(SystemExit, "current main"):
                self.check_receiver([green], current=tip)
        self.assertEqual(self.check_receiver([], actor="maintainer", expected="", current="b" * 40), 0)


    def test_tip_moves_after_final_read(self):
        with self.assertRaisesRegex(SystemExit, "differs"):
            self.check_receiver([], sha="b" * 40)

    def test_no_automatic_fallback_to_manual(self):
        with self.assertRaises(SystemExit):
            self.check_receiver([], expected="")
        self.assertEqual(self.check_receiver([], expected="", actor="maintainer"), 0)

    def test_only_latest_success_on_exact_sha_can_deploy(self):
        ok = dict(head_sha=self.SHA, head_branch="main", status="completed", conclusion="success")
        self.assertEqual(self.check_receiver([ok]), 2)
        for bad in ([], [dict(ok, head_sha="b"*40)], [dict(ok, head_branch="other")],
                    [dict(ok, status="in_progress", conclusion=None), ok],
                    [dict(ok, conclusion="failure"), ok], [dict(ok, conclusion="cancelled")]):
            with self.subTest(bad=bad), self.assertRaises(SystemExit):
                self.check_receiver(bad)


def test_dispatch_includes_the_tested_sha(monkeypatch):
    from io import BytesIO
    calls = []
    def api(*args):
        calls.append(args)
        if args[-1].endswith("/commits/main"):
            return '{"sha":"abcd"}'
        if "/contents/" in args[-1]:
            return "define('TIT_VERSION', '1.2.4');"
        if "tests.yml" in args[-1]:
            return '{"workflow_runs":[{"status":"completed","conclusion":"success"}]}'
        return '{"workflow_runs":[]}'

    monkeypatch.setenv("GITHUB_REPOSITORY", "test/tit")
    monkeypatch.setattr(pr, "_gh", api)
    monkeypatch.setattr(pr.urllib.request, "urlopen",
                        lambda *a, **k: BytesIO(b'/plugins/talent-intelligence-tracker/a.css?ver=1.2.3'))
    assert pr.main() == 0
    assert "inputs[expected_sha]=abcd" in calls[-1]
    assert "inputs[dry_run]=false" in calls[-1]


def test_trusted_main_tests_wake_reconciliation_without_loading_trigger_code():
    import yaml
    root = Path(pr.__file__).resolve().parent / ".github/workflows"
    wf = yaml.safe_load((root / "plugin-deploy-reconcile.yml").read_text())
    tests = yaml.safe_load((root / "tests.yml").read_text())
    assert wf[True]["workflow_run"] == {
        "workflows": [tests["name"]], "types": ["completed"], "branches": ["main"],
    }
    job = wf["jobs"]["reconcile"]
    assert " ".join(job["if"].split()) == (
        "github.event_name != 'workflow_run' || "
        "(github.event.workflow_run.conclusion == 'success' && "
        "github.event.workflow_run.head_repository.full_name == github.repository && "
        "github.event.workflow_run.head_sha == github.sha && "
        "contains(fromJSON('[\"push\",\"schedule\",\"workflow_dispatch\"]'), github.event.workflow_run.event))"
    )
    assert job["steps"][0] == {"uses": "actions/checkout@v4"}
    assert [step.get("run") for step in job["steps"]] == [None, "python3 plugin_deploy_reconcile.py"]
