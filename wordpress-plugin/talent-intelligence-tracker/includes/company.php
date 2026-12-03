<?php
/**
 * Company profile pages: /talent-intelligence-tracker/company/{slug}/
 *
 * One page per employer, showing every signal we hold for them in one
 * timeline. The difference from a funding database is the receipts: every line
 * links to the filing or article that makes the claim, so the page is citable
 * rather than merely informative.
 *
 * These are also the SEO surface. Each page is unique factual content nobody
 * else has assembled, internally linked to the tracker, marked up as
 * schema.org/Organization.
 *
 * EVERYTHING HERE IS COMPUTED ON RENDER, straight off {prefix}tit_signals.
 * Nothing is generated, nothing is frozen at publish time, and there is no
 * regeneration step to forget to run: the page, its title, its description and
 * the sitemap all read the live table, so the moment a row lands the page is
 * right. That is also why the threshold below is enforced in SQL rather than in
 * a build script.
 */

if (!defined('ABSPATH')) exit;

const TIT_COMPANY_BASE = 'talent-intelligence-tracker/company';
const TIT_COMPANY_SITEMAP_PATH = 'talent-intelligence-tracker/company-sitemap.xml';

/*
 * ---------------------------------------------------------------------------
 * THE THRESHOLD GATE
 * ---------------------------------------------------------------------------
 *
 * Only employers we hold enough on get an indexable page. A thin programmatic
 * set is filtered at the SET level, so the weak pages take the strong ones down
 * with them: a smaller set that all ranks beats a larger one that gets
 * suppressed. The numbers below are measured, not guessed.
 *
 * MEASURED 2026-07-29 against the live /query endpoint (15,630 current rows,
 * 7,408 employers):
 *
 *     rows per employer   1: 4,840   2: 751   3: 376   4: 503   5: 393
 *                         6:   135   7:  90   8: 137   9: 183
 *
 *     docs per employer   1: 5,317   2: 1,215   3: 274   4: 70   5: 60
 *                         6:    66   7:    87   8: 137   9: 182
 *
 * Three things that distribution says, in the order they change the answer:
 *
 * 1. ROWS ARE THE WRONG UNIT. 235 employers carry four rows behind ONE
 *    document, because sec_execcomp splits a single pay-versus-performance
 *    table into a row per fiscal year. A row count therefore measures how
 *    finely we parse a filing, not how much we know about an employer. The gate
 *    counts DISTINCT SOURCE DOCUMENTS.
 *
 * 2. ONE DOCUMENT RESTATED IS NOT A PAGE. 5,317 employers (72%) sit behind a
 *    single document; a reader is better served by that document than by our
 *    paraphrase of it. Three documents is where a timeline starts being a
 *    history rather than a record.
 *
 * 3. THREE DOCUMENTS FROM ONE FEED IS STILL ONE THING SAID THREE TIMES. The UK
 *    pay gap rows carry an IDENTICAL read-through sentence with a different
 *    percentage in it, one row per reporting year, and 638 employers would
 *    clear a plain "three documents" bar on that alone. That is precisely the
 *    template-plus-a-number shape that gets a set filtered. So an employer
 *    whose evidence all comes from one source needs FIVE documents, which is a
 *    multi-year series a reader can read a trend off; an employer with two
 *    independent kinds of evidence qualifies at three.
 *
 * The resulting set is ~713 employers of 7,301, or 9.8%. Everything below the
 * bar still renders, still links to its sources, and is still reachable from
 * the dashboard table, but is sent noindex and is absent from the sitemap. It
 * is not 404ed: the dashboard links to it and a recruiter following that link
 * should get the page, not an error.
 */
const TIT_COMPANY_MIN_DOCS = 3;   // distinct source documents, always
const TIT_COMPANY_MIN_KINDS = 2;  // distinct kinds of evidence behind those documents
const TIT_COMPANY_MIN_DOCS_ONE_KIND = 5; // documents needed when there is only one kind

/**
 * The gate itself, as one predicate over two measured counts.
 *
 * The page and the sitemap both go through here, so an employer cannot be
 * indexable on one and absent from the other. The sibling tracker shipped
 * noindex URLs inside its own sitemap and heard about it from Search Console;
 * the fix is not care, it is having one function.
 */
function tit_company_meets_threshold($docs, $kinds) {
    $docs  = (int) $docs;
    $kinds = (int) $kinds;
    if ($docs < TIT_COMPANY_MIN_DOCS) return false;
    return $kinds >= TIT_COMPANY_MIN_KINDS || $docs >= TIT_COMPANY_MIN_DOCS_ONE_KIND;
}

/**
 * The same predicate as a SQL HAVING clause, for the sitemap, which cannot
 * afford to load every employer's rows to ask the question in PHP.
 *
 * Built from the SAME constants, so the two can only disagree if somebody
 * writes a number in here by hand. tests/test_company_page.py refuses that.
 */
function tit_company_gate_having() {
    return sprintf(
        'HAVING COUNT(DISTINCT source_url) >= %d
            AND (COUNT(DISTINCT source_name) >= %d OR COUNT(DISTINCT source_url) >= %d)',
        TIT_COMPANY_MIN_DOCS,
        TIT_COMPANY_MIN_KINDS,
        TIT_COMPANY_MIN_DOCS_ONE_KIND
    );
}

/**
 * The two routes this file owns, as pattern => target.
 *
 * Returned as data rather than only registered, because tit_verify_routes() in
 * the bootstrap has to be able to ask "is this rule actually in the rewrite
 * rules WordPress stored" and a second copy of the patterns over there is how
 * the two would come to disagree. A routing table that disagrees with itself
 * 404s pages the rest of the plugin believes exist, which is exactly what
 * 1.58.0 shipped: see the note on tit_verify_routes().
 */
function tit_company_rewrites() {
    return array(
        '^' . TIT_COMPANY_BASE . '/([^/]+)/?$' => 'index.php?tit_company=$matches[1]',
        // The sitemap is a sibling route rather than a child of /company/, so the
        // profile rule above cannot swallow it. Only the dot needs escaping, and it
        // is escaped rather than left as "any character" so nothing else can match.
        '^' . str_replace('.', '\.', TIT_COMPANY_SITEMAP_PATH) . '$'
            => 'index.php?tit_company_sitemap=1',
    );
}

function tit_company_rewrite() {
    foreach (tit_company_rewrites() as $pattern => $target) {
        add_rewrite_rule($pattern, $target, 'top');
    }
}
add_action('init', 'tit_company_rewrite');

function tit_company_query_var($vars) {
    $vars[] = 'tit_company';
    $vars[] = 'tit_company_sitemap';
    return $vars;
}
add_filter('query_vars', 'tit_company_query_var');

/**
 * Rewrite rules live in the database, and an FTP deploy runs no activation
 * hook. Flush once per version, driven by the same bump that migrates tables.
 *
 * THIS IS THE FAST PATH AND NOT THE GUARANTEE. A version-gated one-shot cannot
 * survive a racy transport, for the same reason tit_verify_schema() exists
 * beside tit_maybe_upgrade(): the option can end up current while the result it
 * was supposed to produce is not. tit_verify_routes() is what proves the rules
 * are actually there.
 */
function tit_company_maybe_flush() {
    if (get_option('tit_rewrites_version') === TIT_VERSION) return;
    tit_company_rewrite();
    flush_rewrite_rules(false);
    update_option('tit_rewrites_version', TIT_VERSION, false);
}
add_action('init', 'tit_company_maybe_flush', 99);

/**
 * The canonical slug: plain ASCII, [a-z0-9-] and nothing else.
 *
 * WHY IT IS NOT JUST company_key WITH THE SPACES HYPHENATED.
 *
 * That was the old rule, and it produced URLs that cannot be published,
 * measured live rather than reasoned about:
 *
 *   "&"  no encoding of it is safe. %26 does not survive the rewrite (404).
 *        The XML entity &#038; in a <loc> 301s to /company/b-&/ and then 404s
 *        for any consumer that does not resolve the entity. Only a consumer
 *        that does resolve it gets 200. 144 of 7,301 keys carry one.
 *   accents and non-Latin scripts  answer 404 percent-encoded AND literal.
 *        18 keys, one of them over the publishing threshold.
 *
 * So the slug is transliterated instead: "&" becomes "and" and everything
 * outside [a-z0-9] becomes a hyphen. "b & m retail" is b-and-m-retail,
 * "atkinsréalis uk" is atkinsrealis-uk. 167 of 7,301 keys change, and all 162
 * that previously had no publishable URL get one.
 *
 * The old form still resolves and 301s here, so no live link breaks. See
 * tit_company_rows() for the two-step lookup that makes that work.
 *
 * A key with nothing ASCII in it (one Hebrew key) canonicalises to an empty
 * string. It keeps its old, unreachable URL rather than becoming /company//,
 * so the dashboard link is no worse than it is today, and
 * tit_company_servable_slug() keeps it out of the sitemap and out of the index.
 */
