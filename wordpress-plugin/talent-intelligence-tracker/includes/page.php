<?php
/**
 * Make sure the dashboard page carries the shortcode.
 *
 * This runs retry-until-verified rather than once on a version bump. FTP
 * deploys race mid-upload, so a one-shot hook fires while files are still
 * landing and then never runs again. Checking cheaply on every request until
 * it is verified is the only reliable pattern on this host.
 *
 * It only ever APPENDS, and only when the shortcode is absent. It never
 * rewrites or removes anything the owner wrote.
 */

if (!defined('ABSPATH')) exit;

const TIT_PAGE_SLUG = 'talent-intelligence-tracker';
const TIT_SHORTCODE = '[talent_intelligence_dashboard]';

function tit_ensure_dashboard_page() {
    // Verified once, never checked again.
    if (get_option('tit_page_ready') === TIT_VERSION) {
        return;
    }

    // Don't hammer the database on every request while unresolved.
    $last = (int) get_option('tit_page_last_try', 0);
    if ($last && (time() - $last) < 300) {
        return;
    }
    update_option('tit_page_last_try', time(), false);

    $page = get_page_by_path(TIT_PAGE_SLUG, OBJECT, 'page');
    if (!$page) {
        // The owner may not have created it yet. Try again later rather than
        // creating a competing page at a different slug.
        return;
    }

    if (has_shortcode($page->post_content, 'talent_intelligence_dashboard')) {
        update_option('tit_page_ready', TIT_VERSION, false);
        return;
    }

    $content = rtrim((string) $page->post_content);
    $content = $content === '' ? TIT_SHORTCODE : $content . "\n\n" . TIT_SHORTCODE;

    $result = wp_update_post(array(
        'ID'           => $page->ID,
        'post_content' => $content,
    ), true);

    if (!is_wp_error($result)) {
        update_option('tit_page_ready', TIT_VERSION, false);
    }
}
add_action('init', 'tit_ensure_dashboard_page', 20);

/**
 * Keep the site's Table of Contents plugin out of the dashboard.
 *
 * Easy Table of Contents inserts itself into any post carrying headings, and
 * on this page it lands inside the hero: a list of links to two chart titles,
 * above the numbers people came for. It is right for an article and wrong for
 * a dashboard.
 *
 * This only ever returns false on our own pages, so ordinary blog posts keep
 * their table of contents.
 */
function tit_is_our_page() {
    return get_query_var('tit_company')
        || get_query_var('tit_sources')
        || get_query_var('tit_corrections')
        || get_query_var('tit_methodology')
        || get_query_var('tit_update_log')
        // /recall/ and the place pages were missing here, so both were still
        // getting a table of contents injected into their heading structure.
        // Same argument as the dashboard: right for an article, wrong for a
        // page whose headings are chart titles.
        || get_query_var('tit_recall')
        // The press page is headings and tables, so Easy Table of Contents
        // would inject a list of links to them above the figures a journalist
        // came for. Same argument as every other route this plugin owns.
        || get_query_var('tit_press')
        || get_query_var('tit_funded_week')
        || get_query_var('tit_places')
        || get_query_var('tit_place')
        || is_page(TIT_PAGE_SLUG);
}

add_filter('ez_toc_maybe_apply_the_content_filter', function ($apply) {
    return tit_is_our_page() ? false : $apply;
}, 99);

/*
 * ---------------------------------------------------------------------------
 * ONE DESCRIPTION MECHANISM, FOR EVERY ROUTE THIS PLUGIN OWNS
 * ---------------------------------------------------------------------------
 *
 * The company and place pages have printed a meta description since they
 * shipped. The four pages a reader is most likely to land on had none at all:
 * the DASHBOARD, which is the flagship, and /sources/, /recall/ and
 * /corrections/, which are the three pages that exist to be checked. A search
 * result for those was whatever the theme or the SEO plugin decided to lift out
 * of the markup, which on the dashboard is a filter panel.
 *
 * og:description was missing everywhere, on all six, so a link shared in Slack
 * or LinkedIn had no summary card text on any page of this product.
 *
 * Hence one helper rather than six copies. It prints the description twice --
 * once as `meta[name=description]` for a crawler, once as `og:description` for a
 * share card -- from a single string, so the two can never disagree. The
 * canonical tag is deliberately NOT printed here: the company and place pages
 * build theirs from a resolved key rather than from the requested URL, that
 * resolution is the whole subject of tit_company_moved_slugs(), and moving it
 * into a shared helper would put a redirect decision behind a description
 * argument.
 *
 * No superlatives, and the truncation is at a sentence rather than mid-figure:
 * a description ending "...raised $1.2" is worse than a shorter one.
 */
