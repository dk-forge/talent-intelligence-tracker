# Guardrail 1: quality bar for automated pages
Define one function that decides whether a generated page is thick enough to index (minimum number of own entries, own words, unique figures; document the thresholds). Pages under the threshold render with noindex and are excluded from the sitemap. Add tests with a thick page and a thin page, and a count of pages affected per type in the PR body.
