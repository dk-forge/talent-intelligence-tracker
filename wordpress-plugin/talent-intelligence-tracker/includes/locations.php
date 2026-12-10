<?php
/**
 * One place hierarchy: city -> metro -> state or province -> country -> world region.
 * Source of truth: dk-forge/asktherecruiter-sandbox shared/locations/ (GeoNames, CC BY 4.0).
 * assets/locations.v1.json is a byte-identical copy; tests pin its sha256.
 */
if (!defined('ABSPATH')) exit;

function tit_locations() {
    static $data;
    if ($data === null) {
        $file = TIT_PATH . 'assets/locations.v1.json';
        $data = is_readable($file) ? json_decode(file_get_contents($file), true) : null;
        if (!is_array($data) || empty($data['cities'])) {
            $data = array('cities' => array(), 'metros' => array(), 'admin' => array(), 'countries' => array(), 'legacy' => array(), 'regions' => array());
        } else {
            $rows = array();
            foreach ($data['cities'] as $row) $rows[$row[0]] = $row;
            $data['cities'] = $rows;
        }
    }
    return $data;
}

/** City, metro, state, country and world region for a place ID, or null when unknown. */
function tit_locations_resolve($place) {
    if (!is_string($place) || $place === '') return null;
    $d = tit_locations();
    $place = $d['legacy'][$place] ?? $place;
    $out = array('place' => $place, 'city' => '', 'metro' => '', 'state' => '', 'country' => '', 'region' => '');
    if (isset($d['cities'][$place])) {
        $row = $d['cities'][$place];
        $out['city'] = $place; $out['metro'] = $row[5]; $out['state'] = $row[3]; $out['country'] = $row[2];
    } elseif (isset($d['metros'][$place])) {
        $out['metro'] = $place; $out['state'] = $d['metros'][$place]['a']; $out['country'] = $d['metros'][$place]['c'];
    } elseif (isset($d['admin'][$place])) {
        $out['state'] = $place; $out['country'] = $d['admin'][$place]['c'];
    } elseif (isset($d['countries'][$place])) {
        $out['country'] = $place;
    } else {
        return null;
    }
    $out['region'] = $d['countries'][$out['country']]['r'] ?? '';
    return $out;
}

/** Most specific first: the levels a digest may fall back through. */
function tit_locations_chain($place) {
    $r = tit_locations_resolve($place);
    return $r ? array_values(array_filter(array($r['city'], $r['metro'], $r['state'], $r['country'], $r['region']))) : array();
}
