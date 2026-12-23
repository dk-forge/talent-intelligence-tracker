"""The credibility gate (spec 2). Everything the model produced is suspect
until this module clears it.

A rejection here is a success, not a failure. Publishing a plausible-but-wrong
company fact is the one mistake this product cannot survive.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlparse

from . import (capital_event, count_meaning, identity, language, money_raised, place_fallback,
               planned_hiring, prefilter, vocab)


class Rejected(Exception):
    """Carries the reason so a dry run can show why a candidate was dropped."""


@dataclass
class Signal:
    signal_id: str
    headline: str
    summary: str
    talent_readthrough: str
    company: str
    company_key: str
    ticker: str | None
    cik: str | None
    employer_type: str | None
    pillar: str
    signal_direction: str
    city: str | None
    region: str | None
    country: str | None
    hq_city: str | None
    hq_country: str | None
    state: str | None
    functions: str | None
    industry: str | None
    headcount: int | None
    headcount_scope: str | None
    funding_amount: str | None
    funding_amount_usd: int | None
    funding_stage: str | None
    work_mode: str | None
    deal_type: str | None
    # WHY THIS FIGURE IS, OR IS NOT, MONEY THE EMPLOYER RAISED. Three states,
    # and NULL is not a quiet synonym for either of the others: see
    # pipeline/money_raised.py. 'company_raise' is the only value a public
    # total may sum, and it is asked for by name.
    money_basis: str | None
    site_event: str | None
    materiality: str
    confidence: str
    source_url: str
    source_name: str
    discovery_url: str | None
    published_date: str | None
    effective_date: str | None
    captured_at: str
    as_of: str
    content_hash: str
    predicted_outcome: str | None
    check_after_date: str | None
    collector: str
    # Provenance annotation, not a fact about the story. Carries the
    # deterministic-extraction marker (cheap_extract.EVIDENCE_NOTE) so a
    # reader of the database can see when no model read the item; revisions
    # overwrite it with the correction note in store.revise. Deliberately not
    # in publish.FIELDS.
    notes: str | None = None
    # A correction REMOVED the dollar figure above, so its NULL is an answer
    # and schema.backfill_funding_usd must leave it alone. Bookkeeping, not a
    # fact about the story, and deliberately not in publish.FIELDS.
    funding_amount_usd_cleared: int = 0
    # The headline's language, ISO 639-1, and the detector's confidence; the
    # summary's language says whether it can stand as an English gist. Always
    # filled by store.store/revise from pipeline/language.py (no model call),
    # so no collector has to remember. NULL code = examined and not sure.
    language: str | None = None
    language_confidence: float | None = None
    summary_language: str | None = None


# A figure the model returns must appear in the source text. Matches 1,200 /
# 1200 / 1.2bn / €5B / 5 billion.
#
# THE MAGNITUDE MAY NOT BE ON THE NEXT LINE. The suffix used to sit behind a bare
# `\s*`, and `\s` matches a newline, so the pattern swallowed a line break and
# took the first letter of the next line as if it were a magnitude:
#
#   "28.07.2026\n\nK M Sugar Mills" -> '28072026k'
#
# That is silent record loss, because `assert_figures_are_sourced` compares the
# model's numbers against the source's as SETS. Every collector joins its fields
# with a blank line, so the glue lands on the SOURCE side, whose layout the model
# does not reproduce: a figure that IS verbatim in the source then reads as
# invented, and the whole record is discarded rather than repaired. `_sourced_int`
# and `_sourced_figure` read the same token set, so the quieter version of the
# same bug drops a stated headcount or funding amount off a record that still
# stores. collectors/bse_india.py quotes its own filed description to dodge this;
# that workaround can stay, it is belt and braces now.
#
# MEASURED, before and after (analysis/figures/replay.py over 15,711 current
# rows): the glue FIRED on 465 sec_execcomp raw_texts — headline ending in a
# filing date, body opening with a company name beginning B, M or K — and cost
# nothing there, because that body repeats the date and the clean token survives
# elsewhere in the text. What it cost on the sources whose bodies we no longer
# hold is NOT KNOWABLE: a rejected candidate leaves a URL in `seen_urls` with no
# text and no reason, so nobody can attribute those rejections, to this rule or
# any other.
#
# WHAT WAS DELIBERATELY NOT CHANGED, having been tried and measured. There is no
# `\b` after the suffix, so any word starting with b, m or k still glues INSIDE a
# line: "hire 300 by 2027" -> '300b'. That is the same defect and it is commoner
# (261 sites over 163 stored rows), but the obvious fix — `(?:...)\b` — is a
# REGRESSION here: it newly rejects 14 of the 15,711 stored rows, every one a
# foreign-language funding round. The missing boundary is doing multilingual
# magnitude folding by accident. "500 millones", "3 millions d'euros",
# "3,2 Millionen", "150 miliona", "25 millioner" and "411 millions" all truncate
# to 'm', and that is what makes them compare equal to the model's English
# "500 million". The feed set spans 43 languages (data/feeds.csv), so replacing
# the accident on purpose means a magnitude vocabulary in 43 languages — and a
# partial vocabulary fails silently and looks like sparse data, which is a trap
# this repo has already paid for once. Adding `\b` alone also breaks '$4.5M' in a
# headline against '$4.5 million' in a summary (23 rows), which is the same
# accident in English. Both need a fold written down before a boundary can land.
#
# The class below is every character `\s` matches EXCEPT the ones that end a
# line. Written out because the point of it is exactly what it excludes: NBSP and
# the typographic spaces stay IN (scraped prose is full of them, and "5 million"
# with an NBSP is still five million), CR/LF/FF/VT and the Unicode line and
# paragraph separators go OUT.
_H_SPACE = r"[^\S\r\n\f\v\x1c\x1d\x1e\x85\u2028\u2029]"
_NUMBER = re.compile(
    r"\d[\d,.]*" + rf"(?:{_H_SPACE}*(?:bn|b|m|k|billion|million|thousand))?",
    re.I)

# A single job advert is not market intelligence. GDELT surfaces job boards
# freely, and one live run stored "Claims Strategy Manager - Remote at Allstate"
# from an insurancejournal.com/jobs/ URL. Storing adverts would make this a bad
# job board rather than a signal tracker: we track that an employer is hiring at
# scale, not each vacancy.
_JOB_POSTING_PATH = re.compile(
    r"/(jobs?|careers?|vacanc(?:y|ies)|job-openings?|job-listings?|employment)"
    r"(/|$|\?)", re.I
)
_JOB_BOARD_HOSTS = frozenset({
    "indeed.com", "www.indeed.com", "linkedin.com", "www.linkedin.com",
    "glassdoor.com", "www.glassdoor.com", "ziprecruiter.com",
    "www.ziprecruiter.com", "monster.com", "www.monster.com",
    "totaljobs.com", "www.totaljobs.com", "reed.co.uk", "www.reed.co.uk",
    "seek.com.au", "www.seek.com.au", "naukri.com", "www.naukri.com",
})

# Aggregators are discovery pointers, never stored sources (spec 2 rule 5).
_BLOCKED_SOURCE_HOSTS = frozenset({
    "news.google.com",
    "news.yahoo.com",
    "flipboard.com",
    "msn.com",
    "www.msn.com",
})

# ...and the same names reduced to what somebody OWNS, so a subdomain cannot
# walk past an exact-host list.
#
# THIS IS THE HOLE THREE LIVE ROWS CAME THROUGH. `news.yahoo.com` was listed and
# `finance.yahoo.com` and `sg.finance.yahoo.com` were not, so both passed. The
# feed loader in collectors/national_press.py had already learned this and
# derives its own `_AGGREGATOR_DOMAINS` the same way -- so the two layers of one
# rule disagreed, and the layer that decides what gets STORED was the weaker of
# the two. Derived rather than typed for the same reason it is there: a host
# added above is now blocked on every subdomain automatically, and the two
# lists cannot drift apart.
#
# registrable_domain is IMPORTED and not reimplemented. There are already two
# copies of it in this repo (collectors/national_press.py and
# analysis/recall/rejection_audit.py) and a third deciding what may be cited
# would be the one that matters most and the one most likely to go stale. The
# import is deferred into the function below so that `pipeline` does not take a
# module-import dependency on `collectors`, which is the wrong direction.
_BLOCKED_SOURCE_DOMAINS_CACHE: frozenset[str] | None = None
_BLOCKED_SOURCE_HOSTS_CACHE: frozenset[str] | None = None


def _blocked_hosts() -> frozenset[str]:
    """Every host the store refuses as a source: the general list above UNION
    the feed loader's `_AGGREGATOR_HOSTS`, which is where the commercial data
    providers live (base64-held there, standalone-brand rule).

    THIS IS THE HOLE 79 LIVE ROWS CAME THROUGH (2026-09-16). The feed loader
    refused to LOAD a feed hosted on a commercial provider, and this module,
    which decides what may be STORED, had never heard of those hosts: its list
    stopped at the four general news aggregators. So a provider's own "news
    note" pages, surfaced one at a time by Google News, walked straight in and
    were cited as the source on 79 published rows over July to September. The
    2026-07-30 fix unified how the two layers MATCH (registrable domain) and
    left them holding two different LISTS. One list now, read from the loader
    so the two cannot drift again; `tests/test_canonical_source_host.py`
    plants a provider URL and proves the store refuses it.
    """
    global _BLOCKED_SOURCE_HOSTS_CACHE
    if _BLOCKED_SOURCE_HOSTS_CACHE is None:
        from collectors.national_press import _AGGREGATOR_HOSTS
        _BLOCKED_SOURCE_HOSTS_CACHE = _BLOCKED_SOURCE_HOSTS | _AGGREGATOR_HOSTS
    return _BLOCKED_SOURCE_HOSTS_CACHE


def _blocked_domains() -> frozenset[str]:
    global _BLOCKED_SOURCE_DOMAINS_CACHE
    if _BLOCKED_SOURCE_DOMAINS_CACHE is None:
        from collectors.national_press import registrable_domain
        _BLOCKED_SOURCE_DOMAINS_CACHE = frozenset(
            d for d in (registrable_domain(h) for h in _blocked_hosts()) if d
        )
    return _BLOCKED_SOURCE_DOMAINS_CACHE


def is_aggregator_host(host: str) -> bool:
    """Whether a host is a discovery pointer rather than a publisher.

    The one exception is the loader's `_EDITORIAL_EXCEPTIONS`: a bylined
    newsroom that happens to live on a provider's domain is the publisher of
    its own reporting (settled 2026-07-23 with the sibling tracker), so it is
    exempted by EXACT host while the database on the same domain stays blocked.
    """
    from collectors.national_press import _EDITORIAL_EXCEPTIONS, registrable_domain
    host = (host or "").lower()
    if not host:
        return False
    if host in _EDITORIAL_EXCEPTIONS:
        return False
    return host in _blocked_hosts() or registrable_domain(host) in _blocked_domains()


def prefer_canonical(raw: dict) -> str:
    """Follow the document's own rel=canonical to the publisher, and store THAT.

    THE RULE IS THE CANONICAL HOST, NOT THE REQUESTED ONE, and a blanket domain
    block would have been wrong. Measured on the three `*.yahoo.com` rows that
    were live on 2026-07-30:

        finance.yahoo.com/.../7-eleven-names-ceo    -> canonical cstoredive.com
        finance.yahoo.com/.../haus-cramer-gruppe    -> HTTP 404, no canonical
        sg.finance.yahoo.com/news/hsbc-plans-hire   -> canonical ITSELF

    So two of the three are a real publisher's article behind a syndication URL,
    and one is the aggregator all the way down. Refusing all three on the host
    would throw away two publishers we can name -- and we already read
    cstoredive.com directly. CLAUDE.md's rule is that an aggregator is a
    DISCOVERY POINTER: following the pointer and storing what it points AT is
    the rule being obeyed, not an exception to it.

    This function never fetches. The canonical has to be supplied by whatever
    read the page, because validate runs before any money is spent and on every
    candidate, and a network call here would be a per-candidate one. A raw dict
    with no `canonical_url` is judged on the URL it came with, which is the
    behaviour that has always applied.

    Returns the URL to judge and to store, and rewrites `raw["source_url"]` when
    the canonical is a publisher, so that everything downstream -- the content
    hash, the dedupe, the link ledger, the citation on the page -- names the
    publisher rather than the pointer.
    """
    source_url = (raw.get("source_url") or "").strip()
    canonical = (raw.get("canonical_url") or "").strip()
    if not canonical or canonical == source_url:
        return source_url
    host = (urlparse(canonical).hostname or "").lower()
    # A canonical pointing at another aggregator, or at nothing parseable, is
    # not an improvement and is ignored rather than followed.
    if not host or is_aggregator_host(host):
        return source_url
    if not urlparse(canonical).path.strip("/"):
        return source_url
    raw["source_url"] = canonical
    return canonical


def _normalize_number(token: str) -> str:
    return re.sub(r"[,\s.]", "", token.lower())


def _numbers_in(text: str) -> set[str]:
    return {_normalize_number(m.group(0)) for m in _NUMBER.finditer(text or "")}


def assert_figures_are_sourced(claim_text: str, raw_text: str) -> None:
    """Spec 2 rule 2: never let the model invent a number.

    Every numeric token the model emitted must also appear in the source text.
    A model that hallucinates '€5B' into a summary fails here and the whole
    record is discarded — we do not try to repair it.
    """
    invented = _numbers_in(claim_text) - _numbers_in(raw_text)
    # Years are the one safe exception: a model restating "in 2026" from a
    # published date is not inventing a figure.
    invented = {n for n in invented if not re.fullmatch(r"(19|20)\d\d", n)}
    if invented:
        raise Rejected(f"figure(s) not present in source text: {sorted(invented)}")


def infer_confidence(source_url: str, model_confidence: str | None) -> str:
    """Confidence is earned by the source, then capped by the model's read.

    A primary source can be 'verified'. Anything else is at best 'reported',
    and a model saying 'verified' about a news article never promotes it
    (spec 2 rule 3).
    """
    host = (urlparse(source_url).hostname or "").lower()
    ceiling = "verified" if host in vocab.PRIMARY_SOURCE_DOMAINS else "reported"

    stated = vocab.normalize_confidence(model_confidence or "") or "reported"
    order = {"rumored": 0, "reported": 1, "verified": 2}
    return stated if order[stated] <= order[ceiling] else ceiling


def strip_outlet_suffix(headline: str, source_name: str | None = None) -> str:
    """Drop a trailing ' - Outlet' / ' – Outlet' from a headline.

    Google News RSS appends the publisher to every title. The model echoes the
    headline it was given, and whether it keeps that suffix is nondeterministic
    - the SAME OpenAI Dublin story hashed two different ways ten minutes apart
    ("...Dublin" vs "...Dublin - The Straits Times"), so exact-hash dedup let
    both through and the live page carried the duplicate (audit 2026-07-28).
    Hashing the stripped form makes the fingerprint stable across runs.
    """
    text = (headline or "").strip()
    # Only the last segment, and only when it is short enough to be a masthead
    # rather than part of the story ("Acme raises $5M - and hires 40" stays).
    m = re.search(r"\s+[-–—]\s+([^-–—]{2,40})$", text)
    if not m:
        return text
    tail = m.group(1).strip()
    if source_name and tail.casefold() == source_name.strip().casefold():
        return text[:m.start()].strip()
    # No source_name to match against: a trailing segment with no sentence
    # punctuation and few words is a masthead in practice.
    if len(tail.split()) <= 5 and not re.search(r"[.!?,;:]", tail):
        return text[:m.start()].strip()
    return text


def content_hash(company_key: str, pillar: str, published_date: str | None,
                 headline: str, source_name: str | None = None) -> str:
    norm_headline = strip_outlet_suffix(headline, source_name)
    norm_headline = re.sub(r"[^a-z0-9 ]", "", norm_headline.lower())
    norm_headline = re.sub(r"\s+", " ", norm_headline).strip()
    payload = f"{company_key}|{pillar}|{published_date or ''}|{norm_headline}"
    # lgtm[py/weak-sensitive-data-hashing] alert #35: a dedup KEY over public
    # headline text, not password storage. content_hash is stored on every row
    # and both dedup layers match on it; another algorithm would re-key the whole
    # corpus and silently re-admit duplicates, so it stays MD5 by design.
    return hashlib.md5(payload.encode()).hexdigest()


# --- Placeholder employers -------------------------------------------------
#
# "No named employer, no record" was already the rule, and it still let
# "$7B firm expands Cary office space, plans to hire" onto the live page under
# the company name "$7B firm". A description is not a name: nobody can filter
# by it, join it to the sibling tracker, or act on it.
#
# The whole risk here is over-reach, because numbers and symbols are perfectly
# ordinary in real names — 3M, 7-Eleven, 8x8, 23andMe, 374Water and "$1 Dollar
# Stores" are all real employers, and three of those are already in the table.
# So the test is not "does it look odd", it is "is EVERY word of it generic":
# a name is rejected only when nothing in it is a proper noun.

# The organisational noun a placeholder ends with. A real name can end with one
# of these too ("Deere & Company", "The Kroger Co."), which is why the tokens
# BEFORE it decide the outcome.
_GENERIC_ORG_NOUNS = frozenset("""
    firm firms company co corp business businesses employer employers
    bank banks lender lenders insurer insurers retailer retailers
    manufacturer manufacturers maker makers giant giants startup startups
    chain chains operator operators provider providers agency agencies
    conglomerate multinational group outfit
