#!/usr/bin/env python3
"""Collector entrypoint.

    python run_collect.py --dry-run           # show what WOULD be stored
    python run_collect.py --dry-run --offline # no network, no LLM, fixtures only
    python run_collect.py                     # actually store

Nothing is stored until a dry run looks right (spec 11 step 2).
"""

from __future__ import annotations

import argparse
import collections
import os
import sys
from dataclasses import asdict
from datetime import date

import run_deadline
import source_registry as registry
from sentry_init import init_sentry

init_sentry(component="run_collect")
from collectors import (ats_boards, benchmark_chase, bse_india, companies_house,
                        czechia_ares, denmark_cvr, edinet_japan, nz_nzbn,
                        estonia_ariregister, gdelt,
                        google_news, http_retry, irs_form_990,
                        israel_registrar, national_press,
                        opendart_korea, primary_chase, sec_edgar,
                        sec_execcomp, sec_form_d, singapore_acra, spain_borme,
                        state_incentives,
                        tripwire_chase, uk_paygap, us_exec_wire)
from pipeline import (candidate_rank, cheap_extract, classify, dedupe,
                      gate_ledger, leadership_intl, prefilter, publish, schema,
                      store, validate)



# Railway drops logs above 500 lines/sec and has crashed the service when a
# big feed printed one line per filtered headline (13 Nov 2026). List a sample,
# then one summary line; the per-run total is still printed at the end.
FILTERED_LOG_SAMPLE = 20


#: REJECT lines printed per run before the rest are only counted. 2026-11-16:
#: 1500 unresolved Google News links each printed a two-line REJECT, Railway
#: dropped 2404 lines at its 500 lines/s cap, and the cause of the exit went
#: with them. The per-reason totals print after the loop instead.
REJECT_LOG_SAMPLE = 20


def reject_reason_key(reason) -> str:
    """The reason without its per-item tail ("bare domain: https://x" -> "bare domain")."""
    return str(reason).split(":", 1)[0].strip()[:80]


def reject_log(tally, item, reason, suffix=""):
    """Count one rejection; print it only while under REJECT_LOG_SAMPLE."""
    tally[reject_reason_key(reason)] += 1
    if sum(tally.values()) <= REJECT_LOG_SAMPLE:
        print(f"  REJECT  {item.get('headline','')[:70]}\n          {reason}{suffix}")


def reject_summary(tally) -> list:
    """Summary lines for the rejections past the sample, most common first."""
    total = sum(tally.values())
    if total <= REJECT_LOG_SAMPLE:
        return []
    return ([f"  ... {total - REJECT_LOG_SAMPLE} more rejected (not listed); by reason:"]
            + [f"      {n:>5}  {why}" for why, n in tally.most_common()])


def filtered_log_line(n, item, reason):
    """Return the log line for the n-th filtered item, or None past the sample."""
    if n > FILTERED_LOG_SAMPLE:
        return None
    return f"  filtered  {item.get('headline','')[:60]}  ({reason})"

def leadership_precheck_arms() -> bool:
    """Whether the cross-language appointment pre-check may actually SKIP.

    Default is no. `TIT_LEADERSHIP_PRECHECK=on` arms it; anything else,
    including unset, leaves it in shadow — it computes the same verdict, prints
    what it would have dropped, and drops nothing. See the block that calls it
    for why the default is that way round and what would change it.
    """
    return (os.environ.get("TIT_LEADERSHIP_PRECHECK") or "shadow"
            ).strip().lower() in ("1", "on", "true", "yes", "arm", "armed")

# Registration. A collector that exposes `as_classified` derives its own
# record from structured fields and never calls the model, so it skips the
# keyword gate, the LLM and the spend cap alike — there is no spend to cap.
SOURCES = {
    "google_news": google_news,
    "gdelt": gdelt,
    "national_press": national_press,
    # DORMANT (double-locked): nothing schedules it, and TIT_US_EXEC_WIRE
    # defaults off, so a disarmed run makes no request. The leadership pillar's
    # US spine, sec_edgar, sees PUBLIC employers only (an 8-K is a listed
    # company's obligation); US PRIVATE-company executive appointments are
    # announced on the press-release wires (Business Wire, PR Newswire,
    # GlobeNewswire), all three NOT WIRED in the catalogue. This reaches those
    # releases through the sanctioned route the catalogue itself names — the
    # Google News index resolving to the release URL — and never fetches a
    # wire's own feed. See collectors/us_exec_wire.py and us_exec_wire_probe.py
    # for the arm-first dry-run diagnostic.
    "us_exec_wire": us_exec_wire,
    "sec_edgar": sec_edgar,
    "sec_form_d": sec_form_d,
    "sec_execcomp": sec_execcomp,
    "uk_paygap": uk_paygap,
    # DORMANT: nothing schedules it, and arming it is a separate decision with
    # its own cost (about 3GB of batch zips a year, plus one lookup per
    # organisation). The pay pillar's tax exempt half: named officer pay at the
    # hospitals, universities and research institutes the SEC route cannot see,
    # off a mandatory annual filing. Derived, so it exposes `as_classified` and
    # spends nothing. The population is not the 376,920 long form returns filed
    # a year -- unfiltered that is thirteen times this database -- it is the
    # ~1,900 above a $100M revenue floor. See collectors/irs_form_990.py for
    # the receipt problem and how it is solved, which is the whole reason this
    # source took two passes to reach.
    "irs_form_990": irs_form_990,
    # The UK's leadership spine. Officer appointments off the Companies House
    # register, so it exposes `as_classified` and spends nothing. The population
    # is NOT the register: it is the 9,230 employers the gender pay gap duty
    # covers, which is the only free primary list of UK companies keyed on
    # employees. Unfiltered the register offers ~28,100 appointments a week,
    # mostly at dormant micro-companies. See the docstring for the measurement.
    "companies_house": companies_house,
    # India's leadership spine. Derived from SEBI's mandated Regulation 30
    # category, so it exposes `as_classified` and spends nothing.
    "bse_india": bse_india,
    # Japan's chief-executive spine. Derived from the typed statutory reason on
    # an EDINET extraordinary report (第19条第2項第9号, change of representative
    # director), so it exposes `as_classified` and spends nothing. Narrower than
    # bse_india on purpose: that clause is the only officer clause Japan types.
    "edinet_japan": edinet_japan,
    # Korea's leadership spine. Derived from the Korea Exchange's own report
    # TITLE — a change of representative director, or the appointment,
    # dismissal or early retirement of an independent director — because DART's
    # typed detail codes stop one level too coarse. Exposes `as_classified` and
    # spends nothing. See the docstring for why the periodic-report roster
    # endpoints are refused rather than diffed into events.
    "opendart_korea": opendart_korea,
    # Czechia's leadership spine, and the only registry in the tracker that
    # states BOTH directions per person: `vznikClenstvi` and `zanikClenstvi` are
    # the dates the office itself began and ended, separately from the dates the
    # court registered either, so nothing here is diffed out of two snapshots.
    # Keyless, so it exposes `as_classified` and spends nothing. The population
    # is not the register: it is the companies the change feed says moved,
    # narrowed to the 1.0% whose statistical employee band is 250 or more.
    "czechia_ares": czechia_ares,
    # Estonia's leadership spine, and it is HALF a spine on purpose: the daily
    # open-data file lists current office-holders only, so `lopp_kpv` is null on
    # all 520,895 rows and this source reports appointments and never
    # departures. That sentence is on every row it stores. Keyless, derived,
    # spends nothing. Filtered to employers reporting 50 full-time equivalents
    # or more, the Commission's own small-enterprise boundary.
    "estonia_ariregister": estonia_ariregister,
    # Denmark's leadership spine, and the ONLY register in the tracker that
    # states both a start and an end date per participant AND publishes an
    # employee band to draw a materiality line with. SHIPS DORMANT behind two
    # locks: no workflow schedules it, and TIT_DK_CVR defaults off, so a run
    # makes no request and sends no credential until the owner arms it. It also
    # needs DENMARK_DATA_USER / DENMARK_DATA_PASSWORD, which exist today only
    # on the sibling repository and must be copied here. Keyed, derived, spends
    # nothing: no model is called on any path.
    "denmark_cvr": denmark_cvr,
    # New Zealand's INCORPORATION signal from MBIE's NZBN register. DORMANT
    # behind two locks (no cron, TIT_NZ_NZBN defaults off) and its routes have
    # not been read against the live API. Keyed (NZBN_API_KEY_NZ), derived,
    # spends nothing. Terms: docs/SOURCE-nz-nzbn.md.
    "nz_nzbn": nz_nzbn,
    # Israel's FUNDING spine, and the only registry here that is not a
    # leadership one. The registrar's daily changes file is an event stream,
    # not a company list: 558,617 rows across 96 act types, and four of those
    # codes are the act a company files when it issues new shares or raises
    # registered capital. That is the Israeli SH01, 6,694 rows a year.
    # Keyless, derived, spends nothing. There is NO size filter available:
    # Israel publishes no employee count in any registrar dataset, so the act
    # type is the only filter and a share allotment is self-filtering in a way
    # a company list is not. The file carries no amount, so a row is the fact
    # that capital was raised and never a figure for how much.
    "israel_registrar": israel_registrar,
    # Singapore's INCORPORATION signal, and the narrowest source here on
    # purpose. ACRA's register is a monthly SNAPSHOT rather than a filing feed,
    # so there are no dated officer-change events and no funding on it at all.
    # What it does state is a dated incorporation plus an SSIC industry code,
    # which is what stops it being a bare company-name list: the code selects
    # software and IT rather than every company in the country. Keyless,
    # derived, spends nothing.
    "singapore_acra": singapore_acra,
    # Spain's chief-executive spine, and the second source here that reports a
    # DEPARTURE. Every act inscribed in a Spanish commercial register is
    # published in BORME Section A under a fixed heading, with the office as a
    # fixed abbreviation, so the direction and the office are the bulletin's own
    # words. Keyless, derived, spends nothing. The population is not the
    # bulletin: Spain publishes no headcount to threshold on, so the filter is
    # the OFFICE — the consejero delegado, the director the board has delegated
    # its powers to — for the same reason edinet_japan reads one clause of 44
    # and opendart_korea reads the representative director alone. Everything
    # board-grade is 123,455 rows a year; this is ~12,700.
    "spain_borme": spain_borme,
    "ats_boards": ats_boards,
    # Dormant: nothing schedules it. It reads the tripwire's work list and
    # searches for each lead's PUBLISHER, so the model's claims never reach the
    # store — only the article does. See collectors/tripwire_chase.py.
    "tripwire_chase": tripwire_chase,
    # Dormant until the owner arms a BENCHMARK_* secret. It diffs an external
    # reference list against our stored employers and chases the gap to each
    # employer's OWN press and filings; the reference is a discovery pointer
    # and is never cited or named. Its log carries counts only, never a name.
    # Entry point is run_benchmark_diff.py; see collectors/benchmark_chase.py.
    "benchmark_chase": benchmark_chase,
    # Dormant: nothing schedules it, and nothing should. It reads a hand-made
    # list of URLs and stores what the EMPLOYER'S OWN announcement (or the
    # regulator's own filing) says, so the list is a place to look and never
    # a fact. See collectors/primary_chase.py.
    "primary_chase": primary_chase,
    # DORMANT: nothing schedules it. State job-creation incentive awards (Texas
    # Enterprise Fund releases, NY Excelsior Jobs Program rows), stored as a
    # PLANNED hiring signal and hidden from every public output until
    # PLANNED_HIRING_ENABLED is on. Derived, spends nothing.
    "state_incentives": state_incentives,
}