function tit_company_slug($company_key) {
    $slug = strtolower((string) $company_key);
    // WordPress core, always loaded: Latin-1 and Latin Extended-A to ASCII.
    if (function_exists('remove_accents')) $slug = remove_accents($slug);
    // Hangul, which remove_accents does not touch, BEFORE the collapse below
    // deletes it. See tit_romanize_hangul() for why this one script and not
    // the others.
    $slug = tit_romanize_hangul($slug);
    $slug = str_replace('&', ' and ', $slug);
    $slug = preg_replace('/[^a-z0-9]+/', '-', $slug);
    $slug = trim((string) $slug, '-');

    if ($slug !== '') return $slug;
    return tit_company_slug_disambiguated($company_key);
}

/**
 * The percent-encoded, information-preserving form of a key: spaces to
 * hyphens, everything else left as its real UTF-8 bytes and then
 * rawurlencode()d for the href. Used two ways: tit_company_slug() falls back
 * to it when nothing ASCII survives folding, and tit_company_slug_index()
 * falls back to it for the non-Latin side of a collision (see
 * tit_company_slug_drops_script()).
 *
 * NOT a translation and not a guess: it keeps the company_key's own bytes, so
 * '日本ibm' becomes a URL that decodes back to '日本ibm', never to an invented
 * English or Japanese reading of it. tit_company_rows() step 1 already
 * resolves this shape -- it is the exact form tit_company_current() reproduces
 * by rawurldecode()ing the requested path and comparing in raw-key space.
 */
function tit_company_slug_disambiguated($company_key) {
    return rawurlencode(str_replace(' ', '-', (string) $company_key));
}

/**
 * Whether tit_company_slug() DELETES identifying content from this key rather
 * than folding or transliterating it -- true whenever, after the accent fold
 * and the Hangul romanisation, a script tit_company_slug() does not know how
 * to render survives (Han, Hebrew, Arabic, Thai, kana...). Those bytes are
 * exactly what the final regex in tit_company_slug() collapses into a hyphen
 * and loses.
 *
 * This is the test tit_company_slug_index() uses to tell "two spellings of
 * the same Latin name" (fold losslessly, may legitimately collide -- see the
 * 'indigo' / '인디고' case, both of which romanise to real Latin content) apart
 * from "a name in a script we cannot render, which happens to share a Latin
 * fragment with something else" (fold destructively -- '日本ibm' loses '日本'
 * and is left standing on IBM's own slug). Only the second shape gets the
 * percent-encoded escape hatch; the first is a genuine ambiguity and stays
 * refused.
 */
function tit_company_slug_drops_script($company_key) {
    $s = strtolower((string) $company_key);
    if (function_exists('remove_accents')) $s = remove_accents($s);
    $s = tit_romanize_hangul($s);
    return (bool) preg_match('/[^\x00-\x7F]/', $s);
}

/**
 * Hangul -> ASCII, so a Korean employer name is not silently deleted.
 *
 * WHY THIS IS A CORRECTNESS FIX AND NOT A COSMETIC ONE.
 *
 * The collapse in tit_company_slug() turns every run of non-[a-z0-9] into one
 * hyphen, which DELETES a script it cannot fold. For a name that is part Latin
 * and part Hangul, the Latin fragment survives alone and becomes the whole
 * slug. Measured on the 2026-09-01 corpus, 147 current keys carry Hangul and
 * ten of them held a slug that was clean, unique and WRONG:
 *
 *     'lg전자'      (LG Electronics)  was published at /company/lg/
 *     'cj제일제당'   (CJ CheilJedang)  was published at /company/cj/
 *     'jb금융'      (JB Financial)    was published at /company/jb/
 *     'dp월드'      (DP World)        was published at /company/dp/
 *
 * That is a subsidiary occupying its parent's URL, which is the exact harm
 * tit_company_slug_index()'s collision refusal exists to prevent -- and the
 * refusal never fired, because only ONE key happened to hold each fragment so
 * there was no collision to refuse. A wrong page that nothing objects to is
 * worse than a missing one.
 *
 * The rest of the 147 folded to an empty slug or to a shared fragment and were
 * unpublishable: '오픈ai' (OpenAI) and '페르소나ai' (Persona AI) both became
 * 'ai', '창원fc' and '화성fc' both became 'fc'. Those are recorded in
 * pipeline/vocab.py DISTINCT_EMPLOYER_SLUG_COLLISIONS, which says in as many
 * words that the fix belongs here and not in an alias.
 *
 * WHY HANGUL AND NOT EVERY SCRIPT. Revised Romanization is mechanical: a
 * Hangul syllable is an arithmetic composition of three jamo, so the mapping
 * below is a decomposition and a table lookup, with no knowledge of the
 * language in it. Han is not: 日本 is nihon, nippon or riben depending on which
 * language the name is in, and choosing one would be INVENTING A COMPANY NAME
 * out of a reading we cannot derive. Hebrew and Arabic are unvocalised and have
 * the same problem. vocab.py refuses to guess those and so does this: Han,
 * Hebrew, Arabic, Thai and kana keep today's behaviour, and the pairs still
 * blocked on them stay in ops_status.py's report rather than being papered over.
 *
 * This is a transliteration, not full Revised Romanization: RR also assimilates
 * consonants ACROSS syllable boundaries, which is a pronunciation rule rather
 * than an identity one. Syllable-by-syllable is deterministic, reversible
 * enough to be recognisable, and stable -- which is what a URL needs. It gives
 * '창원fc' -> changwon-fc and '화성fc' -> hwaseong-fc, which are the ordinary
 * spellings of those two cities.
 *
 * Slugs that MOVE keep their old URL: the old form is still resolved by step 1
 * and step 2 of tit_company_rows(), which then issues the canonical 301.
 */
function tit_romanize_hangul($text) {
    // Cheap reject: no Hangul syllable block, nothing to do. Almost every key.
    if (!preg_match('/[\x{AC00}-\x{D7A3}]/u', (string) $text)) return $text;

    static $lead = array('g','kk','n','d','tt','r','m','b','pp','s','ss','',
                         'j','jj','ch','k','t','p','h');
    static $vowel = array('a','ae','ya','yae','eo','e','yeo','ye','o','wa',
                          'wae','oe','yo','u','wo','we','wi','yu','eu','ui','i');
    static $tail = array('','k','k','ks','n','nj','nh','t','l','lk','lm','lb',
                         'ls','lt','lp','lh','m','p','ps','t','t','ng','t','t',
                         't','k','t','p','h');

    // A RUN of Hangul becomes one word, and the boundary between scripts
    // becomes a word boundary: 'lg전자' is lg-jeonja, not lgjeonja. Without
    // the boundary the Latin fragment and the romanisation fuse into one
    // token that matches neither name. The space is what the collapse in
    // tit_company_slug() turns into the hyphen.
    $out = '';
    $in_hangul = false;
    foreach (preg_split('//u', (string) $text, -1, PREG_SPLIT_NO_EMPTY) as $ch) {
        $cp = tit_utf8_codepoint($ch);
        $is_hangul = ($cp >= 0xAC00 && $cp <= 0xD7A3);
        if ($is_hangul !== $in_hangul) {
            $out .= ' ';
            $in_hangul = $is_hangul;
        }
        if (!$is_hangul) { $out .= $ch; continue; }
        $index = $cp - 0xAC00;
        // S = 0xAC00 + (lead * 21 + vowel) * 28 + tail. Arithmetic, not a table
        // of names, which is the whole reason this script is safe to do here.
        $out .= $lead[intdiv(intdiv($index, 28), 21)]
              . $vowel[intdiv($index, 28) % 21]
              . $tail[$index % 28];
    }
    return $out;
}

/**
 * Codepoint of a single UTF-8 character, without requiring the mbstring or
 * intl extension -- neither is guaranteed on this host, and a slug that
 * depends on an optional extension would silently change shape the day the
 * host's PHP build changed.
 */
function tit_utf8_codepoint($ch) {
    $bytes = unpack('C*', (string) $ch);
    if (!$bytes) return 0;
    $n = count($bytes);
    if ($n === 1) return $bytes[1];
    if ($n === 2) return (($bytes[1] & 0x1F) << 6) | ($bytes[2] & 0x3F);
    if ($n === 3) return (($bytes[1] & 0x0F) << 12) | (($bytes[2] & 0x3F) << 6)
                       | ($bytes[3] & 0x3F);
    return (($bytes[1] & 0x07) << 18) | (($bytes[2] & 0x3F) << 12)
         | (($bytes[3] & 0x3F) << 6) | ($bytes[4] & 0x3F);
}

