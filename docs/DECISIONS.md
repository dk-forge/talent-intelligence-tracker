# Owner rulings

One line per ruling, newest last. A ruling here is the owner's, relayed and
dated; code that implements one names the line.

- **2026-11-16** — Current, published `uk_paygap` and `sec_execcomp` rows whose
  event date (`published_date`) is older than 400 days may move to a read-only
  archive, to bring `data/talent_intel.db` under backup_check's 90 MiB line and
  get main green. Owner typed "you have my okay" in chat, answering the
  question raised by the "TIT 100%" session. Implemented by
  `pipeline/archive.py` (`RULED_COLLECTORS`, `RULED_AGE_DAYS`).

- **2026-12-18** — Current, published rows of `bse_india`, `companies_house`,
  `sec_edgar` and `sec_form_d_bulk` whose event date is older than 180 days may
  move to a NEW read-only shard, because `data/talent_intel.db` reached 91.6 MiB
  of GitHub's 100 MiB push limit (backup_check `push_size` red, wall near
  2 Jan 2027). Nothing is deleted; the 90 MiB alarm and the baseline are NOT
  changed. Owner tapped "Yes, archive old rows" on the decision card in the
  trackers thread. Implemented by `pipeline/archive.py`
  (`RULING_2026_12_18_*`, `--ruling 2026-12-18`) and `archive-signals.yml`
  (queue it via `drain-writers.yml`). Buys about 40 days at 0.58 MB/day; the
  durable answer is still a scheduled dated shard for all collectors.

## 2026-11-29: data conflicts are ruled by two cheap AI referees, the owner only on a split (DK)
A guardrail finding or figure contradiction the pipeline's own referees leave UNDECIDED (#180, Sanofi $41bn, three failed asks) is not an owner task. Run two independent referees (Sonnet or Haiku, separate contexts, neither sees the other's answer), each reading the cited source and returning accept or reject with evidence. Both agree: apply it through the documented path (`adjudicate-rows.yml` via `drain-writers.yml`: `reject_keys`/`accept_keys` with a `--note` that names both verdicts, plus `retract.py` if the row is live) and log it. They split: keep the figure EXCLUDED and bring only that case to the owner with both sets of evidence. If neither referee could read the source, say so in the note. Arming, spend and moving a production model stay the owner's.
