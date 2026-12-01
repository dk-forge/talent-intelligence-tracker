<?php
/**
 * OPEN ROLES NOW: counts, and a few role titles that link STRAIGHT to the
 * employer's own apply page. Owner rulings 2026-11-12 (no public job listings)
 * and 2026-11-13 ("yes, employer links").
 *
 * Three things this file never does, each a ruling and each tested:
 *  1. It never makes a job page on our site. Every role link is the employer's
 *     own Greenhouse, Ashby or Lever posting, https, and never our host.
 *  2. It never emits schema.org JobPosting markup. That would make these
 *     listings in Google's eyes, which is the line the owner drew.
 *  3. It never shows a stale role. The snapshot is replaced whole on every
 *     daily publish (open_roles.py), and anything older than
 *     TIT_OPEN_ROLES_MAX_AGE_H hides every block rather than showing yesterday.
 *
 * Data arrives on a keyed POST from open_roles.py, run by
 * collect-structured.yml straight after the daily ats_boards collection. There
 * is no shipped seed on purpose: a seed is by definition stale.
 *
 * Two readers:
 *   tit_open_roles_company_block($company_key)   the company page block
 *   tit_open_roles_email_section($freq, $args)   the "Open roles now" email
 *       section, called in-process by the sibling's digest composer, the same
 *       way it already calls tit_follow_rows(). There is NO public GET route:
 *       a public feed of roles by country is a listings feed.
 */
if (!defined('ABSPATH')) exit;

if (!defined('TIT_OPEN_ROLES_MAX_AGE_H')) define('TIT_OPEN_ROLES_MAX_AGE_H', 30);
if (!defined('TIT_OPEN_ROLES_COMPANY_N')) define('TIT_OPEN_ROLES_COMPANY_N', 5);
if (!defined('TIT_OPEN_ROLES_DAILY_N')) define('TIT_OPEN_ROLES_DAILY_N', 30);
if (!defined('TIT_OPEN_ROLES_WEEKLY_N')) define('TIT_OPEN_ROLES_WEEKLY_N', 40);
// The CV button lands on the home page intake form (#start-intake, added in
// tit_open_roles_cv_url). Owner ruling 2026-11-13: correct, keep it.
if (!defined('TIT_OPEN_ROLES_CV_URL')) define('TIT_OPEN_ROLES_CV_URL', 'https://asktherecruiter.com/');

/** The providers whose terms allow titles and outbound links (docs/SOURCE-TERMS-open-roles.md). */
function tit_open_roles_sources() {
    return array('greenhouse', 'lever', 'ashby');
}

/** True for an https link to somebody else's host. */
function tit_open_roles_link_ok($url) {
    $url = (string) $url;
    if (stripos($url, 'https://') !== 0) return false;
    $host = strtolower((string) wp_parse_url($url, PHP_URL_HOST));
    if ($host === '') return false;
    return !($host === 'asktherecruiter.com' || substr($host, -strlen('.asktherecruiter.com')) === '.asktherecruiter.com');
}

/**
 * The stored snapshot, or null when there is none or it is too old to show.
 * $now is injectable for tests.
 */
function tit_open_roles_data($now = null) {
    $d = get_option('tit_open_roles');
    if (!is_array($d) || empty($d['as_of'])) return null;
    $t = strtotime((string) $d['as_of']);
    $now = $now === null ? time() : (int) $now;
    if (!$t || ($now - $t) > TIT_OPEN_ROLES_MAX_AGE_H * 3600) return null;
    return $d;
}

/** "Mon 13 Nov 2026" style date for "Last checked". */
function tit_open_roles_checked_label($d) {
    $t = strtotime((string) ($d['checked_on'] ?? ''));
    return $t ? gmdate('j M Y', $t) : '';
}

/** Employer name without the legal suffix, for a short line. */
function tit_open_roles_employer($name) {
    $n = trim((string) $name);
    $n = preg_replace('/,?\s+(Inc\.?|Incorporated|LLC|L\.L\.C\.|Ltd\.?|Limited|PLC|plc|GmbH|AG|S\.A\.|SA|Corp\.?|Corporation|Holdings,? Inc\.?|Holdings|Co\.)$/u', '', $n);
    $n = preg_replace('/,?\s+(Inc\.?|Holdings)$/u', '', $n);
    return trim($n, " ,");
}

