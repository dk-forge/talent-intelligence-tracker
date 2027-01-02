<?php
/** S1 newsletter signup. We record consent and Listmonk confirms it. */
if (!defined('ABSPATH')) exit;

const TIT_SIGNUP_FORM_VERSION = 's1-v2';
const TIT_SIGNUP_LISTS = array(
    'talent'   => array(16, 'Hiring news: companies that are growing, raising money or opening offices'),
    'layoff'   => array(9, 'Layoffs: documented job cuts by company and place'),
    'articles' => array(4, 'Career articles: hiring news and job search advice'),
);
/** The consent wording shown by earlier form versions. A page cached before a wording change still posts its old
 *  version, and the record must keep the words that person actually saw, so each version keeps its own labels. */
const TIT_SIGNUP_LEGACY_LABELS = array(
    's1-v1' => array(
        'talent'   => 'Weekly hiring signals: funding, new offices and roles near you',
        'layoff'   => 'Layoff tracker, weekly: verified layoffs near you',
        'articles' => 'Blog, weekly: news and hiring articles',
    ),
);
const TIT_SIGNUP_ROUTED_PLACEMENTS = array(
    'company', 'city', 'country', 'region', 'industry', 'signal-type', 'places',
    'role', 'role-city', 'roles', 'funded-week', 'sources', 'press', 'recall',
    'corrections', 'methodology', 'update-log',
);

function tit_signup_options() {
    static $options;
    if ($options === null) {
        // Generated in dk-forge/ai-layoff-tracker PR 780 (7bf2e71ae0e20a62a7309a0248d1ab509a0103ed).
        $file = TIT_PATH . 'data/signup-taxonomy.json';
        $options = is_readable($file) ? json_decode(file_get_contents($file), true) : array();
        if (!is_array($options)) $options = array();
    }
    return $options;
}

function tit_signup_ready() {
    $options = tit_signup_options();
    return !empty($options['places']) && !empty($options['industry']) && !empty($options['role'])
        && is_readable(TIT_PATH . 'assets/locations.v1.json') && is_readable(TIT_PATH . 'assets/signup.js') && is_readable(TIT_PATH . 'assets/signup.css')
        && is_readable(TIT_PATH . 'assets/signup-flags/iso-atlas.png')
        && function_exists('tit_public_limit_spend');
}

function tit_signup_assets() {
    if (!tit_signup_ready()) return;
    wp_enqueue_style('tit-signup', TIT_URL . 'assets/signup.css', array(), TIT_VERSION);
    wp_enqueue_script('tit-signup', TIT_URL . 'assets/signup.js', array(), TIT_VERSION, true);
}
add_action('wp_enqueue_scripts', 'tit_signup_assets');

function tit_signup_picker($id, $label, $kind, $options, $hint = '') {
    ?>
    <div class="tit-signup-picker" data-picker="<?php echo esc_attr($kind); ?>">
        <label for="<?php echo esc_attr($id); ?>"><?php echo esc_html($label); ?></label>
        <div class="tit-signup-select">
            <?php if ($kind === 'places') : ?>
                <span class="tit-signup-flag" aria-hidden="true" hidden></span>
                <span class="tit-signup-pin" aria-hidden="true" hidden></span>
            <?php endif; ?>
            <select id="<?php echo esc_attr($id); ?>">
                <option value=""><?php echo esc_html($hint ?: 'Skip for now'); ?></option>
                <?php foreach ($options as $key => $option) : ?>
                    <?php if ($key === 'other' || $kind === 'places') continue; ?>
                    <?php if (false) : ?>
                    <?php else : ?>
                        <option value="<?php echo esc_attr($key); ?>"><?php echo esc_html($option); ?></option>
                    <?php endif; ?>
                <?php endforeach; ?>
                <option value="other">Not listed</option>
            </select>
        </div>
        <label class="tit-signup-tell" hidden>Tell us
            <input type="text" maxlength="120" disabled>
        </label>
    </div>
    <?php
}

