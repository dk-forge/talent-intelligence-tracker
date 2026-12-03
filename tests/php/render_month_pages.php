<?php
/** Offline fixtures for the monthly archive and the sitemap that lists it. */
define('ABSPATH', __DIR__);
define('ARRAY_A', 'ARRAY_A');
define('TIT_VERSION', 'fixture');
$plugin = __DIR__ . '/../../wordpress-plugin/talent-intelligence-tracker/includes/';

function add_action($hook, $callback, $priority = 10) {}
function add_filter($hook, $callback, $priority = 10, $args = 1) {}
function add_shortcode($tag, $callback) {}
function home_url($path) { return 'https://example.test/blog' . $path; }
function get_query_var($name) { return $GLOBALS['query_vars'][$name] ?? ''; }
function esc_html($text) { return htmlspecialchars($text, ENT_QUOTES, 'UTF-8'); }
function esc_attr($text) { return esc_html($text); }
function esc_url($url) { return esc_html($url); }
function wp_strip_all_tags($text) { return strip_tags($text); }
function wp_json_encode($value, $flags = 0) { return json_encode($value, $flags); }
function get_transient($key) { return $GLOBALS['cache'][$key] ?? false; }
function set_transient($key, $value, $ttl) { $GLOBALS['cache'][$key] = $value; }
function tit_table_name() { return 'signals'; }
function tit_render_header() {}
function tit_render_footer($related) { echo tit_related_links_html($related); }
function number_format_i18n($number) { return number_format($number); }
function current_time($format) { return '2026-10-15'; }

require $plugin . 'shortcodes.php';
require $plugin . 'api.php';
require $plugin . 'months.php';
require $plugin . 'related_links.php';
require $plugin . 'sitemap_index.php';

class MonthFixtureDB {
    public $db;
    function __construct() { $this->db = new SQLite3(':memory:'); }
    function prepare($sql, ...$args) {
        return preg_replace_callback('/%[sd]/', function ($match) use (&$args) {
            $value = array_shift($args);
            return $match[0] === '%d' ? (int) $value : "'" . SQLite3::escapeString($value) . "'";
        }, $sql);
    }
    function get_results($sql, $format) {
        $cursor = $this->db->query($sql);
        if (!$cursor) throw new RuntimeException($this->db->lastErrorMsg());
        $rows = array();
        while ($row = $cursor->fetchArray(SQLITE3_ASSOC)) $rows[] = $row;
        return $rows;
    }
}

function check($condition, $message) {
    if (!$condition) throw new RuntimeException($message);
}

function seed($id, $date, $company, $headline, $summary, $url, $headcount = 0, $usd = 0,
              $basis = '', $current = 1, $materiality = 'high', $captured = '2026-09-10 12:00:00') {
    global $wpdb;
    $stmt = $wpdb->db->prepare('INSERT INTO signals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)');
    $values = array($id, $date, $captured, $company, $headline, $summary, $url, 'Fixture Registry',
                    'reported', $headcount, $usd, $basis, $current, $materiality);
    foreach ($values as $i => $value) $stmt->bindValue($i + 1, $value);
    $stmt->execute();
}

$wpdb = new MonthFixtureDB();
$wpdb->db->exec('CREATE TABLE signals (row_id INTEGER, published_date TEXT, captured_at TEXT,
    company TEXT, headline TEXT, summary TEXT, source_url TEXT, source_name TEXT, confidence TEXT,
    headcount INTEGER, funding_amount_usd INTEGER, money_basis TEXT, is_current INTEGER, materiality TEXT)');
$summaries = array(
    'The filing names the regional office that will run the training programme, the teams that will attend, and the staff responsible for delivery.',
    'The board named a new finance director after the annual meeting. The notice gives her start date and lists her previous roles at the firm.',
    'The company opened an assembly site and moved quality testing into the same building. The release identifies the local team that will manage the site.',
    'The filing gives the amount sold in a private placement and the date of the first sale. It also names the issuer and its directors.',
    'The company published the planned size of its service team. The update names the branch where those staff will work and explains which customers they will support.',
);
for ($i = 1; $i <= 5; $i++) {
    seed($i, $i === 1 ? null : '2026-09-' . (10 + $i), "Test Fixture $i", "September filing $i",
         $summaries[$i - 1],
         "https://example.test/filing/$i", $i === 5 ? 31 : 0, $i === 4 ? 730000 : 0, 'company_raise');
}
seed(6, '2026-08-31', 'August Fixture', 'August only', 'August source content.', 'https://example.test/august');
seed(7, '2026-10-01', 'October Fixture', 'October only', 'October source content.', 'https://example.test/october');
seed(8, '2026-09-30', 'Withdrawn Fixture', 'Superseded only', '', 'https://example.test/old', 99, 0, '', 0);
seed(9, '2026-09-30', 'Routine Fixture', 'Routine only', '', 'https://example.test/routine', 99, 0, '', 1, 'routine');
seed(10, '2026-09-30', 'Unsourced Fixture', 'Unsourced only', '', '', 99);
seed(11, '2026-11-01', 'Future Fixture', 'Future only', '', 'https://example.test/future', 99);
seed(12, '2026-09-30', 'Escaped <fixture>', 'Headline </script><b> text', 'Acquisition consideration.',
     'https://example.test/escaped?a=1&b=2', 0, 9000000, 'acquisition');
