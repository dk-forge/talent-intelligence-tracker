<?php
/** Execute the real signup code with a local database and fake WordPress HTTP. */
define('ABSPATH', __DIR__);
define('TIT_PATH', __DIR__ . '/../../wordpress-plugin/talent-intelligence-tracker/');
define('TIT_URL', '/wordpress-plugin/talent-intelligence-tracker/');
define('TIT_VERSION', 'fixture');
function add_action(...$args) {}
function add_filter(...$args) {}
function get_option($key) { return $key === 'tit_signup_schema' ? '1' : false; }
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
function add_query_arg($key, $value, $url) { return $url . '?' . $key . '=' . $value; }
function is_admin() { return false; }
function is_feed() { return false; }
function is_embed() { return false; }
function doing_filter($filter) { return false; }
function is_singular($type) { return $type === 'post'; }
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
class WP_REST_Response {
    public function __construct(public $data, public $status, public $headers) {}
}
class SignupRequest {
    public function __construct(private $payload) {}
    public function is_json_content_type() { return true; }
    public function get_body() { return json_encode($this->payload); }
    public function get_json_params() { return $this->payload; }
}
class SignupDB {
    public $prefix = 'wp_';
    private $db;
    public function __construct() {
        $this->db = new SQLite3(':memory:');
        $this->db->exec('CREATE TABLE wp_tit_signup_pending (request_id TEXT PRIMARY KEY, email TEXT, form_version TEXT,
            placement TEXT, consent TEXT, preferences TEXT, created_gmt TEXT, status TEXT)');
        $this->db->exec('CREATE TABLE wp_tit_signup_feedback (kind TEXT, suggestion TEXT, created_gmt TEXT)');
    }
    public function query($sql) { return $this->db->exec($sql === 'START TRANSACTION' ? 'BEGIN' : $sql); }
    public function prepare($sql, ...$args) {
        foreach ($args as $arg) $sql = preg_replace('/%s/', "'" . SQLite3::escapeString($arg) . "'", $sql, 1);
        return $sql;
    }
    public function get_var($sql) { return $this->db->querySingle($sql); }
    public function insert($table, $row) {
        if ($GLOBALS['case'] === 'feedback_failure' && $table === 'wp_tit_signup_feedback') return false;
        $keys = implode(',', array_keys($row));
        $values = implode(',', array_map(fn($key) => ':' . $key, array_keys($row)));
        $query = $this->db->prepare("INSERT INTO $table ($keys) VALUES ($values)");
        foreach ($row as $key => $value) $query->bindValue(':' . $key, $value);
        return (bool) $query->execute();
    }
    public function update($table, $data, $where) {
        return $this->query($this->prepare("UPDATE $table SET status = %s WHERE request_id = %s", $data['status'], $where['request_id']));
    }
    public function rows($table) {
        $result = $this->db->query("SELECT * FROM $table");
        $rows = array();
        while ($row = $result->fetchArray(SQLITE3_ASSOC)) $rows[] = $row;
        return $rows;
    }
}
require TIT_PATH . 'includes/signup.php';
$case = $argv[1];
if ($case === 'render') {
    echo tit_signup_form('tracker'), tit_signup_form('footer');
    exit;
}
if ($case === 'placements') {
    $header = tit_signup_header('<header>Navigation</header>', array('attrs' => array('slug' => 'header')));
    $footer = tit_signup_footer('<footer><p><a class="atr-ft-cta" href="https://example.test/blog/webinars?utm_campaign=newsletter">Subscribe</a></p></footer>',
        array('attrs' => array('slug' => 'footer')));
    $legacy = tit_signup_replace_shortcode(false, 'alt_digest_subscribe');
    $article = tit_signup_article('<p>Article</p>');
    echo json_encode(array('header' => $header, 'footer' => $footer, 'legacy' => $legacy, 'article' => $article,
        'with_shortcode' => tit_signup_article($legacy), 'tracker' => tit_signup_launcher('tracker')));
    exit;
}
if ($case === 'fragment') {
    echo json_encode(array('html' => tit_signup_form('tracker')));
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
if ($case === 'invalid_place') $payload['place'] = array('value' => 'city:Unlisted');
if ($case === 'missing_suggestion') $payload['place'] = array('value' => 'other');
if ($case === 'unknown') $payload['consent'][] = 'unlisted';
if ($case === 'form_version') $payload['version'] = 'stale';
$request = new SignupRequest($payload);
$response = tit_signup_submit($request);
$retry = $case === 'feedback' ? tit_signup_submit($request)->status : null;
echo json_encode(array('status' => $response->status, 'retry_status' => $retry, 'calls' => $calls,
    'rows' => $wpdb->rows('wp_tit_signup_pending'), 'feedback' => $wpdb->rows('wp_tit_signup_feedback')));