/** The line shown after a confirmation link sends the reader back here (alt_dg is set by the layoff tracker's handler). */
function tit_signup_confirm_notice() {
    $messages = array(
        'confirmed' => 'Your subscription is confirmed.',
        'updated'   => 'Your updated choices are confirmed.',
        'expired'   => 'That link has already been used, which usually means you are confirmed already.',
    );
    $code = isset($_GET['alt_dg']) ? sanitize_key(wp_unslash($_GET['alt_dg'])) : '';
    return $messages[$code] ?? '';
}

function tit_signup_form($placement = 'shortcode') {
    if (!tit_signup_ready()) return '';
    $options = tit_signup_options();
    static $count = 0;
    $id = 'tit-signup-' . ++$count;
    ob_start();
    ?>
    <?php
    // Two forms on one page (top and end of an article) share one heading, so
    // two landmarks would share one name (axe landmark-unique, WCAG 1.3.1). The
    // first keeps the heading as its name; later ones get a numbered name.
    $name_attr = $count === 1
        ? 'aria-labelledby="' . esc_attr($id) . '-heading"'
        : 'aria-label="' . esc_attr(sprintf('See who is hiring and who is cutting jobs near you, form %d', $count)) . '"';
    ?>
    <section class="tit-signup" data-placement="<?php echo esc_attr($placement); ?>"
        <?php echo $name_attr; // phpcs:ignore WordPress.Security.EscapeOutput -- built from esc_attr() above ?>>
        <?php $notice = $count === 1 ? tit_signup_confirm_notice() : ''; if ($notice !== '') : ?>
        <p class="tit-signup-note" role="status"><?php echo esc_html($notice); ?></p>
        <?php endif; ?>
        <div class="tit-signup-heading">
            <h2 id="<?php echo esc_attr($id); ?>-heading">See who's hiring and who's cutting jobs near you</h2>
            <p>Free emails. Pick the ones you want.</p>
        </div>
        <noscript><p>Enable JavaScript to choose your preferences and sign up.</p></noscript>
        <form data-endpoint="<?php echo esc_url(rest_url('talent/v1/signup')); ?>"
            data-version="<?php echo esc_attr(TIT_SIGNUP_FORM_VERSION); ?>"
            data-locations="<?php echo esc_url(TIT_URL . 'assets/locations.v1.json?v=' . TIT_VERSION); ?>" hidden>
            <label for="<?php echo esc_attr($id); ?>-email">Email address</label>
            <input type="email" id="<?php echo esc_attr($id); ?>-email" name="email" autocomplete="email" maxlength="190" required>
            <fieldset class="tit-signup-local">
                <legend>Make it about you <span>(optional)</span></legend>
                <?php tit_signup_picker($id . '-place', 'City or region', 'places', $options['places']); ?>
                <?php tit_signup_picker($id . '-industry', 'Industry', 'industry', $options['industry']); ?>
                <?php tit_signup_picker($id . '-role', 'Job title', 'role', $options['role']); ?>
            <fieldset class="tit-signup-other">
                <legend>Other places you watch <span>(optional)</span></legend>
                <ul class="tit-signup-chips" aria-label="Selected other places"></ul>
                <div id="<?php echo esc_attr($id); ?>-other-panel" data-other hidden>
                    <?php tit_signup_picker($id . '-other', 'Another place', 'places', $options['places'], 'Choose a place'); ?>
                    <button class="tit-signup-link" type="button" data-save-place>Add place</button>
                </div>
                <button class="tit-signup-link" type="button" data-add-place aria-controls="<?php echo esc_attr($id); ?>-other-panel" aria-expanded="false">+ Add another place</button>
            </fieldset>
            </fieldset>
            <fieldset aria-describedby="<?php echo esc_attr($id); ?>-consent-error">
                <legend>Which emails would you like?</legend>
                <?php foreach (TIT_SIGNUP_LISTS as $key => $list) : ?>
                    <label class="tit-signup-consent">
                        <input type="checkbox" name="consent" value="<?php echo esc_attr($key); ?>" autocomplete="off">
                        <?php [$short, $detail] = array_pad(explode(': ', $list[1], 2), 2, ''); ?>
                        <span><strong><?php echo esc_html($short); ?></strong><?php
                            if ($detail !== '') echo ' <span class="tit-signup-detail">' . esc_html($detail) . '</span>'; ?></span>
                    </label>
                <?php endforeach; ?>
                <p id="<?php echo esc_attr($id); ?>-consent-error" class="tit-signup-error" role="alert" hidden>Choose at least one email to continue.</p>
            </fieldset>
            <p class="tit-signup-note">We'll send you one email to confirm. Each email comes once a week, and you can unsubscribe anytime. We save your choices and the date you signed up. <a href="https://asktherecruiter.com/privacy">Privacy</a></p>
            <div class="tit-signup-honey" aria-hidden="true"><label>Website<input name="website" tabindex="-1" autocomplete="off"></label></div>
            <button type="submit" class="tit-signup-submit">Sign me up</button>
            <p class="tit-signup-result" role="status" aria-live="polite"></p>
        </form>
    </section>
    <?php
    return ob_get_clean();
}