const TIT_DESCRIPTION_MAX = 300;

function tit_head_description($description) {
    $text = trim(preg_replace('/\s+/', ' ', (string) $description));
    if ($text === '') return;

    if (strlen($text) > TIT_DESCRIPTION_MAX) {
        $cut = substr($text, 0, TIT_DESCRIPTION_MAX - 3);
        // Prefer the last sentence end, then the last space. Cutting inside a
        // number is the one outcome worth code to avoid.
        $stop = max(strrpos($cut, '. '), strrpos($cut, ' '));
        if ($stop !== false && $stop > 80) $cut = substr($cut, 0, $stop);
        $text = rtrim($cut, " .,;:") . '...';
    }

    echo "\n" . '<meta name="description" content="' . esc_attr($text) . '" />' . "\n";
    echo '<meta property="og:description" content="' . esc_attr($text) . '" />' . "\n";
}

function tit_dashboard_title($title) {
    return is_page(TIT_PAGE_SLUG) ? 'Talent Market Signals and Hiring Signals by City' : $title;
}
add_filter('pre_get_document_title', 'tit_dashboard_title');
add_filter('rank_math/frontend/title', 'tit_dashboard_title');
add_filter('rank_math/opengraph/facebook/title', 'tit_dashboard_title');
add_filter('rank_math/opengraph/twitter/title', 'tit_dashboard_title');
add_filter('wpseo_title', 'tit_dashboard_title');
add_filter('wpseo_opengraph_title', 'tit_dashboard_title');

/** The dashboard's editorial byline is independent of the WP account and publisher.
 * Rank Math adds mainEntityOfPage at priority 99. Leave linked articles and other schema intact.
 */
function tit_dashboard_author($data) {
    if (!is_array($data) || !is_page('talent-intelligence-tracker')) return $data;
    $page = home_url('/talent-intelligence-tracker/') . '#webpage';
    foreach ($data as $key => $node) {
        if (!is_array($node) || ($node['@type'] ?? '') !== 'Article') continue;
        if (($node['mainEntityOfPage']['@id'] ?? '') !== $page) continue;
        $data[$key]['author'] = array('@type' => 'Organization', 'name' => 'Ask The Recruiter Editorial Team');
    }
    return $data;
}
add_filter('rank_math/json_ld', 'tit_dashboard_author', 100);

add_filter('wpseo_twitter_title', 'tit_dashboard_title');

function tit_dashboard_description($description) {
    return is_page(TIT_PAGE_SLUG)
        ? 'Track talent market signals from filings and reports. Explore hiring signals by city alongside funding and leadership updates.'
        : $description;
}
add_filter('rank_math/frontend/description', 'tit_dashboard_description');
add_filter('rank_math/opengraph/facebook/description', 'tit_dashboard_description');
add_filter('rank_math/opengraph/twitter/description', 'tit_dashboard_description');
add_filter('wpseo_metadesc', 'tit_dashboard_description');
add_filter('wpseo_opengraph_desc', 'tit_dashboard_description');
add_filter('wpseo_twitter_description', 'tit_dashboard_description');

/** Use the tracker URL for the dashboard even when filters are in the query string. */
function tit_dashboard_canonical($canonical, $post = null) {
    if (!is_page(TIT_PAGE_SLUG) || ($post && (int) $post->ID !== get_queried_object_id())) {
        return $canonical;
    }
    return home_url('/' . TIT_PAGE_SLUG . '/');
}
add_filter('get_canonical_url', 'tit_dashboard_canonical', 10, 2);
add_filter('rank_math/frontend/canonical', 'tit_dashboard_canonical');
add_filter('wpseo_canonical', 'tit_dashboard_canonical');

function tit_dashboard_head() {
    // When an SEO plugin owns the head, supply its copy through the filters.
    if (!is_page(TIT_PAGE_SLUG) || defined('RANK_MATH_VERSION') || defined('WPSEO_VERSION')) return;
    tit_head_description(tit_dashboard_description(''));
}
add_action('wp_head', 'tit_dashboard_head', 1);