/**
 * The pre-1.46 slug, which is still a live URL on this site and has to stay one.
 *
 * REGRESSION NOTE, kept from the 2026-07-28 fix: the space -> hyphen direction
 * is TOTAL and the reverse is not. company_key legitimately contains hyphens
 * ("reme-d"), so a slug is never converted back into a key. This is the forward
 * mapping, used only to compare in slug space.
 */
function tit_company_legacy_slug($company_key) {
    return str_replace(' ', '-', (string) $company_key);
}

/**
 * The canonical slug as it stood BEFORE 1.88.0 added Hangul romanisation.
 *
 * THIS FUNCTION IS FROZEN. It does not describe a rule, it describes history:
 * the URLs this site published between 1.46.0 and 1.88.0. Changing it would
 * not fix anything, it would forget something.
 *
 * Romanising Hangul moves ten slugs that were live, unique and INDEXED, all of
 * them wrong in the same way -- 'lg전자' was published at /company/lg/, so LG
 * Electronics sat on LG's URL. Every one of those ten answered HTTP 200 when
 * this was written. Moving them without a redirect would turn ten indexed
 * pages into ten 404s, which is a worse outcome than the bug: a reader with a
 * bookmark and a crawler with an index both lose.
 *
 * So the old form is fed to the same map that already carries the pre-1.46
 * form, under the same two refusals (see tit_company_slug_index): a slug a
 * CURRENT key claims is never redirected away from that employer, and a slug
 * two old forms both claim is ambiguous and refused. tit_company_template()
 * then issues its ordinary canonical 301. No redirect list, no special case.
 *
 * The empty-slug fallback is deliberately absent. A key that folded to nothing
 * had a percent-encoded URL nobody could reach, so there is no history to keep.
 */
function tit_company_slug_preromanisation($company_key) {
    $slug = strtolower((string) $company_key);
    if (function_exists('remove_accents')) $slug = remove_accents($slug);
    $slug = str_replace('&', ' and ', $slug);
    $slug = preg_replace('/[^a-z0-9]+/', '-', $slug);
    return trim((string) $slug, '-');
}

/**
 * canonical slug -> company_key, for the keys where the two forms differ, plus
 * the slugs that two keys would both claim.
 *
 * Only the DIFFERING keys are stored: 167 of 7,301, a few kilobytes. Every
 * other key is found by the direct SQL comparison in tit_company_rows() with no
 * map at all, which is what keeps this from becoming a 7,301-entry array read
 * on every request.
 *
 * COLLISIONS ARE REFUSED, NOT RESOLVED. A canonical slug claimed by two keys is
 * one employer recorded twice, and serving either one under a shared URL would
 * silently show half of a history. So neither is served and neither is
 * published. The fix is upstream, in employer identity, and it is a merge
 * rather than a routing rule: pipeline/vocab.py EMPLOYER_KEY_ALIASES states the
 * merge, correct_company_key.py moves the stored rows onto the surviving key,
 * and ops_status.py [1c] names any new pair that has not been merged yet. The
 * refusal stays because it is what makes an unmerged pair harmless.
 *
 * 'moved' IS THE THIRD MAP, AND IT IS WHAT KEEPS A CORRECTED KEY'S OLD URL
 * ALIVE. company_key is a normalised name, so a fix to the normaliser changes
 * it, and the slug is derived from the key: correcting '-operative group' to
 * 'co-operative group' moves /company/operative-group/ to
 * /company/co-operative-group/, and the old URL was in the sitemap. A
 * correction never overwrites — it appends a revision and the old row survives
 * at is_current = 0, still carrying the old key — so the old URL is not lost
 * information, it is stored. This maps it back to the key the same signal now
 * carries, and tit_company_template() then issues its ordinary canonical 301.
 *
 * That is a property of revisions and not a list of redirects, so it covers
 * every key correction there will ever be, including ones nobody has thought of
 * yet. A live key always wins: nothing here can redirect away from an employer
 * that currently holds the slug.
 */
function tit_company_slug_index() {
    static $memo = null;
    if ($memo !== null) return $memo;

    $cached = get_transient('tit_company_slug_index');
    if (is_array($cached) && isset($cached['map']) && isset($cached['moved'])
            && isset($cached['disambiguated'])) {
        $memo = $cached;
        return $memo;
    }

    global $wpdb;
    $table = tit_table_name();
    $keys = $wpdb->get_col(
        "SELECT DISTINCT company_key FROM {$table}
          WHERE is_current = 1 AND company_key IS NOT NULL AND company_key <> ''"
    );
    $keys = is_array($keys) ? $keys : array();

    $claims = array();
    foreach ($keys as $key) {
        $slug = tit_company_slug($key);
        if ($slug === '') continue;
        $claims[$slug][] = $key;
    }

    $map = array();
    $collisions = array();
    $disambiguated = array();
    foreach ($claims as $slug => $owners) {
        if (count($owners) === 1) {
            // Stored only when the canonical form differs from the legacy
            // one; the rest are already reachable by the direct comparison.
            if ($slug !== tit_company_legacy_slug($owners[0])) {
                $map[$slug] = $owners[0];
            }
            continue;
        }

        // More than one CURRENT key folds to this slug. If exactly one
        // owner's own spelling is why -- the rest arrived only because
        // tit_company_slug() deleted a script it does not render -- that one
        // owner keeps the slug outright (a live key always wins, the same
        // rule the historical map below applies) and every other owner gets
        // its own percent-encoded URL instead of being refused. See
        // tit_company_slug_drops_script(): 'indigo' vs '인디고' does NOT
        // qualify for this, because '인디고' romanises to real Latin content
        // rather than losing it, so both sides are a genuine ambiguity and
        // stay refused below, exactly as before this function existed.
        $lossy = array();
        $clean = 0;
        foreach ($owners as $owner) {
            if (tit_company_slug_drops_script($owner)) {
                $lossy[] = $owner;
            } else {
                $clean++;
            }
        }

        // ...and the same when NO owner is clean: every owner reached this
        // slug only because a script was deleted ('sk 海力士' SK Hynix and
        // 'sk 电信' SK Telecom both fold to 'sk'). Nobody's own spelling is
        // 'sk', so nobody keeps it; each gets its own percent-encoded URL
        // rather than both being refused (ops_status [1c], 2026-10-19).
        if ($clean <= 1) {
            $ok = true;
            $fallbacks = array();
            foreach ($lossy as $owner) {
                $fallback = tit_company_slug_disambiguated($owner);
                // The fallback has to actually be free: not another CURRENT
                // key's own canonical slug ($claims, built before any of this
                // ran), and not already claimed by a sibling in this same
                // collision. Neither happens today -- refusing instead of
                // guessing if one ever does.
                if ($fallback === '' || isset($claims[$fallback]) || isset($fallbacks[$fallback])) {
                    $ok = false;
                    break;
                }
                $fallbacks[$fallback] = $owner;
            }
            if ($ok) {
                foreach ($fallbacks as $fallback => $owner) {
                    $map[$fallback] = $owner;
                    $disambiguated[$owner] = $fallback;
                }
                continue;
            }
        }

        $collisions[$slug] = true;
    }

    // THE PRE-1.88.0 CANONICAL FORM, so romanising Hangul does not 404 the ten
    // URLs it moves. Same map, same two refusals, and they are applied in that
    // order deliberately: a live key's claim outranks any historical one, and
    // an old form two keys both produced ('ai', from both '오픈ai' and
    // '페르소나ai') is ambiguous and is refused rather than guessed -- which is
    // no loss, because a colliding slug was never served in the first place.
    $was = array();
    foreach ($keys as $key) {
        $old = tit_company_slug_preromanisation($key);
        if ($old === '') continue;
        $was[$old][] = $key;
    }
    foreach ($was as $old => $owners) {
        if (count($owners) > 1) continue;      // ambiguous
        if (isset($claims[$old])) continue;    // a live key holds it and wins
        if (isset($map[$old])) continue;       // already resolvable
        $map[$old] = $owners[0];
    }

    $memo = array(
        'map'           => $map,
        'collisions'    => $collisions,
        'moved'         => tit_company_moved_slugs($claims),
        'disambiguated' => $disambiguated,
    );
    // Dropped by tit_flush_caches() on every write, so a new employer appears
    // as soon as its row lands rather than up to two hours later.
    set_transient('tit_company_slug_index', $memo, 2 * HOUR_IN_SECONDS);
    return $memo;
}