/** Keep the full form off the dashboard's initial render and out of its data budget. */
function tit_signup_launcher($placement) {
    $routed = in_array($placement, TIT_SIGNUP_ROUTED_PLACEMENTS, true);
    if (!tit_signup_ready() || (!$routed && !in_array($placement, array('tracker', 'header', 'footer'), true))) return '';
    $id = $placement === 'tracker' ? 'alt-digest' : 'tit-signup-' . $placement;
    $label = $routed ? 'Sign up for the newsletter' : 'Email digest';
    if ($placement === 'tracker') $GLOBALS['tit_signup_tracker_placed'] = true;
    $url = rest_url('talent/v1/signup-form');
    $page_type = $placement === 'tracker' ? 'tracker_home' : $placement;
    $args = array(
        'utm_source' => 'talent_tracker',
        'utm_medium' => 'newsletter',
        'utm_campaign' => $page_type,
    );
    if ($placement !== 'tracker') $args['placement'] = $placement;
    $endpoint = esc_url(add_query_arg($args, $url));
    // The confirmation link lands on the tracker page, which only shows this launcher, so the notice goes in its status line.
    $notice = $placement === 'tracker' ? tit_signup_confirm_notice() : '';
    return '<div class="tit-signup-launch" id="' . $id . '" data-signup-view="' . $endpoint . '">'
        . '<button type="button" class="tit-signup-submit tit-cta">' . $label . '</button>'
        . '<noscript>Enable JavaScript to sign up.</noscript><p role="status" aria-live="polite">' . esc_html($notice) . '</p></div>';
}

add_action('init', function () {
    add_shortcode('tit_signup', function () { return tit_signup_form(); });
});

/** Retain existing newsletter shortcodes in theme parts, widgets and articles. */
function tit_signup_replace_shortcode($output, $tag) {
    if ($output !== false || $tag !== 'alt_digest_subscribe') return $output;
    $form = tit_signup_form('legacy-shortcode');
    return $form === '' ? $output : $form;
}
add_filter('pre_do_shortcode_tag', 'tit_signup_replace_shortcode', 10, 2);

function tit_signup_article($content) {
    if (is_admin() || is_feed() || is_embed() || doing_filter('get_the_excerpt')
        || !is_singular('post') || !in_the_loop() || !is_main_query()
        || strpos($content, 'class="tit-signup"') !== false) return $content;
    return $content . tit_signup_form('article');
}
add_action('wp', function () {
    if (!tit_signup_ready()) return;
    remove_filter('the_content', 'alt_digest_append_to_post', 25);
    add_filter('the_content', 'tit_signup_article', 25);
});

