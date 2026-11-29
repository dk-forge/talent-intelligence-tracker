# Handover — Talent Intelligence Tracker

---

## 2026-09-21: an owner ruling can rename, recount or split a row

`adjudicate_guardrail.py --from-spec` now applies an owner-ruled spec whose
`correction` carries `corrected_company`, `corrected_headcount`,
`corrected_amount_text`, `corrected_summary` or `corrected_talent_readthrough`,
and a new `"action": "split"` with `"rows": [...]`. The two-referee path can
produce none of these (tested, mutation-proved). A rename moves the
content_hash, so a live row is withdrawn on the site, revised locally, and the
replacements are published in the same run. Re-applying a spec changes nothing.
Queue it exactly like any other spec (`drain-writers.yml`
`enqueue=adjudicate-rows.yml`, `from_spec=`). First use:
`analysis/adjudications/2026-09-21-amount-23344cfec1156a226e3bc355bae49768.json`
splits "Elite Metal Finishing and Machine Sciences $40M" into Elite Metal
Finishing ($10 million, 170 jobs) and Machine Sciences Corporation (about $32
million, 70 jobs), both `outbound_investment`, neither in the raise total.

**Ceiling:** a LIVE row whose correction does not move the hash (a headcount or
amount wording alone) is refused, because the site has no in-place door for
those fields. Details: TECHLOG, same date.

---

## 2026-09-21: a daily main-green check

`main_green.py` + `.github/workflows/main-green-check.yml` (08:47 UTC daily,
and on dispatch) read the Actions API and report PASS / FAIL / UNKNOWN for
`tests.yml`, `style-standard.yml` and `card-contract.yml` on main. No run is
UNKNOWN, never green. Anything but all PASS is a red run (so `ci-alert.yml`
mails it) and one running issue titled "Main is not green", which closes
itself on the next all-PASS run. Detail in TECHLOG, same date.

---

## 2026-09-21: guardrail findings are put to the two referees automatically

`auto-adjudicate-guardrails.yml` (every six hours, `auto_adjudicate.py`) does
what the entry below did by hand. It never writes the database: an agreement
is committed as an `agree-dry-run` spec and applied through
`drain-writers.yml enqueue=adjudicate-rows.yml from_spec=`. Everything it
cannot settle is one line in the issue "Guardrail findings that need a
ruling" (label `guardrail-ruling`), which closes itself when empty. Caps:
$0.25 a run, $3.00 a calendar month, state in
`data/auto_adjudicate_state.json`. A manual dispatch is a dry run and calls no
model. Details: TECHLOG 2026-09-21.

**Waiting on the owner the day it shipped:** TikTok $980M (the referees both
say edit to `project_finance` and differ on $196M contributed against $980M
registered), Brandeis $10M and Elite Metal $40M (no evidence page could be
read). All three are session-raised, on no grace clock, and redden nothing.

---

## 2026-09-21: the four overdue guardrail findings that reddened every data job since 2026-09-20 evening

`guardrails.py` was printing 4 findings past their grace window, and every
collect / collect-press / collect-structured / enrich / drain-writers run on
main exited non-zero after publishing.

**All four, and their end states:**

