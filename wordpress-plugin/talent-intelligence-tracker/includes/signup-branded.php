<?php
/**
 * Branded double opt-in for the TIT sign-up form.
 *
 * Confirmation goes through the ALT digest path (alt_digest_signup): a branded
 * mail from asktherecruiter.com via SES, a single-use link, then the ALT confirm
 * mirrors the address into Listmonk. No Listmonk public-subscription call, no
 * list read, so the Listmonk "Communications Center" wording is never shown.
 * After the reader confirms, TIT's own tit_signup attributes are patched on.
 */
if (!defined('ABSPATH')) exit;

/** Send the branded confirmation. True when the mail was handed off. */
function tit_signup_branded_confirm($email, array $consent) {
    if (!function_exists('alt_digest_signup')) return false;
    $prefs = array(
        'consent_layoff'   => isset($consent['layoff']) ? 1 : 0,
        'consent_talent'   => isset($consent['talent']) ? 1 : 0,
        'consent_articles' => isset($consent['articles']) ? 1 : 0,
        'freq_layoff'      => 'weekly',
        'freq_talent'      => 'weekly',
        'freq_articles'    => 'weekly',
    );
    return (bool) alt_digest_signup($email, $prefs);
}

/** Patch one confirmed subscriber. Returns true once Listmonk reads the attributes back. */
function tit_signup_branded_sync_row($config, array $row, $table) {
    global $wpdb;
    $segments = tit_signup_segments(json_decode($row['preferences'], true) ?: array());
    $subscriber = tit_signup_listmonk_subscriber($config, $row['email']);
    if (empty($subscriber['id'])) return false;
    $updated = tit_signup_listmonk_admin($config, 'PATCH', '/api/subscribers/' . $subscriber['id'],
        array('attribs' => array('tit_signup' => $segments)));
    if (($updated['attribs']['tit_signup'] ?? null) != $segments) return false;
    $wpdb->update($table, array('status' => 'synced'), array('request_id' => $row['request_id']));
    return true;
}

/** Runs when the reader clicks the branded confirmation link. */
function tit_signup_branded_on_confirmed($alt_row_id) {
    global $wpdb;
    if (!function_exists('alt_subscribers_table') || get_option('tit_signup_schema') !== '1') return;
    $email = $wpdb->get_var($wpdb->prepare('SELECT email FROM ' . alt_subscribers_table() . ' WHERE id = %d', (int) $alt_row_id));
    $config = tit_signup_listmonk_config();
    if (!$email || !$config) return;
    [$table] = tit_signup_tables();
    $rows = $wpdb->get_results($wpdb->prepare("SELECT * FROM $table WHERE email = %s AND status = 'branded'
        ORDER BY created_gmt DESC", strtolower($email)), ARRAY_A);
    // This reader signed up on the talent tracker: the confirmation page should be ours, not the layoff tracker's.
    if ($rows) $GLOBALS['tit_signup_confirmed_here'] = true;
    foreach ((array) $rows as $i => $row) {
        // Newest request wins; older ones are closed without overwriting it.
        if ($i > 0) $wpdb->update($table, array('status' => 'requested'), array('request_id' => $row['request_id']));
        else tit_signup_branded_sync_row($config, $row, $table);
    }
}
add_action('alt_digest_confirmed', 'tit_signup_branded_on_confirmed');

/** Where the layoff tracker's confirm handler sends a reader who signed up here. */
function tit_signup_branded_back_url($url) {
    return empty($GLOBALS['tit_signup_confirmed_here']) ? $url : home_url('/talent-intelligence-tracker/');
}
add_filter('alt_digest_back_url', 'tit_signup_branded_back_url');

/**
 * Alert when a sign-up is saved but never reaches Listmonk:
 * - 'pending' older than 15 min: no confirmation mail was handed off.
 * - 'branded' confirmed more than 30 min ago but not synced is retried here.
 * One mail to the site admin per 6 hours at most.
 */
function tit_signup_branded_watch() {
    global $wpdb;
    if (get_option('tit_signup_schema') !== '1') return;
    [$table] = tit_signup_tables();
    $config = tit_signup_listmonk_config();
    if ($config && function_exists('alt_digest_get_by_email')) {
        $rows = $wpdb->get_results("SELECT * FROM $table WHERE status = 'branded' ORDER BY created_gmt LIMIT 20", ARRAY_A);
        foreach ((array) $rows as $row) {
            $alt = alt_digest_get_by_email($row['email']);
            if ($alt && ($alt['status'] ?? '') === 'confirmed') tit_signup_branded_sync_row($config, $row, $table);
        }
    }
    // A pending row is never retried by the form (the same request id answers 202 again), so retry it
    // here: up to 5 per run, rebuilt from the stored consent, marked 'branded' once the mail is handed off.
    $retry = array('tried' => 0, 'sent' => 0);
    if (function_exists('alt_digest_signup')) {
        $old_rows = $wpdb->get_results($wpdb->prepare("SELECT request_id, email, consent FROM $table WHERE status = 'pending'
            AND created_gmt < %s AND created_gmt > %s ORDER BY created_gmt LIMIT 5",
            gmdate('Y-m-d H:i:s', time() - 15 * MINUTE_IN_SECONDS), gmdate('Y-m-d H:i:s', time() - 7 * DAY_IN_SECONDS)), ARRAY_A);
        foreach ((array) $old_rows as $r) {
            $consent = json_decode($r['consent'], true);
            if (!is_array($consent) || !$consent) continue;
            $retry['tried']++;
            if (tit_signup_branded_confirm($r['email'], $consent)) {
                $wpdb->update($table, array('status' => 'branded'), array('request_id' => $r['request_id']));
                $retry['sent']++;
            }
        }
    }
    // Proof of a self-heal: say so once per run that handed anything off (owner mail, not subscriber mail).
    if ($retry['sent'] > 0) {
        tit_owner_notify($retry['sent'] . ' stuck sign-up(s) now have their confirmation mail',
            'The sign-up watch retried ' . $retry['tried'] . ' pending sign-up(s) and handed off ' . $retry['sent']
            . " confirmation mail(s) through the ALT digest sender; they are now status 'branded'.\n");
    }
    $stuck = (int) $wpdb->get_var($wpdb->prepare("SELECT COUNT(*) FROM $table WHERE status = 'pending' AND created_gmt < %s AND created_gmt > %s",
        gmdate('Y-m-d H:i:s', time() - 15 * MINUTE_IN_SECONDS), gmdate('Y-m-d H:i:s', time() - 7 * DAY_IN_SECONDS)));
    if ($stuck > 0 && !get_transient('tit_signup_stuck_alerted')) {
        set_transient('tit_signup_stuck_alerted', 1, 6 * HOUR_IN_SECONDS);
        tit_owner_notify($stuck . ' sign-up(s) saved but no confirmation sent',
            "$stuck sign-up request(s) are older than 15 minutes with no confirmation mail handed off.\n"
            . "This run retried " . $retry['tried'] . " of them and handed off " . $retry['sent'] . " (those are now 'branded').\n"
            . "ALT digest sender present: " . (function_exists('alt_digest_signup') ? 'yes' : 'NO') . '; ALT subscribers table ready: '
            . (function_exists('alt_subscribers_table_ready') ? (alt_subscribers_table_ready() ? 'yes' : 'NO') : 'unknown') . ".\n"
            . "If a retry keeps failing, check Amazon SES and the ALT digest sender, then the tit_signup table (status = pending).\n");
    }
}
add_action('tit_public_limit_cleanup', 'tit_signup_branded_watch');
