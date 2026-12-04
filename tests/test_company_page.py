"""Company profile pages, and the threshold that decides which of them exist.

The interesting assertion in this file is not that the page renders. It is that
ONE predicate decides both whether a profile is indexable and whether its URL is
in the sitemap. The sibling tracker shipped noindex URLs inside its own sitemap
and heard about it from Search Console; that defect is not prevented by care,
only by there being a single place the question is answered.

The suite cannot execute PHP, so the source is read as text.
"""

from __future__ import annotations

import re
from pathlib import Path

PLUGIN = Path(__file__).parent.parent / "wordpress-plugin" / "talent-intelligence-tracker"
COMPANY = (PLUGIN / "includes" / "company.php").read_text()
BOOTSTRAP = (PLUGIN / "talent-intelligence-tracker.php").read_text()
CSS = (PLUGIN / "assets" / "dashboard.css").read_text()


def _strip_comments(php: str) -> str:
    """Everything that reaches a reader, with the commentary removed.

    Prose rules (no em-dash, no superlative) are about UI COPY. The comments in
    this codebase are long, argumentative and full of both, on purpose, and
    asserting over them would either fail immediately or force the explanations
    out of the file. So they are removed first, and what is left is what can
    actually be rendered.
    """
    php = re.sub(r"/\*.*?\*/", "", php, flags=re.S)
    php = re.sub(r"^[ \t]*//.*$", "", php, flags=re.M)
    return php


UI = _strip_comments(COMPANY)


# --- routing, in this plugin's idiom -------------------------------------

def test_the_include_is_actually_loaded():
    assert "tit_require('includes/company.php');" in BOOTSTRAP


def test_both_routes_are_rewrite_rules_with_a_query_var():
    assert "index.php?tit_company=$matches[1]" in COMPANY
    assert "index.php?tit_company_sitemap=1" in COMPANY
    assert "$vars[] = 'tit_company';" in COMPANY
    assert "$vars[] = 'tit_company_sitemap';" in COMPANY


def test_the_flush_is_guarded_by_the_version_because_ftp_runs_no_activation_hook():
    """FTP deploys never fire an activation hook, and flush_rewrite_rules on
    every request would rewrite the option on every page load."""
    assert "get_option('tit_rewrites_version') === TIT_VERSION" in COMPANY
    assert "flush_rewrite_rules(false)" in COMPANY


def test_the_sitemap_route_cannot_be_swallowed_by_the_profile_route():
    """/company/([^/]+)/ would match a slug called "company-sitemap.xml" if the
    sitemap lived under /company/. It is a sibling path, and its dot is escaped
    so the rule cannot match some other character in that position."""
    assert "talent-intelligence-tracker/company-sitemap.xml" in COMPANY
    assert "str_replace('.', '\\.', TIT_COMPANY_SITEMAP_PATH)" in COMPANY


# --- the gate ------------------------------------------------------------

def test_the_threshold_is_three_named_constants_and_not_numbers_in_a_query():
    for const in ("TIT_COMPANY_MIN_DOCS", "TIT_COMPANY_MIN_KINDS",
                  "TIT_COMPANY_MIN_DOCS_ONE_KIND"):
        assert re.search(rf"^const {const} = \d+;", COMPANY, re.M), const


def test_the_gate_counts_documents_and_never_rows():
    """235 employers carry four rows behind ONE document, because one
    pay-versus-performance table becomes a row per fiscal year. A row count
    measures how finely we parse a filing, not how much we know."""
    predicate = COMPANY[COMPANY.index("function tit_company_meets_threshold"):]
    predicate = predicate[:predicate.index("\n}")]
    assert "$docs" in predicate and "$kinds" in predicate
    assert "count(" not in predicate.lower(), (
        "the predicate must take counts, not rows: anything that counts inside "
        "it can be handed a different population by its two callers"
    )