/** The sibling's block footer exposes this specific newsletter link. */
function tit_signup_footer($html, $block) {
    if (($block['attrs']['slug'] ?? '') !== 'footer' || strpos($html, 'class="tit-signup"') !== false
        || strpos($html, 'id="tit-signup-footer"') !== false) return $html;
    $replaced = preg_replace_callback(
        '~<p><a class="atr-ft-cta" href="[^"<>]*utm_campaign=newsletter(?:#alt-digest)?">Subscribe</a></p>~',
        function ($match) {
            // One form per page: an article already ends with its own, so the footer copy would be a second full form.
            if (is_singular('post') || !empty($GLOBALS['tit_signup_tracker_placed']) || !empty($GLOBALS['tit_signup_routed_launcher'])) return '';
            return tit_signup_form('footer') ?: $match[0];
        },
        $html,
        1
    );
    return $replaced;
}
add_filter('render_block_core/template-part', 'tit_signup_footer', 20, 2);

function tit_signup_header($html, $block) {
    if (($block['attrs']['slug'] ?? '') !== 'header' || strpos($html, 'class="tit-signup"') !== false
        || strpos($html, 'id="tit-signup-header"') !== false) return $html;
    // One hero entry (the Email digest jump) and one bottom block: no launcher button in the header.
    return $html;
}
add_filter('render_block_core/template-part', 'tit_signup_header', 20, 2);

function tit_signup_suggestion($value) {
    if (!is_string($value) || strlen($value) > 480) return '';
    $value = sanitize_text_field($value);
    return wp_html_excerpt($value, 120, '');
}

function tit_signup_pick($input, $taxonomy, $kind, &$feedback) {
    if (!is_array($input) || !is_string($input['value'] ?? null)) return null;
    $value = $input['value'];
    $set = $kind === 'place' ? 'places' : $kind;
    $value = $taxonomy['aliases'][$set][$value] ?? $value;
    if ($kind === 'place' && $value !== 'other') {
        $place = tit_locations_resolve($value);
        return $place ? $place['place'] : null;
    }
    if ($value !== 'other' && isset($taxonomy[$set][$value])) return $value;
    if ($value !== 'other') return null;
    $text = tit_signup_suggestion($input['suggestion'] ?? null);
    if ($text === '') return null;
    $feedback[] = array('kind' => $kind, 'suggestion' => $text);
    return $value;
}

function tit_signup_tables() {
    global $wpdb;
    return array($wpdb->prefix . 'tit_signup_pending', $wpdb->prefix . 'tit_signup_feedback');
}

/** Lazily migrate on the first valid POST, including after a partial FTP upload. */
function tit_signup_install() {
    global $wpdb;
    if (get_option('tit_signup_schema') === '1') return;
    require_once ABSPATH . 'wp-admin/includes/upgrade.php';
    [$pending, $feedback] = tit_signup_tables();
    $charset = $wpdb->get_charset_collate();
    dbDelta("CREATE TABLE $pending (
        request_id char(36) NOT NULL,
        email varchar(190) NOT NULL,
        form_version varchar(24) NOT NULL,
        placement varchar(24) NOT NULL,
        consent text NOT NULL,
        preferences text NOT NULL,
        created_gmt datetime NOT NULL,
        status varchar(12) NOT NULL,
        PRIMARY KEY  (request_id),
        KEY email (email),
        KEY status_date (status,created_gmt)
    ) ENGINE=InnoDB $charset;");
    dbDelta("CREATE TABLE $feedback (
        id bigint unsigned NOT NULL AUTO_INCREMENT,
        kind varchar(12) NOT NULL,
        suggestion varchar(120) NOT NULL,
        created_gmt datetime NOT NULL,
        PRIMARY KEY  (id)
    ) ENGINE=InnoDB $charset;");
    foreach (array($pending, $feedback) as $table) {
        if ($wpdb->get_var($wpdb->prepare('SHOW TABLES LIKE %s', $wpdb->esc_like($table))) !== $table) return;
    }
    update_option('tit_signup_schema', '1', false);
}

