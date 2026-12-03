# Who is hiring now: power it from the ATR jobs feed

Dakotta's brief (3 Dec): ATR's own jobs feed is scaling to 100,000+ open jobs from many boards. Use it to say who is hiring now.

Build, in this order, one PR per step:
1. A read-only data contract: how this tracker reads open-job counts from the jobs feed (the Box 2 jobs store; ask the jobs thread for the endpoint and its shape before coding; never query it from the page at render time without a cache). If access is not ready, stop and say exactly what is missing in the PR body.
2. Per region (the 10-region picker) and per country: employers with the most new openings, hiring up or down week over week, and new roles by function. Every figure from the feed; show the as-of date; no invented numbers.
3. Surface it on the living "Who's hiring in <place>" pages and the hub, with links to the matching ATR jobs pages (UTM-tagged to this tracker).
4. Apply brief 04's quality bar: a place or company page without enough jobs is noindex and left out of the sitemap.

Acceptance: a test with a fixture feed (up, down, flat, empty), a rendered page check at 375px, and the figures labelled with their source and date.