def test_the_page_and_the_sitemap_share_one_predicate():
    """The whole point. Two implementations of "is this employer worth a URL"
    is exactly how a noindex page ends up in a sitemap."""
    assert "tit_company_meets_threshold(" in COMPANY
    having = COMPANY[COMPANY.index("function tit_company_gate_having"):]
    having = having[:having.index("\n}")]
    for const in ("TIT_COMPANY_MIN_DOCS", "TIT_COMPANY_MIN_KINDS",
                  "TIT_COMPANY_MIN_DOCS_ONE_KIND"):
        assert const in having, (
            f"the sitemap's HAVING clause must be built from {const}, not from "
            "a number typed a second time"
        )
    assert not re.search(r">=\s*\d", having), (
        "a literal threshold in the SQL is the drift this test exists to stop"
    )
    assert "tit_company_gate_having()" in COMPANY


def test_a_single_source_employer_needs_more_documents_than_a_multi_source_one():
    """Three UK pay gap filings are one thing said three times: the read-through
    sentence is identical and only the percentage moves. That template-plus-a-
    number shape is what gets a whole set filtered."""
    body = COMPANY[COMPANY.index("function tit_company_meets_threshold"):]
    body = body[:body.index("\n}")]
    assert "TIT_COMPANY_MIN_DOCS_ONE_KIND" in body
    assert re.search(r"const TIT_COMPANY_MIN_DOCS_ONE_KIND = (\d+);", COMPANY)
    one_kind = int(re.search(r"const TIT_COMPANY_MIN_DOCS_ONE_KIND = (\d+);", COMPANY).group(1))
    floor = int(re.search(r"const TIT_COMPANY_MIN_DOCS = (\d+);", COMPANY).group(1))
    assert one_kind > floor


def test_below_the_threshold_is_noindex_rather_than_a_404():
    """The dashboard table links every employer to its profile. 404ing the thin
    ones would break an internal link a recruiter just clicked."""
    assert "X-Robots-Tag: noindex, follow" in COMPANY
    assert "'noindex, follow'" in COMPANY
    assert "!$profile['indexable']" in COMPANY


def test_only_one_robots_tag_reaches_the_head():
    """Measured live on 1.45.0: a below-threshold profile served "noindex,
    follow" from us AND "follow, index" from the site's SEO plugin. The most
    restrictive wins, so the page really was noindex, but two head tags
    contradicting each other is a defect an audit reports.

    The head is buffered and every robots tag in it is replaced with ours. The
    first attempt named a plugin's filter and did nothing, because the tag came
    from a different plugin than the page's fingerprint suggested."""
    assert "add_action('wp_head', 'tit_company_head_open', 0);" in COMPANY
    assert "add_action('wp_head', 'tit_company_head_close', 9999);" in COMPANY
    close = COMPANY[COMPANY.index("function tit_company_head_close"):]
    close = close[:close.index("\nadd_action")]
    assert "ob_get_clean()" in close
    assert "preg_replace" in close and "robots" in close
    assert "'index, follow' : 'noindex, follow'" in close


def test_the_robots_fix_names_no_seo_plugin():
    """Naming a plugin pins us to that plugin and to its current hook names, and
    gets this wrong again the day the site changes one."""
    for plugin_hook in ("wpseo_", "WPSEO_VERSION", "seopress_", "rank_math",
                        "aioseo"):
        assert plugin_hook not in COMPANY, plugin_hook


def test_the_header_is_sent_whatever_the_head_does():
    header = COMPANY[COMPANY.index("function tit_company_template"):]
    header = header[:header.index("\n}\n")]
    assert "X-Robots-Tag: noindex, follow" in header
    assert "ob_" not in header, (
        "the header must not depend on a buffer that a fatal could leave open"
    )


def test_the_sitemap_url_does_not_redirect():
    """WordPress trailing-slashes anything it does not recognise as a file, so
    the sitemap answered 301 before serving. A sitemap that redirects is a
    redirect reported in Search Console on every fetch."""
    assert "add_filter('redirect_canonical', 'tit_company_sitemap_no_canonical_redirect');" in COMPANY