function tit_signup_listmonk_config() {
    if ((defined('TIT_SIGNUP_LISTMONK_DISABLED') && TIT_SIGNUP_LISTMONK_DISABLED)
        || !function_exists('alt_listmonk_config')) return null;
    $config = alt_listmonk_config();
    return $config && wp_parse_url($config['url'], PHP_URL_SCHEME) === 'https' ? $config : null;
}

function tit_signup_listmonk_args() {
    return array('timeout' => 3, 'redirection' => 0, 'limit_response_size' => 32768,
        'user-agent' => 'Mozilla/5.0 (compatible; ATR-Signup/1.0; +https://asktherecruiter.com/blog)',
        'headers' => array('Accept' => 'application/json'));
}

/** Verify double opt-in before sending any address. Use the existing WP mirror settings. */
function tit_signup_request_confirmation($email, $consent, &$confirmation_lists) {
    $config = tit_signup_listmonk_config();
    if (!$config || !function_exists('alt_listmonk_list_ids')) return false;
    $ids = alt_listmonk_list_ids();
    $args = tit_signup_listmonk_args();
    $lookup = $args;
    $lookup['headers']['Authorization'] = 'token ' . $config['user'] . ':' . $config['token'];
    $uuids = array();
    foreach (array_keys($consent) as $key) {
        $expected = TIT_SIGNUP_LISTS[$key][0];
        if (($ids[$key] ?? null) !== $expected) return false;
        $response = wp_safe_remote_get($config['url'] . '/api/lists/' . $expected, $lookup);
        if (is_wp_error($response) || wp_remote_retrieve_response_code($response) !== 200) return false;
        $list = json_decode(wp_remote_retrieve_body($response), true)['data'] ?? null;
        if (($list['id'] ?? null) !== $expected || ($list['status'] ?? '') !== 'active'
            || ($list['optin'] ?? '') !== 'double' || ($list['type'] ?? '') !== 'public'
            || !wp_is_uuid($list['uuid'] ?? '')) return false;
        $uuids[$expected] = $list['uuid'];
    }
    if (count(array_unique($uuids)) !== count($consent)) return false;
    if (function_exists('tit_signup_listmonk_subscriber')) {
        $before = tit_signup_listmonk_subscriber($config, $email);
        if ($before !== null) {
            $existing_lists = array_column($before['lists'] ?? array(), 'id');
            // Only a new membership can authorize this request's preferences.
            $confirmation_lists = array_diff_key($uuids, array_fill_keys($existing_lists, true));
        }
    }
    $args['headers']['Content-Type'] = 'application/json';
    $args['body'] = wp_json_encode(array('email' => $email, 'list_uuids' => array_values($uuids)));
    $response = wp_safe_remote_post($config['url'] . '/api/public/subscription', $args);
    return !is_wp_error($response) && wp_remote_retrieve_response_code($response) === 200
        && (json_decode(wp_remote_retrieve_body($response), true)['data'] ?? false) === true;
}

function tit_signup_response($code, $status) {
    return new WP_REST_Response(array('code' => $code), $status, array('Cache-Control' => 'no-store, private'));
}

