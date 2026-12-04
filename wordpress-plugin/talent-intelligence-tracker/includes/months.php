<?php
/** Read-only calendar-month pages and their quality-gated sitemap. */
if (!defined('ABSPATH')) exit;

const TIT_MONTH_PATH = 'talent-intelligence-tracker/month';
const TIT_MONTH_SITEMAP_PATH = 'talent-intelligence-tracker/month-sitemap.xml';
const TIT_MONTH_ROW_LIMIT = 50;

function tit_month_rewrites() {
    return array(
        '^' . TIT_MONTH_PATH . '/([0-9]{4}-[0-9]{2})/?$' => 'index.php?tit_month=$matches[1]',
        '^' . str_replace('.', '\\.', TIT_MONTH_SITEMAP_PATH) . '$' => 'index.php?tit_month_sitemap=1',
    );
}

add_action('init', function () {
    foreach (tit_month_rewrites() as $pattern => $target) add_rewrite_rule($pattern, $target, 'top');
});

function tit_month_query_vars($vars) {
    return array_merge($vars, array('tit_month', 'tit_month_sitemap'));
}
add_filter('query_vars', 'tit_month_query_vars');
add_filter('tit_route_needs_js', function ($needs) {
    return get_query_var('tit_month') ? false : $needs;
});
add_filter('redirect_canonical', function ($redirect) {
    return get_query_var('tit_month') || get_query_var('tit_month_sitemap') ? false : $redirect;
});

function tit_month_url($month) {
    return home_url('/' . TIT_MONTH_PATH . '/' . $month . '/');
}

function tit_month_sitemap_url() {
    return home_url('/' . TIT_MONTH_SITEMAP_PATH);
}

function tit_month_valid($month) {
    return is_string($month) && preg_match('/\A[0-9]{4}-(0[1-9]|1[0-2])\z/', $month)
        && substr($month, 0, 4) !== '0000' && $month <= substr(current_time('Y-m-d'), 0, 7);
}

/** Use the same source requirement for month pages and their archive links. */
function tit_month_source_where() {
    return "(LOWER(SUBSTR(source_url, 1, 7)) = 'http://' OR LOWER(SUBSTR(source_url, 1, 8)) = 'https://')";
}

function tit_month_where() {
    return 'is_current = 1 AND ' . tit_notable_where() . ' AND ' . tit_month_source_where();
}