def test_an_employer_we_hold_nothing_for_is_still_a_404():
    """An empty page for every possible slug is a doorway-page pattern."""
    assert "status_header(404)" in COMPANY
    assert "get_404_template()" in COMPANY


def test_the_slug_transliterates_instead_of_encoding():
    """No encoding of "&" is safe in a URL we have to publish. Measured live:

        %26      404, does not survive the rewrite
        &#038;   301 into a 404 for any consumer that does not resolve the
                 entity, 200 for one that does
        literal  200 on the page route, unpublishable in a sitemap

    So it is transliterated. Expected outputs of the rule below:

        "b & m retail"      -> b-and-m-retail
        "b&q"               -> b-and-q
        "atkinsréalis uk"   -> atkinsrealis-uk
        "-operative group"  -> operative-group
        "marvell technology" -> marvell-technology   (unchanged, and most are)
    """
    body = COMPANY[COMPANY.index("function tit_company_slug("):]
    body = body[:body.index("\n}\n")]
    assert "remove_accents" in body
    assert "str_replace('&', ' and ', $slug)" in body
    assert "preg_replace('/[^a-z0-9]+/', '-', $slug)" in body
    assert "trim((string) $slug, '-')" in body
    assert "rawurlencode" not in body.split("if ($slug !== '') return $slug;")[0], (
        "percent-encoding is not an escape here, it is the bug"
    )


def test_every_url_that_has_ever_worked_still_resolves():
    """167 slugs change. Every one of them is a URL that is live on the site
    right now, linked from the dashboard table and possibly from elsewhere."""
    assert "function tit_company_legacy_slug" in COMPANY
    rows = COMPANY[COMPANY.index("function tit_company_rows"):]
    rows = rows[:rows.index("\n}\n")]
    assert "REPLACE(company_key, ' ', '-') = %s" in rows, (
        "step 1 is the pre-1.46 comparison and it has to stay exactly as it was"
    )
    assert "$index['map'][$slug]" in rows, "step 2 resolves the canonical slugs"
    assert rows.index("REPLACE(company_key") < rows.index("tit_company_slug_index"), (
        "the common path must be one indexed query that touches no map"
    )


def test_the_old_slug_redirects_to_the_canonical_one():
    """One URL per employer, or the same page is indexable at two addresses."""
    tpl = COMPANY[COMPANY.index("function tit_company_template"):]
    tpl = tpl[:tpl.index("\n}\n")]
    assert "wp_safe_redirect(tit_company_url(" in tpl
    assert "301" in tpl
    assert "rawurldecode($canonical) !== $current['slug']" in tpl, (
        "the comparison must decode $canonical before comparing: a "
        "disambiguated (percent-encoded) canonical slug would otherwise never "
        "equal the already-decoded $current['slug'] and would redirect to "
        "itself forever. See tit_company_canonical_slug()."
    )
    assert "tit_company_servable_slug(" in tpl, (
        "redirecting to a canonical form we cannot serve is a 301 into a 404"
    )


def test_a_corrected_key_leaves_its_old_url_resolving():
    """company_key is a normalised name, so fixing the normaliser moves it, and
    the profile URL is derived from the key. Three of the URLs that moved on
    2026-07-29 were in the sitemap.

    The old URL is not lost information: a correction appends a revision and the
    old row survives at is_current = 0 still carrying the old key. Step 3 maps
    that back to the key the same signal now holds, and the existing canonical
    comparison does the 301. This asserts the property is wired; whether it
    actually redirects is proved by running it, in tests/php/route_company_slugs.php.
    """
    rows = COMPANY[COMPANY.index("function tit_company_rows"):]
    rows = rows[:rows.index("\n}\n")]
    assert "$index['moved'][$slug]" in rows, "step 3 resolves a corrected key's old slug"
    assert rows.index("$index['map'][$slug]") < rows.index("$index['moved'][$slug]"), (
        "a slug the current index can answer must never reach the moved map"
    )

    moved = COMPANY[COMPANY.index("function tit_company_moved_slugs"):]
    moved = moved[:moved.index("\n}\n")]
    assert "live.signal_id = prev.signal_id AND live.is_current = 1" in moved, (
        "the mapping is a property of revisions, not a list of redirects"
    )
    assert "prev.company_key <> live.company_key" in moved, (
        "only a key that actually MOVED is a redirect; every other superseded "
        "revision is an ordinary correction and its slug is unchanged"
    )
    assert "tit_company_legacy_slug($pair['old_key'])" in moved, (
        "both forms of the old key were live URLs for it"
    )
    assert "isset($claims[$slug])" in moved, (
        "a slug a CURRENT key holds must never be redirected away from it"
    )
    assert "$ambiguous[$slug] = true" in moved, (
        "two corrections claiming one old slug is refused, like any other "
        "collision, rather than resolved to whichever the query returned first"
    )