/**
 * slug -> the company_key that a superseded revision's slug now belongs to.
 *
 * One query, joining each withdrawn revision to the current revision of the
 * same signal. Only rows where the key actually MOVED come back, so this is
 * empty until a key correction runs and small forever after — a correction
 * moves employers, and there have been eleven.
 *
 * BOTH slug forms of the old key are indexed, canonical and pre-1.46, because
 * both were live URLs for it. The old key '-operative group' canonicalises to
 * "operative-group" (the leading hyphen is trimmed) and legacy-slugs to
 * "-operative-group", and the sitemap published the first.
 *
 * Two refusals, and they are the same refusal the collision map makes:
 *
 *  - a slug a CURRENT key claims is never redirected. A live employer owning
 *    the URL outranks any history of it, and this is not hypothetical: a merge
 *    like "perma-fix" -> "perma fix" leaves both keys on one slug, which the
 *    surviving employer still serves.
 *  - a slug two moved keys claim, pointing at different employers, is dropped
 *    rather than resolved to whichever the query returned first.
 *
 * @param array $claims canonical slug -> the current keys claiming it.
 */
function tit_company_moved_slugs($claims) {
    global $wpdb;
    $table = tit_table_name();

    // The aliases are `prev` and `live`, not the obvious `old` and `new`.
    // MySQL has reserved both of those at one version or another for row
    // aliases, and an unquoted reserved word here is a parse error that takes
    // out every company page at once. The harness runs on SQLite and would not
    // catch it, so the safe names are the ones written.
    $pairs = $wpdb->get_results(
        "SELECT DISTINCT prev.company_key AS old_key, live.company_key AS new_key
           FROM {$table} prev
           INNER JOIN {$table} live
                   ON live.signal_id = prev.signal_id AND live.is_current = 1
          WHERE prev.is_current = 0
            AND prev.company_key <> live.company_key
            AND prev.company_key <> ''",
        ARRAY_A
    );
    if (!is_array($pairs) || !$pairs) return array();

    $moved = array();
    $ambiguous = array();
    foreach ($pairs as $pair) {
        $forms = array(
            tit_company_slug($pair['old_key']),
            tit_company_legacy_slug($pair['old_key']),
        );
        foreach (array_unique($forms) as $slug) {
            if ($slug === '' || isset($claims[$slug]) || isset($ambiguous[$slug])) continue;
            if (isset($moved[$slug]) && $moved[$slug] !== $pair['new_key']) {
                unset($moved[$slug]);
                $ambiguous[$slug] = true;
                continue;
            }
            $moved[$slug] = $pair['new_key'];
        }
    }
    return $moved;
}

/**
 * The slug actually PUBLISHED for this employer: the plain fold, unless the
 * collision index gave this exact key a percent-encoded escape hatch (see
 * tit_company_slug_drops_script() and tit_company_slug_index()), in which case
 * that is the real, reachable, non-colliding URL for it.
 *
 * tit_company_url() and the redirect check in tit_company_template() both go
 * through this rather than tit_company_slug() directly, so a link to '日本ibm'
 * is never generated as '/company/ibm/' -- IBM's own URL -- again.
 */
function tit_company_canonical_slug($company_key) {
    $index = tit_company_slug_index();
    if (isset($index['disambiguated'][$company_key])) {
        return $index['disambiguated'][$company_key];
    }
    return tit_company_slug($company_key);
}

/**
 * Whether this employer has a URL we can publish.
 *
 * Two ways to fail, and only two, now that the slug transliterates and a
 * script-dropping collision can be disambiguated instead of refused:
 *
 *  - nothing survives canonicalisation, so there is no ASCII slug at all (one
 *    Hebrew key);
 *  - two keys claim the same canonical slug, NEITHER of them because the other
 *    side's script got silently deleted -- a genuine ambiguity ('indigo' /
 *    '인디고'), so the URL stays refused rather than served to a guess.
 *
 * A key that fails either is not indexable AND not in the sitemap, which is the
 * same single decision the threshold goes through, for the same reason: a URL
 * in a sitemap has to be a promise, and a sitemap full of 404s or of pages
 * showing half an employer is what gets a whole set distrusted.
 */
function tit_company_servable_slug($company_key) {
    $index = tit_company_slug_index();
    if (isset($index['disambiguated'][$company_key])) return true;
    $slug = tit_company_slug($company_key);
    if ($slug === '' || preg_match('/[^a-z0-9-]/', $slug)) return false;
    return !isset($index['collisions'][$slug]);
}

function tit_company_url($company_key) {
    return home_url('/' . TIT_COMPANY_BASE . '/' . tit_company_canonical_slug($company_key) . '/');
}

function tit_company_sitemap_url() {
    return home_url('/' . TIT_COMPANY_SITEMAP_PATH);
}

/**
 * Rows for one employer, newest first, looked up BY SLUG, in two steps.
 *
 * STEP 1 is the pre-1.46 comparison and it is kept exactly as it was, because
 * every /company/ URL that has ever worked on this site is of that shape and
 * has to keep resolving. It is done in SLUG SPACE:
 *
 *   REGRESSION NOTE (fixed 2026-07-28, confirmed live): the lookup once rebuilt
 *   the key from the slug with hyphens -> spaces. That mapping is not
 *   reversible: company_key legitimately contains hyphens (key "reme-d" renders
 *   /company/reme-d/, which un-slugged to "reme d" and 404ed). The space ->
 *   hyphen direction IS total, so the match is REPLACE(company_key,' ','-') =
 *   slug. Never reintroduce a slug -> key conversion here.
 *
 * STEP 2 handles the canonical slugs that step 1 cannot express, because they
 * involve transliteration SQL has no function for: "b-and-m-retail" for
 * "b & m retail", "atkinsrealis-uk" for "atkinsréalis uk". Those go through the
 * small precomputed index, and then match company_key exactly on its own index.
 * This is still not a slug -> key conversion: the index is built by applying the
 * forward mapping to every key and remembering the result.
 *
 * STEP 3 is the slug of a key that has since been CORRECTED. Nothing current
 * claims it, but a superseded revision does, and the signal that revision
 * belongs to is still here under its new key. Returning that employer's current
 * rows makes tit_company_template() redirect to the canonical URL by the same
 * comparison it already runs for a pre-1.46 slug, so the caller needs no new
 * branch and there is no second redirect rule to keep in step with the first.
 *
 * The three steps are ordered this way so the common path is one indexed query
 * and touches no map at all, and so a live employer can never be redirected
 * away from a URL it holds.
 */
function tit_company_rows($slug) {
    global $wpdb;
    $table = tit_table_name();
    $columns = "headline, summary, talent_readthrough, company, company_key, pillar, signal_direction,
                city, region, country, hq_city, hq_country, state, functions, industry,
                headcount, funding_amount, funding_amount_usd, funding_stage, money_basis,
                confidence, source_url, source_name, archive_url,
                published_date, captured_at, collector, language";
    $order = "ORDER BY COALESCE(published_date, DATE(captured_at)) DESC";

    $rows = $wpdb->get_results($wpdb->prepare(
        "SELECT {$columns} FROM {$table}
          WHERE is_current = 1 AND REPLACE(company_key, ' ', '-') = %s {$order}",
        $slug
    ), ARRAY_A);
    if ($rows) return $rows;

    $index = tit_company_slug_index();
    $key = '';
    if (!empty($index['map'][$slug]))        $key = $index['map'][$slug];
    elseif (!empty($index['moved'][$slug]))  $key = $index['moved'][$slug];
    if ($key === '') return array();

    return $wpdb->get_results($wpdb->prepare(
        "SELECT {$columns} FROM {$table}
          WHERE is_current = 1 AND company_key = %s {$order}",
        $key
    ), ARRAY_A) ?: array();
}

/** Figures come from the same timeline and freshness line shown on the profile. */
function tit_company_content_indexable($rows) {
    $sources = array_filter(array_column($rows, 'source_name'));
    return function_exists('tit_generated_page_indexable')
        && tit_generated_page_indexable($rows, array('headline', 'talent_readthrough'),
                                        array(count($rows), count(array_unique($sources))));
}

/**
 * Everything the page, its title, its description and the gate need, derived
 * from the rows we already have without another query.
 *
 * Every figure here is a sum or a count of stored rows. Nothing is inferred and
 * nothing is carried over from a previous render.
 */
