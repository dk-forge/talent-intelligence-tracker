<?php
/** Execute the real signup code with a local database and fake WordPress HTTP. */
define('ABSPATH', __DIR__);
define('TIT_PATH', __DIR__ . '/../../wordpress-plugin/talent-intelligence-tracker/');
define('TIT_URL', '/wordpress-plugin/talent-intelligence-tracker/');
define('TIT_VERSION', 'fixture');
define('ARRAY_A', 'ARRAY_A');
define('DAY_IN_SECONDS', 86400);
function add_action($name, $callback, ...$args) {
    if ($name === 'rest_api_init' && $callback instanceof Closure) $GLOBALS['rest_hooks'][] = $callback;
}
function register_rest_route($namespace, $path, $spec) { $GLOBALS['routes'][$path] = $spec['callback']; }
function add_filter(...$args) {}
function get_option($key, $default = false) {
    return $key === 'tit_signup_schema' ? '1' : ($GLOBALS['options'][$key] ?? $default);
}
function update_option($key, $value, $autoload = null) { $GLOBALS['options'][$key] = $value; }
function wp_parse_url($url, $component) { return parse_url($url, $component); }
function wp_json_encode($value) { return json_encode($value); }
function is_email($value) { return filter_var($value, FILTER_VALIDATE_EMAIL); }
function wp_is_uuid($id, $version = null) {
    return is_string($id) && preg_match('/^[0-9a-f]{8}-[0-9a-f]{4}-' . ($version ?: '[0-9a-f]') .
        '[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}$/iD', $id);
}
function sanitize_text_field($value) { return trim(strip_tags($value)); }
function wp_html_excerpt($value, $length, $tail) { return mb_substr($value, 0, $length); }
function esc_attr($value) { return htmlspecialchars($value, ENT_QUOTES, 'UTF-8'); }
function esc_html($value) { return esc_attr($value); }
function esc_url($value) { return esc_attr($value); }
function wp_unique_id($prefix) { static $counter = 0; return $prefix . ++$counter; }
function rest_url($path) { return '/wp-json/' . $path; }
function add_query_arg($query, $url) { return $url . '?' . http_build_query($query); }
function is_admin() { return false; }
function is_feed() { return false; }
function is_embed() { return false; }
function doing_filter($filter) { return false; }
function is_singular($type) { return $type === 'post' && empty($GLOBALS['tit_test_not_post']); }
function in_the_loop() { return true; }
function is_main_query() { return true; }
function tit_public_client_ip() { return '192.0.2.1'; }
function tit_public_limit_spend($identity, $limit) { return 0; }
function alt_listmonk_config() {
    return $GLOBALS['mode'] === 'unconfigured' ? null : array('url' => 'https://mail.example.test', 'user' => 'fixture', 'token' => 'fixture');
}
function alt_listmonk_list_ids() { return array('talent' => 16, 'layoff' => 9, 'articles' => 4); }
function is_wp_error($result) { return false; }
function wp_remote_retrieve_response_code($result) { return $result[0]; }
function wp_remote_retrieve_body($result) { return json_encode(array('data' => $result[1])); }
function wp_safe_remote_get($url, $args) {
    $path = parse_url($url, PHP_URL_PATH);
    $GLOBALS['calls'][] = array($path, null);
    if ($args['redirection'] !== 0 || !isset($args['headers']['Authorization'])) exit(2);
    $id = (int) basename($path);
    return array(200, array('id' => $id, 'status' => 'active', 'type' => 'public',
        'optin' => $GLOBALS['mode'] === 'single' ? 'single' : 'double', 'uuid' => sprintf('00000000-0000-4000-8000-%012d', $id)));
}
function wp_safe_remote_post($url, $args) {
    if (isset($args['headers']['Authorization']) || $args['redirection'] !== 0) exit(3);
    $GLOBALS['calls'][] = array(parse_url($url, PHP_URL_PATH), json_decode($args['body'], true));
    return $GLOBALS['mode'] === 'provider_error' ? array(500, false) : array(200, true);
}
function wp_safe_remote_request($url, $args) {
    if ($args['redirection'] !== 0 || !isset($args['headers']['Authorization'])) exit(4);
    $path = parse_url($url, PHP_URL_PATH);
    $body = isset($args['body']) ? json_decode($args['body'], true) : null;
    $GLOBALS['sync_calls'][] = array($args['method'], $path, $body);
    $subscriber = $GLOBALS['subscriber'];
    if ($args['method'] === 'GET') {
        parse_str(parse_url($url, PHP_URL_QUERY), $query);
        if ($query['search'] !== 'fixture@example.test') exit(5);
        return array(200, array('total' => (int) (bool) $subscriber, 'results' => $subscriber ? array($subscriber) : array()));
    }
    if ($subscriber['id'] !== (int) basename($path)) exit(6);
    if ($GLOBALS['patch_error']) return array(502, null);
    $subscriber['attribs'] = array_replace($subscriber['attribs'], $body['attribs']);
    $GLOBALS['subscriber'] = $subscriber;
    return array(200, $subscriber);
}
class WP_REST_Response {
    public function __construct(public $data, public $status, public $headers = array()) {}
}
class SignupRequest {
    public function __construct(private $payload) {}
    public function is_json_content_type() { return true; }
    public function get_body() { return json_encode($this->payload); }
    public function get_json_params() { return $this->payload; }
}
class SignupDB {
    public $prefix = 'wp_';
    public $last_error = '';
    private $db;
    public function __construct() {
        $this->db = new SQLite3(':memory:');
        $this->db->exec('CREATE TABLE wp_tit_signup_pending (request_id TEXT PRIMARY KEY, email TEXT, form_version TEXT,
            placement TEXT, consent TEXT, preferences TEXT, created_gmt TEXT, status TEXT)');
        $this->db->exec("CREATE TABLE alt_subs (id INTEGER, email TEXT)");
        $this->db->exec("INSERT INTO alt_subs VALUES (1, 'fixture@example.test')");
        $this->db->exec('CREATE TABLE wp_tit_signup_feedback (kind TEXT, suggestion TEXT, created_gmt TEXT)');
    }
    public function query($sql) { return $this->db->exec($sql === 'START TRANSACTION' ? 'BEGIN' : $sql); }
    public function prepare($sql, ...$args) {
        foreach ($args as $arg) $sql = preg_replace('/%[sd]/', "'" . SQLite3::escapeString($arg) . "'", $sql, 1);
        return $sql;
    }
    public function get_var($sql) { return $this->db->querySingle($sql); }
    public function get_results($sql, $format) {
        $this->last_error = '';
        $result = @$this->db->query($sql);
        if ($result === false) { $this->last_error = $this->db->lastErrorMsg(); return array(); }
        $rows = array();
        while ($row = $result->fetchArray(SQLITE3_ASSOC)) $rows[] = $row;
        return $rows;
    }
    public function insert($table, $row) {
        if ($GLOBALS['case'] === 'feedback_failure' && $table === 'wp_tit_signup_feedback') return false;
        $keys = implode(',', array_keys($row));
        $values = implode(',', array_map(fn($key) => ':' . $key, array_keys($row)));
        $query = $this->db->prepare("INSERT INTO $table ($keys) VALUES ($values)");
        foreach ($row as $key => $value) $query->bindValue(':' . $key, $value);
        return (bool) $query->execute();
    }
    public function update($table, $data, $where) {
        $sets = implode(', ', array_map(fn($field) => "$field = %s", array_keys($data)));
        return $this->query($this->prepare("UPDATE $table SET $sets WHERE request_id = %s",
            ...array_merge(array_values($data), array($where['request_id']))));
    }
    public function rows($table) {
        $result = $this->db->query("SELECT * FROM $table");
        $rows = array();
        while ($row = $result->fetchArray(SQLITE3_ASSOC)) $rows[] = $row;
        return $rows;
    }
}
require TIT_PATH . 'includes/locations.php';
require TIT_PATH . 'includes/signup.php';
require TIT_PATH . 'includes/signup-sync.php';
require TIT_PATH . 'includes/signup-branded.php';
require TIT_PATH . 'includes/signup-status.php';
$mails = array();
$alt_prefs = array();
function alt_subscribers_table() { return 'alt_subs'; }
function tit_owner_notify($subject, $body) { $GLOBALS['mails'][] = array('owner', '[Talent Intelligence Tracker] ' . $subject); return true; }
function set_transient($k, $v, $t) { $GLOBALS['options']['t_' . $k] = $v; }
function get_transient($k) { return $GLOBALS['options']['t_' . $k] ?? false; }
const MINUTE_IN_SECONDS = 60;
const HOUR_IN_SECONDS = 3600;
$case = $argv[1];
if ($case === 'render') {
    echo tit_signup_form('tracker'), tit_signup_form('footer');
    exit;
}
if ($case === 'placements') {
    $header = tit_signup_header('<header>Navigation</header>', array('attrs' => array('slug' => 'header')));
    $footer_html = '<footer><p><a class="atr-ft-cta" href="https://example.test/blog/ai-layoff-tracker/'
        . '?utm_source=blog&#038;utm_medium=footer&#038;utm_campaign=newsletter#alt-digest">Subscribe</a></p></footer>';
    $footer_block = array('attrs' => array('slug' => 'footer'));
    $on_post = tit_signup_footer($footer_html, $footer_block);
    $GLOBALS['tit_test_not_post'] = true;
    $footer = tit_signup_footer($footer_html, $footer_block);
    $GLOBALS['tit_test_not_post'] = false;
    $legacy = tit_signup_replace_shortcode(false, 'alt_digest_subscribe');
    $article = tit_signup_article('<p>Article</p>');
    $tracker = tit_signup_launcher('tracker');
    echo json_encode(array('header' => $header, 'footer' => $footer, 'footer_on_post' => $on_post, 'legacy' => $legacy, 'article' => $article,
        'with_shortcode' => tit_signup_article($legacy), 'tracker' => $tracker,
        'tracker_footer' => tit_signup_footer($footer_html, $footer_block)));
    exit;
}
if ($case === 'fragment') {
    echo json_encode(array('html' => tit_signup_form('tracker')));
    exit;
}
if ($case === 'revenue') {
    require TIT_PATH . 'includes/atr_signup_cta.php';
    $_SERVER['REQUEST_URI'] = $argv[2];
    echo json_encode(array('cta' => tit_atr_cta_line_html($argv[3]), 'signup' => tit_signup_launcher($argv[4])));
    exit;
}
if ($case === 'revenue_fragment') {
    foreach ($GLOBALS['rest_hooks'] as $hook) $hook();
    $request = new class($argv[2]) {
        public function __construct(private $placement) {}
        public function get_param($key) { return $key === 'placement' ? $this->placement : null; }
    };
    echo json_encode($GLOBALS['routes']['/signup-form']($request)->data);
    exit;
}
if ($case === 'browser') {
    echo '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">';
    echo '<link rel="stylesheet" href="', TIT_URL, 'assets/signup.css"><title>S1 signup fixture</title><body style="margin:0;padding:16px;background:#eef0ec">';
    echo tit_signup_launcher('tracker'), '<script src="', TIT_URL, 'assets/signup.js" defer></script></body></html>';
    exit;
}
$mode = $argv[3];
$calls = array();
$sync_calls = array();
$subscriber = array();
$patch_error = false;
$wpdb = new SignupDB();
$payload = array('id' => '00000000-0000-4000-8000-000000000001', 'email' => 'fixture@example.test',
    'version' => TIT_SIGNUP_FORM_VERSION, 'placement' => 'tracker', 'place' => array('value' => 'US'),
    'industry' => array('value' => 'technology'), 'role' => array('value' => 'engineering'),
    'consent' => json_decode($argv[2], true));
