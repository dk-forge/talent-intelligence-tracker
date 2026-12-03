# Hiring newsletters, step 2: the sign-up forms (S1 on the tracker and blog, S2 for ATR accounts)

Mockups: docs/codex/mockups/S1-tracker-and-blog-signup-form.html and S2-atr-account-signup-optin.html. Needs brief 09 (the coverage list) merged.

- Pickers: place (required, with country flag image and a pin for the city), industry (required), role (required), other places (optional, a chip list with "+ Add another", any number), frequency. Every list also offers "Not listed", which reveals a "Tell us" box and writes to the feedback queue from brief 09. Options come only from the coverage list.
- Three separate unticked checkboxes: hiring updates, layoff tracker, blog. At least one must be ticked (inline error otherwise). Nothing is pre-ticked in any country.
- S1: double opt-in through Listmonk (a confirmation email first, joins on click). S2 (ATR account): the tick is the recorded consent, no second email; store the wording, date and places. Do not call the Listmonk API from the page; go through the server. Lists are per tracker (the migration thread owns list creation; ask there, and stop with a clear PR note if they do not exist yet).
- No tracker sign-up gets fit scores or watchlist; the first email carries one prompt to create a free ATR account.
- "Update" in every email goes to the website and needs a login or an account created from the subscriber's email.
- Plugin deploy is not armed: bump the plugin version and the update log, then stop at "pushed, not deployed"; the session deploys.

Acceptance: a test per consent state, a rendered page check at desktop and 375px, no horizontal overflow, flags as images not emoji.

Also (Dakotta approved): right after confirmation, send one short "Your first edition is ready" email linking to the living page for the subscriber's place, so the first open does not wait for the Monday send.

Replace the old forms (Dakotta, 3 Dec): S1 replaces every existing sitewide sign-up on the blog at asktherecruiter.com/blog (the WordPress plugin, header, footer and in-article placements) as well as the tracker pages. Find every current sign-up placement and list it in the PR body. S2 replaces the sign-up on the ATR app (that part is in the asktherecruiter-sandbox repo: its own brief and PR there, sandbox first). Target: both swapped on 8 Dec; the blog and tracker side goes live on merge, the ATR side goes to sandbox for Dakotta to try.