function tit_company_profile($rows) {
    $docs = array();
    $kinds = array();
    $funding_usd = 0;
    $leadership = 0;
    $verified = 0;
    $tracked_since = '';
    $last_updated = '';
    $latest_place = '';

    foreach ($rows as $r) {
        if (!empty($r['source_url']))  $docs[$r['source_url']]   = true;
        if (!empty($r['source_name'])) $kinds[$r['source_name']] = true;
        // An employer's "total raised" is the same claim the dashboard's is,
        // so it takes the same test. Without it a company page added up its
        // own divestiture price and any fund it closed and called the result
        // money it had raised. tit_money_basis_summable() is the one value.
        $summable = function_exists('tit_money_basis_summable')
            ? tit_money_basis_summable() : 'company_raise';
        if (!empty($r['funding_amount_usd'])
            && ($r['money_basis'] ?? '') === $summable) {
            $funding_usd += (float) $r['funding_amount_usd'];
        }
        if ($r['pillar'] === 'leadership_change') $leadership++;
        if ($r['confidence'] === 'verified') $verified++;

        /*
          "Tracked since" is the date of the EARLIEST DOCUMENT, not the date we
          first read one.

          It was MIN(captured_at), which is when this pipeline happened to
          collect the row. Every one of the 15,711 current rows was captured in
          July 2026, because that is when the backfills ran, so all 715 indexable
          profiles said "since July 2026" -- while the same page said "last
          update 3 months ago" a few lines away, because published_date runs back
          to 2017. Two dates from one employer's history contradicting each other
          on one screen, and both of them in the meta description.

          COALESCE(published_date, DATE(captured_at)) is the expression the
          dashboard's span note and the place pages already use for exactly this
          reason (shortcodes.php's $date_expr, places.php's own). A row whose
          source stated no date falls back to when we saw it, which is the only
          answer left and is never earlier than the truth.
        */
        $dated = substr((string) ($r['published_date'] ?? ''), 0, 10);
        $seen = $dated !== '' ? $dated : substr((string) $r['captured_at'], 0, 10);
        if ($seen && ($tracked_since === '' || $seen < $tracked_since)) $tracked_since = $seen;
        if ($seen && $seen > $last_updated) $last_updated = $seen;

        if ($latest_place === '') {
            $place = $r['city'] ?: $r['hq_city'];
            $cc    = $r['country'] ?: $r['hq_country'];
            $latest_place = trim(($place ? $place . ', ' : '') . tit_country_name($cc), ', ');
        }
    }

    $n_docs  = count($docs);
    $n_kinds = count($kinds);

    return array(
        'name'          => $rows ? $rows[0]['company'] : '',
        'updates'       => count($rows),
        'documents'     => $n_docs,
        'kinds'         => $n_kinds,
        'funding_usd'   => $funding_usd,
        'leadership'    => $leadership,
        'verified'      => $verified,
        'tracked_since' => $tracked_since,
        'last_updated'  => $last_updated,
        'place'         => $latest_place,
        'indexable'     => tit_company_meets_threshold($n_docs, $n_kinds)
                           && tit_company_servable_slug($rows ? $rows[0]['company_key'] : '')
                           && tit_company_content_indexable($rows),
    );
}

/**
 * Rows and profile for the slug currently being rendered, computed once.
 *
 * The title filter, the head tags and the body all need the same figures, and
 * they run at three different points in the request.
 */
function tit_company_current($slug = null) {
    static $cache = array();
    if ($slug === null) {
        $var = get_query_var('tit_company');
        if (!$var) return null;
        // Decode FIRST: sanitize_text_field() deletes %xx octets, which turned a
        // disambiguated (percent-encoded) slug into a 404 (finish line 2026-11-18).
        $slug = sanitize_text_field(rawurldecode($var));
    }
    if (!isset($cache[$slug])) {
        $rows = tit_company_rows($slug);
        $cache[$slug] = $rows
            ? array('slug' => $slug, 'rows' => $rows, 'profile' => tit_company_profile($rows))
            : false;
    }
    return $cache[$slug] ?: null;
}

/** Reader-facing wording for the four stored directions. */
function tit_company_direction_labels() {
    /*
      A THIRD VOCABULARY FOR THE SAME FOUR VALUES, AND IT WAS STILL HERE.

      The dashboard retired "Hiring up" and "Cutting back" and
      tests/php/render_dashboard.php asserts they cannot come back to that page.
      Nothing said the same about this one, so a reader who clicked an employer's
      name went from "Cutting Roles" on the card straight to "Cutting back" on
      their page, and had to work out that the two were one thing. That is the
      exact defect the shared card contract exists to stop, happening inside a
      single repo. One definition now, and it is the shared one.
      See docs/card-contract.json.
    */
    return tit_direction_labels();
}

/** Reader-facing wording for the four stored pillars. */
function tit_company_pillar_labels() {
    return array(
        'company_development' => 'Growing and expanding',
        'leadership_change'   => 'Leadership moves',
        'rewards_comp'        => 'Pay and benefits',
        'how_we_work'         => 'Ways of working',
    );
}

/**
 * The one line a reader glances at before deciding to read on: what the most
 * recent signal was, and how long ago.
 *
 * Read off the newest row only, never averaged over the timeline. An employer
 * whose last three years were quiet and whose last week was a funding round is
 * described by the funding round.
 *
 * Dates can legitimately sit in the future here: a pay-versus-performance table
 * is filed for a fiscal year that has not ended. A future date is printed as a
 * date rather than being run through a "time ago" that would read "3 months
 * ago" for something that has not happened.
 */
function tit_company_status_line($rows) {
    if (!$rows) return '';
    $r = $rows[0];

    $stages = function_exists('tit_funding_stage_labels') ? tit_funding_stage_labels() : array();
    $what = '';
    if (!empty($r['funding_stage']) && isset($stages[$r['funding_stage']])) {
        $what = 'Funding reported, ' . $stages[$r['funding_stage']];
    } elseif (!empty($r['funding_amount_usd'])
              && ($r['money_basis'] ?? '') === (function_exists('tit_money_basis_summable')
                                                ? tit_money_basis_summable() : 'company_raise')
              && function_exists('tit_money_short')) {
        // Our parsed dollars, never the source's string. Same rule and same
        // reason as tit_amount_raised_html below the timeline.
        $what = 'Funding reported, ' . tit_money_short((float) $r['funding_amount_usd']);
    } elseif (!empty($r['funding_amount'])
              && function_exists('tit_amount_names_a_currency')
              && tit_amount_names_a_currency($r['funding_amount'])) {
        $what = 'Funding reported, ' . $r['funding_amount'];
    } elseif (!empty($r['funding_amount'])) {
        // An amount we could not read and whose string names no currency. The
        // event is real and is still reported; the unreadable figure is not.
        $what = 'Funding reported';
    } else {
        $directions = tit_company_direction_labels();
        $pillars    = tit_company_pillar_labels();
        $what = $directions[$r['signal_direction']] ?? '';
        if ($what === '' || $r['signal_direction'] === 'neutral') {
            $what = $pillars[$r['pillar']] ?? 'Update reported';
        }
    }

    $when = $r['published_date'] ?: substr((string) $r['captured_at'], 0, 10);
    $ts = $when ? strtotime($when . ' 00:00:00 UTC') : 0;
    if (!$ts) return $what;
    if ($ts > time()) {
        return sprintf('%s, dated %s', $what, $when);
    }
    return sprintf('%s, last update %s ago', $what, human_time_diff($ts, time()));
}

/**
 * The stats strip. A tile reading "0" or a dash is not a fact, it is an empty
 * slot, and four of those make a young profile look broken. Only what we hold.
 */
function tit_company_facts($profile) {
    $facts = array();
    $facts[] = array(
        number_format_i18n($profile['updates']),
        $profile['updates'] === 1 ? 'update tracked' : 'updates tracked',
    );
    if ($profile['funding_usd'] > 0 && function_exists('tit_money_short')) {
        $facts[] = array(tit_money_short($profile['funding_usd']), 'disclosed funding');
    }
    if ($profile['leadership'] > 0) {
        $facts[] = array(
            number_format_i18n($profile['leadership']),
            $profile['leadership'] === 1 ? 'leadership change' : 'leadership changes',
        );
    }
    if ($profile['tracked_since']) {
        $ts = strtotime($profile['tracked_since'] . ' 00:00:00 UTC');
        $facts[] = array($ts ? date_i18n('j M Y', $ts) : $profile['tracked_since'], 'tracked since');
    }
    if ($profile['place']) {
        $facts[] = array($profile['place'], 'where');
    }
    return $facts;
}

