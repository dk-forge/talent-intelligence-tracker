<?php
/** The indexing floor for generated profiles and roundups. */
if (!defined('ABSPATH')) exit;

const TIT_GENERATED_MIN_ENTRIES = 3;
const TIT_GENERATED_MIN_WORDS = 12;
const TIT_GENERATED_MIN_FIGURES = 2;

/** Score only sourced entries, their visible text, and figures shown on the page. */
function tit_generated_page_indexable(array $entries, array $text_fields, array $figures) {
    $documents = array();
    $words = array();
    foreach ($entries as $entry) {
        $url = trim((string) ($entry['source_url'] ?? ''));
        if ($url === '') continue;
        $documents[$url] = true;
        foreach ($text_fields as $field) {
            $text = (string) ($entry[$field] ?? '');
            $text = function_exists('mb_strtolower') ? mb_strtolower($text, 'UTF-8') : strtolower($text);
            preg_match_all('/[\p{L}\p{M}]+/u', $text, $matches);
            foreach ($matches[0] as $word) $words[$word] = true;
        }
    }

    $values = array();
    foreach ($figures as $figure) {
        if (is_numeric($figure) && (float) $figure > 0) $values[(string) (float) $figure] = true;
    }
    return count($documents) >= TIT_GENERATED_MIN_ENTRIES
        && count($words) >= TIT_GENERATED_MIN_WORDS
        && count($values) >= TIT_GENERATED_MIN_FIGURES;
}

/** Fetch the same bounded lists used on individual pages, in batches for a sitemap. */
function tit_generated_recent_by_page(array $queries) {
    global $wpdb;
    $pages = array();
    foreach (array_chunk($queries, 40, true) as $batch) {
        $selects = array();
        foreach ($batch as $id => $query) {
            $selects[] = 'SELECT ' . (int) $id . " AS quality_page, recent.* FROM ({$query}) AS recent";
        }
        $rows = $wpdb->get_results(implode(' UNION ALL ', $selects), ARRAY_A);
        if (!is_array($rows) || !empty($wpdb->last_error)) return null;
        foreach ($rows as $row) {
            $pages[$row['quality_page']][] = $row;
        }
    }
    return $pages;
}
