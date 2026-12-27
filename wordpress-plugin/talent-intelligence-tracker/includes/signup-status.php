<?php
/**
 * Counts-only status of the sign-up requests table, for the health check.
 *
 * The table lives in the WordPress database and nothing else could say whether a
 * saved sign-up ever got its confirmation mail. This answers with counts by status
 * and age, never an address, name or request id. Keyed like every other ops route
 * (X-Talent-API-Key); it is not public. The sign-up watch (signup-branded.php)
 * only retries and alerts rows younger than 7 days, so a request pending for
 * longer than that is invisible to it: `pending_over_7d` is that gap.
 */
if (!defined('ABSPATH')) exit;

/** @return array{generated_gmt:string, by_status:array, pending_over_7d:int, pending_stuck:int}|null null when the table is unreadable */
function tit_signup_status_counts() {
    global $wpdb;
    if (get_option('tit_signup_schema') !== '1') return null;
    [$pending] = tit_signup_tables();
    $now = time();
    $rows = $wpdb->get_results($wpdb->prepare(
        "SELECT status, CASE WHEN created_gmt >= %s THEN 'under_15m' WHEN created_gmt >= %s THEN 'to_24h'
            WHEN created_gmt >= %s THEN 'to_7d' ELSE 'over_7d' END AS bucket, COUNT(*) AS n
         FROM $pending GROUP BY status, bucket",
        gmdate('Y-m-d H:i:s', $now - 15 * MINUTE_IN_SECONDS),
        gmdate('Y-m-d H:i:s', $now - DAY_IN_SECONDS),
        gmdate('Y-m-d H:i:s', $now - 7 * DAY_IN_SECONDS)), ARRAY_A);
    // wpdb::get_results() answers an empty array on a database error, which would read as
    // "nothing pending". Say UNKNOWN (null) instead; the route turns it into a 503.
    if (!is_array($rows) || !empty($wpdb->last_error)) return null;
    $by_status = array();
    foreach ($rows as $row) $by_status[(string) $row['status']][(string) $row['bucket']] = (int) $row['n'];
    $pending = $by_status['pending'] ?? array();
    return array(
        'generated_gmt'   => gmdate('Y-m-d H:i:s', $now),
        'by_status'       => $by_status,
        'pending_over_7d' => (int) ($pending['over_7d'] ?? 0),
        // Older than the 15 minutes the watch allows: it is retrying these now, or has failed to.
        'pending_stuck'   => (int) (($pending['to_24h'] ?? 0) + ($pending['to_7d'] ?? 0) + ($pending['over_7d'] ?? 0)),
    );
}

add_action('rest_api_init', function () {
    register_rest_route('talent/v1', '/signup-status', array(
        'methods' => 'GET',
        'permission_callback' => function_exists('tit_api_permission') ? 'tit_api_permission' : '__return_false',
        'callback' => function () {
            $counts = tit_signup_status_counts();
            if ($counts === null) {
                return new WP_REST_Response(array('code' => 'unreadable'), 503, array('Cache-Control' => 'no-store, private'));
            }
            return new WP_REST_Response($counts, 200, array('Cache-Control' => 'no-store, private'));
        },
    ));
});
