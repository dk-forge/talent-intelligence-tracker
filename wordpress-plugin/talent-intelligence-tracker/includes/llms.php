<?php
/**
 * /blog/talent-intelligence-tracker/llms.txt: this tracker's own llms.txt
 * The site-wide file is handled separately. This route points readers and
 * crawlers to the live tracker for current data and to its methodology.
 *
 * Runs at init priority -1, before the layoff tracker's catch-all at 0.
 * Guard: tests/test_llms_txt.py.
 */
if (!defined('ABSPATH')) exit;

/**
 * PURE. The tracker's quotable figures as plain sentences, each opening with
 * its "as of" date. Used by the hub's "Key numbers" block.
 * Empty when the corpus is empty.
 */
/** The one "Source: how we count" line for totals the tracker computes itself. */
if (!function_exists('tit_source_line_html')) {
    function tit_source_line_html() {
        return '<p class="tit-src-how-line">Source: <a class="src-how" href="'
            . esc_url(home_url('/talent-intelligence-tracker/' . 'methodology/'))
            . '">how we count</a></p>';
    }
}

function tit_key_number_lines(array $facts) {
    return array_values(tit_key_number_map($facts));
}

// Optional figures can disappear. Their links must never shift to another statistic.
function tit_key_number_map(array $facts) {
    $total = (int) ($facts['notable'] ?? 0);
    $asof  = substr((string) ($facts['newest_run'] ?? ''), 0, 10);
    if ($total <= 0 || $asof === '') return array();
    $lines = array();
    // view_lo/view_hi: the notable set's own bounds, the range the hub prints
    // beside this count (span_* covers routine filings too).
    $lo = substr((string) ($facts['view_lo'] ?? ''), 0, 10);
    $hi = substr((string) ($facts['view_hi'] ?? ''), 0, 10);
    $span = ($lo !== '' && $hi !== '') ? " dated $lo to $hi" : '';
    $lines['signals'] = "As of $asof, the Talent Intelligence Tracker by AskTheRecruiter.com holds "
             . number_format($total) . " sourced employer signals$span.";
    $companies = (int) ($facts['companies'] ?? 0);
    $countries = (int) ($facts['countries'] ?? 0);
    if ($companies > 0 && $countries > 0) {
        // "Records from N countries", never "covering": the hub's own wording,
        // because measured coverage varies by country.
        $lines['reach'] = "As of $asof, those signals name " . number_format($companies) . " employers, with records from "
                 . number_format($countries) . " countries. Measured coverage varies by country. "
                 . "When a record lacks a country, the tracker uses the employer’s headquarters country if available. "
                 . "Actual hiring locations may differ from headquarters.";
    }
    $share = function_exists('tit_primary_source_share')
        ? tit_primary_source_share($facts['verified'] ?? 0, $total) : null;
    if ($share !== null) {
        // The hub prints this share; /sources/ does not.
        $lines['primary'] = "As of $asof, at least $share% of them link a primary source "
                 . "(a filing, register entry or official announcement).";
    }
    return $lines;
}

/** Share the same dated breakdown and source filters in HTML and plain text. */
function tit_quarter_hiring_evidence(array $facts) {
    $q = $facts['quarter_hiring'] ?? array();
    if (($q['total'] ?? 0) <= 0) return array();
    $url = rest_url('talent/v1/query') . '?direction=hiring&since=' . $q['start']
         . '&until=' . $q['through'] . '&detail=notable&per_page=200';
    $text = number_format($q['total']) . ($q['total'] === 1 ? ' hiring update' : ' hiring updates')
          . ' from ' . $q['start'] . ' through ' . $q['through'] . ' in the default view. ';
    foreach (array('city', 'country') as $field) {
        $reported = $q[$field];
        $hq = $q['hq_' . $field];
        $text .= ucfirst($field) . ': ' . number_format($reported) . ' reported, '
               . number_format($hq) . ' headquarters only, '
               . number_format($q['total'] - $reported - $hq) . ' unknown. ';
    }
    $text .= 'These counts describe updates. Headquarters may differ from the hiring location.';
    return array('text' => $text, 'url' => $url,
                 'cite' => home_url('/talent-intelligence-tracker/#tit-quarter-hiring'));
}

/**
 * The hub's "Key numbers" block: the same sentences as llms.txt, visible,
 * dated, and in the DOM for crawlers and answer engines (todo#1881 item 10).
 */