def test_the_routing_is_proved_by_running_it_and_not_only_by_reading_it():
    """Whether an old URL 301s or 404s is a behaviour across a state change, and
    no amount of reading the source settles it. A 20-URL hand sample said the
    sitemap was fine while 22 of 712 URLs were broken."""
    harness = Path(__file__).parent / "php" / "route_company_slugs.php"
    assert harness.exists()
    tests_yml = (Path(__file__).parent.parent / ".github" / "workflows" / "tests.yml").read_text()
    assert "php tests/php/route_company_slugs.php" in tests_yml, (
        "the harness exists but nothing runs it, which is worse than not having it"
    )


def test_the_lookup_is_still_never_a_slug_to_key_conversion():
    """The 2026-07-28 regression: rebuilding the key from the slug is not a
    reversible mapping, because company_key legitimately contains hyphens.
    Both steps compare in slug space; the index is built by applying the
    FORWARD mapping to every key."""
    assert "str_replace('-', ' '" not in COMPANY
    index = COMPANY[COMPANY.index("function tit_company_slug_index"):]
    index = index[:index.index("\n}\n")]
    assert "$slug = tit_company_slug($key);" in index


def test_two_keys_claiming_one_slug_are_refused_rather_than_resolved():
    """Three canonical slugs are claimed by two keys each, and in all three the
    two keys are one employer recorded twice. Serving either under the shared
    URL would show half a history."""
    index = COMPANY[COMPANY.index("function tit_company_slug_index"):]
    index = index[:index.index("\n}\n")]
    assert "count($owners) > 1" in index
    assert "$collisions[$slug] = true" in index
    servable = COMPANY[COMPANY.index("function tit_company_servable_slug"):]
    servable = servable[:servable.index("\n}\n")]
    assert "$index['collisions'][$slug]" in servable


def test_the_index_only_stores_the_keys_that_need_it():
    """7,301 keys, 167 of which differ from their legacy form. Storing all of
    them would put a quarter-megabyte array behind every page request."""
    index = COMPANY[COMPANY.index("function tit_company_slug_index"):]
    index = index[:index.index("\n}\n")]
    assert "$slug !== tit_company_legacy_slug($owners[0])" in index
    assert "get_transient('tit_company_slug_index')" in index
    assert "set_transient('tit_company_slug_index'" in index
    assert "static $memo" in index, "once per request, not once per row"


def test_a_url_we_cannot_serve_is_never_published():
    """Two ways to fail now: nothing survives canonicalisation (one Hebrew key),
    or two keys claim the slug. Either way the page is not indexable and the URL
    is not in the sitemap, so the two go on agreeing."""
    assert "function tit_company_servable_slug" in COMPANY
    profile = COMPANY[COMPANY.index("function tit_company_profile"):]
    profile = profile[:profile.index("\n}\n")]
    assert "tit_company_servable_slug" in profile, (
        "the page's own indexable flag must carry it, or the sitemap and the "
        "page disagree again"
    )
    sitemap = COMPANY[COMPANY.index("function tit_company_sitemap_entries"):]
    sitemap = sitemap[:sitemap.index("\n/**")]
    assert "tit_company_servable_slug" in sitemap