function tit_signup_submit($request) {
    global $wpdb;
    if (!tit_signup_ready()) return tit_signup_response('unavailable', 503);
    if (!$request->is_json_content_type() || strlen($request->get_body()) > 32768) {
        return tit_signup_response('invalid', 400);
    }
    $body = $request->get_json_params();
    $id = $body['id'] ?? '';
    $email = $body['email'] ?? '';
    $placement = $body['placement'] ?? '';
    $other = $body['other'] ?? array();
    if (!is_string($id) || !wp_is_uuid($id, 4) || !is_string($email) || strlen($email) > 190
        || !is_email($email) || !is_array($other) || !empty($body['website'])
        || (!in_array($placement, array('tracker', 'shortcode', 'legacy-shortcode', 'article', 'footer', 'header'), true)
            && !in_array($placement, TIT_SIGNUP_ROUTED_PLACEMENTS, true))
        || !is_string($body['version'] ?? null)
        || ($body['version'] !== TIT_SIGNUP_FORM_VERSION && !isset(TIT_SIGNUP_LEGACY_LABELS[$body['version']]))) {
        return tit_signup_response('invalid', 400);
    }
    $form_version = $body['version'];
    $email = strtolower($email);
    $choices = $body['consent'] ?? null;
    if ($choices === array()) return tit_signup_response('consent', 400);
    if (!is_array($choices) || count($choices) > count(TIT_SIGNUP_LISTS)) return tit_signup_response('invalid', 400);
    $consent = array();
    foreach ($choices as $key) {
        if (!is_string($key) || !isset(TIT_SIGNUP_LISTS[$key]) || isset($consent[$key])) {
            return tit_signup_response('invalid', 400);
        }
        $consent[$key] = $form_version === TIT_SIGNUP_FORM_VERSION
            ? TIT_SIGNUP_LISTS[$key][1] : TIT_SIGNUP_LEGACY_LABELS[$form_version][$key];
    }
    $options = tit_signup_options();
    $feedback = array();
    $preferences = array('frequency' => 'weekly', 'other' => array());
    foreach (array('place', 'industry', 'role') as $field) {
        $input = $body[$field] ?? null;
        if (!is_array($input) || ($input['value'] ?? '') === '') continue;
        $value = tit_signup_pick($input, $options, $field, $feedback);
        if ($value === null) return tit_signup_response('invalid', 400);
        $preferences[$field] = $value;
    }
    foreach ($other as $choice) {
        $value = tit_signup_pick($choice, $options, 'place', $feedback);
        if ($value === null) return tit_signup_response('invalid', 400);
        $preferences['other'][] = $value;
    }
    $preferences['other'] = array_values(array_unique($preferences['other']));
    // Keep suggestions separate from the pending preferences. The public
    // opt-in request carries only the email address and consented lists.
    $ip = tit_public_client_ip();
    $limits = array('s1:site' => 30, 's1:email:' . $email => 1);
    if ($ip !== null) $limits['s1:ip:' . $ip] = 5;
    tit_signup_install();
    if (get_option('tit_signup_schema') !== '1') return tit_signup_response('unavailable', 503);
    [$pending, $suggestions] = tit_signup_tables();
    $existing = $wpdb->get_var($wpdb->prepare("SELECT status FROM $pending WHERE request_id = %s AND email = %s", $id, $email));
    if ($existing) return $existing === 'pending' ? tit_signup_response('pending', 202) : tit_signup_response('requested', 200);
    foreach ($limits as $identity => $limit) {
        $retry = tit_public_limit_spend($identity, $limit);
        if ($retry !== 0) return tit_signup_response('unavailable', $retry < 0 ? 503 : 429);
    }
    $now = gmdate('Y-m-d H:i:s');
    if ($wpdb->query('START TRANSACTION') === false) return tit_signup_response('unavailable', 503);
    $saved = $wpdb->insert($pending, array('request_id' => $id, 'email' => $email, 'form_version' => $form_version,
        'placement' => $placement, 'consent' => wp_json_encode($consent), 'preferences' => wp_json_encode($preferences),
        'created_gmt' => $now, 'status' => 'pending'));
    foreach (array_unique($feedback, SORT_REGULAR) as $suggestion) {
        if ($saved === false) break;
        $saved = $wpdb->insert($suggestions, $suggestion + array('created_gmt' => $now));
    }
    if ($saved === false || $wpdb->query('COMMIT') === false) {
        $wpdb->query('ROLLBACK');
        return tit_signup_response('unavailable', 503);
    }
    if (function_exists('tit_signup_branded_confirm') && function_exists('alt_digest_signup')) {
        if (!tit_signup_branded_confirm($email, $consent)) return tit_signup_response('pending', 202);
        $wpdb->update($pending, array('status' => 'branded'), array('request_id' => $id));
        return tit_signup_response('requested', 200);
    }
    $confirmation_lists = array();
    if (!tit_signup_request_confirmation($email, $consent, $confirmation_lists)) return tit_signup_response('pending', 202);
    $status = 'requested';
    if ($confirmation_lists) {
        $preferences['confirmation_lists'] = $confirmation_lists;
        $status = 'awaiting';
    }
    $wpdb->update($pending, array('status' => $status, 'preferences' => wp_json_encode($preferences)), array('request_id' => $id));
    return tit_signup_response('requested', 200);
}