function tit_key_numbers_html(array $facts) {
    $lines = tit_key_number_map($facts);
    if (!$lines) return '';
    $asof = substr((string) ($facts['newest_run'] ?? ''), 0, 10);
    $ts = strtotime($asof . ' 00:00:00 UTC');
    $label = $ts ? gmdate('F j, Y', $ts) : $asof;
    $out = '<section class="tit-wrap tit-key-numbers" aria-labelledby="tit-key-numbers-h" data-own-totals>'
         . '<h2 id="tit-key-numbers-h">Key numbers (updated <time datetime="' . esc_attr($asof) . '">'
         . esc_html($label) . '</time>)</h2>' . tit_source_line_html() . '<ul>';
    $labels = array('signals' => 'Link to signal count', 'reach' => 'Link to coverage figures',
                    'primary' => 'Link to primary source share');
    foreach ($lines as $key => $line) {
        $id = 'tit-figure-' . $key;
        $out .= '<li id="' . esc_attr($id) . '">' . esc_html($line)
              . ' <a href="' . esc_url(home_url('/talent-intelligence-tracker/#' . $id))
              . '">' . esc_html($labels[$key]) . '</a></li>';
    }
    $quarter = tit_quarter_hiring_evidence($facts);
    if ($quarter) {
        $out .= '<li id="tit-quarter-hiring">' . esc_html($quarter['text'])
              . ' <a href="' . esc_url($quarter['url']) . '">Hiring updates and sources (first page)</a>'
              . ' <a href="' . esc_url($quarter['cite']) . '">Link to quarterly hiring figures</a></li>';
    }
    $out .= '</ul><p>Cite as: "According to the Talent Intelligence Tracker by AskTheRecruiter.com." '
          . '<a href="' . esc_url(home_url('/talent-intelligence-tracker/press/')) . '">Press page</a></p></section>';
    return $out;
}

/** The tracker map contains durable links. The hub carries current figures. */
function tit_llms_txt_content() {
    $hub = home_url('/talent-intelligence-tracker/');
    $out  = "# Talent Intelligence Tracker (AskTheRecruiter.com)\n\n";
    $out .= "> A source-linked record of hiring, funding, leadership and pay signals from employers. "
          . "Each record links to the document behind it. The data is available under a Creative Commons Attribution licence.\n\n";
    $out .= "## Key pages\n";
    $out .= "- [Live tracker]($hub): Current entries and links to source documents.\n";
    $out .= "- [Methodology]({$hub}methodology/): How signals are collected, checked and corrected.\n";
    $out .= "- [Places and topics]({$hub}places/): Browse the public landing pages.\n";
    $out .= "- [Sources]({$hub}sources/): Documents and feeds used by the tracker.\n";
    $out .= "- [Recall]({$hub}recall/): How the tracker measures coverage.\n";
    $out .= "- [Corrections]({$hub}corrections/): Changes to published records.\n";
    $out .= "- [Report a data issue](" . home_url('/contact/') . "): Name the update you want us to check.\n\n";
    $out .= "## Current figures and data\n";
    $out .= "- [Full version with dated key numbers]({$hub}llms-full.txt): The same map plus the public API and today's totals, each with its as-of date.\n";
    $out .= "\n";
    $out .= "## How to cite\n";
    $out .= "Attribute to the Talent Intelligence Tracker by AskTheRecruiter.com. "
          . "Link to the relevant tracker page and give the date you accessed it.\n";
    if (function_exists('tit_hiring_llms_entries')) $out .= tit_hiring_llms_entries();
    return $out;
}

/** PURE. Is this request path this tracker's llms.txt? */
function tit_llms_is_request($uri, $full = false) {
    $path = (string) parse_url((string) $uri, PHP_URL_PATH);
    $base = (string) parse_url(home_url('/talent-intelligence-tracker/'), PHP_URL_PATH);
    return rtrim($path, '/') === $base . ($full ? 'llms-full.txt' : 'llms.txt');
}

function tit_serve_llms_txt() {
    $uri = $_SERVER['REQUEST_URI'] ?? '';
    $full = tit_llms_is_request($uri, true);
    if (!$full && !tit_llms_is_request($uri)) return;
    header('Content-Type: text/plain; charset=utf-8');
    header('X-Robots-Tag: noindex');
    $out = tit_llms_txt_content();
    if ($full) {
        $out .= "\n## Using the data\n";
        $out .= "Count employer signals separately from job openings and people hired.\n";
        $out .= "Public API: " . rest_url('talent/v1/') . "\n";
        $facts = tit_dashboard_facts(tit_table_name());
        $lines = tit_key_number_lines($facts);
        if ($lines) {
            $out .= "\n## Key numbers\n";
            foreach ($lines as $line) $out .= "- $line\n";
            $out .= "Source: " . home_url('/talent-intelligence-tracker/#tit-key-numbers-h') . "\n";
            $quarter = tit_quarter_hiring_evidence($facts);
            if ($quarter) {
                $out .= "\n## Quarterly hiring\n" . $quarter['text'] . "\n";
                $out .= "Cite these figures: " . $quarter['cite'] . "\n";
                $out .= "Hiring updates and sources (first page): " . $quarter['url'] . "\n";
            }
        }
    }
    echo $out;
    exit;
}
add_action('init', 'tit_serve_llms_txt', -1);
