# Sign-up forms v1, ship today (Dakotta, 3 Dec: "can we do now?")

Overrides the order of briefs 09 and 10: build the forms now from today's snapshot; the coverage list (09) and industry tagging follow without blocking. Mockups: docs/codex/mockups/S1-tracker-and-blog-signup-form.html (and S2 for ATR).

Build S1 as a WordPress plugin shortcode/block in this repo's plugin and place it in every current sign-up placement on the tracker pages and on the sitewide blog (header, footer, in-article). List every replaced placement in the PR body.
- Pickers from a static snapshot file generated from the DB now (places passing 500+ open roles / 40+ new a week / 15+ employers, else country level; main city names only; the 18 industries; the 17 role families), each with "Not listed" revealing a "Tell us" box that posts to a feedback table. Country flag images plus a pin for the city. Other places: chips with "+ Add another".
- Three separate unticked boxes (hiring updates, layoff tracker, blog), at least one required, inline error. Double opt-in confirmation email through the existing Listmonk lists (hiring 9, layoffs 16, blog 4 per the migration thread; verify the ids before coding). Server-side call only, never from the page. The credentials are on Box 1 and are NOT in this repo: do not invent or request a secret in the PR. If the endpoint or key is not available to the workflow, build everything else behind a dormant flag, store sign-ups in a local pending table, and say in the PR body exactly what is missing.
- Plugin deploy is not armed: bump the version and the update log, stop at "pushed, not deployed".

Acceptance: rendered at desktop and 375px with screenshots attached, no overflow, a test per consent state, honest list of what is dormant.

Update (3 Dec, 16:50Z): the Listmonk secrets now exist, but in the protected `listmonk` environment on dk-forge/ai-layoff-tracker (API user trackers-signup-20261203, lists 9/16/4), and each run needs Dakotta's approval. Do not copy a secret into this repo. Build the server-side subscribe call to read its settings from the WordPress side (the mirror in ai-layoff-tracker PR 760 holds them) and state in the PR body which route you used. Dormant is no longer the default; keep it only for the part that is genuinely not reachable.