if ($case === 'feedback' || $case === 'feedback_failure') {
    $payload['place'] = array('value' => 'other', 'suggestion' => 'Lisbon');
    $payload['industry'] = array('value' => 'other', 'suggestion' => 'Agriculture');
    $payload['role'] = array('value' => 'other', 'suggestion' => 'Supervisor');
    $payload['other'] = array(array('value' => 'other', 'suggestion' => 'Madrid'), array('value' => 'GB'));
}
if (in_array($case, array('place', 'industry', 'role'), true)) $payload[$case] = array('value' => '');
if ($case === 'many_places' || $case === 'oversized') {
    foreach (array_slice(tit_locations()['cities'], 0, 101) as $city) {
        $payload['other'][] = array('value' => $city[0]);
    }
    if ($case === 'oversized') {
        $payload['other'][] = array('value' => 'other', 'suggestion' => str_repeat('x', 32768));
    }
}
if ($case === 'invalid_place') $payload['place'] = array('value' => 'city:Unlisted');
if ($case === 'missing_suggestion') $payload['place'] = array('value' => 'other');
if ($case === 'unknown') $payload['consent'][] = 'unlisted';
if ($case === 'form_version') $payload['version'] = 'stale';
if ($case === 'legacy_version') $payload['version'] = 's1-v1';
if ($case === 'revenue_submit') $payload['placement'] = $argv[4];
if (in_array($case, array('sync', 'already_confirmed', 'old_membership', 'wrong_list', 'sync_retry'), true)) {
    $payload['place'] = array('value' => 'DE');
    $payload['industry'] = array('value' => 'financial_services');
    $payload['role'] = array('value' => 'other', 'suggestion' => 'Private role');
    $payload['other'] = array(array('value' => 'JP'), array('value' => 'other', 'suggestion' => 'Private place'));
}
$fixture_subscriber = array('id' => 42, 'email' => $payload['email'], 'status' => 'enabled',
    'attribs' => array('unrelated' => 'keep'), 'lists' => array(
        array('id' => 16, 'uuid' => '00000000-0000-4000-8000-000000000016', 'optin' => 'double',
            'subscription_status' => 'confirmed', 'subscription_created_at' => gmdate(DATE_ATOM))));
