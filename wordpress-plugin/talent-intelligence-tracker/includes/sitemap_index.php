<?php
/**
 * List the tracker's sitemaps in the site's sitemap index.
 *
 * /blog/robots.txt names exactly one sitemap, /blog/sitemap_index.xml, which
 * the site's SEO plugin builds. Measured 2026-10-12: that index carried the
 * sibling tracker's sitemaps and NEITHER of ours, so the ~1,371 company URLs
 * and ~103 place URLs were findable by a crawler only through links.
 *
 * THIS FILE NAMES SEO PLUGINS ON PURPOSE, and is the only file that does.
 * company.php refuses to (test_the_robots_fix_names_no_seo_plugin) because its
 * robots fix must hold whatever is installed. An index entry has no
 * plugin-agnostic form: the index is the plugin's file. So the hooks of the two
 * plugins that build a sitemap_index.xml are both registered, each only
 * appends, and a site running neither fires neither and loses nothing.
 */

if (!defined('ABSPATH')) exit;

const TIT_TRACKER_PAGES_SITEMAP_PATH = 'talent-intelligence-tracker/tracker-pages-sitemap.xml';

function tit_sitemap_index_entries($xml) {
    $urls = array();
    if (function_exists('tit_company_sitemap_url')) $urls[] = tit_company_sitemap_url();
    if (function_exists('tit_places_sitemap_url'))  $urls[] = tit_places_sitemap_url();
    if (function_exists('tit_roles_sitemap_url'))   $urls[] = tit_roles_sitemap_url();
    $urls[] = tit_tracker_pages_sitemap_url();
    $add = '';
    foreach ($urls as $url) {
        // Never twice, whichever plugin or filter order put it there first.
        $loc = esc_url($url);
        if (preg_match('~<loc>\s*' . preg_quote($loc, '~') . '\s*</loc>~', (string) $xml)) continue;
        $add .= '<sitemap><loc>' . $loc . '</loc></sitemap>' . "\n";
    }
    return $xml . $add;
}
add_filter('wpseo_sitemap_index', 'tit_sitemap_index_entries');
add_filter('rank_math/sitemap/index', 'tit_sitemap_index_entries');

/** A missing or invalid content date carries no lastmod. */
function tit_sitemap_lastmod($value, $today) {
    $date = (string) $value;
    if (!preg_match('/^(\d{4})-(\d{2})-(\d{2})$/D', $date, $parts)
        || !checkdate((int) $parts[2], (int) $parts[3], (int) $parts[1])
        || $date > $today) return '';
    return $date;
}

function tit_tracker_pages_sitemap_url() {
    return home_url('/' . TIT_TRACKER_PAGES_SITEMAP_PATH);
}

function tit_tracker_pages_sitemap_rewrites() {
    return array('^' . str_replace('.', '\.', TIT_TRACKER_PAGES_SITEMAP_PATH) . '$'
        => 'index.php?tit_tracker_pages_sitemap=1');
}

function tit_tracker_pages_sitemap_rewrite() {
    foreach (tit_tracker_pages_sitemap_rewrites() as $pattern => $target) {
        add_rewrite_rule($pattern, $target, 'top');
    }
}
add_action('init', 'tit_tracker_pages_sitemap_rewrite');

add_filter('query_vars', function ($vars) {
    $vars[] = 'tit_tracker_pages_sitemap';
    return $vars;
});

add_filter('redirect_canonical', function ($redirect) {
    return get_query_var('tit_tracker_pages_sitemap') ? false : $redirect;
});

