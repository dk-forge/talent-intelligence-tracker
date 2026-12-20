# Talent Intelligence Tracker: orientation

> **RULES CHANGED 18 Dec 2026 11:16 Amsterdam (Dk).** Only the five rules in [dk-forge/todo ASKTHERECRUITER.md](https://github.com/dk-forge/todo/blob/main/ASKTHERECRUITER.md) apply: 1) close before you open (every PR links its card with "Refs #N", the card closes only after the fix is live in production with proof, 2 closed per card opened); 2) merge needs green CI and the other agent's review, never your own PR; 3) production needs a ready rollback and a check after; 4) ask Dk first only for production data deletes, money, database plan changes, restarting the job import; 5) never close the lawyer cards ("Legal after revenue"). Any older rule, rule number, priority order or open-PR cap in this file (including the 25-open-PR cap) is superseded.

> **INDEPENDENT REVIEW IS PROVIDER-NEUTRAL (Dk 20 Dec 2026).** A genuinely independent Codex, ChatGPT or Claude reviewer satisfies the review rule; Claude is never mandatory, and nobody reviews or merges their own work. The reviewer approves the exact head by commenting `<!-- independent-review:v1 sha=<head> verdict=approved reviewer=<provider>[:<session>] -->` (the legacy `claude-review:v1` stamp still counts). `independent-review.yml` turns that into the commit status `independent-review`, which the merge train reads with every other check; a new push voids it. Limit: every agent comments through one GitHub account, so `reviewer=` is self-declared; the author comes from the PR body and branch prefix, and the gate catches mistakes and same-provider self-review, not a session that lies. All CI, security and rollback gates still apply. The merge train lists `independent-review` under `required_statuses`: a head without that status is not started, never merged. The gate runs on `pull_request` from the PR branch's own copy of the workflow file, so a PR that edits the gate is judged by its own edit; review gate-file changes by hand. Detail and tests: `independent_review.py`, `tests/test_independent_review.py`.

**Shared rules** (one page: priority order, proof, merge, who asks Dk) live once in [dk-forge/todo docs/UNIVERSAL_STANDARD.md](https://github.com/dk-forge/todo/blob/main/docs/UNIVERSAL_STANDARD.md). Lessons: dk-forge/todo `docs/LEARNINGS.md`. Short form: **1 production errors, 2 user feedback (trackers deploy live), 3 GitHub at zero, 4 tech debt, 5 roadmap; never start a lower line while a higher one has work.** Host is ChemiCloud, never say Bluehost for current hosting (`tests/test_no_bluehost_outside_history.py`). A Codex security finding blocks the merge.

Hiring-side talent market signals, sourced to primary documents, by city / region / country. Sibling of the AI Layoff Tracker: cross-linked, shared host, no shared code or database.
Live https://asktherecruiter.com/blog/talent-intelligence-tracker/ · repo is PUBLIC (keeps Actions free): never make it private, never commit a secret.

**Full text of every rule below, with the incident that earned it: [docs/CLAUDE-DETAIL.md](docs/CLAUDE-DETAIL.md)** (moved verbatim 2026-11-29). Read the matching section before changing that area.

## Start here, every session
```bash
python3 ops_status.py     # the data
python3 ci_status.py      # the runs behind the data
```
`ops_status.py` is read-only, no deps, no keys: stored data, stale or degraded collectors, the honest coverage claim. `ci_status.py` needs `gh`, a credential and a network, so it is separate; it reads Actions for BOTH trackers (red on main, failures in 24h, runs `cancelled` with zero jobs = eviction). Exit 2 = a human is needed. `ci_status.py` exit 3 = could not check, which is never an all-clear. Security alerts: `data/security_alerts.json` (absent or over 2 days old is UNKNOWN, never zero). Recovery: [docs/RECOVERY.md](docs/RECOVERY.md).

## Alerting and mail (detail: CLAUDE-DETAIL "Red CI EMAILS the owner" onward)
- Red CI emails the owner (`ci-alert.yml` / `ci_alert.py`), deduped by CAUSE not run, RECOVERED once. Do not "fix" the quiet on a repeat. An evicted run is never alerted; a self-timeout (check-run annotation "exceeded the maximum execution time") is.
- Operational mail goes through Resend (`opsmail.py`), never `/alert` (which wears the subscriber identity). One From `Talent Intelligence Tracker Ops <ops@asktherecruiter.com>`, one prefix `[Talent Intelligence Tracker] ` stamped only by the transport; `OPS_MAIL_FROM` has one reader. Reader mail never gains the prefix. `tests/test_ops_sender.py` enforces.
- Ledger `data/alert_state.json`; THE CLAIM IS COMMITTED BEFORE THE SEND. Never write it after; the drain calls `ci_alert.deliver`, never `post_alert`.
- A live-data failure (`published_figures` check) is deduped by INCIDENT (`<workflow>:live.data`), not branch; a PR failure on a non-main branch is ROUTED to `ci_status.py`, never main, live-data, scheduled or RECOVERED.
- Undeliverable alert = HELD in `data/alert_outbox.json`; `host-watch.yml` drains it every 15 min (not gated on the host answering) and opens ONE issue per sustained outage. A delivery failure is NOT a red run; never restore `exit 1` on a failed POST. A down host must not redden `host-watch`.
- `self-heal.yml` proposes a DRAFT for a new code-shaped red on main and auto-merges only when guard passed, reviewer verdict is exactly `SELF-HEAL-REVIEW-VERDICT: LOOKS SOUND`, diff is source/test-only and no new test failure appears. Never add FORBIDDEN paths (`data/`, `spend.py`, `budget.py`, `guardrails.py`, locks, HANDOVER, itself). Kill switches `SELF_HEAL_AUTOMERGE_DISABLED`, `SELF_HEAL_DISABLED`.

## 60-second model (detail: CLAUDE-DETAIL "The 60-second model")
`collectors/` (one file per source, returns raw dicts, NEVER writes) -> `pipeline/` (classify, validate, dedupe, store) -> `data/talent_intel.db` + `data/talent_intel_cache.db`, both committed (the repo IS the memory). `source_registry.py` holds markets and tiers; `analysis/` measures (recall) and finds gaps (tripwire, dormant). Actions cron collects daily (`collect.yml` 22:00 UTC, `collect-press.yml` 23:00), commits the DB back, POSTs to the keyed WP endpoint. `data/ingest-schedule.json` is generated: change the cron and run `python3 generate_ingest_schedule.py` in the SAME commit. `ops_status.py` is the authority on cadence. Railway service `talent-intelligence-tracker` exists and is the owner's: never delete, stop or reconfigure it.

## Deploy
- **Auto-deploy (Dk 20 Dec 2026):** the merge train merges green, independently reviewed PRs; `plugin-deploy-reconcile.yml` (every 30 min) redeploys the plugin when main's version differs from the live page and main's tests are green, never on an unreadable page, at most 2 deploys per commit, then a `needs-human` issue. Rollback: revert the commit and it redeploys.
- **The plugin deploy is NOT armed.** After any change under `wordpress-plugin/`: `gh workflow run deploy-plugin.yml -R dk-forge/talent-intelligence-tracker --ref main -f dry_run=false`, then verify the page. **A subagent must NOT run that command**: it reports "pushed SHA <sha>, not deployed" and the session deploys.
- Every plugin version bump needs its update-log line: `python3 generate_update_log.py --pending "what changed"` in the same commit (`tests/test_update_log.py`; needs `git fetch --unshallow`). `/methodology/` prose carries no figures; keep it that way.
- Rendered contrast is checked by a real browser (`contrast_audit.py`, `contrast-audit.yml`); it is red between a CSS merge and the deploy and that is correct. Never fix contrast by moving a token: raise the plugin's own selector to the site rule's scope plus `.tit-wrap`.

## Backup and database size (detail: CLAUDE-DETAIL "THE REPOSITORY IS THE BACKUP" to "Collection of record")
- The repo is the backup; `backup_check.py` (weekly) opens the committed blob. A shrinking table is a FAIL with zero tolerance; a baseline run is UNKNOWN.
- The DB is TWO files (GitHub's 100 MiB per-file limit). Everything must carry the PAIR: workflows stage and `cp` both, `merge_db` refuses a missing half. Both stay in git (git push is the compare-and-swap); no LFS, no release assets, no VACUUM. Never move rows between tables you did not prove share a shape, and never let `INSERT OR IGNORE` decide. The next ceiling needs a dated frozen shard (`data/archive/signals-<period>.db`), not another split.
- Collection of record runs on Actions (the DB must be committed back).

## Rules that are not negotiable (one line each; incident text in CLAUDE-DETAIL "Rules that are not negotiable")
- Standing merge authority (2026-09-09): merge and deploy without asking. NEVER merge red, never merge what you cannot establish is correct, never widen a threshold to pass a check; prove a guard by mutation. Arming a dormant source or flag, paid model calls outside an approved budget, and adjudicating data questions stay the owner's.
- No source URL, no record (`validate.py`). The model never invents a number: a figure must appear verbatim in `raw_text` or the record is discarded. Confidence is capped by the source; never silently promote `reported`/`rumored`.
- Aggregators and models are discovery pointers, never stored sources; tripwire fields are `claimed_*` and die in the work list.
- Never write a row directly: raw dict with `raw_text` -> classify -> validate -> store. Never overwrite a record: `store.revise()` appends a revision.
- Never restore the DB by copying a file over it; reset to `origin/main` and MERGE with `merge_db.py` (`correct-form-d.yml` is the one exception).
- Never dispatch a DB writer directly. Queue it: `gh workflow run drain-writers.yml -f enqueue=<workflow> -f inputs_json='{...}' -f reason='why'`. Dispatching past a pending run evicts it silently. Count ticket STATES not list length; only pass inputs a workflow declares; never guess a lost run's inputs (`correct-*` default `dry_run=true`); resolve with `-f resolve=<run_id>`.
- A dead source link is never fixed by editing the row (`link_check.py`, `archive_sources.py`); both are scheduled only via `schedule-link-hygiene.yml`, never a cron of their own; `archive_url` reaches readers only through `/enrich`. Do not replace with a WP broken-link plugin.
- A real number off a real filing is not automatically the fact you want: `sec_form_d.money_raised_exclusion` is the one home for merger consideration, amendments and open windows; do not gate on filer free text.
- "Money raised" has ONE definition, `pipeline/money_raised.py`: company-inbound capital raises only. `money_basis` has three states (`company_raise`, an excluding `deal_type`, NULL = never examined). Every sum asks for `company_raise` by name (`tit_money_where()`), never `NOT IN`. `correct_money_basis.py --check` asks BOTH corpora (committed DB and live `money.coverage.unjudged`, read BY NAME; UNKNOWN is not clean); `money-basis-check.yml` holds no lock; the correction is `correct-money-basis.yml`, dispatch-only, queued. `basis()` asks three sources (stored `deal_type`, patterns, `capital_event`).
- A leading hyphenated backer qualifier (`X-backed`) is not part of an employer name (`company_key`); `correct_company_key.py` is the backward half.
- Normalise through fixed vocabularies; a value that will not normalise is a rejected record. A collector returning zero is `degraded`, not `ok`. Layoffs are NOT collected here (read from the sibling's API at render time). Coverage is earned (working connector + health check + passing test); `candidate_official_sources` must never render as present.
- Coverage is measured, never asserted (`measure_recall.py`, weekly): never rebuild a gold set from what is easy to find (`REQUIRED_SHAPE`), never reuse one forever, state source overlap in each new set's `caveats`. Populations stay separate (`analysis/recall/family.py`: `world`, `us`); never share a directory (`test_a_us_set_cannot_hijack_the_worldwide_measurement`). Every rate is published with its Wilson interval (`stats.py`); a metro cell is a work list, never a rate. The US set covers FUNDING ONLY (EDGAR full text scores us against our own feed).
- Landmarks (`data/landmarks.json`, `check_landmarks.py`, weekly): only a REGRESSION reds it; stored is not live (`held_not_live`); never grow the set from our own DB and never shrink it to look better.
- Do not claim "100% automated"; it is ~99%.

## Cost discipline (detail: CLAUDE-DETAIL "Cost discipline"; run `python3 budget.py`, `python3 cost_projection.py`)
- Budget is **$16.00/month** (`spend.MONTHLY_ALLOWANCE_USD`, raised from $8.00 on 2026-12-12 by the owner), one half of a stated $30.00 combined (the sibling holds $14.00). A share is not a budget: change a literal and check the sum; never re-derive a share. Do not raise the allowance to stop degradation; degraded is the designed state.
- Two pots: COMMITTED (scheduled jobs, own pot) and DISCRETIONARY (`backfill_*`, `ab_models`; per-run ceiling = remaining / days left; zero headroom is a SKIP that exits zero). Classification is structural (a timer = committed). Dispatch-only paid workflows export `TIT_RUN_KIND: discretionary`.
- Since 2026-12-12 the allowance is $16.00 (committed pot $14.23, stop line $12.80) and `classify.BINDING_READ_BUDGET` is 800; the measured bill before the change was ~$6.24/month and full coverage is ~$13.56. Read caps are the owner's decision. Quote cost figures only from the tools, as approximate. Do not restore `CONDITIONAL_SHARE` to make a row fit.
- Hitting the ceiling degrades (`spend.py --degrade` sets `TIT_PAID_READS=off`); `--enforce` is only for `tripwire.yml`.
- The classifier gate is armed (2026-09-01); a high uncertain share is a ceiling, not an incident, and looks identical to a broken classifier: read `ops_status.py [0b]` (OK / OFF / UNARMED / BROKEN). Do not raise `DRIFT_ALERT_PCT`, lower the 99.5% recall bar, widen `t_lo`, or hand-clear the armed flag. Measure the gate before replacing it (`analysis/models/gate_goldset.py`; read `KNOWN_LIMITS`).

## Before you touch it
```bash
python3 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements-dev.lock
.venv/bin/pytest -q                                  # offline tests
.venv/bin/python run_collect.py --dry-run --offline  # whole pipeline, no spend
```
- THE TEST SUITE IS OFFLINE AND MUST STAY OFFLINE (it runs hourly). `tests/conftest.py` sets `TIT_LIVE_FIGURES=off`; `published_figures.Ctx` refuses to fetch and reports UNKNOWN. Do not weaken the hourly cadence; keep tests off the network (`tests/test_offline_suite_is_offline.py`).
- Dependencies are hash-pinned: never `pip install` a name. Edit `requirements.txt` / `requirements-dev.txt`, regenerate the `.lock` files with `pip-compile --generate-hashes --strip-extras`, READ the diff (`tests/test_dependency_pinning.py`). Recipe: CLAUDE-DETAIL "Dependencies are hash-pinned".
- Never stub a real module into `sys.modules`; stub only third-party network libraries.
- `--offline` uses a captured fixture and stub classifier (no spend). Never store anything from a new source until its dry run looks right.

## WP host (ChemiCloud) / Cloudflare gotchas (full list: CLAUDE-DETAIL "WP host")
Browser-ish `User-Agent` on every request; site URL is `https://asktherecruiter.com/blog`; bump `Version:` AND the version constant every deploy; guard `require` with `is_readable()` (FTP deploys race); a real `.txt` file is served by Apache, never write one under `talent-intelligence-tracker/`; strip host `no-store` per endpoint with probe-and-rollback `.htaccess`; Cloudflare caches (use a random query string, never a nonce in a cached form); retry transient 5xx in paging jobs; match deploys by commit SHA; Autoptimize aggregates inline scripts (pass config on a `data-` attribute AND name the inline object in the exclude list); a green deploy proves an upload, not a render.

## Mistakes and proof
One page rules: dk-forge/todo `docs/UNIVERSAL_STANDARD.md` (section 2 proof, section 5 mistakes). Log every mistake in dk-forge/todo `docs/LEARNINGS.md` the same day with `Fix:` and `Status:`. Never say done, fixed, merged or running without proof read this session; otherwise say "not checked". Current state: dk-forge/todo `docs/STATE.md`.
