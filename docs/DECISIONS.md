# Owner rulings

One line per ruling, newest last. A ruling here is the owner's, relayed and
dated; code that implements one names the line.

- **2026-11-16** — Current, published `uk_paygap` and `sec_execcomp` rows whose
  event date (`published_date`) is older than 400 days may move to a read-only
  archive, to bring `data/talent_intel.db` under backup_check's 90 MiB line and
  get main green. Owner typed "you have my okay" in chat, answering the
  question raised by the "TIT 100%" session. Implemented by
  `pipeline/archive.py` (`RULED_COLLECTORS`, `RULED_AGE_DAYS`).

## 2026-11-29: data conflicts are ruled by two cheap AI referees, the owner only on a split (DK)
A guardrail finding or figure contradiction the pipeline's own referees leave UNDECIDED (#180, Sanofi $41bn, three failed asks) is not an owner task. Run two independent referees (Sonnet or Haiku, separate contexts, neither sees the other's answer), each reading the cited source and returning accept or reject with evidence. Both agree: apply it through the documented path (`adjudicate-rows.yml` via `drain-writers.yml`: `reject_keys`/`accept_keys` with a `--note` that names both verdicts, plus `retract.py` if the row is live) and log it. They split: keep the figure EXCLUDED and bring only that case to the owner with both sets of evidence. If neither referee could read the source, say so in the note. Arming, spend and moving a production model stay the owner's.