""".split())

# Words that describe an employer without naming one.
#
# Deliberately WITHOUT nationality, geography and scale — "national", "global",
# "international", "first", "US", "American". Those are the distinctive word in
# plenty of real names: the first draft of this list rejected "National Bank
# Holdings Corp", which is a real employer sitting in the table, and it would
# have taken American Airlines and Global Payments with it. Anything ambiguous
# belongs OUT of this list: a false reject loses a real employer silently and
# forever, while a false accept is one visible bad row.
_GENERIC_QUALIFIERS = frozenset("""
    a an the this that another one certain
    major large big small mid-sized midsize leading top prominent
    well-known unnamed undisclosed unidentified unspecified anonymous
    confidential mystery
    tech technology ai software fintech biotech pharma healthcare
    media pr marketing advertising retail insurance investment consulting
    law legal accounting telecom staffing recruitment
""".split())

# Words that say outright that the employer was not named.
_ANONYMITY_MARKERS = frozenset({
    "unnamed", "undisclosed", "unidentified", "unspecified", "anonymous",
    "confidential", "mystery",
})

# A currency amount standing in for a name: "$7B firm", "€500M retailer".
# The currency symbol is required. Without it "3M" is a money token and 3M is a
# real company.
_MONEY_TOKEN = re.compile(r"^[$€£¥₹](?:\d[\d,.]*)(?:bn|b|m|mm|k|tn)?$", re.I)

_LEGAL_SUFFIXES = frozenset("""
    inc inc. incorporated llc l.l.c ltd ltd. limited plc gmbh ag sa s.a n.v
    bv b.v ab as oy oyj kk pte pty srl spa s.p.a aps kft sas sarl co. corp.
    corporation holdings holding
