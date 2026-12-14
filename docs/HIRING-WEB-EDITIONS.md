# Hiring web editions

The weekly edition producer supplies one reviewed public snapshot per place and
industry. Build that same edition into a WordPress bundle with
`build_hiring_pages.py`. The builder reads a local JSON file and makes no network
calls. It computes the page numbers from the supplied rows and prints counts by
page type and indexability for the PR.

```bash
python3 build_hiring_pages.py /tmp/weekly-editions.json \
  --base-url https://example.test/blog/talent-intelligence-tracker/hiring/ --dry-run
python3 build_hiring_pages.py /tmp/weekly-editions.json \
  --base-url https://example.test/blog/talent-intelligence-tracker/hiring/ \
  --output /tmp/hiring-pages.json
```

## Edition input

- `markets` contains weekly snapshots with `place`, `place_name`, `industry`,
  `industry_name`, `edition` (UTC date) and `as_of` (UTC timestamp with seconds
  and a final `Z`). Use stable slugs for IDs and the main city name for display.
  Supply every snapshot in the archive and preserve past snapshots across runs.
- `roles` holds the complete set of deduplicable open postings for a snapshot.
  Each row needs `employer` (stable slug), `employer_name`, `title`, `first_seen`
  (UTC date) and `url` (canonical HTTPS employer posting). Supply postings
  cleared for public title and link display.
- `signals` holds reviewed `text`, `date` (UTC date), `url` (original document),
  `employer` and `employer_name`. A funding filing supports a funding claim.
  Use the source's wording and scope to check each claim before export.
- Optional `editions` holds public combined editions, each with a stable `slug`,
  `title`, `edition` date and `markets` listing at least two living page paths.
  All referenced market snapshots must exist for that week. Build public
  editions from reusable scopes without including recipient or subscriber data.

## Launch and indexing

Set `launch.started_on` to the date the original cohort is submitted and
`launch.cohort` to up to 40 distinct page paths. Paths are relative to the hiring
directory, without a leading slash. Keep the original cohort fixed. Include
the living pages and the specific employer and archive pages selected for
launch. Later weekly market archives follow their admitted living pages.
Combined archive series continue after their first edition is admitted.

The place volume rule requires at least 500 open postings, 40 first seen in
the seven calendar days through the capture date and 15 distinct employers.
It uses the deduplicated place snapshots for the edition week. An employer page
can be served when its most recent capture day includes 10 distinct sourced
roles or a sourced, dated signal. Every place contributing to an employer or
combined edition must pass the volume rule for that page to be indexable.

Indexing requires a snapshot age of at least zero and strictly under seven
days, HTTPS citations for every entry, at least three distinct displayed
source-backed entries, at least 25 distinct substantive words in those entries
and two distinct numeric figures from the page data. The overlap check strips
the known place names and normalizes punctuation and case before comparing
the displayed role and signal sentences. A page is held at 60% or more shared
sentences by the smaller sentence set. Living pages take precedence over their
archive twins. The visible figures are calculated from the cited rows. Entries
missing a usable citation do not appear in the rendered edition and hold it
out of the index. The Markdown twin uses the same content and cites the web
page as its canonical URL.

After two weeks, export the Search Console URL Inspection outcomes for the
original submitted URLs. Record them in `launch.inspection` as `checked_on`
(UTC date) and `urls` (object keyed by full inspected URL). For each indexed
URL copy the index verdict and Google-selected canonical as `verdict` and
`googleCanonical`. At least 70% of the entire original cohort must have
`PASS` and match the inspected canonical. Missing inspections stay in the
denominator. Only then can `launch.expansion` admit additional page paths.
Every admitted expansion page still goes through the quality gate. [Search Console URL Inspection fields](https://developers.google.com/webmaster-tools/v1/urlInspection.index/UrlInspectionResult)

## Install the bundle

In the authorized publishing environment, put the bundle in a directory
outside the web root and give the PHP worker read access. Configure
`TIT_HIRING_PAGES_FILE` with that file's absolute path. Replace the bundle
atomically each week. With no file configured the tracker adds no hiring pages
to its sitemap index or llms.txt. The bundle base URL must match the tracker's
WordPress home URL plus `/talent-intelligence-tracker/hiring/`.

The tracker serves the HTML, `.md` twins and `hiring/sitemap.xml` through
WordPress. The existing tracker `llms.txt` lists each published twin. WordPress
rechecks freshness for HTML robots directives and the sitemap on every request.
Set any page cache in front of WordPress to honor the hiring routes' no-cache
response. Check the sitemap against the dry-run counts and render the live
pages at desktop and 375 px after deployment.
