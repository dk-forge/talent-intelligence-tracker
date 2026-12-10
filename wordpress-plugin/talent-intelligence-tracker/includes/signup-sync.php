<?php
/** Mirror TIT's allowlisted choices only after a fresh Listmonk opt-in. */
if (!defined('ABSPATH')) exit;

function tit_signup_listmonk_admin($config, $method, $path, $body = null) {
    $args = tit_signup_listmonk_args();
    $args['method'] = $method;
    $args['headers']['Authorization'] = 'token ' . $config['user'] . ':' . $config['token'];
    if ($body !== null) {
        $args['headers']['Content-Type'] = 'application/json';
        $args['body'] = wp_json_encode($body);
    }
    $response = wp_safe_remote_request($config['url'] . $path, $args);
    if (is_wp_error($response) || wp_remote_retrieve_response_code($response) !== 200) return null;
    return json_decode(wp_remote_retrieve_body($response), true)['data'] ?? null;
}

/** Return the exact subscriber, an empty array for absence, or null if unknown. */
function tit_signup_listmonk_subscriber($config, $email) {
    $data = tit_signup_listmonk_admin($config, 'GET', '/api/subscribers?per_page=20&search=' . rawurlencode($email));
    if (!is_int($data['total'] ?? null)) return null;
    $results = $data['results'] ?? array();
    if (!is_array($results)) return null;
    foreach ($results as $subscriber) {
        if (strtolower($subscriber['email'] ?? '') !== $email) continue;
        return is_int($subscriber['id'] ?? null) && $subscriber['id'] > 0
            && is_array($subscriber['lists'] ?? null) ? $subscriber : null;
    }
    return $data['total'] === count($results) ? array() : null;
}

/** The tit_signup attributes mirrored to Listmonk for a set of saved preferences. */
function tit_signup_segments($preferences) {
    $taxonomy = tit_signup_options();
    $place = tit_locations_resolve($preferences['place'] ?? '');
    $segments = array(
        'place' => $place['place'] ?? '',
        'city' => $place['city'] ?? '',
        'metro' => $place['metro'] ?? '',
        'state' => $place['state'] ?? '',
        'country' => $place['country'] ?? '',
        'region' => $place['region'] ?? '',
        'other_places' => array_values(array_filter(array_map(static function ($other) {
            $resolved = tit_locations_resolve($other);
            return $resolved['place'] ?? '';
        }, (array) ($preferences['other'] ?? array())))),
    );
    foreach (array('industry', 'role') as $field) {
        $value = $preferences[$field] ?? '';
        $segments[$field] = $value !== 'other' && isset($taxonomy[$field][$value]) ? $value : '';
    }
    return $segments;
}

function tit_signup_sync_preferences($config, $row, $table) {
    global $wpdb;
    $consent = json_decode($row['consent'], true);
    $preferences = json_decode($row['preferences'], true);
    $fresh_lists = $preferences['confirmation_lists'] ?? array();
    $taxonomy = tit_signup_options();
    if (!$consent || !$fresh_lists || !$taxonomy) return;

    $subscriber = tit_signup_listmonk_subscriber($config, $row['email']);
    if (($subscriber['status'] ?? '') !== 'enabled') return;
    $lists = array_column($subscriber['lists'], null, 'id');
    $requested = strtotime($row['created_gmt'] . ' UTC');
    foreach (array_keys($consent) as $key) {
        $id = TIT_SIGNUP_LISTS[$key][0] ?? 0;
        $list = $lists[$id] ?? array();
        if (($list['optin'] ?? '') !== 'double' || ($list['subscription_status'] ?? '') !== 'confirmed') return;
        if (isset($fresh_lists[$id])) {
            $created = strtotime($list['subscription_created_at'] ?? '');
            // Allow clock skew between hosts. A later re-subscription cannot release an older row.
            if (($list['uuid'] ?? '') !== $fresh_lists[$id] || !$created || abs($created - $requested) > 60) return;
        }
    }

    // An older request may be confirmed or retried after a newer one has synced.
    $newer = $wpdb->get_var($wpdb->prepare("SELECT request_id FROM $table
        WHERE email = %s AND status = 'synced' AND created_gmt > %s LIMIT 1", $row['email'], $row['created_gmt']));
    if ($newer) {
        $wpdb->update($table, array('status' => 'requested'), array('request_id' => $row['request_id']));
        return;
    }
    $segments = tit_signup_segments($preferences);
    // PATCH merges attributes and leaves list memberships alone. TIT owns one key.
    $updated = tit_signup_listmonk_admin($config, 'PATCH', '/api/subscribers/' . $subscriber['id'],
        array('attribs' => array('tit_signup' => $segments)));
    if (($updated['attribs']['tit_signup'] ?? null) == $segments) {
        $wpdb->update($table, array('status' => 'synced'), array('request_id' => $row['request_id']));
    }
}

/** Revisit unconfirmed rows and transient failures without blocking later requests. */
function tit_signup_sync_batch() {
    global $wpdb;
    if (get_option('tit_signup_schema') !== '1' || !tit_signup_ready()) return;
    $config = tit_signup_listmonk_config();
    if (!$config) return;
    [$table] = tit_signup_tables();
    $cutoff = gmdate('Y-m-d H:i:s', time() - 30 * DAY_IN_SECONDS);
    $wpdb->query($wpdb->prepare("UPDATE $table SET status = 'requested' WHERE status = 'awaiting' AND created_gmt < %s", $cutoff));
    $cursor = (string) get_option('tit_signup_sync_cursor', '');
    $rows = $wpdb->get_results($wpdb->prepare("SELECT * FROM $table
        WHERE status = 'awaiting' AND created_gmt >= %s AND request_id > %s ORDER BY request_id LIMIT 20",
        $cutoff, $cursor), ARRAY_A);
    $deadline = microtime(true) + 15;
    foreach ((array) $rows as $row) {
        tit_signup_sync_preferences($config, $row, $table);
        $cursor = $row['request_id'];
        if (microtime(true) >= $deadline) break;
    }
    $end = !$rows || (count($rows) < 20 && $cursor === end($rows)['request_id']);
    update_option('tit_signup_sync_cursor', $end ? '' : $cursor, false);
}
add_action('tit_public_limit_cleanup', 'tit_signup_sync_batch');
