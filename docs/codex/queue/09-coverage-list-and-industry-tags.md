# Hiring newsletters, step 1: one coverage list, and tag the untagged signals

Dakotta approved (3 Dec) the hyper-local hiring newsletters. Mockups of every piece are in docs/codex/mockups/ (open the .html files; S1 and S2 are the forms). Build in this order, one PR per step. Nothing is emailed in this brief.

1. Coverage list: one generated file (and a read-only `/coverage` endpoint) built nightly from the data we actually hold: places (country, with cities under it, main city name only: one "San Francisco", never Peninsula, South Bay or Bay Area), industries, and role families. Each entry carries a signal count, a 28-day count and an as-of date. A place appears only when it passes the tier rule: 500+ open roles, 40+ new a week, 15+ employers (use signals only until the jobs feed lands). Include a version number that changes when the list changes, and a "gained coverage" flag per place.
2. Industry tagging: 48% of current signals have no industry. Tag them through the existing classify -> validate -> store path (never write a row directly, never invent a value, fixed vocabulary only). Report the before and after share in the PR body. Paid model calls only inside `spend.metered_call()` and the monthly cap.
3. Suggestions: a "Not listed" suggestion from a form lands in a feedback queue table with the type (place, industry, role), the text and the date. No automatic list changes.

Acceptance: tests with a fixture DB; the list contains no place, industry or role without data behind it; the untagged share is reported honestly.
