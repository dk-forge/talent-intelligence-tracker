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
    for reader, expected in (("1.2.3", "wait"), ("", "wait"), ("1.2.4", "ok")):
        def page(req, timeout):
            version = reader if req.full_url == pr.LIVE_URL else "1.2.4"
            if not version:
                raise OSError("reader unavailable")
            return BytesIO(f'/plugins/talent-intelligence-tracker/a.css?ver={version}'.encode())

        monkeypatch.setattr(pr.urllib.request, "urlopen", page)
        assert pr.main() == 0
        assert f"deploy-reconcile: {expected}:" in capsys.readouterr().out