function tit_month_rows($month) {
    if (!tit_month_valid($month)) return array();
    static $memo = array();
    if (isset($memo[$month])) return $memo[$month];

    $today = current_time('Y-m-d');
    $key = 'tit_month_rows_' . md5(TIT_VERSION . '|' . $today . '|' . $month);
    $cached = get_transient($key);
    if (is_array($cached)) return $memo[$month] = $cached;

    global $wpdb;
    $table = tit_table_name();
    $date = tit_signal_date_expr();
    $where = tit_month_where();
    $raising = tit_money_sum_expr();
    $start = $month . '-01';
    $end = min($today, gmdate('Y-m-t', strtotime($start . ' UTC')));
    $rows = $wpdb->get_results($wpdb->prepare(
        "SELECT row_id, {$date} AS signal_date, company, headline, summary, source_url, source_name,
                confidence, headcount, {$raising} AS funding_amount_usd
           FROM {$table}
          WHERE {$where} AND {$date} >= %s AND {$date} <= %s
          ORDER BY signal_date DESC, row_id DESC LIMIT %d", $start, $end, TIT_MONTH_ROW_LIMIT), ARRAY_A);
    if (!is_array($rows) || !empty($wpdb->last_error)) return array();
    set_transient($key, $rows, 300);
    return $memo[$month] = $rows;
}

function tit_month_archive() {
    $today = current_time('Y-m-d');
    $key = 'tit_month_archive_' . md5(TIT_VERSION . '|' . $today);
    $cached = get_transient($key);
    if (is_array($cached)) return $cached;

    global $wpdb;
    $table = tit_table_name();
    $date = tit_signal_date_expr();
    $where = tit_month_where();
    $rows = $wpdb->get_results($wpdb->prepare(
        "SELECT DISTINCT SUBSTR({$date}, 1, 7) AS month_key FROM {$table}
          WHERE {$where} AND {$date} <= %s ORDER BY month_key ASC", $today), ARRAY_A);
    if (!is_array($rows) || !empty($wpdb->last_error)) return array();
    $months = array_values(array_filter(array_column($rows, 'month_key'), 'tit_month_valid'));
    set_transient($key, $months, 300);
    return $months;
}

function tit_month_neighbors($month) {
    $months = tit_month_archive();
    $i = array_search($month, $months, true);
    return $i === false ? array() : array_values(array_filter(array($months[$i - 1] ?? '', $months[$i + 1] ?? '')));
}

/** Positive figures shown with their units, using the tracker’s company-raise definition. */
function tit_month_figures($row) {
    $figures = array();
    if ((int) $row['headcount'] > 0) $figures['headcount'] = (int) $row['headcount'];
    if ((int) $row['funding_amount_usd'] > 0) {
        $figures['usd'] = (int) $row['funding_amount_usd'];
    }
    return $figures;
}

/**
 * Index only with at least five distinct source URLs, 100 words of distinct
 * headline or summary text, and two distinct positive figures by unit and value.
 * All three are measured on the rows the reader sees. The intro, navigation,
 * repeated copy, and numbers inferred from dates or labels add nothing.
 */
function tit_month_meets_quality(array $rows) {
    if (count(array_unique(array_column($rows, 'source_url'))) < 5) return false;

    $copy = array();
    $figures = array();
    foreach ($rows as $row) {
        foreach (array($row['headline'], $row['summary']) as $text) {
            preg_match_all('/[\p{L}\p{M}]+/u', wp_strip_all_tags($text), $matches);
            $words = $matches[0];
            $copy[mb_strtolower(implode(' ', $words), 'UTF-8')] = count($words);
        }
        foreach (tit_month_figures($row) as $unit => $number) $figures[$unit . ':' . $number] = true;
    }
    return array_sum($copy) >= 100 && count($figures) >= 2;
}

/** Null is an unrelated request. An empty string is an invalid or empty month. */
function tit_month_current() {
    $month = get_query_var('tit_month');
    if ($month === '') return null;
    return tit_month_rows($month) ? $month : '';
}

function tit_month_label($month) {
    return gmdate('F Y', strtotime($month . '-01 UTC'));
}

function tit_month_heading($month) {
    return 'Talent Market Signals for ' . tit_month_label($month);
}

function tit_month_intro($month, array $rows) {
    $n = count($rows);
    $first = $rows[0];
    return sprintf('Explore %s sourced %s for %s. The latest listed update covers %s and comes from %s.',
        number_format_i18n($n), $n === 1 ? 'update' : 'updates', tit_month_label($month),
        $first['company'], $first['source_name']);
}

function tit_month_title($title) {
    $month = tit_month_current();
    return $month ? esc_html(tit_month_heading($month)) : $title;
}
add_filter('pre_get_document_title', 'tit_month_title');

function tit_month_head() {
    $month = tit_month_current();
    if (!$month) return;
    $rows = tit_month_rows($month);
    $url = tit_month_url($month);
    $intro = tit_month_intro($month, $rows);
    echo '<link rel="canonical" href="' . esc_url($url) . '" />' . "\n";
    if (function_exists('tit_head_description')) tit_head_description($intro);
    if (!tit_month_meets_quality($rows)) echo '<meta name="robots" content="noindex, follow" />' . "\n";

    $items = array();
    foreach ($rows as $i => $row) {
        $items[] = array('@type' => 'ListItem', 'position' => $i + 1,
                         'name' => $row['headline'], 'url' => $row['source_url']);
    }
    echo '<script type="application/ld+json">' . wp_json_encode(array(
        '@context' => 'https://schema.org',
        '@type' => 'CollectionPage', 'url' => $url,
        'name' => tit_month_heading($month), 'description' => $intro,
        'mainEntity' => array('@type' => 'ItemList', 'numberOfItems' => count($items), 'itemListElement' => $items),
    ), JSON_HEX_TAG | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE) . "</script>\n";
}
add_action('wp_head', 'tit_month_head', 1);

function tit_month_render($month, array $rows) {
    tit_render_header();
    ?>
    <div class="tit-wrap">
      <h1 data-tit-route-heading><?php echo esc_html(tit_month_heading($month)); ?></h1>
      <p><?php echo esc_html(tit_month_intro($month, $rows)); ?></p>
      <nav aria-label="Monthly archive">
        <ul>
          <li><a href="<?php echo esc_url(home_url('/talent-intelligence-tracker/')); ?>">Talent Intelligence Tracker</a></li>
          <li><a href="<?php echo esc_url(home_url('/talent-intelligence-tracker/press/#press-archive')); ?>">Monthly archive</a></li>
          <?php foreach (tit_month_neighbors($month) as $neighbor) : ?>
            <li><a href="<?php echo esc_url(tit_month_url($neighbor)); ?>"><?php echo esc_html(tit_month_label($neighbor)); ?></a></li>
          <?php endforeach; ?>
        </ul>
      </nav>
      <ol>
        <?php foreach ($rows as $row) :
          $figures = tit_month_figures($row); ?>
          <li>
            <h2><?php echo esc_html($row['headline']); ?></h2>
            <p><?php echo esc_html($row['company']); ?> ·
              <time datetime="<?php echo esc_attr($row['signal_date']); ?>"><?php echo esc_html($row['signal_date']); ?></time> ·
              <?php echo esc_html(ucfirst($row['confidence'])); ?></p>
            <?php if ($row['summary'] !== '') : ?><p><?php echo esc_html($row['summary']); ?></p><?php endif; ?>
            <?php if (isset($figures['headcount'])) : ?>
              <p>Reported headcount figure: <?php echo esc_html(number_format_i18n($figures['headcount'])); ?></p>
            <?php endif; ?>
            <?php if (isset($figures['usd'])) : ?>
              <p>Company raise (USD): $<?php echo esc_html(number_format_i18n($figures['usd'])); ?></p>
            <?php endif; ?>
            <p><a href="<?php echo esc_url($row['source_url'], array('http', 'https')); ?>"><?php echo esc_html($row['source_name']); ?></a></p>
          </li>
        <?php endforeach; ?>
      </ol>
    </div>
    <?php
    tit_render_footer('month');
}

function tit_month_sitemap_xml() {
    $xml = '<?xml version="1.0" encoding="UTF-8"?>' . "\n" . '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' . "\n";
    foreach (tit_month_archive() as $month) {
        if (!tit_month_meets_quality(tit_month_rows($month))) continue;
        $xml .= '<url><loc>' . esc_url(tit_month_url($month)) . '</loc></url>' . "\n";
    }
    return $xml . "</urlset>\n";
}

function tit_month_template() {
    if (get_query_var('tit_month_sitemap')) {
        status_header(200);
        header('Content-Type: application/xml; charset=UTF-8');
        header('X-Robots-Tag: noindex', true);
        echo tit_month_sitemap_xml();
        exit;
    }

    $month = tit_month_current();
    if ($month === null) return;
    global $wp_query;
    if ($month === '') {
        $wp_query->set_404();
        status_header(404);
        nocache_headers();
        return;
    }
    $wp_query->is_404 = false;
    status_header(200);
    $rows = tit_month_rows($month);
    if (!tit_month_meets_quality($rows)) header('X-Robots-Tag: noindex, follow', true);
    tit_month_render($month, $rows);
    exit;
}
add_action('template_redirect', 'tit_month_template', 9);
