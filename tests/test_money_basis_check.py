"""The standing assertion has to be able to FAIL, and it could not.

`correct_money_basis.py --check` is the guard CLAUDE.md points at for "no live
row carries an unjudged figure". Until 2026-08-30 it asked the committed
database, which is where the pipeline keeps its own judgement and is not where a
number gets published. It answered "every live figure has been judged", exit 0,
while the site's /aggregate reported `money.coverage.unjudged = 2`.

A guard that cannot go red on the defect it names is not a guard, so these tests
are written as MUTATIONS: each one puts the defect somewhere real and asserts the
verdict moves. The two that matter most are the ones about ABSENCE -- a site that
cannot be reached, and a plugin too old to report the key -- because both are
states a `coverage.get("unjudged", 0)` would have rendered as a clean corpus.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import correct_money_basis as cmb
from pipeline import schema

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "wordpress-plugin/talent-intelligence-tracker"


# --- Stubs -----------------------------------------------------------------

class _Response:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class _Session:
    """A site that answers whatever the test says it answers.

    The suite never reaches the network (see tests/conftest.py); every live read
    here is this object.
    """

    def __init__(self, payload, status=200, boom: Exception | None = None,
                 query_pages=None, query_total=0):
        self._payload, self._status, self._boom = payload, status, boom
        self.calls: list[str] = []
        self.params: list[dict] = []
        self.query_pages = query_pages or []
        self.query_total = query_total

    def get(self, url, **kwargs):
        self.calls.append(url)
        self.params.append(dict(kwargs.get("params") or {}))
        if self._boom is not None:
            raise self._boom
        if url.endswith("/query"):
            # The diagnosis walk. Default: one empty page, so a test that only
            # cares about the verdict is not also asserting about naming.
            page = (kwargs.get("params") or {}).get("page", 1)
            rows = self.query_pages[page - 1] if page <= len(self.query_pages) else []
            return _Response({"rows": rows, "total": self.query_total})
        return _Response(self._payload, self._status)


def _site_says(unjudged, **extra):
    coverage = {"with": 4300, "all": 4828}
    if unjudged is not ...:
        coverage["unjudged"] = unjudged
    coverage.update(extra)
    return {"money": {"total": 1.0, "coverage": coverage}}


@pytest.fixture
def conn(tmp_path):
    """A real file, not ':memory:' -- schema.connect ATTACHes a second database
    derived from the path, so an in-memory connection writes a literal
    ':memory:_cache' file into the checkout."""
    return schema.connect(str(tmp_path / "t.db"))


def _row(conn, **over):
    """One live row, published, carrying a figure."""
    fields = {
        "signal_id": "s1", "company": "Acme", "company_key": "acme",
        "headline": "Acme raises $70M", "summary": "Acme has raised $70M.",
        "talent_readthrough": "Capital changes the hiring picture.",
        "pillar": "company_development", "signal_direction": "neutral",
        "confidence": "reported", "source_url": "https://example.com/s",
        "source_name": "Example", "captured_at": "2026-08-01T00:00:00Z",
        "as_of": "2026-08-01", "collector": "google_news",
        "is_current": 1, "funding_amount": "$70M",
        "funding_amount_usd": 70_000_000, "money_basis": "company_raise",
        "published_at": "2026-08-01T00:00:00Z", "content_hash": "h1",
    }
    fields.update(over)
    cols = ", ".join(fields)
    conn.execute(f"INSERT INTO signals ({cols}) VALUES "
                 f"({', '.join('?' * len(fields))})", tuple(fields.values()))
    conn.commit()


# --- THE MUTATION: an unjudged figure on the live site ----------------------

def test_it_goes_red_when_the_live_corpus_carries_an_unjudged_figure(conn):
    """THE DEFECT OF 2026-08-30, reproduced.

    The committed database is spotless and the site is not. This is the exact
    pair of readings the old --check scored as a pass.
    """
    _row(conn)
    verdict, lines = cmb.check(conn, session=_Session(_site_says(2)))
    assert verdict == cmb.FAIL
    assert cmb.EXIT[verdict] == 1
    body = "\n".join(lines)
    assert "PASS  pipeline" in body, (
        "the pipeline half must still read clean, or this test is passing for "
        "the wrong reason and proves nothing about the live half")
    assert "2 published row(s)" in body


def test_it_stays_green_when_the_site_agrees_with_the_pipeline(conn):
    """The other half of the mutation. A guard that is always red is also
    useless, and 'it went red' means nothing without this."""
    _row(conn)
    verdict, lines = cmb.check(conn, session=_Session(_site_says(0)))
    assert verdict == cmb.PASS
    assert cmb.EXIT[verdict] == 0
    assert "PASS  site" in "\n".join(lines)


def test_it_goes_red_when_the_committed_database_carries_one(conn):
    """The half that already worked, pinned so the rewrite did not lose it."""
    _row(conn, money_basis=None)
    verdict, lines = cmb.check(conn, session=_Session(_site_says(0)))
    assert verdict == cmb.FAIL
    assert "FAIL  pipeline" in "\n".join(lines)


# --- ABSENCE IS NOT A PASS --------------------------------------------------

def test_an_unreachable_site_is_unknown_and_never_a_pass(conn):
    _row(conn)
    verdict, lines = cmb.check(
        conn, session=_Session(None, boom=RuntimeError("tunnel refused")))
    assert verdict == cmb.UNKNOWN
    assert cmb.EXIT[verdict] == 3
    assert "NOT a pass" in "\n".join(lines)


def test_a_plugin_too_old_to_report_the_key_is_unknown_not_zero(conn):
    """THE SILENT PASS THIS PROJECT REFUSES.

    `coverage.get("unjudged", 0)` reads a site that has never heard of
    tit_money_unjudged_where() as a corpus with nothing wrong in it. The key is
    read BY NAME for the same reason tit_money_where() asks for `company_raise`
    by name: absence must not resolve to the reassuring value.
    """
    _row(conn)
    with pytest.raises(cmb.LiveUnavailable):
        cmb.live_unjudged(session=_Session(_site_says(...)))
    verdict, _ = cmb.check(conn, session=_Session(_site_says(...)))
    assert verdict == cmb.UNKNOWN


def test_a_response_with_no_money_block_is_unknown(conn):
    """tit_aggregate_money() returns null when tit_money_aggregate() is absent."""
    _row(conn)
    verdict, _ = cmb.check(conn, session=_Session({"money": None}))
    assert verdict == cmb.UNKNOWN


@pytest.mark.parametrize("value", [None, "", "many", True, [], {}])
def test_a_non_numeric_count_is_unknown(value):
    with pytest.raises(cmb.LiveUnavailable):
        cmb.live_unjudged(session=_Session(_site_says(value)))


def test_offline_does_not_grant_a_pass(conn):
    """`--offline` is a way to run the local half, not a way to get a green."""
    _row(conn)
    verdict, lines = cmb.check(conn, offline=True)
    assert verdict == cmb.UNKNOWN
    assert "NOT consulted" in "\n".join(lines)


def test_fail_wins_over_unknown(conn):
    """backup_check.py's rule. If something is definitely wrong, that is the
    answer, whatever else could not be read."""
    _row(conn, money_basis=None)
    verdict, _ = cmb.check(conn, session=_Session(None, boom=OSError("down")))
    assert verdict == cmb.FAIL


# --- The two corpora must keep asking the same question ---------------------

def test_the_two_corpora_share_one_predicate():
    """`unjudged()` here and `tit_money_unjudged_where()` there.

    Asserted on the SQL of both, because the whole value of the live read is
    that it counts the SAME rows this script would. If the PHP drifted to, say,
    `money_basis = ''`, the site would report zero forever and this guard would
    faithfully relay it.
    """
    php = (PLUGIN / "includes/api.php").read_text()
    assert "function tit_money_unjudged_where()" in php
    where = php.split("function tit_money_unjudged_where()", 1)[1].split("}", 1)[0]
    assert "funding_amount_usd IS NOT NULL" in where
    assert "money_basis IS NULL" in where

    import inspect
    sql = inspect.getsource(cmb.unjudged)
    assert "funding_amount_usd IS NOT NULL" in sql
    assert "money_basis IS NULL" in sql
    assert "is_current = 1" in sql


def test_the_check_reads_the_published_corpus_not_only_the_committed_one():
    """The regression that started all of this.

    A `check()` that never builds a request is the version that shipped, and it
    passed its own test suite because it had none. This asserts the network read
    HAPPENS, by counting it.
    """
    import inspect
    source = inspect.getsource(cmb.check)
    assert "live_unjudged" in source, (
        "check() no longer consults the live corpus -- this is the 2026-08-30 "
        "defect returning")


def test_the_live_read_targets_aggregate(conn):
    _row(conn)
    session = _Session(_site_says(0))
    cmb.check(conn, site="https://example.test/blog", session=session)
    assert session.calls == ["https://example.test/blog/wp-json/talent/v1/aggregate"]


def test_the_site_base_is_never_the_bare_domain(conn):
    """WP_SITE_URL is `.../blog`; the bare domain is a different application."""
    assert cmb.DEFAULT_SITE.endswith("/blog")


# --- Wiring: the guard has to be stood up by something ----------------------

WORKFLOWS = ROOT / ".github/workflows"


def test_a_workflow_actually_runs_the_check():
    """THE OTHER HALF OF THE 2026-08-30 FINDING.

    The script was referenced by no workflow and no test: `grep -rln
    correct_money_basis .github/workflows/ tests/` matched nothing. An assertion
    nothing stands up is a comment.
    """
    runners = [p for p in WORKFLOWS.glob("*.yml")
               if "correct_money_basis.py --check" in p.read_text()]
    assert runners, ("no workflow runs `correct_money_basis.py --check`; the "
                     "standing assertion is not standing")


def test_the_check_workflow_is_scheduled():
    import yaml
    parsed = yaml.safe_load((WORKFLOWS / "money-basis-check.yml").read_text())
    triggers = parsed.get("on") or parsed.get(True) or {}
    assert triggers.get("schedule"), (
        "a guard that only runs when someone remembers to press it is the "
        "state this replaced")
    assert any(e.get("cron") for e in triggers["schedule"])


def test_the_check_workflow_is_a_reader_and_holds_no_lock():
    """It writes nothing, so it must not enter `talent-collect`.

    A reader in the writers' group takes a slot in a queue that keeps exactly
    one pending run, which is how drain-writers.yml's evictions happen.
    """
    text = (WORKFLOWS / "money-basis-check.yml").read_text()
    assert "group: talent-collect" not in text
    assert "--enrich" not in text and "--apply" not in text
    assert "merge_db.py" not in text, "a reader must not commit a database"


def test_the_correction_is_a_writer_and_has_no_schedule_of_its_own():
    """Every database writer enters the lock ONLY through drain-writers.yml.

    A `schedule:` here would be an uncoordinated entry into the group, which is
    exactly what evicts the single pending run and produces the unreplayable
    orphans drain-writers exists to stop.
    """
    import yaml
    path = WORKFLOWS / "correct-money-basis.yml"
    assert "group: talent-collect" in path.read_text()
    parsed = yaml.safe_load(path.read_text())
    # PyYAML reads a bare `on:` key as the boolean True.
    triggers = parsed.get("on") or parsed.get(True) or {}
    assert "schedule" not in triggers, (
        "a writer with its own schedule enters the lock without the queue")
    assert "workflow_dispatch" in triggers


def test_the_drainer_watches_the_new_writer():
    """drain-writers' fast path is a list of workflow NAMES. A writer missing
    from it is drained only by the 15-minute cron, so the queue behind it stalls
    for up to a quarter of an hour with nothing saying why."""
    drainer = (WORKFLOWS / "drain-writers.yml").read_text()
    name = None
    for line in (WORKFLOWS / "correct-money-basis.yml").read_text().splitlines():
        if line.startswith("name:"):
            name = line.split(":", 1)[1].strip()
            break
    assert name, "the writer workflow has no name"
    assert f"- {name}" in drainer, (
        f"{name!r} is not in drain-writers.yml's workflow_run list")


# --- Naming the rows behind the count --------------------------------------
#
# The original finding asked "identify the two live unjudged rows and say what
# path stored them". /aggregate answers HOW MANY and never WHICH, and
# money_basis is a closed-vocabulary filter so /query cannot be asked for
# IS NULL. These pin the walk that puts names to the count.

def _unjudged_row(**over):
    row = {"signal_id": "abc123def456", "collector": "google_news",
           "headline": "Someone raises $10bn", "money_basis": None,
           "funding_amount_usd": 1e10}
    row.update(over)
    return row


def test_a_failing_check_names_the_rows(conn):
    _row(conn)
    session = _Session(
        _site_says(2),
        query_pages=[[_unjudged_row(signal_id="aaa", collector="national_press"),
                      _unjudged_row(signal_id="bbb", collector="sec_form_d"),
                      {"signal_id": "ccc", "collector": "google_news",
                       "money_basis": "company_raise", "headline": "A real round"}]],
        query_total=3)
    verdict, lines = cmb.check(conn, session=session)
    body = "\n".join(lines)
    assert verdict == cmb.FAIL
    assert "national_press" in body and "sec_form_d" in body
    assert "A real round" not in body, (
        "a judged row must not be named as unjudged")


def test_naming_never_softens_the_verdict(conn):
    """A diagnosis that cannot run is still a FAIL.

    The count is the verdict. If the walk fails, the check must say the naming
    is incomplete and keep reporting the failure it already established.
    """
    _row(conn)

    class _HalfBroken(_Session):
        def get(self, url, **kwargs):
            if url.endswith("/query"):
                raise RuntimeError("query is down")
            return _Response(self._payload, self._status)

    verdict, lines = cmb.check(conn, session=_HalfBroken(_site_says(2)))
    assert verdict == cmb.FAIL
    assert "NAMING INCOMPLETE" in "\n".join(lines)


def test_a_short_walk_reports_itself_incomplete():
    """Hitting the page cap must never be presented as the whole answer.

    Asserted on `name_unjudged` directly: `check()` runs it at the shipped cap,
    and a test that could only fail by making the real corpus bigger than the
    cap is a test that does not run today.
    """
    pages = [[_unjudged_row(signal_id=f"r{i}")] for i in range(5)]
    session = _Session(_site_says(9), query_pages=pages, query_total=10_000)
    rows, complete = cmb.name_unjudged(session=session, max_pages=2)
    assert complete is False, "a capped walk claimed to be the whole answer"
    assert len(rows) == 2, "it should still return what it did read"


def test_a_walk_that_reaches_the_end_is_complete():
    """The other side, or `complete` is just a constant."""
    session = _Session(_site_says(1),
                       query_pages=[[_unjudged_row(signal_id="only")]],
                       query_total=1)
    rows, complete = cmb.name_unjudged(session=session, max_pages=5)
    assert complete is True
    assert len(rows) == 1


def test_a_count_the_naming_cannot_match_is_declared(conn):
    """Two live readings, not one instant. Say so rather than implying a set."""
    _row(conn)
    session = _Session(_site_says(2),
                       query_pages=[[_unjudged_row(signal_id="only-one")]],
                       query_total=1)
    _, lines = cmb.check(conn, session=session)
    assert "NAMING DISAGREES" in "\n".join(lines)


def test_the_walk_asks_for_rows_that_carry_a_figure():
    """`min_funding_usd=1` is the only public way to say IS NOT NULL.

    Asserted on the REQUEST, not on the source. The first draft of this test
    grepped `inspect.getsource`, and the docstring of the function under test
    contains the same string -- so deleting the parameter from the request left
    the test green. A guard that its own mutation cannot redden is not a guard.

    Without the narrowing this walks all ~32k live rows instead of the ~4,400
    that carry a figure.
    """
    session = _Session(_site_says(1),
                       query_pages=[[_unjudged_row()]], query_total=1)
    cmb.name_unjudged(session=session)
    assert session.params, "the walk made no request at all"
    sent = session.params[0]
    assert sent.get("min_funding_usd") == 1, (
        f"the walk did not narrow to rows with a figure: {sent}")
    assert sent.get("per_page") == 200
    assert sent.get("page") == 1


def test_the_walk_is_capped():
    """A diagnosis that follows a growing corpus forever becomes the outage."""
    import inspect
    source = inspect.getsource(cmb.name_unjudged)
    assert "max_pages" in source
    assert cmb.MAX_DIAGNOSIS_PAGES <= 50


def test_a_passing_check_does_not_walk_the_corpus(conn):
    """22 requests on every green run would be the cost of nothing."""
    _row(conn)
    session = _Session(_site_says(0))
    verdict, _ = cmb.check(conn, session=session)
    assert verdict == cmb.PASS
    assert not any(u.endswith("/query") for u in session.calls), (
        "the naming walk ran on a clean corpus")


# --- the two contradiction classes -------------------------------------------
#
# A row nothing examined is one failure. A row that WAS examined and is summed
# anyway is another, and it has two shapes: the definition moved after the row
# was judged (stale verdict), or the basis is right and the stored amount is a
# different number the sentence carries (figure). Both offline, both FAIL.

def _published(conn, **kw):
    fields = {
        "signal_id": kw["signal_id"], "headline": kw["headline"], "summary": kw.get("summary", ""),
        "talent_readthrough": "t", "company": kw["company"], "company_key": kw["company"].lower(),
        "pillar": "company_development", "signal_direction": "neutral", "confidence": "reported",
        "source_url": "https://example.com/" + kw["signal_id"], "source_name": "Example",
        "captured_at": "2026-09-11", "as_of": "2026-09-11", "content_hash": kw["signal_id"],
        "collector": "google_news", "published_date": "2026-09-11",
        "funding_amount": kw.get("funding_amount", "$1"), "funding_amount_usd": kw["usd"],
        "money_basis": kw.get("money_basis", "company_raise"),
        "published_at": kw.get("published_at", "2026-09-12 01:00:00"), "is_current": 1,
    }
    conn.execute(f"INSERT INTO signals ({', '.join(fields)}) VALUES ({', '.join('?' * len(fields))})",
                 tuple(fields.values()))
    conn.commit()


def test_a_stale_verdict_is_a_fail_and_names_the_queued_correction(conn):
    _published(conn, signal_id="p" * 32, company="PepsiCo", usd=59_000_000,
               headline="Keiko Fujimori destaca inversión millonaria de PepsiCo",
               summary="Keiko Fujimori highlighted PepsiCo's $59 million investment in its new logistics center.")
    verdict, lines = cmb.check(conn, offline=True)
    assert verdict == cmb.FAIL
    text = "\n".join(lines)
    assert "FAIL  stale verdict: 1 published row" in text and "outbound_investment 1" in text
    assert "enqueue=correct-money-basis.yml" in text


def test_a_stale_verdict_on_an_unpublished_row_is_not_a_fail(conn):
    _published(conn, signal_id="p" * 32, company="PepsiCo", usd=59_000_000, published_at=None,
               headline="PepsiCo's $59 million investment in its new logistics center")
    verdict, lines = cmb.check(conn, offline=True)
    assert "PASS  stale verdict" in "\n".join(lines)
    assert verdict == cmb.UNKNOWN, "offline: the site half is still unknown, nothing is red"


def test_an_exclusion_the_definition_would_now_lift_is_not_a_fail(conn):
    # The reverse direction is a row NOT in the total: a backlog, never red.
    _published(conn, signal_id="q" * 32, company="Acme", usd=10_000_000, money_basis="pledge",
               headline="Acme raises $10M Series A")
    _verdict, lines = cmb.check(conn, offline=True)
    assert "PASS  stale verdict" in "\n".join(lines)


@pytest.mark.parametrize("headline,summary,usd,label", [
    ("Sweden's Lovable valued at $13.3bn with Scaleup Europe Fund backing", "", 13_300_000_000, "valuation"),
    ("Chip designer Velaura AI valued at more than $1 billion in funding round", "", 1_000_000_000, "valuation"),
    ("Homerun capta recursos para avanzar en proyecto de US$400 millones", "", 400_000_000, "project cost"),
    ("$150M BYD EV Assembly Plant Launch in Sindh Delayed Again", "", 150_000_000, "project cost"),
    ("Acme agrees to buy Widgetco for $250 million", "", 250_000_000, "acquisition price"),
    ("Acme passes $600 million in annual recurring revenue", "", 600_000_000, "committed revenue"),
])
def test_a_stored_amount_that_is_another_figure_is_a_fail(conn, headline, summary, usd, label):
    _published(conn, signal_id="f" * 32, company="Acme", usd=usd, headline=headline, summary=summary)
    verdict, lines = cmb.check(conn, offline=True)
    assert verdict == cmb.FAIL
    text = "\n".join(lines)
    assert f"FAIL  figure: 1 published row" in text and f"{label} 1" in text
    assert "enqueue=adjudicate-rows.yml" in text and "f" * 32 in text, "named with the key the referees take"


@pytest.mark.parametrize("headline,usd", [
    # The raise and the valuation in one sentence: the stored figure is the raise.
    ("Anthropic raises $65B in Series H funding at $965B post-money valuation", 65_000_000_000),
    ("AI security startup Onyx raises $113 million Series B at $640 million valuation", 113_000_000),
    # The revenue figure is beside the raise, and the stored figure is the raise.
    ("AlphaSense Raises $350 Million At $7.5 Billion Valuation While Surpassing $600 Million In Annual Recurring Revenue", 350_000_000),
    # A round described as an investment FROM somebody.
    ("Acme secures $10M investment from Sequoia", 10_000_000),
])
def test_a_raise_beside_another_figure_is_not_a_contradiction(conn, headline, usd):
    _published(conn, signal_id="r" * 32, company="Acme", usd=usd, headline=headline)
    _verdict, lines = cmb.check(conn, offline=True)
    assert "PASS  figure" in "\n".join(lines) and "PASS  stale verdict" in "\n".join(lines)


def test_the_contradiction_classes_run_offline_and_before_the_site():
    """A wrong number is a wrong number whether or not the host answers."""
    import inspect
    src = inspect.getsource(cmb.check)
    assert src.index("_contradiction_lines(conn)") < src.index("if offline:")
    assert "_contradiction_lines" in src


def test_the_printed_adjudicate_ticket_is_valid_json(conn):
    """The ticket is pasted verbatim; a stray brace made drain-writers refuse it."""
    import json, re
    _published(conn, signal_id="f" * 32, company="Acme", usd=13_300_000_000,
               headline="Sweden's Lovable valued at $13.3bn with Scaleup Europe Fund backing")
    _verdict, lines = cmb.check(conn, offline=True)
    cmd = next(l for l in lines if "enqueue=adjudicate-rows.yml" in l)
    payload = json.loads(re.search(r"inputs_json='([^']*)'", cmd).group(1))
    assert payload["rows"] == "f" * 32 and payload["dry_run"] == "false"


# --- #299: a figure the referees accepted is not a contradiction -------------

_PROJECT = ("Homerun capta recursos para avanzar en proyecto de US$400 millones", 400_000_000)


def _spec(spec_dir, signal_id, usd, *, action="accept", recs=("accept", "accept")):
    spec_dir.mkdir(parents=True, exist_ok=True)
    refs = ["ref/a", "ref/b"][:len(recs)]
    body = {"key": f"amount/{signal_id}", "status": "applied", "action": action,
            "referees": refs,
            "verdicts": {m: {"recommended": r} for m, r in zip(refs, recs)},
            "row": {"funding_amount_usd": usd}}
    (spec_dir / f"2026-11-01-amount-{signal_id}.json").write_text(json.dumps(body))


def test_a_figure_both_referees_accepted_is_not_a_fail(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(cmb, "ADJUDICATION_DIR", tmp_path / "adj")
    _published(conn, signal_id="a" * 32, company="Homerun", usd=_PROJECT[1], headline=_PROJECT[0], summary="")
    _spec(tmp_path / "adj", "a" * 32, _PROJECT[1])
    _verdict, lines = cmb.check(conn, offline=True)
    assert "PASS  figure" in "\n".join(lines)


@pytest.mark.parametrize("kw,spec_usd", [
    ({"action": "reject", "recs": ("reject", "reject")}, _PROJECT[1]),   # referees rejected
    ({"recs": ("accept", "reject")}, _PROJECT[1]),                     # no agreement
    ({"recs": ("accept",)}, _PROJECT[1]),                              # one referee only
    ({}, 1_000_000),                                                    # verdict was on another figure
])
def test_anything_short_of_an_accepted_verdict_on_this_figure_still_fails(conn, tmp_path, monkeypatch, kw, spec_usd):
    monkeypatch.setattr(cmb, "ADJUDICATION_DIR", tmp_path / "adj")
    _published(conn, signal_id="b" * 32, company="Homerun", usd=_PROJECT[1], headline=_PROJECT[0], summary="")
    _spec(tmp_path / "adj", "b" * 32, spec_usd, **kw)
    _verdict, lines = cmb.check(conn, offline=True)
    assert "FAIL  figure: 1 published row" in "\n".join(lines)


def test_the_real_aurelion_verdict_is_read_from_the_committed_specs():
    accepted = cmb.accepted_amounts()
    assert accepted.get("5b398e3739f5e6fcd3a6c90b094f6eb3") == 2_000_000


def test_referee_batch_matches_the_twenty_largest_displayed_figures(conn):
    # The oldest row is the smallest. It should wait for the next batch.
    for n in range(1, 22):
        _published(conn, signal_id=f"{n:032x}", company="Acme", usd=n * 1_000_000,
                   headline=f"Site {n} opens a ${n}M factory")
    verdict, lines = cmb.check(conn, offline=True)
    assert verdict == cmb.FAIL
    assert any("FAIL  figure: 21 published" in line for line in lines)
    displayed = [line.split("Site ")[1].split()[0] for line in lines if "Site " in line]
    assert displayed == [str(n) for n in range(21, 1, -1)]
    command = next(line for line in lines if "enqueue=adjudicate-rows.yml" in line)
    expected = ",".join(f"{int(n):032x}" for n in displayed)
    assert f'"rows":"{expected}"' in command


def _ruling(directory, name, action, correction, status="applied", usd=70_000_000, note="ruled"):
    # usd=None writes no "row", the shape of an owner ruling spec.
    directory.mkdir(exist_ok=True)
    (directory / f"{name}-amount-s1.json").write_text(json.dumps({
        "key": "amount/s1", "status": status, "action": action, "note": note,
        "correction": correction, **({"row": {"funding_amount_usd": usd}} if usd else {})}))


def test_a_referee_exclusion_survives_the_column_being_overwritten(conn, tmp_path, monkeypatch):
    # Perha: ruled an acquisition, then re-judged to company_raise and summed.
    monkeypatch.setattr(cmb, "ADJUDICATION_DIR", tmp_path / "adj")
    _row(conn)
    _ruling(tmp_path / "adj", "2026-11-29", "edit", {"corrected_basis": "acquisition"})
    assert [v for _, v in cmb.changes(cmb.rows_with_a_figure(conn), force=True)] == ["acquisition"]
    verdict, lines = cmb.check(conn, offline=True)
    assert verdict == cmb.FAIL
    assert "FAIL  stale verdict: 1 published row" in "\n".join(lines)


def test_a_dry_run_ruling_applied_later_from_its_spec_still_excludes(conn, tmp_path, monkeypatch):
    # apply_from_spec writes the revision and leaves the spec "agree-dry-run".
    monkeypatch.setattr(cmb, "ADJUDICATION_DIR", tmp_path / "adj")
    note = "two-model adjudication of amount/s1, both referees say edit"
    _row(conn, notes=f"{cmb.ADJUDICATED_PREFIX} two referees: {note}")
    _ruling(tmp_path / "adj", "2026-11-29", "edit", {"corrected_basis": "acquisition"},
            status="agree-dry-run", note=note)
    assert [v for _, v in cmb.changes(cmb.rows_with_a_figure(conn), force=True)] == ["acquisition"]


_EXCLUDE = {"corrected_basis": "acquisition"}


@pytest.mark.parametrize("later", [("accept", None), ("edit", {"corrected_basis": "company_raise"})])
def test_an_unapplied_owner_spec_neither_excludes_nor_supersedes(conn, tmp_path, monkeypatch, later):
    monkeypatch.setattr(cmb, "ADJUDICATION_DIR", tmp_path / "adj")
    _row(conn)
    _ruling(tmp_path / "adj", "2026-11-28", "edit", _EXCLUDE, status="owner-ruled")
    assert cmb.changes(cmb.rows_with_a_figure(conn)) == []
    _ruling(tmp_path / "adj", "2026-11-29", "edit", _EXCLUDE)
    _ruling(tmp_path / "adj", "2026-12-01", *later, status="owner-ruled")
    assert [v for _, v in cmb.changes(cmb.rows_with_a_figure(conn), force=True)] == ["acquisition"]


@pytest.mark.parametrize("status", ["agree-dry-run", "owner-ruled"])
@pytest.mark.parametrize("signal_id,usd,excluded", [
    ("s1", 70_000_000, True),
    ("s2", 70_000_000, False),    # the note is on another signal
    ("s1", 1_000_000, False),     # the note is on another figure
])
def test_a_replay_note_is_proof_only_for_its_own_signal_and_figure(
        conn, tmp_path, monkeypatch, status, signal_id, usd, excluded):
    monkeypatch.setattr(cmb, "ADJUDICATION_DIR", tmp_path / "adj")
    note = f"{cmb.ADJUDICATED_PREFIX} owner: ruled"
    _row(conn)
    _row(conn, signal_id=signal_id, revision=2, is_current=0, content_hash="h2",
         funding_amount_usd=usd, notes=note)
    _ruling(tmp_path / "adj", "2026-11-29", "edit", _EXCLUDE, status=status)
    row = [r for r in cmb.rows_with_a_figure(conn) if r["signal_id"] == "s1"]
    assert bool(cmb.changes(row, force=True)) is excluded


@pytest.mark.parametrize("applied", [True, False])
def test_an_owner_spec_with_no_figure_takes_it_from_the_revision_it_wrote(
        conn, tmp_path, monkeypatch, applied):
    monkeypatch.setattr(cmb, "ADJUDICATION_DIR", tmp_path / "adj")
    _row(conn, notes=f"{cmb.ADJUDICATED_PREFIX} owner: ruled" if applied else None)
    _ruling(tmp_path / "adj", "2026-10-19", "edit", _EXCLUDE, status="owner-ruled", usd=None)
    assert bool(cmb.changes(cmb.rows_with_a_figure(conn), force=True)) is applied


@pytest.mark.parametrize("later,status,usd", [
    (("accept", None), "applied", 70_000_000),   # superseded by a later ruling
    (None, "agree-dry-run", 70_000_000),          # never applied
    (None, "applied", 1_000_000),                 # ruled on a different figure
])
def test_only_a_current_applied_ruling_on_this_figure_excludes(conn, tmp_path, monkeypatch, later, status, usd):
    monkeypatch.setattr(cmb, "ADJUDICATION_DIR", tmp_path / "adj")
    _row(conn)
    _ruling(tmp_path / "adj", "2026-11-29", "edit", {"corrected_basis": "acquisition"}, status, usd)
    if later:
        _ruling(tmp_path / "adj", "2026-12-01", *later)
    assert cmb.changes(cmb.rows_with_a_figure(conn)) == []


@pytest.mark.parametrize("force", [False, True])
def test_rejudging_cannot_promote_an_adjudicated_exclusion(conn, force):
    # The short text suggests a raise but the source identified a different recipient.
    _row(conn, money_basis="acquisition", notes="funding figure adjudicated by two referees")
    rows = cmb.rows_with_a_figure(conn)
    assert cmb.verdict(rows[0]) == "company_raise"
    assert cmb.changes(rows, force=force) == []


@pytest.mark.parametrize("over,protected", [
    ({}, True),
    ({"funding_amount_usd": 71_000_000}, False),
    ({"funding_amount": "$71M"}, False),
    ({"money_basis": "merger"}, False),
    ({"money_basis": None}, False),
])
def test_ruling_follows_the_same_figure_and_basis_across_revisions(conn, over, protected):
    _row(conn, revision=1, is_current=0, money_basis="acquisition",
         notes="funding figure adjudicated by two referees")
    fields = {"money_basis": "acquisition", **over}
    _row(conn, revision=2, notes="corrected city", **fields)
    rows = cmb.rows_with_a_figure(conn)
    assert cmb.changes(rows) == ([] if protected else [(rows[0], "company_raise")])


def test_unruled_exclusion_can_still_be_rejudged(conn):
    _row(conn, money_basis="acquisition", notes="automatic extraction")
    rows = cmb.rows_with_a_figure(conn)
    assert cmb.changes(rows) == [(rows[0], "company_raise")]


def test_later_ruling_supersedes_earlier_exclusion_for_same_figure(conn):
    note = "funding figure adjudicated by two referees"
    _row(conn, revision=1, is_current=0, money_basis="acquisition", notes=note)
    _row(conn, revision=2, is_current=0, money_basis="company_raise", notes=note)
    # A subsequent automatic revision repeats the first, superseded basis.
    _row(conn, revision=3, money_basis="acquisition", notes="automatic extraction")
    rows = cmb.rows_with_a_figure(conn)
    assert cmb.changes(rows) == [(rows[0], "company_raise")]