""".split())


def assert_employer_is_named(company: str) -> None:
    """Reject a company field that describes an employer instead of naming one.

    Raises Rejected. Passes silently for anything with a single non-generic
    token in it unless the whole label matches a known description.
    """
    name = (company or "").strip()
    if not re.search(r"[^\W_]", name, re.UNICODE):
        raise Rejected(f"company name has no letters or digits: {company!r}")

    # Vietnamese "airline of [female] billionaire …" names the owner.
    # Check only the proposed label so a name from the body can still pass.
    if re.match(r"hãng (?:bay|hàng không) của (?:nữ )?t[ỷỉ] phú .+",
                " ".join(name.casefold().split())):
        raise Rejected("employer not named: airline described by its owner")

    core = []
    for token in re.split(r"[\s,]+", name.lower()):
        token = token.strip(".,")
        if not token or token in {"&", "-"} or token in _LEGAL_SUFFIXES:
            continue
        core.append(token)
    if not core:
        raise Rejected(f"company name is only a legal suffix: {company!r}")

    # Said outright: the source did not name the employer.
    if _ANONYMITY_MARKERS & set(core):
        raise Rejected(f"employer was not named in the source: {company!r}")

    def is_generic(token: str) -> bool:
        return (
            token in _GENERIC_ORG_NOUNS
            or token in _GENERIC_QUALIFIERS
            or bool(_MONEY_TOKEN.match(token))
        )

    # One proper noun anywhere is enough to make it a name. "National Bank
    # Holdings", "US Bank", "The Kroger Co." and "Legal & General" all clear
    # here, because "national", "us", "kroger" and "general" are not on any of
    # the generic lists.
    if not any(t in _GENERIC_ORG_NOUNS for t in core):
        return
    if not all(is_generic(t) for t in core):
        return

    # Everything left is generic from end to end. Even so, only three shapes
    # are rejected, because a long all-generic string is more likely to be a
    # real name we have not thought of ("Investment Technology Group") than a
    # placeholder — placeholders are short, or they announce themselves with an
    # article or a price tag.
    if core[0] in {"a", "an", "the"}:
        raise Rejected(f"a description, not a company name: {company!r}")
    if _MONEY_TOKEN.match(core[0]):
        raise Rejected(f"a size, not a company name: {company!r}")
    if len(core) <= 2:
        raise Rejected(f"placeholder, not a company name: {company!r}")


# --- Materiality -----------------------------------------------------------
#
# Computed here, in Python, from values we already hold. No model call, no cost,
# and the same input always gives the same answer, so it can be recomputed over
# the existing table without refetching anything.
#
# It is a heuristic and it is written down as one. The problem it solves is not
# correctness — every routine row is individually true — it is that 2,015 of
# 2,362 rows are a bare officer change, most at companies nobody is recruiting
# against, and they bury the rows that state a headcount or a nine-figure raise.
#
#   high     the source states a headcount, OR states funding of $10M or more,
#            OR the employer is identifiable enough to carry a ticker or CIK
#            and the story is more than a bare officer change.
#   routine  a bare officer or director change: no headcount, no money, no
#            location detail. Correct, and almost never why anyone came here.
#   medium   everything else.
#
# The $10M line is arbitrary and chosen, not derived: it is roughly where a
# round starts funding a hiring plan rather than a founding team.
_MATERIAL_FUNDING_USD = 10_000_000

# The SEC's own wording for the filing item that produces the routine bulk.
_OFFICER_CHANGE = re.compile(
    r"item\s*5\.0?2|officer or director change|"
    r"(?:leadership|management)\s+(?:change|transition)|"
    r"(?:chief executive officer|ceo|cfo|cto|coo)\s+transition",
    re.I,
)


def compute_materiality(
    *,
    headcount: int | None,
    funding_usd: int | None,
    ticker: str | None,
    cik: str | None,
    pillar: str,
    headline: str,
    city: str | None,
) -> str:
    """Return 'high', 'medium' or 'routine'. Deterministic, never a model call."""
    if headcount is not None:
        return "high"
    if funding_usd is not None and funding_usd >= _MATERIAL_FUNDING_USD:
        return "high"

    # A bare officer change: it names a person and nothing else. A CITY makes
    # it actionable for a recruiter working that market, so a city lifts it out
    # of routine. `state` deliberately does not: on an 8-K it is the filer's
    # registered state, present on 1,576 of the 1,727 leadership rows in the
    # table, so treating it as location detail would leave nothing routine at
    # all and the column would do no work.
    bare_officer_change = (
        pillar == "leadership_change"
        and bool(_OFFICER_CHANGE.search(headline or ""))
        and not city
    )
    if bare_officer_change:
        return "routine"

    # A ticker or CIK means the employer is a filer someone can look up, which
    # is the closest deterministic stand-in we have for "large or well known".
    if ticker or cik:
        return "high"
    return "medium"


# --- Pillars the document decides, not the model ---------------------------
#
# collectors/sec_edgar.py searches 8-K filings for Item 5.02 — "Departure of
# Directors or Certain Officers; Election of Directors; Appointment of Certain
# Officers" — and writes its own headline saying exactly that, because a filing
# is dense legal prose with no headline in it. What pillar such a document
# belongs to is settled before the model reads a word of it.
#
# The model was asked anyway, and it sent 573 of 3,496 of them somewhere else,
# 568 to rewards_comp: a 5.02(e) filing spends most of its words on the
# incoming officer's pay package, so the model graded the volume rather than
# the event. Those records were true, published, and unreachable to anyone
# browsing leadership changes — 18% of that pillar's primary source, held and
# unfindable (measured 2026-07-28, in the recall pass).
#
# Deliberately narrow. It fires only while the record still carries the
# collector's own officer-change headline, which is the same phrase test
# compute_materiality already uses. Where the model REPLACED that headline it
# found something specific in the document ("Masimo to be Acquired by Danaher",
# "Littelfuse Announces Equity Grants") and that reading is the judgement we
# still want: a blanket rule on the collector name would file both of those
# under leadership changes. Nothing else the model said is touched.
_PILLAR_BY_DOCUMENT = {"sec_edgar": "leadership_change"}


def forced_pillar(collector: str, headline: str) -> str | None:
    """The pillar this document has by construction, or None to let the model
    decide. See _PILLAR_BY_DOCUMENT."""
    pillar = _PILLAR_BY_DOCUMENT.get(collector)
    if pillar and _OFFICER_CHANGE.search(headline or ""):
        return pillar
    return None


def precheck(raw: dict) -> None:
    """Every rejection reachable from the RAW item alone, before any model.

    Each check below used to live inside build_signal, which runs AFTER the
    read-through — so a candidate with no source URL, or a job-board link, or
    a filing that announces a workforce reduction, was read at full price and
    then rejected on facts that were sitting in the collector's dict the whole
    time. The last real run bought 60 reads and stored 34 rows; this is one of
    the places the other 26 went. run_collect calls this before any money is
    spent; build_signal calls it again as its first step, so no path into the
    store exists that skips it, and the two ends can never disagree.

    Raises Rejected with the same messages build_signal always raised. Nothing
    here reads `classified` — a check that needs the model's output cannot be
    prechecked and stays in build_signal.
    """
    source_url = (raw.get("source_url") or "").strip()
    if not source_url:
        raise Rejected("no source_url — no source, no record")

    # Follow the canonical to the publisher BEFORE judging anything, because
    # "is this an aggregator" is a question about who published the document
    # and not about which host happened to serve it to us.
    source_url = prefer_canonical(raw)

    host = (urlparse(source_url).hostname or "").lower()
    if not host:
        raise Rejected(f"unparseable source_url: {source_url!r}")
    if is_aggregator_host(host):
        raise Rejected(f"aggregator stored as source: {host}")

    # A homepage is not a receipt. "Every record links to a primary source" is
    # only true if the link goes to the article that makes the claim; an outlet
    # front page proves nothing and is stale within hours.
    #
    # This shipped broken: Google News RSS gives the outlet homepage in its
    # <source> element, its redirect no longer resolves, and the real URL is not
    # recoverable from the encoded token. Two records went live linking to
    # crn.com and ft.com front pages before this guard existed.
    path = urlparse(source_url).path.strip("/")
    if not path:
        raise Rejected(f"source_url is a bare domain, not an article: {source_url}")

    if host in _JOB_BOARD_HOSTS:
        raise Rejected(f"job board, not market intelligence: {host}")
    if _JOB_POSTING_PATH.search(urlparse(source_url).path):
        raise Rejected(f"single job advert, not a market signal: {source_url}")

    raw_text = (raw.get("raw_text") or "").strip()
    if not raw_text:
        # The sibling shipped a source that set every field except this one and
        # silently posted zero records for weeks (spec 6 rule 2).
        raise Rejected("raw_text is empty — the classifier had nothing to read")

    # The scope boundary's third arm, reading the DOCUMENT. Arms one and two
    # read headlines — one the source wrote, one the model wrote — and stay in
    # build_signal because the model's reading is part of what they judge. This
    # arm reads only raw_text, so it belongs here: an 8-K announcing a
    # reduction is the sibling's record whatever the model would have said
    # about it, and the reads this saves are precisely the sec_edgar bodies
    # that are the most expensive texts the pipeline sends. (Measured 0.16% of
    # filings, but each one was a full read bought and then thrown away.)
    # prefilter.filing_reduction_plan documents why this cannot be the
    # headline rule pointed at a body.
    cut = prefilter.filing_reduction_plan(raw_text)
    if cut:
        raise Rejected(
            "workforce reduction is the sibling tracker's scope, not ours "
            f"(the source document announces it: {cut!r})")


def _registry_hq_country(conn, classified: dict, raw: dict) -> str | None:
    """The employer HQ registry's country (cache.employer_identity), only when
    it clears identity.is_placeable (a curated HQ city, one organisation of
    that name). Used by build_signal ONLY as place_fallback's corroborating
    second signal, never as a country on its own: measured 2026-11-11, the
    registry alone names INE Madrid and Eximbank Washington."""
    if conn is None:
        return None
    name = (classified.get("company") or raw.get("company") or "").strip()
    # Same key build_signal stores, industry included: it is the only thing
    # that tells two same-named employers apart (vocab.HOMONYM_EMPLOYER_KEYS).
    industry = vocab.normalize_industry(classified.get("industry", "") or "")
    key = vocab.company_key(name, industry=industry) if name else ""
    if not key:
        return None
    try:
        ident = identity.cache_get(conn, key)
    except Exception:
        return None
    if ident is None or not ident.resolved or not identity.is_placeable(ident):
        return None
    return (ident.hq_country or "").strip().upper() or None


def build_signal(classified: dict, raw: dict, collector: str, conn=None) -> Signal:
    """Turn a classified candidate into a storable Signal, or raise Rejected.

    `raw` is the collector's dict and is the ONLY source of truth for what the
    article actually said. `classified` is the model's reading of it.

    `conn` is optional and is used for one thing: the employer identity cache
    (pipeline/identity.py), which fills ticker / cik / hq / employer_type when
    nothing above supplied them. Pass it and blanks get filled from the cache;
    leave it out and this stays a pure function of two dicts, which is what
    every test of it relies on.
    """
    # Everything checkable without the model, re-checked here even though
    # run_collect already prechecked: build_signal is also fed by backfills
    # and corrections that never went through run_collect's loop.
    precheck(raw)
    source_url = (raw.get("source_url") or "").strip()
    host = (urlparse(source_url).hostname or "").lower()
    raw_text = (raw.get("raw_text") or "").strip()

    company = (classified.get("company") or "").strip()
    if not company:
        raise Rejected("no company identified")
    assert_employer_is_named(company)
    # "Firma s 30 radnika" means a company with 30 workers (todo#4333).
    # Use source wording, not a translated model headline or a global name ban.
    if company.casefold() == "firma" and re.search(
        r"\bfirma\s+sa?\s+\d+\s+radnika\b",
        raw.get("headline") or raw_text, re.IGNORECASE,
    ):
        raise Rejected("employer not named: Firma describes a company with workers")

    pillar = vocab.normalize_pillar(classified.get("pillar", ""))
    if not pillar:
        raise Rejected(f"pillar not in vocabulary: {classified.get('pillar')!r}")

    direction = vocab.normalize_direction(classified.get("signal_direction", ""))
    if not direction:
        raise Rejected(f"signal_direction not in vocabulary: {classified.get('signal_direction')!r}")

    headline = (classified.get("headline") or raw.get("headline") or "").strip()
    summary = (classified.get("summary") or "").strip()
    readthrough = (classified.get("talent_readthrough") or "").strip()
    if not (headline and summary and readthrough):
        raise Rejected("headline, summary and talent_readthrough are all required")

    # Applied here rather than beside the normalisation above, because it reads
    # the headline the record will actually carry: on this source the model
    # rewriting the headline is the signal that it read past the item and found
    # something else in the document.
    pillar = forced_pillar(collector, headline) or pillar

    # The read-through is our interpretation, so it may reason beyond the text.
    # The summary restates the source and may not.
    assert_figures_are_sourced(summary, raw_text)

    # The scope boundary. This page's own footer says "Layoff and redundancy
    # data is not collected here; see the AI Layoff Tracker", and a Spanish
    # Verizon story about 3,000 cuts was live on it anyway. The sibling owns
    # workforce reduction; we own everything else about the talent market.
    #
    # THREE arms, because a cut can arrive three ways. The headline is the
    # subject of the story, so a reduction headline is a reduction story. A
    # headline that hides it ("Verizon announces restructuring") is caught by
    # the model's own reading: direction 'displacement' means the source said
    # roles are going, which is the sibling's definition of a record. And a
    # headline that is not a headline at all is caught by reading the document.
    #
    # All three use the same free vocabulary the prefilter uses, so most such
    # stories never reach here and never cost a classification.
    cut = prefilter.workforce_reduction_term(headline)
    if cut:
        raise Rejected(
            f"workforce reduction is the sibling tracker's scope, not ours ({cut!r})")
    if direction == "displacement":
        cut = prefilter.workforce_reduction_term(f"{summary} {readthrough}")
        if cut:
            raise Rejected(
                "workforce reduction is the sibling tracker's scope, not ours "
                f"(displacement: {cut!r})")

    # The third arm reads the DOCUMENT, and it moved to precheck() above:
    # `sec_edgar` stamps one synthetic headline onto every filing, so arm one
    # was matching the collector's own boilerplate forever, arm two only fires
    # when the model happened to choose 'displacement', and the reduction
    # language sat untouched in raw_text. Atlassian (~10% of its workforce),
    # Groupon, IO Biotech and Lyra Therapeutics all reached the live page
    # through that hole. The rule itself — announce, not mention — lives in
    # prefilter.filing_reduction_plan; it needs nothing the model said, which
    # is exactly why it now runs before the model is paid.

    # Job location: from the source text only.
    city = region = None
    # The first USABLE country, not the first truthy string: a classifier
    # "Unknown" must not shadow the collector's own (a filing's stated address).
    country = (vocab.normalize_country(classified.get("country", "") or "")
               or vocab.normalize_country(raw.get("country", "") or ""))
    city_name = classified.get("city") or ""
    # Noticias D puts the country, province and municipality in its news route.
    # Keep the qualified name so a later city-only lookup also returns Argentina.
    if " ".join(city_name.lower().split()) == "san francisco" and (
        country == "AR" or (
            host in {"noticiasd.com", "www.noticiasd.com"}
            and urlparse(source_url).path.startswith("/argentina/cordoba/san-francisco/")
        )
    ):
        city_name = "San Francisco, Córdoba"
    hit = vocab.normalize_city(city_name)
    if hit:
        city, region, city_country = hit
        # The city list is curated and outranks a freeform country string.
        country = city_country
    if country and not region:
        region = _region_for_country(country)

    # Employer HQ: the model's own knowledge of the company, kept in separate
    # columns. "Revolut CEO steps down" names no place, but it is a London
    # talent signal — the same union the sibling exposes as country_basis=any.
    # Never merged into `country`: one is sourced, the other is not.
    hq_city = hq_country = None
    hq_hit = vocab.normalize_city(classified.get("headquarters_city", ""))
    if hq_hit:
        hq_city, _hq_region, hq_country = hq_hit
    else:
        hq_country = vocab.normalize_country(classified.get("headquarters_country", ""))

    # Still unplaced: a rule-based country only where two independent signals
    # agree and nothing on the row disagrees (pipeline/place_fallback.py says
    # which, and why one alone is refused). Otherwise it stays NULL.
    if not country:
        source_headline = (raw.get("headline") or headline or "").strip()
        country = place_fallback.decide(
            source_url=source_url, headline=source_headline,
            language=language.detect(source_headline)[0],
            hq_country=hq_country or _registry_hq_country(conn, classified, raw))
        if country and not region:
            region = _region_for_country(country)

    # Deliberately NOT a rejection. Geography is how this product segments, but
    # it is not what makes a record true: the credibility rules are the source
    # URL, figures appearing verbatim, and confidence capped by the source, and
    # an unplaced record breaks none of them.
    #
    # The live dry run on 2026-07-27 threw away six of twelve classified
    # candidates here, all real leadership changes at real employers, and all
    # after the model had already been paid for. "Sidus Space Names New CEO" is
    # a talent signal whether or not we can say which state Sidus Space is in.
    #
    # Unplaced records are stored with country NULL, appear under World, are
    # excluded from every country and region filter, and the page says
    # "Location not stated" rather than guessing. Guessing from the Google News
    # edition was considered and rejected: the US edition returns stories from
    # Zimbabwe, Nigeria and Fiji, so the edition says where we asked, not where
    # the story is.

    # US state, for the state filter. Only meaningful inside the US.
    state = None
    if country == "US":
        state = vocab.normalize_state(classified.get("state", "")) or vocab.state_for_city(city or "")

    functions = vocab.normalize_functions(classified.get("functions"))
    industry = vocab.normalize_industry(classified.get("industry", ""))

    # Figures get the same treatment as every other number on a record: if the
    # source text does not contain it, it is not stored. A headcount a model
    # inferred is exactly the plausible-but-wrong fact this product cannot carry.
    scope = vocab.normalize_headcount_scope(classified.get("headcount_scope", "") or "")
    if collector in planned_hiring.COLLECTORS:
        scope = planned_hiring.HEADCOUNT_SCOPE
    headcount = _sourced_int(classified.get("headcount"), raw_text, scope=scope)
    funding = _sourced_figure(classified.get("funding_amount"), raw_text)

    # The same funding figure as an integer of US dollars, re-derived in Python
    # from the string we just accepted. Deliberately not asked of the model:
    # 'never state a number that is not in the text' would forbid it converting
    # '$1.45 Million' to 1450000, so we do the conversion ourselves. NULL for
    # non-USD currencies rather than a guessed exchange rate.
    # Country-aware: a bare '$' beside 'millones' on a Colombian row is pesos
    # (Grupo Éxito, TECHLOG 2026-09-24), so it stays NULL like any non-USD.
    funding_usd = vocab.funding_usd_for_country(funding, country) if funding else None
    funding_stage = vocab.normalize_funding_stage(classified.get("funding_stage", "") or "")

    # Only meaningful alongside a number. A scope with no headcount describes
    # nothing, and storing it would put "Total workforce" on a row that never
    # said how many people that is.
    headcount_scope = scope if headcount is not None else None

    work_mode = vocab.normalize_work_mode(classified.get("work_mode", "") or "")

    # What kind of corporate event this is, when the source says. Recorded from
    # the perspective of `company`: 'acquisition' is this employer buying,
    # 'acquired' is this employer being bought. It never touches
    # signal_direction — a deal implies nothing about headcount until the
    # source states a number, and inferring otherwise is the same mistake as
    # inferring a headcount.
    deal_type = vocab.normalize_deal_type(classified.get("deal_type", "") or "")

    # AND THE CAPITAL EVENTS, which the text decides and the model does not.
    #
    # A bond, an IPO, a secondary offering and a project financing are all a
    # company receiving money, and all four were being stored in the funding
    # columns as if they were venture rounds. Four in one month — ChangXin
    # $8.6bn, Oracle $25bn, Intel $20bn, Nvidia $709bn — every one caught by
    # `guardrails.check_amounts`, which is a MAGNITUDE check and therefore
    # caught them for a reason that does not generalise downward: Zions
    # Bancorporation's "$500 million in a senior notes issuance" is the same
    # event and is on the live page as a funding round right now.
    #
    # `deal_type` is NULL on all four of those rows, which is the tell. So the
    # verdict is written HERE, into the column that already exists for "what
    # kind of transaction is this", rather than into a fifth parallel refusal
    # path. Two things follow from one verdict:
    #
    #   the FIGURE is refused. A bond issue is not a funding round, so it does
    #     not enter funding_amount, funding_amount_usd or funding_stage, and
    #     therefore not the "Funding raised" tile, the money total, or any
    #     figure computed from them.
    #   the ROW survives, saying what it actually was. That is what makes the
    #     refusal countable: `SELECT deal_type, COUNT(*)` is the tally, and
    #     capital_event.STATS is the same fact per run. A silent drop is how a
    #     source posts zero while reporting healthy, which this project has
    #     already shipped once.
    #
    # It runs only where a figure was accepted. A leadership row that mentions
    # a bond somewhere is not a bond row, and labelling it one would be the
    # over-reach this rule is written to avoid.
    #
    # It never DISPLACES a deal_type the model already read. Compass's 8-K
    # says "completed its acquisition of Anywhere Real Estate AND issued
    # $1,000.0 million of Convertible Senior Notes": the acquisition is the
    # better answer to "what kind of transaction", and the notes are still not
    # a funding round. Both halves are honoured.
    if funding or funding_usd is not None:
        kind = capital_event.classify(headline, summary, raw_text)
        if kind:
            capital_event.note(kind)
            funding = None
            funding_usd = None
            funding_stage = None
            deal_type = deal_type or kind

    # AND THEN THE OTHER QUESTION, which is not "what instrument is this" but
    # "is the named employer raising money at all".
    #
    # capital_event asks whether a stated figure belongs to a bond, a listing,
    # a share sale or a project loan. It does not ask, and cannot ask, whether
    # the money went the other way. Five things were being added into the
    # public "money raised" total that are not a company raising capital:
    #
    #   a VC closing its own fund      "Accel raises $3.5 billion to invest in
    #                                   emerging global AI startups"
    #   an outbound spend              "Nvidia to invest $1.5b in SB Energy"
    #   a government award             "NextEra secures $3.3bn in state funding"
    #   an announced pledge            "Marcos secures US$2.5B in investment
    #                                   commitments from Canada visit"
    #   a sale price                   "Alibaba said to be selling gaming arm
    #                                   for US$1.5 billion"
    #
    # The last one is the sharpest, because nothing was broken about reading
    # it: the model DID label that row `divestiture`, correctly, and the
    # aggregate summed it anyway. `deal_type` was carrying the answer and
    # nothing was asking.
    #
    # THE VERDICT IS POSITIVE AND IT IS ALWAYS WRITTEN. money_raised.basis()
    # never returns None, so every stored row that carries a figure says on
    # its face which of the two it is. That is the whole repair: the old shape
    # summed a NULL deal_type as though empty meant "we checked and it is a
    # round", when it meant "nothing ever looked". A row this never reached
    # keeps money_basis NULL and no total may add it up.
    #
    # THE FIGURE IS NOT DESTROYED, and that is the difference from the block
    # above. A bond is not a funding round in any sense, so capital_event nulls
    # the columns. A divestiture price and a fund close are real, correctly
    # extracted numbers that belong on the row and in its detail panel; they
    # are simply not this total's kind of number. So the row keeps
    # funding_amount, and money_basis is what keeps it out of the sum.
    if funding or funding_usd is not None:
        basis = money_raised.basis(deal_type, company, headline, summary, raw_text)
        if basis != money_raised.COMPANY_RAISE:
            money_raised.note(basis)
            deal_type = deal_type or basis
    else:
        # No figure, nothing to judge. NULL here means "this row states no
        # money", which is the ordinary case for four rows in five.
        basis = None

    # Dropping the number alone would still publish a false recipient in the summary.
    if basis == money_raised.COMPANY_RAISE and money_raised.supplier_facility_only(
            company, funding_usd, raw_text):
        raise Rejected("supplier financing facility is not evidence of a company raise")

    # Keep the expansion signal, but do not count the lender's loan book or payouts.
    if basis == money_raised.COMPANY_RAISE and money_raised.lending_figure_only(
            company, funding_usd, raw_text):
        funding = None
        funding_usd = None
        basis = None

    # A VALUATION IS NOT A RAISE (2026-11-11). "Kalepa is valued at $470
    # million in a new funding round" is a real round with an undisclosed
    # raise; the $470M is the company's price. Null the figure, exactly as
    # capital_event does for a bond: it is not money anyone raised. Only a
    # raise is judged; "a donation valued at $250M" is not a company's price.
    if basis == money_raised.COMPANY_RAISE and money_raised.figure_is_valuation(
            funding_usd, headline, summary, raw_text):
        funding = None
        funding_usd = None
        basis = None

    # What the employer did with a place of work, when the source says so.
    # Treated exactly like deal_type and for the same reason: it is an event
    # type, not a headcount claim, so it never touches signal_direction. An
    # opening with no stated roles stays 'neutral' and the page still says
    # "headcount not stated", which is the true thing to say about it.
    site_event = vocab.normalize_site_event(classified.get("site_event", "") or "")

    # A state job-creation incentive award (collectors/state_incentives.py) is
    # a PROMISE of hiring, stored under its own site_event and headcount_scope
    # and judged as state money. Only that collector may write these values;
    # pipeline/planned_hiring.py keeps the rows off every public output until
    # PLANNED_HIRING_ENABLED is on.
    if collector in planned_hiring.COLLECTORS:
        site_event = planned_hiring.SITE_EVENT
        basis = money_raised.STATE_FUNDING
        deal_type = deal_type or money_raised.STATE_FUNDING

    # Employer identity, and the join key to the sibling layoff tracker.
    # company_key is a normalised name and collapses whenever two employers
    # share one; cik and ticker do not.
    ticker = _sourced_ticker(classified.get("ticker"), raw_text)
    cik = _clean_cik(raw.get("cik"))
    employer_type = vocab.normalize_employer_type(classified.get("employer_type", "") or "")

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    # industry is the ONLY discriminator two employers sharing a name have;
    # it is inert for every other name. See vocab.HOMONYM_EMPLOYER_KEYS.
    ckey = vocab.company_key(company, industry=industry)
    published = _normalize_date(raw.get("published_date"), raw.get("source_url"))
    chash = content_hash(ckey, pillar, published, headline, raw.get("source_name"))

    effective = _sourced_effective_date(classified.get("effective_date"), raw_text, published)

    signal = Signal(
        signal_id=chash,
        headline=headline,
        summary=summary,
        talent_readthrough=readthrough,
        company=company,
        company_key=ckey,
        ticker=ticker,
        cik=cik,
        employer_type=employer_type,
        pillar=pillar,
        signal_direction=direction,
        city=city,
        region=region,
        country=country,
        hq_city=hq_city,
        hq_country=hq_country,
        state=state,
        functions=json.dumps(functions) if functions else None,
        industry=industry,
        headcount=headcount,
        headcount_scope=headcount_scope,
        funding_amount=funding,
        funding_amount_usd=funding_usd,
        funding_stage=funding_stage,
        work_mode=work_mode,
        deal_type=deal_type,
        money_basis=basis,
        site_event=site_event,
        materiality=compute_materiality(
            headcount=headcount,
            funding_usd=funding_usd,
            ticker=ticker,
            cik=cik,
            pillar=pillar,
            headline=headline,
            city=city,
        ),
        confidence=infer_confidence(source_url, classified.get("confidence")),
        source_url=source_url,
        source_name=(raw.get("source_name") or host).strip(),
        discovery_url=raw.get("discovery_url"),
        published_date=published,
        effective_date=effective,
        captured_at=now,
        as_of=now,
        content_hash=chash,
        predicted_outcome=(classified.get("predicted_outcome") or "").strip() or None,
        check_after_date=classified.get("check_after_date") or None,
        collector=collector,
    )

    # The identity spine fills what nobody stated: ticker, cik, headquarters,
    # kind of employer. It fills BLANKS ONLY. Everything above it is sourced —
    # the cik came out of the EFTS hit for the filing we fetched, the ticker
    # out of "(NASDAQ: AAPL)" printed in the article itself, the hq out of the
    # model's reading — and a value derived from a name string never displaces
    # one of those. Cache-only on this path: no network call is made during
    # ingestion, so a slow or blocked lookup cannot cost a record. The cache is
    # filled by `python -m pipeline.identity --backfill`, and until a caller
    # passes `conn` this line does nothing at all.
    identity.enrich(signal, conn)

    # AND THEN, for one class of row only, the cache is allowed to be wrong.
    #
    # "Cache-only, the backfill fills the cache" was true of the mechanism and
    # false of the world: no workflow has ever run that backfill, so 12,881 of
    # 16,597 employer keys have no cache row and a newly seen employer's lookup
    # is a guaranteed miss rather than an occasional one. A row that comes out
    # of here with no `country` AND no `hq_country` is invisible to every
    # geographic filter the site has — 1,666 current rows, and 13 of the 21 US
    # funding events the recall set says we hold. So that row, and only that
    # row, buys one free network resolution: no model, no money, cached for
    # that employer for ever, bounded per process, and fail-open like every
    # other line in identity.py. `TIT_IDENTITY_LOOKUP=off` restores the old
    # behaviour exactly, and the offline dry run and the test suite set it.
    identity.place_if_unplaced(signal, conn)

    # Recomputed after enrichment, because a ticker or CIK the identity spine
    # filled is exactly the "large or well-known employer" input the rule reads.
    # Computing it once before this line would grade a row on less than we know.
    signal.materiality = compute_materiality(
        headcount=signal.headcount,
        funding_usd=signal.funding_amount_usd,
        ticker=signal.ticker,
        cik=signal.cik,
        pillar=signal.pillar,
        headline=signal.headline,
        city=signal.city,
    )
    return signal


# A matching number alone cannot turn a deployment target into jobs.
# Japanese 台 counts machines, while 人 and 名 can count people.
# Use a separate counter scan: the general figure tokenizer reads the m
# of "mobile robots" as a monetary magnitude. Do not change funding tokens.
_COUNT_TOKEN = re.compile(r"\d[\d,]*\d|\d")
_PERCENT_UNIT = re.compile(
    r"[\s‐‑-]*(?:[%％]|per[\s‐‑-]*cent(?:age)?\b)", re.I
)
_MACHINE_UNIT = re.compile(
    r"\s*\+?\s*(?:台(?!北|風|湾)|(?:(?:autonomous|mobile|industrial|service|humanoid|warehouse|delivery)\s+){0,2}"
    r"(?:robots|robot units|robot(?:ic)?\s+arms)\b)", re.I
)
_PERSON = (
    r"(?:robot(?:ic)?[ -]arm\s+technicians|"
    r"(?:people|employees|workers|hires|jobs|roles|positions|"
    r"(?:(?:software|hardware|robotics|robot|mechanical|electrical|data)\s+)?"
    r"(?:engineers|technicians|developers|analysts)))\b"
)
_PEOPLE_UNIT = re.compile(rf"\s*\+?\s*(?:人|名|(?:new\s+)?{_PERSON})", re.I)
_NEW_ROLES = re.compile(rf"\s*\+?\s*(?:new\s+{_PERSON}|hires\b|[人名](?:を)?(?:新規)?採用)", re.I)
_HIRING_ACTION = (
    r"(?:hir(?:e|es|ing|ed)|creat(?:e|es|ing|ed)|(?:add|recruit)(?:s|ing|ed)?)"
    r"\s+(?:(?:over|more than|about|another)\s+)?"
)
_HIRING_VERB = re.compile(rf"\b{_HIRING_ACTION}$", re.I)
_NEGATED_COUNT = re.compile(
    r"\b(?:no|not|never|(?:wo|is|are|was|were|has|have|had|do|does|did|would|could|ca)n['’]t)\s+"
    r"(?:(?:be|been|being|have|currently|actually|actively|yet|now|going\s+to|plans?\s+to|planning\s+to)\s+){0,3}"
    rf"(?:{_HIRING_ACTION})?$", re.I
)


_INDIRECT_JOBS = re.compile(
    r"\s*\+?\s*(?:new\s+)?(?:direct\s+(?:and|&)\s+)?indirect\s+(?:jobs|roles|positions)\b", re.I
)
_EMPLOYER_HIRING = re.compile(
    r"\b(?:hir(?:e|es|ing|ed)|recruit(?:s|ing|ed)?)\s+(?:(?:over|more than|about|another)\s+)?$", re.I
)


def _indirect_jobs_only(count: int, text: str) -> bool:
    """A project's direct and indirect impact is not the employer's openings."""
    impact = False
    for match in _COUNT_TOKEN.finditer(text):
        if match.group().replace(",", "") != str(count):
            continue
        if _INDIRECT_JOBS.match(text, match.end()):
            impact = True
        elif _PEOPLE_UNIT.match(text, match.end()):
            # A headline announcing the same jobs can paraphrase the impact
            # figure. Require a separate, affirmative hiring statement.
            prefix = text[max(0, match.start() - 64):match.start()]
            if _EMPLOYER_HIRING.search(prefix) and not _NEGATED_COUNT.search(prefix):
                return False
    return impact


def _machine_count_only(count: int, text: str, scope: str | None = None) -> bool:
    """An existing workforce cannot independently substantiate new hires."""
    machine = False
    for match in _COUNT_TOKEN.finditer(text):
        if match.group().replace(",", "") != str(count):
            continue
        if _MACHINE_UNIT.match(text, match.end()):
            machine = True
        elif _PEOPLE_UNIT.match(text, match.end()):
            prefix = text[max(0, match.start() - 64):match.start()]
            if _NEGATED_COUNT.search(prefix):
                continue
            if (scope in count_meaning.EXISTING_EMPLOYEE_SCOPES
                    or _NEW_ROLES.match(text, match.end()) or _HIRING_VERB.search(prefix)):
                return False
    return machine


def _sourced_int(value, raw_text: str, *, scope: str | None = None) -> int | None:
    """A headcount needs source support for the kind of count being claimed."""
    try:
        n = int(str(value).strip().replace(",", ""))
    except (TypeError, ValueError):
        return None
    if n <= 0:
        return None
    if scope == "new_roles" and _indirect_jobs_only(n, raw_text or ""):
        raise Rejected("indirect jobs cannot substantiate an employer hiring count")
    if _machine_count_only(n, raw_text or "", scope):
        # Dropping only the field would still publish a false hiring direction.
        raise Rejected("machine quantity lacks independent support for this headcount scope")
    # Inspect the unit at each occurrence before normalization loses decimal
    # punctuation (2.5% becomes 25). A separate headcount can still qualify.
    for token in _NUMBER.finditer(raw_text or ""):
        if _PERCENT_UNIT.match(raw_text, token.end()):
            continue
        if _normalize_number(token.group()) == str(n):
            return n
    return None


def _sourced_figure(value, raw_text: str) -> str | None:
    """A funding figure is stored verbatim, and only if its digits appear in
    the source text. '$10.5M' passes when the text says 10.5M."""
    text = (str(value or "")).strip()
    if not text:
        return None
    digits = _numbers_in(text)
    if not digits or not digits <= _numbers_in(raw_text):
        return None
    return text[:32]


# A ticker is written in capitals in the one place it ever appears, which is
# how "(NASDAQ: AAPL)" is distinguishable from the word "aapl" occurring in
# prose. Matching case-insensitively would let a ticker of "IT" or "ON" or "SO"
# be confirmed by any ordinary sentence.
_TICKER_SHAPE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,11}$")

_MONTHS = (
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
)


def _sourced_ticker(value, raw_text: str) -> str | None:
    """A ticker is stored only when the source text prints it.

    Never looked up from the company name: a lookup is a claim we did not read
    anywhere, and the wrong ticker on a real employer is exactly the
    plausible-but-wrong fact this product cannot carry.
    """
    text = (str(value or "")).strip().upper()
    # Models return "NASDAQ: AAPL" or "NYSE:IBM" as often as the bare symbol.
    text = re.sub(r"^(?:NASDAQ|NYSE|AMEX|LSE|TSX|ASX|OTC|NSE|BSE)\s*[:.]?\s*", "", text)
    if not _TICKER_SHAPE.match(text):
        return None
    return text if re.search(rf"\b{re.escape(text)}\b", raw_text or "") else None


def _clean_cik(value) -> str | None:
    """SEC central index key. Digits only, leading zeros dropped.

    Unlike everything else here this needs no text check: the SEC collectors
    read it straight out of the EFTS hit that produced the filing, so it is a
    fact about which document we fetched, not a reading of its prose.
    """
    digits = re.sub(r"\D", "", str(value or ""))
    digits = digits.lstrip("0")
    return digits[:12] if digits else None


def _sourced_effective_date(value, raw_text: str, published: str | None) -> str | None:
    """When the change takes effect, and only when the source dates it.

    "Tim Cook steps down as CEO in September" is a July article about a
    September event; filing it under published_date is the wrong answer to
    "who is leaving next quarter". So the column exists, and it is filled from
    the text or not at all.

    The guard is that the month must actually be named in the source, or the
    ISO date printed there. A model that returns a date whose month appears
    nowhere in the article has inferred it, and an inferred effective date is
    the same class of mistake as an inferred headcount.

    Equal to published_date means the model echoed the publication date rather
    than reading an effective one, so it is dropped: this column is only worth
    having when it says something published_date does not.
    """
    parsed = _normalize_date(value)
    if not parsed:
        return None

    # An effective date decades away is a parse artefact, not a plan.
    year = int(parsed[:4])
    this_year = datetime.now(timezone.utc).year
    if not (2015 <= year <= this_year + 5):
        return None

    if published and parsed == published:
        return None

    text = (raw_text or "").lower()
    if parsed in text:
        return parsed
    month = _MONTHS[int(parsed[5:7]) - 1]
    # Anchored on word boundaries. An unanchored "sep" is satisfied by the word
    # "separate", and "dec" by "declined", which would confirm a month the
    # article never named.
    pattern = rf"\b(?:{month}|{month[:3]}t?)\b"
    return parsed if re.search(pattern, text) else None


def _region_for_country(iso2: str) -> str | None:
    for _city, region, code in vocab._CITY_ALIASES.values():
        if code == iso2:
            return region
    return None


def _normalize_date(value, source_url: str | None = None) -> str | None:
    """Return YYYY-MM-DD, or None. Never guesses.

    `source_url` is a CORRECTION channel, not a source. Google News re-surfaces
    old stories with a fresh RSS pubDate, and trusting it put a 2021 article on
    the page as this week's news, dated 2026-07-26, while its own URL said
    /2021/07/ (audit 2026-07-28). When the article path carries a plausible
    year/month that is OLDER than the pubDate by more than a couple of months,
    the path wins: a publisher's own permalink is better evidence of when it
    was written than an aggregator's feed timestamp.
    """
    if not value:
        return None
    text = str(value).strip()
    parsed = None
    for fmt in ("%Y-%m-%d", "%a, %d %b %Y %H:%M:%S %Z", "%a, %d %b %Y %H:%M:%S %z",
                # Drupal's core RSS abbreviates the year: The Daily Star's
                # business feed dates every item "Sun, 02 Aug 26 00:00:00
                # +0600". Read as a four-digit year it does not parse at all,
                # so a daily national paper published 25 items a day and every
                # one of them stored published_date NULL.
                "%a, %d %b %y %H:%M:%S %z", "%a, %d %b %y %H:%M:%S %Z"):
        try:
            # Not .strftime("%Y-%m-%d"): glibc's %Y does not zero-pad years
            # below 1000, so a stray 4-digit-but-small year (e.g. "0001")
            # came back as "1-03-04" instead of "0001-03-04" and broke every
            # caller that assumes a fixed-width YYYY-MM-DD.
            parsed = datetime.strptime(text, fmt).date().isoformat()
            break
        except ValueError:
            continue
    if parsed is None:
        # Anchored: an unanchored search matched any YYYY-MM-DD anywhere in
        # arbitrary text, including one sitting inside a URL or a body quote.
        #
        # The lookahead, and not `\b`: an ISO 8601 instant is "2026-08-02T12:
        # 00:00+09:00", and `T` is a word character, so `\b` refused the single
        # most standard datetime there is. That is what `dc:date` carries in
        # every RSS 1.0 feed. Refusing digits and a hyphen still rejects the
        # thing the anchor is for ("2026-08-021", "2026-08-02-03").
        m = re.match(r"\s*(\d{4}-\d{2}-\d{2})(?![\d-])", text)
        if not m:
            return None
        # A date-shaped prefix may have failed the first pass because the
        # day does not exist. Do not revive it or let the URL invent a date.
        try:
            parsed = datetime.strptime(m.group(1), "%Y-%m-%d").date().isoformat()
        except ValueError:
            return None

    if source_url:
        m = re.search(r"/((?:19|20)\d{2})/(0[1-9]|1[0-2])(?:/|\b)", str(source_url))
        if m:
            url_ym = f"{m.group(1)}-{m.group(2)}"
            feed_ym = parsed[:7]
            if url_ym < feed_ym:
                # More than ~2 months apart is a re-surfaced old story, not a
                # slow publisher. Date it to the first of the URL's month: the
                # day is unknown, and claiming one would be a guess.
                if (int(feed_ym[:4]) * 12 + int(feed_ym[5:7])) - \
                   (int(url_ym[:4]) * 12 + int(url_ym[5:7])) > 2:
                    return f"{url_ym}-01"
    return parsed