if ($case === 'already_confirmed') $subscriber = $fixture_subscriber;
if (in_array($case, array('branded', 'branded_stuck'), true)) {
    $payload['place'] = array('value' => 'DE');
    if ($case === 'branded') {
        function alt_digest_signup($email, array $prefs) { $GLOBALS['alt_prefs'] = $prefs; return true; }
    } else {
        function alt_digest_signup($email, array $prefs) { return false; }
    }
}
if ($case === 'status') {
    global $wpdb;
    foreach ($GLOBALS['rest_hooks'] as $hook) $hook();
    $ages = array(array('pending', 60), array('pending', 3600), array('pending', 3 * 86400),
        array('pending', 9 * 86400), array('pending', 20 * 86400), array('branded', 30 * 86400), array('synced', 10));
    foreach ($ages as $i => [$status, $age]) {
        $wpdb->query("INSERT INTO wp_tit_signup_pending (request_id, email, form_version, placement, consent, preferences, created_gmt, status)
            VALUES ('id$i', 'secret$i@example.test', 'v', 'p', '{}', '{}', '" . gmdate('Y-m-d H:i:s', time() - $age) . "', '$status')");
    }
    if ($argv[2] ?? '' === 'broken') $wpdb->query('DROP TABLE wp_tit_signup_pending');
    $response = $GLOBALS['routes']['/signup-status']();
    echo json_encode(array('status' => $response->status, 'data' => $response->data, 'json' => json_encode($response->data)));
    exit;
}
$request = new SignupRequest($payload);
$response = tit_signup_submit($request);
$retry = $case === 'feedback' ? tit_signup_submit($request)->status : null;
if (in_array($case, array('sync', 'already_confirmed', 'old_membership', 'wrong_list', 'sync_retry'), true)) {
    $subscriber = $fixture_subscriber;
    $subscriber['lists'][0]['subscription_status'] = 'unconfirmed';
    tit_signup_sync_batch();
    $before_confirmation = $wpdb->rows('wp_tit_signup_pending')[0]['status'];
    $subscriber['lists'][0]['subscription_status'] = 'confirmed';
    if ($case === 'old_membership') $subscriber['lists'][0]['subscription_created_at'] = gmdate(DATE_ATOM, time() - 300);
    if ($case === 'wrong_list') $subscriber['lists'][0]['uuid'] = '00000000-0000-4000-8000-000000000009';
    if ($case === 'sync_retry') {
        $patch_error = true;
        tit_signup_sync_batch();
        $after_error = $wpdb->rows('wp_tit_signup_pending')[0]['status'];
        $patch_error = false;
    }
    tit_signup_sync_batch();
    tit_signup_sync_batch();
}
if ($case === 'branded') {
    $subscriber = $fixture_subscriber;
    tit_signup_branded_on_confirmed(1);
}
if ($case === 'branded_stuck') {
    $wpdb->query("UPDATE wp_tit_signup_pending SET created_gmt = '" . gmdate('Y-m-d H:i:s', time() - 3600) . "'");
    tit_signup_branded_watch();
    tit_signup_branded_watch();
}
echo json_encode(array('mails' => $mails, 'alt_prefs' => $alt_prefs, 'status' => $response->status, 'retry_status' => $retry, 'calls' => $calls,
    'sync_calls' => $sync_calls, 'attribs' => $subscriber['attribs'] ?? array(),
    'before_confirmation' => $before_confirmation ?? null, 'after_error' => $after_error ?? null,
    'rows' => $wpdb->rows('wp_tit_signup_pending'), 'feedback' => $wpdb->rows('wp_tit_signup_feedback')));
