"""Links the host paced (403/429) get one slow second pass; whatever is still
paced stays listed as UNKNOWN, a recovered link is dropped, a real 404 is broken."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import finish_line as fl  # noqa: E402


def test_second_pass_sorts_paced_links_into_ok_still_and_broken():
    answers = {"a": 200, "b": 429, "c": 404, "d": 403}
    slept = []
    unverified = [(k, 429, "src") for k in answers]
    still, broken, ok = fl.retry_unverified(unverified, lambda u: (answers[u], ""), pause=60, spacing=3,
                                            sleep=slept.append)
    assert [u for u, _, _ in ok] == ["a"]
    assert sorted(u for u, _, _ in still) == ["b", "d"]
    assert [u for u, _, _ in broken] == ["c"]
    assert slept[0] == 60 and slept.count(3) == 4   # one long pause, then paced requests


def test_nothing_to_retry_sends_nothing_and_does_not_wait():
    slept = []
    assert fl.retry_unverified([], lambda u: (200, ""), sleep=slept.append) == ([], [], [])
    assert slept == []


def test_a_recovered_page_returns_its_html_for_the_crawl_state():
    bodies = {}
    still, broken, ok = fl.retry_unverified([("p", 429, "src")], lambda u: (200, "<html>real</html>"),
                                            pause=0, spacing=0, sleep=lambda s: None, bodies=bodies)
    assert [u for u, _, _ in ok] == ["p"] and bodies == {"p": "<html>real</html>"}