add_action('rest_api_init', function () {
    register_rest_route('talent/v1', '/signup-form', array('methods' => 'GET', 'callback' => function ($request) {
        $placement = $request->get_param('placement');
        if (!in_array($placement, array('header', 'footer'), true)
            && !in_array($placement, TIT_SIGNUP_ROUTED_PLACEMENTS, true)) $placement = 'tracker';
        $html = tit_signup_form($placement);
        return new WP_REST_Response(array('html' => $html), $html === '' ? 503 : 200);
    }, 'permission_callback' => '__return_true'));
    register_rest_route('talent/v1', '/signup', array('methods' => 'POST', 'callback' => 'tit_signup_submit',
        'permission_callback' => '__return_true'));
});

function tit_signup_export_personal_data($email, $page = 1) {
    global $wpdb;
    if (get_option('tit_signup_schema') !== '1') return array('data' => array(), 'done' => true);
    [$pending] = tit_signup_tables();
    $rows = $wpdb->get_results($wpdb->prepare("SELECT * FROM $pending WHERE email = %s
        ORDER BY request_id LIMIT 50 OFFSET %d", strtolower($email), max(0, $page - 1) * 50), ARRAY_A);
    $data = array();
    foreach ((array) $rows as $row) {
        $data[] = array('group_id' => 'tit-signup', 'group_label' => 'Newsletter signup requests',
            'item_id' => $row['request_id'], 'data' => array(
                array('name' => 'Date (UTC)', 'value' => $row['created_gmt']),
                array('name' => 'Form version', 'value' => $row['form_version']),
                array('name' => 'Placement', 'value' => $row['placement']),
                array('name' => 'Email choices', 'value' => implode('; ', json_decode($row['consent'], true) ?: array())),
                array('name' => 'Preferences', 'value' => $row['preferences']),
                array('name' => 'Confirmation request', 'value' => $row['status']),
            ));
    }
    return array('data' => $data, 'done' => count($data) < 50);
}

function tit_signup_erase_personal_data($email) {
    global $wpdb;
    $deleted = 0;
    if (get_option('tit_signup_schema') === '1') {
        [$pending] = tit_signup_tables();
        $deleted = $wpdb->delete($pending, array('email' => strtolower($email)));
    }
    return array('items_removed' => $deleted > 0, 'items_retained' => $deleted === false,
        'messages' => $deleted === false ? array('Newsletter signup requests could not be removed.') : array(), 'done' => true);
}
add_filter('wp_privacy_personal_data_exporters', function ($exporters) {
    $exporters['tit-signup'] = array('exporter_friendly_name' => 'Newsletter signup requests',
        'callback' => 'tit_signup_export_personal_data');
    return $exporters;
});
add_filter('wp_privacy_personal_data_erasers', function ($erasers) {
    $erasers['tit-signup'] = array('eraser_friendly_name' => 'Newsletter signup requests',
        'callback' => 'tit_signup_erase_personal_data');
    return $erasers;
});

// Reuse the public-rate-limit maintenance event for expired unsent requests.
add_action('tit_public_limit_cleanup', function () {
    global $wpdb;
    if (get_option('tit_signup_schema') !== '1') return;
    [$pending] = tit_signup_tables();
    $wpdb->query($wpdb->prepare("DELETE FROM $pending WHERE status = 'pending' AND created_gmt < %s",
        gmdate('Y-m-d H:i:s', time() - 30 * DAY_IN_SECONDS)));
});
