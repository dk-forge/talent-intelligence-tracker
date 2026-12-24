<?php
/**
 * The hub's Article dateModified and article:modified_time follow the newest
 * data run, the same date the hub Dataset and the sitemap lastmod already use.
 *
 * Rank Math reads the WordPress post's own edit date (2026-11-19 on the live
 * hub) while the Dataset said 2026-12-24, so the three disagreed. Never later
 * than today: a future-dated capture is clamped, as in sitemap_index.php.
 */

if (!defined('ABSPATH')) exit;

/** PURE. ISO 8601 UTC timestamp for a newest-run value, or '' when unusable. */
function tit_hub_modified_iso($newest, $today = null) {
    $d = substr((string) $newest, 0, 10);
    if (!preg_match('/^(\d{4})-(\d{2})-(\d{2})$/D', $d, $p)
        || !checkdate((int) $p[2], (int) $p[3], (int) $p[1])) return '';
    $today = $today ?: gmdate('Y-m-d');
    if ($d > $today) $d = $today;
    return $d . 'T00:00:00+00:00';
}

function tit_hub_modified_value() {
    if (!function_exists('tit_dashboard_facts') || !function_exists('tit_table_name')) return '';
    $facts = tit_dashboard_facts(tit_table_name());
    return tit_hub_modified_iso($facts['newest_run'] ?? '');
}

function tit_hub_article_modified($data) {
    if (!is_array($data) || !defined('TIT_PAGE_SLUG') || !is_page(TIT_PAGE_SLUG)) return $data;
    $iso = tit_hub_modified_value();
    if ($iso === '') return $data;
    foreach ($data as $key => $node) {
        if (is_array($node) && ($node['@type'] ?? '') === 'Article') $data[$key]['dateModified'] = $iso;
    }
    return $data;
}
add_filter('rank_math/json_ld', 'tit_hub_article_modified', 101);

function tit_hub_og_modified($value) {
    if (!defined('TIT_PAGE_SLUG') || !is_page(TIT_PAGE_SLUG)) return $value;
    $iso = tit_hub_modified_value();
    return $iso !== '' ? $iso : $value;
}
add_filter('rank_math/opengraph/facebook/article_modified_time', 'tit_hub_og_modified');