function tit_company_template() {
    if (!get_query_var('tit_company')) return;
    $current = tit_company_current();

    if (!$current) {
        status_header(404);
        nocache_headers();
        // A company we hold nothing for is a 404, not an empty page. An empty
        // page for every possible slug is a doorway-page pattern.
        include get_404_template();
        exit;
    }

    /*
     * One URL per employer. A profile reached by its pre-1.46 slug redirects to
     * the canonical one, permanently, so no link that has ever worked breaks
     * and no employer is indexable at two addresses.
     *
     * This cannot loop: the canonical slug resolves to the same key, and the
     * comparison is then equal. It is skipped for a key with no servable
     * canonical form, which would otherwise redirect to a URL that 404s.
     *
     * $current['slug'] is always rawurldecode()d (see tit_company_current()),
     * raw UTF-8. tit_company_canonical_slug() is not, for a disambiguated key
     * -- it is the percent-encoded href tit_company_url() publishes, by
     * design the same shape tit_company_slug_disambiguated() produces. Decode
     * before comparing so visiting that exact URL does not loop back on
     * itself; for every other key this is a no-op, since their canonical
     * slugs contain no '%' to decode.
     */
    $canonical = tit_company_canonical_slug($current['rows'][0]['company_key']);
    if (rawurldecode($canonical) !== $current['slug']
            && tit_company_servable_slug($current['rows'][0]['company_key'])) {
        wp_safe_redirect(tit_company_url($current['rows'][0]['company_key']), 301);
        exit;
    }

    // Below the threshold: the page renders and stays linkable, but is not
    // offered to a search engine and is not in the sitemap. Sent as a header
    // rather than only as a meta tag, so it applies whatever an SEO plugin
    // decides to print into the head of a route it does not recognise.
    if (!$current['profile']['indexable']) {
        header('X-Robots-Tag: noindex, follow', true);
    }

    tit_company_render($current['rows'], $current['slug'], $current['profile']);
    exit;
}
add_action('template_redirect', 'tit_company_template');

function tit_company_render($rows, $key, $profile) {
    // Everything below derives from the KEY WE RESOLVED, never from the slug
    // that was requested. Two slugs now reach this page (the canonical one and
    // the pre-1.46 one, which 301s), so the requested slug is not a stable
    // identity and using it would put the wrong URL in the canonical tag and
    // in the structured data.
    $company_key = $rows[0]['company_key'];
    $name = $profile['name'];
    $labels = tit_company_pillar_labels();
    $directions = tit_company_direction_labels();
    $status = tit_company_status_line($rows);
    $facts = tit_company_facts($profile);

    // Block theme, so never get_header(): see tit_render_header(). Company
    // profiles are the SEO surface, and they were the pages shipping with no
    // logo and no navigation.
    if (function_exists('tit_render_header')) tit_render_header(); else get_header();
    ?>
    <div class="tit-wrap tit-company">
      <?php // Same trail as the BreadcrumbList in the head (includes/breadcrumbs.php).
      if (function_exists('tit_breadcrumbs_html')) echo tit_breadcrumbs_html(
          tit_breadcrumbs_company_trail($name, tit_company_url($company_key))); ?>

      <?php
      // The header card (includes/company_layout.php): avatar, name, status,
      // industry and headquarters chips, and the visible twin of dateModified
      // (includes/freshness.php). The fallback is the plain h1 and status
      // line, for the seconds an FTP deploy has company.php without it.
      $freshness = function_exists('tit_freshness_line')
          ? tit_freshness_line($profile['last_updated'] ?? '', $profile['kinds']) : '';
      if (function_exists('tit_company_header_html')) {
          echo tit_company_header_html($name, (string) $status,
              tit_company_chips($rows, $profile), $freshness);  // escaped there
      } else { ?>
        <h1><?php echo esc_html($name); ?></h1>
        <?php if ($status) : ?><p class="tit-status"><?php echo esc_html($status); ?></p><?php endif;
        echo $freshness;
      } ?>
      <?php // Tracked sign-up line inside the first screen (includes/atr_signup_cta.php);
      // the "Is X hiring?" section further down keeps its own button.
      if (function_exists('tit_atr_cta_line_html')) echo tit_atr_cta_line_html('company_top', 'Resume check');
      // The same employer in the layoff tracker (includes/cross_links.php).
      if (function_exists('tit_cross_links_html')) echo tit_cross_links_html('company', tit_company_slug($key), $name); ?>

      <?php // GLEIF LEI, only on a unique name + country match (includes/company_lei.php).
      $lei = function_exists('tit_company_lei') ? tit_company_lei($company_key) : '';
      if ($lei !== '') echo tit_company_lei_html($lei);  // built and escaped there ?>

      <h2 class="tit-co-h2 tit-co-glance">At a glance</h2>
      <div class="tit-stats tit-stats-<?php echo count($facts); ?>">
        <?php foreach ($facts as [$n, $label]) : ?>
          <div class="tit-stat">
            <span class="tit-n<?php echo is_string($n) && strlen($n) > 3 ? ' tit-n-word' : ''; ?>"><?php echo esc_html($n); ?></span>
            <span class="tit-l"><?php echo esc_html($label); ?></span>
          </div>
        <?php endforeach; ?>
      </div>

      <?php
      // Job-posting volume, when we have been counting this employer's own
      // board. Guarded: an FTP deploy can land company.php before
      // board_series.php, and a hard call would fatal the page for the seconds
      // in between.
      // board_series.php matches on the LEGACY slug form (it does its own
      // str_replace(' ', '-') against the key it was given), so it is handed
      // that form explicitly rather than whichever slug the reader arrived on.
      // Open roles now: up to five titles linking to the employer's own apply
      // page, '' when there are none or the daily snapshot is stale.
      if (function_exists('tit_open_roles_company_block')) {
          echo tit_open_roles_company_block($company_key);  // built and escaped there
      }
      if (function_exists('tit_board_series_panel')) {
          echo tit_board_series_panel(tit_company_legacy_slug($company_key));  // built and escaped there
      }
      // H-1B Labor Condition Applications, on an EXACT employer-name match
      // only ('' otherwise). Guarded for the FTP race like the panel above.
      if (function_exists('tit_h1b_company_panel')) {
          echo tit_h1b_company_panel($rows);  // built and escaped there
      }
      ?>

      <?php if (!$profile['indexable']) : ?>
        <p class="tit-thin">
          This profile is thin because we hold
          <?php echo $profile['documents'] === 1
                ? 'one source document'
                : esc_html(number_format_i18n($profile['documents'])) . ' source documents'; ?>
          on <?php echo esc_html($name); ?> so far, not because nothing else has
          happened there. We only publish what we have read on a primary source
          and can link to. So a profile fills up as filings and reports come in,
          and we never seed it from an estimate. We keep profiles at this stage
          out of our sitemap and mark them noindex until they carry enough to
          be worth a search result of their own.
        </p>
      <?php endif; ?>

      <section class="tit-co-section" aria-labelledby="tit-co-timeline-h">
      <h2 id="tit-co-timeline-h" class="tit-co-h2">Signal timeline</h2>
      <p class="tit-note">
        Everything we hold on <?php echo esc_html($name); ?>, newest first.
        Every line links to the filing or report it came from.
      </p>
      <ol class="tit-timeline">
        <?php foreach ($rows as $r) :
            $place = $r['city'] ?: $r['hq_city'];
            $cc    = $r['country'] ?: $r['hq_country'];
            $where = trim(($place ? $place . ', ' : '') . tit_country_name($cc), ', '); ?>
          <li class="tit-event">
            <div class="tit-event-when">
              <?php echo esc_html($r['published_date'] ?: substr($r['captured_at'], 0, 10)); ?>
            </div>
            <div class="tit-event-body">
              <span class="tit-tag tit-<?php echo esc_attr($r['signal_direction']); ?>">
                <?php echo esc_html($directions[$r['signal_direction']] ?? $r['signal_direction']); ?>
              </span>
              <span class="tit-tag"><?php echo esc_html($labels[$r['pillar']] ?? $r['pillar']); ?></span>
              <h3 class="tit-h"<?php echo tit_lang_attr($r); ?>><?php echo esc_html($r['headline']); ?></h3>
              <p class="tit-rt"><?php echo esc_html($r['talent_readthrough']); ?></p>
              <p class="tit-event-meta">
                <?php if ($where) : ?><?php echo esc_html($where); ?> · <?php endif; ?>
                <?php if ($r['headcount']) : ?><strong><?php echo (int) $r['headcount']; ?></strong> roles · <?php endif; ?>
                <?php /* Never the source's raw string. tit_amount_raised_html
                         prints OUR parsed dollars when we have them, the
                         source's words when they name a currency, and nothing
                         at all otherwise - because "93.175 millones" in bold
                         followed by "raised" told an English reader a number
                         the source never wrote. */
                       $tit_raised = function_exists('tit_amount_raised_html')
                           ? tit_amount_raised_html($r) : '';
                       if ($tit_raised) : ?><?php echo $tit_raised; ?> · <?php endif; ?>
                <?php /* The same reader-facing labels as the dashboard table.
                         A profile page reading "rumored" while the tracker it
                         links from reads "Unconfirmed" is one product speaking
                         two languages. */ ?>
                <span class="tit-conf tit-c-<?php echo esc_attr($r['confidence']); ?>"><?php
                  $conf_labels = function_exists('tit_confidence_labels') ? tit_confidence_labels() : array();
                  echo esc_html($conf_labels[$r['confidence']] ?? $r['confidence']); ?></span>
                · <a href="<?php echo esc_url($r['source_url']); ?>"<?php echo tit_hreflang_attr($r); ?> rel="nofollow noopener" target="_blank"><?php echo esc_html($r['source_name']); ?></a>
                <?php /* Three states, one vocabulary with the dashboard cards:
                         a snapshot link when the Internet Archive holds a copy,
                         the derived we-re-check-by sentence when this row's
                         collector is one the archive schedule covers, nothing
                         on filings a government already preserves. The sentence
                         and its date come from tit_archive_pending_note(), the
                         single derivation. */ ?>
                <?php if (!empty($r['archive_url'])) : ?>
                  · <a href="<?php echo esc_url($r['archive_url']); ?>" rel="nofollow noopener" target="_blank">archived copy</a>
                <?php else :
                    $tit_wait = tit_archive_pending_note($r['collector'] ?? '');
                    if ($tit_wait !== '') : ?>
                  · <span class="tit-archive-wait"><?php echo esc_html($tit_wait); ?></span>
                <?php endif; endif; ?>
              </p>
            </div>
          </li>
        <?php endforeach; ?>
      </ol>
      </section>

      <?php // A pasteable reference, server-rendered, above the provenance note.
                  // function_exists is the FTP-deploy race guard.
                  if (function_exists('tit_cite_box_html')) {
                      echo tit_cite_box_html($name, tit_company_url($company_key)); // escaped inside
                  } ?>

      <section class="tit-co-follow" aria-label="Follow <?php echo esc_attr($name); ?>">
      <?php // Follow by RSS (includes/feed.php) and by email (the sibling's
      // form, includes/follow.php); both guarded for the FTP race.
      if (function_exists('tit_feed_follow_url'))
          echo tit_feed_follow_html($name, tit_feed_follow_url('company', $company_key));
      if (function_exists('tit_follow_form')) echo tit_follow_form('company', $company_key, $name); ?>
      </section>

      <?php if ($profile['indexable']) echo tit_company_directory_html($company_key); ?>

      <?php if (function_exists('tit_company_method_html')) {
          echo tit_company_method_html($name, home_url('/talent-intelligence-tracker/'),
              home_url('/talent-intelligence-tracker/sources/'), tit_company_cta_url($name));  // escaped there
      } else { ?>
      <p class="tit-cite">
        The read-through on each line is our interpretation. The headline and
        figures come from the linked source. Data licensed CC BY 4.0.
        <a href="<?php echo esc_url(home_url('/talent-intelligence-tracker/')); ?>">talent market signals tracker</a>
      </p>
      <?php } ?>
    </div>

    <?php
    /*
     * Structured data describes ONLY what is on the page above it: the
     * employer's name, its URL, and the updates rendered in the timeline. The
     * sibling tracker earned a manual-action risk by emitting identical
     * FAQPage markup across roughly 1,830 URLs where the answers were not
     * visible anywhere in the document, so nothing is asserted here that a
     * reader cannot read.
     *
     * Emitted on indexable profiles only. On a noindex page it would be markup
     * addressed to a crawler that has been told not to index the page.
     */
    if ($profile['indexable']) : ?>
    <script type="application/ld+json"><?php
      $visible = array_slice($rows, 0, 10);
      echo wp_json_encode(tit_company_jsonld($name, tit_company_url($company_key), $visible, $lei),
                          JSON_UNESCAPED_SLASHES | JSON_HEX_TAG | JSON_HEX_AMP);
    ?></script>
    <?php endif;
    if (function_exists('tit_render_footer')) tit_render_footer('company'); else get_footer();
}

