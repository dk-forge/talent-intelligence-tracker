# Tracker sitemap inventory

The tracker uses `https://asktherecruiter.com/blog/sitemap_index.xml` for
discovery. The site's SEO plugin builds that index, and the tracker registers
its child sitemaps with the Yoast and Rank Math index hooks. The existing
`/blog/robots.txt` names the index. The origin-root `/robots.txt` is managed
separately and should carry the same directive for crawler discovery. See the
[robots deployment history](TECHLOG.md#robotstxt-the-file-that-breaks-without-breaking).

```text
Sitemap: https://asktherecruiter.com/blog/sitemap_index.xml
```

| Page type | Child sitemap | URL under `/blog/talent-intelligence-tracker/` | Modification date |
| --- | --- | --- | --- |
| Hub | WordPress `page-sitemap.xml` or a numbered page sitemap | Hub root | Later of the page edit and the latest valid data capture date |
| Company | `company-sitemap.xml` | `company/{slug}/` | Newest capture among current company rows |
| Place directory | `places-sitemap.xml` | `places/` | Newest listed place capture |
| Country, city, industry | `places-sitemap.xml` | `country/{slug}/`, `city/{slug}/`, `industry/{slug}/` | Newest capture among current rows for that place or industry |
| Role directory | `roles-sitemap.xml` | `roles/` | Newest listed role capture |
| Role and role by city | `roles-sitemap.xml` | `role/{slug}/`, `role/{slug}/{city}/` | Newest capture among current rows for that role or role and city |
| Methodology | `places-sitemap.xml` | `methodology/` | Omitted because no content timestamp is stored |
| Press and source catalogue | `tracker-pages-sitemap.xml` | `press/`, `sources/` | Omitted because their rendered content has no single reliable change timestamp |
| Corrections | `tracker-pages-sitemap.xml` | `corrections/` | Latest valid disclosure, application, or measurement date |
| Recall | `tracker-pages-sitemap.xml` | `recall/` | Latest valid measurement date among the displayed populations |
| Update log | `tracker-pages-sitemap.xml` | `update-log/` | Date of the latest release entry |
| Weekly funding archive | `tracker-pages-sitemap.xml` | `funded-this-week/{monday}/` | Newest qualifying capture for that completed week |

The company, place, and role sitemaps use the page routes' existing publication
gates. The funding sitemap uses the roundup's positive company-raise criteria.
Only completed weeks with qualifying data are included. The undated funding
URL points to the latest dated canonical, and chart embeds carry `noindex`.

Capture dates reflect the current rows that contribute to each page. Dates for
template edits or changes made solely by removing rows are unavailable unless
the page has its own dated record. Child sitemap entries in the index omit
`lastmod` because those dates describe changes to the XML documents themselves.

## Export the URLs and verify discovery offline

Put an authorized snapshot of the public documents in one directory. Use
`robots.txt`, `sitemap_index.xml`, every `page-sitemap*.xml` linked by that
index, and the four tracker child XML files listed above. Use the same command
with separate snapshots when checking both the origin-root and blog copies of
robots.txt.

```sh
python3 sitemap_inventory.py /path/to/snapshot > submitted-urls.tsv
```

The TSV contains one row per tracker URL with its page type. The command checks
the robots directive, the index and tracker XML structure, links to the required
child sitemaps, duplicate tracker URLs, and the format and range of supplied
dates. It exits with an error for an invalid snapshot. The inventory describes
the URLs offered through the submitted sitemap. Actual Search Console
submission and indexing counts come from the nightly analytics job in
`dk-forge/todo`.