RUNS_PER_DAY = 2
SEGMENTS_PER_RUN = 4


def free_gate(item: dict, *, skip_prefilter: bool = False) -> tuple[bool, str]:
    """The zero-cost gate every news candidate passes before any paid stage.

    Job-ad aggregators first (their host is known before resolution, and a job
    advert is never a signal), then the keyword prefilter. A primary or
    derived source skips both: its population is not news prose.
    """
    if skip_prefilter:
        return True, ""
    blocked = prefilter.job_ad_item(item)
    if blocked:
        return False, f"job-ad aggregator ({blocked})"
    return prefilter.passes(item.get("raw_text", ""))


def source_markers(source: str) -> str:
    """Collector-specific health markers, placed with the others at the FRONT
    of the detail (ops_status prints only its first 70 characters).

    gdelt: a run throttled out by GDELT read "0 dup, 0 rejected, 0 deferred"
    and named no cause for weeks (#257), although the collector counted every
    429 in STATS["throttled_out"]. Now the count reaches the health row."""
    if source != "gdelt":
        return ""
    note = ""
    if gdelt.STATS.get("throttled_out"):
        note += f"GDELT THROTTLED: {gdelt.STATS['throttled_out']} | "
    if gdelt.STATS.get("files_failed"):
        note += f"GDELT FILES FAILED: {gdelt.STATS['files_failed']} | "
    return note


def build_queries(run_index: int, source: str = "google_news") -> list[str]:
    """Layer 1 broad sweep + a rotating slice of the segment matrix, plus the
    standalone euphemism queries that must never be AND-ed with the base
    vocabulary (spec 14).

    GDELT gets its own list: its query language differs (space is AND, OR needs
    parentheses) and reusing the Google News strings returned 216 pieces of
    noise out of 219."""
    if source == "gdelt":
        return list(registry.GDELT_QUERIES)
    if source == "google_news":
        # Precise phrases plus `when:` recency. The old broad sweep returned
        # political job-creation stories with no employer in them.
        # Plus this run's slice of the English-market rotation (GB, IE, IN,
        # AU, SG, ZA, NG, KE, PH, NZ, CA), asked of the en-US anchor.
        return (list(registry.GOOGLE_NEWS_QUERIES)
                + registry.english_market_queries(
                    day_of_year=date.today().timetuple().tm_yday))
    if source in ("tripwire_chase", "benchmark_chase", "primary_chase"):
        # These three have no search vocabulary: the tripwire's work list, the
        # benchmark diff and the primary-chase URL list ARE the population.
        return []

    base = " OR ".join(f'"{term}"' for term in registry.BASE_VOCABULARY[:12])

    segments = registry.rotate(
        registry.build_segments(),
        day_of_year=date.today().timetuple().tm_yday,
        run_index=run_index,
        runs_per_day=RUNS_PER_DAY,
        per_run=SEGMENTS_PER_RUN,
    )

    queries = [base]
    queries += [f"({base}) AND \"{segment}\"" for segment in segments]
    queries += list(registry.STANDALONE_QUERIES)
    return queries


# Four editions a run, twice a day, sweeps the 34-edition list in 4.25 days
# (was 3/run over 36 editions = six days; he:IL made it 51 on 2026-07-29; the
# seventeen English non-US editions were withdrawn on 2026-08-01, see
# source_registry.WITHDRAWN_ENGLISH_EDITIONS). The recency window derives from
# this — 34 editions at 4/run put it at 6d — so nothing ages out between
# visits. The honest cost of a wide list is LATENCY, not loss: a non-anchor
# market's new story waits up to ~4 days for its edition's turn. The fix would
# be a third daily cron slot (RUNS_PER_DAY=3 sweeps in 2.8d), but that is +50%
# on every per-run spend ceiling, and raising spend is the owner's decision,
# the same rule that pins READTHROUGH_CAP. Raise RUNS_PER_DAY and the cron
# together or not at all: the rotation arithmetic reads this constant.
#
# WHY 5 -> 4 AND NOT 5. This is the reallocation, and it is deliberately not a
# free lunch. The withdrawn editions were cheap per visit precisely because
# they returned the anchor again: measured 2026-08-01, an English non-US
# edition adds ~71 prefilter-passing candidates on top of the anchor while a
# non-English one adds ~189. Keeping 5/run over an all-non-English list would
# have swapped ~3.3 cheap visits a day for ~3.3 expensive ones and raised the
# daily candidate load from ~1,497 to ~1,890 — a 26% rise in gate spend that
# nobody asked for, at a ceiling that is already degrading. Four holds the load
# at ~1,512, within 1% of what the rotation costs today, and every one of those
# visits now goes to an edition that returns local publishers instead of a
# thirteenth copy of the US wire. Same money, 8 productive visits a day where
# there were 6.7.
LOCALES_PER_RUN = 4

# Candidates are what cost money, so the run carries its own cap rather than
# relying on --limit being passed.
#
# Measured 2026-07-27, from the spend step across consecutive real runs:
#   $0.0511 per 40-candidate run  ->  $0.00128 per classification
#
#   40/run   (this cap)                 $3.07/month     2,400 classifications
#   122/run  (all the filter passes)    $9.35/month     7,320
#   244/run  (that, with the 8d window) $18.70/month   14,640
#
# SUPERSEDED 2026-07-28 by the two-stage gate (classify.gate). The maths above
# priced every candidate at a full read-through, which made the cap the
# coverage constraint: the last single-stage run fetched 140, passed 122
# through the free filter, and classified only 40 — the other 82 discarded for
# cost, not quality.
#
# With the gate, looking at a candidate costs ~1/40th of classifying it, so
# this cap is generous on purpose: it bounds gate spend, while the money is
# bounded separately by classify.READTHROUGH_CAP, the ceiling on FULL
# classifications per run.
#
# RAISED 150 -> 1500 on 2026-07-29, and the reason is measured, not guessed.
# The first real national_press run:
#
#   575 feeds -> 530 live -> 10,741 items -> 9,308 after dedup
#   9,308 fetched, 8,290 filtered out by the FREE prefilter,
#   150 going to the classifier          <-- this cap
#   countries reached: 141
#
# So 1,018 items survived the free relevance filter and only 150 were ever
# looked at. 868 items we had ALREADY JUDGED RELEVANT were discarded for cost,
# not quality - which is verbatim the failure the two-stage gate was built to
# end (see the superseded note above; the same sentence appears there about the
# single-stage era). The symptom was visible on the live page: 97% of all rows
# were US or GB, both driven by bulk FILING sources, while the entire rest of
# the world had 467 rows and Israel had 15 - not because its feeds were broken
# but because its 9 items that run were competing with 1,018 others for 150
# slots.
#
# Worst case per month at the new defaults:
#   gate  1500 x 2/day x 30 x $0.00003  ~$2.70  (was ~$0.30)
#   full   200 x 2/day x 30 x $0.00128 ~$15.40  a per-run CEILING, not a
#          forecast: real demand is gate survivors minus the deterministic
#          closes, clustering set-asides and known rounds, and the run that
#          motivated the raise wanted 155. The month's guarantee has never
#          been this number - it is spend.py, which runs first and hard-stops,
#          and the OpenRouter key's own cap behind it.
#
# So this buys SELECTION, not throughput: the gate screens everything the
# prefilter passed and only what it keeps gets read. Raising READTHROUGH_CAP
# was the separate, genuinely expensive decision, and the owner made it on
# 2026-07-30 (60 -> 200, see classify.py) so that every qualified candidate
# is read rather than queueing behind a cap sized for the single-stage era.
# The OpenRouter key's own limit still binds before any of this.
DEFAULT_CANDIDATE_CAP = 1500