/**
 * PURE apart from tit_publisher_org(). The employer (with the news items it
 * is the subject of, each dated) plus the page itself, published by the
 * Organization "Ask The Recruiter" (SEO audit 2026-10-12 #5).
 */
function tit_company_jsonld($name, $url, $visible, $lei = '') {
    $items = array_map('tit_news_item_node', (array) $visible);
    $dates = array();
    foreach ($items as $it) if (!empty($it['dateModified'])) $dates[] = $it['dateModified'];
    $page = array('@type' => 'WebPage', 'url' => $url, 'name' => $name,
                  'about' => array('@id' => $url . '#employer'), 'publisher' => tit_publisher_org());
    if ($dates) $page['dateModified'] = max($dates);
    $org = array('@type' => 'Organization', '@id' => $url . '#employer', 'name' => $name,
                 'url' => $url, 'subjectOf' => $items);
    // LEI only when one was asserted (GLEIF, unique name + country match).
    if ($lei !== '' && function_exists('tit_company_lei_jsonld')) {
        $org = array_merge($org, tit_company_lei_jsonld($lei));
    }
    return array(
        '@context' => 'https://schema.org',
        '@graph'   => array(
            $org,
            $page,
        ),
    );
}

/**
 * Title, from live figures. Sentence case, no em-dash, no superlative.
 *
 * The count is read on render like everything else, so a profile that gained
 * two updates this morning says so this morning.
 */
function tit_company_title($title) {
    $current = tit_company_current();
    if (!$current) return $title;
    $p = $current['profile'];
    // Title-cased with the legal suffix dropped when the SEO helpers are loaded.
    $text = function_exists('tit_company_seo_title') ? tit_company_seo_title($p['name'], $p['updates'])
          : mb_substr($p['name'], 0, 59, 'UTF-8');
    return esc_html($text);
}
add_filter('pre_get_document_title', 'tit_company_title');

/**
 * Description, canonical and the robots directive, all from the live row set.
 *
 * These routes are not queries the SEO plugin recognises (the same reason the
 * sources page shipped with no title on 1.30.1), so if this file does not print
 * them nothing does.
 */
function tit_company_head() {
    $current = tit_company_current();
    if (!$current) return;
    $p = $current['profile'];

    $bits = array(sprintf(
        '%s %s tracked for %s',
        number_format_i18n($p['updates']),
        $p['updates'] === 1 ? 'update' : 'updates',
        $p['name']
    ));
    if ($p['tracked_since']) {
        $ts = strtotime($p['tracked_since'] . ' 00:00:00 UTC');
        if ($ts) $bits[0] .= ' since ' . date_i18n('F Y', $ts);
    }
    if ($p['funding_usd'] > 0 && function_exists('tit_money_short')) {
        $bits[] = tit_money_short($p['funding_usd']) . ' disclosed funding';
    }
    if ($p['leadership'] > 0) {
        $bits[] = $p['leadership'] . ($p['leadership'] === 1 ? ' leadership change' : ' leadership changes');
    }
    // The current count from the employer's own job board, with the date we
    // read it, when we have one (owner-approved 2026-10-12). board_series.php
    // can land after this file mid-deploy, hence function_exists.
    if (function_exists('tit_board_series_open_roles')) {
        $roles = tit_board_series_open_roles(tit_company_legacy_slug($current['rows'][0]['company_key']));
        if ($roles) {
            $bits[] = sprintf('%s open roles on its job board on %s',
                              number_format_i18n($roles[0]), $roles[1]);
        }
    }
    $status = tit_company_status_line($current['rows']);
    $desc = implode('. ', array_filter(array(
        implode(', ', $bits),
        $status,
        'Each linked to the filing or report behind it',
    ))) . '.';
    // Search results cut a description around 160 characters; a sentence that
    // ends mid-figure is worse than a shorter one.
    // Keep the description under 155 characters.
    $desc = function_exists('tit_seo_cap_description') ? tit_seo_cap_description($desc)
          : mb_substr($desc, 0, 154, 'UTF-8');

    echo "\n" . '<meta name="description" content="' . esc_attr($desc) . '" />' . "\n";
    echo '<link rel="canonical" href="' . esc_url(tit_company_url($current['rows'][0]['company_key'])) . '" />' . "\n";
    if (function_exists('tit_seo_og_echo')) tit_seo_og_echo($desc, tit_company_url($current['rows'][0]['company_key']));
    // Follow this employer by RSS (includes/feed.php); guarded for the FTP race.
    if (function_exists('tit_feed_follow_url'))
        tit_feed_follow_link($p['name'], tit_feed_follow_url('company', $current['rows'][0]['company_key']));

    // The robots directive is NOT printed here. See tit_company_head_close().
}
add_action('wp_head', 'tit_company_head', 1);

