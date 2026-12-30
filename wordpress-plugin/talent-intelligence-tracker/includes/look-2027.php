<?php
/**
 * The 2027 look for the tracker hub. Approved by the owner on 28 Dec 2026, so ON by default.
 *
 * One switch, and it is the rollback: set the option `tit_look_2027` to 'off' and the hub
 * returns to today's design at once (?look=2027 still previews it). Otherwise class
 * `tit-look-2027` goes on <body> and assets/look-2027.css loads. The look changes
 * presentation only, reads no data and sets nothing.
 *
 * Colours, type and radii come from the home-v5 drawing (the same tokens the layoff
 * tracker uses). Numbers are never typed here: every figure on the page is the live one.
 */

if (!defined('ABSPATH')) exit;

/** Only the hub page, the one that carries the dashboard shortcode. Generated pages keep today's design. */
function tit_look_2027_is_hub_page() {
    if (!is_singular()) return false;
    $content = (string) get_post_field('post_content', get_queried_object_id());
    return strpos($content, '[talent_intelligence_dashboard') !== false;
}

function tit_look_2027_on() {
    if (!tit_look_2027_is_hub_page()) return false;
    if (get_option('tit_look_2027', 'on') !== 'off') return true;
    return isset($_GET['look']) && $_GET['look'] === '2027'; // phpcs:ignore WordPress.Security.NonceVerification
}

function tit_look_2027_body_class($classes) {
    if (tit_look_2027_on()) $classes[] = 'tit-look-2027';
    return $classes;
}
add_filter('body_class', 'tit_look_2027_body_class');

function tit_look_2027_enqueue() {
    if (is_admin() || !tit_look_2027_on()) return;
    $rel = 'assets/look-2027.css';
    $t = @filemtime(TIT_PATH . $rel);
    wp_enqueue_style('tit-look-2027', TIT_URL . $rel, array('tit-dashboard'), TIT_VERSION . ($t ? '.' . $t : ''));
}
add_action('wp_enqueue_scripts', 'tit_look_2027_enqueue', 40);

/**
 * The four number cards under the hub intro, from the SAME live facts the intro sentence
 * is built from (tit_page_faq_facts), so a card can never disagree with the sentence above
 * it. A card whose figure cannot be read is left out; nothing is typed here.
 * Pure: takes the facts, returns the HTML or ''.
 */
function tit_look_2027_tiles_html($f) {
    $n = (int) ($f['upd_y'] ?? 0);
    $e = (int) ($f['emp_y'] ?? 0);
    $v = (int) ($f['ver_y'] ?? 0);
    $y = (int) ($f['y'] ?? 0);
    if ($n <= 0) return '';
    $cards = array();
    $cards[] = array(number_format($n), 'hiring updates in ' . $y);
    if ($e > 0) $cards[] = array(number_format($e), 'employers');
    if ($v > 0) {
        $cards[] = array(number_format($v), 'from primary sources');
        $cards[] = array(number_format(100 * $v / $n, 1) . '%', 'of updates are primary-sourced');
    }
    $html = '<div class="tit-look-stats" role="group" data-src-scope aria-label="Key numbers for ' . esc_attr((string) $y) . '">'
          . (function_exists('tit_source_line_html') ? tit_source_line_html() : '');
    foreach ($cards as $c) {
        $html .= '<div class="tit-look-stat"><span class="tit-look-n">' . esc_html($c[0]) . '</span><span class="tit-look-l">' . esc_html($c[1]) . '</span></div>';
    }
    return $html . '</div>';
}

/** Put the cards right after the first intro paragraph, on the hub only. */
function tit_look_2027_add_tiles($content) {
    if (!tit_look_2027_on() || !in_the_loop() || !is_main_query()) return $content;
    if (!function_exists('tit_page_faq_facts')) return $content;
    $tiles = tit_look_2027_tiles_html(tit_page_faq_facts());
    if ($tiles === '') return $content;
    return preg_replace_callback('#<p class="tit-page-intro">(.*?)</p>#s', function ($m) use ($tiles) {
        return '<p class="tit-page-intro">' . tit_look_2027_first_sentence($m[1]) . '</p>' . $tiles;
    }, $content, 1);
}

/** Pure: the text up to the end of its first sentence. The cards under it carry the numbers
 *  the other sentences repeated, and the FAQ further down still states the year's total. */
function tit_look_2027_first_sentence($text) {
    return preg_match('/^.*?[.!?](?=\s|$)/s', $text, $m) ? $m[0] : $text;
}
add_filter('the_content', 'tit_look_2027_add_tiles', 20);