def build_locales(run_index: int) -> list[tuple[str, str]]:
    """The US anchor plus a deterministic slice of the rest.

    The anchor never rotates out: it is the largest market and the one the SEC
    collectors also cover, so dropping it on a given day would leave a visible
    hole for no benefit.
    """
    rotating = registry.rotate(
        list(registry.GOOGLE_NEWS_LOCALES),
        day_of_year=date.today().timetuple().tm_yday,
        run_index=run_index,
        runs_per_day=RUNS_PER_DAY,
        per_run=LOCALES_PER_RUN,
    )
    return [registry.GOOGLE_NEWS_ANCHOR] + rotating


def fair_share(items: list[dict], limit: int) -> list[dict]:
    """Cap the run without starving the queries that ran last.

    A flat head slice is the trap the sibling fell into: with a broad sweep
    first, the targeted company queries filled the cap and never fired. Taking
    one item from each query in turn means every query contributes before any
    query contributes twice.
    """
    if len(items) <= limit:
        return items

    buckets: dict[str, list[dict]] = {}
    for item in items:
        buckets.setdefault(item.get("query", ""), []).append(item)

    out: list[dict] = []
    round_index = 0
    while len(out) < limit:
        added = False
        for bucket in buckets.values():
            if round_index < len(bucket):
                out.append(bucket[round_index])
                added = True
                if len(out) == limit:
                    break
        if not added:
            break
        round_index += 1
    return out


def cluster_stories(items: list[dict]) -> tuple[list[dict], list[dict], int]:
    """Story clustering, before anything is paid for (cost lever 2).

    URL dedup and the syndicated-title check catch verbatim copies; what
    survives them is the same round REWRITTEN by six outlets — six distinct
    URLs, six distinct headlines, one event, and until this existed six paid
    reads. Gate-survivors whose headlines state the same (employer, amount)
    are one story: read ONE representative, and the rest are not re-read.

    The key is deterministic (cheap_extract.cluster_key) and requires both
    the employer and the amount stated outright, so a false merge needs two
    different companies with colliding normalised names raising an identical
    stated amount inside one run's fetch window. Items whose headline states
    no (employer, amount) pair are never clustered.

    The representative is the member the deterministic extractor can close
    (the whole cluster then costs $0), else the one with the most text for
    the model.

    Two tiers. The STRICT key needs a validly named employer, so its set-aside
    copies are marked seen and never fetched again. The LOOSE key (final token
    before the verb — "…startup Fixxly raises $5.5 Mn", where the strict name
    rules rightly refuse the descriptor phrase) is only trusted within this
    run: its copies are set aside unmarked, so a false merge costs a deferred
    read, never a lost story.

    Returns (kept, removed_strict, removed_loose, clusters_formed).
    """
    strict: dict[tuple, list[int]] = {}
    loose: dict[tuple, list[int]] = {}
    for i, item in enumerate(items):
        key = cheap_extract.cluster_key(item)
        if key is not None:
            strict.setdefault(key, []).append(i)
            continue
        key = cheap_extract.loose_cluster_key(item)
        if key is not None:
            loose.setdefault(key, []).append(i)

    def representative(members: list[int]) -> int:
        rep = next((i for i in members
                    if cheap_extract.extract(items[i], count=False) is not None),
                   None)
        if rep is None:
            rep = max(members, key=lambda i: len(items[i].get("raw_text") or ""))
        return rep

    drop_strict: set[int] = set()
    drop_loose: set[int] = set()
    clusters = 0
    for groups, drop in ((strict, drop_strict), (loose, drop_loose)):
        for members in groups.values():
            if len(members) < 2:
                continue
            clusters += 1
            rep = representative(members)
            drop.update(i for i in members if i != rep)

    kept = [it for i, it in enumerate(items)
            if i not in drop_strict and i not in drop_loose]
    removed_strict = [items[i] for i in sorted(drop_strict)]
    removed_loose = [items[i] for i in sorted(drop_loose)]
    return kept, removed_strict, removed_loose, clusters


#: Open and close the gate-label ledger around a whole collect run.
#:
#: A DECORATOR rather than five calls inside `run`, because `run` has five
#: exits — a fetch failure, a bad key, exhausted credits, a dry run and the
#: normal end — plus an unhandled exception as a sixth, and a flush at each is
#: five chances to forget one. `finally` is none.
#:
#: It is also a decorator rather than a rename-and-wrap so that `run` stays ONE
#: function: several tests in this repo read `inspect.getsource(run_collect.run)`
#: to assert that an ordering rule is still in the code, and splitting the body
#: into a private `_run` would quietly make every one of those assertions
#: inspect the wrong function. `functools.wraps` sets `__wrapped__`, which
#: `inspect.getsource` follows, so those tests keep reading the real body.
#:
#: The body now lives in `gate_ledger.around_run` because the backfills need
#: exactly the same pairing and had none: they classified, so they BUFFERED
#: labels, and with no flush every one was dropped at process exit in silence.
#: Two copies of a reset/flush pair is how one of them keeps being forgotten.
#:
#: Nothing here can fail a run: every gate_ledger entry point swallows its own
#: exceptions (see pipeline/gate_ledger).
_with_gate_labels = gate_ledger.around_run(
    lambda kwargs: kwargs.get("source", "collect"))


def gate_reject_count() -> int:
    """Terminal relevance decisions from the paid gate and the local classifier."""
    return classify.STATS["gate_rejects"] + classify.STATS["clf_irrelevant"]


def run_outcome(*, observed: int, everything_rejected: bool,
                mostly_throttled: bool, running_degraded: bool,
                mostly_errored: bool = False,
                slots_throttled: bool = False,
                incomplete_files: bool = False,
                gdelt_gate_only: bool = False) -> tuple[bool, bool]:
    """-> (health_is_degraded, the_run_failed). TWO QUESTIONS, TWO ANSWERS.

    "Is the page as deep as usual?" is the health status. "Does a human need to
    fix something?" is the exit code. These were ONE variable, and the
    allowance degradation answered yes to both.

    Measured 2026-08-03: BOTH scheduled `collect` runs and both `collect-press`
    runs concluded FAILURE while every collector reported the designed
    degradation and nothing was broken (`google_news` deferred 253 candidates,
    `gdelt` 14, `sec_edgar` 3, at $9.94 of the $10 allowance). Four red runs a
    day for the rest of the month is well over a hundred GitHub failure
    notifications about a budget decision the owner made on purpose. Both
    trackers already carry this rule in writing: an alarm that cries every day
    is one you learn to filter, and a filtered alarm is the original silence in
    a new hat. It would also have gone off in exactly the wrong month, because
    the allowance is spent every month by design.

    So `running_degraded` colours the HEALTH ROW and not the exit code. It is
    the one condition here that is somebody's decision rather than somebody's
    bug: the guard chose to defer paid reads, said so in the ledger, and the
    free prefilter, deterministic extraction and both dedup layers ran exactly
    as designed. Depth was rationed; coverage was not.

    Every genuine failure keeps its red, including DURING a degraded month:
    they are tested independently, so a degraded run that also read zero, or
    that was mostly throttled still exits non-zero. Wholesale rejection is
    also fatal except when GDELT screened every lead out at the relevance gate.

    `mostly_errored` joins them on 2026-08-04, and it is a GENUINE failure
    rather than a rationing: a gate that errored on a fifth of its candidates
    judged none of them, which is a provider outage and not a budget decision.
    On 2026-08-03 the rate was 85.7% for eight hours, every collector reported
    an ordinary run because errors and NOs were the same number in `rejected`,
    and all three copies of Anthropic's $65bn Series H died in that window.

    `slots_throttled` joins `running_degraded` on the degrade-only side, and
    the split is the same one. A third party answering 429 to some of our
    slices is that party's decision, not a defect here; it costs depth, the
    slices are read on the next run, and reddening the job would manufacture
    an alarm for a rate limiter working. What it must never do is pass as
    `ok`: before http_retry those slices were dropped with no counter at all,
    so a throttled edition and an edition with no news were the same
    observation. If EVERY slice was throttled then `observed == 0` and the run
    fails on that, which needs no threshold of its own.
    """
    failed = bool(observed == 0 or mostly_throttled or mostly_errored
                  or (everything_rejected and not gdelt_gate_only))
    degraded = (failed or everything_rejected or running_degraded
                or slots_throttled or incomplete_files)
    return degraded, failed


