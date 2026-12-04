# Indexing generated tracker pages

A rendered profile or roundup must meet all three thresholds in
`tit_generated_page_indexable()`.

| Measure | Minimum | What counts |
| --- | ---: | --- |
| Own entries | 3 | Distinct, nonempty source URLs in the page's visible updates. Multiple rows from one document count once. |
| Own words | 12 | Distinct Unicode letter tokens, ignoring case, in those sourced updates' visible text. The check uses headlines and read-throughs on company and place profiles, headlines on role pages, and employer and location labels on funded-week roundups. Navigation, template copy, dates and numbers add no words. |
| Unique figures | 2 | Distinct positive numeric values from the page's own displayed aggregates. The check uses update and source counts on company profiles, update, employer and source counts on place and role profiles, and raise, employer, country and total-dollar figures on funded-week roundups. |

The content floor covers company, country, city, region, industry, signal type,
role, role-by-city, and funded-week pages. A rendered page below the floor
sends `X-Robots-Tag: noindex, follow`. Company, place and role sitemaps
use the same decision on the page's visible data. Funded-week URLs are already
outside those sitemaps.

Existing coverage rules still determine whether a place or role route exists.
A known cell below its coverage rule redirects to the matching dashboard
filter. Slug collisions and unknown routes keep their existing handling.
