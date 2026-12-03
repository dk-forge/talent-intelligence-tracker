# Hiring newsletters, step 4: a web page for everything we send

Mockup: docs/codex/mockups/W1-living-page-san-francisco-tech.html. Needs brief 11 plus brief 04 (thin-page guardrail).

- One living page per place and industry (updated weekly, dated editions archived behind it), employer pages for employers with 10+ roles or a dated signal, and a weekly edition archive page per edition. Each page carries its dated quotable fact, method and sources, Dataset and FAQ JSON-LD, an .md twin and an llms.txt entry.
- Quality gate before indexing: place passes the volume rule, data under 7 days old, every claim sourced, under 60% shared sentences with sibling pages. A page that fails is noindex and left out of the sitemap. No two pages may differ only by a place name.
- Start with about 40 pages; widen only when 70% or more are indexed after two weeks (check Search Console).

Acceptance: fixture tests for pass and fail of each gate rule, sitemap check, a rendered check at 375px.
