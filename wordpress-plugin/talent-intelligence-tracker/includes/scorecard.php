<?php
/** Public inventory of the tracker's generated detail pages for the daily scorecard. */

if (!defined('ABSPATH')) exit;

function tit_scorecard_register_route() {
    // During an FTP upload, wait for the page modules and REST API to arrive.
    if (!defined('TIT_NS') || !function_exists('tit_company_sitemap_entries')
        || !function_exists('tit_place_published') || !function_exists('tit_role_index')) return;
    register_rest_route(TIT_NS, '/scorecard', array(
        'methods' => 'GET', 'callback' => 'tit_api_scorecard',
        'permission_callback' => '__return_true',
    ));
}
add_action('rest_api_init', 'tit_scorecard_register_route');

function tit_api_scorecard() {
    $cache_key = 'tit_scorecard_' . md5(TIT_VERSION);
    $cached = get_transient($cache_key);
    if (is_array($cached)) return $cached;

    global $wpdb;
    $table = tit_table_name();
    $newest = $wpdb->get_var("SELECT DATE(MAX(captured_at)) FROM {$table} WHERE is_current = 1");
    if ($wpdb->last_error) return tit_scorecard_unavailable();
    $companies = $wpdb->get_results(
        "SELECT company_key, COUNT(*) AS records FROM {$table}
          WHERE is_current = 1 AND company_key IS NOT NULL AND company_key <> ''
          GROUP BY company_key",
        ARRAY_A
    );
    if ($wpdb->last_error) return tit_scorecard_unavailable();

    $pages = array('company' => 0);
    $ranked = array();
    $indexable_companies = array_fill_keys(array_column(tit_company_sitemap_entries(), 'company_key'), true);
    foreach ($companies as $company) {
        $key = $company['company_key'];
        if (!tit_company_servable_slug($key)) continue;
        $pages['company']++;
        if (isset($indexable_companies[$key])) {
            $ranked[] = array('type' => 'company', 'url' => tit_company_url($key),
                              'entries' => (int) $company['records']);
        }
    }

    // Thin place and role cells redirect. Only cells that render count as pages.
    foreach (tit_place_kinds() as $kind => $spec) {
        $pages[$kind] = 0;
        foreach (tit_place_published($kind) as $place) {
            $url = tit_place_url($kind, $place['key']);
            if ($url === '') continue;
            $pages[$kind]++;
            $ranked[] = array('type' => $kind, 'url' => $url, 'entries' => $place['records']);
        }
    }

    $pages['role'] = $pages['role_city'] = 0;
    $roles = tit_role_index();
    foreach ($roles['roles'] as $slug => $role) {
        if (!$role['gated']) continue;
        $pages['role']++;
        $ranked[] = array('type' => 'role', 'url' => tit_role_url($role['key']),
                          'entries' => $role['records']);
        foreach ($roles['cities'][$slug] ?? array() as $city) {
            if (!$city['gated']) continue;
            $pages['role_city']++;
            $ranked[] = array('type' => 'role_city', 'url' => tit_role_url($role['key'], $city['key']),
                              'entries' => $city['records']);
        }
    }

    usort($ranked, function ($a, $b) {
        return $b['entries'] <=> $a['entries'] ?: strcmp($a['url'], $b['url']);
    });
    $feed = array(
        'pages_per_type' => $pages,
        'indexable_pages' => count($ranked),
        'newest_data_date' => $newest,
        'top_pages_by_entries' => array_slice($ranked, 0, 10),
    );
    set_transient($cache_key, $feed, TIT_CACHE_TTL);
    return $feed;
}

function tit_scorecard_unavailable() {
    return new WP_Error('tit_scorecard_unavailable', 'Scorecard data is temporarily unavailable.',
                        array('status' => 503));
}