@run_deadline.released
@_with_gate_labels
def run(*, dry_run: bool, offline: bool, run_index: int, limit: int | None,
        source: str = "google_news") -> int:
    conn = schema.connect()
    # The throttle ledger is process-local and this run owns it. One source per
    # process in production, so this only matters to a caller that runs two in
    # one process -- but a leaked slot from a previous source would be reported
    # against this collector's health row, which is worse than not reporting it.
    http_retry.reset()
    module = SOURCES.get(source, google_news)
    collector = module.COLLECTOR

    # This run's own wall clock, strictly below the workflow's
    # `timeout-minutes`. See run_deadline.py: a job killed by `timeout-minutes`
    # is `cancelled()`, and every commit step in this repo is guarded on
    # `!cancelled()`, so a self-timeout discards the whole run's rows, its
    # seen-marks and its health row with nothing saying it happened.
    deadline = run_deadline.Deadline()

    def _interrupted_note(detail: str) -> None:
        # A SEPARATE connection on purpose: this runs from a signal handler,
        # which can land while `conn` is mid-statement.
        killed = schema.connect()
        try:
            store.report_health(killed, collector, status="error", detail=detail)
            killed.commit()
        finally:
            killed.close()

    run_deadline.mark_open(collector, _interrupted_note)

    # The batch read-through path, off unless TIT_READ_BATCH is set. Two calls,
    # both outside the candidate loop, because that is all the flag needs:
    # collect finished answers before anything is read, submit whatever this run
    # queued after everything has been. The control flow inside the loop is
    # unchanged — a queued interpretation raises the same ReadThroughUnavailable
    # a failed one does, so the record defers and the next run finds its answer.
    classify.set_dry_run(dry_run)
    if classify.read_batch_enabled():
        harvested, notes = classify.harvest_batches()
        print(f"[{collector}] batch read-through: {harvested} answer(s) collected")
        for note in notes:
            print(f"[{collector}]   {note}")
    # Structured source: the fields are columns, so the `classified` half is
    # derived instead of generated. No model is called anywhere on this path.
    derive = getattr(module, "as_classified", None)

    if offline:
        items = _fixture_items()
    else:
        queries = build_queries(run_index, source)
        # The SEC collectors search filings by form and item, not by query
        # string, so reporting a query count for them is just misleading. A
        # derived source has no query vocabulary at all: the frame, the CSV or
        # the watchlist IS the population.
        if derive is not None:
            print(f"[{collector}] structured source, no search vocabulary")
        elif source.startswith("sec_"):
            print(f"[{collector}] searching SEC filings")
        elif source == "tripwire_chase":
            print(f"[{collector}] one targeted query per lead, from the work list")
        elif source == "primary_chase":
            print(f"[{collector}] one primary document per lead, from the work list")
        elif source == "benchmark_chase":
            print(f"[{collector}] one targeted query per lead, from the diff")
        else:
            print(f"[{collector}] {len(queries)} queries")
        try:
            if source == "google_news":
                locales = build_locales(run_index)
                print(f"[{collector}] editions: "
                      + ", ".join(f"{c}:{l}" for l, c in locales))
                window = registry.recency_window_days(LOCALES_PER_RUN, RUNS_PER_DAY)
                print(f"[{collector}] recency window: {window}d "
                      f"(a locale comes round every "
                      f"{len(registry.GOOGLE_NEWS_LOCALES) / LOCALES_PER_RUN / RUNS_PER_DAY:.1f}d)")
                # The phrase packs plus the city-led slice. The two are built
                # by one callback so an edition is fetched once, and the city
                # half takes the edition rather than only its language: es-MX
                # must ask about Monterrey where es-CL asks about Santiago.
                day = date.today().timetuple().tm_yday

                def _edition_queries(lang, country, _window=window, _day=day):
                    return (registry.google_news_queries(lang, window_days=_window)
                            + registry.google_news_city_queries(
                                lang, country, day_of_year=_day,
                                run_index=run_index, runs_per_day=RUNS_PER_DAY,
                                window_days=_window))

                city_slice = registry.city_terms_for_edition(
                    *locales[0], day_of_year=day, run_index=run_index,
                    runs_per_day=RUNS_PER_DAY) if locales else []
                print(f"[{collector}] city terms this run, first edition: "
                      + (", ".join(city_slice) or "none"))
                items = module.collect(
                    queries, locales=locales, queries_for=_edition_queries)
            elif getattr(module, "ACCEPTS_DRY_RUN", False):
                # A collector that keeps state between runs must be told, or a
                # rehearsal consumes the very movement it is rehearsing.
                items = module.collect(queries, dry_run=dry_run)
            else:
                items = module.collect(queries)
        except Exception as exc:
            store.report_health(conn, collector, status="error", detail=str(exc)[:400])
            conn.commit()
            print(f"[{collector}] FETCH FAILED: {exc}", file=sys.stderr)
            return 1

    found = len(items)

    # Order matters, cheapest first. Each stage throws work away before a more
    # expensive one has to look at it:
    #   fetch (done) -> prefilter (free) -> limit -> resolve (HTTP) -> LLM (paid)
    # The keyword gate exists to avoid paying to classify noise. A primary
    # source is not noise: an SEC 8-K Item 5.02 filing IS an officer or
    # director change by definition, so gating it on news vocabulary drops
    # exactly the filings we went to SEC to get.
    # A derived source is gated the same way and for the same reason: the
    # keyword filter exists to avoid PAYING to classify noise, and an XBRL
    # frame, a statutory pay return and a job-board diff are not news prose.
    skip_prefilter = source in ("sec_edgar", "sec_form_d") or derive is not None

    kept, filtered = [], 0
    for item in items:
        ok, reason = free_gate(item, skip_prefilter=skip_prefilter)
        if ok:
            kept.append(item)
        else:
            filtered += 1
            line = filtered_log_line(filtered, item, reason)
            if line:
                print(line)
    if filtered > FILTERED_LOG_SAMPLE:
        print(f"  ... {filtered - FILTERED_LOG_SAMPLE} more filtered (not listed)")

    # The cap is a MONEY cap. A derived source spends nothing, and applying it
    # would have thrown away five sixths of a year of exec-comp filings for a
    # cost that does not exist. An explicit --limit still applies.
    resolve_note = ""
    cap = limit or (None if derive else DEFAULT_CANDIDATE_CAP)
    if cap and len(kept) > cap:
        print(f"[{collector}] capping {len(kept)} candidates to {cap}, "
              f"one per query in turn")
        kept = fair_share(kept, cap)

    # Google News hands back an aggregator redirect and needs resolving. GDELT
    # already returns the publisher's own URL, which is the whole reason it
    # leads: a homepage is not a receipt.
    if not offline and source == "google_news":
        kept = google_news.resolve_all(kept)
        # Resolution fails SILENTLY per item (the homepage stays), so a total
        # failure used to surface only as "every candidate rejected". Say it.
        unresolved = google_news.unresolved_count(kept)
        if kept and unresolved:
            resolve_note = (f"UNRESOLVED: {unresolved}/{len(kept)} Google News "
                            f"links kept a homepage"
                            + google_news.failure_breakdown()
                            + " | ")
            print(f"[{collector}] {resolve_note.rstrip(' |')}")

    # Cost lever 2: one story, one read. Six outlets rewriting the same round
    # survive URL and title dedup as six candidates; cluster them on the
    # stated (employer, amount) and pay for one. Strict-tier copies are marked
    # seen so the next run does not fetch them back into the queue; loose-tier
    # copies stay unmarked (see cluster_stories). Never for a derived source:
    # its rows are structured facts, not stories.
    away_strict, away_loose, clusters_formed = [], [], 0
    if not derive:
        kept, away_strict, away_loose, clusters_formed = cluster_stories(kept)
    clustered_away = away_strict + away_loose

    # Cost lever 4: spend the read budget in a DELIBERATE order (2026-07-29).
    #
    # classify.READTHROUGH_CAP bounds full read-throughs per run, and when it
    # binds every later candidate defers unmarked and returns next run. Which
    # candidates got read first was arrival order — feed order, edition order —
    # and nothing about that was ever chosen. The last run before the cap was
    # raised bought all 60 of its reads and deferred 95 gate survivors on it.
    #
    # This is an ORDER and not a filter: `rank` returns a permutation, so the
    # same candidates are eligible, the same guards apply to each, and no score
    # can make or unmake a record. It costs no model call and no network call.
    # `top` must be the ceiling this collector will ACTUALLY hit, not the
    # module default: the explanation is what a reader uses to judge whether a
    # capped run bought breadth, and one describing 88 reads while the run
    # buys 118 describes a run that did not happen.
    ranking = candidate_rank.Context.for_conn(conn)
    note = candidate_rank.explain(kept, ranking,
                                  top=classify.read_cap(source))
    kept = candidate_rank.rank(kept, ranking)

    stored = duplicates = rejected = skipped = throttled = budget_deferred = 0
    cheap_closed = known_rounds = unread_duplicates = month_deferred = 0
    known_appointments = 0
    # Candidates the gate ERRORED on: not judged, not rejected, not marked
    # seen. Counted apart from `rejected` for the reason set out at the
    # ClassifyError handler below.
    gate_errored = 0
    gate_rejects_before = gate_reject_count()

    def _stop_run(detail: str, exc: Exception) -> int:
        """End the run on a permanent condition, having recorded what it cost.

        A bad key and an exhausted balance both end the run whichever stage
        meets them, and both may have already paid for the candidates read
        before it happened. A cost that is only recorded on the happy path is
        a cost that disappears exactly when somebody is looking for it, so the
        health row with the usage snapshot lands either way.
        """
        print(f"\nSTOPPING: {exc}", file=sys.stderr)
        store.report_health(conn, collector, status="error",
                            items_found=found, items_stored=stored,
                            detail=detail,
                            usage=classify.usage_snapshot())
        conn.commit()
        return 1

    print(f"\n[{collector}] {found} fetched, {filtered} filtered out, "
          f"{len(kept)} going to the classifier\n")
    if note:
        print(f"[{collector}] {note}\n")
    if clusters_formed:
        print(f"[{collector}] clustering: {clusters_formed} stories seen from "
              f"multiple outlets, {len(clustered_away)} rewrites will not be "
              f"re-read ({len(away_loose)} held back this run only)\n")
        if not dry_run:
            for extra in away_strict:
                extra_url = extra.get("source_url") or extra.get("discovery_url") or ""
                if extra_url:
                    store.mark_seen(conn, extra_url, collector, "clustered")

    deadline_stopped = 0
    reached = 0
    reject_tally = collections.Counter()
    # The loop header is deliberately unchanged: three tests read this source
    # and split it on this exact line to prove what is upstream and downstream
    # of the paid stage. A counter costs nothing and keeps that readable.
    for item in kept:
        # Between candidates, never inside one: a run cut mid-candidate could
        # leave a row stored and unmarked, or marked and unstored. Everything
        # after this point is untouched -- not marked seen, not paid for --
        # so it is read on the next run.
        if deadline.expired():
            deadline_stopped = len(kept) - reached
            print(f"\n[{collector}] {deadline.detail(deadline_stopped)}")
            break
        reached += 1

        url = item.get("source_url") or item.get("discovery_url") or ""

        # Deduplicate BEFORE the LLM, never after (spec 4 rule 2).
        #
        # Except where the source URL is a standing page the collector revisits
        # on purpose. An ATS board lives at one URL forever and its signal is
        # the movement between two readings, so marking that URL seen would
        # make the first movement the last one this collector ever reported.
        # Those rows are deduped by content_hash and the fuzzy window instead.
        revisits = getattr(module, "REVISITS_ITS_SOURCE_URL", False)
        # An unresolved Google News link carries the outlet's homepage as its
        # url: shared by every story from that outlet, so it is no identity.
        unresolved = google_news.is_unresolved(item)
        if url and not revisits and not unresolved and store.already_seen(conn, url):
            skipped += 1
            continue

        # Read only what can store. Every rejection build_signal can reach
        # from the raw item alone — no source URL, an aggregator or job-board
        # link, an empty body, a filing that announces a reduction — fires
        # here, before a cent is spent, instead of after the read-through it
        # used to be discovered behind. Same verdicts, same messages, same
        # seen-marking; only the timing of the money moved. A derived source
        # spends nothing, so it keeps its checks inside build_signal alone.
        if not derive:
            try:
                validate.precheck(item)
            except validate.Rejected as exc:
                rejected += 1
                reject_log(reject_tally, item, exc, " (before any model call)")
                if url and not dry_run and not unresolved:
                    store.mark_seen(conn, url, collector, "rejected")
                continue

        # Cost lever 2, across runs: a round we already stored, resurfacing
        # from yet another outlet days later, is recognisable from its stated
        # (employer, amount) before any model is paid. fuzzy_duplicate would
        # catch it too — after the read-through was bought.
        cheap = None
        if not derive:
            parsed = cheap_extract.parse_funding(item)
            if parsed is not None:
                known = dedupe.funding_event_duplicate(
                        conn, parsed.company_key, parsed.amount_usd,
                        parsed.amount_canon,
                        # The window belongs to the CANDIDATE. Anchored on
                        # today it was dead for every round we discover late,
                        # which is most of them (median google_news lag: 130
                        # days). validate._normalize_date is the same reader
                        # the stored rows went through, so the two agree.
                        published_date=validate._normalize_date(
                            item.get("published_date"), item.get("source_url")))
                if known:
                    known_rounds += 1
                    duplicates += 1
                    print(f"  SKIP    {item.get('headline','')[:66]}\n"
                          f"          round already stored, matched before any read")
                    if url and not dry_run:
                        # The article is dropped; the FACT that a second outlet
                        # reported this round is not. It is the only evidence
                        # that separates a real mega-round from a parse error,
                        # and this is the last moment it exists. See
                        # pipeline/guardrails.CORROBORATION_MIN_OUTLETS.
                        store.record_corroboration(
                            conn, known, source_url=url,
                            source_name=item.get("source_name") or "",
                            amount_usd=parsed.amount_usd, collector=collector)
                        store.mark_seen(conn, url, collector, "duplicate")
                    continue
            # The same lever, in the language the duplicates are actually
            # written in. 20.3% of paid extractions bought an event already
            # held, 60.9% of those are chief-executive appointments and 78%
            # are not English, so this recognises the seventh outlet's
            # translation of an appointment we stored on Monday.
            #
            # SHADOW BY DEFAULT, and that is the point rather than timidity.
            # The audit that sets this check's bar is in
            # `analysis/throughput/false_drop_audit.py`: over the priced
            # window it would have skipped 16 candidates, 15 of them events we
            # genuinely held, and the sixteenth is the same appointment at the
            # same employer by the same person that the existing layers failed
            # to collapse. That is 0 coverage-losing drops in 16 — and the
            # Wilson interval on 0/16 reaches 19.4%, which is not a bound
            # anybody should ship a silent skip on. A skipped candidate leaves
            # no trace by construction: extraction never runs, so nothing
            # downstream can contradict the decision. Shadow mode records what
            # it WOULD have skipped and skips nothing, which is how the
            # interval gets narrow enough to arm on evidence rather than on
            # this paragraph's optimism.
            appointment = leadership_intl.parse_appointment(item)
            if appointment is not None:
                held = dedupe.leadership_event_duplicate(
                    conn, appointment.company_key, appointment.person,
                    published_date=validate._normalize_date(
                        item.get("published_date"), item.get("source_url")))
                if held:
                    known_appointments += 1
                    if leadership_precheck_arms():
                        duplicates += 1
                        print(f"  SKIP    {item.get('headline','')[:66]}\n"
                              f"          appointment already stored, matched"
                              f" before any read")
                        if url and not dry_run:
                            store.mark_seen(conn, url, collector, "duplicate")
                        continue
                    print(f"  SHADOW  {item.get('headline','')[:66]}\n"
                          f"          would skip: {appointment.person} at"
                          f" {appointment.company} is already held ({held})")

            # Cost lever 1: when the headline/teaser states every field, the
            # record is built deterministically — no gate call, no read-
            # through, $0. extract() declines anything ambiguous, and its
            # output goes through the SAME validate/store path below, marked
            # on `notes` so a reader can see no model read it.
            cheap = cheap_extract.extract(item)

        # Whether this record, if it stores, was bought with a full read.
        # Feeds the reads-vs-rows ratio: a deterministic close, a derived row
        # and an offline stub all cost nothing, so counting them would flatter
        # the number the ratio exists to keep honest.
        paid_read = cheap is None and not derive and not offline

        try:
            if cheap is not None:
                classified = cheap
                cheap_closed += 1
            elif derive:
                classified = derive(item)
            else:
                # interpret_now=False: extraction only. The interpretation is
                # bought below, after build_signal and both dedup layers have
                # said this record will actually store. Cost lever, measured:
                # 477 interpretations bought against 320 rows over the nine
                # runs in the ledger to 2026-07-30, so a third of the priciest
                # call in the pipeline went to records the page never got.
                classified = (_stub_classify(item) if offline
                              else classify.classify(item, interpret_now=False))
        except classify.AuthFailed as exc:
            # A bad key is permanent for this run. The first live run printed
            # the same 401 twenty-five times before anyone learned anything.
            return _stop_run(f"auth failed: {str(exc)[:200]}", exc)
        except classify.CreditsExhausted as exc:
            # The one run whose cost is least optional: a 402 means the spend
            # ceiling was reached, so this row is the evidence of what reached it.
            return _stop_run("OpenRouter credits exhausted", exc)
        except classify.BudgetExhausted as exc:
            # The MONTH's allowance, not this run's cap. Caught first or the
            # BudgetDeferred arm below shadows it. Printed once and then
            # counted silently: one line per candidate for the rest of a
            # degraded month is noise that hides everything else in the log.
            month_deferred += 1
            if month_deferred == 1:
                print(f"  DEGRADED  {exc}")
            continue
        except classify.BudgetDeferred as exc:
            # The per-run spend ceiling, not a busy provider. Same retry-next-
            # run handling, counted apart so a run that deferred work ON
            # PURPOSE cannot trip the mostly-throttled breakage alarm below.
            budget_deferred += 1
            gate_ledger.outcome(item, "deferred")
            print(f"  DEFER   {item.get('headline','')[:70]}\n          {exc}")
            continue
        except classify.Throttled as exc:
            # Not a verdict on the candidate. Counted separately, printed as
            # DEFER, and deliberately NOT marked seen, so the next run picks it
            # up instead of losing it. A busy provider must never look like a
            # quiet news day.
            throttled += 1
            gate_ledger.outcome(item, "deferred")
            print(f"  DEFER   {item.get('headline','')[:70]}\n          {exc}")
            continue
        except classify.ClassifyError as exc:
            # A gate that ERRORED did not judge this candidate, so counting it
            # as `rejected` is the pipeline telling itself a verdict was
            # reached. On 2026-08-03 that arithmetic hid a total provider
            # outage: 4,849 of 5,656 gate calls errored (85.7%, against 0.0% on
            # each of the two preceding days) and every collector still
            # reported an ordinary run, because a wall of errors is
            # indistinguishable from a wall of NOs in the only number the
            # health check reads. All three copies of Anthropic's $65bn Series
            # H arrived in that window and none survived it.
            #
            # It is counted with the deferrals instead - which is what it is:
            # the URL is deliberately NOT marked seen (contrast the
            # model_reject and validate_reject paths below), so the next
            # healthy run picks it up. `mostly_errored` below turns a run that
            # could not judge its candidates into a `degraded` health row
            # instead of a quiet one.
            gate_errored += 1
            gate_ledger.outcome(item, "error", str(exc))
            print(f"  DEFER   {item.get('headline','')[:70]}\n"
                  f"          gate could not judge it: {exc}")
            continue

        if classified is None:
            rejected += 1
            # Two different rejections arrive here — the gate's NO and
            # extraction's `is_talent_signal: false` — and this branch cannot
            # tell them apart. gate_ledger can: it already wrote `gate_reject`
            # for a gate NO and refuses to let a later stage relabel it.
            gate_ledger.outcome(item, "model_reject")
            # Never reject silently. A run that stores nothing must say why for
            # every candidate — this exact silence hid three funding filings
            # being discarded because the prompt did not list funding.
            reject_log(reject_tally, item, "model judged it not a talent signal")
            # A model NO is a terminal verdict on this URL, so remember it.
            # Unmarked rejects were re-fetched, re-resolved and re-classified
            # on every run for the length of the recency window - the same
            # story billed at 2 runs/day for up to a week, while occupying a
            # candidate slot a fresh story needed (audit 2026-07-28, finding
            # 4: seen_urls held zero 'rejected' rows against a documented
            # outcome vocabulary that includes it). Throttled stays unmarked
            # above: busy is not a verdict.
            if url and not dry_run:
                store.mark_seen(conn, url, collector, "rejected")
            continue

        try:
            # `conn` is not optional in practice, whatever the signature says.
            # Without it the `identity.enrich()` call inside build_signal is a
            # no-op by design — "until a caller passes conn this line does
            # nothing at all" — and every collector and backfill in this repo
            # omitted it, so the identity spine has never once run on the
            # ingestion path, only in the offline backfill. That is how rows
            # reach the site with no ticker, no employer type and, worst of
            # all, no country in EITHER column, which makes them invisible to
            # every geographic filter (the site unions the two as
            # country_basis=any). Cache-only and network-free: this costs one
            # indexed lookup and cannot fail a record.
            signal = validate.build_signal(classified, item, collector, conn=conn)
        except validate.Rejected as exc:
            rejected += 1
            gate_ledger.outcome(item, "validate_reject", str(exc))
            reject_log(reject_tally, item, exc)
            if url and not dry_run:
                store.mark_seen(conn, url, collector, "rejected")
            continue

        if cheap is not None:
            # The evidence marker: this row was parsed from stated text, no
            # model read it. Confidence is unchanged — the source is exactly
            # as credible either way and stays capped at "reported".
            # `leadership_intl` supplies its own marker naming its own module;
            # everything else gets cheap_extract's.
            signal.notes = cheap.get("notes") or cheap_extract.EVIDENCE_NOTE

        # Cost lever: the read-through is bought LAST.
        #
        # Both dedup layers are indexed reads over a database we already hold,
        # so asking them BEFORE the priciest call in the pipeline costs nothing
        # and settles a third of the candidates for free. Measured over the
        # nine runs in the ledger to 2026-07-30: 477 interpretations bought,
        # 320 rows stored. `store.store` asks the same question again through
        # the same function, so the two can never disagree.
        verdict = store.duplicate_verdict(conn, signal)
        if verdict:
            duplicates += 1
            unread_duplicates += 1
            gate_ledger.outcome(item, verdict)
            if verdict == "retracted":
                print(f"  SKIP    {signal.headline[:66]}\n"
                      f"          previously retracted, not re-stored "
                      f"(before the read-through was bought)")
            else:
                print(f"  SKIP    {signal.headline[:66]}\n"
                      f"          already stored, matched before the "
                      f"read-through was bought")
            if url and not dry_run:
                store.mark_seen(conn, url, collector, verdict)
            continue

        if paid_read:
            # Only now is the interpretation worth its price. A failure here
            # raises ReadThroughUnavailable — a Throttled — exactly as it did
            # when the call lived inside classify(), so the record defers whole
            # and the next run retries it un-marked.
            try:
                classify.interpret_late(signal, classified, item)
            except classify.AuthFailed as exc:
                return _stop_run(f"auth failed: {str(exc)[:200]}", exc)
            except classify.CreditsExhausted as exc:
                return _stop_run("OpenRouter credits exhausted", exc)
            except classify.Throttled as exc:
                throttled += 1
                gate_ledger.outcome(item, "deferred")
                print(f"  DEFER   {item.get('headline','')[:70]}\n          {exc}")
                continue

        if dry_run:
            stored += 1
            gate_ledger.outcome(item, "would_store")
            if paid_read:
                classify.STATS["read_stored"] += 1
            if _should_print(stored):
                _print_signal(signal)
            continue

        outcome = store.store(conn, signal)
        gate_ledger.outcome(item, outcome)
        store.mark_seen(conn, url, collector, outcome)
        if outcome == "stored":
            stored += 1
            if paid_read:
                classify.STATS["read_stored"] += 1
            if _should_print(stored):
                _print_signal(signal)
        else:
            duplicates += 1
            if outcome == "retracted":
                # Say so plainly: a withdrawn record resurfacing is a judgement
                # holding, not routine dedup.
                print(f"  SKIP    {signal.headline[:66]}\n"
                      f"          previously retracted, not re-stored")

    for line in reject_summary(reject_tally):
        print(line)

    print(
        f"\n[{collector}] found={found} "
        f"{'would store' if dry_run else 'stored'}={stored} "
        f"duplicate={duplicates} rejected={rejected} "
        f"deferred={throttled} budget-deferred={budget_deferred} "
        f"gate-errored={gate_errored} already-seen={skipped}"
    )
    if month_deferred:
        print(
            f"[{collector}] DEGRADED: the month's allowance is spent, so "
            f"{month_deferred} candidate(s) were deferred unread and unmarked. "
            f"They are read on a later run — this costs depth, not coverage. "
            f"Free collectors, deterministic extraction and both dedup layers "
            f"ran as normal. This is the COMMITTED pot, which no backfill can "
            f"touch: `python3 budget.py` shows it, and spend.py's "
            f"MONTHLY_ALLOWANCE_USD is where it changes."
        )
    # Spend visibility, cheapest stage first. Every line here is money NOT
    # spent: deterministic closes and known rounds cost nothing at all,
    # clustered rewrites never reach the gate, gate rejects never reach the
    # read-through.
    if cheap_closed or known_rounds or clusters_formed:
        print(
            f"[{collector}] deterministic: {cheap_closed} closed with no "
            f"model call, {known_rounds} known rounds skipped pre-read, "
            f"{len(clustered_away)} outlet rewrites clustered away"
        )
    if known_appointments:
        armed = "skipped" if leadership_precheck_arms() else "SHADOW, not skipped"
        # lgtm[py/clear-text-logging-sensitive-data] CodeQL false positive (alert #34): public employer names/counts or a variable NAME, never a credential value.
        print(
            f"[{collector}] cross-language appointments already held: "
            f"{known_appointments} ({armed})"
        )
    if unread_duplicates:
        print(
            f"[{collector}] dedup before the read-through: {unread_duplicates} "
            f"record(s) extracted, found already held, and settled without "
            f"buying an interpretation"
        )
    if classify.STATS["gate_calls"]:
        print(
            f"[{collector}] gate: {classify.STATS['gate_calls']} screened, "
            f"{classify.STATS['gate_rejects']} dropped cheap, "
            f"{classify.STATS['full_calls']} full read-throughs "
            f"(cap {classify.READTHROUGH_CAP}/run)"
        )
    # Stage 3, printed even when it wrote nothing — especially then. A run whose
    # extraction worked and whose interpretation failed stores no rows and must
    # say why in the step log, not leave a reader to infer it from a row count.
    # Every deferral here cost an extraction call that bought nothing.
    if classify.STATS["read_skipped_strong"] or classify.STATS["read_bought_weak"]:
        # NOT `skipped` — that name holds the already-seen count, which the
        # health verdict below now depends on. Rebinding it here silently fed
        # the wrong number to anything added after this point.
        strong = classify.STATS["read_skipped_strong"]
        bought = classify.STATS["read_bought_weak"]
        print(
            f"[{collector}] second pass: {bought} bought, {strong} skipped "
            f"because extraction's own sentence stood on its own "
            f"({100 * bought // max(bought + strong, 1)}% of records needed a "
            f"frontier read-through; TIT_READ_ALWAYS=1 buys them all)"
        )
    if classify.STATS["read_calls"] or classify.STATS["read_served"]:
        print(
            f"[{collector}] read-through ({classify.READ_MODEL}): "
            f"{classify.STATS['read_written']} written, "
            f"{classify.STATS['read_unavailable']} unavailable, "
            f"{classify.STATS['read_ungrounded']} refused as ungrounded, "
            f"{classify.STATS['read_hedged']} hedged"
        )
        deferred_reads = (classify.STATS["read_unavailable"]
                          + classify.STATS["read_ungrounded"])
        if deferred_reads:
            print(
                f"[{collector}] {deferred_reads} record(s) deferred whole: "
                "extraction was paid for and no read-through could be written. "
                "Nothing was stored with a blank differentiator; the next run "
                "retries them (TIT_READ_MODEL=off reverts to the fused call)"
            )
    if classify.STATS["full_calls"]:
        n = classify.STATS["full_calls"]
        print(
            f"[{collector}] read size: avg {classify.STATS['full_chars_sent'] // n} "
            f"chars sent of {classify.STATS['full_chars_raw'] // n} fetched "
            f"(cap {classify.FULL_READ_CHARS})"
        )
        # The waste ratio, measured on every run rather than discovered in a
        # month-end audit. The gap between the two numbers is reads that
        # stored nothing: a model NO after the gate said yes, a validate
        # rejection the precheck could not see, or a post-read duplicate.
        # Each of those is ~$0.00128 spent on a row the page never got.
        kept_rows = classify.STATS["read_stored"]
        print(
            f"[{collector}] reads bought vs rows stored: {n} read-throughs, "
            f"{kept_rows} rows "
            f"({store.reads_to_rows_pct(n, kept_rows)}% of reads became rows)"
        )
    if classify.STATS["prompt_tokens"]:
        cached = classify.STATS["cached_tokens"]
        total = classify.STATS["prompt_tokens"]
        line = (f"[{collector}] tokens: {total} prompt "
                f"({cached} cached, {cached * 100 // max(total, 1)}%), "
                f"{classify.STATS['completion_tokens']} completion")
        if classify.STATS["usd"]:
            line += f", ${classify.STATS['usd']:.4f} this run"
        print(line)

    if dry_run:
        print("\nDRY RUN — nothing was written.")
        conn.rollback()
        return 0

    # Everything this run queued goes as one batch. Deliberately after the dry
    # run returns: a rehearsal must not spend, and must not leave a queue behind
    # for a real run to submit on its behalf.
    if classify.read_batch_enabled():
        sent, note = classify.submit_pending()
        if note:
            print(f"[{collector}] {note}")
        if sent:
            print(f"[{collector}] those {sent} record(s) publish on a LATER run: "
                  "the batch window is 24h, which is what batching costs")

    # Fail loud (spec 6 rule 4). Two distinct breakages, both of which look
    # like a quiet day if you only count stored rows:
    #   - found nothing at all: the feed or the query is broken
    #   - found plenty and kept none of it, with nothing even landing as a
    #     duplicate: the classifier or a guard is broken, not the news
    # A degraded month is not a broken collector. Paid reads being off is a
    # budget decision the owner made, working exactly as designed, so a run
    # that stored only its free rows must not read as an outage — but it must
    # not read as "ok" either, because the depth on the page is not the depth
    # the product normally has. It reports `degraded` with the reason named,
    # and it does not trip `everything_rejected`: no guard rejected anything.
    running_degraded = month_deferred > 0
    # `skipped` (already seen) is NOT a rejection, and leaving it out of this
    # test is what made the SEC pair cry wolf every weekend. sec_edgar and
    # sec_form_d read a fixed-size window of the most recent filings; SEC
    # publishes nothing Saturday or Sunday, so both runs re-read Friday's
    # filings, every one of them already in the seen-ledger. That is the
    # quietest possible healthy run — no guard rejected anything, the classifier
    # was never even reached — and it reported "every candidate rejected" beside
    # its own "0 rejected", and exited non-zero, so `collect` went red both
    # weekend days (2026-08-01 and 08-02; the Friday run stored 1 and 3 rows
    # normally). A collector that is red two days in seven for a calendar it
    # cannot control is a collector nobody reads the health of.
    #
    # So the test is now "did anything actually REACH a guard": at least one
    # candidate must have got past the already-seen skip. Nothing here loosens a
    # filter — no verdict, threshold or guard changes, and a run that truly
    # reaches the guards and is rejected wholesale still degrades exactly as
    # before.
    everything_rejected = (len(kept) > skipped and stored == 0 and duplicates == 0
                           and not running_degraded)
    # A run that mostly hit a busy provider stored little through no fault of
    # the pipeline. That is still not "ok": it means coverage has a hole that
    # only the next run can fill, and silence about it is how a throttled
    # source looks like a quiet news day for a month.
    mostly_throttled = throttled > 0 and throttled >= max(1, len(kept) // 2)
    # And a run whose GATE errored on a fifth of its candidates did not have a
    # quiet news day either - it had an outage. The ceiling is deliberately
    # lower than the throttle one: a throttle is the provider saying "later",
    # an error is the provider saying nothing at all, and on 2026-08-03 the
    # rate was 85.7% for eight hours with nothing anywhere reporting it.
    GATE_ERROR_CEILING = 0.2
    mostly_errored = (gate_errored > 0
                      and gate_errored >= max(1, int(GATE_ERROR_CEILING * len(kept))))

    # A DIFF-shaped collector emits a row only when something MOVED, so counting
    # emitted rows as `items_found` marks a perfectly healthy quiet day
    # `degraded` (store.report_health downgrades any zero) every single day,
    # until nobody reads the health page any more. Such a collector publishes
    # what it actually READ as LAST_RUN['read'], and health is measured on that.
    # Nothing changes for any other source: there the two are the same number,
    # and a run that reads nothing is still degraded.
    observed = (getattr(module, "LAST_RUN", None) or {}).get("read")
    observed = found if observed is None else observed

    # NOT named `verdict`: `run()` binds a local `verdict` for the per-candidate
    # duplicate check a few hundred lines up, which shadows any module-level
    # function of that name and turns this call into a TypeError at the very
    # end of a run that has already spent its money.
    # Slices a third party refused with 429/503 and would not release inside
    # the capped waits. Read ONCE, here, from the shared helper, so no
    # collector has to remember to report its own throttling.
    throttled_slots = http_retry.exhausted_detail()

    # The run reached its own end, so nothing is owed an interrupted note.
    run_deadline.mark_closed(collector)

    # Built here rather than inline in the health row below. They sit
    # immediately after the DEGRADED marker, and ops_status prints only the
    # first 70 characters of the detail, so the order is: rationing first,
    # then what this run did not read, then the counts.
    markers = ""
    if deadline_stopped:
        markers += f"DEADLINE: {deadline_stopped} unread | "
    markers += resolve_note
    markers += source_markers(source)
    if throttled_slots:
        markers += f"THROTTLED: {throttled_slots} | "

    # GDELT selects leads from broad news themes. On 2026-11-28 the gate
    # judged every lead irrelevant, yet the completed batch failed CI.
    # Preserve the health warning and keep failures at other stages visible.
    gate_rejects = gate_reject_count() - gate_rejects_before
    gdelt_gate_only = (
        source == "gdelt" and gdelt.STATS["files_read"] > 0
        and gate_rejects > 0 and gate_rejects == len(kept) - skipped
        and gate_rejects == rejected
    )
    # Missing 15-minute files reduce coverage even if other files yielded rows.
    incomplete_gdelt = source == "gdelt" and bool(
        gdelt.STATS.get("files_failed") or gdelt.STATS.get("throttled_out"))
    broken, failed = run_outcome(observed=observed,
                                 everything_rejected=everything_rejected,
                                 mostly_throttled=mostly_throttled,
                                 mostly_errored=mostly_errored,
                                 running_degraded=running_degraded,
                                 slots_throttled=bool(throttled_slots
                                                      or deadline_stopped),
                                 incomplete_files=incomplete_gdelt,
                                 gdelt_gate_only=gdelt_gate_only)

    # The health row is also the spend ledger now. Every number printed above
    # is persisted with it, so drift shows up the next time anyone runs
    # ops_status instead of in a month-end total, and cost per stored row is
    # something you can plot rather than something you can remember.
    store.report_health(
        conn, collector,
        status="degraded" if broken else "ok",
        items_found=observed, items_stored=stored,
        # The funnel goes into the ledger with the cost, so the coverage gap
        # (what the gate KEPT and the budget would not read) survives the step
        # log it used to live in. cost_projection.py reads exactly this.
        usage=classify.usage_snapshot(
            candidates=len(kept),
            budget_deferred=budget_deferred + month_deferred),
        # The read-through model rides in `detail` rather than a column of its
        # own: source_health has `model` and `gate_model`, adding a third would
        # be a migration, and a health row that cannot say WHICH model wrote the
        # prose is a ledger that cannot answer "when did the read-throughs
        # change" later.
        # DEGRADED goes FIRST, and that is not cosmetic: ops_status prints
        # `detail[:70]` per collector, so a marker appended at the end is
        # exactly the marker nobody sees. The one thing a reader must not have
        # to scroll for is "this run was rationed, the page is shallower than
        # usual".
        detail=((f"DEGRADED: monthly allowance spent, {month_deferred} "
                 "candidate(s) deferred unread; free collectors unaffected | "
                 if running_degraded else "")
                + markers
                + f"{duplicates} dup, {rejected} rejected, {throttled} deferred"
                # already-seen lived only in the step log, so the health page
                # showed "0 dup, 0 rejected, 0 deferred" for a run that had in
                # fact skipped all 10 candidates as already held — three zeroes
                # that read like a broken collector and named no cause. It is
                # the difference between "nothing came back" and "nothing came
                # back that we do not already have", so it belongs here.
                + (f", {skipped} already seen" if skipped else "")
                + (f" | read-through {classify.READ_MODEL}: "
                   f"{classify.STATS['read_written']} written, "
                   f"{classify.STATS['read_unavailable'] + classify.STATS['read_ungrounded']}"
                   " deferred"
                   if classify.STATS["read_calls"] or classify.STATS["read_served"] else "")
                + (f", {gate_errored} gate-errored" if gate_errored else "")
                + (" | every candidate rejected" if everything_rejected else "")
                + (f" | {throttled} deferred to the next run, provider was busy"
                   if mostly_throttled else "")
                + (f" | GATE ERRORING: {gate_errored} of {len(kept)} candidates "
                   "were never judged, they retry next run"
                   if mostly_errored else "")),
    )
    conn.commit()

    if everything_rejected:
        print(f"\n[{collector}] DEGRADED: {found} candidates, none stored, none duplicate.",
              file=sys.stderr)
    if mostly_errored:
        print(f"\n[{collector}] DEGRADED: the gate errored on {gate_errored} of "
              f"{len(kept)} candidates and judged none of them. They are NOT "
              f"marked seen and retry on the next healthy run.", file=sys.stderr)
    if running_degraded and not failed:
        # Said on stdout, not stderr, and it exits 0: the run is a success that
        # was rationed. ops_status and the health page still show `degraded`.
        print(f"\n[{collector}] DEGRADED but not failed: the monthly allowance "
              f"deferred {month_deferred} paid read(s). Everything free ran. "
              "This is the budget guard working, so the run is green.")
    return 1 if failed else 0


# A news run stores a dozen rows and every one of them is worth reading. A
# structured backfill stores thousands, and printing five lines each pushes the
# step log past what GitHub keeps, which costs the run its diagnostics at
# exactly the moment they matter. Full detail for the first hundred, a heartbeat
# after that.
PRINT_IN_FULL = 100


def _should_print(stored: int) -> bool:
    return stored <= PRINT_IN_FULL or stored % 250 == 0


def _print_signal(s) -> None:
    # Show which basis the geography came from. A row can be stored on employer
    # HQ alone, and printing a bare "None" for country hides that entirely.
    if s.country:
        where = ", ".join(p for p in (s.city, s.country) if p)
    elif s.hq_country:
        where = ", ".join(p for p in (s.hq_city, s.hq_country) if p) + " (HQ)"
    else:
        where = "unknown"

    print(f"  STORE   {s.company} — {s.headline[:70]}")
    print(f"          {s.pillar} / {s.signal_direction} / {s.confidence}")
    print(f"          {where}   published {s.published_date or 'unknown'}")
    print(f"          read-through: {s.talent_readthrough[:100]}")
    print(f"          source: {s.source_url[:90]}")


def _fixture_items() -> list[dict]:
    from pathlib import Path
    fixture = Path(__file__).parent / "tests" / "fixtures" / "google_news_sample.xml"
    return google_news.parse(fixture.read_bytes(), query="offline-fixture")


def _stub_classify(item: dict) -> dict | None:
    """Deterministic stand-in so --offline exercises the whole path without
    spending a cent. Never used in a real run."""
    text = item.get("raw_text", "")
    lowered = text.lower()
    if "appoint" in lowered or "chief executive" in lowered or "steps down" in lowered:
        pillar, direction = "leadership_change", "neutral"
    elif "pay" in lowered or "salary" in lowered or "bonus" in lowered:
        pillar, direction = "rewards_comp", "comp_shift"
    elif "office" in lowered or "remote" in lowered or "hybrid" in lowered:
        pillar, direction = "how_we_work", "neutral"
    else:
        pillar, direction = "company_development", "hiring"

    city = next((c for c in ("Dublin", "London", "Berlin", "Amsterdam", "Paris")
                 if c.lower() in lowered), "")
    country = next((c for c in ("Irish", "German", "French", "Dutch", "British")
                    if c.lower() in lowered), "")
    country = {"Irish": "Ireland", "German": "Germany", "French": "France",
               "Dutch": "Netherlands", "British": "United Kingdom"}.get(country, "")

    return {
        "is_talent_signal": True,
        "company": (item.get("headline", "").split()[0] or "Unknown"),
        "pillar": pillar,
        "signal_direction": direction,
        "city": city,
        "country": country,
        "confidence": "reported",
        "headline": item.get("headline", ""),
        "summary": item.get("headline", ""),
        "talent_readthrough": "Offline stub — not a real read-through.",
        "predicted_outcome": "",
        "check_after_date": "",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect talent intelligence signals.")
    parser.add_argument("--dry-run", action="store_true", help="show what would be stored")
    parser.add_argument("--offline", action="store_true", help="fixtures only, no network or LLM")
    parser.add_argument("--run-index", type=int, default=0, help="0 or 1, for segment rotation")
    parser.add_argument("--limit", type=int, help="cap candidates, for cheap testing")
    parser.add_argument("--source", choices=sorted(SOURCES),
                        default="google_news", help="which collector to run")
    parser.add_argument("--publish", action="store_true",
                        help="after storing, push unpublished rows to WordPress")
    args = parser.parse_args()

    if args.offline and not args.dry_run:
        parser.error("--offline is only meaningful with --dry-run")

    if args.offline:
        # --offline means what it says. `build_signal` otherwise resolves one
        # employer over the network for a row that would store placeless, and a
        # dry run whose whole promise is "no network call" must not make one.
        os.environ.setdefault("TIT_IDENTITY_LOOKUP", "off")

    code = run(dry_run=args.dry_run, offline=args.offline,
               run_index=args.run_index, limit=args.limit, source=args.source)

    if args.publish and not args.dry_run:
        pub = _publish()
        if pub == GUARDRAIL_OVERDUE_EXIT:
            # Never let the guardrail code mask a collection failure, and never
            # let a collection failure swallow the guardrail: the marker file
            # carries the guardrail to collect.yml whatever the exit code.
            marker = os.environ.get("TIT_GUARDRAIL_MARKER")
            if marker:
                with open(marker, "w") as fh:
                    fh.write("overdue\n")
            code = code or GUARDRAIL_OVERDUE_EXIT
        else:
            code = max(code, pub)
    return code


#: Exit code for "published fine, but a guardrail finding is past its grace
#: window". collect.yml maps it to the separate `guardrail-overdue` job.
GUARDRAIL_OVERDUE_EXIT = 4


def _publish() -> int:
    """Publishing is separate from collecting on purpose: a failed push must
    never lose collected rows, and rows stay unpublished until WordPress has
    actually accepted them."""
    conn = schema.connect()
    try:
        # Health first and never fatally: a stale timestamp is a much smaller
        # problem than a lost signal, so a failure here must not stop the
        # records being sent.
        try:
            sent_health = publish.publish_health(conn)
            if sent_health:
                print(f"[publish] health for {sent_health} collectors")
        except Exception as exc:
            print(f"[publish] health not sent: {exc}", file=sys.stderr)

        result = publish.publish(conn)
    except publish.PublishError as exc:
        if getattr(exc, "overdue_only", False):
            # Clean rows already went out; only the escalation is left. Its
            # own code, so the workflow can go red on it in a separate job
            # and a collection failure is never hidden behind it (or it
            # behind one).
            print(f"\nGUARDRAIL OVERDUE (clean rows were published): {exc}",
                  file=sys.stderr)
            return GUARDRAIL_OVERDUE_EXIT
        print(f"\nPUBLISH FAILED: {exc}", file=sys.stderr)
        return 1

    print(f"\n[publish] sent={result['sent']} stored={result['stored']} "
          f"duplicate={result['duplicate']} errors={len(result['errors'])}")
    for err in result["errors"][:10]:
        print(f"  ERROR  row {err.get('index')}: {err.get('error')}")

    # Partial failure is still failure: the workflow must go red.
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