seed(13, '2026-10-16', 'Future Day Fixture', 'Future day in current month', '', 'https://example.test/future-day');
seed(14, '2026-09-30', 'Nonweb Fixture', 'Nonweb source only', '', 'ftp://example.test/other');

$month = '2026-09';
$rows = tit_month_rows($month);
switch ($argv[1]) {
case 'routing':
    check(isset(tit_month_rewrites()['^talent-intelligence-tracker/month/([0-9]{4}-[0-9]{2})/?$']), 'pretty month route');
    check(in_array('tit_month', tit_month_query_vars(array()), true), 'month query var');
    check(in_array('tit_month_sitemap', tit_month_query_vars(array()), true), 'sitemap query var');
    check(tit_month_current() === null, 'non-month request left alone');
    foreach (array('2026-13', '2026-07', '2026-11', '2026-9', array($month)) as $invalid) {
        $GLOBALS['query_vars']['tit_month'] = $invalid;
        check(tit_month_current() === '', 'malformed, future or empty month rejected');
    }
    $GLOBALS['query_vars']['tit_month'] = $month;
    check(tit_month_current() === $month, 'valid route resolves');
    check(tit_month_title('Theme title') === 'Talent Market Signals for September 2026', 'month-specific title');
    break;
case 'content':
    check(count($rows) === 6 && (int) end($rows)['row_id'] === 1, 'current sourced rows, published date first with capture fallback');
    ob_start();
    tit_month_render($month, $rows);
    $html = ob_get_clean();
    foreach (array('September 2026', '6 sourced updates', 'Test Fixture 1', 'Fixture Registry',
                   '$730,000', '31', 'a=1&amp;b=2', '&lt;/script&gt;', '/month/2026-08/',
                   '/month/2026-10/', '/talent-intelligence-tracker/"', '/talent-intelligence-tracker/sources/') as $fragment) {
        check(str_contains($html, $fragment), "rendered page missing $fragment");
    }
    foreach (array('August only', 'October only', 'Superseded only', 'Routine only', 'Unsourced only', 'Nonweb source only', '$9,000,000') as $fragment) {
        check(!str_contains($html, $fragment), "unrelated or excluded data appeared: $fragment");
    }
    $GLOBALS['query_vars']['tit_month'] = $month;
    ob_start();
    tit_month_head();
    $head = ob_get_clean();
    preg_match('~<script type="application/ld\+json">(.*?)</script>~s', $head, $match);
    $data = json_decode($match[1], true, 512, JSON_THROW_ON_ERROR);
    check($data['@type'] === 'CollectionPage' && $data['name'] === tit_month_heading($month), 'matching schema page');
    check(array_column($data['mainEntity']['itemListElement'], 'url') === array_column($rows, 'source_url'), 'schema lists the rendered sources');
    check(!str_contains($head, 'noindex'), 'eligible month head');
    check(tit_month_intro('2026-08', tit_month_rows('2026-08')) !== tit_month_intro($month, $rows), 'distinct intros');
    check(count(tit_month_rows('2026-10')) === 1, 'future dates within the current month are excluded');
    break;
case 'quality':
    check(tit_month_meets_quality($rows), 'thick fixture meets all thresholds');
    $same = $short = $no_figures = $rows;
    foreach ($same as &$row) $row['source_url'] = 'https://example.test/same';
    unset($row);
    foreach ($short as &$row) { $row['headline'] = 'Update'; $row['summary'] = str_repeat('Repeated words ', 5); }
    unset($row);
    foreach ($no_figures as &$row) { $row['headcount'] = 31; $row['funding_amount_usd'] = 0; }
    unset($row);
    check(!tit_month_meets_quality($same), 'duplicate sources fail');
    check(!tit_month_meets_quality($short), 'repeated short copy fails');
    check(!tit_month_meets_quality($no_figures), 'one distinct figure fails');
    $GLOBALS['query_vars']['tit_month'] = '2026-08';
    ob_start();
    tit_month_head();
    $head = ob_get_clean();
    check(str_contains($head, 'noindex, follow'), 'thin month emits noindex');
    break;
case 'sitemap':
    $xml = simplexml_load_string(tit_month_sitemap_xml());
    check(count($xml->url) === 1, 'fixture has one eligible month of three populated months');
    check((string) $xml->url[0]->loc === tit_month_url($month), 'eligible canonical URL');
    check(str_contains(tit_sitemap_index_entries(''), tit_month_sitemap_url()), 'sitemap is discoverable');
    check(tit_month_neighbors($month) === array('2026-08', '2026-10'), 'adjacent populated months');
    break;
default:
    throw new RuntimeException('Unknown test case');
}