function tit_tracker_pages_sitemap_xml() {
    $today = gmdate('Y-m-d');
    $dates = array();
    if (function_exists('tit_corrections_entries')) {
        foreach (tit_corrections_entries() as $entry) {
            foreach (array('date', 'applied_on', 'measured_on') as $field) {
                $dates['corrections'][] = tit_sitemap_lastmod($entry[$field] ?? '', $today);
            }
        }
    }
    if (function_exists('tit_recall_families') && function_exists('tit_recall_data')) {
        foreach (tit_recall_families() as $family => $spec) {
            $data = tit_recall_data($family);
            $dates['recall'][] = tit_sitemap_lastmod($data['measured_on'] ?? '', $today);
        }
    }
    if (function_exists('tit_update_log_entries')) {
        $entries = tit_update_log_entries();
        $dates['update_log'][] = tit_sitemap_lastmod($entries[0]['date'] ?? '', $today);
    }
    $pages = array();
    foreach (array('press', 'sources', 'corrections', 'recall', 'update_log') as $page) {
        $url = 'tit_' . $page . '_url';
        if (function_exists($url)) $pages[$url()] = max($dates[$page] ?? array(''));
    }
    if (function_exists('tit_funded_week_sitemap_dates') && function_exists('tit_build_where')
        && function_exists('tit_table_name') && function_exists('tit_signal_date_expr')) {
        foreach (tit_funded_week_sitemap_dates(tit_table_name(), current_time('Y-m-d')) as $week => $date) {
            $pages[tit_funded_week_url($week)] = tit_sitemap_lastmod($date, $today);
        }
    }

    $xml = '<?xml version="1.0" encoding="UTF-8"?>' . "\n"
         . '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' . "\n";
    foreach ($pages as $url => $date) {
        $xml .= '  <url><loc>' . esc_url($url) . '</loc>';
        if ($date !== '') $xml .= '<lastmod>' . esc_html($date) . '</lastmod>';
        $xml .= '</url>' . "\n";
    }
    return $xml . '</urlset>' . "\n";
}

function tit_tracker_pages_sitemap_template() {
    if (!get_query_var('tit_tracker_pages_sitemap')) return;
    status_header(200);
    header('Content-Type: application/xml; charset=UTF-8', true);
    header('X-Robots-Tag: noindex', true);
    echo tit_tracker_pages_sitemap_xml();
    exit;
}
add_action('template_redirect', 'tit_tracker_pages_sitemap_template');

/**
 * PURE. The hub page's sitemap <lastmod> follows the data, not the post.
 *
 * Measured 2026-11-18: page-sitemap.xml gave the hub lastmod 2026-07-29 (the
 * WordPress page's last edit) though rows land daily, and Search Console
 * showed the hub "Crawled - currently not indexed", last crawled 2026-09-06.
 * A months-old lastmod tells a crawler there is nothing new to fetch. The hub
 * uses the newest valid capture date. Any other entry, or no usable date,
 * is returned unchanged.
 */
function tit_hub_sitemap_entry($url, $hub_loc, $newest, $today = null) {
    if (!is_array($url) || empty($url['loc'])) return $url;
    if (rtrim((string) $url['loc'], '/') !== rtrim((string) $hub_loc, '/')) return $url;
    $d = substr((string) $newest, 0, 10);
    if (!preg_match('/^(\d{4})-(\d{2})-(\d{2})$/D', $d, $parts)
        || !checkdate((int) $parts[2], (int) $parts[3], (int) $parts[1])) return $url;
    $today = $today ?: gmdate('Y-m-d');
    if ($d > $today) return $url;
    $old = substr((string) ($url['mod'] ?? ''), 0, 10);
    if ($old !== '' && $old >= $d) return $url;
    $url['mod'] = $d . 'T00:00:00+00:00';
    return $url;
}

function tit_hub_sitemap_entry_filter($url, $type = '', $object = null) {
    if (!defined('TIT_PAGE_SLUG') || !function_exists('tit_dashboard_facts') || !function_exists('tit_table_name')) return $url;
    $hub = home_url('/' . TIT_PAGE_SLUG . '/');
    if (!is_array($url) || empty($url['loc']) || rtrim($url['loc'], '/') !== rtrim($hub, '/')) return $url;
    $facts = tit_dashboard_facts(tit_table_name());
    return tit_hub_sitemap_entry($url, $hub, $facts['newest_run'] ?? '');
}
add_filter('rank_math/sitemap/entry', 'tit_hub_sitemap_entry_filter', 10, 3);
add_filter('wpseo_sitemap_entry', 'tit_hub_sitemap_entry_filter', 10, 3);