def test_the_canonical_url_comes_from_the_resolved_key_not_the_requested_slug():
    """Two slugs reach the page, so the requested one is not an identity. Using
    it would put whichever URL the reader happened to arrive on into the
    canonical tag and the structured data."""
    for call in ("tit_company_url($company_key)",
                 "tit_company_url($current['rows'][0]['company_key'])"):
        assert call in COMPANY, call
    assert "tit_company_url($key)" not in COMPANY
    assert "tit_company_url($current['slug'])" not in COMPANY


def test_the_board_panel_is_handed_the_form_it_matches_on():
    """board_series.php does its own str_replace(' ', '-') against the key it
    holds, so it matches the LEGACY form. Handing it the canonical slug would
    silently stop the sparkline rendering for any renamed employer."""
    assert "tit_board_series_panel(tit_company_legacy_slug($company_key))" in COMPANY


def test_the_sitemap_lists_only_gated_employers_and_says_when_they_changed():
    sitemap = COMPANY[COMPANY.index("function tit_company_sitemap_entries"):]
    sitemap = sitemap[:sitemap.index("\nfunction tit_company_sitemap_template")]
    assert "tit_company_gate_having()" in sitemap
    assert "is_current = 1" in sitemap
    assert "GROUP BY company_key" in sitemap
    assert "<lastmod>" in COMPANY


def test_a_future_dated_row_never_becomes_a_future_lastmod():
    """Use captures rather than source dates, and exclude future captures."""
    assert "MAX(CASE WHEN DATE(captured_at) <= '{$today}' THEN DATE(captured_at) END) AS lastmod" in COMPANY
    assert "tit_sitemap_lastmod($e['lastmod'], $today)" in COMPANY
    assert "if ($lastmod !== '') echo '<lastmod>'" in COMPANY


def test_the_sitemap_is_xml_and_is_itself_noindex():
    assert "Content-Type: application/xml; charset=UTF-8" in COMPANY
    assert '<?xml version="1.0" encoding="UTF-8"?>' in COMPANY
    assert "http://www.sitemaps.org/schemas/sitemap/0.9" in COMPANY
    assert "'X-Robots-Tag: noindex'" in COMPANY


def test_the_robots_txt_filter_is_not_counted_as_working():
    """It is registered, and it is inert: /blog/robots.txt is a physical file
    Apache serves from disk, and the robots.txt a crawler reads for this host
    belongs to the separate root app. Neither is reachable from this repo, so
    the sitemap reaches a crawler through the internal links plus one manual
    step. Claiming otherwise in a comment is how a manual step gets forgotten."""
    assert "add_filter('robots_txt', 'tit_company_robots_txt');" in COMPANY
    doc = COMPANY[COMPANY.index("function tit_company_robots_txt") - 1200:
                  COMPANY.index("function tit_company_robots_txt")]
    assert "INERT" in doc and "MANUAL STEP" in doc


# --- live figures, never a build step ------------------------------------

def test_nothing_is_generated_and_nothing_is_cached_into_a_file():
    """The page must be correct the moment the data changes, so there is no
    generated artefact anywhere in this path."""
    assert "file_put_contents" not in COMPANY
    assert "$wpdb->get_results" in COMPANY


def test_title_and_description_are_computed_from_the_row_set():
    assert "add_filter('pre_get_document_title', 'tit_company_title');" in COMPANY
    assert "add_action('wp_head', 'tit_company_head', 1);" in COMPANY
    title = COMPANY[COMPANY.index("function tit_company_title"):]
    title = title[:title.index("\nadd_filter")]
    assert "tit_company_current()" in title
    assert "$p['updates']" in title, "the title must carry a live figure"
    head = COMPANY[COMPANY.index("function tit_company_head"):]
    head = head[:head.index("\nadd_action")]
    assert 'name="description"' in head
    assert 'rel="canonical"' in head
    assert "tit_company_current()" in head


def test_the_status_line_reads_the_newest_row_only():
    """An employer whose last three years were quiet and whose last week was a
    funding round is described by the funding round, not by an average."""
    body = COMPANY[COMPANY.index("function tit_company_status_line"):]
    body = body[:body.index("\n}\n")]
    assert "$rows[0]" in body
    assert "human_time_diff" in body
    assert "$ts > time()" in body, (
        "a fiscal-year date can sit in the future; 'in 3 months ago' is not a "
        "sentence"
    )