/** Replace the hub's title block in the theme, keeping the theme's single H1. */
function tit_dashboard_heading($html, $block, $instance) {
    if (!is_page(TIT_PAGE_SLUG)
        || (int) ($instance->context['postId'] ?? 0) !== get_queried_object_id()) return $html;

    return preg_replace_callback('/(<h1\b[^>]*>).*?(<\/h1>)/is', function ($match) {
        return $match[1] . esc_html(tit_dashboard_title('')) . $match[2];
    }, $html, 1);
}
add_filter('render_block_core/post-title', 'tit_dashboard_heading', 10, 3);

/**
 * THE THEME STAMP, AND WHY IT IS A BLOCKING INLINE SCRIPT IN THE HEAD.
 *
 * The reader's choice lives in localStorage, which only the browser can read,
 * and the stylesheet decides everything off one attribute on <html>. If that
 * attribute is written by dashboard.js -- deferred, in the footer, on purpose
 * -- then a reader who chose dark gets a full white page painted first and a
 * dark one a moment later. That flash is not a cosmetic complaint on a page
 * somebody opens in a dark room; it is the brightest thing they will see.
 *
 * So this runs where nothing has painted yet: an inline script, in the head,
 * before the stylesheet has anything to apply. It is nine lines and does one
 * thing. It never writes storage, only reads it, and a browser with storage
 * disabled or full throws on the read, which the try/catch turns into "no
 * attribute", which is the auto behaviour and the correct default.
 *
 * "auto" is the ABSENCE of the attribute rather than a value of it, so there
 * is nothing to clean up: a reader on auto has no attribute and the media
 * query in dashboard.css governs, which is exactly what auto means.
 *
 * Hooked at priority 2 and gated on the stylesheet, not on a list of routes.
 * wp_enqueue_scripts runs at wp_head priority 1, so by 2 the answer is known,
 * and it is the same answer for every surface this plugin owns -- the
 * dashboard, the recall page, sources, corrections, employer profiles and the
 * place pages -- with no route names to keep in step. Naming routes here is
 * the mistake tit_enqueue_assets() already documents having made once.
 */
function tit_theme_head() {
    if (!function_exists('wp_style_is') || !wp_style_is('tit-dashboard', 'enqueued')) return;

    $js = "(function(){try{var t=localStorage.getItem('tit-theme');"
        . "if(t==='light'||t==='dark')document.documentElement.setAttribute('data-theme',t);"
        . "}catch(e){}})();";

    /*
      MARKED "DO NOT OPTIMIZE", because on the live site something was.

      Measured on 2026-08-11 against the bare url at 1.74.5: this tag reaches a
      reader as `<script defer src="data:text/javascript;base64,...">`, and the
      decoded payload is byte-for-byte the $js below. Some layer between this
      function and the browser rewrites plain inline scripts into deferred
      external ones. That is a reasonable thing to do to almost every script on
      a page and it is precisely wrong for this one: `defer` means "run after
      the document is parsed", and the ONLY reason this script exists is to set
      the attribute BEFORE the first paint. Deferred, it sets data-theme at the
      end of parsing (measured on that page: domInteractive 1317ms,
      DOMContentLoaded 2341ms), so a reader who chose Light on a dark-scheme
      device gets a dark page first and a flip afterwards, on every load. The
      served markup carries no data-theme of its own, so during that whole
      window the prefers-color-scheme block is what governs.

      It is NOT the theme buttons: those are built by assets/dashboard.js and
      all three render and work at 1.74.5, verified in a browser. Reading the
      SERVED HTML for the strings "Light" and "Dark" finds neither, because
      nothing server-side ever prints them; that is the control being
      client-side, not the control being broken.

      Both attributes below are opt-outs, not behaviour: an optimizer that does
      not recognise one ignores it, and a browser ignores both.
      VERIFY AFTER THE NEXT DEPLOY, because which layer is doing the rewriting
      was not identified and these are the two standard ways to ask it to stop:
      fetch the bare url and confirm this tag is still a plain inline <script>
      with no defer and no data: src. If it is still being rewritten, the
      remaining lever is the optimizer's own exclusion setting, which lives in
      wp-admin and not in this repo.
    */
    $attrs = array('data-noptimize' => '1', 'data-cfasync' => 'false');

    if (function_exists('wp_print_inline_script_tag')) {
        wp_print_inline_script_tag($js, $attrs);
        return;
    }
    echo '<script data-noptimize="1" data-cfasync="false">' . $js . '</script>' . "\n";
}
add_action('wp_head', 'tit_theme_head', 2);
