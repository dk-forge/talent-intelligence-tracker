<?php
/** Public, read-only views of the private weekly hiring edition bundle. */
if (!defined('ABSPATH')) exit;

function tit_hiring_base_path() {
    return '/talent-intelligence-tracker/hiring/';
}

function tit_hiring_bundle() {
    static $bundle = null;
    if ($bundle !== null) return $bundle;
    $bundle = array();
    // The operator points at one atomically replaced file outside the web root.
    if (!defined('TIT_HIRING_PAGES_FILE') || !is_readable(TIT_HIRING_PAGES_FILE)) return $bundle;
    $data = json_decode((string) file_get_contents(TIT_HIRING_PAGES_FILE), true);
    if (!is_array($data) || ($data['version'] ?? null) !== 1 || !is_array($data['pages'] ?? null)
        || ($data['base_url'] ?? '') !== home_url(tit_hiring_base_path())) return $bundle;
    $bundle = $data['pages'];
    return $bundle;
}

function tit_hiring_indexable($page, $now) {
    $observed = strtotime($page['as_of'] ?? '');
    return ($page['reasons'] ?? null) === array() && $observed !== false
        && $now >= $observed && $now - $observed < 7 * 86400;
}

function tit_hiring_sitemap_url() {
    return home_url(tit_hiring_base_path() . 'sitemap.xml');
}

function tit_hiring_sitemap_xml($now) {
    $base = home_url(tit_hiring_base_path());
    $xml = '<?xml version="1.0" encoding="UTF-8"?>' . "\n"
        . '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' . "\n";
    foreach (tit_hiring_bundle() as $path => $page) {
        if (!tit_hiring_indexable($page, $now)) continue;
        $loc = htmlspecialchars($base . $path, ENT_XML1 | ENT_QUOTES, 'UTF-8');
        $modified = htmlspecialchars($page['as_of'], ENT_XML1 | ENT_QUOTES, 'UTF-8');
        $xml .= '<url><loc>' . $loc . '</loc><lastmod>' . $modified . "</lastmod></url>\n";
    }
    return $xml . "</urlset>\n";
}

function tit_hiring_llms_entries() {
    $base = home_url(tit_hiring_base_path());
    $lines = '';
    foreach (tit_hiring_bundle() as $path => $page) {
        $title = str_replace(array('\\', '[', ']'), array('\\\\', '\\[', '\\]'), $page['title']);
        $lines .= '- [' . $title . '](' . $base . rtrim($path, '/') . ".md)\n";
    }
    return $lines === '' ? '' : "\n## Hiring editions\n" . $lines;
}

function tit_hiring_response($uri, $now) {
    $base = (string) parse_url(home_url(tit_hiring_base_path()), PHP_URL_PATH);
    $path = (string) parse_url((string) $uri, PHP_URL_PATH);
    if (strpos($path, $base) !== 0) return null;
    $key = substr($path, strlen($base));
    if ($key === 'sitemap.xml' && tit_hiring_bundle()) {
        return array('status' => 200, 'type' => 'application/xml', 'noindex' => true,
                     'body' => tit_hiring_sitemap_xml($now));
    }
    $markdown = substr($key, -3) === '.md';
    if ($markdown) $key = substr($key, 0, -3) . '/';
    $page = tit_hiring_bundle()[$key] ?? null;
    if ($page === null) {
        return array('status' => 404, 'type' => 'text/plain', 'noindex' => true,
                     'body' => "Hiring edition unavailable.\n");
    }
    if ($markdown) {
        return array('status' => 200, 'type' => 'text/markdown', 'noindex' => true,
                     'body' => $page['markdown'], 'canonical' => home_url(tit_hiring_base_path() . $key));
    }
    $noindex = !tit_hiring_indexable($page, $now);
    $html = $noindex
        ? str_replace('<meta name="robots" content="index, follow">',
                      '<meta name="robots" content="noindex, follow">', $page['html'])
        : $page['html'];
    return array('status' => 200, 'type' => 'text/html', 'noindex' => $noindex, 'body' => $html);
}

function tit_serve_hiring_pages() {
    $response = tit_hiring_response($_SERVER['REQUEST_URI'] ?? '', time());
    if ($response === null) return;
    status_header($response['status']);
    // Re-evaluate the seven-day cutoff on every request.
    nocache_headers();
    header('Content-Type: ' . $response['type'] . '; charset=utf-8');
    if ($response['noindex']) header('X-Robots-Tag: noindex, follow', true);
    if (isset($response['canonical'])) header('Link: <' . $response['canonical'] . '>; rel="canonical"');
    if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'HEAD') echo $response['body'];
    exit;
}
add_action('init', 'tit_serve_hiring_pages', -1);