1. **`amount/734d99623f823e79e2d549649cd1abdf` Ominimo $1.6bn** and
   **`amount/465b406cd7cbe680aae7716507450719` Sapien $180M**: rejected
   2026-09-15 as valuations (not raises), already live, past the 72h LIVE
   grace window (158h). The row-level fix (PR #169, 2026-09-20) already
   cleared `funding_amount_usd` for both and made it stick past
   `schema.backfill_funding_usd()`. What was still wrong was the LEDGER: the
   guardrail finding stayed `state='rejected'` because the 2026-09-17 apply
   run never got as far as `guardrails.review()` for either row (the
   now-fixed `SharedNoteRefused` on identical notes killed the batch before
   it reached the state write). Re-ran `adjudicate_guardrail.apply_from_spec`
   against the live database with the existing owner-ruled specs
   (`analysis/adjudications/2026-09-17-amount-*.json`) and confirmed both
   findings move to `accepted` — the code path that does this (PR #169's
   closed-finding edit branch in `apply_decision`/`apply_from_spec`) was
   already correct, it had simply never been re-run since the note fix
   landed. **End state: `accepted`.** Amounts stay cleared; rows stay
   published as real, undisclosed-amount funding events.
2. **`amount/7a788f5c7491918c805221920e4d98f1` OpenAI $40bn**: open, held
   back (never published), 224h against a 192h HELD window. Source is
   OpenAI's own `openai.com/index/march-funding-updates/`, $40B at a $300B
   post-money valuation — the well-documented March 2025 round. Tried the
   two-referee adjudicator twice (`--row`): both times the evidence pipeline
   returned UNKNOWN. Both the live page and its Wayback copy
   (`web.archive.org/web/20260908024047/...`) strip down to 769 characters of
   readable text after stripping HTML, under the 800-character
   `EVIDENCE_MIN_CHARS` floor — the page's real content is client-rendered and
   the static HTML is mostly boilerplate. **End state: still `open`, UNKNOWN,
   left there.** This is not a data question a session can settle by reading
   the number off the row: the pipeline could not confirm the source says what
   the row claims, and inventing that confirmation would be the wrong kind of
   fix. Needs a human with a browser (or a corroborating outlet with enough
   text) to actually read the announcement, or a second attempt with an
   evidence fetcher that can render JS. Left as the one remaining overdue
   finding; the next collect/enrich run will still be red for this reason
   alone, correctly.
3. **`vehicle_name/0e83122d231fc2ffaa1f9310f3be247b` Digital Realty $80M**:
   open, held back, 225h against the 192h HELD window. Flagged by the
   vehicle-name check's `realty\b` pattern (aimed at single-property SPVs),
   but Digital Realty is the real, publicly traded data-center operator
   (NYSE: DLR) — a false positive on the name pattern, and the row's own
   `money_basis` is already `outbound_investment` (never summed as a raise).
   Tried routing it through the two-referee `--key vehicle_name/...` path
   (PR #172): confirmed live that this asks the WRONG question — the referee
   prompt only ever asks about a funding figure, never "is this issuer name
   really a vehicle" — and got a genuine disagreement between the two
   referees on a question that was never the actual one (spec:
   `analysis/adjudications/2026-09-21-amount-0e83122d...json`, discarded, not
   applied). PR #173 added a direct `accept_keys`/`reject_keys` door to
   `adjudicate-rows.yml` for exactly this class of finding ($0, no referee).
   **End state: `accepted`**, applied through it, 2026-09-21.

**Brandeis (`24351a64d835a6d01ddc4fe727ab88b2`, $10M campus gift) is NOT one
of the four** — its finding is not past grace. It remains the philanthropic-
gift UNKNOWN named in the 2026-09-14 entry below: no `money_basis` value
means "a gift", so the conservative move if it were ever touched is an
owner-ruled spec clearing the amount on that ground, never inventing a basis
by analogy. Left untouched here.

**Code, and where the real bug actually was.** `apply_decision`'s edit branch
(PR #169) already flips `rejected` to `accepted` correctly on a single
connection — confirmed by re-running it directly against a copy of the live
database. That is why the first re-apply attempt (2026-09-20, `run
35531602857`, "both APPLIED") looked like it worked and still left the ledger
`rejected` on main: `apply_decision` runs on a run's LOCAL copy, but the
commit step then resets to `origin/main` and calls `merge_db._merge_guardrails`
before the push, and THAT is where the newer state was thrown away.
`_merge_guardrails` read "the destination already has a non-null
`reviewed_at`" as "keep the destination forever" — right the first time a
finding is decided, and wrong the second: the destination's `reviewed_at` was
the OLD 2026-09-15 rejection, so every push since kept `rejected` and dropped
the newer `accepted` state, silently, run after run. Fixed in `merge_db.py`
to compare `reviewed_at` timestamps: a side only wins a review against a side
with none, or an OLDER one. "Reviewed beats unreviewed" is unchanged
(`test_a_humans_acceptance_beats_a_later_automatic_write` still passes); what
changes is that a genuinely newer decision can now reach the committed
ledger.

Two regression tests, both mutation-proven (reverting the fix reds the new
tests alone, nothing else): `tests/test_merge_db.py::
test_a_genuinely_newer_review_beats_an_older_one_on_the_same_finding` and its
mirror for arrival order, plus `tests/test_adjudicate_guardrail.py::
test_a_closed_finding_edit_accepts_the_finding_and_clears_the_grace_clock`
for the single-connection half of the path (no mocks, real `schema`/
`guardrails`).

**Applied through the queue, never locally:** the two `from_spec` re-applies
and the two-referee `--row` adjudication for OpenAI and Digital Realty both
went through `drain-writers.yml -f enqueue=adjudicate-rows.yml`, dry run
first. See the PR and run links in this session's report.

---

## 2026-09-20: Ominimo and Sapien valuation ruling — the first apply attempt silently reverted, root cause fixed

PR #169's 2026-09-17 apply run reported both `amount/734d99...` and
`amount/465b406...` as APPLIED, but the pushed database still carried
`funding_amount_usd` unchanged for both. Cause: `schema.backfill_funding_usd()`
runs on every `schema.connect()` and re-derives `funding_amount_usd` from the
still-present `funding_amount` text whenever the USD column is NULL — it
cannot tell "never parsed" from "deliberately cleared", so the very next
`connect()` after the edit put the valuation straight back into the total the
edit had just removed it from. Fixed by restricting the backfill to
`revision = 1` (pipeline/schema.py) — a later revision is always a deliberate
correction, never an oversight to fill in. Also fixed a `SharedNoteRefused`
that made the 2026-09-17 run's Sapien half raise uncaught: both spec files'
`note` field was identical text, refused as a duplicate note against a
different finding; each now names its own row and quotes its own source
sentence. Re-verified end to end (apply, then a fresh `connect()` to replay
the backfill) that both rows now stay cleared.

---

## 2026-09-16 (run 3 READ): the brake worked, the word is read, funding is STILL UNKNOWN, and it stops here

Run 35099742572 fired the new mid-run brake after 20 readable rows:
`openai/gpt-4o-mini failed 18 of 20`. **$0.1214 spent** against a $1.31
estimate, so the brake saved about $1.19 rather than paying out the sample.

**THE CAUSE IS NOW READ, NOT CORRELATED.** `openai/gpt-4o-mini` writes `"verdict": "neutral"` for `signal_direction`: it echoes the stored VALUE into the verdict slot instead of grading it. All 18 failing rows have stored direction `neutral` and all 18 captured answers carry `"verdict": "neutral"`. The other five fields in the same answers are graded correctly with legal verdicts, so this is one field's vocabulary bleeding into the verdict vocabulary, not a refusal and not a reasoning failure. The prompt change did not stop it and may have made it likelier: telling the referee that "neutral is an ordinary value of signal_direction" puts the word `neutral` in the same paragraph as the verdict words.

**Funding is STILL UNKNOWN and no fourth run was bought**, per the owner's
ruling. Only 2 of 20 readable rows parsed. **The standing accuracy numbers are
run 2's**, in the section below and in the TECHLOG: company 98.4 percent
(n=62), amount 97.2 (36), headcount 100 (39), country 95.5 (44), direction 100
(63), event type 98.0 (49), funding UNKNOWN on every field.

**Spend: $0.8503 + $0.9345 + $0.1214 = $1.9062 of the $20.00 grant; about
$18.1 remains.**

**If a fourth run is ever authorised**, the fix it needs is to stop the stored
value reaching the verdict slot for `signal_direction` alone: put the value in
`source_value` only, and either rename that field's answer key, show a worked
example with stored `neutral` and verdict `correct`, or order the JSON so the
verdict precedes the field name. Do not weaken the vocabulary check to admit
`neutral` as a verdict: it would silently count an echo as a grade.

**Also note:** run 3 OVERWROTE run 2's `result-2026-09-16.json`. Run 2's file
is at commit 9af9efdd. The result filename carries a date, not a run, so two
runs on one day collide. Worth fixing before the next run.

---

## 2026-09-16 (run 3 dispatched, result NOT seen): vocabulary closed, neutral made gradeable, a mid-run brake added

**Run 3: https://github.com/dk-forge/talent-intelligence-tracker/actions/runs/35099742572**,
dispatched 13:06Z through `drain-writers`, priced **$1.31** against a $2.00
ceiling. **This session ended before it finished. Nobody has read its result.**
Read `analysis/extraction/result-2026-09-16.json` on main (run 3 overwrites the
run 2 file of the same name; run 2's numbers are preserved in the TECHLOG entry
of this date).

**What changed for it** (PR #156, merged):
- The prompt states the verdict vocabulary as CLOSED, names the consequence of
  a fourth word, says `not_stated` is the only way to decline, and says every
  stored value is gradeable INCLUDING `neutral`, which is an ordinary value of
  `signal_direction` beside hiring, displacement and comp_shift.
- `parse_answer` is UNCHANGED and stays all-or-nothing by owner ruling. A
  referee answer that cannot be fully read is UNKNOWN; the vocabulary check
  still refuses a fourth word rather than admitting one.
- `referee_to_stop()`: after 20 readable rows, a referee failing more than half
  stops the run instead of buying the rest of the sample. Recorded as
  `referee_stop`, distinct from `budget_stop` (the budget working exits 0; a
  broken referee reds the workflow).
- PR #152 (merged earlier) keeps 600 characters of an unparseable answer, so
  run 3 records the word the referee writes even if the prompt fix does not
  land it.

**Spend:** run 1 $0.8503 + run 2 $0.9345 = $1.7848 spent; run 3 priced $1.31,
so about **$16.9 of the $20.00 grant remains** once it settles. Confirm against
`budget.status_line()` rather than this arithmetic.

**Three things for whoever reads run 3:**
1. **If funding is judged**, the six field accuracies and the funding cells are
   the first complete read of extraction accuracy. **If funding is still
   UNKNOWN, say so plainly and STOP: the owner ruled no fourth run.** Read the
   parse failures first; they now carry the answer text.
2. **The recall page fold is NOT done, deliberately.** Accuracy was not
   published to `/talent-intelligence-tracker/recall/` while run 3 was in
   flight, because the figures would have been superseded within the hour and
   the funding cells said UNKNOWN for a REFEREE defect rather than a property
   of the tracker. The page publishes what the tracker MISSES (recall); accuracy
   is a different question and needs its own framing, a plugin version bump and
   a deploy. Do it from run 3's numbers, and do not put a field on the page
   whose cell is UNKNOWN.
3. **A referee stop or a preflight refusal is not a measurement failure.** Both
   exit before buying the sample; the rows already graded stand.

---

## 2026-09-16 (latest): the benchmark has numbers on 5 of 6 fields; funding is UNKNOWN because the second referee will not grade "neutral"

Run 35093665611: haiku-4.5 + gpt-4o-mini, 167 of 200 bodies read, **$0.9345**
spent (estimate $1.25, ceiling $2.00). Exit 2, red by design (a stratum judged
nothing). Result: `analysis/extraction/result-2026-09-16.json`.

**Overall** (correct + wrong is the denominator; 95% Wilson):

| field | judged | accuracy | interval |
|---|---|---|---|
| company | 62 | 98.4% | 91.4 to 99.7 |
| amount | 36 | 97.2% | 85.8 to 99.5 |
| headcount | 39 | 100.0% | 91.0 to 100.0 |
| country | 44 | 95.5% | 84.9 to 98.7 |
| direction | 63 | 100.0% | 94.3 to 100.0 |
| event type | 49 | 98.0% | 89.3 to 99.6 |

Unknowns per field: 33 `no_evidence`, 99 `no_verdict`, plus `not_stated_in_source`
(amount 30, headcount 18, country 8) and `referees_disagree` (company 6, amount
2, headcount 11, country 16, direction 5, event type 19).

**By region** (accuracy, n): US all six fields 100% on n of 4 to 9 (too thin to
quote; lower bounds 51% to 70%). Europe company 100% (24), amount 92% (13),
headcount 100% (15), country 89% (18), direction 100% (24), event type 94%
(18). RoW company 97% (30), amount 100% (19), headcount 100% (19), country
100% (17), direction 100% (32), event type 100% (25).

**By event type:** **funding UNKNOWN on every field (0 judged)**; hiring UNKNOWN
on amount and country, 1 to 2 judged elsewhere; leadership 94% to 100% on n of
16 to 31; pay 88% to 100% on n of 3 to 11; working practices 90% to 100% on n
of 6 to 21. Full cells in the TECHLOG entry of the same date.

**Why funding is UNKNOWN, and what is not known.** gpt-4o-mini failed to parse
on 99 of 167 rows, every one `field signal_direction carries no usable
verdict`. 93 of the 99 have a stored direction of `neutral`; all 38 readable
funding rows failed; haiku answered all 99. The word gpt-4o-mini wrote is
UNKNOWN because a parse failure did not keep the answer. This is a referee
finding and says nothing about how funding rows are extracted.

**Spend against the $20.00 grant:** run 1 $0.85 + run 2 $0.93 = **$1.78**;
about **$18.2 remains**.

**Open, needs a decision before more is spent:** (a) a third run at $1.25 after
`fix/benchmark-keep-answer` lands, to read the offending word; (b) whether
`parse_answer` should salvage the five fields that did parse when one carries
an invented word (today it is all-or-nothing so a truncated answer cannot be
counted); (c) whether the direction wording in the prompt needs a line telling
the referee that `neutral` is a value to be graded correct or wrong like any
other. None of these was taken unasked.

## 2026-09-16 (aggregator rows): the classifier was two questions in one, the store had never heard of the host, 23 of 82 re-chased to a named outlet, 59 UNKNOWN, the live door is a decision the owner keeps (branch `fix/aggregator-sourced-rows`, PR open, not merged)

**Decided by two agents, not the owner (his 2026-09-16 ruling): this is the
doer's half, and every decision below carries its evidence for the verifier.**

**1. The classifier was wrong on 4 of 83, and the corrected rule finds 82.**
`frame.cites_a_provider` reads four fields for a provider NAME; that is the
right gate for a committed public sample and the wrong classifier for "is this
row aggregator-sourced". Of its 83: two are SEBI Regulation 30 filings served
by the Bombay Stock Exchange for a listed company whose NAME contains a
provider's name (a primary document), one is a named outlet's article about a
provider raising money, one is the bylined newsroom on a provider's domain that
`national_press._EDITORIAL_EXCEPTIONS` already treats as a publisher. The new
`frame.sourced_from_an_aggregator(row)` asks one thing, who served the
document, and is `validate.is_aggregator_host`, the write path's own
predicate. It finds **82**: 79 on the provider's app host, plus the THREE
`*.yahoo.com` rows the 2026-07-30 correction script was written for and never
applied to, because that script had no workflow. `cites_a_provider` stays the
frame gate; the two functions are pinned apart by
`tests/test_extraction_benchmark.py::test_aggregator_sourced_is_narrower_than_cites_a_provider`.

**2. Why 79 rows got in: two layers, one rule, two lists.**
`validate._BLOCKED_SOURCE_HOSTS` held four general news aggregators.
`collectors/national_press._AGGREGATOR_HOSTS` held the commercial providers
(base64, standalone-brand rule). The 2026-07-30 fix unified how the two layers
MATCH (registrable domain) and left them holding different LISTS, so the feed
loader refused the provider's feeds while the store accepted the provider's
pages one at a time through Google News. `validate._blocked_hosts()` is now the
UNION, read from the loader, and `is_aggregator_host` honours the loader's
editorial exception by exact host. `tests/test_canonical_source_host.py::
ThePlantedProviderRow` plants a provider URL of exactly the live rows' shape
and proves `precheck` refuses it before any model is paid; the exchange filing
and the newsroom are pinned as accepted. **Mutation-proven:** with
`pipeline/validate.py` reverted to main, 11 tests fail; restored, all pass.

**3. The re-chase, $0.00, through `correct_aggregator_sources.py`.** The
provider serves its note pages behind a bot wall (HTTP 403, no canonical), so
the existing canonical route found nothing for all 79. A second route now
chases the EVENT the way `tripwire_chase` chases a lead: the row's headline
with the masthead stripped goes to the Google News RSS index, and a candidate
is accepted only on the WHOLE rule (outlet not an aggregator, employer in the
title, the headline money figure in the title normalised, inside 30 days),
earliest outlet credited. Deterministic on purpose: matching a name, a figure
and a date is not a judgement, so the two-referee adjudicator was not spent on
it; a row that would need a referee is UNKNOWN, not guessed. **Dry run against a
copy of the committed database, 2026-09-16: 82 targets, 23 re-pointed (2 via
canonical: the 7-Eleven and Haus Cramer yahoo rows to cstoredive.com and
just-drinks.com; 21 via the index), 59 UNKNOWN.** UNKNOWN by reason: 31 the
index held only the provider's own note; 9 the index returned no candidate; 13
a candidate but the employer or the figure was not in its title; 4 no money
figure in the headline (HSBC, Medicall, Boheng, Marwood: a referee's question);
1 candidates outside the window; 1 employer absent. Every UNKNOWN is printed
with its content_hash in the run log, redacted (`provider_names.redact` on
every line: the run log of a public repo is a tracked artifact). Nothing
retracts; retraction of published rows is the owner's door.
Workflow `correct-aggregator-sources.yml` (dispatch only, `talent-collect`,
merge_db shape, wired into the drainer), queue it, never dispatch it. Three of
the 21 credited outlets deserve a second look by the verifier (a market-data
site, a crypto trade title, a small Indian startup blog): they pass the rule
because "outlet" is tested only against the blocklist.

**4. The live door is CLOSED, by a standing decision, and this branch did not
open it.** All 82 rows are published. `/correct`'s allowlist
(`tit_correctable_columns()`) does not carry `headline`, `source_url` or
`source_name`, and `tests/test_form_d_correction.py::
test_the_correction_route_writes_those_two_columns_and_nothing_else` forbids
them by name so a correction bug can never rewrite what a document said. The
first cut of this branch widened it (plugin 1.88.7) and that test went red;
widening a guard to pass is the thing the rules forbid, so it was reverted.
Consequence: `--apply` today raises `PluginTooOld` on the first published row
and writes NOTHING, locally or live; the dry run is the whole result. **Owner
decision, one line each way:** (a) allow the three columns in
`tit_correctable_columns()` and adjust that test, then queue the workflow
with `dry_run=false` and the 23 land in place with their hashes unchanged and
the provider's masthead off the public headline; or (b) leave the door shut,
in which case the 82 stay live as they are and only retraction (his) or a
withdraw-and-republish moves them. The repo is right either way; the page is
wrong until (a) or (b).

**Spend: $0.00.** No model was called. Exit codes: suite 1923 passed with the
one red above (fixed by the revert; the targeted rerun of 280 tests passes,
exit 0); dry run exit 1 (rows left for a human, by design).

**A finding in passing:** running the offline suite modified
`data/talent_intel.db` in the worktree (0 insertions, 0 deletions, a header
or page write). Restored with `git checkout` before committing; not chased
here.

---

## 2026-09-16 (later): the first paid benchmark run judged nothing; second referee replaced, preflight added, re-run queued

**What happened.** Actions run 35085956345 spent **$0.85** and judged **0 of 200**.
`openai/gpt-5-mini` answered none of its 164 requests; claude-haiku-4.5 answered
all 164 readable bodies. Two referees must agree, so every readable row became
`no_verdict` and every stratum judged nothing (exit 1). The 36 `no_evidence`
rows are the separate, expected class. The failed result is kept as
`analysis/extraction/result-2026-09-16-no-second-referee.json`.

**Cause.** gpt-5-mini billed nothing on 164 requests: a 4xx before generation,
not a truncation. `classify._call` sends `temperature: 0` and the GPT-5 family
refuses it. The harness recorded only the exception's class name, so the exact
refusal text is gone with that run. Third GPT-5 model to answer nothing through
this door (TECHLOG, same date).

**Fixed (fix/benchmark-second-referee).** Second referee is now
`openai/gpt-4o-mini` (gpt-4o was priced first: $3.62 for the pair, past the
$2.00 ceiling). A referee's error message is recorded in the result file. A
preflight asks each referee one one-line question before any body is fetched
and refuses the run (exit 1) if either gives no answer.

**Re-run priced at $1.25** (haiku $1.10 + gpt-4o-mini $0.15), ceiling $2.00,
grant remaining about $19.1 before it. **The numbers go below when it lands.**

---

## 2026-09-16: extraction is measured against the ARTICLE BODIES for the first time; harness and 200-row sample landed, the paid run is queued and not yet run (branch `measure/extraction-benchmark`)

Three measurements existed here and none of them asked this question.
`measure_recall.py` asks what we missed. `ab_models.py` scores a challenger's
AGREEMENT with the incumbent, which is blind when both are wrong. The gate gold
set grades one yes/no question on 75 English items. Nothing graded the fields we
publish. `measure_extraction.py` does: the six fields a record IS - company, the
amount, the headcount, the country, the direction and the event type - against
the body of the article each row came from.

**How the sample was drawn** (`analysis/extraction/sample-2026-09-16.json`,
committed, reproducible from seed `extraction-2026-09-16`):

- **Frame:** the 8,268 current signals from the LLM extraction path
  (google_news, gdelt, national_press, press_archive, primary_chase,
  tripwire_chase) that carry a fetchable source URL. The structured collectors
  are excluded by name: grading a deterministic filing parser would be a
  measurement of something else under this heading.
- **Strata:** region x event type, 15 cells, floor of 5 per cell, otherwise
  proportional to the frame. US 32 / Europe 60 / RoW 108; funding 45, hiring 31,
  leadership 70, pay 17, working practices 37.
- **Multilingual:** the language mix is held INSIDE each cell, not globally - a
  global floor is satisfied by emptying one cell's foreign-language pool. 94 of
  200 are non-English by the draw-time proxy and 18 are in a non-Latin script.
  The proxy is coarse (non-Latin script, or a non-anglophone publisher); the
  MEASURED language of each body comes back from the referees and is reported
  beside it. Do not quote the proxy as the language finding.
- **Region is a proxy too, and it has to be:** it is read off the row's own
  stored country, which is one of the fields under measurement. A row filed in
  the wrong country sits in the wrong cell, and the graded country field is
  where that would show up.

**How a field is graded.** The owner's 2026-09-11 rule, unchanged: two referees
from different vendors, agreement only. Both correct is CORRECT; both wrong is
WRONG; a disagreement, a "this source does not settle it", or a referee that
gave no usable answer is UNKNOWN with the reason recorded. **The denominator is
correct + wrong alone.** An UNKNOWN is never a pass and never a failure, and a
PARSE FAILURE is counted apart from a wrong answer and can never reach a
denominator - the sibling stored 33 of 90 truncated, code-fenced answers as
rejections and measured a model on them.

Bodies are not stored (`signals` has no `raw_text`), so they are fetched at
grading time through `adjudicate_guardrail.fetch_evidence`: archived copy, then
publisher, then Wayback, and a read under the thin-read floor is refused rather
than guessed from. A row whose body cannot be read is UNKNOWN for all six fields
and spends NOTHING - the fetch happens before either referee is asked. A free
12-row probe on 2026-09-16 read 11 (one 403 from a publisher), across Japanese,
Arabic, Spanish, Swedish, French and English.

**THE MEASUREMENT HAS NOT RUN. The numbers are not in yet.** The paid run needs
`OPENROUTER_API_KEY`, which lives in Actions, and a new `workflow_dispatch`
workflow is not dispatchable until its file is on main. So the order is: merge
this branch, then queue the run - never dispatch it directly, it holds the
writer lock:

```bash
gh workflow run drain-writers.yml -f enqueue=extraction-benchmark.yml \
  -f inputs_json='{"ceiling":"2.00"}' -f reason='measure extraction accuracy against the bodies'
```

**Priced before it runs, as required.** DISCRETIONARY, against the owner's
one-time $20.00 grant. 200 items at 14,819 prompt characters each is **$1.43**
(claude-haiku-4.5 $1.10 + gpt-5-mini $0.34), read from the live OpenRouter price
list at estimate time. The run REFUSES to start if the live estimate is past its
ceiling; `CEILING_MAX_USD = 6.00` is a hard bar the program will not take an
argument past, and is asserted against the committed grant by a test. A budget
stop is UNDECIDED, leaves rows ungraded and is not a red run.

**When the run lands**, `analysis/extraction/result-<date>.json` carries the
per-field accuracy with 95% Wilson intervals, the same table by region and by
event type, the unknowns by reason, the parse failures by model and the measured
language mix. A stratum that judged nothing exits 2 and reds the workflow, so an
incomplete measurement is read rather than rounded to a pass. **Write the
numbers into this file in the same session the run lands.**

**This measures and moves nothing.** No model swap follows from it. If the
answer is poor, the next step is a decision the owner takes on the numbers.

### A finding the draw turned up, not fixed here

**83 of the 35,789 current rows cite a commercial data aggregator as their
source** (81 `google_news`, 2 `bse_india`, four hosts, all 83 published),
against the standing rule that an aggregator is a discovery pointer and never a
stored source. The first drawn sample contained one of them and CI caught it -
the local suite passed because the new sample file was not yet tracked when it
ran, and that guard reads tracked files. `frame.cites_a_provider` removes them
from the benchmark's frame (8,268 to 8,187), which is right for the benchmark
and is NOT a fix for the rows: they are still stored and still published.
Somebody has to decide whether they are retracted, re-chased to the publisher's
own article, or left. Listing them costs nothing:

```python
python3 -c "import sqlite3,sys; sys.path.insert(0,'.'); \
from analysis.extraction import frame; \
c=sqlite3.connect('file:data/talent_intel.db?mode=ro',uri=True); c.row_factory=sqlite3.Row; \
print([dict(r)['content_hash'] for r in c.execute('select * from signals where is_current=1') if frame.cites_a_provider(dict(r))])"
```

## 2026-09-13: every workflow that touches the host now runs on the Contabo VPS (branch `ci/host-jobs-run-on-the-vps`, PR open, not merged)

ChemiCloud's Imunify360 challenges every datacenter address, so from a
GitHub-hosted runner a live call gets HTTP 403 or the "One moment, please"
interstitial on a 2xx, and a job that reads that as an answer exits green
having done nothing. The owner whitelisted one fixed address, the Contabo VPS
(173.249.57.163), and registered it as the self-hosted runner
`atr-runner-talent-intelligence-tracker` (labels `self-hosted, Linux, X64,
contabo`; Ubuntu 24.04, Python 3.12, Node 22, lftp, php-cli).

34 workflows moved to `runs-on: [self-hosted, linux, contabo]`: every
`talent-collect` writer (collect, collect-press, collect-structured, the
backfills, the corrections, enrich, place-unplaced, recall, retract,
reverse-cityless-hq, tripwire, benchmark-diff), `deploy-plugin`,
`deploy-robots`, `host-watch`, `health-digest`, `money-basis-check`,
`landmarks`, `indeed-index` and `contrast-audit`. Stayed on `ubuntu-latest`
because they never touch the host: `tests` (hourly, zero host requests since
PR #138), `card-contract`, `style-standard`, `ci-alert`, `ci-noise-report`,
`self-heal`, `drain-writers` and `schedule-link-hygiene` (GitHub API only;
they dispatch writers, the writers do the host work), `backup-check`,
`archive-sources` and `link-check` (Wayback and source URLs, committed DB),
`ab-models`, `gate-classifier` (trains on the committed DB; carries
`WP_SITE_URL` it does not read).

One runner serialises the queue, which is a feature: the bunched cron
firings were part of what overloaded the shared host. `timeout-minutes`
counts from job start, and no moved workflow has `cancel-in-progress: true`.
The deploy's three per-run `apt-get install lftp` are now `command -v`
guarded and `setup-php` is skipped on the self-hosted box (php-cli 8.3 is
there). Two things the VPS lacks: `contrast-audit` needs a Chrome binary,
and `deploy-plugin`'s tests-are-green gate needs the `gh` CLI. `host-watch`
now probes from the whitelisted address, so it reports the origin's health,
not what a datacenter reader sees. Unproven until the runner takes one
scheduled job: `gh run list --workflow=collect.yml -L 1 --json runnerName`.
## 2026-09-14: a deterministic contradiction audit over every published money row; 2 stale verdicts and 11 wrong figures found, both corrections queued through the machinery (branch `fix/money-basis-contradiction-audit`)

`correct_money_basis.py --check` was one question: is any figure unjudged?
It now asks three, all offline against the committed database and before the
site is consulted, because a wrong number is wrong whether or not the host
answers today (it 504'd on 2026-09-12 and 09-13 and the check read UNKNOWN
both days):

1. **unjudged** (unchanged): a figure nothing examined.
2. **stale verdict**: a published row summed as `company_raise` that
   `money_raised.basis()` now excludes. The definition learned two phrases in
   this branch: the noun form of an outbound spend anchored on the employer
   ("PepsiCo's $59 million investment in", "inversión de US$59 millones de
   PepsiCo") and a project licence ("secures investment certificate"). Both
   write-path and correction pass share them, so the re-judgement is the same
   function the pipeline calls. **Measured: 2 published rows, $1.04bn** (TikTok
   $980M, PepsiCo $59M), the exact two the owner named. The correction pass's
   dry run: published total $721.93bn to $720.89bn; three unpublished rows also
   move (Nvidia $709bn project_finance, two Alibaba public offerings) through
   the pre-existing capital_event branch, none of them in a total.
3. **figure**: a published `company_raise` row whose stored USD figure equals a
   number the text attributes to a valuation, a project's cost, a purchase
   price or a revenue figure, and to no raise-verb figure. The basis is right
   and the AMOUNT is wrong, and only the source can say what it should be, so
   these are named with the key the referees take and never re-judged by
   pattern. **Measured: 11 published rows, $13.68bn** (valuation 5, project
   cost 5, committed revenue 1). Largest: Databricks $7bn run-rate summed as
   raised; Starcloud $2.3bn, Ominimo $1.6bn, Velaura $1bn and Rillet $1bn
   valuations; Homerun's $400M project.

"invested", "acquisition" and "committed revenue" as bare words were measured
and rejected as contradiction rules: over the 4,691 summed rows, "invest*"
fires on 145 (Form D filers named Investment Group, rounds described as an
investment FROM somebody), "acqui*" on 13 (SPAC filers), "revenue" on 4 (all
real raises with a revenue aside). A contradiction is the STORED FIGURE being
the other number, not the word appearing, and that is what the check tests.

**Both corrections go through the queue, neither ran here.** After merge:

```bash
# the 2 stale verdicts: re-judge under the current definition, carry to the site
gh workflow run drain-writers.yml -f enqueue=correct-money-basis.yml \
  -f inputs_json='{"dry_run":"false"}' -f reason='stale money_basis verdicts (2026-09-14 audit)'
# the 11 wrong figures: two referees each. Price before: 11 x $0.016 to $0.030 = $0.18 to $0.33
gh workflow run drain-writers.yml -f enqueue=adjudicate-rows.yml \
  -f inputs_json='{"rows":"734d99623f823e79e2d549649cd1abdf,864e76c30a8fe3e5fb6d1f3568a19aea,005123a94e8243df523375355d856a99,8b7db65e5a281d5096ef871d61547edf,5fa33d0d7c2afdd2c002f6bf68e88d73,bcd70c7d3ab3055f36a81ae0fbccbf55,708bfb3aa94f010ce13aafc2f223b2f0,ea91a78b1a8a8c052f4b4aa5b4e92b37,9e66f52d50313f49f91d35deadc777a2,465b406cd7cbe680aae7716507450719,24351a64d835a6d01ddc4fe727ab88b2","reason":"stored amount is a valuation, project cost, purchase price or revenue figure (2026-09-14 audit)","dry_run":"false","ceiling":"0.60"}' \
  -f reason='money figure contradictions'
```

`adjudicate-rows.yml` is on branch `fix/adjudicate-live-rows` (PR #142) and
must land first. `--check` prints the exact ticket every day the class is
non-empty, so the list above never has to be retyped. **money-basis-check.yml
is RED from the moment this merges until both land**, and that red is the
audit working: a published total is wrong today.

### For the owner

1. **Any of the 11 whose referees disagree** (spec under
   `analysis/adjudications/`): rule as on 2026-09-12 with an `owner-ruled` spec.
2. **Brandeis $10M "Robert Kraft funds $10M campus project"** is a
   philanthropic gift to a university, and the money rules have no basis for a
   gift: it is not a company raise and not an outbound spend. If the referees
   pick a basis, it will be by analogy; if the owner wants a `gift` kind, that
   is a vocabulary decision (`vocab.DEAL_TYPES`, `money_raised.EXCLUDING_DEAL_TYPES`).
3. **The two stale rows are also in PR #142's ticket.** Whichever lands first
   is right; the second confirms it (a referee `edit` to the basis the pass
   already wrote is a no-op revision, and the ledger says both looked).
## 2026-09-14: five live rows put to the two referees; the run is QUEUED, not run (branch `fix/adjudicate-live-rows`)

The owner named five live rows whose money basis or location contradict
their source. Per the 2026-09-11 rule none of them is corrected by hand:
`adjudicate_guardrail.py` gained `--row <hash>` (money) and
`--place-row <hash>` (location), which open `amount/<hash>` or `place/<hash>`
in the guardrails ledger through `guardrails.record(..., checks=())` and then
run the unchanged two-referee flow. A `place` finding is not a ROW_CHECK, so it
never holds a row back and never goes overdue; an agreed place edit goes
through `correct_city_country.reissue` (site first, then a revision). A
disagreement writes its spec and applies nothing.

**This checkout has no OPENROUTER_API_KEY, and the sibling's key charges the
sibling's pot, so nothing was asked here.** The run goes through the writer
queue: `.github/workflows/adjudicate-rows.yml` (talent-collect lock,
`TIT_RUN_KIND: discretionary`, files a priced `adjudicate_rows` health row,
commits the specs with the database, and goes RED ONCE on exit 3 so the owner
hears about a disagreement and nothing else). The ticket
`20260914T200025Z-adjudicate-rows` is in `data/writer_queue.json` with
`dry_run=false` and `ceiling=0.50`; `drain-writers.yml` dispatches it into an
empty lock group after this branch merges. **Price before:** measured
2026-09-12 at $0.016 to $0.030 per row for the pair, so five rows is $0.08 to
$0.15, under the $0.50 run ceiling and far under the owner's one-time $10.
**Record after:** the health row and each spec's `cost_usd`; write the sum here.

The five, with the question each referee pair is asked:

| row (content_hash) | what the site shows | the question |
|---|---|---|
| `87bb9cda…` Construmin | city San Juan, country US | the outlet is Clarin and the story is the Vicuna copper project; is this San Juan, Argentina? (`place/`) |
| `bf62d6d6…` PepsiCo | $59M `company_raise` | a $59M logistics-centre investment by PepsiCo in Callao: outbound, not a raise? |
| `23344cfe…` Elite Metal / Cedar Park | live page `outbound_investment`, $40M | the committed row already carries `outbound_investment`; the live row does too (read 2026-09-14). Listed because the brief named it; the referees confirm or edit the amount |
| `b1435535…` TikTok | $980M `company_raise` | an investment certificate for TikTok's own HCM City project: outbound, not a raise? |
| `cdb69e97…` Ayar Labs | $650M `company_raise` | "raises 2026 funding to US$650 million": the source's own summary says an additional US$150 million; is $650M cumulative? |

### For the owner (read the specs under `analysis/adjudications/2026-09-*` after the run lands)

1. **Any row whose spec reads `disagree` or `unknown`.** Nothing was applied
   for it. Rule as on 2026-09-12: add `status: owner-ruled`, `ruled_by`,
   `ruling`, `action` to the spec and apply it with
   `adjudicate_guardrail.py --from-spec <file> --apply` through the queue.
2. **A rejected LIVE money row stays published.** A reject withholds a row
   that has not been sent; these five are all on the site, so a `reject`
   spec carries `live_row_needs_retraction: true` and the figure stays until
   `retract.py` takes it down. That is a retraction decision, not a session's.
3. **The gazetteer files every "San Juan" under US** (`vocab._CITY_ALIASES`,
   line 569). If the referees move Construmin to AR the row is right and the
   table is still wrong for the next Argentine San Juan, and right for the next
   Puerto Rican one (which should be PR, not US, either way). A city name that
   exists in two countries is a vocabulary decision: drop it from the table
   (an unreadable city is left alone) or key it on the country the source
   states. Not changed here.
4. **The Cedar Park row was already correct in both corpora when read.** If
   the owner saw it under "raised" on the live page, that was before
   `enrich.yml` carried the basis over, or a cached render; the live `/query`
   read `outbound_investment` on 2026-09-14.
## 2026-09-14: the recall page renders the NEWER of the pushed and the shipped measurement (1.88.5, branch `fix/recall-page-newer-measurement`). PUSHED, NOT DEPLOYED.

The page preferred the WordPress option outright. On 2026-09-12 and 09-13 the
host 504'd; `recall.yml` measured and committed 26.6% but its POST never
landed, so the page kept rendering the 21.9% option from an earlier set while
the plugin's own `data/recall.json` said 26.6%. On 2026-09-14 a run got
through and the live page reads 26.6% (measured 2026-09-14), so the symptom is
gone today; the rule that produced it was not. `tit_recall_data()` now
compares `measured_on` and renders the newer copy (`tit_recall_newer()`, pure,
proven in both directions and at the edges by `tests/php/render_recall.php`).
Equal dates keep the pushed copy.

**Deploy is the session's call** (`deploy-plugin.yml`, dry_run defaults
true). Verify after: `curl -s .../talent-intelligence-tracker/recall/?cb=$RANDOM`
shows the `measured_on` of whichever copy is newer.

Note the version: 1.88.5 here and 1.88.6 on `fix/mobile-copy-nav` were cut
from the same main; the second to merge must be re-bumped past main
(`version-collision`).
## 2026-09-14: phone jump bar parks while the hero is on screen; the ribbon says "Records from N countries; measured coverage varies"; the nav repair needs a deploy to re-run (1.88.6, branch `fix/mobile-copy-nav`). PUSHED, NOT DEPLOYED.

Three things, one plugin version:

1. **The fixed Filters/Updates bar covered ~44px of the hero stat tiles at
   phone width.** It is `position:fixed; bottom` and the hero fills the first
   viewport on a phone, so on first paint it sat on the four figures the page
   opens with. `dashboard.js` now parks it (`is-parked`: translated below the
   viewport, opacity 0, no pointer events) while `.tit-hero` intersects the
   viewport, from an IntersectionObserver, and brings it back the moment the
   hero has gone by. The wrap's reserved padding is unchanged, so the citation
   line at the foot is still never trapped. Without IntersectionObserver the
   bar simply shows, as before. Verify at 375px: load, the bar is absent; scroll
   past the hero, it appears; scroll back, it parks.
2. **"144 countries" in the coverage ribbon** now reads "Records from 144
   countries; measured coverage varies". The count is where a record has been
   filed; coverage is what the recall page measures, and it differs by
   country. The number is still the live `#tit-ribbon-c` span the JS repaints
   under filters and `published_figures` reads.
3. **The crawler-visible "Salary u0026amp; Negotiation" corruption is STILL
   LIVE at 1.88.4**, and the repair for it (`tit_nav_unmangle_labels`, shipped
   in 1.87.2) is correct: `php tests/php/nav_submenu.php --labels mangled`
   returns "Salary & Negotiation" from a menu seeded in exactly the live
   state. The tracker's four items ARE in the live menu (so the sync's "only
   a menu we were already going to write" scope covers it), which leaves two
   explanations, neither fixable from this checkout: the deployed
   `nav_submenu.php` predates the repair (the version string comes from the
   main file alone; this plugin has no build stamp, see "green deploy shipped
   nothing" in the sibling), or the sync has already recorded 1.88.4 as
   synced and will not look again. Both are answered by the version bump: the
   done-flag stores `TIT_VERSION`, so deploying 1.88.6 re-runs the sync on the
   first request. **Verify after deploy** with
   `curl -s -A Mozilla/5.0 .../talent-intelligence-tracker/?cb=$RANDOM | grep -c u0026`
   expecting 0. If it is still nonzero, the deployed include is stale or the
   sibling's own menu writer is re-mangling it on every one of its deploys
   ("Methodology u0026 sources" is the sibling's item, and the sibling's writer
   would need the same `wp_slash()`); that check belongs to the sibling repo
   and was not made here.

No em dashes in any of the new copy. `tests/test_style_standard.py`,
`test_reader_copy_says_entries.py`, `test_published_figure_guards.py`,
`test_rendered_contrast.py` and the dashboard harness pass.

**Deploy is the session's call.** Two plugin PRs were cut from the same
main: 1.88.5 (`fix/recall-page-newer-measurement`) and this 1.88.6; whichever
merges second must be re-bumped past main.

---

## 2026-09-12: sustained host outages could never reach the third-run alarm (branch `codex/host-watch-sustained-outage-20260912`)

The shared ChemiCloud WordPress origin began returning HTTP 504 on every
cache-busted `/blog` request. The first scheduled `host-watch` run correctly
stored `consecutive_failures: 1`, but the next run did not commit failure 2.
`needs_commit()` persisted a state transition, the third-run announcement and a
six-hour heartbeat, but not the intermediate count. Because every Actions run
starts from the committed ledger, every later run reloaded 1, incremented it to
2 in memory, then discarded it. The advertised three-consecutive-run outage
issue and alert were therefore unreachable.

The fix makes every pre-threshold DOWN count durable for the WordPress host and
both sandbox origins. It still produces at most three outage-state commits:
first failure/state transition, second failure/counter, and third
failure/announcement. Healthy probes and already-announced outages keep the
existing quiet/heartbeat behavior. The new test was run red first against the
old code, then the full host-watch suite passed (57 tests).

This repairs detection and escalation; it does not repair ChemiCloud. Do not
merge unrelated tracker changes while the WordPress origin is returning 504,
and do not treat the cached public page as proof that uncached API, confirmation
or unsubscribe routes are healthy.

---

## 2026-09-09: Denmark's CVR is built and dormant, and it has never authenticated (branch `feat/denmark-cvr-collector`)

`collectors/denmark_cvr.py`, `denmark_cvr_probe.py`,
`tests/test_denmark_cvr.py`. The registry sweep called CVR "the single
highest-value ask on this page" and it was right: of the fourteen national
registers that sweep fetched live, **CVR is the only one that states BOTH a
start date and an end date per participant AND publishes an employee band**.
Estonia reports arrivals and can never report a departure. Norway reports that a
board changed and not who. Denmark reports both directions, per person, with a
size filter.

**IT IS DORMANT AND IT MUST STAY DORMANT UNTIL THE OWNER ACTS.** Two locks: no
cron anywhere, and `TIT_DK_CVR` defaults off, so a run makes no request and
sends no credential. It is deliberately NOT a live source on the sources page -
`_DORMANT_COLLECTORS` in `tests/test_sources_page.py` holds it there - because
claiming Danish coverage before a single row has been stored is the exact
failure that file exists to prevent, in the flattering direction.

**THE OWNER ACTION IS TWO SECRETS, AND THEY ALREADY EXIST.**
`DENMARK_DATA_USER` and `DENMARK_DATA_PASSWORD` are GitHub secrets on the
SIBLING repository, `dk-forge/ai-layoff-tracker`. They need copying to
`dk-forge/talent-intelligence-tracker`. Nothing in this checkout can read their
values, and this session never had them. Erhvervsstyrelsen issues them free on
request (`cvrselvbetjening@erst.dk`) against a signed agreement covering
advertising-protected (`reklamebeskyttet`) entities. **Read that agreement
before arming**: the collector cannot, so it takes the conservative side and
declines every `reklamebeskyttet` company. If the signed terms permit
otherwise, that is a deliberate one-line change somebody makes knowing what
they signed.

**THE CREDENTIAL TRAVELS IN PLAINTEXT, AND IT IS NOT A CHOICE WE MADE.**
`distribution.virk.dk` listens on **port 80 only** - measured on 2026-09-09
against all three of its ELB addresses (16.170.8.208, 13.62.170.52,
13.63.232.241): 80 accepts, 443 times out on every one. So HTTP Basic over
cleartext is the only shape Erhvervsstyrelsen offers, which is what their own
guide documents and what every open-source client of this endpoint does. The
owner has accepted that. It is stated in the module docstring, in the workflow,
and at the top of the probe's output every single time, rather than buried. Two
consequences are enforced in code and proved by mutation: **redirects are never
followed**, and **every request asserts its own hostname** before it is sent, so
the credential cannot walk to another host.

### What was verified against production, and what was not

This is the unusual part, and it is why the honest ceiling matters more here
than in any other connector.

**VERIFIED LIVE, unauthenticated, 2026-09-09.** `GET /` answers 200 with
`cluster_name Erst.Distribution.AWS.Prod.Cluster`, Elasticsearch 6.8.23.
`POST /cvr-permanent/virksomhed/_search` answers 401 from nginx. And the finding
that made a blind build possible at all: **`GET /cvr-permanent/_mapping` is
PUBLIC.** Every single field path this collector reads was read out of the
production mapping rather than guessed, that response is committed verbatim as
`tests/fixtures/denmark_cvr_mapping.json`, and `mapping_check()` re-reads it on
every run and refuses rather than run against a shape that moved. A renamed
field would otherwise answer 200 with no hits, which is the silent zero.

**NOT VERIFIED, and named so nobody reads a fixture as a measurement.** No
`_search` response body has ever been seen by this repository.
`tests/fixtures/denmark_cvr_search.json` is **assembled, not captured**, and
says so in its own `_provenance`. The band-code vocabulary
(`ANTAL_0_0` ... `ANTAL_1000_999999`) is second-hand, from two independent
open-source clients of this same endpoint. And the mapping type in the path is
UNKNOWN: the mapping reports `_doc` while every client and guide uses
`/virksomhed/`, and under Elasticsearch 6.8 the wrong one answers **200 with
zero hits**. So the run does not assume - `resolve_search_url()` asks for one
known-live CVR number first, tries the other path if that answers zero, and
refuses if both do. A scan whose clean zero has never caught one known instance
is worth nothing.

**THE YIELD IS UNMEASURED AND THERE IS DELIBERATELY NO EMPTINESS FLOOR.**
`czechia_ares` refuses a run below one event per 25 material employers;
`estonia_ariregister` below one per week of window. Both numbers came from a
measurement. This one has none, so `MEASURED_YIELD` is `None` and
`emptiness_floor()` returns 0 at every population, with a test that fails if
somebody replaces it with a plausible-looking guess. **The first armed run's job
is to produce that number.** The probe's step 5 prints a count per employee band
and is the cheapest way to get it: it reads counts only and touches no person.

### The materiality floor's lower edge is 200, not 250

`companies_house` and `czechia_ares` both draw the line at 250, the European
Commission's large-enterprise boundary. **Denmark publishes no 250 boundary.**
Its bands are ... `ANTAL_100_199`, `ANTAL_200_499`, `ANTAL_500_999`,
`ANTAL_1000_999999`, so the floor is `ANTAL_200_499` and a stored row says the
employer is in the "200 to 499" band, never that it has 250 staff. Being one
band wider than the sibling connectors is the honest direction: the alternative
silently drops every Danish employer between 250 and 499 to make a docstring
number match.

### Arming it, in order

1. copy `DENMARK_DATA_USER` and `DENMARK_DATA_PASSWORD` from the sibling repo;
2. `python3 denmark_cvr_probe.py` and READ IT - credential state, liveness,
   the public-mapping field check, the exact query body, and the live
   population per band. It stores nothing and calls no model;
3. write the counts into the module docstring and derive an emptiness floor;
4. a real dry run through the standing gate:

```bash
gh workflow run drain-writers.yml \
  -f enqueue=collect-structured.yml \
  -f inputs_json='{"source":"denmark_cvr","dry_run":"true"}' \
  -f reason='first real CVR run'
```

5. only then set the repository variable `TIT_DK_CVR`, choose a cron slot, add
   the source to `SOURCES` and `COLLECTOR_BY_SOURCE_NAME`, take it out of
   `_DORMANT_COLLECTORS`, add a `tit_collector_label` entry in
   `shortcodes.php`, and **tighten the staleness leash from 2400 to 180 in the
   same change** - a dormant 100-day entry keeps a newly armed collector
   looking healthy for three months.

Proved by mutation, thirteen times: removing the arming lock, following
redirects, dropping the hostname assertion, trusting the canary's zero, reading
the organisation's period instead of the membership's, accepting a legal person
as a participant, dropping the advertising-protection refusal, carrying a
participant's address onto a row, widening the band floor below 200, accepting
an unknown function as a near-miss, dropping the mapping check from the run,
inventing an emptiness floor, and disabling the modulus-11 check each turn the
suite red on their own targeted tests. Baseline: 60 pass, full suite green.

---

## 2026-09-09: a live job board with nothing open was reported as a broken scraper for a month (branch `fix/quiet-board-not-broken`)

`collect-structured` on main printed `BOARD FAILED lever:cyngn: returned zero
postings`. It had been printing it every day since 2026-08-08, and five other
boards alongside it.

**The board is fine, and so is Cyngn.** `api.lever.co/v0/postings/cyngn` answers
200 with `[]`, and `jobs.lever.co/cyngn` renders the employer's own branded page
reading "No job postings currently open. Check back later!". This is an employer
with nothing open, which is a fact about a hiring market and not a fault in a
scraper.

**The rule that convicted it rested on a premise that is no longer true.** The
watchlist stated, and `collect()` implemented, that "Greenhouse, Ashby and
Workable answer 200 with an EMPTY list for a slug that does not exist, so a slug
that was mistyped looks exactly like an employer with nothing open". Measured
against all four live providers on 2026-09-09 with a slug that certainly does
not exist:

    provider         missing slug                      empty board
    greenhouse       404 {"status":404,...}            200 {"jobs":[],"meta":{"total":0}}
    ashby            404 Not Found                     200 {"jobs":[],"apiVersion":"1"}
    lever            404 {"ok":false,...}              200 []
    workable         404 Not Found                     200 with no jobs

Every one of them distinguishes the two states, by status code, and a dead slug
already lands in `failures` through the HTTPError path without help from the
zero rule. So the zero rule was not catching mistyped slugs. It was reporting
hiring freezes, and it had no way not to.

All six boards it failed on 2026-09-08 were re-fetched by hand and every one
served a live, branded, empty board: `lever:cyngn`, `lever:bumbleinc`,
`ashby:complete-robot`, `greenhouse:doubleverify`, `greenhouse:nerdy`,
`greenhouse:threatlocker`. The other five failures in the same run were real
404s and are unaffected.

**The fix is at the judgement, not at the watchlist.** No board was removed, no
board was added to an ignore list, and no threshold was lowered. An empty board
is now `quiet`: recorded with `quiet_since`, printed as `BOARD QUIET`, counted
as READ because the request succeeded and the answer was zero, and kept out of
`failures`. Two breakers stop that becoming a hiding place, and neither is
optional:

- `MAX_QUIET_RATE` (0.34, per PROVIDER, floor `MIN_QUIET_SAMPLE` = 8). A renamed
  response key parses to zero on every board of one provider at once, which no
  hiring market does. Per provider because a Greenhouse shape change touches 203
  boards and no Lever ones, and a share of the whole watchlist would read that
  as 71% healthy.
- `MAX_QUIET_DAYS` (90). A board that is up and has advertised nothing for a
  quarter escalates into `failures` naming the run of days, so an employer that
  abandoned its board without deleting the ATS account is reviewed rather than
  carried quietly for ever.

`tests/test_ats_boards.py::QuietIsNotBroken` holds both directions. Proved by
mutation, three times: restoring the old zero rule reds
`test_one_employer_with_nothing_open_does_not_redden_the_run` and six others;
removing the per-provider breaker reds
`test_a_whole_provider_emptying_at_once_is_a_breakage` and two others; removing
the 90-day escalation reds
`test_a_board_empty_past_the_window_escalates_rather_than_resting` alone. All
78 pass restored.

**Two things this run turned up that are NOT fixed here.**

1. **The alert named the wrong cause.** `lever:cyngn` did not fail run
   34231276878. The run went red on `PUBLISH FAILED: gave up after retries:
   503 ... "Briefly unavailable for scheduled maintenance"` from
   `run_collect.publish` -- WordPress in maintenance mode. Eleven of 286 boards
   failed, which is 3.8% against a 34% tolerance, so the collector raised
   nothing. `ci_alert.extract_cause` puts both `PUBLISH FAILED:` and
   `BOARD FAILED` in its `loose` bucket and takes the LAST one, and the
   collector's stdout summary lands after `run_collect`'s stderr line in the
   merged log. So the owner was sent to a healthy board while a host outage went
   unnamed. Reproduced by running `extract_cause` over the saved log. The new
   `BOARD QUIET` wording removes this specific misattribution, because a quiet
   board can no longer spell the word, and
   `test_a_quiet_board_is_never_reported_with_the_word_failed` pins that end to
   end through `extract_cause`. The general defect -- a survivable diagnostic
   outranking the line that actually returned non-zero -- is untouched, and
   changing bucket precedence changes what gets fingerprinted for dedup, which
   is not a change to make in passing.

2. **Five genuinely dead Greenhouse slugs have been failing for up to 37 days
   with nobody acting**, because one board can never redden the run and nothing
   escalates a repeat: `aurorainnovation` (37d), `10xgenomics` (27d), `matx`
   (24d), `blackforestlabs` (13d), `marqeta` (9d). All five re-confirmed 404 on
   2026-09-09. They are left in the watchlist deliberately -- retiring a board
   is a decision with evidence, not a tidy-up -- but a 404 that repeats for a
   month deserves the same escalation `MAX_QUIET_DAYS` now gives a quiet one.

---

## 2026-09-06: the Deal Type control served three values under their stored names, and a date filter of the right shape but no such day was silently dropped (branch `filters-deal-type-labels-and-calendar-dates`, PR open, not merged)

A filter-and-totals audit of the live dashboard. The live half is clean: 20
single filter values across every family and 8 two-filter combinations all
returned rows that satisfy the filter, and `/aggregate`'s total equalled
`/query`'s own reported total on every one of the 28. All 11 sort keys answered
200 with the same total. Two offline defects, both fixed here.

**1. `DEAL_TYPE_LABEL` was four values short of `tit_allowed_deal_types()`.**
`fund_raise`, `outbound_investment`, `state_funding` and `pledge` are
`vocab.DEAL_TYPES` members because `pipeline/money_raised.py` stores its verdict
in the deal_type column by design. `/facets` served three of the four in
`deal_types` on 2026-09-06, so the Deal Type control on the live page listed
them as `fund_raise`, `outbound_investment` and `state_funding`, and a chip read
the same, while the identical value picked from Kind of Money read "Fund Close"
or "Government Funding". One value, two names, decided by which control the
reader touched.

The existing parity test `test_every_basis_a_reader_can_pick_has_words` walks
this same vocabulary and passed throughout, because it reads `MONEY_BASIS_LABEL`
and only that. A scan sharing its target's blind spot.
`test_every_deal_type_a_reader_can_pick_has_words` reads the deal-type map
against the API's own list. Proved by mutation: deleting the `state_funding`
line from the deal-type map reds the new test alone, deleting it from the money
map reds the old one alone.

**2. `since` / `until` accepted the shape and not the day.** The rule was
`/^\d{4}-\d{2}-\d{2}$/`, so `until=2026-02-30` reached MySQL and was compared
against an invalid date. `since=2026-02-29` was worse than lenient: the WHERE
clause dropped the filter and the endpoint answered THE UNFILTERED TOTAL under
the label the caller asked for. A `calendar` flag on those two rules runs
`checkdate()` after the pattern; `2024-02-29` still passes because a leap day is
a real day. `tests/php/filter_validation.php` covers five bad dates and the real
leap day, and reds without the flag.

Also corrected: the `tit_glance_matrix()` docblock described three of the six
board rows with SQL the function has not held for some time (it claimed Pay
changes read `signal_direction = 'comp_shift'`, where the code reads
`pillar = 'rewards_comp'`). The cells and their links always agreed with each
other; only the docblock disagreed with both.

**Named, not fixed:** every clickable chart repaints from `/aggregate` under the
filter it sets, so clicking one industry leaves the industry chart showing a
single bar at 100%. The counts are true under the filters and the click is
reversible, so this is a design question rather than a wrong number, but the
same endpoint already gives `detail` and `stated_headcount` an `$ignore` pass
for exactly the "a control must not count itself" reason.

**UNKNOWN:** a SQL-ish `q` (`a' OR 1=1 -- x`) is answered 406 by the host's
ModSecurity before WordPress sees it, so this repo's own handling of that string
is untested from outside. Unicode, quotes and tags, and a 280-character `q` all
returned 200 with an empty result set. Live testing stopped at the 406, as the
pacing rule requires.

---

## 2026-09-06: the CI alert and self-heal listeners admitted a fork's run with the fork's own text in their shell (branch `ci-listeners-same-repo-only`, PR open, not merged)

`ci-alert.yml` listens on `workflow_run: workflows: ['*']`, which also fires
for a fork pull request's own run of `tests`, and its job holds WP_API_KEY,
RESEND_API_KEY and a contents:write token. The run's workflow name and head
branch were spliced into `run:` as `${{ }}` text; both are the fork author's to
choose. `self-heal.yml` gated on `head_branch == 'main'`, which a fork's own
main satisfies, and then ran an agent with write tokens over a log the fork
author wrote. Found by the sibling layoff tracker's 2026-09-05 security review
(its PRs #266 and #267); both files are shared by design, so the fix is the
same shape.

**Fix.** Both job `if:` conditions now require
`github.event.workflow_run.head_repository.full_name == github.repository`.
The six workflow_run fields in ci-alert's alert step ride in `env:` and are
quoted in the shell. `self_heal.py classify()` is unchanged: it never sees the
repository, and the boundary belongs in the workflow gate, before any token
exists.

**Guard.** `tests/test_workflow_run_fork_boundary.py`: both listeners carry
the same-repository condition; no `run:` block of any workflow_run listener
interpolates `workflow_run.name`, `head_branch` or `display_title`. The
scanner matches the field anywhere inside one `${{ }}` expression, because
the line main carried was `${{ workflow_run.name || 'manual proof' }}` and a
bare-field pattern (the sibling's first cut) passed it. Proved by mutation:
restoring main's ci-alert.yml reds both assertions.

**Not proven from here:** that GitHub populates `head_repository.full_name`
identically for a `workflow_dispatch` re-run (that path is admitted by
`event_name == 'workflow_dispatch'` first, so it is not gated by this field).

## 2026-09-05: host-watch now also watches the AskTheRecruiter sandbox, so an outage there no longer depends on a laptop session being open.

The sandbox is a separate product on a separate Railway project; the only thing
it shares with this repo is the owner. Nothing durable was watching it. The
fifteen-minute `host-watch.yml` tick already runs at $0 on a public repo and
already knows how to open ONE issue per sustained outage and mail through the
outbox, so the two sandbox origins ride it (`host_watch.py`, `ORIGINS`):

* `sandbox backend`  https://sandbox.asktherecruiter.com/healthz
* `sandbox frontend` https://asktherecruiter-sandbox-production.up.railway.app/healthz

UP means HTTP 200 within 10s with JSON `status == "ok"` and a non-empty
`version`. A timeout, any non-200 (a 4xx too, unlike the host probe), a
non-JSON body, or `status: degraded` is DOWN (`judge_healthz`, pure and
tested). The URLs live in the workflow env and nowhere else; an unset one is
exit 1, not a silent skip. Same `SUSTAINED_FAILURES` (three consecutive runs,
each retrying three times) before anything is said. Each origin has its own
sub-ledger under `origins` in `data/host_status.json` (the top level stays the
host's, which `ops_status.py [2f]` reads unchanged), its own issue marker
(`gh_fallback` now takes `marker=` / `title=`, defaulting to the host's) and
its own outbox scope. A sustained outage opens one plainly titled issue
("sandbox backend down (host stopped answering /healthz)") and mails one
outage notice through the outbox in the same tick; recovery closes the issue
and mails one RECOVERED, only if the outage was announced. A blip mails
nothing, and a recovery that lands before the outage notice ever left cancels
both (the outbox's existing `cancelled` rule).

Proven by mutation: making `status != "ok"` read as UP reddens
`test_status_degraded_is_down` and nothing else. Not proven, because it
cannot be from here: a real sandbox outage. The state machine is the host's,
under the host's tests, and a local dry run against the live origins
(`--dry-run --no-fallback`) read both UP on v1.0.944.

**Not done, deliberately:** `ops_status.py [2f]` does not print the `origins`
sub-ledgers yet. The issue and the mail are the durable channel; the offline
readout is a small follow-up.

---

## 2026-09-03: the "111 talent and employer-activity signals - Sep 3" reader digest was not generated by any code in this repository, and its two biggest "Top signals" were projections presented as current jobs — the exact bug the 2026-08-24 review fixed.

The owner asked whether that morning's edition was accurate. It was checked
line by line against `data/talent_intel.db` and the live site. Most of it
reproduces closely; two things do not, and one of those two is the same
failure mode `daily_digest.py` (2026-08-24 review, still the open item at line
173 of TECHLOG — "correct, and unwired") exists specifically to prevent.

**Nothing in this repo produced this email.** `grep -rl daily_digest
.github/workflows/` matches nothing; `daily_digest.py` has one commit (#93)
and no caller. The edition's category headings — "Leadership moves",
"Funding rounds", "Pay and benefits changes" — are not `daily_digest.py`'s
vocabulary (`SIGNALS NAMING THE MOST ROLES` / `PLANNED` / `WORKFORCE EVENTS` /
`FUNDING & LEADERSHIP`) and the reviewed module windows on `captured_at` by
deliberate design (its own comment: `published_date` carries "many source date
formats"). Re-running it for the same nominal day (`--as-of 2026-09-03`)
returns 240 signals and a 33,197 YTD — nothing like the mailed 111 / 24,896.
Whatever built the email used **`published_date`** windowing instead — direct
proof below — through code that exists nowhere in this repository, under no
test, and outside the reviewed classifier.

**The numbers, checked against `WHERE is_current=1 AND published_date>='2026-09-02' AND published_date<'2026-09-04'`:**

| claim | real (now) | verdict |
|---|---|---|
| 111 signals | 110 | does not reproduce (off by 1; see drift note) |
| "From 110 companies" | 108 distinct companies | does not reproduce (off by 2) |
| 8 verified against a primary document | 8 (`confidence='verified'`) | reproduces exactly |
| 8 state a direction of hiring | 8 (`signal_direction='hiring'`) | reproduces exactly |
| Leadership moves 52 | 52 (`pillar='leadership_change'`) | reproduces exactly |
| Pay and benefits changes 18 | 18 (`pillar='rewards_comp'`) | reproduces exactly |
| Funding rounds 28 | 26-29 depending on definition used (no single stored column means "funding round"; closest, rows with a funding field, is 27) | could not check precisely |
| YTD 24,896 (Jan 1 - Sep 3) | 24,941 on `published_date` | does not reproduce (off by 45, ~0.2%; see drift note) |
| Top 5 by size: Sibanye-Stillwater 300 AU, Yicheng 100 CM, Perplexity 98->112 (+14) SF, Stripe 578->592 (+14) NY, Two Six 57->67 (+10) | identical company, country, and delta, in this exact order, sorted by `headcount DESC` where `signal_direction='hiring'` | reproduces exactly, including the ranking |
| Indeed index 101.91 as of Aug 21, +1.91 vs baseline, unchanged from a month earlier | live page: 101.9 (+1.9), "0.0" change vs 2026-07-22, both as of 2026-08-21 | reproduces (live page rounds to 1dp; underlying figures consistent) |
| AI share 6.28% as of Jul 31, up 0.33 pt | committed `indeed_index.json`: `ai.series['2026-07-31']=6.28`, `month_ago.delta=0.33` | reproduces exactly |

**The "drift" on 111/110 and 24,896/24,941 is a real property of `published_date`
windowing, not proof of a one-off typo, and it is why `daily_digest.py` uses
`captured_at` instead.** Collectors backfill: a row discovered today can carry
a `published_date` from days or weeks ago, so a past window's total keeps
climbing after the fact and a YTD figure computed this way is never stable
enough to reconcile against a later re-query — unlike `captured_at`, which is
append-only. Whether the 111/24,896 figures were exactly right at the moment
of sending cannot be established from here; what can be established is that
they are **structurally unreproducible from now on**, which is a real defect
in the choice of windowing field regardless of whether Sep 3's specific count
was off by 0 or by 1.

**The suspicious coincidence is real and resolves clean: two different
eights, not one number rendered twice.** The 8 verified rows (Czech ARES,
Korean DART x5, SEC EDGAR, Companies House) are **all** `signal_direction =
'neutral'` — board appointments and departures, not hiring. The 8
hiring-direction rows are unrelated `reported`-confidence articles and job-
board deltas. Disjoint sets, both landing on 8 by coincidence in the real
data. Not a bug.

**"Location not recorded" on Two Six Technologies is honest, not a masked
defect.** `city`, `region`, `country`, `hq_city`, `hq_country` are all NULL on
that row. Nothing was withheld from the copy that the row actually has.

**The genuine defect: Sibanye-Stillwater's 300 and Yicheng's 100 — the two
largest "Top signals," the ones a reader's eye goes to first — are
`pipeline/count_meaning.classify()` → `PLANNED_JOBS`, not current hiring.**
Sibanye's own stored summary: *"plans to reopen the Mt Lyell copper mine ...
by 2029, creating 300 jobs"* — a mine that reopens in 2029, not a company
hiring 300 people this week. Yicheng's summary: the 100 is a **training
cohort** for a plant that has not launched; the source's actual jobs figure
(1,500) is never stored as this row's headcount at all and appears nowhere in
the edition. Both are exactly the ONCE-80,000 / GM-4,600 / Costa-Rica-500
pattern the 2026-08-24 review fixed — a projected or non-hiring figure
presented as if it were a current opening — and the reviewed classifier
**already handles both correctly** (verified live: `cm.classify()` on the
real stored rows returns `PLANNED_JOBS`, `counts_as_roles=False`, for both).
It reads `headline + summary + talent_readthrough` together specifically
because the "by 2029" and "aiming to create 1,500 jobs upon completion"
language lives in `summary`, not the headline. Two regression tests
(`tests/test_count_meaning.py::test_mine_reopening_headcount_named_only_in_summary`,
`::test_training_cohort_ahead_of_future_plant_launch`) pin this using the
real row text; reducing the classifier to headline-only text fails both
(proved by mutation before this was committed). **So the bug is not in this
repo's reviewed code — it is that whatever generated the mailed edition did
not run these two rows through it**, the same way it does not use
`daily_digest.py`'s windowing. A generator outside the reviewed pipeline can
silently reintroduce a fixed bug, and did.

**What this needs, and it is the owner's call, not a code fix:** either wire
`daily_digest.py` to whatever actually sends the subscriber mail (closing the
open item at TECHLOG:173), or make the existing, unreviewed generator route
every headcount through `pipeline/count_meaning.classify()` and window on
`captured_at`. Nothing was sent, triggered, or changed live for this check;
`data/talent_intel.db` was opened read-only throughout.

---

## 2026-08-19: `stash@{1}` holds work that is NOT on main. Do not clear the stash stack without reading this.

**Nothing here is deployed, nothing here is a bug report. It is evidence, written
down because it currently exists in exactly one place — a stash entry — and a
stash is one accidental `git stash drop` from gone.** That is not hypothetical:
the sibling layoff tracker's `stash@{0}` is labelled *"restored: popped by
accident from a sibling worktree"*. The stack is per-REPOSITORY and every
worktree shares it, so any agent can pop any entry.

**Why there are five stashes at all.** Four of them are `autostash` —
`git rebase --autostash` / `git pull --rebase --autostash` write to the stack
silently. CLAUDE.md forbids `git stash`, so the rule is being broken by tooling
rather than by hand. `rebase.autoStash=false` is now set locally in this repo,
but an explicit `--autostash` on the command line overrides config, and no hook
can refuse a stash push without risking a rebase left half-finished. The layoff
tracker now watches its own stack in `ops_status.py [8]` (`railway/stash_watch.py`).

### The audit, per entry, against `origin/main` at 4c66993

Containment was measured two ways: is each touched file byte-identical to main,
and what fraction of the entry's own added lines appear in main's copy today.
The second is a heuristic — it cannot see a change that landed reworded — so the
verdicts below name the identifiers they stand on.

| entry | verdict |
|---|---|
| `stash@{0}` | `data/talent_intel.db` **only**. No code. A snapshot from when the DB was 76 MB. |
| `stash@{1}` | **HOLDS UNLANDED WORK — see below.** Recorded 2026-07-29. 1,051 insertions across 10 files. |
| `stash@{2}` | database only. No code. |
| `stash@{3}` | code is 95–100% present on main (`collectors/gdelt.py`, `source_registry.py`, `sources.json`); remainder is a `.db`. |
| `stash@{4}` | `pipeline/identity.py` is **100%** present on main; remainder is a `.db`. |

### What `stash@{1}` holds that main does not

Three things. Each was checked by grepping `origin/main` for an identifier that
the stash introduces, so the check is reproducible rather than a judgement:

1. **`tit_company_canonical_slug()`** in
   `wordpress-plugin/talent-intelligence-tracker/includes/company.php` —
   withholds ampersand-bearing company URLs from the sitemap. The finding behind
   it: `<loc>` has to survive two decoders and they disagree, so percent-encoded
   `%26` measured 404, the XML entity `&#038;` measured a 301 into a 404 for any
   consumer that does not resolve the entity, and only a resolved literal `&`
   returned 200. **22 of 712 published URLs** were therefore a redirect into a
   404 for half the readers of the file — the "Page with redirect" / "Not found
   (404)" pair already forwarded once from Search Console. A twenty-URL sample
   missed it; fetching the whole file would not have.
   `git grep tit_company_canonical_slug origin/main` → **no match.**

2. **`_cursor_index()` in `backfill_slices.py`, plus
   `test_a_stale_run_cannot_rewind_the_chain` in `tests/test_backfill_slices.py`** —
   makes the backfill cursor a FORWARD-only check. `actions/checkout` pins a
   run's SHA when it is DISPATCHED, so a run that waited behind the lock reads a
   state file as old as its wait, and recording its cursor unconditionally
   rewinds the chain over slices already done. The stash's own comment names the
   precedent: the same shape as the stale checkout that destroyed 311 rows on
   2026-07-29 (run 30413051586), one file along.
   `git grep _cursor_index origin/main` → **no match.**
   `git grep test_a_stale_run_cannot_rewind_the_chain origin/main` → **no match.**

3. **Part of `pipeline/validate.py`'s third, document-reading arm.** Arms one and
   two both read a headline — one the source wrote, one the model wrote — and
   `sec_edgar` writes neither: it stamps one identical boilerplate string onto
   every document it fetches, so arm one has been matching the collector's own
   boilerplate against a layoff vocabulary. The stash's comment names four
   events that reached the live page through that hole while every guard
   reported healthy. **Only ~34% of this file's added lines are on main**, and
   `git grep "ANNOUNCES a reduction" origin/main -- pipeline/validate.py` → **no
   match**, so the body-shaped rule is not there.

**The rest of `stash@{1}` IS landed** and is not a reason to keep it:
`pipeline/prefilter.py` (100%), `tests/test_layoff_scope_correction.py` (100%),
`tests/test_scope_and_materiality.py` (100%), `correct-layoff-scope.yml` (98%),
`correct_layoff_scope.py` (97%).

### What to do with it — deliberately left open

**Do not apply, pop, or drop it on this evidence.** Main has moved a long way
since 2026-07-29 and recovering the three items above is a real merge decision
with real conflict risk, not a cleanup. It is the owner's call. Recording it
costs nothing and preserves the option; the point of this section is that
clearing the stack is now an informed decision instead of a coin flip.

If the decision is to recover, the three items are independent and the sitemap
one is self-contained — take it first.

---

## 2026-08-19: /blog served a maintenance page for ~27 minutes. The deploy did not cause it, and the fatal was never live.

Both trackers and the whole blog returned 503 with WordPress's own Maintenance
page from roughly 02:03 to 02:30 UTC. All three URLs are 200 again, bare and
cache-busted, and the layoff tracker's reader check reports PASS on version AND
build. Three things were established rather than assumed.

**The plugin tree was never partial.** The cancelled deploy (run 32207135840,
27d9ecc) died in step 8, "Prove the target is a WordPress install" -- a
read-only `cls` listing. Steps 9 through 12 were skipped, so the mirror never
ran and no bytes moved. Two later runs at 6cca0cd then completed normally, the
second (32208402841) doing a full upload plus the contrast check, and 1.83.5 is
live and rendering.

**The deploy hung, it did not run slowly.** lftp's `net:max-retries` defaults
to 0, which means UNLIMITED. Against a control channel that connects and then
stops answering, it reconnects forever and nothing below the job ceiling stops
it -- which is how a listing burned 20 minutes. The 20-minute ceiling is NOT
the bug and is unchanged: it is ~3x the measured worst case, and clipping a
slow FTP session is how a live deploy becomes a half-uploaded tree. The bound
now lives inside lftp (`$LFTP_SETTINGS`, shared by all three call sites),
because `timeout-minutes` can kill a job but never unwind a half-finished
transfer. Per-step ceilings of 4/5/10 minutes sit under the job ceiling so the
next hang is attributed to its step, and the mirror is `--continue`.

That FTP blip and the maintenance page are one host event, not two: Bluehost
was unwell for that half hour, and the repo saw it once through lftp and once
through HTTP.

**`wp_date()` was a harness gap, not a live fault.** The line at
talent-intelligence-tracker.php:175 sits inside `tit_cite_line()`, not at load
time, and `wp_date` is WordPress core on a real site -- the country and city
pages render "Accessed Aug 19, 2026" right now. Six of the seven harnesses that
load the plugin stub it; `render_place_pages.php` was the one that did not.

**The deploy should not have started.** It was dispatched onto a main whose own
`tests` run was red and nothing in the workflow knew. It checks now, and only a
conclusive `failure` stops it -- tests are often still queueing when someone
dispatches, and a refusal there would block the deploy exactly when it is most
wanted.

---

## 2026-08-19: the durable pages had a licence note where a citation should be. Deployed as 1.83.5.

Ported from the sibling layoff tracker, where a discoverability audit fetched
the live site with a crawler User-Agent. Most of that audit came back green on
both trackers; the one thing that did not is that **the citation affordance was
not something a machine could read**.

Here the company profiles and the place pages carried `tit-cite`: "The
read-through on each line is our interpretation ... Data licensed CC BY 4.0"
plus onward links. That is a **provenance note, not a reference**. It has no
access date and no URL, so there was nothing on the page a journalist could
paste, and nothing an answer engine could quote back with attribution. These
are the pages a stranger arrives at first, which the render function's own
comment already says.

`tit_cite_line()` / `tit_cite_box_html()` in the plugin main file build one
pasteable reference in PHP, server-side, no JavaScript in the path -- which is
the point, since the readers that matter for citation do not run any. Every
field is true of the page it sits on: its own heading, its own canonical URL,
the access date, and the licence the page already states. It sits ABOVE the
existing provenance note, which stays.

`.tit-cite-box code` gets `min-width: 0` and `overflow-wrap: anywhere`: it
carries the page's full canonical URL and a URL offers no break opportunity, so
without them it bleeds horizontally at 375px.

**Note for the next session touching dashboard.css:** the first attempt shipped
hex fallbacks inside `var(--tit-bd, #e2e3e8)` and
`test_theme_light_dark.py::test_g2_no_colour_literal_at_all_outside_the_token_blocks`
caught it. The tokens all exist; the fallbacks were belt-and-braces and were
removed. Full suite: 4,301 passed.

---

## 2026-08-18: the public search box returned 13,934 of 30,986 rows for `EY`. NEEDS A DEPLOY.

**Deployed as 1.83.4 and verified live.**

**THE VERSION COLLIDED FIRST.** This claimed 1.83.3 and PR #69 landed a
different 1.83.3 on main in the same window. Nothing was lost -- #69's plugin
diff was the bump alone and git merged the identical line cleanly -- but two
main commits claiming one version makes "which build is live" unanswerable
later, and 1.83.3 had never shipped, so it was bumped to **1.83.4** before the
deploy rather than after. Writing the claim down is necessary and is not
sufficient; re-read main's version immediately before merging.

`/talent/v1/query?q=EY` was a SQL `LIKE '%EY%'` and matched "money", "survey",
"Monterrey", "key" and "attorney". The top three hits for a reader searching a
Big Four firm were a Brazilian space startup, a Bolivian statistics agency and
a debt-collection company. `q=GE` returned 22,854. The endpoint was correct on
`Workday` (4), `Stripe` (4) and `Expedia` (2) the whole time, which is why it
was never caught: the defect only bites on the short all-caps names this domain
is made of.

Fixed with word-boundary matching behind the existing LIKE, NOT with a minimum
query length (that returns an honest-looking zero for a real two-letter
employer) and NOT for non-Latin scripts (a boundary matches nothing in
Japanese, and Korean particles would break `삼성` finding `삼성전자`). The SQL
dialect is probed on the live server with a positive AND a negative rather than
assumed, because MySQL 5.7 reads `\b` as a literal `b` and would empty the
search box without erroring. Full reasoning in TECHLOG 2026-08-18.

The sibling had the same defect (1,968 of 65,441) and is fixed in the same
shape as 2.20.96.

---

## 2026-08-18: the digest reported a collection outage that never happened. Nothing here needs a deploy.

**Merged to main as a67c887 (PR #65). Tests green on that SHA. No plugin change, so nothing to deploy.**

### Collection is RUNNING and was never stopped

The digest mailed `AT THE CEILING. spend.py --enforce now exits 1, so
collection will not run until the month rolls over`. Three separate claims,
all false. The collectors filed priced health rows and bought paid reads on
08-14 ($0.4249), 08-15 ($0.3755), 08-16 ($0.2871) and 08-17 ($0.4333).

Reconciled at the reported $12.18: committed pot $3.20 of $7.11 against a
$6.40 stop line, INSIDE; catch-up pot $8.98 of $0.89, overdrawn and correctly
skipping. What had stopped was the backfill walkers. That is the two pots
working.

### The honest cost, measured two ways

| method | figure |
|---|---|
| committed cost ledger, 08-14..17 (once-daily, un-degraded) | **$0.38/day = $11.57/month** |
| `cost_projection.py [4]`, today's caps | **$11.54/month** |

So **$8.00 does not fund this repo as configured; about $12 does.** The
$8.00 was set without measuring, and the "~$0.75/day, ~$23/month" figure
inferred from the sibling was true of a TWICE-daily August and has not been
true since 08-14. **No allowance was changed. That is the owner's call.**

### Four clocks that never moved when something under them changed

1. `--enforce` was removed 2026-07-30; the digest still described it.
2. The two pots landed 2026-08-13; `spend_line()` kept asking the pre-split
   question and called the answer `at_ceiling`.
3. `run_tripwire.spend_guard` was a SECOND ceiling, and its own docstring said
   why that was a bad idea. The workflow gate said OPEN, the guard said "NOT
   SPENDING" and returned 0: green run, nothing bought, no `over=true` marker,
   ticket filed as **landed** -- work claimed that was never done. One result
   file since 08-02, STALE at 384h, every check green. **This is why the
   tripwire stopped.** It now asks `budget.decide`.
4. `cost_projection.py` still assumed two collect runs a day after the owner
   cut `collect.yml` to one on 08-14, so it printed double the real bill.

### Still open, deliberately, for the owner

* **The allowance.** $8.00 against a measured $11.57. Options are in the
  session report and in `cost_projection.py [4]`: extraction on
  gemini-2.5-flash-lite now buys FULL worldwide coverage for $6.17, inside the
  $6.82 collection allowance, for the first time.
* **Two quarantined amounts, both the same class defect.** Lovable
  $13.3bn is a VALUATION ("Sweden's Lovable valued at $13.3bn") stored in
  `funding_amount_usd`; Nvidia $150bn is money Nvidia is SPENDING on an OpenAI
  data centre, not money Nvidia raised. Both figures are correctly transcribed
  and both are the wrong KIND of figure. Neither was accepted or rejected:
  adjudication is the owner's. The sibling already has
  `sec_form_d.money_raised_exclusion` for exactly this on the filing path; the
  news path has no equivalent.
* **One writer-queue item is waiting on the owner and nothing else.**
  `enrich.yml FAILED (20260818T100121Z-enrich)` — a Bluehost 504 on 08-18
  between roughly 10:22 and 11:03 (TECHLOG 2026-08-18). Not accepted, not
  cleared: an accepted item never asks again, and the data question is whose to
  answer. It costs a day of latency on derived columns and nothing else, and
  `superseded_by()` retires it by itself once the next scheduled enrich ticket
  lands. Re-queue it early if the delay matters:
  `gh workflow run drain-writers.yml -f enqueue=enrich.yml
  -f inputs_json='{"dry_run":"false"}' -f reason='504 on 08-18'`.
* **`host-watch` cannot see a host that only fails writes.** At 10:33:27 on
  08-18 it logged `host is UP — HTTP 200 in 1061ms`, between a 504 to `/enrich`
  and a 504 to `/alert`. `data/host_status.json` therefore reads `up`,
  `consecutive_failures: 0` across a forty-minute degradation, and
  `ops_status.py [2f]` still counts one outage in fourteen days. The probe is a
  cheap public GET and the host was serving cheap GETs. Widening it means the
  watchdog writes, which is a decision about the one channel that is meant to
  be independent of the host. Left for the owner.
* **The catch-up pot still has no meter of its own.** No walker files a priced
  health row, so `ledger_spend()` reports `discretionary: 0.00` in every month
  there has ever been. `spend.py` now publishes `TIT_MONTH_SPEND_USD` so
  `budget.decide` can reconcile, and absence of it reads UNMEASURED rather
  than zero. The durable fix is walkers filing priced rows, which needs a
  health entry that cannot then manufacture staleness noise for a
  dispatch-only job.
* **`archive_sources`: the DEGRADED in the digest was a stale snapshot** of
  the 08-17T09:14 run (Wayback's availability API refused 12 consecutive
  calls, `blinded` rule); it recovered at 17:40 with 73 archived. The REAL
  defect is separate and unfixed: `archive_candidates()` orders tier 2
  newest-capture-first and truncates to 600, so the queue's head is re-served
  every run and the older 1,459 URLs are never reached. All 1,052 URLs
  breaching the printed 7-day re-check promise are outside the window; last
  attempt on 07-31 to 08-03. `build_archive_promise.py`'s capacity gate cannot
  see it because it assumes the window SWEEPS the queue.
* **`collect` is red on main**, and it is not spend: `sec_edgar` rejected its
  one new candidate on the 08-17 sweep (`every candidate rejected`), which
  reds the sweep by design. Collection stored 90 signals on that same run and
  pushed them.

---

## 2026-08-16: the dark dashboard's signup form was a light form. 1.83.2 is PUSHED, NOT DEPLOYED.

The scheduled contrast audit went red on main with `RESULT: FAIL, 40 contrast
violation(s)`. Forty is four, not forty: the SAME ten elements in dark and
dark-chosen at 1280 and 375. Seven labels, two legends and one summary in the
shared email-digest signup, all at 1.02:1, `rgb(22,24,29)` on `rgb(20,22,27)`.

**It was not a theme change and it was not 1.83.0 or 1.83.1.** The sibling
repo shipped 2.20.60 at 2026-08-15T17:27Z, which put the signup on the pages
readers land on, and this dashboard is now one of them. The audit before that
was 13:26Z the same day, the audit after it was red. Both talent deploys on
08-15 predate the sibling commit and neither touched a colour.

**The mechanism, which is worth carrying forward.** Every colour in
`alt_digest_subscribe_form()` is a component token reading a SITE token with
the sibling's light literal as its fallback: `--alt-dg-ink: var(--alt-ink,
#16181d)`. That is correct on the sibling's own pages, which load layoffs.css,
and layoffs.css declares `--alt-ink`. This stylesheet declares `--tit-ink`, and
no `--alt-` name has ever existed on a talent page, so all thirteen fell
through to a light palette on a #14161b ground. **Neither repository is wrong
when read as text.** The sibling's own comment reasons that no dark block is
needed because "the surfaces that have a dark mode all load layoffs.css", and
that sentence was true on the day it was written. The defect exists only where
the two plugins meet, which is in a browser.

The paragraphs, the h2, the links and the bold leads inside the same box read
15.03:1 throughout. The block that re-inks `p`, `h2` and `strong` inside
`.tit-wrap` already covers them; nothing re-inks a `<label>`. That asymmetry is
what makes the ten exactly ten.

**The fix answers the question rather than overriding the answer.**
`dashboard.css` now declares the thirteen site tokens the component asks for,
pointed at this page's own theme-aware ones, in the same idiom the file already
uses to re-point `--wp--preset--color--contrast`. One block and not three: every
value is `var(--tit-*)`, and those are redefined under both the media query and
the attribute selector under a test that fails if either is missed, so it is
theme-aware by construction rather than by remembering. No threshold moved, no
selector was exempted, no assertion was deleted.

Measured in a browser, before then after, at 1280 and 375:

| pair | light | dark |
|---|---|---|
| the ten labels/legends/summary on the ground | 16.87 -> 15.26 | **1.02 -> 15.03** |
| Subscribe label on its own fill | 16.75 -> 5.19 | 4.95 -> 8.88 |

Computed from the tokens for the parts a reader cannot see until they submit:
typed address on the email field 16.07 / 13.85, field edge 4.58 / 6.40 against
a 3 bar, Subscribe fill against the ground 4.93 / 8.42, confirmation panel ink
9.66 / 9.95, error panel ink 5.06 / 7.30. The two status panels' tint EDGES sit
near 1.4:1 in both themes, which is the sibling's own light figure and is left
there: a panel whose meaning is its sentence is decoration, and 1.4.11 is about
controls.

`tests/test_rendered_contrast.py` now carries the form and the sibling's own
stylesheet in its fixture, and reproduces the live failure exactly, the same ten
rows at the same 1.02, before the fix. `_strip_alt_bridge` takes the fix back
out and the guard must still report it. Two cheap structural tests came with it:
one insists every `var(--alt-*)` in the pinned copy of the sibling's stylesheet
has an answer here, which is the only half that can catch the two hidden status
panels or a token the sibling adds tomorrow, and one insists no value in the
bridge is a literal.

**Still open.** The sibling's "no dark block here" reasoning is now documented
as conditional rather than permanent, and nothing in that repo says so. A third
surface that has a dark mode and does not load layoffs.css would repeat this
exactly, silently, and only a rendered audit would find it.

## 2026-08-14: the self-healer is installed, draft-only and DORMANT

Branch `feat/self-heal-draft-only`. `.github/workflows/self-heal.yml` +
`self_heal.py` + `tests/test_self_heal.py`. A NEW code-shaped red on main gets
a DRAFT PR (pinned claude-code-action) with red-before/green-after evidence,
an adversarial review comment, and a guard job that goes red if the branch
touches `data/`, the pots, the locks, this file, or the healer itself. It
never dispatches a workflow, and is NOT in the talent-collect lock. **Nothing
changed in collection, the database, or the site.**

It also MERGES its own draft when all four conditions hold (owner
authorization 2026-08-14): guard passed, reviewer verdict exactly
`SELF-HEAL-REVIEW-VERDICT: LOOKS SOUND`, source/test-only diff, and a merged
preview with no failure main does not already have. Each auto-merge appends
`docs/HEALING-LOG.md` — the revert index, `git revert <merge sha>` — plus a
TECHLOG narrative, best-effort. DORMANT until the owner adds
`CLAUDE_CODE_OAUTH_TOKEN`. Kill switches: `SELF_HEAL_AUTOMERGE_DISABLED=true`
keeps the drafts, `SELF_HEAL_DISABLED=true` stops the healer. Details:
TECHLOG 2026-08-14, CLAUDE.md summary.

## 2026-08-13: the money charts now say WHY they are empty. 1.78.0 is merged and NOT deployed.

Branch `fix/money-chart-empty-state`. Copy plus one probe query that runs only
when a chart is empty. **No data changed, no filter semantics changed, no number
moved.** Render harness unchanged in both directions: 184,535 bytes, 15 cold
queries.

**The defect.** Looking For: Pay and Benefits plus Where: United States made all
three money charts say "No US dollar amounts in this view yet.", which reads as
missing data. It is not: `pillar=rewards_comp` holds one dollar-stated update in
8,838 and it names no place, so no money chart can fill under that pillar at
all.

**Three causes, three sentences,** because telling a reader to widen a filter
when the true answer is "we hold the money but not the place" is a wrong
explanation rather than a vague one. Coverage gap (**655 of 4,094**
amount-bearing rows carry a city) says so and points at nothing; a pillar that
cannot fill the chart names itself and points at Looking For: Raised Money; a
filter combination points at country and date. The only figure in any of them is
the view's own `coverage.with`.

**Guard:** `tests/test_money_empty_state_explains_itself.py`, asserting on
`innerText` off the rendered ancestor in headless Chrome, plus the shipped PHP
executed and compared word for word.

**THE DEPLOY IS THE SESSION'S CALL AND HAS NOT BEEN MADE:**

```bash
gh workflow run deploy-plugin.yml -R dk-forge/talent-intelligence-tracker --ref main -f dry_run=false
```

Rebased onto the provider-name scrub that landed the same afternoon, so the
`test_no_provider_names` red this branch was carrying is gone.

---

## 2026-08-13: Form 990 has a citable URL after all, the employer join is zero and that is the argument FOR it. COLLECTOR BUILT, DORMANT, NOTHING SCHEDULED, NOTHING DEPLOYED.

Branch `feat/form-990`. New collector `collectors/irs_form_990.py`, 32 new
tests, one new doc. **No plugin change, no version bump, no deploy.**
**$0.00 spent: no model was called and this collector cannot call one** — every
field is a tagged XML element, so it exposes `as_classified` and skips the
gate, the model and the spend cap alike. Suite green: 3,786 passed.

Full evidence in [docs/SOURCE-irs-form-990.md](SOURCE-irs-form-990.md). The
four answers a next session needs:

1. **The receipt exists and the scoping pass could not have found it.** The
   per filing XML 404s, the AWS bucket `irs-form-990` is publicly listable and
   **empty**, and `/app/eos` 403s to everything. The organisation page also has
   no URL: it renders in a real browser and `location.href` is
   `https://apps.irs.gov/app/eos/details/` with no parameters, so it is
   unlinkable even for a human. What works is
   `GET /teos/details/returnsSearch/{EIN}`, which answers our own descriptive
   User-Agent with HTTP 200 and hands back `STATICFILEPATH` for the filed
   return: a PDF under `/pub/epostcard/cor/` that answers 200 as
   `application/pdf`. The filename cannot be composed (its posting date is in
   no published file), so it is looked up once per organisation and a filing
   with no copy posted is dropped. Receipt rate 100/100 for index year 2025,
   19/100 for the open 2026, which is why the default year is `year - 1`.
2. **The join is 0 correct matches in 526 and one false one, and no EIN column
   was added.** The scoping pass measured random filers; this measured the
   population that would actually ship. `Midwest Energy Inc`, a Kansas electric
   cooperative, is the only "match" and it collides with a different company we
   hold. There is no second EIN carrying source built, so a column plus a
   resolution pass would join one source to nothing. The EIN is the first field
   of the receipt URL, so the door stays open for free and a test guards it.
3. **About 1,750 rows a year at the default $100M revenue floor**, measured by
   running the shipped parser over two whole batches, 31,706 long form returns,
   8.4% of the year. That moves rewards_comp from 30.1% of the database to
   34.0%, which is depth. **Three years of backfill takes it to 40.7%, and that
   is a product decision rather than a setting.** Revenue rather than employee
   count on purpose: at a 1,000 employee floor 40% of the population is YMCAs
   and Goodwills, because that field counts seasonal staff. At $100M it is
   20.4% hospitals, 16.8% universities and colleges, 2.7% research institutes.
4. **The live dry run earned its keep twice.** It cited a 990-T (a different
   form, no Part VII in it) on eleven rows, because matching `RETURN_TYPE` on
   the prefix `990` also matches `990T`. And it put $20,052,864 on the Bank of
   America Charitable Gift Fund, which is a corporate trustee's FEE filed on
   Part VII in the same column as a salary. Both are fixed, both have tests,
   and neither was findable by reading.

**Nothing is armed and nothing can accidentally arm.** `irs_form_990` is in
`run_collect.SOURCES` and in `tests/test_sources_page.py::_DORMANT_COLLECTORS`,
so the sources page must not claim IRS coverage until somebody moves it out of
that set in the same change that schedules it. Arming costs about 3.5GB of
batch zips a year plus half an hour of lookups, wants an annual cadence rather
than the daily rotation, and needs a `staleness.py` ceiling that matches it.

---

## 2026-08-13: the country-need remedy is aimed at the wrong mechanism. DO NOT re-weight, DO NOT add a US floor.

Branch `audit/gold-country-buckets`. **Measurement only** - two new files, one
TECHLOG entry, one committed sweep artifact. Nothing armed, dispatched,
deployed or written; no model called, **$0 spent**; nothing under
`analysis/recall/` touched. Suite green, 3,711 passed, 1 skipped.

**The finding, in one line.** Of the 51 US funding gold events, **45 were in
the US country bucket, 6 never surfaced at all, and none was in a foreign
bucket only**; of the 26 `walked_never_read`, **21 US, 5 never surfaced, 0
foreign, 0 undetermined**. The US bucket is visited **first** in the round
robin on a median day of the walk and never worse than fifth. **The US is not
starved by country-need ranking.**

**Why the earlier model said otherwise, and it is not a mistake anybody should
feel bad about.** `read_share.py --model` replays over the stored population,
which carries `source_country` from the catalogue and no `locale` - the
`national_press` shape, 77 buckets. The google_news walker's items always carry
a `locale`, and the `("en","US")` anchor is swept first with dedup on
`discovery_url`, so a US-sourced article is stamped `US:en` before any other
edition can claim it. A day of the walk holds **16 to 25** buckets, not 77.

**What binds instead is depth.** The ration is 37 against a median **677**
candidates a day. The gold events sit at median depth **28 inside** the US
bucket, so they lose to other US candidates and not to Brazil.

| lever | of the 26 |
|---|---|
| today (cut 37) | 2 |
| cut 395, a full day's depth, ordering untouched | **13** |
| the whole day | 21 |
| a US floor at 20% of the ration | 5 |
| **the ENTIRE ration handed to the US** | **10** |

**Nothing is outstanding and nothing needs running.** No workflow was
dispatched and none needs to be. The report reproduces offline:

```bash
python3 -m analysis.ranking.gold_bucket --report     # no network, no spend
```

**What the next session should NOT do:** re-weight `W_COUNTRY_*`, add a US
floor, or remove the round robin. All three rest on a premise this measured
false, and the largest floor available recovers fewer events than reading
deeper does.

**What is worth doing, in order:** (1) depth is the only lever that takes
nothing from another country, and it is a spend decision for the owner
($5.35 for this window, $32.09/year at the audit's prices); (2) the in-bucket
order is free to look at and is what actually decides these events; (3) six
events never surfaced under the walker's query set and 88 of 3,959 queries came
back at the 100-item cap - both are query/window questions, free, and untouched
by any ranking change.

**The caveat that travels with every number here:** this re-walks the same
window the reference set was drawn from, so it diagnoses these 51 events in
2026-06/07 and generalises to no other window, signal type or country. It is
not a recall figure and must never be published as one. Four further limits are
in the module docstring and the TECHLOG entry.

---

## 2026-08-13: the SF gap is not a local-publisher gap, and one publisher covers 26 of the 30. RESEARCH ONLY — NOTHING WIRED, NOTHING DEPLOYED.

Branch `research/us-metro-publishers`. Two new files, no code change, no plugin
change, no version bump. **$0 spent — no model was called.** Everything below is
an HTTP fetch, and every feed named was fetched with the collector's own
`national_press.fetch`/`robots_allows` so a verdict cannot drift from what a
run would see. Full write-up in
[docs/CATALOGUE-us-metro-publishers.md](CATALOGUE-us-metro-publishers.md);
the per-feed evidence is `data/us_metro_publishers.csv`, 70 rows.

**Nothing is armed and nothing can accidentally arm.** `load_feeds()` sweeps
rows in `data/sources_catalogue.csv` carrying an `rss` value; this pass added no
row to that file. `data/feeds.csv` is byte-identical. The suite is green
(3,754 passed).

**Four things a next session needs.**

1. **Catalogueing the Bay Area local press would not have moved San Francisco.**
   Checked, not assumed: the on-site archives of Mission Local, SFist, Palo Alto
   Online, The San Francisco Examiner and The San Francisco Standard contain no
   article naming any of the nine SF gold companies I could query. They did not
   report these rounds. 24 of the 30 live feeds this pass verified would add
   candidates and reach zero known misses — which, with reading as the
   bottleneck, is worse than nothing.
2. **`pulse2.com` covered 26 of the 30 US misses at the matching amount, and
   10 of the 10 in San Francisco.** Free, robots-permitted, not on the
   aggregator blocklist, not in our catalogue. We already fetch it
   opportunistically (121 URLs in the audit) and never walk it.
3. **But its RSS feed is a trap.** 20 items spanning **29 minutes**, against 67
   to 103 posts a day. A 2x/day poll would have caught almost none of those 26.
   The route that works is its sitemap — 47 dated post-sitemaps — plus a free
   slug-level prefilter (`...-raises-190-million-in-series-b-...`) before any
   spend. That needs a sitemap-paging collector we do not have, and
   `Crawl-Delay: 20` honoured.
4. **The PR Newswire tombstone in `sources_catalogue.csv` is wrong.**
   `2026-07-30 no feed published (15 paths)` used the wrong path shape;
   17 feeds of the form `/rss/<slug>/<slug>-list.rss` answer 200, robots
   permits them. It is still not wireable — every category returns the same 20
   items, covering 4 hours against ~1,300 releases a day — but the record should
   say "reachable and unaffordable", not "absent". That domain is 8 of the 30
   misses.

**None of this contradicts the 2026-08-12 triage; it sharpens it.** The 26 were
`walked_never_read` and still are. Being reachable was never what was missing.
What Pulse 2.0 changes is precision per dollar, and that is a claim to measure
before believing.

---

## 2026-08-13: the leadership parser now reads eight more languages, the duplicate pre-check is in SHADOW, and the 25.9% gate ERROR was one outage that was already fixed

Branch `feat/throughput-levers`. **No plugin change, no version bump, no
deploy.** Nothing was spent: there is no `OPENROUTER_API_KEY` in a subagent
session, so every figure below is read out of committed state. Full reasoning
and every number is in TECHLOG under this date.

**Reproduce all of it, read-only, no keys:**

```bash
python3 analysis/throughput/measure_levers.py
```

### The three answers a next session needs

1. **The gate `ERROR` rate is not 25.9% and there is nothing to triage.** All
   2,356 fall on 2026-08-03 between 07:00 and 21:00 UTC; the two other days in
   the window are 0.0%. That is the provider outage TECHLOG already records on
   2026-08-04, and the guards that came out of it are still in place: the URLs
   are not marked seen, so those candidates returned. `docs/MEASURE-throughput-levers.md`
   (PR #26, still OPEN, not merged) ranks this above both levers on the
   strength of the three-day average. It is worth zero reads.

2. **Lever 1 is built and is worth about a quarter of what was modelled.**
   $0.99/month and **25 extra reads/day** MODELLED from a 5.5% MEASURED share
   of paid extraction volume, against the doc's $3.66 and 92. The doc assumed
   leadership would close at funding's measured 53.8%; a precision-first
   grammar reaches 11.4% of leadership volume. 97.6% employer agreement and
   100% person agreement with the paid model over 124 closes, all hand-read,
   zero wrong extractions.

3. **Lever 2 is worth $0 once lever 1 exists, and that is a finding rather
   than a failure.** 15 of the 15 duplicates the pre-check catches are already
   closed for $0 by lever 1, and a free close costs nothing. The doc's separate
   $3.01/month for it does not survive lever 1 being built. The code is kept
   because it is where the code belongs; the module says so in writing.

### What is still open

**The pre-check is in SHADOW and the default is guarded by a test.** The
false-drop audit measured 15 correct skips and 1 labelled false drop, and
hand-reading that one shows it is the same person, employer and seat as the row
it matched, so the coverage-losing rate is **0 of 16**. The Wilson upper bound
on 0/16 is **19.4%**, which is not a bound to arm a silent skip on. Shadow mode
records what it would have dropped and drops nothing, so the ledger narrows the
interval for free.

```bash
TIT_LEADERSHIP_PRECHECK=on   # arms it. Do not, until the shadow ledger bounds
                             # the false-drop rate. Say what the bound was.
```

**Two things this session did not do and a next one should weigh.**

- **The extraction A/B is still the largest item on the board and it is now
  half-answered.** The layoff tracker ran `ab-models --extraction` today and
  measured `gemini-2.5-flash-lite` at 2.4x cheaper but **84% agreement on
  company and 81% on country**. If talent's own A/B lands anywhere near that,
  the $27.23 to $4.78 line in `cost_projection [4]` is not available at the
  accuracy this product is measured on, and full coverage stays out of reach.
  Nobody has run talent's.
- **The month's money still goes to backfill first.** `source_health` accounts
  for $0.88 of August's $18 and paid reads have been off since 2026-08-03. No
  engineering lever changes anything while that is true. It is a scheduling
  decision.

### The honest read-budget number

Today's $18 buys **373 reads/day** (`cost_projection [5]`) against a demand of
768. Lever 1 adds **25**, taking it to about **398 of 768, 52% of full
coverage**. The levers do not close the gap and were never going to: the doc's
own combined $6.67/month and 168 reads/day was 22% of the gap, and the measured
figure is 3%.

---

## 2026-08-12: the door for the wrong-country correction is open in the code (1.77.0). PUSHED, NOT DEPLOYED. The 37 are still wrong on the live page.

Branch `main`. Plugin change plus version bump plus one TECHLOG entry. **No
deploy was run and no reversal was run**, because the deploy is the owner's
call and not an agent's (CLAUDE.md says so by name, and the 2026-08-01 incident
is why). Nothing was spent; this correction removes values and never looks one
up.

**Three commands, in this order, and nothing else is outstanding.**

```bash
gh workflow run deploy-plugin.yml -R dk-forge/talent-intelligence-tracker \
  --ref main -f dry_run=false
# then bare URL, browser UA, NO cache buster; assets stamp TIT_VERSION.mtime,
# so match the "1.77.0." prefix

gh workflow run drain-writers.yml -f enqueue=reverse-cityless-hq.yml \
  -f inputs_json='{"dry_run":"false"}' -f reason='take back the cityless hq'
# then check the live page: Synthesia must no longer read CZ

gh workflow run drain-writers.yml -f enqueue=enrich.yml \
  -f inputs_json='{"dry_run":"false"}' -f reason='carry the city-backed places'
# LAST. Running it before the reversal pushes MORE of the 37 to readers.
```

**What changed in the code.** `tit_clearable_columns()` in `includes/api.php`
now returns `hq_city` and `hq_country` as well as the two funding columns, so
`/enrich` has a route to blank a headquarters that was never really looked up.
The reasoning is in the function's docblock: these 37 came off the entity-P17
fallback with no headquarters city behind them, there is no right value to send
instead, and the only correction available was a clear. A clear still has to be
named explicitly, so an absent or empty field still erases nothing, and
`archive_url` stays outside the allowlist.

**The measured numbers, read off the LIVE endpoint and not from the database.**

| | events |
|---|---:|
| a US-filtered reader sees today | **7 of 51** |
| after the reversal | **6 of 51** |

AlphaSense, Ramp, Ollin Biosciences, Databento, RapidPulse, Singularity,
Crystalys Therapeutics. **Databento is one of the 37** and reads
`hq_city=None, hq_country=US` live, so the reversal costs a visible row on
purpose: 6 honest beats 7 where one is accidentally right. It returns at 7
city-backed (Boston) once `enrich.yml` carries the 33 waiting placements.
AlphaSense reads `hq_city=New York` and is not affected.

Synthesia still reads `hq_country=CZ` on the live page as of this handover, on
page 2 of a Czechia filter.

**36 of the 37 are live; the 37th never published.** Checked row by row against
`talent/v1/query` on `signal_id` (which is the `content_hash`). The exception is
the second Synthesia row, `89aae556`, from `press_archive`. So expect the run to
report 37 reversed locally and 36 changed on the site, and read that as the
expected shape rather than a discrepancy. Nothing in the list has drifted since
it was written: no row has since gained a city or a different country.

**The refusal test was inverted, not deleted.**
`test_the_refusal_is_still_correct` asserted `not rev.site_can_clear()`; it now
asserts `rev.site_can_clear()` and guards the door against being shut again.
Keep it until every row in `data/cityless_hq_to_reverse.json` is reversed on
the site and the file is retired.

**The lesson from the incident, which is the part worth carrying forward:** a
cancelled GitHub job still completes the step it is already running. The
placement run was cancelled within minutes and its commit step had already
started, so the bad rows landed on main anyway. Cancel is a promise about the
NEXT step.

`is_placeable` was not widened and the placement backfill was not re-run. A
better placement pass is separate work and needs the owner's sign-off on the
bar.

---

## 2026-08-12: the country-need claim, audited. It holds, and the fix is money rather than weights.

Branch `audit/country-need-read-budget`. **Audit only — no behaviour change, no
weight touched, no cap raised, no workflow dispatched, no plugin change, no
deploy.** No model was called, nothing was written to the database, nothing
under `analysis/recall/` was touched. Two files added, both measurement:
`analysis/ranking/read_share.py` and `tests/test_country_need_ceiling.py`. Every
number is in TECHLOG under this date.

Five things a next session needs:

1. **"US recall is low by design" is TRUE, and it names the weaker mechanism.**
   The weights are as described (US scores 0 for country, ceiling 4.5 against
   6.0 for a country holding nothing). But what binds is
   `interleave_by_country`: a read cut smaller than the number of countries
   present never finishes pass one, and the US bucket sits **50th of 77**. So
   at the walker's ration of 37 the US share is **zero**, not small. At a cut of
   395 the ranking is neutral for the US (18 places against 17 in arrival
   order).
2. **Measured, not modelled:** of `national_press` gate survivors, **52.9% of US
   candidates deferred against 13.5% of everywhere else**; google_news 17.6%
   against 6.2%. `gdelt`, whose demand never reaches its ceiling, shows no gap
   at all — which is the control.
3. **The penalty is on the PUBLISHER's country, not the story's.** A US round
   written up in Sao Paulo ranks as Brazil and gets the full bonus. So **how
   many of the 51 US gold events were ever in the US bucket is UNKNOWN**, and
   the size of any re-weighting prize is unknown with it. Settle it for **$0**:
   `backfill_gnews_2026.py --fetch-only` writes nothing and calls no model.
   Do that before spending anything on this question.
4. **Every option except depth is zero-sum over the same 37 places.** A US floor
   of 10% costs the marginal country of each day its only story (distinct
   countries in the cut 37 → 35). Volume weighting collapses breadth from 37
   countries to 2 and must be refused. Raising the ration takes nothing from
   anybody and is priced: $0.0877/day of history, $5.35 for the 61-day window.
5. **90% is not substantiable under any option**, and a floor cannot manufacture
   reads for candidates that were never gated. If a US number is published after
   a targeted walk, it needs a held-out window and the worldwide family as a
   control, or it cannot be told apart from teaching to the test. The protocol
   is written out in TECHLOG and it is cheap.

---

## 2026-08-12: a US reader sees 5 of the 21 events we hold. The ingest cause is fixed; the backfill is queued, not run.

Branch `fix/place-the-unplaced`. **No plugin change, no version bump, no
deploy.** No model was called and no money was spent. Full reasoning and every
number is in TECHLOG under this date.

**The headline: 5 of 51, now 7 on the live site, and 6 once the reversal
below runs.** Free bought one event that survives its own bar: AlphaSense. Applying the plugin's own clause — `country IN
('US') OR (country IS NULL AND hq_country IN ('US'))` — to the 21 US funding
events the sealed recall set says we hold: 5 visible, 13 carrying no place at
all, 3 filed under the publisher's country (BR, ZA, ZA). Site-wide the
placeless state is 1,666 rows held by 1,633 employers.

Four things a next session needs:

1. **The ingest cause was a cache nothing fills.** `build_signal` consulted the
   employer identity cache and never filled it; no workflow has ever run
   `python -m pipeline.identity --backfill`, so 12,881 of 16,597 employer keys
   have no cache row and the lookup was a guaranteed miss for every new
   employer. Fixed by `identity.place_if_unplaced` — one free network
   resolution, but only for a row that would otherwise carry no country in
   either column. Red-then-green in
   `tests/test_unplaced_rows_get_placed.py`.
2. **Do not let the identity spine loose on history without `is_placeable`.**
   Two bars, both bought by measurement. Two organisations of the same name is
   a notability coin flip (Synthesia resolves to the Czech chemical works, BKV
   Corporation to a Hungarian political party). And a country with no curated
   headquarters city behind it is a hint rather than a fact: that half of the
   resolutions contains **Premier Lacrosse League as Canada**, which is one of
   the 13 US events a reader cannot see. The general `--backfill` is unchanged;
   only the placement paths refuse.
3. **The backfill HAS been run, twice, and it is finished with the free
   route.** 1,666 placeless rows became 1,573; 93 rows placed; 71 carried to
   the live site by `/enrich`; $0.00 spent. Re-run it any time — the worklist
   shrinks now — but 1,545 employers remain and Wikidata does not know them.

   ```bash
   gh workflow run drain-writers.yml -f enqueue=place-unplaced.yml \
     -f inputs_json='{"dry_run":"false","limit":"700"}' \
     -f reason='why'
   ```

   Never dispatch it directly, and keep the limit inside the 90 minute lock
   window: resolution is about 7 seconds an employer. It fills
   `hq_city`/`hq_country`, both already in `tit_enrichable_columns()`, so the
   values reach readers through `/enrich` with **no deploy**.
4. **The $2.14 the owner authorised was NOT spent, and the honest next step is
   $0.13.** No `OPENROUTER_API_KEY` exists in a subagent session, so a paid
   re-read must run on Actions. Before buying 1,666 of them, buy 100: a free
   probe of the 16 US rows found 6 of them **robots-disallowed** and 5 whose
   page states no place, so the fetchable yield is the thing to measure rather
   than assume. And never ask a model where a company is headquartered from its
   name alone — it will answer for all 1,666 and sound certain.

**THE ONE THING THAT NEEDS THE OWNER, and it needs a deploy.** 37 rows are
live carrying an `hq_country` with no headquarters city behind it, written by
the first run of the pass before its bar was tightened and cancelled too late
to stop the commit. Synthesia, the UK company that raised GBP 146m from GV, is
filed under Czechia on the public page. The correction exists
(`reverse_cityless_hq.py`, `reverse-cityless-hq.yml`, all 37 named in
`data/cityless_hq_to_reverse.json`) and it REFUSES to run, because `/enrich`
cannot blank `hq_country`:

```
1. tit_clearable_columns() in includes/api.php must return 'hq_city', 'hq_country'
2. bump Version: and TIT_VERSION, deploy, verify the page
3. gh workflow run drain-writers.yml -f enqueue=reverse-cityless-hq.yml \
     -f inputs_json='{"dry_run":"false"}' -f reason='take back the cityless hq'
```

`tests/test_reverse_cityless_hq.py::test_the_refusal_is_still_correct` goes red
the moment step 1 lands, which is the signal to do step 3.

**And 33 employers are placed locally and NOT on the site.** The second
placement run's own `/enrich` hit a WordPress 503, and the retry was cancelled
on purpose rather than re-run: `/enrich` sends every enrichable column for
every row, so re-running it before the reversal would push MORE of the 37
cityless values to readers. Those 34 rows are all city-backed and correct;
they are waiting on the same deploy. Once the reversal has run:

```bash
gh workflow run drain-writers.yml -f enqueue=enrich.yml \
  -f inputs_json='{"dry_run":"false"}' -f reason='carry the city-backed places'
```

**The 3 misfiled rows need a plugin change and this session did not make one.**
`country_basis=any` in `includes/api.php` is a FALLBACK; making it a real union
of job location OR employer HQ, as the sibling's already is, would recover
them. Stated, not made: a plugin change is a deploy, and the deploy is the
owner's call.

---

## 2026-08-12: the 30 US misses are placed. It is the budget. ON A BRANCH, NOT MERGED, NOT DEPLOYED.

Branch `triage/us-recall-misses`, stacked on `measure/us-recall` (PR #15), which
is itself unmerged. No plugin change, no version bump, no deploy.

**Read this before planning any coverage work.** Full reasoning and every number
is in TECHLOG under this date. The four things a next session needs:

1. **26 of the 30 misses are the read ration, not a missing source.** Zero of
   the 30 are a publisher no route can reach. `rejection_audit.py` now reads
   `data/backfill_state.json`, so a day a walker has FINISHED no longer reads
   as a day we could not reach — which moved the US set from 28
   `outside_our_history` to 2, and the WORLDWIDE set from 87 to 9. Dispatching
   more slices walks past these events again; only depth reaches them, and
   depth is money.
2. **The missing-country defect does not understate the 41.2%.** Checked two
   ways, both in TECHLOG. What it does is worse: the number a reader sees under
   a US filter is **5 of 51**, not 21 of 51. Closing that gap needs no new
   event and buys more than any walk.
3. **There is no free fix for the missing place.** Measured, not assumed:
   `pipeline/identity.py` resolves 2 of the 16 defective employers and gets one
   of those two wrong. Wikidata does not know seed-stage private companies.
4. **90% is not substantiable.** `candidate_rank` deliberately ranks the US
   last, since it scores by country need and the US is the least needy country,
   so US recall is low partly by design. The bound nobody can narrow from here
   is 41.2% to 96%; plan against 65 to 70% and read it as the assumption it is.
   The defensible next number is whatever a full-depth re-walk of the 61-day
   window measures, and that walk costs $5.35 at the walker's own published
   prices.

---

## 2026-08-12: US recall measured, 21/51 with a range (1.76.0). ON A BRANCH, NOT MERGED, NOT DEPLOYED.

Branch `measure/us-recall`, PR open. Nothing here is on `main` or on the site.

**The headline: we hold 21 of 51 independently listed US funding events from
2026-06-01 to 2026-07-31. That is 41.2%, and the 95% interval is 28.8 to 54.8.**
By hiring market: Austin 5/8, New York 8/16, rest of US 5/14, San Francisco
3/13. Those cells carry 8 to 16 events each, so their ranges overlap almost
entirely and they are a work list rather than a league table.

Two findings to read before anything else:

1. **US leadership coverage could not be measured, and that is the result
   rather than unfinished work.** Executive appointments at privately held US
   employers cannot be enumerated from original sources. Open web search returns
   commercial people databases, which we never cite, and the only free
   chronological index left is SEC EDGAR full-text search, which is exactly what
   our own collector walks. Four independent research passes reached for EDGAR
   unprompted, all four came back over 90% exchange-listed filings, and all four
   were discarded rather than measured against.
2. **There is a way through, and 34 rows of it are already banked.** Searching a
   press-release wire for the literal dateline text (`DENVER, June`) enumerates
   private employers chronologically without touching any of our own feeds.
   Three re-run passes produced 34 verified rows that way. They are parked as a
   draft the measurement ignores, at
   `analysis/recall/us/goldset-us-2026-06-leadership.draft.json`. They need a San
   Francisco pass and a New York pass, which stopped only because the session's
   web-search budget ran out.

**The one thing that is a defect in the tracker rather than in the
measurement:** of the 21 events we do hold, 13 carry no country at all. That
makes them invisible to every geographic filter on the site even though we have
them. It needs an extractor fix, not a new source.

### To publish this

Review and merge the PR, then run the weekly measurement or wait for Monday. The
deploy is separate and is still the owner's call:

```bash
gh workflow run deploy-plugin.yml -R dk-forge/talent-intelligence-tracker --ref main -f dry_run=false
```

The site is now behind by three versions: 1.74.6, 1.75.0 and this 1.76.0.

---

## 2026-08-12: filter controls standardised, panel ships open, phone pass (1.75.0). MERGED, NOT DEPLOYED.

**The site is behind by two versions now.** `main` was already carrying 1.74.6
undeployed; this adds 1.75.0. Everything below is on `main` and none of it is
on the live site.

**To publish it — this is the owner's call, and a subagent does not make it:**

```bash
gh workflow run deploy-plugin.yml -R dk-forge/talent-intelligence-tracker --ref main -f dry_run=false
```

Then verify the live page renders the new bar, and match the **commit SHA**,
not "the latest run".

**`contrast-audit.yml` is RED against the live site and that red is correct** —
it measures production, and production is two versions old. CLAUDE.md says not
to disarm it for a green board. It should go green after the deploy.

### What changed

Full reasoning, numbers and the two handover claims that turned out to be wrong
are in TECHLOG under 1.75.0. In short:

1. **Every control has a visible edge in all three theme states.** Worst
   boundary went 1.00:1 -> 4.48:1 (light) and 1.00:1 -> 6.40:1 (dark, and auto
   on a dark OS). The cause was `--tit-line`, a row-divider hairline, doing a
   control edge's job; a new `--tit-ctl-line` reuses the two values the theme
   control was already proven on at 1.74.2. One height, one radius, one type
   size (was four), one edge, width tokens instead of five pixel guesses.
2. **The filter panel ships open**, per the owner. Collapsing is still there,
   remembered for the session only, and a deep-linked filtered view forces it
   open. Cost at 375px: the first data row moves 348.8px, which is less than
   the 360.6px the old panel cost when opened by hand, and it buys 44px targets.
   At 1280px it costs nothing; the bar was already open there.
3. **The phone.** Tap targets under 44px went 345 -> 226 (the remainder is 93
   inline text links, which WCAG 2.5.8 exempts, plus ranking rows, matrix cells
   and per-chart controls — named, not silently done). Dropdown popovers no
   longer run off the bottom: two of them opened 590px and 624px tall on an
   812px screen, and `openDrop_()` now measures vertical room at open the same
   way it already measured horizontal. Usable width 347 of 375px (92.5%).

### The guard, and the trap in it

`tests/test_control_boundaries.py` — four tests, proved red against the pre-fix
tree before they were green. It drives the REAL shortcode markup (via
`render_dashboard.php`'s `TIT_DUMP_HTML` hook) in headless Chrome, so it cannot
drift from what ships. No php or no Chrome **skips loudly**.

**If you write another test like this, do not assert on `innerText` of the
element you are hiding.** For a non-rendered subtree `innerText` falls back to
`textContent`, so the collapsed panel reported 5,239 readable characters. Read
it off the RENDERED ancestor instead: 42 collapsed, 377 open.

### Budget

Markup is **184,578 of 184,600 bytes** and went DOWN by one. The ceiling was
not raised and must not be: almost all of this is CSS, which the budget does
not count.

---

## 2026-08-10: FORWARD-FIRST budget policy. Read this before dispatching a backfill.

**The owner's decision, arrived at with a second AI advisor.** It is a policy
about ORDER, not a new budget system. The $10 cap, the degrade-not-halt
behaviour, the per-run read rations and the approval gates are all unchanged
and all still binding.

### The policy

1. Paid model and discovery spend is capped at **$10 per UTC calendar month**.
   Verified UTC-calendar, not rolling: `spend.month_delta` keys its snapshot on
   `datetime.now(timezone.utc).strftime("%Y-%m")` and measures a delta from a
   committed month-start reading of the key's lifetime usage.
2. **Paid processing prioritizes 2026-01-01 forward.** Forward accuracy is what
   readers use. History is the expensive tail and it is not going anywhere.
3. **Paid pre-2026 extraction and discovery are deferred** until the owner opts
   in.
4. **Correctness still applies to every record already published, at any date.**
   Retractions, corrections and guardrail work are NOT deferred. The gate can
   only fire on a run that declares a window through `TIT_BACKFILL_START`; no
   `correct-*.yml` and not `retract.yml` sets it, so no correction to a
   published row can be blocked by this policy. Test-pinned.
5. **Free structured historical work continues.** Fetching, registries,
   deterministic parsing, validation and dedup cost nothing and are untouched.
   `backfill-funding-bulk` and `backfill-structured-2026` hold no key and were
   deliberately left alone.
6. **Free forward collectors continue after the paid ceiling is reached.** That
   is `--degrade`'s existing behaviour and nothing about it moved.

### The mechanism, in one paragraph

A walker workflow now declares the window it is walking as `TIT_BACKFILL_START`.
`spend.py --degrade`, which every paid walker already ran, additionally calls
`apply_forward_first()`: if that window starts before `FORWARD_FROM` and the
owner has not opted in, it sets `TIT_PAID_READS=off` for the rest of the job.
`pipeline/classify.py` then raises `BudgetExhausted` on the first candidate, the
candidate defers UNMARKED, and the walker records `stopped_early` with a
`next_cursor`. **It takes no balance argument**, deliberately: this is ordering,
so it holds on day one of a fresh month exactly as it holds on day thirty. That
is what stops a history walk taking the headroom forward collection needs.

A run that declares no window is forward work and keeps the allowance. An
unparseable window is UNKNOWN and defers nothing, because UNKNOWN is not a
licence to switch off live collection.

### How to opt back into historical backfill

Either one:

* Dispatch the walker from the Actions tab with **`historical_backfill` ticked**.
* Set **`TIT_HISTORICAL_BACKFILL=on`** in the environment of the run.

Available on `backfill-2026`, `backfill-funding-2026`, `backfill-gdelt-2026`,
`backfill-gnews-2026` and `backfill-press-2026`.

**It is a pause, not a teardown.** No collector or backfill was deleted or
retired. Cursors and the writer-queue self-requeue chain are intact, so a funded
run resumes on the first window it did not do (`tests/test_backfill_pace.py`
already pinned that, and it still passes).

### It escalates if the pause outlives its reason

`ops_status.py [5] SPEND` prints three states: **FUNDED FIRST**, **DEFERRED BY
POLICY** and, once the clock runs out, **an ACTION NEEDED item**. Deferred is a
third state and must never be read as broken or as done.

The clock is the start of the next UTC allowance month after adoption, plus one
health-digest cycle of grace: **review due 2026-09-08**. A new month is new
money, so that is the honest moment to re-decide. Past that date `_report_spend`
returns a problem and ops_status exits 2 until the owner opts back in or
restates the deferral here.

### What this does NOT claim about cost

The read-through model swap has **not** shipped in this repo. `pipeline/classify.py`
still has `MODEL = deepseek/deepseek-chat` for the read-through; only
`GATE_MODEL` is `google/gemini-2.5-flash-lite`. The measured cost ratio of
**0.389** (recorded in the 2026-08-07 entry below, measured twice on independent
token mixes) implies the same $10 would buy roughly 2.6x as many read-throughs
after the swap, but that is an ESTIMATE conditional on a swap that has not
happened, not a description of today. Do not budget against it until it ships.

Last measured actuals, unchanged by this session: $1.4524 over 16 runs, 948
reads to 391 rows, $0.00343 per stored row.

**This session bought nothing.** It changed no model, no cap and no ration, so
it has no measured cost effect of its own. The intended effect is distributional:
paid pre-2026 walks now spend $0 until opted in, and that headroom stays with
forward collection.

### One thing left for the owner to decide

`ab-models.yml` held `OPENROUTER_API_KEY` with no spend step at either end, so a
discretionary model comparison could take the month's headroom from forward
collection. It now runs `spend.py --degrade` like every other paid job. If the
owner wants comparisons to outrank forward collection, say so and it comes back
out; the reverse was assumed here because that is what forward-first means.

---

## 2026-08-07: budget stop. Read this before spending anything.

**No code changed in this repo this session.** The session's work was in the
sibling layoff tracker; this entry exists so the state here is readable cold,
because the owner is out of budget and this was the last dispatch.

### The one thing that will stop you

**The OpenRouter key is exhausted.** Verified in the `collect.yml` run of
2026-08-07T00:09Z, not assumed:

```
ACTION NEEDED: key limit reached: collection will fail with 402
ACTION NEEDED: this month's spend $10.08 is at or past 90% of the $10 allowance
DEGRADED: paid reads are OFF for the rest of this job.
```

**This is the guard working, not a breakage.** `spend.py --degrade` set
`TIT_PAID_READS=off`, the job exited 0, and free collection kept running: the
deterministic extractors, the structured SEC and registry collectors, dedup and
the gate all continue. Paid candidates defer UNMARKED and return on a later
run, so this costs depth, never coverage. **Do not raise the allowance, do not
disarm the guard, and do not "fix" the degraded lines on the dashboard.** The
only real fix is owner-side: top up the key or wait for the month to roll.

Until then, treat any paid measurement as unavailable. A number you cannot buy
is UNKNOWN, and UNKNOWN is not a pass.

### The measured cost floor, both trackers

From a cost ratio of **0.389**, measured twice on independent token mixes
(`google/gemini-2.5-flash-lite` against the incumbent `deepseek/deepseek-chat`):

| scenario | cost floor per tracker at FULL coverage |
|---|---|
| today | (the incumbent, above the $10 allowance in bursts) |
| with the model swap | **$7.78 to $13.62 / month** |
| with batch on top | **$3.89 to $6.81 / month** |

**Batch is a SECOND halving that only unlocks AFTER the swap.** OpenRouter's
batch pricing is confirmed real at 50% off, but the `:batch` slugs exist **only
for Gemini, not for DeepSeek**. So while the incumbent is a DeepSeek model,
batch is not purchasable at any price. Flipping to flash-lite is what makes the
second halving available. **Do not build the batch path yet** — it was
deliberately left unbuilt, and it is worth nothing until the swap ships.

Note this repo already runs `google/gemini-2.5-flash-lite` as the GATE and
`deepseek/deepseek-chat` as the read-through, so the swap here is about the
read-through only. Last 7 days measured: $1.4524 over 16 runs, 948 reads to 391
rows (41%), **$0.00343 per stored row**, projecting $6.22/30d against the $10
allowance.

### Still open

1. **The money classification sweep over ALREADY-PUBLISHED rows.** Unchanged
   and still the top item. The quarantine drain only covered rows above the
   ~$6.5bn outlier ceiling, and none of the four error classes (currency
   mis-scale, AUM, fund closes, IPOs) are size-dependent, so the same mistakes
   almost certainly sit below that line in volume. `guardrails.NOT_A_COMPANY_ROUND`
   vetoes them going FORWARD; nothing has swept BACKWARD.
2. **Do not quote $493.3bn or $214.9bn.** Still unreproduced. The live API
   returns $457.1B. Stamp the query the publish run uses and read the total from
   the endpoint before publishing it. An agent's reported total is a claim, not
   a measurement.
3. **The 11 slugs claimed by two employers** (`ops_status.py` section 1c).
   Blocked on the slug by design; several are two genuinely different employers
   and must NOT be merged.

### Owner-only (a session cannot do these)

- **The ChangXin Memory $8.6bn IPO retract.** Needs a credentialed `retract.py`.
  It must NOT be done as a local-only retraction: that removes the row from our
  copy while leaving it live on the site, and kills every surface that would
  otherwise keep nagging about it. Unchanged from the 2026-08-04 entry.
- **Topping up the OpenRouter key** (above).

### The lesson to carry, in one line

Roughly a dozen defects across both trackers this week were one species: a
mechanism reporting health while doing nothing, so the search is **"what would
never tell us if it broke"** — and the answer comes from running the thing
live, never from a green fixture.

---
---

## 2026-08-05: recall copy fixed, dashboard trend is now a market claim (1.72.0, pushed, NOT deployed)

Three owner-driven changes, full detail and guards in the TECHLOG entry of the
same date. The short version for the next session:

- The recall page's direction sentence names the metric as COVERAGE and says
  "Higher is better". Do not shorten it back to a bare "Held".
- "Updates Collected a Day" renders on the SOURCES page now. The dashboard's
  trend slot is tit_market_trend(): weekly counts from the fixed panel of
  collectors live the whole 12-week window, split by stated headcount
  direction. With no full-window collector yet (collection began 2026-07-26)
  it renders the composition variant and says so on the card; the counts
  variant arms itself once the fleet has the history. The standalone
  direction card is gone; by_direction stays on /aggregate.
- Budgets: query budget held at 15 (itemised at the constant), byte budget
  181,600 -> 184,600 (itemised in the harness). New harness
  tests/php/market_trend.php proves the panel excludes a mid-window flood.
- Recall country table: full country names, headers "Event captured" /
  "Captured with every detail correct", a generated source line under every
  country (data/country_sources.json, built with sources.json), and a
  separate whole-market table with external denominators and a Read column
  (South Korea prints "Not comparable", never 0.1% as a score). The market
  figures are a dated snapshot recorded 2026-08-05; update them there when
  the private benchmark refreshes.
- Version 1.72.0 pushed to main. NOT deployed; deploy-plugin.yml not run, per
  standing instruction.

---

## READ THIS FIRST (2026-08-04, later): the amount queue is empty and the guard now escalates

The section below stands as the diagnosis and is still the ranking. What
changed since it was written:

- **The publish quarantine is empty.** All 15 held rows ($874.2bn) were
  adjudicated individually. 4 accepted (xAI $20bn, Waymo $16bn, DeepSeek
  $7.4bn, Databricks $5bn), 8 rejected and retracted locally (Arch $539bn AUM,
  Turkish Airlines $100bn lira capex, A16z $15bn fund close, ASE $10.5bn capex,
  Blackstone $6.3bn fund close, Corgi $4bn valuation-not-raise, Kingswood $4bn
  twice), 3 already answered earlier the same day. Published funding total goes
  from $214.9bn to a **projected $493.3bn** once the next publish run sends the
  eight released rows. **Nothing has been deployed and no publish run has been
  made**, so the site still shows the old total.
- **Defects 1 to 4 in the list below now have machine guards.** Currency
  mis-scale, AUM, fund closes and IPOs are all vetoed by
  `guardrails.NOT_A_COMPANY_ROUND`, which is what withholds the new
  corroboration auto-accept. It never quarantines on its own.
- **The queue cannot go unread again.** `ops_status.py` exits 2 on any `amount`
  finding older than 48h and names every row and its dollars, and the weekly
  digest mails the same full list. See the TECHLOG entry of the same date.
- **Row 25799 is fixed.** "93.175 millones" is no longer rendered as a figure.

**DONE 2026-08-04:** ChangXin Memory $8.6bn is withdrawn. It was an IPO, not
private funding, and had been ACCEPTED into the ledger on 2026-07-29 by
mistake, so no ops surface ever reported it. Retracted via `retract.yml`
(queued through `drain-writers.yml` — it is a writer, and it is the only path
holding `WP_SITE_URL`/`WP_API_KEY`, which is what the previous sessions were
missing): `wordpress=1 local=1`, run 30875221356, commit `4a6c7dc`. The ledger
verdict is now `rejected`. **Error class 4 is closed.**

That withdrawal also found a defect in `retract.yml` itself — the reason was
interpolated into bash, so `$8.6bn` was recorded as `.6bn` on both sides. Fixed
(inputs now travel via `env:`); the local note is repaired, the WordPress one
cannot be and is not rendered. Full account in the TECHLOG entry of this date.

**Still owed:** the audit below says only 6 of the top 25 rows are a
correctly-scaled private round. The amount queue only ever contained rows ABOVE
the derived ceiling of ~$6.5bn, so everything in the top 25 below that line was
reviewed by nobody. **That gap is now read but not fixed:** of the 12 top-25
rows with no `amount` ledger entry, **7 are wrong** — Marcos $2.5bn (a head of
state, not a company), GSK $2.2bn (an acquisition), Bradesco $2.0bn (a listed
bank's capital increase), Revolution Medicines $2.0bn (a public offering),
Cursor $2.0bn (not closed), Nscale $2.0bn (a duplicate), Ominimo $1.6bn (a
valuation, not a raise). The other 5 are sound. Two of those are error classes
the list of four below does not name: **an acquisition counted as a raise** and
**a person counted as a company**. The table is in the TECHLOG entry of this
date. **None of them are retracted yet** — that is the next session's job, and
the ceiling that hid them is the thing to fix, not the seven rows.

---

## READ THIS FIRST (2026-08-04): the published money total is wrong

A 40-agent audit measured it. Reports: `audit2/00-SYNTHESIS.md` and
`landmark/blast-radius.md` in the 2026-08-04 session scratchpad.

**Of the top 25 rows by `funding_amount_usd`, only 6 are a private company's
disclosed funding round stored at the right scale.** Four distinct failures,
all of which inflate the public money total:

1. **Currency mis-scale.** `100 billion lira ($2.3 billion)` stored as
   **$100.00B**: the parser took the foreign-currency figure and ignored the
   USD conversion the source itself supplied. About 43x wrong.
2. **Assets under management counted as a raise** ($539B of private-market
   assets is not money anyone raised).
3. **Investor FUND raises counted as company rounds** (a $15B fund close is not
   a startup round; one $4B fund appears twice under two spellings).
4. **An IPO counted as private funding** ($8.6B).

Recall side: **of the 20 largest disclosed private rounds of 2026 we hold 9**,
missing the two largest private rounds ever recorded. Not for lack of
collection: in the six days around one of them we stored 1,093 signals, 133
carrying a funding amount, and none was that round.

**This outranks every feature on the backlog.** The product's promise is that a
figure appears only if its source states it, and the biggest number on the page
does not currently meet that bar. Fix the classification (raise vs fund vs AUM
vs IPO), fix the currency parse, re-derive the total, then return to coverage.

Meanwhile keep the honest claim already written into the private benchmark:
this tracker does not lead on coverage (3.2 percent median against commercial
databases across 29 audited markets). It leads on per-row auditability and on
cost. No surface may claim otherwise.

### Other audit-confirmed defects, ranked in the synthesis
- `/aggregate`, `/query`, `/facets`, `/feed` all return `cf-cache-status:
  DYNAMIC` in production, so every filter click lands 2-3 uncached PHP hits on a
  shared host. `api.php`'s comment claiming the edge caches for five minutes is
  FALSE, and a design constant was reasoned from that false premise. Fix is a
  Cloudflare rule (owner action) plus adding `feed` to the htaccess alternation.
- `tit_flush_caches()` deletes `_transient_tit_%`, sweeping the export throttle,
  the feed throttle and the alert suppression with it, 4-plus times daily. Use
  options, not renamed transients.
- Both 2026-08-03 collect runs concluded FAILURE while every collector reported
  the DESIGNED degradation. Degrading is success; two red runs a day is how an
  alert channel gets filtered right before real breakage.
- `%G-W%V` mints an uppercase W that `/alert` rejects with a settled 400, so
  host-watch reddens every ~30 minutes and MASKS a real outage.
- 648 publisher feeds are fetched with whole-body buffering, so one compromised
  or expired-domain publisher can OOM the twice-daily collect run.
- $9.94 of a $10 August allowance went in three days with only $0.88
  attributable, because the backfill workflow runs `spend.py || true` so the
  guard never binds. Meter every backfill before promising a monthly number.
- ~1,000 company and place URLs are in no sitemap index; the sibling repo
  already solved this and the code is a copy.
- `data/talent_intel.db` is 68.86 MB, committed and re-pushed every data tick.
  GitHub hard-rejects at 100 MB, at which point every data job fails at the push
  step. A future outage with a known shape and no alarm.

### Fixed and live this session, do not redo
- Stored XSS: all three in-script JSON-LD blocks emitted stored publisher
  headlines with `JSON_UNESCAPED_SLASHES`, so a `</script>` in a headline could
  break out on the company, place and dashboard pages. Hardened with
  `JSON_HEX_TAG|JSON_HEX_AMP`; guard test proven to fail on the old tree. Live
  at 1.67.2.
- "Where the Money Went" renamed "Money Raised by City": the only card in the
  money trio whose title did not name its dimension.

---


> **benchmark-diff is DORMANT BY THE OWNER'S DECISION (2026-08-03). Do NOT ask
> the owner to set BENCHMARK_COMPANIES or BENCHMARK_FEED_URLS.** He was
> reminded ten times and asked for it to stop. His named benchmarks need no
> list: the aggregate publisher's monthly figure is auto-checked weekly into
> the private benchmark file, the commercial database's public claims
> likewise, and the tripwire already does discovery. The loop exits green at
> zero cost while dormant. Same rule as the sibling repo's tracker-diff.

**2026-08-04, and it is the largest recall defect this tracker has had.** The
three biggest private AI rounds of 2026 were all missing from the page: OpenAI's
March close (~$122bn at ~$852bn), Anthropic's February round ($30bn at $380bn)
and Anthropic's May Series H ($65bn at $965bn). None of it was discovery - the
query pack matched every one of them and the gate ledger holds the proof - so
the fixes are four downstream defects, all in [TECHLOG.md](TECHLOG.md) under
2026-08-04: the amount parser could not read a dollar written as a word
("122.000 millones de dolares" and five more returned NULL), the free gate could
not read the billion-scale register (Series stopped at E while cheap_extract
read [a-k]; no French "leve", no German separable "sammelt ... ein", no
valuation shape at all), dedup collapsed two different rounds in one fortnight
and kept whichever arrived first, and a gate that ERRORED was counted as a
rejection so an eight-hour 85.7% outage looked like a quiet news day. Before and
after on the same corpus: prefilter 13/22 -> 22/22, the amount parser 3/14 ->
14/14, 19 live rows newly quantified with 0 disagreements, 3,069 -> 3,140 tests.
Nothing was relaxed: all seventeen must-refuse amount strings still refuse, and
"93.175 millones" is still NULL because it names no currency.

**AND THE NEXT THING TO FIX IS PUBLICATION, NOT RECALL.** 15 rows worth $874.2bn
sit in `publish_guardrails` with `state='open'` and `reviewed_at NULL`, and
`publish.py` withholds every one of them - Anthropic $30bn is IN the database,
correctly extracted, re-seen 169 times, and has never reached a reader. That was
deliberately left alone: the guard is not wrong (Arch $539bn really is a misread
of "private market ASSETS"), so raising the threshold publishes the wrong ones
with the right ones, and auto-accepting is weakening a number guard. It needs a
corroboration rule plus a human draining the queue. The 2026-08-04 fixes push
MORE correctly-parsed mega-rounds into that queue, not fewer.

**Read this first if you are a new session.** It is the current state of the
build, what is proven, what is broken, and what to do next. Keep it updated as
you go: it is the only thing that survives a crashed session.

Last updated: **2026-08-02**. Plugin **1.64.0 on main and NOT DEPLOYED**
(1.64.0 adds the archive pending state — every publisher-sourced listing row
without a Wayback snapshot now says "No archive snapshot yet. We re-check
weekly; next check by <date>", derived end to end from the real schedule and
enforced by ops_status [2c]; plus the strip's week-date span, the largest
raise's own country, and the repaint's missing label space. 1.63.0 and 1.62.3
are still waiting for the same deploy. TECHLOG 2026-08-02.) Before that:
**18,250** current signals stored, company profiles shipped, cron firing on
schedule but not reliably green, **2,941 offline tests passing** (counted
2026-08-02, not carried forward; one pre-existing failure in
test_funding_amount_parsing, see TECHLOG) plus seven PHP render harnesses.

**1.63.0 is a dashboard reorder waiting for a deploy, and 1.62.3 is waiting with
it.** The chart grid moved from below the update cards to between the filters
and them, the "Narrow It Down" heading is gone (its sentence survives,
shortened), eight lines of directional copy now name the thing rather than the
position, and the quick-view count carries a real space rather than a margin.
Written by an agent, so it is pushed and not published: a session has to run
`deploy-plugin.yml`, then look at the live page at 375px and at desktop rather
than trust the green run. Full entry in [TECHLOG.md](TECHLOG.md), 2026-08-01.

**Read the two sections directly below before anything else.** The budget is
**$10/month** since 2026-08-01 (the section below still argues from $5 — the
arithmetic holds, the ceiling moved, and `cost_projection.py` is the authority
on both); and the gate label ledger, which is the only route to making the gate
free, was silently discarding its own output until 2026-08-01.

**2026-08-02, and both are premise corrections rather than features.** The
writer queue's dispatch order now knows what a slice costs — a chain measured at
3 minutes was waiting 123 for its turn, against 56/92 for the chain doing the
most work. Within the hour bse_india took its last two slices six minutes apart
instead of four hours and the chain finished, delaying the chain it overtook by
six minutes in total. And the discovery tripwire turned out to be armed, priced
and documented as none of those things; its first WRITING run landed 93 leads in
`data/tripwire_worklist.json`. Both in [TECHLOG.md](TECHLOG.md) under
2026-08-02. Spain
joined on 2026-07-31 as the fifteenth live collector and the second that
reports a departure; it is DORMANT, and the section below says how to arm it. Figures
below dated 2026-07-29 are left as they were measured that day; where one has
moved it says so beside it.

Also 2026-07-30: the sources page's collector map derived rather than typed (it
named five of nine live collectors), the dashboard's Top Cities strip counted
under the clause its own pills filter by (London read 18 and returned 1,339),
five funding amounts off by a factor of a million corrected in the parser, meta
and og descriptions added to the dashboard and the three trust pages, and the
cross-tracker pairing built and shipped disabled with the measurement that says
why. Detail in [TECHLOG.md](TECHLOG.md).

**Also 2026-08-02: the benchmark-diff loop, ported from the sibling and
DORMANT.** `run_benchmark_diff.py` + `collectors/benchmark_chase.py` diff an
external reference employer list against our data and chase the gap to each
employer's own press and filings through the ordinary pipeline. The list
arrives ONLY via the `BENCHMARK_FEED_URLS` / `BENCHMARK_COMPANIES` secrets;
with neither set (the current state) the weekly Tuesday slot prints one line
and exits 0 at zero cost. Do not ask the owner to add the secrets. Logs carry
counts and slice indices, never a name; the recall gap emails the owner via
`/alert` only below 90%. TECHLOG 2026-08-02 has the full design.

**Chronological detail lives in [TECHLOG.md](TECHLOG.md)** — that file is what
happened and why; this one is current state and next actions. Both are for the
TALENT tracker only. The sibling AI Layoff Tracker has its own `docs/HANDOFF.md`
(a gated baton) and `docs/TECHLOG.md`; never cross-write them.

---

## How to work on this repo without publishing a wrong number

Written 2026-08-01 from the mistakes that actually happened, not from
principle. The sibling repo carries the same section; keep them in step.

**1. Read facts from `origin/main`, never from the local working tree.** This
checkout runs behind and holds other sessions' uncommitted files. On 2026-08-01
it was **180 commits stale** and two wrong numbers reached the owner from it: a
collector reported as never having run when it had run and stored 48 rows, and
a row count off by ~700. `git show origin/main:path` costs one command. A stale
tree does not announce itself; it answers confidently.

**2. Measure the premise before you build on it.** Both coverage premises above
were briefed as fact and measurement inverted both. An agent that measures and
contradicts its brief is doing the job; build the part that survives and write
down the part that did not.

**3. A green run can do nothing at all.** Backfills and `deploy-plugin.yml`
default to `dry_run=true`: green, zero work. `collect-structured.yml` succeeded
six times while collectors inside it had never produced a health row. Ask what
the run *did*, not whether it passed.

**4. Absence of a signal is not a pass, and a small sample proves little.**
PASS / FAIL / **UNKNOWN** are three states. A session once declared the archiver
broken on "0 of 40 rows have `archive_url`" when the true rate was 72/17,533 —
at 0.4% a 40-row sample finds nothing about 86% of the time.

**5. Look at the rendered result when there is one.** Tests, sitemap counts and
a matched deploy SHA cannot see two links that say the same thing, or a footnote
printed 316 times. Both shipped in the sibling repo on 2026-08-01 with 400 tests
green, and both were found in under a minute by opening the page.

**6. Cite the file when briefing an agent.** An agent briefed against the Form D
and M&A overstatements correctly reported they are in THIS repo's HANDOVER and
not the sibling's TECHLOG, and designed against the right incidents instead.
Memory across two similar projects is exactly where this fails.

**7. Check the escape hatch itself.** `drain-writers`' documented remedy
reported success and fixed nothing for hours. When a documented remedy does not
work, read it before running it again.

**8. State what you did NOT verify, beside what you did.** It is the only thing
that tells the next session where to look first.

---

## The budget is $5/month, and $5 does not fit the architecture (2026-08-01)

`spend.MONTHLY_ALLOWANCE_USD` went $10 -> $25 on 2026-07-30 and **back to $5 on
2026-07-31**, both by the owner. The file kept $25 for a day after the owner had
returned to $5, so every cost decision in that window was measured against a
ceiling five times too high — including a "two weeks of runway left" warning
raised to the owner that was never true.

**What $5 buys, from `cost_projection.py [5]` rather than from opinion:**

| | |
|---|---|
| LLM gate, not optional | **$4.41/month** |
| left for read-throughs | **$0.59** |
| reads that buys | 14/day against demand of **1,102/day** |
| share of full coverage | **1%** |
| full coverage would cost | **$49.14** |

Per-source caps derived at that ceiling are literally `1` for both google_news
and national_press. **They were deliberately NOT applied.** Rationing reads
cannot close a gap the gate has already spent, and a cap of 1 would gut
coverage today in service of a target the architecture cannot yet meet.

**So the road to $5 is making the GATE free, not rationing reads** — replace the
paid LLM gate with a trained classifier
(`docs/PLAN-gate-to-five-dollars.md`, steps 2-5). Until then `spend.py
--degrade` is what keeps the promise: paid reads switch off partway through the
month, every free collector, the free prefilter and both dedup layers keep
running, and deferred candidates return UNMARKED on a later run. **Degraded is
the DESIGNED state at this ceiling, not an incident. Do not raise the allowance
to make it stop.**

Note for anyone reading a cost comment elsewhere: `collect.yml`'s cap block
explained itself in terms of $25 until 2026-08-01. If you find another, it is
stale, not a second opinion.

## The gate ledger was losing the training data it exists to collect (2026-08-01)

**This blocked the only route to $5 and produced no error.** `pipeline/gate_ledger.py`
records one JSONL line per gate decision, and it records **four** verdicts, not
two, because the gate fails open: logging an outage as YES would teach the
classifier that a busy provider is a talent signal.

It was correctly wired at the gate call site and in the three collect
workflows. But `record()` only **buffers**, and five backfill scripts
(`backfill_sec_2026`, `_form_d_`, `_gdelt_`, `_gnews_`, `_press_`) call
`classify.classify()` **without importing `gate_ledger`** — so they filled the
buffer and it died at process exit. Even a flushed shard would not have
survived: none of those five workflows ran `merge_gate_labels.py` after their
`git reset --hard`. **Lost twice, after the money was already spent.** The
module cannot detect this: a run that gated nothing and a run that lost
everything look identical from inside it.

Fixed 2026-08-01: `gate_ledger.around_run(label)` resets before and flushes in
`finally`; all five scripts decorated; all five workflows save `data/gate_labels`
before the reset and merge after it. `run_collect._with_gate_labels` is now
that same function rather than a second copy. Two of the new tests **derive
their subject list from the code** rather than a hand-maintained list, which is
precisely what let five backfills slip.

**Still unproven:** no real backfill has run since. The first genuine
confirmation is a `data/gate_labels/labels-2026-08.jsonl` line appearing on
main. Until then, treat step 1 of the plan as wired but not demonstrated.

---

## Two coverage premises that measurement inverted (2026-08-01)

Both were briefed as fact and both were largely wrong. Recorded because the
measurements cost real time and the wrong versions are intuitive enough to be
believed again.

**1. The "24 missing prefilter languages" were mostly not a language problem.**
The 7x gap is real and reproduces: 117 wired feeds in 23 uncovered languages
returned **1.3%** in-scope against a 95-feed control's **9.7%**. But a
**language-neutral control** settles it — untranslated Latin-script tokens every
newsroom writes anyway (CEO/CFO/CTO, startup, "Series A", seed, VC, unicorn,
IPO) appear in **6.5%** of the control corpus and **1.2%** of the uncovered one,
and no regex touches that ratio. The uncovered feeds are national general
dailies; the covered sample is disproportionately tech and business press.
**About five sixths of the gap is which feeds are wired, not which languages are
read.** Wiring general dailies in COVERED languages would buy the same 1.3%.
Shipped anyway for the part that is real: **1.3% -> 3.3%**, ~24 genuinely in
scope per 2,119 items, at **~$0.08/month** (not free). Four live collisions are
pinned by tests, including Latvian `algas` (wages) being Estonian `algas`
(began) under one regex covering all 23 languages.

**2. The google_news edition dateline would have made English editions WORSE.**
`company_development` rows were 81.4% no-country from google_news against 35.6%
from national_press, so the edition should place the story. It does now — but
**only for non-English editions**.

**CORRECTED 2026-08-01: the "100% identical to en-US" figure was wrong.** It
came from a single query returning 47 items. Re-measured across the full
five-query production pack, the English non-US editions repeat **62-70%** of
the anchor, not 100% (only `en-BD` and `en-HK` are true duplicates at 99.7%;
the anchor re-fetched against itself is also 99.7%, which is the churn floor).

**The conclusion held, but overlap was the wrong instrument.** The ~35% that
differs is the same global English wire re-ranked. What decides it is the
publisher test: items from a newsroom in that edition's own country, in scope,
from a publisher `national_press` does not already read twice a day. On that
measure English non-US editions are **0.0-11.5% local (0-7 new items a visit)**
against **49.0-67.7% (53-163 a visit)** for pt-BR, de-DE and ja-JP. The stored
rows agree: google_news placed BR 48, FR 45, ES 40, JP 39, IT 39 against GB 7,
IE 5, NG 5, SG 4, and ZA / PH / BD / HK at zero. A hand-read of en-GB's 14 items found **one** British employer
(Restore plc) among Cracker Barrel, Hormel, Conagra, Toro, Apple and BBVA
Mexico. Stamping those GB would put a wrong country on exactly the rows the fix
targets, **and a wrong country is worse than an absent one**. pt-BR scores 12/14
and every non-English edition overlaps en-US at 0%.

**Separate finding, FIXED the same day, and the premise moved again on the way.**
Those English non-US editions were re-fetching the US anchor under another name.
Re-measured on the full five-query production pack rather than one query: the
overlap is **62-70%, not 100%** — only en-BD and en-HK sit at the churn floor
(99.7%) — so "identical" was wrong. It did not matter, because overlap was the
wrong instrument. The publisher test settles it: an English non-US edition
returns **0-7** in-scope items per visit from a newsroom in its own country that
`national_press` does not already read, while pt-BR, de-DE and ja-JP return
**53-163**.

All seventeen are withdrawn (`source_registry.WITHDRAWN_ENGLISH_EDITIONS`, with
the per-edition table). Nothing needed building to replace them: every one of
those markets already has publisher feeds read on EVERY run, and the thinnest —
Bangladesh, Ghana, Malaysia — return 30-45 items a run against the 0-7 the
edition gave every four days. `LOCALES_PER_RUN` went 5 -> 4 so the swap does not
raise spend: the withdrawn editions were cheap precisely because they returned
the anchor again, and 5 all-non-English editions a run would have been a 26%
rise in daily candidate load. At 4 the load is flat within 1% and there are 8
productive edition-visits a day instead of 6.7. Read-throughs are capped and
saturated, so no read money moved — only which candidates compete for it.
`python3 -m analysis.editions.measure` re-runs the whole thing, free.

Two consequences worth knowing: the segment budget no longer derives from the
locale rotation (it is `SEGMENT_SWEEP_BUDGET_DAYS`, same 56-segment ceiling —
otherwise shortening the sweep would have silently cut twelve markets off the
coverage page); and ZA and NZ now hold their `discovery_only` listing on wired
feeds alone, so do not read `live_sources=("google_news",)` there as "we query
their edition". Detail in [TECHLOG.md](TECHLOG.md).

**Open, from that pass:** the sources page still says Google News RSS is "38
country editions, 15 languages". It was already wrong (51 plus the anchor) and
the true string is now "35 country editions, 16 languages"; correcting it means
regenerating `wordpress-plugin/.../sources.json` and deploying.

**Read rations now actually bind.** `classify.read_cap` splits the budget by
measured conversion (google_news 761 reads -> 354 rows = 46.5%; national_press
288 -> 160 = 55.6%), but **a `TIT_READTHROUGH_CAP` set in a workflow WINS over
the rule** (deliberate; backfills need 5000). So the rule was live for
national_press and inert for google_news, which kept buying 129 from a bash
`case` statement. Now 99 / 118 with the 217 total pinned in code and asserted by
a test. `ops_status.py [2g]` reads that case statement and warns when the two
disagree, so the code can never look right while the run buys something else.

## Operational fixes worth not relearning (2026-08-01)

- **`drain-writers`' own escape hatch was keeping it red.** `-f resolve=all`
  reported success and cleared nothing, because `"all"` iterated only the
  `orphans` list while failed tickets required an exact ticket ID — and the help
  text said "an orphan run, or a failed ticket". Five failed tickets reddened
  every tick from 00:30 to 01:36. Fixed with a test; landed tickets are still
  untouched because they were never a problem.
- **Evictions produce orphans, and each orphan reddens `drain-writers` on every
  tick until a human clears it.** That is why the failures arrive in bursts. The
  evictor was identified: **`collect-structured`'s own cron**, which fired at
  09:56:32Z and cancelled a pending collect-press one second later. Of
  collect-press's 8 lifetime runs, 3 were cancelled with `total_count: 0`, and
  two of six SCHEDULED slots were evicted.
- **The sources page had two live em-dashes**, from
  `data/sources_catalogue.csv` — a file that is an engineering log AND public
  copy with nothing marking which field is which. The guard went into
  `build_sources_json.py`, the render boundary, and it **refuses to build**
  rather than substituting: of the two offences one wanted a full stop and the
  other a comma, and a silent swap puts words on a public page nobody wrote.
  Notes that never render keep their dashes.
- **`sec_form_d_bulk` stores 2,682 current rows and is not on the sources
  page.** Its `source_name` is "SEC EDGAR (Form D)" while
  `COLLECTOR_BY_SOURCE_NAME` maps only "SEC EDGAR Form D" (no parentheses), so
  it resolves to nothing. The usual failure is a page claiming coverage we lack;
  this is the inverse, real rows with an undisclosed ingest path. **Open.**

---

## The Form D overcount correction (2026-07-31) — APPLIED, and measured

**318 published funding records, $14.25bn, withdrawn on 2026-07-31 (run 30605363355, zero failures).** A Form D
reports an *amount sold*, and three kinds of filing report an amount that is not
money any company raised: a takeover paid for in shares
(`ISBUSINESSCOMBINATIONTRANS` = true, a field in the data set that no code path
had ever read), an uncapped continuous offering whose total is years of
cumulative sales, and an amendment restating an offering already published.
Derivation, every measurement and both rejected rules are in
[TECHLOG.md](TECHLOG.md).

| | before | projected | measured |
|---|---|---|---|
| funding records | 3,344 | 3,026 | **3,026** |
| money raised | $122.0bn | $107.7bn | **$107.7bn** |
| business combinations published as raises | 177 / $8.5bn | 7 / $0.7bn | **7 / $0.7bn** |
| employers with a funding record | 3,127 | 2,906 | **2,937** |

**State: done, deployed, verified.** The corrections-log entry is `applied` with
its projected column kept beside the measured one, live on plugin **1.61.0**.
Every planned signal id was re-fetched from the live API afterwards and none of
them is still published.

**The one row of the projection that missed, and why it is left visible.** We
said 2,906 employers would keep a funding record; the answer is 2,937. The 31 are
employers that ARRIVED between the projection and the run — 32 funding records
worth $3.55bn from a backfill slice and a night of collection, while the ticket
waited behind two other writers. Same cause as the 998-row correction's $10bn gap
on 29 July.

**Do not re-litigate three settled findings.** Sales commission as a cash-raise
rescue (rescues 8, wrongly keeps 5), `ISSECURITYTOBEACQUIREDTYPE` (mis-ticked on
400 rows), and industry group "Investing" (91 rows, $1.56bn, zero of them matched
by the collector's vehicle-name patterns and several of them real employers) were
all measured and rejected. "Investing" is a NAME-vocabulary gap for whoever owns
the collector — the missing shapes are `... Funding LLC`, a `YYYY-N` serial and
`Blocker Corp` — and not an industry to exclude.

**The honest ceiling.** 115 of the 177 takeover filings answer yes and explain
nothing, so on the rate of the 62 that do explain, roughly a dozen real raises
are withdrawn with them. And the current quarter has no bulk data set until it
ends, so 9 July filings worth $0.09bn are untouched and get checked when 2026q3
publishes. Both are on the corrections page in words.

---

## Where things stand (2026-07-29)

**Verified by curl, not by a green tick:** plugin **1.53.0**; dashboard,
`/recall/`, `/corrections/`, `/sources/` all 200; **money raised $101.4B** (was
$124B, then $200.3bn, both before the stale-`company_key` correction); sources
page lists all **9** live collectors and reports a last run for every one of
them; writer queue holds one failed ticket and zero unresolved orphans;
**715 of 715** sitemap URLs clean.

**Twelve registered collectors:** `google_news`, `gdelt`, `national_press`,
`sec_edgar`, `sec_form_d`, `sec_execcomp`, `uk_paygap`, `ats_boards`,
`bse_india`, `edinet_japan`, `opendart_korea`, and `tripwire_chase` (dormant,
correctly absent from the sources page). The last two were built on 2026-07-30
and **neither has made an authenticated call yet**, so Japan and Korea both stay
`discovery_only`; see the TECHLOG entries for what each one measured and what it
refused. The sources page joins a collector to a source name through the
`collector` field on each row of `data/sources.json`, written by
`build_sources_json.py` from `source_registry.COLLECTOR_BY_SOURCE_NAME`. **Do
not re-type that map in PHP.** It was typed there with five of nine entries, so
`national_press`, `sec_execcomp` and `uk_paygap` all read "not yet reported"
while running twice a day.

### Spain (2026-07-31) — built, measured, DORMANT, and it reports departures

`collectors/spain_borme.py`. Keyless, no model, **$0**, and the **second source
in this tracker that states a departure at all** (the other is `czechia_ares`).
It reads BORME Section A, the bulletin every Spanish commercial register
publishes its inscribed acts in.

| | |
|---|---|
| discovery | `boe.es/datosabiertos/api/borme/sumario/{YYYYMMDD}` — Section A, ~30 province files a day |
| document | `boe.es/diario_borme/txt.php?id=…` — **NOT `xml.php`, which robots.txt disallows** |
| what it keeps | the **consejero delegado** alone, under 8 spellings, across 3 act headings |
| measured | 7 real publication days: 213 province files, 15,642 entries, **340 events (141 arrivals, 199 departures)** at 209 employers |
| projected | ~49 a publication day, **~12,700 a year** |
| validate | **340 of 340 build a Signal, 0 rejected, all `verified`**; 155 carry a city |
| tier | **ES stays `discovery_only`** — no run has gone through `run_collect` yet, and the segment budget is still full at 56 of 56 |

**Read three things before you change it.**

1. **The cancel-and-re-inscribe pair is 21% of the raw feed.** A Spanish board
   renewal is inscribed as a total cancellation followed by a total
   re-appointment, so the same person appears at the same office in both
   directions on one date and nobody left — 92 of 432 candidate rows. Both
   halves are declined. A pair at two DIFFERENT offices survives, because SPLA
   SA really did move one man from a sole delegation to a joint one, and
   collapsing on the person alone would delete that.
2. **The office IS the materiality filter, because Spain publishes no
   headcount.** Everything board-grade is 494 acts a day (123,455 a year); the
   consejero delegado is 49. Widening is one entry in `OFFICES` and eight times
   the volume.
3. **A Spanish row is a week old by construction.** The date on it is when the
   registrar inscribed the act; BORME publishes about seven days later (p90 8,
   p99 11). The two-digit year pivots on the publication date, so `(03.02.97)`
   is 1997 and not 2097.

**To arm it:** uncomment the single Sunday cron in `collect-structured.yml`.
The gate is the standing one — a human reads a REAL dry run first:

```bash
gh workflow run drain-writers.yml -f enqueue=collect-structured.yml \
  -f inputs_json='{"source":"spain_borme","dry_run":"true"}' \
  -f reason='first real BORME run'
```

A run is ~210 requests and 10-25 minutes, inside the writer lock's 120-minute
hold. Promotion to `structured_official` is one commit after the first real run
lands **and** the segment budget has room.

### The registry sweep behind it (2026-07-31)

Fourteen more national registries were asked one question — *does the source
STATE a director change as a typed dated event, or would we have to infer it by
diffing two snapshots?* — and every one was fetched live. The ranking, the
numbers and the refusals are the `THE 2026-07-31 REGISTRY SWEEP` block in
`source_registry.py`. **Read it before researching any European registry.**
The two that matter for a next session:

* **Denmark's CVR is the best source on the whole list and it answers 401.** It
  is the only registry found that states BOTH a start and an end date per
  participant AND publishes employee bands. Access is free; the credentials
  come from Erhvervsstyrelsen on request. **This is the single highest-value
  owner ask on the page** — higher than ASX, because ASX needs a licence
  negotiation and this needs an email.
* **Norway is the best buildable one, and it is the EDINET shape.** A real
  role-level change feed (`/oppdateringer/roller?afterTime=`, 1,338 updates a
  day) plus a current-roster endpoint with no per-person dates, so it can say
  *this employer's board changed on this date* and never who or which way.
  `antallAnsatte` is the free materiality filter and it is **unstated on 86% of
  a 147-company sample**, which is a recall hole of the Czech `Neuvedeno` kind.

### Korea (2026-07-30) — built, measured, deliberately not promoted

`collectors/opendart_korea.py`. Zero cost, no model. **Read the scope before you
describe it to anybody**: DART's typed detail codes stop one level coarser than
SEBI's, so what selects a row is the Korea Exchange's own report TITLE, and only
two kinds of change have one.

| | |
|---|---|
| what it reads | `opendart.fss.or.kr/api/list.json`, detail types `E005` and `I001` |
| what it keeps | 4 exchange report titles: a change of representative director (3 spellings) and the appointment/dismissal/early retirement of an independent director |
| measured | 261 of 8,363 rows over 2026-05-01..07-29 (3.1%), ~1,060/year, 12 to 49 a week |
| direction | always `neutral`. The title never says which way the change went |
| `source_url` | `dart.fss.or.kr/dsaf001/main.do?rcpNo=` — and robots.txt disallows that path, so `link_check.py` records it as `robots`. Nothing fetches it |
| tier | KR added to `MARKETS` at `discovery_only`. It was **not in MARKETS at all** before this |

**Three things not to redo.** The English viewer
(`englishdart.fss.or.kr/dsbh001/main.do`) answers HTTP 200 with a body of the
single word "Reject" for 4 of 20 real filings, Kia and Korea Gas Corporation
among them — do not cite it. The periodic-report endpoints (`exctvSttus.json`,
`empSttus.json`) are point-in-time rosters with no appointment date and are
refused rather than diffed. And a missing `crtfc_key` is an HTTP **302** to an
HTML page while a bad key is an HTTP **200** with `{"status":"010"}`, so neither
the status code nor "it parsed as JSON" means success.

**To promote it:** run it once for real
(`gh workflow run collect-structured.yml -f source=opendart_korea -f dry_run=true`
first), read what `corp_name_eng` coverage actually is — a blank declines the row,
and that is the number that decides real yield — then add `opendart_korea` to
`KR.live_sources` and move the status in one commit.

### Discovery widened (2026-07-29, late) — schedule, staleness, markets, feeds

Four changes shipped together, aimed at the 9% recall measurement:

1. **collect.yml's cron now SWEEPS google_news, gdelt, sec_edgar and
   sec_form_d** (one `run_collect.py` invocation each; the loop is in the
   Collect step). Before this the schedule only ever passed `google_news`, so
   the other three ran twice each in their whole lives, always by hand, while
   their last manual run sat in the ledger saying "ok". Each invocation
   carries its own `TIT_READTHROUGH_CAP` (gdelt 100, the SEC pair 40,
   google_news the default 60); the caps are ceilings, not spend — the SEC
   pair found 6 and 3 items on their last real runs. Dispatch keeps its
   single-source input. Pinned by
   `test_the_schedule_sweeps_every_collector_this_workflow_owns`.
2. **Staleness has one authority: `staleness.py`** (stdlib-only, because
   ops_status must run before any venv exists). ops_status used to apply a
   global 36h while health_digest carried a per-collector map, and the two
   disagreed about every source off the 2x/day cron. Leashes are derived from
   each schedule: 14h for the 2x/day sweeps, 48h for the perishable daily
   boards, ~35 days for the monthly structured pair (the old 14-day default
   flagged them mid-cycle, monthly), a quarter-plus for bulk and dormant.
3. **Six markets joined MARKETS, Israel first**: IL (Hebrew and English
   terms), IN, CA, AU, SG, JP, all discovery_only. The part that adds actual
   discovery: a Hebrew `GOOGLE_NEWS_VOCAB` pack, live-verified (leadership 21
   items, funding 26; the מנכ"ל gershayim must be U+05F4 — an ASCII quote
   inside a quoted phrase silently matches nothing), and `("he","IL")` in the
   rotation. 51 editions now sweep in 5.1 days; the derived window widened
   6d -> 7d by itself. A third daily cron slot would cut the sweep to 3.4d at
   +50% spend — the owner's call, documented at `LOCALES_PER_RUN`.
4. **Eighteen publisher feeds joined the catalogue (575 -> 593), every one
   fetched through the collector's own path first.** Notables: HR Dive,
   TechCrunch, GeekWire, The San Francisco Standard, NYT Business, and the
   Apple/Google/NVIDIA newsrooms. Refused with reasons in `feed_checked`:
   Axios/CNBC/Business Wire (robots.txt), Microsoft News (newest item 448d
   old behind a 200), and CTech — the outlet that broke the four missed
   Israeli rounds publishes NO feed, so Israel's English coverage is Globes,
   Geektime, the Innovation Authority and the he:IL edition.

**CORRECTED 2026-08-02: the tripwire is ARMED and its cost is MEASURED.**
This paragraph said it was dormant and unpriced for three days after it was
neither. It was armed on 2026-07-30 (77becc5), Mon+Thu 07:00 UTC with
`dry_run=false`, from `schedule-link-hygiene.yml` — arming it meant DELETING
the cron from `tripwire.yml`, not uncommenting it, because a lock member may
not carry its own schedule. Live queries went out the same day (run
30506967802): 17 queries, $0.0977, **$0.0057 a query**, 3.5x under the $0.02
the plan is sized on. The `staleness.py` half of the instruction below was
never done, because its stated trigger was a line arming removes — see the
2026-08-02 TECHLOG entry.

### Company profiles (built 2026-07-29, live on 1.47.0)

`/talent-intelligence-tracker/company/{slug}/`, computed on render. **714
indexable pages of 7,318 employers**, gated on **3 source documents and either
2 kinds of evidence or 5 documents**. The reasoning is in `includes/company.php`
and the measurement in TECHLOG; the short version is that rows are the wrong
unit (one pay-versus-performance table becomes four rows) and three documents
from one templated feed is one thing said three times.

`tit_company_meets_threshold()` decides the page, `tit_company_gate_having()`
builds the sitemap's SQL from the same constants, and the tests fail on a
threshold typed twice. **Do not add a second implementation of "is this employer
worth a URL".** Below the bar renders and stays linked, but is `noindex, follow`
and out of the sitemap.

**Verify it with `python3 check_sitemap_urls.py`, and do not substitute a
sample.** It fetches EVERY URL with redirects disabled and asserts 200, no hop,
no noindex, and no decoder-dependent character in the raw `<loc>`. It exists
because a twenty-URL hand sample passed while 22 of 712 URLs were broken: the
sample resolved the XML entity and the bug only appears when you do not, so the
sample and the bug were the same shape. Last run: **714 fetched, 714 clean**,
after the key correction below moved three of the URLs in it.

**Five things a future session will otherwise rediscover:**

1. **The slug transliterates and must keep doing so.** No encoding of "&" is
   safe: `%26` 404s, the entity `&#038;` 301s into a 404 for a consumer that
   does not resolve it, and only the resolved literal works. Accents 404 both
   ways. So the slug is `remove_accents`, `&` -> `and`, `[^a-z0-9]` -> `-`.
   **The pre-1.46 slug still resolves and 301s to the canonical one; keep step 1
   of `tit_company_rows()` exactly as it is** or every URL ever published here
   breaks at once.
2. **A collision is refused, not resolved, and the refusal stays.** Two keys
   claiming one slug is one employer stored twice, and serving either would
   show half a history. The three that existed are merged (below), but the
   branch in `tit_company_servable_slug()` is what makes the NEXT unmerged pair
   harmless rather than wrong. **The fix for a collision is always a merge in
   employer identity, never a routing rule.** `ops_status.py [1c]` names any
   pair that appears.
3. **A corrected `company_key` keeps its old URL, and that is a property of
   revisions.** The slug is derived from the key, so a fix to
   `vocab.company_key` moves it. `tit_company_moved_slugs()` joins each
   superseded revision to the current revision of the same signal, and step 3
   of `tit_company_rows()` resolves the old slug to the key that signal holds
   now, so the ordinary canonical comparison 301s it. **Do not add a redirect
   list beside it** — this already covers every correction there will ever be.
   Both slug forms of the old key are indexed, a live key always wins, and an
   ambiguous move is dropped rather than guessed. Proved by running it:
   `php tests/php/route_company_slugs.php`.
4. **The site's SEO plugin is SEOPress, not Yoast.** It prints its own robots
   tag on our routes. The head is buffered and every robots tag replaced with
   one of ours, so nothing here names a plugin. Do not "fix" this by calling a
   plugin filter.
5. **The `robots_txt` filter is inert.** `/blog/robots.txt` is a physical file
   Apache serves from disk, and the robots.txt a crawler reads for this host is
   the root app's. **Manual step, not done:** submit
   `https://asktherecruiter.com/blog/talent-intelligence-tracker/company-sitemap.xml`
   in Search Console, or add it to the root robots.txt. Until then, discovery is
   the internal links from the dashboard table.

### Employer keys (corrected 2026-07-29, run 30490704433)

**DONE, and it was eleven employers rather than the six that were written
down.** `correct_company_key.py` re-issued **38 rows across 11 employers**, 0
duplicates, 0 failures. Six were the `\b` suffix-strip mangling
(`-operative group`), three were the collision merges, and two —
`crossamerica partners lp`, `peace coffee pbc` — were nobody's list at all:
`lp` and `pbc` joined the suffix vocabulary after those rows were stored.

**That is why the worklist is derived and not typed.** The script's targets are
every live row where `vocab.company_key(row.company)` differs from the stored
key, so it covers whatever the last edit to that function moved, and the next
edit needs no new script. `ops_status.py [1c]` reports the same question
continuously, so a stale key is a line in the status output rather than a fact
somebody has to remember.

**The merge is a curated list, on purpose.** `vocab.EMPLOYER_KEY_ALIASES` holds
three entries: one employer spelled two ways by the filer (EDGAR's index vs an
8-K cover page; two GOV.UK pay-gap employer ids for one NHS trust). The
rule-shaped alternative — fold whatever the slug folds — was measured at **274
keys and 624 rows to merge three employers**, and it re-breaks CO-OPERATIVE
GROUP by feeding "co" back to the suffix strip. **An alias may only ever
collapse punctuation**, asserted in `tests/test_identity.py`; anything else is
a rename hiding in a lookup table.

Verified live: the three moved sitemap URLs 301 to their new form (both the
canonical and the pre-1.46 shape of each), the merged employers show their
whole history (Perma-Fix 4 updates, Daré Bioscience 4, the NHS trust 6), and
`check_sitemap_urls.py` fetched **714 of 714 clean**. It is 714 rather than 713
because merging the trust's two GOV.UK ids puts 6 documents behind one
employer, which crosses the gate.

**Not verified:** how any of it looks. Checked by status code and markup, not
by eye.

### Publish guardrails (built 2026-07-29) — quarantine, not halt

Four arithmetic checks run inside `pipeline/publish.py` before anything is sent:
an implausible single funding amount, period totals that do not reconcile, a
printed date span that does not match the data, and a vehicle/SPV name on a
funding row. They cost nothing (no model, no network). Full derivation,
measurements and rejected candidates are in [TECHLOG.md](TECHLOG.md).

**They QUARANTINE, they do not halt.** A flagged row is held out of the batch
and out of every figure; every other row in the same batch publishes. The first
build halted the run instead and both of the first two production runs failed on
the same eight findings while carrying dozens of good records, so that was
changed the same day. A quarantined row is never marked published, so accepting
its finding releases it on the next run with nothing to replay.

**Runs stay green while a quarantine is inside its grace window.** They publish
the clean rows and THEN exit non-zero once a finding has gone unanswered past
it: **192h** for a row that never reached the site (one weekly digest cycle plus
a day) and **72h** for one already on the site, because that is a wrong figure in
public that only a retraction can remove. An aggregate finding (period totals,
date span) still halts immediately: there is no clean subset of a wrong total.

Where to look, without writing anything:

```bash
.venv/bin/python guardrails.py                  # what is quarantined, and the countdown
.venv/bin/python guardrails.py --check --live   # also reconcile the live date span
python3 ops_status.py                           # section [2d]
```

Then answer each one:

```bash
python3 guardrails.py --accept amount/<content_hash> --note 'read the filing, real'
python3 guardrails.py --reject vehicle_name/<content_hash> --note 'SPV'
python3 retract.py <signal_id> 'why'            # rejecting records the judgement;
                                                # retract.py removes the row
```

**Do not accept anything to clear the queue.** An accepted finding never blocks
again.

**Since 2026-09-12 the queue is answered by two referees, and the owner is
consulted only on a disagreement.** `adjudicate_guardrail.py --key <key>
--apply` reads the row and its cited source (archived copy first, then the
live page, then Wayback; a read under 800 characters is a bot wall or an
interstitial and counts as no read), asks `anthropic/claude-sonnet-4.5` and
`openai/gpt-4o` the same question with the money rules quoted, and applies the
verdict ONLY when both return the same one: accept and reject go through
`guardrails.review()` exactly as the CLI does, and an agreed `edit` appends a
revision through `store.revise()` with the corrected amount or basis and then
accepts the finding. A disagreement, an unreadable source, a non-JSON answer
or a verdict under confidence 50 is UNKNOWN: the spec file in
`analysis/adjudications/` holds both verdicts and nothing is applied. Every
run writes that file with the spend. $0.10 per run, metered from OpenRouter's
own cost figure before every request. The owner reads the disagreements, not
the queue.

### Three traps that will bite you today

1. **`deploy-plugin.yml` defaults to `dry_run=true`.** A plain dispatch is a
   green run that uploads **zero bytes** — every step passes, the FTPS upload is
   skipped. Always `-f dry_run=false`, then **curl the live `ver=`**. This was
   walked into an hour after being documented; reading about it does not prevent
   it, only the verification step does.
2. **Never dispatch a database writer directly.** GitHub keeps one pending run
   per concurrency group and silently evicts the waiter. Queue it:
   `gh workflow run drain-writers.yml -f enqueue=<wf>.yml -f inputs_json='{"dry_run":"false"}' -f reason='why'`
3. **`correct-*.yml` also default to `dry_run=true`.** A replay with guessed
   defaults is a green run that changes nothing.
4. **A backfill is a CHAIN now.** Dispatch the whole window you want; the
   committed cursor in `data/backfill_state.json` decides where a run actually
   begins, and each run queues the next. A chain that stops says so — `halted`
   or `stalled` in `ops_status.py [2e]` — and never requeues itself out of it.
   Fix the cause, then re-queue the backfill; it resumes at the cursor.

### Cost and coverage (2026-07-30) — worldwide costs $100.99/month, and $25 is the allowance

**Run the program, do not trust this paragraph:**

```bash
python3 cost_projection.py          # live prices; --offline uses the snapshot
```

It reads the health ledger and OpenRouter's price list and prints what
worldwide coverage costs, labelling every number MEASURED (what the provider
charged), COUNTED (the funnel) or MODELLED (a price list times a token count).
It exits **2** when full coverage does not fit the allowance, which today it
does not.

**The headline: full coverage is $100.99/month against a $25 allowance, and
$59.29 with the conditional second pass shipped today.** $5 is not reachable
and $9.31 is the floor with every lever stacked, two of which are unverified
model swaps. **The gate alone is $5.70 and is not optional** — it is how we
know which 1,282 of 3,156 daily candidates are worth reading — so any target at
or below $6 is a target below the cost of looking.

| configuration | total |
|---|---|
| full coverage, read-late | $100.99 |
| second pass CONDITIONAL **(shipped)** | **$59.29** |
| + extraction on `gemini-2.5-flash-lite` | $18.79 |
| + leadership free, free funding extraction, cheapest models | **$9.31** |

Where the money is, and the surprises in it:

| stage | model | $/month at full coverage |
|---|---|---|
| gate | gemini-2.5-flash-lite | $4.15 |
| extraction | deepseek/deepseek-chat | **$31.69** |
| read-through | claude-sonnet-5 | $40.14 |

- **The second pass buys ONE FIELD and no facts**, and it is now conditional.
  `interpret()` is asked for one key, writes one attribute, and sees 500
  characters of teaser against extraction's 4,000 — it cannot change a stored
  fact and cannot know more than extraction did. Extraction already writes that
  field for free. Measured on 4,171 fused-deepseek sentences against 452
  Sonnet ones, `prompts.weak_reasons` flags **8.7% of deepseek's Latin-script
  prose and 1.0% of Sonnet's** — nine to one, which is the evidence the triage
  measures what it claims to. So the frontier call is bought for the ~9% that
  need it. **−$41.70/month.** `TIT_READ_ALWAYS=1` reverts it.
  Caveat in the code: the tests find DEFECTS, not dull prose.
- **"deepseek restates the headline" is not true of the corpus.** Mean headline
  overlap 0.150 against Sonnet's 0.158. What is true: thinner (127 characters
  against 194) and hedging one time in fifteen. The earlier A/B generalised from
  one sample and this file repeated it.
- **Free extraction is 15x better on FUNDING than overall**: 33.2% of the 289
  stored funding rows close from the headline alone, against 2.2% across the
  paid path. Funding headlines state every field. 88% are Latin-script, so
  English-first is not the ceiling anyone assumed.
- **The gate is 5% of the bill.** Batching it saves ~$1.66/month, not the
  order of magnitude it looks like: `GATE_SYSTEM` is 217 tokens against ~287 of
  item text, so the shared prefix is 43% of a gate call, not the 86% it is for
  extraction. Not built; it needs the candidate loop split into a free pass and
  a paid pass, and $1.66 does not buy that risk.
- **Prompt caching is worth exactly $0** on `deepseek/deepseek-chat`: no
  endpoint serving that slug publishes an `input_cache_read` price. Re-checked
  2026-07-30. `deepseek-chat-v3.1` does, at ~0.5x, which is a **model** decision.

**What shipped.**

1. **The read-through is bought LAST.** 477 interpretations were bought against
   320 rows stored, so a third went to records a `validate` rejection or one of
   the two dedup layers settled a moment later — all free.
   `classify(interpret_now=False)` + `store.duplicate_verdict()` + 
   `classify.interpret_late()`. Safe because `content_hash` never reads the
   read-through and `build_signal` checks it only for emptiness; both asserted.
2. **The ceiling degrades, it does not halt.** `spend.py --degrade` on both
   collect jobs. Past 90% of the allowance it sets `TIT_PAID_READS=off`,
   `classify()` refuses before the gate, and the candidate defers UNMARKED.
   Free collectors, the free prefilter, deterministic extraction and both dedup
   layers keep running. The health row says `DEGRADED: monthly allowance spent`.
   `MONTHLY_ALLOWANCE_USD` 10 -> 25.
3. **`READTHROUGH_CAP` 200 -> 75, and the direction is deliberate.** The
   binding ceiling moved from the run to the MONTH: a cap of 200 does not spend
   $75, it lets demand (862 reads/day, measured) spend $75, so the allowance
   would be gone in ten days and paid reads off for twenty. Ten good days and
   twenty thin ones is worse coverage than thirty even ones. `collect.yml` sets
   google_news 45, gdelt 8, the SEC pair 40 (headroom on a demand of two).
4. **A country's second story never outranks another country's first.**
   `candidate_rank.interleave_by_country`. Scoring alone could not do it —
   forty candidates from one thin country all score `W_COUNTRY_EMPTY` and eat
   the run in arrival order. A quota was refused (most countries have nothing
   most days, so a quota spends the budget on absence). **This is what makes a
   cap of 75 acceptable: a capped run is not a random 75 of 249, it is the 75
   that buy the most countries.**
5. **The funnel is in the ledger**: `source_health.candidates / gate_calls /
   gate_rejects / budget_deferred`. `budget_deferred` is the coverage gap and
   used to exist only in a step log.
6. **`ab_models.py --extraction`** sends the production `SCHEMA_HINT` and scores
   agreement field by field on the six that decide what a record IS. Built
   because extraction is the largest line and the two swaps that would move it
   ($20.52 or $4.90) are quality decisions nobody should take on arithmetic.

**Where Germany's twelve rows come from.** Not a missing feed and not a filter.
The press run on 2026-07-30 gated 627 candidates, kept 249 and could read 200;
the 49 it refused were in Chinese, Hebrew, Serbian, German, Vietnamese and
Korean. And the "10.8% non-US" figure is about the FREE collectors — `uk_paygap`,
`sec_execcomp`, `sec_edgar`, `companies_house` are US/UK filing regimes by
construction. The paid news path is already 90%+ not-US/GB (google_news 362 of
388, national_press 180 of 205). More worldwide coverage means more paid reads
spread across more countries, which is exactly what 3 and 4 above trade off.

**Not attempted: 43-language free extraction.** `cheap_extract`'s English
restriction is not one gate but six vocabularies plus a capitalisation
heuristic, and **there is no non-English corpus here to hand-check against** —
`signals` stores headlines, not the `raw_text` a parser reads. The existing bar
is 31/31 correct. Worth ~$0.0032 per record closed (both stages, since a free
close skips the read-through too), so it stays on the list behind a captured
corpus.

Full derivation, including what was refused, in TECHLOG 2026-07-30 "worldwide
coverage priced honestly".

### Open, in priority order

| # | What | Why |
|---|---|---|
| 1 | ~~Bounded backfill slices~~ **BUILT 2026-07-29** | `backfill_slices.py`. All four backfills take one measured slice, commit it, and queue the next in the same commit; `timeout-minutes` 350 -> 90, below `LONG_HOLD_MINUTES`. Progress in a committed `data/backfill_state.json`, shown at `ops_status.py [2e]`. Proven live by run 30481065108, which also found the publish-failure gap now fixed. |
| 2 | ~~Scope breach: layoff 8-Ks stored here~~ **FIXED 2026-07-29** | It was **seven** rows, not four: + Elastic (7% of its workforce), Commerce.com, and Verizon — the row the guard was originally written for. Forward fix is a third arm, `prefilter.filing_reduction_plan`, reading the filing BODY. Backward fix is `correct_layoff_scope.py`. Measured: 3,784 filings re-read, 0 unreadable, 6 announcing a reduction (0.16%). |
| 3 | ~~Link checker + Wayback~~ **BUILT 2026-07-29, ARMED 2026-07-30, PROVEN END TO END 2026-07-30** | `link_check.py` + `archive_sources.py` + the `source_links` ledger. Scheduled from `schedule-link-hygiene.yml`, which writes a queue ticket — never from a cron in the two writers themselves, which would be evictable. Archiving every 3h, rot sweep daily. A reader filtering the live dashboard to `Marvell` sees the `Archived` link. What is left is coverage: 71 of 656 in-scope URLs, reported scoped by `ops_status.py [2c]` and mailed weekly. |
| 4 | **Re-file 12 split office rows** | They sit across two pillars, plus a 4Life duplicate filed both ways. Needs a queued `store.revise()` pass. |
| 5 | ~~Company profile pages~~ **BUILT 2026-07-29, live on 1.47.0** | `/company/{slug}`, measured threshold gate, **714 indexable pages**, every URL verified. Employer keys corrected and the three collisions merged the same day; a moved key's old URL 301s. See the sections below and TECHLOG. Next step is Search Console, not code. |
| 6 | **Country/city/industry SEO pages** | Needs a **per-cell threshold**. Thin programmatic sets get filtered at the *set* level, dragging strong pages down with them. |
| 7 | ~~Publish guardrails~~ **BUILT 2026-07-29** | `pipeline/guardrails.py`, on the write path, quarantining rather than halting. Next step is to ANSWER what it holds, not to build anything. See below. |
| 8 | ~~First live tripwire run~~ **DONE**: queries 2026-07-30, first WRITING run 2026-08-02. **Second recall measurement still open.** | 39 live queries across two runs, $0.0057 each MEASURED and reproduced, now charged in `cost_projection.py` at $0.29/month. `data/tripwire_worklist.json` holds 93 leads. What remains is the CHASE (nothing has stored a row against a lead, so cost per confirmed miss is unmeasurable) and a second recall point, without which the trend chart cannot draw. |
| 9 | **Take the preamble exit** (instrumented 2026-08-04, blocked on the exhausted key) | Extraction re-sends a 2,509-token byte-stable preamble uncached on every call — `deepseek/deepseek-chat` has no endpoint pricing cache reads, and the ledger's last 27 runs bill `cached_tokens = 0`. The priced exit is extraction on `gemini-2.5-flash-lite`: extract $27.23 -> $4.78/month at full coverage. Two proofs owed before flipping `TIT_MODEL`, both needing a topped-up key, both one command: `ab_models.py --extraction` (quality, field by field) and `ab_models.py --cache-check` (billed cached tokens, three-state verdict). Full procedure in TECHLOG 2026-08-04 "the preamble exit". |

### Non-negotiable

- **Never store an aggregator as a source** (commercial funding databases,
  startup-intelligence platforms and ecosystem directories; the domain
  blocklist in `collectors/national_press.py` is the authoritative list):
  discovery pointers only; cite the original publisher.
- **Never bypass a paywall. Never scrape LinkedIn** (`validate.py` blocks it).
- **Never write a row directly.** `extract → validate → store → publish`, and the
  raw dict **must** set `raw_text` or the extractor returns `None` silently.
- **An LLM claim is a lead, never a record.** The tripwire prefixes model-asserted
  fields with `claimed_`; the chase takes the employer name and nothing else.
- **No em-dashes in UI copy. No superlatives** on page, meta or structured data.
- **Cost ceiling $10/month** (`spend.MONTHLY_ALLOWANCE_USD`; $10 -> $25 on
  2026-07-30 -> $5 on 2026-07-31 -> $10 on 2026-08-01, all by the owner. This
  line said $25 until 2026-08-02; `cost_projection.py` is the authority, not
  this list). It holds by rationing, not by luck: dedup before the LLM, gate on
  headline+teaser only, per-language prefilters, earned cadence, deterministic
  closes, and a per-run read cap sized to the MONTH rather than the run. Feeds
  are free; only stories cost. Full worldwide coverage would be $100.99/month, so
  the cap is a real trade and `pipeline/candidate_rank.py` is what decides which
  stories fit inside it. `python3 cost_projection.py` re-derives all of it.

---

## Coordinates

| | |
|---|---|
| Repo | `dk-forge/talent-intelligence-tracker` (public — keeps Actions free) |
| Live page | https://asktherecruiter.com/blog/talent-intelligence-tracker/ |
| REST API | `https://asktherecruiter.com/blog/wp-json/talent/v1/` |
| Sibling (do not touch) | `dk-forge/ai-layoff-tracker` — live product on the same host |
| Local checkout | `~/Projects/AI Talent Intelligence Dashboard` |

Run `python3 ops_status.py` first, every session. No deps, no keys.

### Verifying a deploy actually landed

A green Actions run is not proof. The run listed right after a push is usually
the *previous* commit's, so match the **commit SHA**:

```bash
SHA=$(git rev-parse HEAD)
gh run list --repo dk-forge/talent-intelligence-tracker \
  --workflow=deploy-plugin.yml -L 6 \
  --json headSha,status,conclusion \
  -q ".[] | select(.headSha==\"$SHA\")"
```

Then check the live page, with the UA the host will accept:

```bash
UA="TalentIntel/1.0 (+https://asktherecruiter.com)"
curl -s -A "$UA" "https://asktherecruiter.com/blog/talent-intelligence-tracker/?cb=$RANDOM" \
  | grep -o "css?ver=[0-9.]*"
```

That version must be the `TIT_VERSION` you just shipped, with an mtime suffix.
Grepping for `dashboard.css` will find nothing even when everything is fine —
see gotcha 0.

**There IS a `php` binary on this machine** (8.5.8 via Homebrew), and this file
said there was not. That matters, because it means the five harnesses under
`tests/php/` can be run locally before a deploy rather than only in CI:

```bash
for f in render_recall route_company_slugs render_place_pages \
         render_dashboard enrich_and_correct; do php tests/php/$f.php || break; done
```

The deploy workflow still lints every PHP file with `php -l` before it uploads,
so a syntax error fails the deploy rather than the site. Do not skip the
workflow to "save time".

---

## Job-posting volume (2026-07-29)

Job ads are the most direct evidence of hiring there is, and the tracker's
promise is to know before the ad appears — so the ads themselves have to be
counted too. `collectors/ats_boards.py` does that, and this session made the
volume a first-class thing rather than a side effect.

**What changed.**

- **Lever and Workable** join Greenhouse and Ashby. Lever is the only one of the
  four that distinguishes a missing board from an empty one (it answers
  `{"ok": false}` rather than `[]`), and it publishes posted salary bands, so
  the Ashby pay row now has a second source.
- **SmartRecruiters is withdrawn.** `https://api.smartrecruiters.com/robots.txt`
  is `Disallow: /` for every agent except LinkedInBot. The endpoint answers us
  200 anyway, which is exactly why this is enforced in code rather than by
  whether a request works. The five employers on it (Bosch, Ubisoft, Wise,
  Kiabi, Sodexo — 5,800 postings between them) moved to a `withdrawn` list in
  `collectors/ats_watchlist.json` with the reason; the parser and its fixture
  stay in place in case the terms change.
- **robots.txt is checked per ATS host** using `national_press.robots_allows` —
  imported, not reimplemented. A blocked board is reported as `robots` and left
  OUT of the failure tolerance: their terms are a decision, not an outage.
- **The archive gained the fields that make it renderable.**
  `data/ats_board_state.json` now records `company_key`, the board URL, the ATS
  and a recomputed `trajectory` per board alongside the daily counts.
- **`build_board_series.py`** (DORMANT, nothing schedules it) turns that archive
  into `wordpress-plugin/.../data/board_series.json` and can POST it to a new
  keyed `talent/v1/board-series`. `includes/board_series.php` renders it on the
  company profile as an inline-SVG sparkline with the rule printed beside it.
  The endpoint refuses any board without the URL it was counted from.
- **`resolve_ats_boards.py`** (run by hand) finds boards for employers we
  ALREADY hold signals for, and reports the name evidence behind each hit.
  Greenhouse, Workable and the Lever board page publish the employer's own name,
  so a slug belonging to somebody else is caught; Ashby publishes none, so an
  Ashby slug is a human judgement and is labelled `slug_only`.
- **Health counts what it READ, not what it emitted.** `run_collect` now reads
  `module.LAST_RUN["read"]` when a collector exposes it. Without that, a
  diff-shaped source is `degraded` every day nothing moved — which is most days,
  until nobody reads the health page. `health_digest.py` also gained
  `"ats_boards": 48`; it had been on the 14-day default while running daily.

**The direction rule, which is the part to argue with.** A board is `rising` or
`falling` only if it moved by at least 5 roles AND at least 10% over 30 days,
across at least 4 readings spanning at least 14 days. Otherwise `flat`, and with
less evidence than that, `unknown` — "we cannot tell" is a real answer and
renders as one. A rising board is evidence of hiring. **A falling board is not
evidence of cuts** and is never rendered as any: roles leave a board when they
are filled, withdrawn or reposted. Only growth is published as a signal row.

**What cannot be back-filled, ever.** These APIs publish no history and no
closed-on date, and no archive holds snapshots of them. Every series starts the
day we began counting, so a day the daily run misses is gone permanently. That
is why `collect-structured.yml` commits `data/ats_board_state.json` on
`!cancelled()` rather than on success.

---

## Link rot and archiving (built 2026-07-29, armed 2026-07-30)

`link_check.py`, `archive_sources.py`, and the `source_links` table they share.
Zero cost: no model is called by either, ever.

**Why it is load-bearing here and not merely nice.** The promise is that every
update links to the filing or report behind it. A source link that dies does not
inconvenience a reader, it silently converts a sourced claim into an unsourced
one, and the page looks identical afterwards. With 575 publisher feeds across
139 countries, many of them small national outlets, that is a certainty.

**The ledger is keyed on the URL, never on the row.** 15,631 current signals
share 12,890 distinct source URLs and the SEC collectors put thousands of rows
behind a handful of index pages, so one check and one snapshot serve all of them.
Nothing here deletes, retracts or revises a signal: the single write to `signals`
is `archive_url`, a provenance column that can reach no claim, figure, date or
source URL. Deciding what to do about a dead link is a human step, on purpose.
An automatic reaction to an HTTP code would let a publisher's bad afternoon
delete evidence.

**Do not replace this with a WordPress broken-link-checker plugin.** They crawl
POST CONTENT. Our source links live in `wp_tit_signals`, so such a plugin would
check a handful of prose links, find them healthy, and paint a green badge over
an entirely unchecked corpus, which is worse than no checker because it arrives
with a reassuring number attached. Said again in a comment at the top of both
`link_check.py` and `pipeline/source_links.py`.

### Measured on real stored URLs, 2026-07-29 (dry runs, nothing recorded)

| Population | Checked | Rotted | Notes |
|---|---|---|---|
| `national_press` | 27 | 0 | one consent-gate bounce, one HTTP 454 |
| `google_news` | 101 | 0 | 89 live, 10 bot-walled, 2 robots-disallowed |
| `gdelt` | 3 | 0 | |
| `ats_boards` | 10 | 0 | |
| **publisher subtotal** | **141** | **0 (0.0%)** | |
| random sample of the whole corpus | 150 | 0 | all live; ~90% SEC, ~8% GOV.UK |
| **total distinct URLs checked** | **291** | **0 (0.0%)** | |

**Read that number with its age and its mix.** These rows are days to weeks old
and rot is a function of time, and the corpus is ~99% SEC EDGAR and the GOV.UK
pay-gap service, both of which keep their documents indefinitely. 0% today is a
baseline, not a result. The value of the ledger is the SECOND measurement, and
the per-publisher breakdown after it: a publisher going from 0% to 60% has
changed its URL scheme, which is a fix rather than a lament. It also means the
rot to watch is entirely in the 141-URL publisher tail, which is growing fast
and is where the 139-country catalogue lands.

**Wayback coverage already held, before we capture anything:**
publisher URLs **38/131 (29%)**, SEC and GOV.UK URLs **4/150 (3%)**.

That gap decided the collector default. EDGAR and the GOV.UK pay-gap service keep
their own documents indefinitely; the small-outlet tail does not. Spending a
40-capture per-run budget on 12,700 SEC index pages would take most of a year to
preserve documents a government already preserves, so `archive-sources.yml`
defaults to `--collector national_press,google_news,gdelt,ats_boards`. Blank it
once the tail is covered.

### The finding that justifies the drift guard

The sweep's one loud hit was `hln.be`, which answers 200 and lands on
`myprivacy.dpgmedia.be` — a different registrable domain. That is a consent
gate, not a takeover, and the checker now says so, because the gate carries the
article URL back with it in its callback and a squatter has no reason to name the
document it replaced. The distinction is the whole point: `drifted` has to keep
meaning "somebody else is serving this now" rather than degrading into a list of
European cookie banners. The case it is really for is
`botswanaguardian.co.bw`, which became a betting site whose feed verified
perfectly green. A cited article that quietly becomes a casino is worse than a
404, because a 404 announces itself.

### They are armed — from outside their own files (2026-07-30)

Both write the database, so both hold the single `talent-collect` lock, so
**neither may carry a cron of its own.** A scheduled run enters that group as an
uncoordinated third body and either evicts the pending run or is itself evicted,
ending `cancelled` with zero jobs, no logs, no annotation, and inputs GitHub
will not disclose — an orphan a human has to close by hand. There are 15 of
those in `data/writer_queue.json` from 2026-07-29.

So the schedule lives in **`.github/workflows/schedule-link-hygiene.yml`**, which
is not a writer and holds no lock. It writes a *ticket*:

| slot | ticket | run |
|---|---|---|
| `20 */8 * * *` | `archive-sources.yml`, `dry_run=false` | Wayback pass, three times a day |
| `30 5 * * *` | `link-check.yml`, `dry_run=false` | daily rot sweep, before the 13:00 Monday digest |

**The cadence was retuned twice and the arithmetic is the argument both times:
nightly -> every 3h on 2026-07-30, then 3h -> every 8h on 2026-07-31.** The
scheduled scope holds 716 distinct source URLs, 227 archived, and the real
capture queue is 444 confirmed absent from Wayback. A run resolves 15-30% of
what it examines from the free availability API and captures at most 40 more,
roughly half of which land first try, so a run is worth about twenty snapshots.
Eight runs a day clears that queue in about three days; three runs a day clears
it in about eight.

**Eight days is the right trade, and the lock is why.** Every run holds the
single `talent-collect` slot for up to 25 minutes (`DEFAULT_DEADLINE`). Eight
runs is 200 minutes a day — a seventh of the day with collect, enrich and every
backfill slice queued behind an archiver, then landing on the WordPress host in
a burst when it clears. Three runs is 75 minutes. Bluehost 504'd for everything
under `/blog/` twice on 2026-07-30/31; smoothing that bunching is worth more
than five days of archive latency.

And it was never hourly. The sibling tracker's own hourly archive sprint was
audited and REVERTED on 2026-07-30 after three consecutive runs were handed 0, 2
and 7 candidates: rate does not buy yield once the queue is short. Our 444 is a
real backlog today and will not be one next week, at which point every extra
slot is a 25-minute lock window spent on a no-op. If the queue is still long in
two weeks the lever is `spn_max` or the `collector` scope, not this cron.

The rot sweep went weekly to daily for a plainer reason: 150 URLs a week against
14,796 cited documents revisits a given link about twice a decade, which is not
a check.

`drain-writers.yml` dispatches each ticket only into an EMPTY group, so it cannot
be evicted; if one somehow is, its inputs are on file and it is re-dispatched
automatically. The enqueue is `--if-absent`, so a slot firing while a six-hour
backfill holds the lock waits rather than stacking a ticket per night.

To run one by hand, queue it — never dispatch it:

```bash
gh workflow run drain-writers.yml -f enqueue=link-check.yml \
     -f inputs_json='{"dry_run":"false","random":"true","limit":"200"}' \
     -f reason='ad-hoc rot measurement'
```

The leashes in `staleness.py` move with the cadence (2400h -> 54/180 when they
were armed -> **`archive_sources` 26, `link_check` 36** at the current one), or a
checker that stopped running would look exactly like a checker with nothing to
report. The test now DERIVES the bound from the cron rather than pinning a
number, so the next cadence change cannot leave a dead job looking healthy for a
fortnight. `ops_status.py [2c]` prints the arming state, derived from the
workflow files, and goes red if either writer ever grows a cron.

**A dry run cannot refresh that clock**, which is the other half of the guard: a
hand dispatch carrying the `dry_run=true` default records nothing to
`source_health`, so a schedule that quietly went dry still ages into STALE.

**Coverage the schedule can actually reach.** The pass is pointed at the
publisher tail (`national_press,google_news,gdelt,ats_boards`), which is 656 of
14,796 distinct source URLs — 4.4%. The other 95.6% are SEC and GOV.UK filings
whose publishers keep them indefinitely, so that share is this schedule's ceiling
and not a stall; `[2c]` says so next to the percentage. Widen it by editing the
collector default in `archive-sources.yml`.

Which is why coverage is now reported SCOPED as well.
`source_links.archive_coverage()` measures archived-over-in-scope (71/656,
10.8%), a ratio with a ceiling of 100% that moves when the job runs, rather than
archived-over-corpus (0.5%), which reads a healthy archiver as a stalled one.
`ops_status.py [2c]` and the weekly digest call the SAME function, for the reason
the staleness leashes live in one module: a dashboard and an email disagreeing
about this number would leave a session no way to tell which was lying.

**And the silence now has an alarm of its own.** `health_digest.archiving_stalled()`
fires when work is outstanding AND no snapshot has landed in seven days, and it
is in `needs_human`, so it mails. Nothing else here can see that failure: a job
that runs green every three hours and records nothing is not stale, not degraded
and costs nothing. It happened on 2026-07-30 — run **30507215991** went out by
direct dispatch, took the `dry_run=true` default, examined 164 URLs, found 24
already in Wayback and recorded NONE of them — and went unnoticed for a day
because no number anybody reads described it. The digest reports SOURCE LINKS
every week now, findings or none: a metric that appears only once it is bad
cannot show a slow slide.

**Verified:** the recording path. Runs 30473757174 (link-check, 17:05Z) and
30474293718 (archive-sources, 17:12Z) on 2026-07-29 both recorded, merged and
pushed — commits `f56164e` and `c18288e`. 72 rows now carry an `archive_url`.

**Verified 2026-07-30:** the reader-facing fallback link, which this document
previously recorded as unverified. Plugin **1.58.0 is live**, and filtering the
dashboard to Employer = `Marvell` renders

```html
<span class="tit-archived"><a href="https://web.archive.org/web/20260729172104/https://inc42.com/buzz/semiconductor-major-marvell-to-invest-250-mn-in-india-double-headcount/"
   rel="nofollow noopener" target="_blank"
   title="Archived copy at the Internet Archive">Archived</a></span>
```

beside the publisher's own link. The whole path holds: `archive_sources.py` ->
`source_links` -> `project_archive_urls()` -> `/enrich` -> `wp_tit_signals` ->
`dashboard.js`. Note that the default `detail=notable` filter hides most rows, so
a row with a snapshot is easiest to find by employer.

**Still unverified:** nothing on this path. What remains is coverage, and
coverage is now a number rather than a hope.

---

## The discovery tripwire (built 2026-07-28, DORMANT)

`run_tripwire.py` + `analysis/tripwire/`. It asks a search-backed model what
happened, diffs the answer against what we hold, and emits the difference as a
WORK LIST. It exists because the owner found four Israeli rounds we had missed
by asking Gemini: an outside view does not share our feeds' blind spots, and no
amount of care inside the pipeline can find a story no feed carries.

| | |
|---|---|
| Dimensions | countries (rotating, prioritised by measured recall) + industries (all 18, once a month). NOT cities: you find a Tel Aviv round by asking Israel |
| Priority | straight off `analysis/recall/results/` — a country that held nothing gets 3 of every 4 slots; falls back to a stated guess if no measurement exists |
| Budget | `plan.TRIPWIRE_MONTHLY_USD = $1.00`. The query count is DERIVED from it: 8 runs x 4 countries + 18 industries = 50 queries/month |
| Enforcement | `spend.py`, not a second mechanism. The run reads the month against the product allowance and declines to spend rather than failing red |
| Output | `data/tripwire_worklist.json` (stable path) + `analysis/tripwire/results/tripwire-DATE.json` (dated trend), with per-country and per-industry miss counts |
| Proof | `python run_tripwire.py --offline` — whole path, no network, no key, no spend |

**The rule that makes it safe: a tripwire hit is a LEAD, never a record.** Every
model-asserted field carries a `claimed_` prefix and dies in the work list.
`collectors/tripwire_chase.py` takes the employer's NAME and nothing else,
searches Google News for the publisher's own article, and sends THAT through
`classify -> validate -> store` like any other candidate. A hallucinated company
finds no articles and stores nothing. A real company whose round the model
mis-sized still stores the right size, because the size comes from the article.

**ARMED 2026-07-30, and priced by measurement rather than by estimate.** Live
queries went out that day (run 30506967802): 17 search-backed queries against
`perplexity/sonar`, $0.0977 billed, **$0.0057 a query**, spread $0.0054-$0.0060,
so the $0.02 estimate is 3.5x conservative in the right direction. The Israel
query — the one a human can check by eye — cost $0.0059 and returned 8 leads.
`analysis/tripwire/plan.py` holds the figure and its source string;
`cost_projection.py` charges it against the allowance as **$0.29/month** for 50
queries. The estimate still SIZES the plan and the measurement REPORTS it: two
numbers doing two jobs, and the gap between them is the safety margin.

**The first WRITING run landed 2026-08-02** (run 30731489198, commit 02a8df3),
queued through `drain-writers` and never dispatched directly. 22 queries,
**$0.1248**, $0.0057 each, 108 usable leads against 25,152 stored signals, 15
already held, **93 missing**; $0.0012 per usable lead. `data/tripwire_worklist.json`,
`analysis/tripwire/results/tripwire-2026-08-02.json` and one `source_health` row
are on main, so the chase collector finally has something to read and the trend
has its first point. The price reproduced exactly across two runs three days
apart asking entirely different sets (39 queries, $0.2225), which is stronger
evidence than one larger sample.

**Still unmeasurable: cost per CONFIRMED miss.** That needs
`collectors/tripwire_chase.py` to store a row against a lead, and it has not
run. 93 leads are sitting in the work list waiting for it — that is the next
step, and it is a decision about spend, not a missing piece of code.

---

## The 2026-07-28 render lessons (numbers re-checked 2026-07-29)

Written the day every control on the dashboard was found inert in production.
The findings below are permanent properties of this host and this theme, so they
are worth reading before you touch the page. **The figures the section shipped
with are gone, because they were wrong within a day:** it said plugin v1.24.0,
44 records and 219 tests; live is **1.47.0**, the database holds **15,650**
current signals with **15,649** published, and **1,168 of 1,174** offline tests
pass. Do not treat anything here as a description of today's page. The current
page is described at the top of this file.

### Autoptimize aggregates inline scripts, and the exclude filter only matches paths

`dashboard.js` opened with `if (!root || typeof TIT === 'undefined') return;`
and `TIT` was undefined on the live page, so the file returned on its first
statement. No filter, no region tab, no quick view, no sort, no facet
population, ever. Nothing errored and the page looked completely normal.

Cause: **Autoptimize aggregates INLINE scripts, while
`autoptimize_filter_js_exclude` only matches assets by path.** Excluding
`plugin/assets` kept `dashboard.js` where it was and swept the inline object
`wp_localize_script` prints into a bundle that loaded *after* it. A path-based
exclude cannot name an inline object, so it separates a script from the data it
depends on while looking like it protected both.

Fixed at both ends: config also rides on `#tit-dashboard` as `data-` attributes,
and the exclude list names `var TIT` too. **If you add a localized script, do
both.** This is how the optimiser works, not a bug that was fixed once.

### The same exclude changed CSS source order, and the theme capped the page

Twenty Twenty-Five caps children of `.is-layout-constrained` at the global
content size. Our `.tit-wrap` max-width has the *same specificity*, so which one
wins comes down to source order, and source order changed the moment our CSS
stopped being inlined by Autoptimize and became a `<link>`. The dashboard went
1160px to 645px with no CSS change of its own. Now pinned to
`var(--wp--style--global--wide-size)` (1340px), which is what a full-width block
gets and what makes the sibling as wide as it is. **Changing what the optimiser
touches can move layout without touching a stylesheet.**

### A green deploy proves an upload, not a render

Both findings above shipped green. Check the deployed page for behaviour, not
just for the version string.

### Card rules keyed to one table's columns are a coincidence, not a component

`.tit-sources .tit-table` set `min-width:720px`, which beat the mobile
`min-width:0` and kept the sources table 720px wide inside a phone. Default
every cell to full width and let cells opt in.

### Do not cache-bust the live host in a loop

Appending `?cb=<random>` to every request bypasses Cloudflare and hits the
origin directly, and doing that dozens of times in a session is what shared
hosting throttles. Use it once to read the origin's truth, never to poll.

### A partial vocabulary fails silently and looks like sparse data

`tit_country_names()` held 52 of ~200 codes, so LV and NA printed as raw codes
inside a chart of country names. Region code lists were shortlists in the same
way: Namibia was missing from Africa, so that record counted under World only.
Both carry the world now. Any new fixed vocabulary needs the whole set on day
one, because the failure mode is a plausible-looking number, not an error.

### Where that section's four open items landed

1. **The OpenRouter key was raised.** It was ~$1.90 into a $5 lifetime cap and
   only the owner could lift it. Read-throughs now run in production and hit
   their own 60-per-run cap, which is spend the old ceiling could not have
   covered, so the raise is real. The exact headroom is not readable from here:
   `spend.py` needs the key. The $5-lifetime versus $10-monthly contradiction in
   Secrets is still unresolved.
2. **The cron fires. It is not reliably green.** Of the last 30 `collect.yml`
   runs, 4 are `schedule`: 2026-07-28 07:02Z and 18:36Z both succeeded,
   2026-07-29 07:05Z was cancelled, and 2026-07-29 18:27Z failed at the publish
   step with `PUBLISH FAILED: 8 open guardrail finding(s) across amount,
   vehicle_name` after collecting normally. So the thing to watch is now the
   conclusion of each run, not whether the schedule exists. The first firing
   landed ~1h after its 06:00Z slot, which is GitHub's queue rather than a bug.
3. **Top nav is done.** The site header carries "Talent Intelligence Tracker"
   beside "AI Layoff Tracker". It is still a `wp-block-navigation` block in the
   database, so it still cannot be changed from this repo: Appearance → Editor →
   Navigation.
4. **Read-through quality** was gated on the key and no longer is. Whether it
   still restates the headline on leadership records is an unmeasured question
   now, not a known-bad one.

### The page has moved on from this section

The at-a-glance tiles described above are gone: `.tit-glance` survives as a
period matrix table (`tit-matrix`, periods as columns) and there is no
`tit-tile` anywhere in the live markup. The `.tit-span` note the session added
does survive, now reading "Covering 28 Jun 2017 to 29 Jul 2026." Region tabs are
World / Americas / Europe / Middle East / Africa / Asia / Oceania, not the
USA / Canada / UK / India set the section describes.

### Deliberately NOT built, each justification re-checked 2026-07-29

Four things were left unbuilt because the data could not support them. None has
since been built, but **two of the four justifications have expired**, so those
two are now unbuilt for no stated reason. They are listed rather than deleted so
nobody rebuilds them blind or leaves them out forever by inheritance.

- **Years/quarters/months cascade.** Justified by "8 days of data".
  **EXPIRED.** `published_date` on current rows runs 2017-06-28 to 2026-07-29,
  and the page says so itself in the span note. Nine years of history is a
  cascade's use case, not the argument against it. Decide this one on merit.
- **Sources dropdown.** Justified by "32 distinct sources across 44 records",
  which was close to one source per record, so the control would have listed
  near-unique values. **EXPIRED.** There are now 146 distinct `source_name`
  values across 15,650 current rows, roughly 107 rows per source. Note the cost
  is more than a `<select>`: there is no `source_name` filter in
  `tit_build_where` and `/facets` returns no source list, so this is API work.
- **Minimum-headcount filter.** Justified by "`headcount` on 1 of 44 records".
  **STILL HOLDS, and more strongly than before.** `headcount` is non-null on 8
  of 15,650 current rows, 0.05% against the original 2.3%. `min_headcount`
  already exists in the API as `headcount >= %d`; exposing it in the UI would
  cut the page to 8 rows. What shipped instead is the inverse control, an "Only
  show updates that state a headcount" checkbox, and **that checkbox is keyed on
  `signal_direction IN ('hiring', 'displacement')`, not on the `headcount`
  column at all.** Its count (52 at the API, 50 on the cached page) is a count
  of hiring and displacement rows. Do not read it as headcount coverage.
- **Chart embed.** Justified by "needs an embed route this plugin lacks".
  **STILL HOLDS.** The registered routes are `/add`, `/aggregate`, `/alert`,
  `/bulk`, `/correct`, `/enrich`, `/facets`, `/health`, `/query`, `/retract` and
  `/source-health`. There is still no embed route.

---

## Current state (2026-07-27, late)

**Live:** plugin **v1.13.0**, 13 records, **209 tests** green.

Three page templates, all rendering:
`/talent-intelligence-tracker/`, `.../sources/`, `.../company/{slug}/`.

**The page:**
- Hero on the off-white ground: title and live pill on one line, then four
  at-a-glance cells (today / this week / this month / year), then one line of
  fine print carrying the totals. A period with nothing in it still prints and
  says so.
- **No stat tiles on the dashboard.** They repeated the numbers already in the
  hero's fine print. The sources page and company profiles keep theirs, where
  nothing repeats them.
- Region strip using the sibling's `.alt-tab` pill pattern, a hue per region.
  Regions with nothing in them are dropped; World always survives.
- Three chart cards in one row, plain HTML and CSS, no chart library.
- Eight filters in one panel, then the table.
- **Below 860px the table becomes cards**, each cell labelled from `data-label`.
  Below 700px the wrap goes full bleed to cancel the theme's two nested padded
  containers, which otherwise left it 219px wide on a 375px screen.
- Whole page is capped at 1160px; the theme's container runs to ~1500px.

**Design tokens are the sibling's**, read out of its live `layoffs.css` rather
than approximated, so the two products are one family: blue `#2a78d6`,
secondary `#D55E00`, ink `#16181d`, border `#e2e3e8`, surface `#f7f8fa`,
ground `#fafaf8`, system-ui type. One divergence: the sibling's `--alt-muted`
(`#868a93`) is ~3.4:1 on white and fails AA, so it is decorative-only here and
readable text uses its `--alt-ink-2` (`#4a4d55`, 8.6:1).

**Sources, after the audit:** 160 listed, **4 running**. The imported catalogue
was cut from 383 rows to 111 by one rule — a row survives only if it carries an
RSS feed, an API, or is an official filing system. 272 rows were names with
nothing to connect to. Pinned by `tests/test_sources_page.py`.

**What has actually produced a stored record:**

| collector | stored |
|---|---|
| `sec_edgar` (8-K Item 5.02) | 6 |
| `google_news` | 4 |
| `sec_form_d` | 3 |
| `gdelt` | **0** |

GDELT throttles erratically (~50% success even at 12s spacing) and has never
produced a record. It is the next thing to either fix or retire.

**Google News is multilingual (v1.12.0).** 25 national editions, 7 languages,
three rotating per run plus a fixed US anchor.

> **The trap, if you touch this:** rotating `hl`/`gl`/`ceid` alone does nothing.
> Measured 2026-07-27, the same English phrases returned US:en 23 items, DE:de
> **2**, BR:pt **0** — and German phrasing returned **20** from that same German
> edition. Each edition must ask in its own language (`GOOGLE_NEWS_VOCAB` in
> `source_registry.py`), and `prefilter.py` needs the matching non-English terms
> or every candidate is dropped for free before the model ever sees it. A locale
> without a phrase set is a silent zero dressed up as coverage;
> `tests/test_locale_rotation.py` refuses to let one exist.

Going multilingual took a run from ~25 candidates to ~215, so
`DEFAULT_CANDIDATE_CAP = 40` lives in `run_collect.py`. The cap is a **fair
share** (one item per query in turn), not a head slice: the sibling's flat
`MAX_ITEMS` meant a broad sweep filled the cap and the targeted queries never
fired.

**Still not done:**
- ~~Collection is DORMANT~~ **ARMED 2026-07-27**, 06:00 and 18:00 UTC, after six
  live dry runs. To disarm, comment the two schedule lines out again; nothing
  else changes. Spend is capped independently (`spend.py` exits 1 at 90% of the
  monthly allowance, `DEFAULT_CANDIDATE_CAP` bounds each run at 40 candidates).
- **Filters change the table but not the charts or the hero figures.** The
  stated goal is "every number, chart and row below updates to match"; the
  charts are server-rendered from the unfiltered set and do not re-fetch. This
  is the largest remaining gap in the UI.
- No date-range control, no sort, no quick views
- Model switch (Gemini Flash-Lite gate + Haiku read-through) designed, not applied
- 13 records is thin enough that any layout looks sparse. "Europe 1" is a real
  tab with one row behind it. The template holds up; it needs volume.

---

## The one thing that took six hours to learn

**Every record needs a URL that is a receipt for the claim, and a homepage is
not one.** That is the whole difficulty of this product. Two live records once
linked to `crn.com` and `ft.com` front pages; both were retracted, and
`validate.py` now rejects a URL whose path is empty.

**Correction, and read this before you touch `google_news.py`.** An earlier
version of this document said Google News article URLs were unrecoverable and
that the encoded token had been tested and did not contain them. **That was
wrong.** Google exposes its own resolution endpoint: the article page carries a
signature (`data-n-a-sg`) and a timestamp (`data-n-a-ts`), and posting those to
`news.google.com/_/DotsSplashUi/data/batchexecute` returns the publisher URL.
`resolve_source_url()` does this and it works.

Two ways that hunt goes wrong, both survived here:
- Decoding the base64 token and finding no URL proves only that it is not *in*
  the token. It does not prove Google will not resolve it for you.
- The URL comes back inside an **escaped** JSON string, so the natural
  `"(https?://[^"]+)"` stops at the backslash and matches nothing — which reads
  exactly like "not in the response". The live regex allows for the escaping and
  is pinned by `tests/test_google_news_resolution.py`.

Resolution is best-effort. On failure the item keeps the outlet homepage from
the RSS `<source>` element, and `validate.py` rejects it as a bare domain rather
than crediting the aggregator.

**GDELT** returns real article URLs but its throttling is erratic and its yield
collapsed to zero on a live publishing run. It has still produced no record.

**SEC EDGAR is the source that works.** 8-K Item 5.02 filings are legally
required within four business days, always have a real `sec.gov` document URL,
are primary sources (so records earn `verified`), and SEC allows 10 req/s.
`collectors/sec_edgar.py`.

---

## What the first REAL runs found (the dry runs could not)

**The commit-back raced and lost 28 records.** A run checks out main, collects
for several minutes, then pushes. A plugin deploy landed in that window, the
push was rejected as non-fast-forward, and the commit existed only on the
runner: collection happened, money was spent, nothing reached the repo. Six dry
runs could never have found this, because a dry run writes nothing. The step now
resets to the current main, puts our database back and retries five times,
failing loudly if it still cannot push. It hit the retry path on its very first
real run ("Pushed on attempt 2").

**GDELT was retired and un-retired the same day.** It had produced zero records
in its whole life, so it was retired on the "coverage is earned" rule. That was
the wrong attribution: the cause was the six pipeline bugs below, not GDELT.
Its first run with those fixed stored three, including a Namibian recruitment
drive and a V&A strike ballot that no Google News edition we query carries.
**A source that yields nothing is either a dead source or a broken pipeline, and
from outside the two look identical. Retire nothing until the pipeline is proven
on a source that does work.**

**A funding floor is not needed yet.** The worry was that admitting news funding
would fill the page with micro-rounds. Every raise actually stored is $1.45M or
more; the sub-$1M rounds were already being dropped further down the pipeline.
Revisit only if a real run stores one.

---

## What six dry runs found

Each of these was invisible until a real run was read line by line. Every one
looked like a quiet news day from the outside.

| # | Bug | How it showed up |
|---|---|---|
| 1 | The free filter killed **every funding story** | 78 of 96 filtered candidates were raises. A funding headline has no employment word in it, so a pillar named in the page's own headline had never produced a news record |
| 2 | "No geography" **discarded paid candidates** | 6 of 12 classified records thrown away after the model had been paid, all real leadership changes. Geography is how we segment; it is not what makes a record true |
| 3 | The prompt was **too timid to record a country** | One read-through said "in Egypt" while the country field was empty. "Named IN THE TEXT" was read so literally that datelines and nationalities did not count |
| 4 | **OpenRouter 429s counted as rejections** | 5 candidates lost in one run, OpenAI tripling its Dublin headcount among them. A busy provider read as the model declining the story |
| 5 | The country vocabulary knew **23 countries** while we queried 25 editions | Philippines and Egypt both normalised to None. The model was right and the vocabulary threw the answer away |
| 6 | The **publisher never reached the classifier** | "USTA SC names new CEO" places nowhere alone; from the Post and Courier it is South Carolina. `source_name` sat in the item, unused |

Measured across the six runs: **4/12 stored → 11/14 stored, 2/11 placed → 6/11
placed, 0 deferred.** The remaining unplaced records are funding wire stories
where the outlet genuinely implies no country, and those now say "Location not
stated" rather than being discarded.

---

## Guards that exist, and the live incident behind each

Do not weaken these without understanding what they caught.

| Guard | What it caught |
|---|---|
| Bare-domain source rejected | Two live records linking to `crn.com` / `ft.com` homepages |
| Job adverts rejected (`/jobs/`, `/careers/`, job-board hosts) | Stored "Claims Strategy Manager - Remote at Allstate" |
| Civil-service exam notices filtered | Stored UPPSC PCS and Indian Navy SSC recruitment notices |
| Figures must appear in source text | A model-invented headcount is the fatal failure mode |
| Confidence capped by source | News can never be promoted to `verified` |
| Aggregators never stored as source | Google News redirect as a citation |
| `"expansion"` removed from vocabulary | MLB, World of Warcraft, Medicaid, cattle herds |
| Retraction survives re-collection (`dedupe.exact_duplicate` ignores `is_current`) | A retracted homepage-sourced record came back; checking only current rows also crashed the run with an IntegrityError, because the unique index spans all revisions |
| Non-English prefilter terms | Without them the multilingual queries fetch correctly and every candidate is dropped for free — zero records, looking like it works |
| Catalogue rows must be connectable | 272 spreadsheet names rendered as "researched" read as coverage we do not have |

---

## Gotchas that cost real time

**0. Grepping the page for `dashboard.css` finds nothing, and the CSS is still
loading.** This site runs Autoptimize. It rewrites our enqueue to
`wp-content/cache/autoptimize/css/autoptimize_single_<hash>.css`, carrying our
version string through as `?ver=`. So `grep dashboard.css` on the served HTML
returns zero while every rule is present and applying. To check whether the
stylesheet is really live, grep for `?ver=<TIT_VERSION>` instead, then curl that
file and grep it for a selector you shipped.

The real hazard underneath: Autoptimize keys its rewritten copy on the version
string we hand it. `TIT_VERSION` alone was not enough, because an FTP deploy can
ship a CSS-only fix without the constant moving, and visitors then keep the old
rewritten copy. Assets are versioned `TIT_VERSION . '.' . filemtime()` for that
reason (`tit_asset_version()`), which is also what the sibling does. Pinned by
`tests/test_plugin_separation.py`.


1. **OpenRouter + `require_parameters` + `response_format` excludes all Claude
   endpoints** — 404 "No endpoints found". Skip both for `anthropic/*`.
2. **OpenRouter routes across providers; some ignore `response_format`** and
   return empty content. `provider: {require_parameters: true}` pins routing.
3. **Bare `pytest` does not put the repo root on `sys.path`** — `pytest.ini` has
   `pythonpath = .`. `python -m pytest` masks this.
4. **A shell ternary in a plain YAML scalar** (`? 1 : 0`) reads as a mapping key
   and GitHub rejects the whole workflow with no logs. Use block scalars.
5. **`2>/dev/null` inside an lftp script** is parsed as a path, not a redirect.
6. **`workflow_dispatch` inputs come from the default branch** — a new input
   needs a push before dispatch works, and a failed string-replace silently
   leaves it out (this happened; verify with grep).
7. **The parent WP theme washes out our text** — colours need enough
   specificity to win, or stat tiles render near-invisible grey.
8. **FTP account is chrooted to the WordPress root.** Path is
   `/wp-content/plugins/talent-intelligence-tracker`, no `public_html` prefix.
9. **ModSecurity blocks curl's default UA and a browser UA alike.** Use
   `-A "TalentIntel/1.0 (+https://asktherecruiter.com)"` or the host returns a
   "Not Acceptable!" HTML page where you expected JSON.
10. **Easy Table of Contents injects itself into the middle of the hero.** Any
    post with headings gets one. Suppressed on our routes only, in `page.php`
    plus a CSS fallback; ordinary blog posts keep theirs.
11. **Our own routed pages have no theme container.** `sources.php` and
    `company.php` call `get_header()` and render straight into the body, so
    they ran edge to edge with no gutter until `.tit-sources` / `.tit-company`
    got their own 1160px container. The shortcode page must be excluded from
    that or it double-pads.
12. **Block themes set `margin-inline:auto` on every direct child of
    `.entry-content`,** which beats a single-class selector — the phone
    full-bleed rule silently moved nothing until the selector out-specified it.
    And `max-width:100%` resolves against the *padded* container, so it pinned
    the width back even once the negative margins applied.
13. **`pytest -q | tail -2 && git commit` ships a red suite.** `tail` exits 0
    whatever pytest did, so the `&&` chain continues and CI catches it a minute
    later. Run pytest on its own line and read the exit code.
14. **Tabular figures pad a narrow `1` to a full advance width.** Right in a
    stacked column, wrong for a single inline number: `13` rendered as `1 3` on
    every tile. Use proportional numerals for standalone figures.

---

## Secrets (all set, in GitHub repo secrets)

`OPENROUTER_API_KEY` — the key carries its own hard cap set in the OpenRouter
dashboard, which is the real guarantee. **This was recorded here as a $5
lifetime cap while `spend.py` enforces a $10 monthly allowance; the two
disagree and only the owner can say which is current.** If the key cap is
genuinely $5 lifetime it binds first and `MONTHLY_ALLOWANCE_USD` never fires.
Check the dashboard before sizing anything.
`WP_API_KEY` (must match the key set in WP admin → Talent Intel),
`WP_SITE_URL` (must end `/blog`), `FTP_HOST`, `FTP_USERNAME`, `FTP_PASSWORD`,
`FTP_PORT`, `WP_PLUGIN_REMOTE_DIR`.

**Railway:** collection of record runs on Actions because the SQLite DB must be
committed back to the repo. A Railway service exists and was seen running
collect on 2026-11-16; it is the owner's to keep or change, never a session's
(see CLAUDE.md).

---

## Cost, measured not estimated

**The ceiling is enforced in code, not hoped for.** `spend.py` runs as the first
step of every collect job and exits 1 at `STOP_AT_FRACTION` (0.9) of
`MONTHLY_ALLOWANCE_USD` (10.0). The OpenRouter key also has its own hard cap,
which is what makes it a guarantee rather than a policy.

- Gate call: 141 tokens in / 35 out (measured)
- `deepseek/deepseek-chat` (current): ~$1.15/month at 660 items/day
- `google/gemini-2.5-flash-lite`: 90% agreement with incumbent, ~$0.56/month
- `anthropic/claude-haiku-4.5` matches Sonnet 5 on read-through quality at half price
- Spent to date: **~$1.86**, last measured 2026-07-27, mostly on the model A/B

`spend.py` needs `OPENROUTER_API_KEY` to report; without it, it says so and
exits rather than guessing. Model A/B is reproducible: `ab_models.py`, workflow
`ab-models.yml`.

**Sizing anything new:** cost scales with candidates reaching the model, not
with source count. Candidates are gated by `prefilter.passes()` (free), then
already-seen URLs are skipped (free), then `DEFAULT_CANDIDATE_CAP` caps what is
left. 40 per run, twice a day, is ~2,400 classifications a month.

---

## Next steps, in order

Done: the page overhaul, the spend ceiling in code, Form D, company profiles,
multilingual Google News, the source audit, the six pipeline bugs, and arming
collection. What is actually left:

1. **Watch the first three armed runs** (06:00 and 18:00 UTC from 2026-07-28).
   Read them the way the dry runs were read. Check specifically: how many are
   deferred rather than rejected, whether spend tracks the projection, and
   whether `source_health` goes degraded on any of them. The dry runs never
   exercised dedup or the commit-back, because nothing was written.
2. ~~Make the filters drive the charts and the hero figures~~ **Done
   2026-07-28**, including the at-a-glance tiles, which were the last part of
   the hero still contradicting its own filters. See the 2026-07-28 section.
3. **Fix or retire GDELT.** Still zero records. Retiring it is a legitimate
   outcome, and the sources page must then say 3 running, not 4.
4. **A funding floor, or a decision not to have one.** The news path now admits
   raises of any size, so a pre-seed of a few hundred thousand lands beside a
   $130M Series B. `sec_form_d` uses MIN_RAISED = $1M. Watch a few real runs
   before choosing a number; it is easier to judge with rows on the page.
5. **Date range, sort, quick views** on the table.
6. **Model switch — measured 2026-07-28, NOT applied, and the reason matters.**

   | model | agrees on signal | agrees on pillar | $/item | $/month @660/day |
   |---|---|---|---|---|
   | `deepseek/deepseek-chat` (incumbent) | 100% | 100% | 0.000064 | $1.27 |
   | `google/gemini-2.5-flash-lite` | 72% | 100% | **0.000033** | **$0.65** |
   | `openai/gpt-oss-120b` | 75% | 100% | 0.000048 | $0.96 |
   | `meta-llama/llama-3.3-70b` | 79% | 100% | 0.000363 | $7.19 |
   | `openai/gpt-5-nano` | n/a | n/a | — | 40 errors, unusable |

   **Read the disagreements before reading the percentages.** Every one went the
   same way: the incumbent said reject, the challengers said SIGNAL, and the
   headlines were *"Enigma Raises $71M in Seed Funding"*, *"Peace Coffee PBC
   raised $1.9M"*, *"Holobiome raised $10M"*. Gemini is not disagreeing with the
   incumbent, it is **correcting** it. The sibling's "reject below 90%
   agreement" rule would throw out the better model, because that rule assumes
   the incumbent is the reference truth and here it is not.

   So the case for gemini-2.5-flash-lite is strong: half the cost, and it reads
   funding correctly on the short gate prompt where deepseek needs the long
   production one with worked examples.

   **Why it is still not applied.** The read-through is this product's
   differentiator and this A/B only tested the gate. `ab_models.py
   --readthrough` exists to test it and was not run, because the key had $1.90
   left and burning it on benchmarking would stop collection. Run that first,
   then switch. Switching halves ongoing spend, so it is worth doing early once
   the key limit is raised.

   **Status 2026-07-30: the GATE half is applied.** `classify.GATE_MODEL`
   defaults to `google/gemini-2.5-flash-lite` (overridable via
   `TIT_GATE_MODEL`), citing this A/B in its comment. The read-through stays
   on `deepseek/deepseek-chat`, gated behind the quality A/B above — that
   half of this item is what remains open.
7. **More languages for Google News.** Adding a language is what adds countries:
   a phrase set in `GOOGLE_NEWS_VOCAB`, the matching terms in
   `prefilter._EMPLOYMENT_TERMS_INTL`, then its locales in
   `GOOGLE_NEWS_LOCALES`. Never add a locale without the phrase set.
8. **Reconcile the spend cap contradiction** (see Secrets): $5 lifetime on the
   key versus $10 monthly in `spend.py`. Now that collection actually runs,
   this stops being theoretical.

---

## Rules that are not negotiable

- No source URL, no record. A homepage is not a source.
- The model never invents a number: figures must appear verbatim in `raw_text`.
- Confidence is earned by the source and never promoted.
- Never overwrite a record — append a revision (`store.revise`).
- Layoffs are NOT collected here; read the sibling's public API.
- Coverage is earned: a market in the registry is not a covered market.
- Never publish fabricated records to the live site, for any reason.

## 2026-08-04: main is GREEN, and the world got wider

`tests/test_audit_publishers.py` had reddened `main` for six commits. It was never
a broken test. It named 13 publishers that each cost a gold-set event and for which
the catalogue held neither a feed nor a written reason. All 13 are now closed
honestly, test byte-identical, nothing skipped or xfailed, full suite 0 failed /
3193 passed.

**Wired, 8 publishers / 10 feeds**, item counts observed at probe time:
aviacionline.com (Argentina), bursa.ro (Romania, two feeds, one carries the ESPI
current reports the gold miss came through), ecosistemastartup.com, liputan6.com
(Indonesia, two feeds, declared only in the homepage head on a separate host),
miningweekly.com (South Africa), parkiet.com (Poland), startupslatam.com,
youngster.id (Indonesia).

**Refused with evidence, 5.** Each note carries the paths probed and the status
codes seen, so the next session does not repeat the work. Note the one that is a
DIFFERENT KIND of answer: renewable-carbon.eu returned 500 "Error establishing a
database connection" on every path INCLUDING the homepage. That is an outage
verdict, not a no-feed verdict, and the note says to recheck. commersant.ge and
sharesansar.com are marked NEEDS HTML PARSING (no feed exists, content does).
ctee.com.tw blocks a named AI-crawler roster. muscatdaily.com is WordPress with
feeds switched off.

**Security batch 1.68.1 is LIVE**, deployed after this went green so one clean
state shipped rather than a half one. Verified: live page reports ver=1.68.1 and
all eight new publishers render on the sources page.

**Still the top job, unchanged:** the published money total is inflated. The
landmark fix restores rounds lost to word-shaped dollars, but confirm it also
covers classification (a raise vs an investor fund close vs assets under
management vs an IPO) and the 43x lira mis-scale before trusting the headline.

## 2026-08-04: do NOT quote $493.3bn, and the badge that certifies itself

**Two funding totals were circulated in session that nobody could reproduce.**
A quarantine-drain agent reported the published total moving $214.9bn to a
projected $493.3bn after 8 wrong-class rows were retracted and 7 real rounds
released. A later agent tried to stamp those into the benchmark and could not
get either number out of the live API under ANY parameter combination. What the
API actually returns: **$457.1B** bare, $457.0B with `since=2025-01-01`, and
$442.9B on the 2026-YTD tile.

The retraction work itself is sound and independently evidenced, row by row.
What was never verified is the arithmetic quoted around it. So: **do not quote
$214.9bn or $493.3bn.** Before publishing any funding total, stamp the exact
query the publish run uses and read it from the live endpoint. The benchmark now
carries the measured $457.1B with its query recorded, plus an explicit UNKNOWN
block, which is the right shape.

This is worth remembering as a pattern rather than a one-off: the number was
produced by an agent, relayed by a second, and would have been published by a
third. Nobody lied. It simply never touched the live endpoint on the way through.
An agent's reported total is a claim, not a measurement.

**A badge that cannot fail.** `scratchpad/bm-live.html` on the talent side shows
an "auto-refresh OK" badge and carries `data-bench-*` hooks, but the file
contains NO JavaScript at all. Every number in it was hand-typed while the badge
asserted freshness. Same species as the archiver that never once completed, the
alert key the endpoint could never accept, and the review queue nobody drained:
a mechanism that reports health while doing nothing. Either wire the refresh the
badge claims, or delete the badge. Do not leave it self-certifying.

**Also fixed in that file, in case the reasoning is needed again:** the tech cell
divided a US-filtered numerator by global denominators and scored 73 and 53
percent. On one basis it is 131 and 94 percent by jobs. A second cell had the
same defect against a WARN-only floor, and behind it a third bug: the file used
`source=` where the API expects `sources=`, so the filter silently did nothing
and returned unfiltered data. A parameter that is ignored rather than rejected
is its own hazard, and worth checking elsewhere.

## Final state 2026-08-04: live 1.71.1, CI green

Verified against the live site and live API, not inferred from green runs.

**Shipped:** security hardening (JSON-LD XSS, SSRF class, hash-pinned deps);
13 publishers wired or refused with evidence; the funding quarantine drained,
8 wrong-class rows retracted and 7 real rounds released; the star made
self-explanatory with a confirmation that says it is saved in this browser only;
nine chart titles renamed to name their unit; the World tab badge reconciled;
Israel and Singapore registries added DORMANT; and the published-figure invariant.

**Registries, so nobody re-litigates them.** Israel: `data.gov.il` `ica-changes`,
CC-BY, four act codes that are the Israeli SH01 analogue, 343 rows / 311 companies
in a 14-day dry run. Its honest limit is on the sources page: the file carries no
amount, so a row means capital was raised, never how much. Singapore: ACRA,
incorporations only, monthly latency, open licence. **Canada is REFUSED with
evidence** and should not be re-opened without new facts: 642,984 active rows, no
industry column, no directors, no share data, no event stream, and the
per-corporation API is lookup-by-id only, so harvesting events means polling
642,984 ids. Federal CBCA only; the provinces are separate systems.

**Both are DORMANT.** Neither has a cron. All seven daily slots are taken; Israel
wants a weekly slot, Singapore a monthly one. That is a deliberate ship-dormant,
not an oversight.

**Do not quote $493.3bn or $214.9bn.** Still true, still unreproduced. The live
API returns $457.1B. Stamp the query the publish run uses and read it from the
endpoint before publishing any funding total. An agent's reported total is a
claim, not a measurement, and that number passed through three agents unverified.

**The verifier's own false positives are the lesson.** The new invariant flagged
two things that were NOT defects: the ribbon's 103 against an API 104 (the ribbon
counts notable rows; `?detail=notable` answers 103 exactly), and a news card
quoting a source's own words. Both were fixed IN THE CHECKER, not the page,
because a false positive is a wrong check: it trains the reader to dismiss the
alert. One was caused by a figure stamped with an EMPTY query, and the module's
own warning about that mistake sits two lines below the figure that made it.

**THE PATTERN, the most useful thing to carry forward.** About ten defects across
both trackers today were one species: a mechanism that reports health while doing
nothing. Here specifically: a benchmark badge reading "auto-refresh OK" in a file
containing no JavaScript at all; a test fixture answering 200 where ACRA answers
201, so 42 tests passed against a collector that dies on first real use; an
import-promise check walking the whole AST so it saw the very imports deferred
because of the promise it enforces, its allowlist quietly become an appeasement
list; and `host-watch` red 7 times in 57 runs with the host UP and answering in
under a second every time.

So the question to ask is not "what is broken" but **"what would never tell us if
it broke."** Run the thing live rather than trusting a fixture: the ACRA 201 was
found by calling the real endpoint, and no amount of green suite would have shown
it.

**Still open:** the money classification sweep over ALREADY-PUBLISHED rows (the
quarantine drain covered only rows above the ~$6.5bn outlier ceiling, and the four
error classes are not size-dependent, so the same mistakes almost certainly sit
below that line in volume). Owner-only: the ChangXin IPO retract, which needs a
credentialed `retract.py` and must NOT be done as a local-only retraction, since
that removes it from our copy while leaving it live and kills every surface that
would otherwise nag.

### 2026-11-29: deferral restated (DK)
Owner chose to keep pre-2026 paid history deferred and review it on 2027-01-15 (`spend.DEFERRAL_RESTATED_REVIEW`). Reason: the catch-up pot is $0.89/month and no measurement ties history spend to coverage. To opt in, see "How to opt back into historical backfill" above.