/*
 * EXACTLY ONE ROBOTS TAG, whatever else is installed.
 *
 * Measured live on 1.45.0: a below-threshold profile served BOTH
 * "noindex, follow" from us and "follow, index" from the site's SEO plugin,
 * printed one after the other. Google resolves a conflict by taking the most
 * restrictive, so the page genuinely was noindex, but two head tags
 * contradicting each other is a defect an audit reports and a reader of the
 * source cannot resolve.
 *
 * The first fix named a plugin's filter, and it did nothing, because the tag
 * was coming from a DIFFERENT plugin than the fingerprint in the page
 * suggested. Naming a plugin pins us to that plugin and to its current hook
 * names, and gets this wrong again the day the site changes one. So the head is
 * buffered and every robots tag in it is replaced with ours. Same trick
 * tit_render_header() already uses to supply a <title> only when nothing else
 * did, and it does not care what is installed.
 *
 * The X-Robots-Tag header goes out independently in tit_company_template(), so
 * even a request where this buffer never closes cannot leave a thin profile
 * indexable.
 */
function tit_company_head_open() {
    if (!tit_company_current()) return;
    ob_start();
}
add_action('wp_head', 'tit_company_head_open', 0);

function tit_company_head_close() {
    $current = tit_company_current();
    if (!$current) return;
    $head = ob_get_clean();

    $head = preg_replace('#<meta\s+name=(["\'])robots\1[^>]*>#i', '', $head);
    $directive = $current['profile']['indexable'] ? 'index, follow' : 'noindex, follow';
    echo '<meta name="robots" content="' . esc_attr($directive) . '" />' . "\n" . $head;
}
add_action('wp_head', 'tit_company_head_close', 9999);

/*
 * ---------------------------------------------------------------------------
 * THE SITEMAP
 * ---------------------------------------------------------------------------
 *
 * /talent-intelligence-tracker/company-sitemap.xml, generated on request from
 * the current table. The SQL coverage check selects candidates and the profile
 * content check screens their timelines. The cache is cleared on writes.
 */
function tit_company_sitemap_entries() {
    $cache_key = 'tit_company_sitemap_' . md5(TIT_VERSION);
    $cached = get_transient($cache_key);
    if (is_array($cached)) return $cached;

    global $wpdb;
    $table = tit_table_name();
    $rows = $wpdb->get_results(
        "SELECT company_key, MAX(company) AS name,
                MAX(COALESCE(published_date, DATE(captured_at))) AS lastmod
           FROM {$table}
          WHERE is_current = 1 AND company_key IS NOT NULL AND company_key <> ''
          GROUP BY company_key
          " . tit_company_gate_having() . "
          ORDER BY company_key ASC",
        ARRAY_A
    );
    $rows = is_array($rows) ? $rows : array();

    // The same servability check the page's own indexable flag carries, so a
    // URL we cannot serve is never published. Done here rather than in SQL
    // because a byte-range test is one line of PHP and an unreadable REGEXP in
    // MySQL, and there are only a few hundred rows to walk.
    $rows = array_values(array_filter($rows, function ($r) {
        return tit_company_servable_slug($r['company_key']);
    }));

    if (!function_exists('tit_generated_page_indexable')) return array();

    // Read timeline fields for coverage-qualified companies only. Batch keys
    // to cap the result size without issuing a query for every profile.
    $entries = array();
    foreach (array_chunk($rows, 100) as $batch) {
        $keys = array_column($batch, 'company_key');
        $slots = implode(', ', array_fill(0, count($keys), '%s'));
        $content = $wpdb->get_results($wpdb->prepare(
            "SELECT company_key, headline, talent_readthrough, source_name, source_url
               FROM {$table} WHERE is_current = 1 AND company_key IN ({$slots})",
            $keys
        ), ARRAY_A);
        if (!is_array($content) || !empty($wpdb->last_error)) return array();

        $by_key = array();
        foreach ($content as $row) $by_key[$row['company_key']][] = $row;
        foreach ($batch as $entry) {
            if (tit_company_content_indexable($by_key[$entry['company_key']] ?? array())) {
                $entries[] = $entry;
            }
        }
    }

    // Two hours. The gate needs several documents to move, so this set changes
    // slowly, and the query groups the whole table. tit_flush_caches() drops
    // every tit_ transient on any write, so a real change is not waited for.
    set_transient($cache_key, $entries, 2 * HOUR_IN_SECONDS);
    return $entries;
}

/** Crawlable links from the tracker directory and between nearby entries in it. */
function tit_company_directory_html($company_key = null) {
    $entries = tit_company_sitemap_entries();
    if ($company_key !== null) {
        $position = array_search($company_key, array_column($entries, 'company_key'), true);
        if ($position === false) return '';
        $entries = array_slice($entries, max(0, $position - 2), 5);
    }

    $items = '';
    foreach ($entries as $entry) {
        if ($entry['company_key'] === $company_key) continue;
        $items .= '<li><a href="' . esc_url(tit_company_url($entry['company_key'])) . '">'
            . esc_html($entry['name'] ?? $entry['company_key']) . '</a></li>';
    }
    if ($items === '') return '';

    $heading = $company_key === null ? 'Company Profiles' : 'More Company Profiles';
    return '<h2 class="tit-place-h2">' . esc_html($heading) . '</h2>'
        . '<ul class="tit-place-list tit-place-grid">' . $items . '</ul>';
}

/**
 * WordPress adds a trailing slash to anything it does not recognise as a file,
 * so the sitemap answered 301 to .../company-sitemap.xml/ before serving. A
 * sitemap URL that redirects is a redirect reported in Search Console for every
 * fetch, and the slashed form is not a name anyone would submit. Measured on
 * 1.45.0, fixed here rather than by publishing the slashed URL.
 */
function tit_company_sitemap_no_canonical_redirect($redirect) {
    return get_query_var('tit_company_sitemap') ? false : $redirect;
}
add_filter('redirect_canonical', 'tit_company_sitemap_no_canonical_redirect');

function tit_company_sitemap_template() {
    if (!get_query_var('tit_company_sitemap')) return;

    $entries = tit_company_sitemap_entries();
    $today = gmdate('Y-m-d');

    status_header(200);
    header('Content-Type: application/xml; charset=UTF-8', true);
    header('X-Robots-Tag: noindex', true); // the sitemap itself is not a page

    echo '<?xml version="1.0" encoding="UTF-8"?>' . "\n";
    echo '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' . "\n";
    foreach ($entries as $e) {
        // A future-dated row (a fiscal year that has not ended) must not become
        // a future lastmod: crawlers treat that as a broken date.
        $lastmod = $e['lastmod'] && $e['lastmod'] <= $today ? $e['lastmod'] : $today;
        echo '  <url><loc>' . esc_url(tit_company_url($e['company_key'])) . '</loc>'
           . '<lastmod>' . esc_html($lastmod) . '</lastmod></url>' . "\n";
    }
    echo '</urlset>' . "\n";
    exit;
}
add_action('template_redirect', 'tit_company_sitemap_template');

/**
 * Advertise it in robots.txt, WHICH IS CURRENTLY INERT, and this is written
 * down rather than left as an assumption.
 *
 * Checked live 2026-07-29: /blog/robots.txt is a PHYSICAL FILE, so Apache
 * serves it from disk and WordPress never runs this filter (gotcha 5 in
 * CLAUDE.md, the same reason llms.txt had to be a real file). And the robots.txt
 * a crawler actually reads for this host is https://asktherecruiter.com/
 * robots.txt, which belongs to the separate root app and lists only the SEO
 * plugin's sitemap index. Neither file is reachable from this repo.
 *
 * So sitemap discovery today is the internal links: the dashboard table links
 * every employer to its profile. Getting the sitemap itself in front of a
 * crawler is a ONE-LINE MANUAL STEP for the owner, recorded in the handover:
 * submit it in Search Console, or add its URL to the root robots.txt.
 *
 * The filter stays because it costs nothing and starts working by itself the
 * day that physical file goes away. It is not counted as working now.
 */
function tit_company_robots_txt($output) {
    return $output . "\nSitemap: " . tit_company_sitemap_url() . "\n";
}
add_filter('robots_txt', 'tit_company_robots_txt');