/** "San Francisco", "Remote, US", "Germany" or ''. */
function tit_open_roles_where($r) {
    $city = trim((string) ($r['city'] ?? ''));
    $cc = strtoupper((string) ($r['country'] ?? ''));
    if ($city !== '') return $city;
    $country = $cc !== '' && function_exists('tit_country_name') ? tit_country_name($cc) : $cc;
    if (!empty($r['remote'])) return $country !== '' ? 'Remote, ' . $country : 'Remote';
    return $country;
}

function tit_open_roles_family_label($slug, $d = null) {
    $labels = is_array($d['family_labels'] ?? null) ? $d['family_labels'] : array();
    if (isset($labels[$slug])) return (string) $labels[$slug];
    return ucfirst(str_replace('_', ' ', (string) $slug));
}

// --- Company page ------------------------------------------------------------

/**
 * "Open roles now: N", up to five titles, "Last checked <date>". Returns ''
 * when the employer has no open roles or the snapshot is stale: no block, not
 * a zero, because "0 open roles" from a board we could not read would be a
 * claim we have not made.
 */
function tit_open_roles_company_block($company_key, $now = null) {
    $d = tit_open_roles_data($now);
    if (!$d) return '';
    $c = $d['companies'][(string) $company_key] ?? null;
    if (!is_array($c) || (int) ($c['count'] ?? 0) <= 0 || empty($c['roles'])) return '';
    $roles = array();
    foreach ((array) $c['roles'] as $r) {
        if (!empty($r['title']) && tit_open_roles_link_ok($r['url'] ?? '')) $roles[] = $r;
        if (count($roles) >= TIT_OPEN_ROLES_COMPANY_N) break;
    }
    if (!$roles) return '';
    $n = (int) $c['count'];
    $id = 'tit-open-roles-h';
    ob_start(); ?>
    <section class="tit-open-roles" aria-labelledby="<?php echo esc_attr($id); ?>">
      <h2 class="tit-h2" id="<?php echo esc_attr($id); ?>">Open roles now: <?php echo esc_html(number_format_i18n($n)); ?></h2>
      <ul class="tit-open-roles-list">
        <?php foreach ($roles as $r) : $where = tit_open_roles_where($r); ?>
        <li><a href="<?php echo esc_url($r['url']); ?>" rel="nofollow noopener" target="_blank"><?php
            echo esc_html($r['title']); ?><span class="screen-reader-text"> (opens the employer's own job page in a new tab)</span></a><?php
            if ($where !== '') : ?> <span class="tit-open-roles-where"><?php echo esc_html($where); ?></span><?php endif; ?></li>
        <?php endforeach; ?>
      </ul>
      <p class="tit-event-meta">Links go to the employer's own job board. Last checked <?php
        echo esc_html(tit_open_roles_checked_label($d)); ?>.</p>
    </section>
    <?php
    return ob_get_clean();
}

// --- Email section -----------------------------------------------------------

/** Flag emoji for an ISO2 code, '' for anything else. Always shown beside the name. */
function tit_open_roles_flag($cc) {
    $cc = strtoupper((string) $cc);
    if (!preg_match('/^[A-Z]{2}$/', $cc)) return '';
    $out = '';
    foreach (str_split($cc) as $ch) $out .= mb_chr(0x1F1E6 + ord($ch) - 65, 'UTF-8');
    return $out;
}

/** "Texas" for "TX"; the code itself when it is not a US state we know. */
function tit_open_roles_state_name($code) {
    $names = function_exists('tit_state_names') ? tit_state_names() : array();
    return (string) ($names[strtoupper((string) $code)] ?? $code);
}

/** The "See all matches for your CV" link, UTM-tagged per edition. */
function tit_open_roles_cv_url($freq) {
    $freq = in_array($freq, array('daily', 'weekly'), true) ? $freq : 'daily';
    return add_query_arg(array(
        'utm_source'   => 'talent_tracker',
        'utm_medium'   => 'email',
        'utm_campaign' => 'open-roles-' . $freq,
        'utm_content'  => 'cv-matches',
    ), TIT_OPEN_ROLES_CV_URL) . '#start-intake';
}

/** Roles matching a reader's choices, newest first, at most two per employer. */
function tit_open_roles_pick($d, $country, $family, $limit) {
    $out = array();
    $per = array();
    foreach ((array) ($d['pool'] ?? array()) as $r) {
        if ($country !== '' && strtoupper((string) ($r['country'] ?? '')) !== $country) continue;
        if ($family !== '' && (string) ($r['family'] ?? '') !== $family) continue;
        if (empty($r['title']) || !tit_open_roles_link_ok($r['url'] ?? '')) continue;
        $k = (string) ($r['company_key'] ?? '');
        if (($per[$k] ?? 0) >= 2) continue;
        $per[$k] = ($per[$k] ?? 0) + 1;
        $out[] = $r;
        if (count($out) >= $limit) break;
    }
    return $out;
}

/** Top-N of a count map as [[key, n], ...]. */
function tit_open_roles_top($map, $n) {
    $map = is_array($map) ? $map : array();
    unset($map['']);
    arsort($map);
    $out = array();
    foreach (array_slice($map, 0, $n, true) as $k => $v) $out[] = array((string) $k, (int) $v);
    return $out;
}

/** "+12%" / "-3%" / "" (no prior reading, or too small to mean anything). */
function tit_open_roles_change($now, $before) {
    $now = (int) $now; $before = (int) $before;
    if ($before < 20) return '';
    $pct = (int) round(100 * ($now - $before) / $before);
    if ($pct === 0) return 'no change';
    return ($pct > 0 ? '+' : "\xe2\x88\x92") . abs($pct) . '% on last week';
}

/**
 * The "Open roles now" email section.
 *
 * $freq  'daily' (counts plus up to 30 roles, by country and US state) or 'weekly' (counts, trends on
 *        the week, and a fuller roundup of up to 40 roles grouped by family).
 * $args  country  ISO2 the reader chose, '' for everywhere
 *        family   role family slug the reader chose (vocab FUNCTIONS), '' for all
 *        link     callable($url) the composer wraps the CV button with (its
 *                 click tracking); identity when absent. Role links are
 *                 NEVER wrapped: they go straight to the employer's page.
 *        now      timestamp, for tests
 *
 * Returns array('html', 'text', 'count') or null when there is nothing current
 * to say. Inline styles only: email clients drop <style>. Colours are the
 * tracker's own tokens (dashboard.css): ink #1b2130, muted #4a4d55, link
 * #1a5fb4 (all 6.2:1 or more on white); the button is white on accent
 * #0072B2 at 5.2:1, which passes WCAG AA for its 15px bold text.
 */
function tit_open_roles_email_section($freq, $args = array()) {
    $freq = ($freq === 'weekly') ? 'weekly' : 'daily';
    $d = tit_open_roles_data($args['now'] ?? null);
    if (!$d || (int) ($d['totals']['roles'] ?? 0) <= 0) return null;
    $country = strtoupper(trim((string) ($args['country'] ?? '')));
    $family = trim((string) ($args['family'] ?? ''));
    $link = (isset($args['link']) && is_callable($args['link'])) ? $args['link'] : function ($u) { return $u; };
    $h = function ($s) { return esc_html((string) $s); };
    $cname = function ($cc) { return function_exists('tit_country_name') ? tit_country_name($cc) : $cc; };

    // The headline count is the reader's own slice.
    if ($country !== '' && $family !== '') {
        $n = (int) ($d['by_country_family'][$country][$family] ?? 0);
    } elseif ($country !== '') {
        $n = (int) ($d['by_country'][$country] ?? 0);
    } elseif ($family !== '') {
        $n = (int) ($d['by_family'][$family] ?? 0);
    } else {
        $n = (int) $d['totals']['roles'];
    }
    $scope = array();
    if ($family !== '') $scope[] = tit_open_roles_family_label($family, $d);
    if ($country !== '') $scope[] = 'in ' . $cname($country);
    $scope_txt = $scope ? ' ' . implode(' ', $scope) : '';
    $employers = (int) ($d['totals']['employers'] ?? 0);

    $limit = $freq === 'weekly' ? TIT_OPEN_ROLES_WEEKLY_N : TIT_OPEN_ROLES_DAILY_N;
    $roles = tit_open_roles_pick($d, $country, $family, $limit);
    if ($n <= 0 && !$roles) return null;

    $ink = '#1b2130'; $mut = '#4a4d55'; $lnk = '#1a5fb4'; $acc = '#0072B2';
    $p = 'margin:0 0 8px;font-size:15px;line-height:1.5;color:' . $ink . ';';
    $small = 'margin:0 0 6px;font-size:13px;line-height:1.5;color:' . $mut . ';';
    $a = 'color:' . $lnk . ';text-decoration:underline;';

    $html = '<h2 style="margin:24px 0 8px;font-size:20px;line-height:1.3;color:' . $ink . ';"><span aria-hidden="true">&#128269;</span> Open roles now</h2>';
    $text = "\nOpen roles now\n";
    $lead = number_format($n) . ' open roles' . $scope_txt . ' on the job boards of the ' . number_format($employers)
          . ' employers we track.';
    $html .= '<p style="' . $p . '"><strong style="font-size:22px;color:' . $acc . ';">' . $h(number_format($n)) . '</strong> '
           . $h(substr($lead, strlen(number_format($n)) + 1)) . '</p>';
    $text .= $lead . "\n";

    // Top five by place and by role family. Each is its own small table: a bold
    // name, a coloured figure, a divider line, and a link to the matching
    // filtered page (todo#3364, DK 2026-12-01). Tables, not run-on sentences,
    // so a reader can scan them on a phone.
    $site = function_exists('home_url') ? home_url('/talent-intelligence-tracker/') : '';
    $filter = function ($param, $value) use ($site, $link) {
        return $site === '' ? '' : call_user_func($link, add_query_arg(array($param => (string) $value), $site));
    };
    $where_rows = array();
    if ($country === 'US') {
        foreach (tit_open_roles_top($d['by_state'] ?? array(), 5) as $r) $where_rows[] = array(tit_open_roles_state_name($r[0]), $r[1], '', '');
    } elseif ($country === '') {
        foreach (tit_open_roles_top($d['by_country'] ?? array(), 5) as $r) $where_rows[] = array($cname($r[0]), $r[1], tit_open_roles_flag($r[0]), $filter('country', $r[0]));
    }
    $city_rows = array();
    $cities = $country !== '' ? (array) ($d['by_country_city'][$country] ?? array()) : (array) ($d['by_city'] ?? array());
    foreach (tit_open_roles_top($cities, 5) as $r) $city_rows[] = array($r[0], $r[1], '', $filter('city', $r[0]));
    $fam_map = $country !== '' ? (array) ($d['by_country_family'][$country] ?? array()) : (array) ($d['by_family'] ?? array());
    $fam_rows = array();
    $cv = tit_open_roles_cv_url($freq);
    foreach (tit_open_roles_top($fam_map, 5) as $r) {
        $fam_rows[] = array(tit_open_roles_family_label($r[0], $d), $r[1], '',
            call_user_func($link, add_query_arg(array('utm_term' => 'family-' . $r[0]), $cv)));
    }

    $week = is_array($d['week_ago'] ?? null) ? $d['week_ago'] : null;
    $blocks = array(array($country === 'US' ? 'Top 5 states' : 'Top 5 countries', $where_rows),
                    array('Top 5 cities', $city_rows), array('Top 5 role families', $fam_rows));
    foreach ($blocks as $blk) {
        if (!$blk[1]) continue;
        // The digest renderer styles data-alt="label" / "figure" rows itself (bold
        // name, bold figure, divider, and a proportional bar), as it does the
        // layoff email's region table. Inline styles on these cells are dropped
        // by the renderer, so none are set here.
        $html .= '<h4 data-alt="top-title">' . $h($blk[0]) . '</h4>'
               . '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">';
        $text .= '  ' . $blk[0] . "\n";
        $last_i = count($blk[1]) - 1;
        foreach ($blk[1] as $i => $r) {
            $flag = $r[2];
            $label = ($flag !== '' ? '<span aria-hidden="true">' . $flag . '</span> ' : '') . $h($r[0]);
            if ($r[3] !== '') $label = '<a href="' . esc_url($r[3]) . '">' . $label . '</a>';
            $edge = $i === $last_i ? '-last' : '';
            $html .= '<tr><td data-alt="label' . $edge . '">' . $label . '</td>'
                   . '<td data-alt="figure' . $edge . '" align="right" width="30%">' . $h(number_format($r[1])) . '</td></tr>';
            $text .= '  - ' . ($flag !== '' ? $flag . ' ' : '') . $r[0] . ': ' . number_format($r[1]) . ($r[3] !== '' ? ' ' . $r[3] : '') . "\n";
        }
        $html .= '</table>';
    }

    // Weekly only: the trend on the week, from the recorded daily counts.
    if ($freq === 'weekly' && $week) {
        $before = (int) ($week['total'] ?? 0);
        if ($country !== '') $before = (int) ($week['country'][$country] ?? 0);
        elseif ($family !== '') $before = (int) ($week['family'][$family] ?? 0);
        $chg = ($country !== '' && $family !== '') ? '' : tit_open_roles_change($n, $before);
        $moves = array();
        foreach ((array) ($d['by_family'] ?? array()) as $f => $v) {
            $b = (int) ($week['family'][$f] ?? 0);
            if ($b >= 50) $moves[$f] = ($v - $b) / $b;
        }
        arsort($moves);
        $up = array_slice($moves, 0, 2, true);
        $bits = array();
        if ($chg !== '') $bits[] = 'Total ' . $chg . '.';
        $rising = array();
        foreach ($up as $f => $r) if ($r >= 0.03) $rising[] = tit_open_roles_family_label($f, $d) . ' +' . (int) round($r * 100) . '%';
        if ($rising) $bits[] = 'Growing fastest: ' . implode(', ', $rising) . '.';
        if ($bits) {
            $s = 'This week: ' . implode(' ', $bits) . ' Compared with ' . gmdate('j M', strtotime($week['date'])) . '.';
            $html .= '<p style="' . $small . '">' . $h($s) . '</p>';
            $text .= '  ' . $s . "\n";
        }
    }

    // The roles. One line each: company, role, city, a link to the employer's own page.
    if ($roles) {
        $hd = $freq === 'weekly' ? 'Roles to look at this week' : 'New on employer job boards';
        $html .= '<h3 style="margin:16px 0 6px;font-size:16px;line-height:1.3;color:' . $ink . ';"><span aria-hidden="true">&#127381;</span> ' . $h($hd) . '</h3>';
        $text .= "\n" . $hd . "\n";
        $groups = array();
        if ($freq === 'weekly' && $family === '') {
            $other = array();
            foreach ($roles as $r) {
                if (($r['family'] ?? '') === '') { $other[] = $r; continue; }
                $groups[tit_open_roles_family_label($r['family'], $d)][] = array('', $r);
            }
            ksort($groups);
            if ($other) foreach ($other as $r) $groups['Other roles'][] = array('', $r);
            $groups = array('' => $groups);
        } else {
            // Daily (todo#3364, DK 2026-12-01): region, then country (flag and
            // name), then city, so a reader in Seattle skips Shanghai. Largest
            // first inside each level; a row with no city sits under "Remote or
            // city not stated" last.
            $byc = array();
            foreach ($roles as $r) {
                $cc = strtoupper((string) ($r['country'] ?? ''));
                $sub = trim((string) ($r['city'] ?? ''));
                if ($sub === '') $sub = !empty($r['remote']) ? 'Remote' : 'City not stated';
                $byc[$cc][$sub][] = array('', $r);
            }
            $region_of = function ($cc) use ($cname) {
                if ($cc === '' || !function_exists('alt_digest_world_region')) return '';
                $reg = alt_digest_world_region($cname($cc));
                return $reg === 'Other' ? 'Other countries' : $reg;
            };
            $order = array('North America', 'Europe', 'Middle East', 'Asia-Pacific', 'Latin America', 'Africa', 'Other countries', '');
            uksort($byc, function ($a, $b) use ($byc, $region_of, $order) {
                $ra = array_search($region_of($a), $order, true); $rb = array_search($region_of($b), $order, true);
                if ($ra !== $rb) return $ra - $rb;
                $na = array_sum(array_map('count', $byc[$a])); $nb = array_sum(array_map('count', $byc[$b]));
                return ($nb - $na) ?: strcmp($a === '' ? 'ZZZ' : $a, $b === '' ? 'ZZZ' : $b);
            });
            foreach ($byc as $cc => $subs) {
                uksort($subs, function ($a, $b) use ($subs) {
                    $last = array('City not stated', 'Remote');
                    $la = in_array($a, $last, true); $lb = in_array($b, $last, true);
                    if ($la !== $lb) return $la ? 1 : -1;
                    return (count($subs[$b]) - count($subs[$a])) ?: strcmp($a, $b);
                });
                $groups[$cc] = $subs;
            }
        }
        $last_region = null;
        foreach ($groups as $cc => $subs) {
            $indent = '  ';
            if ($freq !== 'weekly' || $family !== '') {
                $name = $cc !== '' ? $cname($cc) : 'Location not stated';
                $flag = tit_open_roles_flag($cc);
                $reg = $freq === 'weekly' ? '' : (function_exists('alt_digest_world_region') && $cc !== '' ? alt_digest_world_region($name) : '');
                if ($reg === 'Other') $reg = 'Other countries';
                if ($reg !== '' && $reg !== $last_region) {
                    $html .= '<h4 data-alt="geo-region">' . $h($reg) . '</h4>';
                    $text .= "\n" . $reg . "\n";
                    $last_region = $reg;
                }
                $html .= '<h5 data-alt="geo-country">' . ($flag !== '' ? '<span aria-hidden="true">' . $flag . '</span> ' : '') . $h($name) . '</h5>';
                $text .= "\n" . ($flag !== '' ? $flag . ' ' : '') . $name . "\n";
            }
            foreach ($subs as $g => $rs) {
                $ind = $indent;
                if ($g !== '') {
                    $html .= '<p><strong>' . $h($g) . '</strong></p>';
                    $text .= '  ' . $g . "\n";
                    $ind = '    ';
                }
                $html .= '<ul style="margin:0 0 8px;padding:0 0 0 18px;">';
                foreach ($rs as $pair) {
                    $r = $pair[1];
                    $who = tit_open_roles_employer($r['company'] ?? '');
                    // The city is the sub-heading on the daily, so the line does not repeat it.
                    $where = ($freq === 'weekly' && $family === '') ? tit_open_roles_where($r) : '';
                    // Straight to the employer's own page (never through our redirect), tagged so
                    // their analytics, and ours, can see the visit came from this email.
                    $url = add_query_arg(array('utm_source' => 'talent_tracker', 'utm_medium' => 'email',
                        'utm_campaign' => 'talent-' . $freq), (string) $r['url']);
                    $html .= '<li style="margin:0 0 6px;font-size:15px;line-height:1.45;color:' . $ink . ';">'
                           . '<a href="' . esc_url($url) . '" style="' . $a . '"><strong>' . $h($who) . '</strong></a>: '
                           // NEVER wrapped in $link: a click-tracking redirect would send the
                           // reader through our site, and the ruling is straight to the employer.
                           . '<a href="' . esc_url($url) . '" style="' . $a . '">' . $h($r['title']) . '</a>'
                           . ($where !== '' ? ' <span style="color:' . $mut . ';">· ' . $h($where) . '</span>' : '')
                           . '</li>';
                    $text .= $ind . '- ' . $who . ': ' . $r['title'] . ($where !== '' ? ' · ' . $where : '') . "\n" . $ind . '  ' . $url . "\n";
                }
                $html .= '</ul>';
            }
        }
        $note = "Links go to the employer's own job page. Checked " . tit_open_roles_checked_label($d) . '.';
        $html .= '<p style="' . $small . '">' . $h($note) . '</p>';
        $text .= '  ' . $note . "\n";
    }

    $html .= '<p style="margin:14px 0 4px;"><a href="' . esc_url(call_user_func($link, $cv)) . '" style="display:inline-block;'
           . 'background:' . $acc . ';color:#ffffff;font-size:15px;font-weight:700;line-height:1.2;text-decoration:none;'
           . 'padding:12px 18px;border-radius:6px;">See all matches for your resume</a></p>';
    $text .= "\nSee all matches for your resume: " . $cv . "\n";

    return array('html' => $html, 'text' => $text, 'count' => $n);
}

/**
 * What a reader can choose in their email settings: countries that have open
 * roles today, and the role families, as array('countries' => [code => name],
 * 'families' => [slug => label]). Empty arrays when there is no current data;
 * the settings form then shows no choice rather than a stale one.
 */
function tit_open_roles_choices($now = null) {
    $d = tit_open_roles_data($now);
    if (!$d) return array('countries' => array(), 'families' => array());
    $countries = array();
    foreach ((array) ($d['by_country'] ?? array()) as $cc => $n) {
        if ((int) $n <= 0 || !preg_match('/^[A-Z]{2}$/', (string) $cc)) continue;
        $countries[$cc] = function_exists('tit_country_name') ? tit_country_name($cc) : $cc;
    }
    asort($countries);
    $families = array();
    foreach ((array) ($d['by_family'] ?? array()) as $f => $n) {
        if ((int) $n > 0) $families[(string) $f] = tit_open_roles_family_label($f, $d);
    }
    asort($families);
    return array('countries' => $countries, 'families' => $families);
}

// --- Ingest ----------------------------------------------------------------

function tit_open_roles_register_route() {
    register_rest_route('talent/v1', '/open-roles', array(
        'methods'  => 'POST',
        'callback' => 'tit_api_open_roles',
        'permission_callback' => function_exists('tit_api_permission') ? 'tit_api_permission' : '__return_false',
    ));
}
add_action('rest_api_init', 'tit_open_roles_register_route');

/**
 * Stores the snapshot whole, replacing the last one. Rejects a payload whose
 * roles are not all https links off our host, or that names a source outside
 * tit_open_roles_sources(): one bad row refuses the lot rather than being
 * silently dropped, because a silent drop is how a rule erodes.
 */
function tit_api_open_roles(WP_REST_Request $req) {
    $b = $req->get_json_params();
    if (!is_array($b) || empty($b['as_of']) || empty($b['checked_on'])
        || !isset($b['companies']) || !is_array($b['companies'])
        || !isset($b['pool']) || !is_array($b['pool'])) {
        return new WP_Error('tit_open_roles_bad_body', 'Needs as_of, checked_on, companies and pool.', array('status' => 400));
    }
    if (!strtotime((string) $b['as_of']) || !preg_match('/^\d{4}-\d{2}-\d{2}$/', (string) $b['checked_on'])) {
        return new WP_Error('tit_open_roles_bad_date', 'as_of and checked_on must be dates.', array('status' => 400));
    }
    foreach ((array) ($b['sources'] ?? array()) as $s) {
        if (!in_array($s, tit_open_roles_sources(), true)) {
            return new WP_Error('tit_open_roles_source', 'Source not cleared for display: ' . sanitize_text_field((string) $s), array('status' => 400));
        }
    }
    $check = function ($r) {
        return is_array($r) && !empty($r['title']) && tit_open_roles_link_ok($r['url'] ?? '');
    };
    foreach ($b['companies'] as $c) {
        foreach ((array) ($c['roles'] ?? array()) as $r) {
            if (!$check($r)) return new WP_Error('tit_open_roles_link', 'Every role needs a title and an https link to the employer.', array('status' => 400));
        }
    }
    foreach ($b['pool'] as $r) {
        if (!$check($r)) return new WP_Error('tit_open_roles_link', 'Every role needs a title and an https link to the employer.', array('status' => 400));
    }
    update_option('tit_open_roles', $b, false);
    if (function_exists('tit_flush_caches')) tit_flush_caches();
    return rest_ensure_response(array(
        'stored' => true, 'as_of' => sanitize_text_field((string) $b['as_of']),
        'employers' => count($b['companies']), 'pool' => count($b['pool']),
        'roles' => (int) ($b['totals']['roles'] ?? 0),
    ));
}