def test_the_stats_strip_carries_the_four_facts_and_omits_the_ones_we_lack():
    body = COMPANY[COMPANY.index("function tit_company_facts"):]
    body = body[:body.index("\n}\n")]
    for label in ("updates tracked", "disclosed funding", "leadership change",
                  "tracked since"):
        assert label in body, label
    assert "$profile['funding_usd'] > 0" in body
    assert "$profile['leadership'] > 0" in body


def test_the_board_sparkline_is_rendered_here_and_survives_a_partial_deploy():
    assert "function_exists('tit_board_series_panel')" in COMPANY
    assert "tit_board_series_panel(tit_company_legacy_slug($company_key))" in COMPANY


def test_the_timeline_still_uses_the_existing_row_shape():
    """Not a new renderer. The same what happened / what it means / evidence /
    source / date the dashboard table and the old profile already used."""
    for cls in ("tit-timeline", "tit-event", "tit-event-when", "tit-event-meta",
                "tit-rt", "tit-conf"):
        assert cls in COMPANY, cls
    assert "tit_confidence_labels" in COMPANY


# --- prose rules ---------------------------------------------------------

def test_no_em_dashes_in_anything_that_reaches_the_page():
    assert "—" not in UI, "em-dash in UI copy"


def test_no_superlatives_on_page_meta_or_structured_data():
    banned = ("best", "biggest", "largest", "leading", "most comprehensive",
              "definitive", "unrivalled", "unrivaled", "world-class",
              "fastest", "#1", "number one")
    lowered = UI.lower()
    for word in banned:
        assert word not in lowered, f"superlative in UI copy: {word}"


def test_structured_data_describes_only_what_is_on_the_page():
    """The sibling earned a manual-action risk emitting identical FAQPage markup
    on ~1,830 URLs where the text was nowhere in the document."""
    assert "FAQPage" not in UI
    ld = COMPANY[COMPANY.index("application/ld+json"):]
    ld = ld[:ld.index("</script>")]
    # Built by tit_company_jsonld() since 1.99.0 (SEO audit 2026-10-12 #5).
    assert "tit_company_jsonld(" in ld
    builder = COMPANY[COMPANY.index("function tit_company_jsonld"):]
    builder = builder[:builder.index("\n}\n")]
    assert "'@type' => 'Organization'" in builder
    # Every field asserted is rendered in the timeline above it.
    meta = (PLUGIN / "includes" / "seo_meta.php").read_text()
    item = meta[meta.index("function tit_news_item_node"):]
    assert "$row['headline']" in item and "$row['source_url']" in item
    assert "$visible" in ld, "the markup must describe the rows actually printed"


def test_structured_data_is_not_emitted_on_a_noindex_profile():
    ld_at = COMPANY.index("application/ld+json")
    before = COMPANY[:ld_at]
    assert "if ($profile['indexable']) : ?>" in before[-2000:]


def test_the_status_line_has_a_style_of_its_own():
    assert ".tit-company .tit-status" in CSS


def test_the_signal_card_only_links_an_employer_whose_page_exists():
    """A card must never link to a /company/ URL that 404s.

    Found live 2026-11-13: a card for an employer whose key is CJK only (no ASCII
    slug, so tit_company_servable_slug() refuses it, on purpose, to keep it out of
    the sitemap) still rendered a link, and /company/<percent-encoded>/ answered
    404 on the main dashboard. by_location.php and places.php already guard the
    link; the card did not.
    """
    shortcodes = (PLUGIN / "includes" / "shortcodes.php").read_text()
    start = shortcodes.index('class="tit-card-employer"')
    block = shortcodes[start:start + 700]
    assert "tit_company_servable_slug(" in block, (
        "the card links tit_company_url() without asking whether that page is "
        "served: an unservable employer is a link to a 404"
    )
