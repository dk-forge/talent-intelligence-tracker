/* THE THEME CONTROL.

   FIRST, AND IN ITS OWN FUNCTION, because the dashboard's own script below
   returns immediately when #tit-dashboard is absent -- and the recall page is
   exactly that case. A control built inside that function would exist on one
   of the two pages this file loads on. Nothing here reads TIT, the API or any
   dashboard element, so it has nothing to wait for either.

   THE ATTRIBUTE IS ALREADY SET BY THE TIME THIS RUNS. tit_theme_head() in
   includes/page.php stamps <html data-theme> from localStorage before first
   paint; this file is deferred and arrives long after. So this never has to
   apply the stored theme on load, only to READ it back, light the right
   button, and write both when the reader presses one. The two must not both
   claim to be the loader, or a reader on auto gets one of them guessing.

   "auto" is the ABSENCE of the attribute rather than a value of it, which is
   what makes it real: with nothing on <html>, the prefers-color-scheme block
   in dashboard.css governs, and the page follows the device from then on,
   including when the device flips at sunset with the tab still open. */

(function () {
  'use strict';

  var host = document.querySelector('#tit-dashboard, #tit-recall');
  if (!host) return;

  var KEY = 'tit-theme';
  var MODES = ['light', 'dark', 'auto'];
  var LABELS = { light: 'Light', dark: 'Dark', auto: 'Auto' };

  // Storage is a preference, never a requirement. Private windows, a full
  // quota and a browser with storage switched off all throw on the plain call,
  // and none of them is a reason for the control to stop working for the rest
  // of the page's life: without storage the choice simply lasts one page.
  function read() {
    try {
      var v = localStorage.getItem(KEY);
      return MODES.indexOf(v) > -1 ? v : 'auto';
    } catch (e) { return 'auto'; }
  }
  function write(mode) {
    try { localStorage.setItem(KEY, mode); } catch (e) { /* the choice lasts one page */ }
  }

  var row = document.createElement('div');
  row.className = 'tit-theme-row';
  var group = document.createElement('div');
  group.className = 'tit-theme';
  group.setAttribute('role', 'group');
  row.appendChild(group);

  var buttons = {};
  MODES.forEach(function (mode) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'tit-theme-b';
    b.textContent = LABELS[mode];
    // A real button with aria-pressed: tab-reachable, announced as a toggle,
    // and operable by Space and Enter with no key handling of ours.
    b.setAttribute('aria-pressed', 'false');
    b.addEventListener('click', function () { apply(mode, true); });
    buttons[mode] = b;
    group.appendChild(b);
  });

  function apply(mode, persist) {
    if (MODES.indexOf(mode) < 0) mode = 'auto';
    if (mode === 'auto') {
      document.documentElement.removeAttribute('data-theme');
    } else {
      document.documentElement.setAttribute('data-theme', mode);
    }
    MODES.forEach(function (m) {
      buttons[m].setAttribute('aria-pressed', m === mode ? 'true' : 'false');
    });
    // The group names its own current state, so a screen reader landing on the
    // control is told what the page is set to before reading three buttons.
    group.setAttribute('aria-label', 'Colour theme: ' + mode);
    if (persist) write(mode);
  }

  apply(read(), false);
  // The 2027 look drops the page's own switch (the site header's theme button sets the theme),
  // and it is left out of the markup, not just hidden, so the contrast audit does not flag a
  // control that is present but not rendered. The saved choice above still applies.
  if (!document.body.classList.contains('tit-look-2027')) host.insertBefore(row, host.firstChild);
})();

/* Filters talk to talent/v1/query. The table is already server-rendered, so
   this only ever replaces rows that are already there. If the API is
   unreachable the page keeps working with what the server sent. */

(function () {
  'use strict';

  var root = document.getElementById('tit-dashboard');
  if (!root) return;

  // Prefer the global that wp_localize_script prints, but never depend on it.
  // Autoptimize sweeps inline scripts into an aggregated bundle while leaving
  // this file where it is (it is excluded by path), so the global can be
  // undefined at the moment this runs and defined by the time anything checks.
  // Bailing on that read is what made every control on the live page inert.
  var TIT = window.TIT;
  if (!TIT || !TIT.api) {
    TIT = { api: root.getAttribute('data-api') || '', headlineYear: root.getAttribute('data-headline-year') || '' };
  }
  // The name maps ship ONCE, on the element (the localized object stopped
  // repeating them in the reach pass of 2026-11-10 to cut page weight).
  if (!TIT.countries) {
    try {
      TIT.countries = JSON.parse(root.getAttribute('data-countries') || '{}');
    } catch (e) { TIT.countries = {}; /* names degrade to the raw country codes */ }
  }
  if (!TIT.states) {
    try {
      TIT.states = JSON.parse(root.getAttribute('data-states') || '{}');
    } catch (e) { TIT.states = {}; /* names degrade to the raw postal codes */ }
  }
  // The pending-archive note, composed by the SERVER (the collectors the
  // schedule covers, plus the finished sentence with its derived next-check
  // date). This script only ever prints it, so a repaint is byte-identical to
  // the first paint and the date has exactly one derivation. Absent attribute
  // means no promise file on the server, and then no note is rendered at all.
  var ARCHIVE_NOTE = null;
  try {
    ARCHIVE_NOTE = JSON.parse(root.getAttribute('data-archive-note') || 'null');
  } catch (e) { ARCHIVE_NOTE = null; }
  if (!ARCHIVE_NOTE || !ARCHIVE_NOTE.text || !ARCHIVE_NOTE.collectors) ARCHIVE_NOTE = null;
  if (!TIT.api) return;

  /* Loading / loaded / failed -------------------------------------------
     THREE STATES, AND THE THIRD ONE IS THE POINT. The owner reported this
     dashboard looking frozen while a fetch was in flight: the previous
     numbers stayed on screen, fully styled, looking final, for as long as
     the host took to answer. Both halves of every catch here used to say
     "leave the existing rows in place", which is correct as a fallback and
     silent as a signal.

     The rule this repo keeps relearning is that a mechanism which looks
     alive while doing nothing is worse than one that visibly stops, so
     busyTrack carries its own deadline: a request that has neither answered
     nor failed by LOAD_TIMEOUT_MS is given up on, aborted, and the region
     says so with a retry rather than turning forever.

     Accessibility is wired two ways because they answer different
     questions. aria-busy on the region tells a screen reader that what it
     can see is stale. The overlay is role="status", so its wording is
     announced politely on entry and again when it changes to the failure
     copy. Neither depends on the spinner, which prefers-reduced-motion
     removes (.tit-load-spin in dashboard.css).

     Nothing moves. The overlay is absolutely positioned inside the region,
     so it takes no flow space, and busyBegin freezes the region's current
     height for the duration, with a floor for a region that is empty on
     first paint.

     busyBegin is also where a SUPERSEDED request is cancelled: starting a
     new load on a region aborts the one it replaces, which is the abort
     machinery the filter path used to keep by hand. A rejection from that
     abort arrives holding a retired token and is ignored, so a fast typist
     never sees an error for a request they themselves replaced. */
  var LOAD_TIMEOUT_MS = 20000;
  var LOAD_MIN_H = 132;
  var BUSY = {};
  var BUSY_TOKEN = 0;

  function busyOverlay(el) {
    var node = document.createElement('div');
    node.className = 'tit-load';
    node.setAttribute('role', 'status');
    node.innerHTML = '<span class="tit-load-spin" aria-hidden="true"></span>' +
      '<span class="tit-load-msg"></span>' +
      '<button type="button" class="tit-load-retry" hidden>Try again</button>';
    el.appendChild(node);
    return node;
  }

  function busyBegin(id, label) {
    var el = document.getElementById(id);
    if (!el) return null;
    var st = BUSY[id];
    if (st && st.ctrl) { try { st.ctrl.abort(); } catch (e) { /* already settled */ } }
    if (!st || !st.overlay || !st.overlay.parentNode) {
      el.classList.add('tit-load-host');
      el.style.minHeight = Math.max(el.offsetHeight || 0, LOAD_MIN_H) + 'px';
      st = BUSY[id] = { el: el, overlay: busyOverlay(el), timer: null, ctrl: null };
    }
    st.token = ++BUSY_TOKEN;
    el.setAttribute('aria-busy', 'true');
    st.overlay.classList.remove('tit-load-failed');
    st.overlay.querySelector('.tit-load-msg').textContent = label || 'Loading';
    st.overlay.querySelector('.tit-load-retry').hidden = true;
    return st;
  }

  function busyClear(id) {
    var st = BUSY[id];
    if (!st) return;
    if (st.timer) clearTimeout(st.timer);
    if (st.overlay && st.overlay.parentNode) st.overlay.parentNode.removeChild(st.overlay);
    st.el.classList.remove('tit-load-host');
    st.el.setAttribute('aria-busy', 'false');
    // Released only after the browser has painted what replaced it, so the
    // region never collapses and reflows between the two.
    var el = st.el;
    (window.requestAnimationFrame || setTimeout)(function () { el.style.minHeight = ''; });
    delete BUSY[id];
  }

  function busyFail(id, message, retry) {
    var st = BUSY[id];
    if (!st) st = busyBegin(id, message);
    if (!st) return;
    if (st.timer) { clearTimeout(st.timer); st.timer = null; }
    // Retire the token. An answer that arrives after we gave up belongs to a
    // request this region no longer holds, and it must not clear an error the
    // reader is currently looking at, nor paint its data behind their back.
    st.token = ++BUSY_TOKEN;
    st.el.setAttribute('aria-busy', 'false');
    st.overlay.classList.add('tit-load-failed');
    st.overlay.querySelector('.tit-load-msg').textContent = message;
    var btn = st.overlay.querySelector('.tit-load-retry');
    btn.hidden = !retry;
    btn.onclick = retry ? function () { busyClear(id); retry(); } : null;
  }

  // `companions` are regions painted by the SAME call, given as [id, label]
  // pairs. They belong here rather than in the caller, because a caller can
  // only move them from the promise's own then/catch, and a promise that never
  // settles never runs either. That is exactly what the deadline exists for,
  // and it is not hypothetical: the sibling tracker shipped this with the chart
  // zone driven from the aggregate call's catch, and a stalled fetch left the
  // tiles correctly in the failed state with the charts spinning underneath
  // them forever. Measured on the live page. One deadline moves every region it
  // started, and the earlier busyFailed() probe the caller used to need is gone
  // with the arrangement that needed it.
  function busyTrack(id, label, make, retry, companions) {
    companions = companions || [];
    var st = busyBegin(id, label);
    if (!st) return make(null);
    companions.forEach(function (c) { busyBegin(c[0], c[1]); });
    var token = st.token;
    var ctrl = null;
    try { ctrl = new AbortController(); } catch (e) { ctrl = null; }
    st.ctrl = ctrl;
    var live = function () { return BUSY[id] && BUSY[id].token === token; };
    var all = function (fn) { fn(id); companions.forEach(function (c) { fn(c[0]); }); };
    st.timer = setTimeout(function () {
      if (!live()) return;
      if (ctrl) { try { ctrl.abort(); } catch (e) { /* already settled */ } }
      all(function (r) { busyFail(r, 'This is taking longer than usual.', retry); });
    }, LOAD_TIMEOUT_MS);
    return make(ctrl ? ctrl.signal : null).then(function (value) {
      if (live()) all(busyClear);
      return value;
    }, function (err) {
      if (live()) all(function (r) { busyFail(r, 'We could not load this data.', retry); });
      throw err;
    });
  }

  var tbody = document.getElementById('tit-rows');
  // Keys are the API's query parameter names, so refresh() can build the
  // querystring straight from this map without a translation layer.
  var inputs = {
    pillar: document.getElementById('tit-f-pillar'),
    direction: document.getElementById('tit-f-direction'),
    'function': document.getElementById('tit-f-function'),
    industry: document.getElementById('tit-f-industry'),
    country: document.getElementById('tit-f-country'),
    state: document.getElementById('tit-f-state'),
    city: document.getElementById('tit-f-city'),
    confidence: document.getElementById('tit-f-confidence'),
    min_funding_usd: document.getElementById('tit-f-min_funding_usd'),
    funding_stage: document.getElementById('tit-f-funding_stage'),
    employer_type: document.getElementById('tit-f-employer_type'),
    work_mode: document.getElementById('tit-f-work_mode'),
    site_event: document.getElementById('tit-f-site_event'),
    deal_type: document.getElementById('tit-f-deal_type'),
    money_basis: document.getElementById('tit-f-money_basis'),
    country_basis: document.getElementById('tit-f-country_basis'),
    company: document.getElementById('tit-f-company'),
    q: document.getElementById('tit-f-q'),
    since: document.getElementById('tit-f-since'),
    until: document.getElementById('tit-f-until'),
    detail: document.getElementById('tit-f-detail'),
    sort: document.getElementById('tit-f-sort')
  };

  // Values that narrow nothing. They are never sent, never become a chip, and
  // never make the page count as filtered. Without this, country_basis="any"
  // and sort="newest" would each show as an active filter on a page nobody had
  // touched, which is the fastest way to make a filter bar mean nothing.
  // `detail` is here even though it is not neutral in the API's sense: it does
  // narrow the page. It gets no chip because the detail bar above the table
  // states it far more loudly than a chip could, with both counts and our
  // definition of routine printed in full. A chip would be a quieter version of
  // something already impossible to miss.
  var NEUTRAL = { sort: 'notable', country_basis: 'any', detail: 'notable' };

  // How each filter names itself in the active-filter bar.
  // These name the filter in the active-filter bar, and they mirror the labels
  // above the controls themselves. A chip reading "Roles" over a control
  // reading "Team or function" is two names for one thing.
  // Title Case, and the SAME words as the controls themselves. A chip reading
  // "Roles" over a control reading "Team Or Function" is two names for one
  // thing, and no word here appears anywhere else in the product with a
  // different meaning.
  var FILTER_LABEL = {
    pillar: 'Looking For', direction: 'Looking For', 'function': 'Team',
    industry: 'Industry', country: 'Where', state: 'Where', city: 'Where',
    stated_headcount: 'Headcount', employer_type: 'Employer Type',
    work_mode: 'Work Setup', deal_type: 'Deal Type', site_event: 'Site Change',
    money_basis: 'Kind of Money',
    confidence: 'Evidence', country_basis: 'Places', company: 'Employer',
    min_funding_usd: 'Amount Raised', funding_stage: 'Funding Stage',
    q: 'Search', since: 'From', until: 'To', region: 'Region', quickview: 'View',
    // The period shorthand's chips. year/quarter/month are not API parameters:
    // the selects write real dates into since/until, and when the window
    // exactly spans a period the chips name the period instead of two raw
    // dates, because "Year: 2026" is what the reader chose.
    year: 'Year', quarter: 'Quarter', month: 'Month'
  };

  // Saved views that no longer have a button of their own but can still be
  // switched on (by a matrix cell, or by a shared link).
  var QV_LABEL = { 'funding=1': 'Funding updates' };

  // "Educational Institution", not "Education". The bare word also names an
  // INDUSTRY in the panel above, so the same string appeared in two groups
  // meaning two different things: the sector an employer trades in, and the
  // kind of organisation it is. A university filing a pay-gap return is an
  // educational institution; an ed-tech startup is in the education industry
  // and is a Startup. The stored value (`education` in
  // pipeline/vocab.EMPLOYER_TYPES) is untouched.
  var EMPLOYER_TYPE_LABEL = {
    'public': 'Public Company', 'private': 'Private Company', startup: 'Startup',
    government: 'Government', nonprofit: 'Nonprofit',
    education: 'Educational Institution'
  };
  var WORK_MODE_LABEL = {
    remote: 'Remote', hybrid: 'Hybrid', onsite: 'Onsite',
    rto_mandate: 'Return To Office', flexible: 'Flexible'
  };
  // "Initial Public Offering" spelled out, because "IPO" is ALSO a funding
  // stage in the panel above and the two groups sat one above the other
  // offering the identical three letters. They are genuinely different
  // questions -- Funding Stage asks what round this was, Deal Type asks what
  // kind of transaction it was -- so the fix is to say the deal one at length
  // rather than to drop either. Stored value (`ipo`) unchanged.
  // The last three are capital events rather than deals: a company taking money
  // in somewhere other than a venture round. They carry NO funding figure by
  // design -- the pipeline refuses to store one on them -- so a reader
  // filtering to them is asking "who is financing, and how", not "who raised".
  var DEAL_TYPE_LABEL = {
    acquisition: 'Acquisition', acquired: 'Acquired', merger: 'Merger',
    divestiture: 'Divestiture', joint_venture: 'Joint Venture',
    ipo: 'Initial Public Offering',
    bond_issue: 'Bond Issue', public_offering: 'Public Share Offering',
    project_finance: 'Project Financing',
    // THE FOUR MONEY-BASIS KINDS, which are deal_type values too and had no
    // entry here until 2026-09-06. pipeline/money_raised.py stores its verdict
    // in BOTH columns on purpose ("the verdict's home is the deal_type
    // column"), so /facets offers fund_raise, outbound_investment and
    // state_funding in the Deal Type control on the live site today. With no
    // label the control listed them under their stored names and a chip read
    // `state_funding`, while the same value picked from Kind of Money read
    // "Government Funding": one value, two names, decided by which control the
    // reader touched. The parity test beside the money map now walks the
    // deal-type vocabulary as well, which is what would have caught this.
    //
    // These four DO read the same in both controls, and that is right rather
    // than the collision the IPO note above is about: for them the two columns
    // carry ONE verdict from one module, so "Fund Close" answers both "what
    // happened" and "what is this figure". ipo and acquisition are the case
    // where the two genuinely differ, and they still differ.
    fund_raise: 'Fund Close',
    outbound_investment: 'Outbound Investment',
    state_funding: 'Government Funding',
    pledge: 'Investment Pledge',
    secondary_sale: 'Secondary Sale'
  };

  // WHAT THE DOLLARS ON A ROW ACTUALLY ARE, which is a different question from
  // what kind of transaction the row describes, and the reason the site's money
  // total is smaller than its funding view. Only 'company_raise' is summed;
  // everything else here is a figure the page holds, shows and deliberately
  // does not add up. See tit_money_where() and pipeline/money_raised.py.
  //
  // The transaction kinds are named as FIGURES, never with the bare word Deal
  // Type already uses one control away: "Acquisition" there is what happened,
  // "Acquisition Price" here is what the number is. Two controls offering the
  // identical string for two different questions is the defect the IPO note
  // above was written about.
  var MONEY_BASIS_LABEL = {
    company_raise: 'Money the Employer Raised',
    fund_raise: 'Fund Close',
    outbound_investment: 'Outbound Investment',
    state_funding: 'Government Funding',
    pledge: 'Investment Pledge',
    secondary_sale: 'Secondary Sale',
    acquisition: 'Acquisition Price', acquired: 'Sale Price',
    merger: 'Merger Value', divestiture: 'Divestiture Price',
    joint_venture: 'Joint Venture Commitment',
    ipo: 'IPO Proceeds', bond_issue: 'Bond Proceeds',
    public_offering: 'Share Offering Proceeds',
    project_finance: 'Project Financing'
  };

  // What an employer did with a place of work. "Announced" is its own value
  // and not a softer word for "Opened": a plant promised for 2028 and a
  // building open this morning are different answers to "who is here now".
  var SITE_EVENT_LABEL = {
    opened: 'Opened', closed: 'Closed', expanded: 'Expanded',
    relocated: 'Relocated', announced: 'Announced'
  };

  // Round names as a reader says them. Mirrors tit_funding_stage_labels().
  var STAGE_LABEL = {
    pre_seed: 'Pre-Seed', seed: 'Seed', series_a: 'Series A',
    series_b: 'Series B', series_c: 'Series C',
    series_d_plus: 'Series D or Later', growth: 'Growth', debt: 'Debt',
    grant: 'Grant', ipo: 'IPO', other: 'Other'
  };

  // What a record is BASED ON, said plainly. The stored values (verified,
  // reported, rumored) are our vocabulary: "verified" reads as a badge we
  // awarded rather than a statement about the source.
  var CONFIDENCE_LABEL = {
    verified: 'Official Filing',
    reported: 'News Report',
    rumored: 'Unconfirmed'
  };

  // The public trust tier (docs/VERIFICATION_TIERS.md), sent additively by
  // /query as r.tier and r.rumored. Older cached rows lack it, so they fall
  // back to the evidence label above.
  var TIER_LABEL = {
    verified: 'Verified: official filing',
    reported: 'Reported: news',
    measured: 'Measured: job board'
  };
  function tierLabel(r) {
    if (r.tier === 'reported' && r.rumored) { return 'Reported: unconfirmed'; }
    return TIER_LABEL[r.tier] || CONFIDENCE_LABEL[r.confidence] || r.confidence;
  }

  // Which map names the values of which fetched control. One registry rather
  // than a labels argument at the fill site and a raw value everywhere else:
  // applyUrlState() adds an option for a value a shared link carried BEFORE
  // /facets answers, and without this it added it under its stored name, so a
  // deep link's chip read `company_raise` while the same value picked from the
  // control read "Money the Employer Raised". Same value, two names, decided by
  // which of two things happened first.
  var FACET_LABEL = {
    funding_stage: STAGE_LABEL, employer_type: EMPLOYER_TYPE_LABEL,
    work_mode: WORK_MODE_LABEL, deal_type: DEAL_TYPE_LABEL,
    site_event: SITE_EVENT_LABEL, money_basis: MONEY_BASIS_LABEL
  };

  function facetLabel(key, value) {
    var map = FACET_LABEL[key];
    return (map && map[value]) || (key === 'country' ? countryLabel(value) : value);
  }

  // Mirrors the `tit-{signal_direction}` class tit_card_html() prints. `neutral`
  // was missing and fell through to the bare tag, which put a different class on
  // a repainted card than on the one the server sent.
  var DIRECTION_CLASS = {
    hiring: 'tit-hiring',
    displacement: 'tit-displacement',
    comp_shift: 'tit-comp_shift',
    neutral: 'tit-neutral'
  };

  // Recruiter language. Colour never carries the meaning on its own, so the
  // words have to be right.
  // MIRRORS $directions IN shortcodes.php AND MUST STAY IDENTICAL TO IT. The
  // server prints these on the first paint and this map reprints them on every
  // repaint, so a divergence shows up as a label that changes the first time a
  // reader touches a filter. See the one-vocabulary note beside $labels there
  // for why "Adding Roles" replaced "Hiring up".
  var DIRECTION_LABEL = {
    hiring: 'Adding Roles',
    displacement: 'Cutting Roles',
    comp_shift: 'Pay Change',
    // Matches the PHP label. This bucket is "the source says nothing about
    // headcount" (a funding round with no hiring plan, a CEO succession), not
    // a vague other-category, and naming it that way is truer to the rule that
    // we never infer a direction the source did not state.
    neutral: 'Headcount Not Stated'
  };

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  // esc() for an href is entity escaping, and entity escaping does not make a
  // URL safe: `javascript:alert(1)` contains no character esc() touches, so it
  // survives intact and the browser runs it on click. The SERVER paint of the
  // same links uses esc_url(), which enforces a scheme allowlist, so a poisoned
  // source_url was inert on first paint and live the moment a filter change
  // repainted the card in JS. Two paints of one field disagreeing about what is
  // safe is the defect; this is the client half agreeing with esc_url.
  //
  // Returns '' for anything that is not http(s), and the callers drop the
  // anchor entirely rather than render a dead one. Defence in depth: every
  // source_url is validated on the way in and this is a page the server also
  // renders. Depth is the point.
  function escUrl(value) {
    var raw = String(value == null ? '' : value).trim();
    // Strip the control characters a URL may not contain but a string may:
    // "java\tscript:" is parsed as "javascript:" by browsers.
    var probe = raw.replace(/[\u0000-\u0020\u007f]/g, '').toLowerCase();
    if (!/^https?:\/\//.test(probe)) return '';
    return esc(raw);
  }

  function populateFacets() {
    busyTrack('tit-more', 'Loading the filters', function (signal) {
      return fetch(TIT.api + 'facets', signal ? { signal: signal } : {})
        .then(function (r) {
          // A non-ok response used to resolve to null and reach the same quiet
          // fallback as success. It is a failure, so it throws and lands in the
          // failed state like one.
          if (!r.ok) throw new Error('HTTP ' + r.status);
          return r.json();
        });
    }, populateFacets)
      .then(function (data) {
        if (!data) return;
        // Only geography is data-driven; roles and industries are closed
        // vocabularies and are already rendered server-side.
        // Countries are listed by name and sorted by name. /facets returns ISO
        // codes, and a dropdown reading "AE, AR, AT" asks the reader to know
        // the codebook before they can pick a country.
        fill(inputs.country, data.countries, true);
        fill(inputs.state, data.states, false, TIT.states);
        fill(inputs.city, data.cities);
        // Only the rounds we actually hold, so the control cannot offer a
        // stage that returns an empty page.
        fillFacetControl('funding_stage', data.funding_stages, FACET_LABEL.funding_stage);
        fillFacetControl('employer_type', data.employer_types, FACET_LABEL.employer_type);
        fillFacetControl('work_mode', data.work_modes, FACET_LABEL.work_mode);
        fillFacetControl('deal_type', data.deal_types, FACET_LABEL.deal_type);
        // The control the "Total Raised" figure's own link depends on.
        fillFacetControl('money_basis', data.money_bases, FACET_LABEL.money_basis);
        fillFacetControl('site_event', data.site_events, FACET_LABEL.site_event);
        fillPlaces(data);
      })
      // The controls still degrade to what the server rendered; what changed is
      // that the reader is told the geography lists did not arrive, instead of
      // being handed three empty dropdowns with no explanation. busyTrack has
      // already put the failed state and its retry on the panel.
      .catch(function () { /* state is on the panel; nothing further to do */ });
  }

  function fill(select, values, asCountries, labels) {
    if (!select || !values) return;
    var items = values.map(function (v) {
      return { value: v, label: asCountries ? countryLabel(v) : ((labels && labels[v]) || v) };
    });
    if (asCountries) {
      items.sort(function (a, b) { return a.label.localeCompare(b.label); });
    }
    items.forEach(function (item) {
      // Never a second copy of a value the select already holds: a shared link
      // is restored before /facets answers, so the value it carried has
      // already been added by hand (see applyUrlState).
      var seen = Array.prototype.some.call(select.options, function (o) {
        return o.value === item.value;
      });
      if (seen) return;
      var opt = document.createElement('option');
      opt.value = item.value;
      opt.textContent = item.label;
      select.appendChild(opt);
    });
  }

  // One "Where" control over three columns, grouped so a reader picks a place
  // and never a column. Three separate geography dropdowns was the clearest
  // symptom of the schema showing through the paint.
  function fillPlaces(data) {
    var sel = document.getElementById('tit-f-place');
    if (!sel || !data) return;
    var groups = [
      // Sorted by NAME, never by ISO code: a list reading "AE, AR, AT" asks the
      // reader to know the codebook before they can pick a country. The flag
      // prefixes the label but the sort key is the name, so Germany still files
      // under G. An <option> cannot carry aria-hidden on part of its text, so a
      // screen reader hears the flag and then the name; the name is what
      // carries the meaning either way.
      ['Countries', 'country', (data.countries || []).map(function (v) {
        var flag = countryFlag(v);
        return { v: v, l: countryLabel(v), t: (flag ? flag + ' ' : '') + countryLabel(v) };
      }).sort(function (a, b) { return a.l.localeCompare(b.l); })],
      ['US states', 'state', (data.states || []).map(function (v) {
        return { v: v, l: stateLabel(v) };
      }).sort(function (a, b) { return a.l.localeCompare(b.l); })],
      ['Cities', 'city', (data.cities || []).map(function (v) { return { v: v, l: v }; })]
    ];
    groups.forEach(function (g) {
      var box = document.createElement('optgroup');
      box.label = g[0];
      g[2].forEach(function (item) {
        var value = g[1] + ':' + item.v;
        var seen = Array.prototype.some.call(sel.options, function (o) { return o.value === value; });
        if (seen) return;
        var opt = document.createElement('option');
        opt.value = value;
        opt.textContent = item.t || item.l;
        box.appendChild(opt);
      });
      if (box.children.length) sel.appendChild(box);
    });
    syncPlace();
  }

  var MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];

  // The date the SOURCE carries, never the date we happened to capture it, and
  // said out loud when there is not one. Parsed by hand from YYYY-MM-DD rather
  // than through Date(), which reads a bare date as UTC midnight and can show
  // the previous day to anyone west of Greenwich.
  // A real <time datetime> when there is a date, and the shared not-stated
  // string wrapped in the contract's card-nowhere class when there is not.
  // Mirrors tit_card_html() in shortcodes.php.
  function whenCell(r) {
    var iso = (r.published_date || '').slice(0, 10);
    var d = iso.split('-');
    if (d.length !== 3) return '<span class="tit-card-when tit-card-nowhere">Date not stated</span>';
    return '<time class="tit-card-when" datetime="' + esc(iso) + '">' +
      esc(String(+d[2]) + ' ' + (MONTHS[+d[1] - 1] || '') + ' ' + d[0]) + '</time>';
  }

  // When THIS TRACKER first listed the row (card contract 1.1.0, card-listed):
  // captured_at, written once on insert and never on update, read by its UTC
  // date. Beside the source's date, never instead of it. No captured_at, or one
  // that is not a real date, renders nothing: never a guess and never the
  // published_date standing in. Mirrors tit_card_listed_date() in
  // shortcodes.php; tests/test_card_first_listed.py runs both.
  function listedCell(r) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String((r && r.captured_at) || ''));
    if (!m || +m[1] < 1 || +m[2] < 1 || +m[2] > 12 || +m[3] < 1) return '';
    return '<time class="tit-card-listed" datetime="' + esc(m[0]) + '">First listed ' +
      esc(String(+m[3]) + ' ' + MONTHS[+m[2] - 1] + ' ' + m[1]) + '</time>';
  }

  // The archived copy, and only ever as a SECOND link beside the publisher's
  // own. Source links rot: outlets unpublish, URL schemes change, domains
  // lapse. When that happens a sourced claim silently becomes an unsourced one,
  // which is the one failure this product cannot absorb. A neutral third-party
  // snapshot keeps the evidence reachable without ever replacing the citation.
  // Must render identically to shortcodes.php, or a filtered row would differ
  // from the row it replaced.
  // Three states, mirroring tit_archive_note_html(): the link where a snapshot
  // exists; on a publisher-sourced row without one, the server-composed
  // pending sentence with its derived next-check date (ARCHIVE_NOTE, printed
  // verbatim so both paints agree); nothing on rows whose documents a
  // government already preserves, because promising those a re-check the
  // schedule never makes would be a false sentence. Still never a dead link.
  // The middot before either is a CSS ::before rather than a text node here,
  // so it cannot wrap to the start of a line in the card layout.
  // The one place a source link becomes an anchor. Two call sites painted this
  // by hand and both used esc(); a single definition is what stops the next
  // one from doing it a third way. A row whose URL fails the scheme check
  // still shows its publisher, as plain text: dropping the name would hide
  // that we hold the record at all, which is a worse answer than a dead link.
  // The headline's language tag (pipeline/language.py: ISO 639-1, NULL when
  // the detector is not sure). Emitted as an HTML lang attribute on the
  // headline, and as hreflang on the source link, because the headline is the
  // source's own words in the source's own language. Nothing when unknown:
  // NULL means "not sure", never "English", and a wrong lang makes a screen
  // reader pronounce the line in the wrong voice. Mirrors tit_lang_attr().
  function langCode(r) {
    var c = String((r && r.language) || '').trim().toLowerCase();
    return /^[a-z]{2}$/.test(c) ? c : '';
  }

  function langAttr(r) {
    var c = langCode(r);
    return c ? ' lang="' + c + '"' : '';
  }

  function srcAnchor(r) {
    var href = escUrl(r.source_url);
    var name = esc(r.source_name);
    if (!href) return '<span class="tit-card-src-name">' + name + '</span>';
    var hl = langCode(r);
    return '<a href="' + href + '"' + (hl ? ' hreflang="' + hl + '"' : '') +
      ' rel="nofollow noopener" target="_blank">' +
      name + '</a>';
  }

  function archivedLink(r) {
    if (!r.archive_url) {
      if (ARCHIVE_NOTE && r.collector &&
          ARCHIVE_NOTE.collectors.indexOf(r.collector) !== -1) {
        return '<span class="tit-archive-wait">' + esc(ARCHIVE_NOTE.text) + '</span>';
      }
      return '';
    }
    var archiveHref = escUrl(r.archive_url);
    if (!archiveHref) return '';
    return '<span class="tit-archived"><a href="' + archiveHref +
      '" rel="nofollow noopener" target="_blank" ' +
      'title="Archived copy at the Internet Archive">Archived</a></span>';
  }

  // Read-throughs the board collector stamps VERBATIM on every row it emits.
  // The page explains the category once (the About Job Board Readings note
  // over the cards); a card whose read-through is one of these prints only its
  // fact. EXACT match, whole string, so anything the model wrote about one
  // record renders untouched. MIRRORS tit_boilerplate_readthroughs() in
  // shortcodes.php character for character; collectors/ats_boards.py is the
  // source of both strings.
  var BOILERPLATE_RT = [
    'A board that grows week on week is the earliest public evidence ' +
    'of hiring intent an employer produces: it moves before any ' +
    'announcement and before any filing. Treat the direction as the ' +
    'reliable part and the exact count as approximate, since roles are ' +
    'reposted, split across locations and withdrawn without notice.',
    'Advertised bands move before published pay data does, because ' +
    'they are set by what an employer thinks it must offer to fill ' +
    'a role today. Read the direction across postings rather than ' +
    'any one band, and remember this is the ask, not the settlement.',
    'What an employer advertises is the offer a candidate can ' +
    'accept today. It moves before any return-to-office ' +
    'announcement, because a policy reaches the job postings ' +
    'before it reaches a press release. Read it as the shape of ' +
    'the roles being hired for, not of the whole workforce, and ' +
    'read the direction rather than the exact share.'
  ];

  // ONE RESULT CARD, TO THE SHARED CONTRACT IN docs/card-contract.json.
  //
  // This MUST produce the same markup tit_card_html() produces in
  // shortcodes.php, or a filtered card would lay out differently from the card
  // it replaced, and the same shape the sibling AI Layoff Tracker renders:
  // same regions, same class suffixes, same badge order, same four direction
  // words. tests/test_card_contract.py pins all of it.
  //
  // Reading order, and it is the order a person needs:
  //   rail  who they are, what sector, where
  //   body  what kind of move (direction, evidence, amount), the fact, our read
  //   foot  when, and the document it came from
  function renderCard(r) {
    // Fall back to headquarters when the source named no place, and say so.
    var isHq = !r.city && !r.country;
    var place = r.city || r.hq_city || '';
    var code = r.country || r.hq_country || '';
    var country = countryLabel(code);
    var where = esc([place, country].filter(Boolean).join(', '));
    if (!where) {
      where = '<span class="tit-card-nowhere">Location not stated</span>';
    } else if (isHq) {
      where += ' <span class="tit-hq" title="Employer headquarters, not a location named in the source">HQ</span>';
    }

    // Omitted entirely when the record carries none. Never an empty line and
    // never a placeholder: the contract asks for the field to be absent.
    var industry = r.industry
      ? '<span class="tit-card-industry">' + esc(INDUSTRY_LABEL[r.industry] || r.industry) + '</span>'
      : '';

    // Badge three, and ONLY when there is an amount. There is no "no funding
    // stated" pill: the direction badge already says what the source did and
    // did not tell us, and a second badge repeating it was the duplicate the
    // shared contract removed. Real text for the unit, never a CSS ::after: a
    // bare "$12M" tells a screen reader nothing about what was raised.
    var usd = Number(r.funding_amount_usd || 0);
    var amount = usd > 0
      ? '<span class="tit-card-amt">' + esc(moneyShort(usd)) +
        '<span class="tit-card-amt-unit"> raised</span></span>'
      : '';

    return '<li class="tit-card">' +
      '<div class="tit-card-rail">' +
        '<span class="tit-card-employer">' + esc(r.company) + '</span>' +
        industry +
        '<span class="tit-card-where">' + where + '</span>' +
      '</div>' +
      '<div class="tit-card-body">' +
        // Contract badge order: direction, evidence, amount.
        '<div class="tit-card-badges">' +
          '<span class="tit-card-dir tit-tag ' + (DIRECTION_CLASS[r.signal_direction] || 'tit-neutral') + '">' +
            esc(DIRECTION_LABEL[r.signal_direction] || r.signal_direction) + '</span>' +
          '<span class="tit-card-ev tit-conf tit-c-' + esc(r.confidence) + '">' +
            esc(CONFIDENCE_LABEL[r.confidence] || r.confidence) + '</span>' +
          amount +
        '</div>' +
        '<span class="tit-card-h tit-h"' + langAttr(r) + '>' + esc(r.headline) + '</span>' +
        (r.talent_readthrough &&
         BOILERPLATE_RT.indexOf(String(r.talent_readthrough).trim()) === -1
          ? '<p class="tit-card-rt tit-rt">' + esc(r.talent_readthrough) + '</p>' : '') +
        '<div class="tit-card-foot">' +
          whenCell(r) +
          listedCell(r) +
          '<span class="tit-card-src">' + srcAnchor(r) +
            archivedLink(r) + '</span>' +
        '</div>' +
      '</div>' +
      '</li>';
  }

  // --- The rest of the page follows the filters -----------------------------
  // Until now only the table re-rendered, so the hero said "13 updates · 3
  // countries" and the charts drew the whole world while the rows underneath
  // showed one region. The page implied the filter applied to everything, and
  // that implication is exactly what a dashboard must not get wrong.

  // Mirrors $labels in shortcodes.php. Keep identical: see the one-vocabulary
  // note there. Display only -- every chart row carries its key on data-k.
  var PILLAR_LABEL = {
    company_development: 'Growing and Expanding',
    leadership_change: 'Leadership Moves',
    rewards_comp: 'Pay and Benefits',
    how_we_work: 'Ways of Working'
  };

  var INDUSTRY_LABEL = {
    technology: 'Technology', financial_services: 'Financial Services',
    healthcare: 'Healthcare', pharma_biotech: 'Pharma & Biotech',
    retail_ecommerce: 'Retail & E-commerce', manufacturing: 'Manufacturing',
    energy_utilities: 'Energy & Utilities', telecom: 'Telecom',
    media_entertainment: 'Media & Entertainment',
    transport_logistics: 'Transport & Logistics',
    professional_services: 'Professional Services',
    public_sector: 'Public Sector', hospitality_travel: 'Hospitality & Travel',
    education: 'Education', food_beverage: 'Food & Beverage',
    automotive: 'Automotive', aerospace_defence: 'Aerospace & Defence',
    real_estate_construction: 'Real Estate & Construction'
  };

  function nfmt(n) { return Number(n || 0).toLocaleString(); }

  // --- Money ----------------------------------------------------------------
  // These mirror tit_money_short() and tit_money_full() in shortcodes.php
  // exactly. Two formatters would drift, and a filtered page would abbreviate
  // the same figure differently from the one the server rendered.
  var MONEY_UNITS = ['K', 'M', 'B', 'T'];

  // The server leaves the money cards out while the dollar totals are held back; the script follows it.
  function moneyShown() { return !!document.getElementById('chart-money-country'); }

  function moneyShort(n) {
    n = Number(n) || 0;
    if (n <= 0) return '$0';
    if (n < 1000) return '$' + nfmt(Math.round(n));
    var i = 0, v = n / 1000;
    while (v >= 1000 && i < MONEY_UNITS.length - 1) { v /= 1000; i++; }
    // One decimal below 100, none above, and a figure is never rounded into a
    // different order of magnitude: $999M stays $999M.
    v = (v < 100) ? Math.round(v * 10) / 10 : Math.round(v);
    if (v >= 1000 && i < MONEY_UNITS.length - 1) { v = Math.round(v / 100) / 10; i++; }
    return '$' + String(v) + MONEY_UNITS[i];
  }

  function moneyFull(n) { return '$' + nfmt(Math.round(Number(n) || 0)); }

  // The FULL coverage sentence, mirroring tit_money_coverage_sentence(). It
  // has ONE home on the page now (the About The Money Figures note over the
  // money cards, #tit-usd-note); everything else carries the short pointer.
  // Never a hardcoded pair of numbers: a dollar total that does not say what
  // share of the data it covers is the one number this product must not print.
  function coverageFull(money) {
    if (!money || !money.coverage) return '';
    var withUsd = Number(money.coverage.with) || 0;
    var all = Number(money.coverage.all) || 0;
    if (!all) return 'No funding updates in this view yet, so there is nothing to add up.';

    // "the 3,992 of 3,992" reads as a mistake. Say so plainly when coverage is
    // complete; keep the two numbers only when they actually differ.
    return (withUsd >= all
        ? 'All ' + nfmt(all) + (all === 1 ? ' funding update states' : ' funding updates state') +
          ' a US dollar amount'
        : 'Totals cover the ' + nfmt(withUsd) + ' of ' + nfmt(all) +
          (all === 1 ? ' funding update that states' : ' funding updates that state') +
          ' a US dollar amount') +
      '; amounts in other currencies are left out rather than converted at a' +
      ' rate nobody published.';
  }

  // The per-card note, mirroring tit_money_coverage_note(): the short pointer
  // plus the one fact that differs per card, how many summable updates this
  // dimension cannot place.
  function coverageNote(money, dim) {
    if (!money || !money.coverage) return '';
    var withUsd = Number(money.coverage.with) || 0;
    var all = Number(money.coverage.all) || 0;
    var note = all
      ? 'USD-stated amounts only; the About The Money Figures note above' +
        ' says what share of funding updates that covers.'
      : coverageFull(money);

    var placed = (money.placed && dim && money.placed[dim] != null)
      ? Number(money.placed[dim]) : withUsd;
    var missing = withUsd - placed;
    if (!dim || missing <= 0) return note;
    var names = { country: 'no country', city: 'no city', industry: 'no industry' };
    return note + ' ' + nfmt(missing) +
      (missing === 1 ? ' of those names ' : ' of those name ') +
      (names[dim] || 'no category') +
      (missing === 1 ? ', so it is not on this chart.' : ', so they are not on this chart.');
  }

  // WHY AN EMPTY MONEY CHART IS EMPTY, mirroring tit_money_empty_note() in
  // shortcodes.php word for word. Keep the two identical: the server prints one
  // of these on the first paint and this reprints it on every filter change, so
  // a divergence shows up as the sentence rewriting itself.
  //
  // It replaced "No US dollar amounts in this view yet.", which was true of all
  // three causes and useful for none of them. It reads as data we are missing,
  // and the owner hit the case where it is not: Pay and Benefits plus United
  // States, where pay updates carry no funding amount, so no money chart can
  // fill under that pillar however the rest of the page is set.
  //
  //   unplaced  the view HAS amounts and this dimension places none of them. A
  //             gap in the sources, and no filter change touches it. Says how
  //             many, from the same figure the totals are built on.
  //   pillar    no amount here, and the selected pillar could not fill this
  //             chart with every other filter off (money.empty.pillar_placed,
  //             measured by the server). So the pillar is the cause, and it is
  //             named with the word the Looking For control uses.
  //   filters   no amount here and the pillar is not the reason.
  //
  // Never a typed figure. The only number is money.coverage.with.
  function moneyEmptyNote(money, dim) {
    var NAMES = { country: 'a country', city: 'a city', industry: 'an industry' };
    var name = NAMES[dim] || 'a place';
    var withUsd = (money && money.coverage) ? (Number(money.coverage.with) || 0) : 0;

    if (withUsd > 0) {
      return 'This view holds ' + nfmt(withUsd) +
        (withUsd === 1
          ? ' update with a US dollar amount, and it does not name '
          : ' updates with a US dollar amount, and not one of them names ') +
        name + '. That is missing detail in the sources, not a filter you can widen.';
    }

    var empty = (money && money.empty) || {};
    var placed = empty.pillar_placed;
    if (empty.pillar && placed && Number(placed[dim]) === 0) {
      return 'No ' + empty.pillar + ' update we hold pairs a US dollar amount with ' +
        name + ', so this chart stays empty under that setting.' +
        ' Try Looking For: Raised Money.';
    }

    return 'No update in this view states a US dollar amount.' +
      ' Try a wider country or date range.';
  }

  // Filtering to a single country produced "1 countries" in the hero, which is
  // a small thing that reads as carelessness on a page whose whole argument is
  // that the details are checked.
  function plural(n, one, many) {
    return nfmt(n) + ' ' + (Number(n) === 1 ? one : (many || one + 's'));
  }

  // $html says the labeller already returns escaped markup (the flag helper is
  // the only one that does), so the name inside it is not double-escaped.
  function paintRank(chart, rows, label, dirKey, html) {
    var wrap = chart && chart.querySelector('.tit-rank');
    if (!wrap) return;
    if (!rows.length) {
      wrap.innerHTML = '<p class="tit-rank-empty">Nothing in this view.</p>';
      return;
    }
    var max = Math.max.apply(null, rows.map(function (r) { return +r.n; })) || 1;
    // Every row the API sent, not the first six. /aggregate already returns up
    // to 40 per group, so slicing here discarded rows that had been fetched,
    // with no control anywhere on the page that could bring them back. The card
    // stays small because the list scrolls, not because the data is cut.
    // Rows are real buttons: each one is a filter (see the chart-row wiring
    // below), and a button is what makes that reachable by keyboard.
    wrap.innerHTML = rows.map(function (r) {
      var pct = Math.max(4, Math.round(100 * r.n / max));
      return '<button type="button" class="tit-rank-row" data-k="' + esc(r.k) + '"' +
        (dirKey ? ' data-dir="' + esc(r.k) + '"' : '') + ' aria-pressed="false">' +
        '<span class="tit-rank-name">' + (html ? label(r.k) : esc(label(r.k))) + '</span> ' +
        '<span class="tit-rank-track"><span class="tit-rank-fill" style="width:' + pct + '%"></span></span> ' +
        '<span class="tit-rank-n">' + nfmt(r.n) + '</span></button>';
    }).join('');
  }

  // Strongest evidence first, always, whatever order the endpoint returned.
  // CONFIDENCE_LABEL is declared in the vocabulary's own order and mirrors
  // tit_confidence_labels(), so one list decides it on both sides.
  function confidenceOrder(rows) {
    var rank = Object.keys(CONFIDENCE_LABEL);
    var at = function (k) {
      var i = rank.indexOf(k);
      // A value the vocabulary does not know goes last rather than first, which
      // is where -1 would have put it.
      return i < 0 ? rank.length : i;
    };
    return rows.slice().sort(function (a, b) { return at(a.k) - at(b.k); });
  }

  function paintAggregate(data, ytd) {
    var total = +data.total || 0;

    // The freshness panel restates the view, exactly as the old hero fine
    // print did: a filtered page must never carry worldwide totals in its own
    // header. freshStatsHtml mirrors tit_fresh_stats_html() in shortcodes.php.
    // `ytd` (the current-year slice under the same filters) keeps the
    // this-year/all-time pairing through every repaint; it is null whenever
    // the view is date-narrowed and the pairing would lie.
    var fresh = document.getElementById('tit-fresh-stats');
    if (fresh) {
      fresh.innerHTML = freshStatsHtml(data, total, ytd);
      // The 2027 look hides these pairs only while they repeat the number cards above the
      // dashboard, which describe the unfiltered year. Any real filter makes them different.
      var filtered = false;
      if (lastAggParams && lastAggParams.forEach) {
        lastAggParams.forEach(function (v, k) {
          if (k === 'per_page' || k === 'page' || k === 'sort' || k === 'include') return;
          if (k === 'detail' && v === 'notable') return;
          if (v !== '') filtered = true;
        });
      }
      fresh.classList.toggle('tit-fresh-filtered', filtered);
    }

    // The Search button's own count is a promise about the table under it.
    var ctaN = document.getElementById('tit-cta-n');
    if (ctaN) ctaN.textContent = nfmt(total);

    // The ribbon's country count moves with the filters like its date span.
    var ribbonC = document.getElementById('tit-ribbon-c');
    if (ribbonC) ribbonC.textContent = nfmt(data.countries);

    // The at-a-glance matrix moves with the filters like everything else. It
    // used to be the one part of the hero that did not, so a filtered page
    // had its own summary contradicting its own strip. Markup mirrors
    // tit_glance_matrix_html() in shortcodes.php, the same contract renderRow
    // has with the table.
    // The trend chart moves with the filters too, and it arrives as markup
    // rather than as a series. See tit_aggregate_trend() in api.php: the chart
    // carries a continuity gate that decides which lines may honestly be drawn,
    // and a second copy of that decision written here could disagree with the
    // server's. A blank string is a real answer (nothing in this view clears
    // the gate), so it is assigned rather than skipped.
    // The box carries the card's (i) panel as well as the plot, because both
    // move with the filters: a narrower view redraws the lines AND changes
    // which signals could honestly be drawn at all. Its panel arrives open
    // (the server always ships them open, see tit_chart_head), so the (i) is
    // told to reassert itself or every filter change would reopen it.
    var trendBox = document.getElementById('tit-trend-box');
    if (trendBox && typeof data.trend_html === 'string') {
      trendBox.innerHTML = data.trend_html;
      syncChartNotes();
    }

    // The caveat's one home follows the filters like every figure it governs:
    // the About The Money Figures note always describes the view on screen.
    var usdNote = document.getElementById('tit-usd-note-p');
    if (usdNote && data.money) usdNote.textContent = coverageFull(data.money);

    var glance = root.querySelector('.tit-glance');
    if (glance && data.glance && data.glance.rows) {
      glance.innerHTML = matrixHtml(data.glance);
    }

    // Cards are found by id, never by position. They used to be indexed out of
    // a querySelectorAll over every .tit-chart on the page, so adding a card
    // anywhere above would have silently repainted the wrong three.
    // Pillars keep their own markup (a bar per pillar), so they are painted
    // separately from the two rank charts.
    var pillars = root.querySelector('.tit-pillars');
    if (pillars) {
      var rows = data.by_pillar || [];
      // Buttons with span children, never divs inside a button: a button may
      // only contain phrasing content, and the spans carry the layout in CSS.
      pillars.innerHTML = rows.length ? rows.map(function (r) {
        var pct = total ? Math.round(100 * r.n / total) : 0;
        return '<button type="button" class="tit-pillar" data-k="' + esc(r.k) + '" aria-pressed="false">' +
          '<span class="tit-pillar-head">' +
          '<span class="tit-pillar-name">' + esc(PILLAR_LABEL[r.k] || r.k) + '</span> ' +
          '<span class="tit-pillar-n">' + nfmt(r.n) + '</span></span>' +
          '<span class="tit-bar"><span style="width:' + pct + '%"></span></span></button>';
      }).join('') : '<p class="tit-rank-empty">Nothing in this view.</p>';
    }
    paintRank(document.getElementById('chart-place'), data.by_country || [],
      countryLabelHtml, false, true);
    paintRank(document.getElementById('chart-direction'), data.by_direction || [], function (k) {
      return DIRECTION_LABEL[k] || k;
    }, true);
    // How solid the evidence is, in the vocabulary's own order rather than by
    // size. /aggregate returns it biggest-first like every other group, and a
    // ladder whose rungs reorder themselves under a filter is a ladder nobody
    // can read twice. The server's first paint orders it the same way.
    paintRank(document.getElementById('chart-confidence'),
      confidenceOrder(data.by_confidence || []), function (k) {
        return CONFIDENCE_LABEL[k] || k;
      });
    // By count, and deliberately not the same numbers as the money card of
    // nearly the same name: that one can only see rows carrying a dollar
    // figure.
    paintRank(document.getElementById('chart-industry'), data.by_industry || [], function (k) {
      return INDUSTRY_LABEL[k] || k;
    });

    // The money cards move with the filters like everything else, coverage
    // sentence included: the sentence describes the filtered set, so it has to
    // be recomputed whenever the set changes.
    var money = data.money || null;
    paintMoney(document.getElementById('chart-money-country'),
      money && money.by_country, countryLabelHtml, money, 'country', true);
    paintMoney(document.getElementById('chart-money-city'),
      money && money.by_city, function (k) { return k; }, money, 'city');
    paintMoney(document.getElementById('chart-money-industry'),
      money && money.by_industry, function (k) { return INDUSTRY_LABEL[k] || k; },
      money, 'industry');

    // What the detail control is setting aside, restated for the filtered set.
    // The counts are computed WITHOUT the detail filter applied (see
    // /aggregate), so switching to notable does not report zero routine
    // filings at exactly the moment the number matters.
    var note = document.getElementById('tit-detail-note');
    if (note && data.materiality) {
      note.textContent = detailNote(
        inputs.detail ? inputs.detail.value : 'notable',
        data.materiality.notable, data.materiality.routine);
    }

    // What the stated-headcount toggle would leave, so the reader sees what it
    // does before using it.
    // The number is what you WOULD see if the box were ticked, under the
    // filters in force, and it sits inside the label so the relationship is
    // stated rather than inferred. When the server cannot give us one, show
    // NOTHING: an ambiguous number is worse than no number.
    var statedN = document.getElementById('tit-stated-n');
    if (statedN) {
      statedN.textContent = (data.stated_headcount == null)
        ? '' : '(' + nfmt(data.stated_headcount) + ')';
    }

    // The one-collector caveat follows the filters: it names whichever country
    // is currently dominated, and hides itself when none is.
    var caveat = document.getElementById('tit-place-caveat');
    if (caveat) {
      var text = data.place_caveat || '';
      caveat.textContent = text;
      caveat.hidden = (text === '');
    }

    // The date range the page actually covers, restated for the filtered set.
    // Both bounds come from one query on the server, so the range and its own
    // label cannot contradict each other the way they did.
    var spanEl = document.getElementById('tit-span');
    if (spanEl && data.span) spanEl.textContent = spanNote(data.span.lo, data.span.hi);

    // Re-rendering wiped the pressed state off every row; put it back.
    syncChartStates();
  }

  // Mirrors tit_country_flag(). Derived from the ISO code, never a map: 'A' is
  // U+1F1E6, so a two-letter code is two code points at a fixed offset. A
  // hardcoded table is how "PR" once rendered as a bare code, and the list of
  // countries we hold grows every week.
  //
  // Refuses on exactly the same inputs the PHP does. If the two disagreed, a
  // country could show a flag beside "XX (unmapped)", which is worse than
  // either alone.
  var NO_FLAG = { XK: 1 };

  function countryFlag(code) {
    if (!/^[A-Z]{2}$/.test(code || '')) return '';
    if (NO_FLAG[code]) return '';
    if (!(TIT.countries && TIT.countries[code])) return '';
    return String.fromCodePoint(0x1F1E6 + code.charCodeAt(0) - 65,
                                0x1F1E6 + code.charCodeAt(1) - 65);
  }

  // Flag plus name, with the flag hidden from assistive technology and the name
  // ALWAYS present: a platform with no font for a flag draws two letters or a
  // blank box, and a reader must never be left with only that.
  function countryLabelHtml(code) {
    var flag = countryFlag(code);
    return (flag ? '<span class="tit-flag" aria-hidden="true">' + esc(flag) + '</span>' : '') +
      '<span class="tit-cname">' + esc(countryLabel(code)) + '</span>';
  }

  // Mirrors tit_country_name(): a code must never reach the page as a code.
  // The map comes from the server and now covers the whole of ISO 3166-1, so
  // the fallback should be unreachable; if it is reached it says so in words
  // and leaves a console trace for us, rather than printing two bare letters
  // into a list of country names and waiting for a reader to find it.
  // Mirrors tit_span_note(). Both bounds always carry their year: printing the
  // low bound without one is exactly what made the live page say "3,318 days,
  // 28 Jun to 28 Jul 2026", nine years of days against thirty days of dates.
  function niceDate(d) {
    var p = (d || '').slice(0, 10).split('-');
    if (p.length !== 3) return '';
    return String(+p[2]) + ' ' + (MONTHS[+p[1] - 1] || '') + ' ' + p[0];
  }

  function spanNote(lo, hi) {
    var a = niceDate(lo), b = niceDate(hi);
    if (!a || !b) return '';
    return a === b ? 'Covering ' + b : 'Covering ' + a + ' to ' + b;
  }

  // Mirrors tit_state_names(). `tit-f-state` rendered 51 bare postal codes as
  // its option labels while the country control beside it spelled every value
  // out, so the one filter on the page that still asked a reader to know a
  // codebook was the American one. Unlike countryLabel() an unknown code falls
  // through silently to itself: the map covers all 50 states, DC and the five
  // inhabited territories, but `state` is populated from whatever the pipeline
  // stored, and a Canadian province arriving there should read as itself rather
  // than as "(unmapped)".
  function stateLabel(k) {
    if (!k) return '';
    return (TIT.states && TIT.states[k]) || k;
  }

  function countryLabel(k) {
    if (!k) return '';
    var name = TIT.countries && TIT.countries[k];
    if (name) return name;
    if (window.console && console.warn) {
      console.warn('[talent-intelligence-tracker] unmapped country code:', k);
    }
    return k + ' (unmapped)';
  }

  // Mirrors tit_detail_note(). Both counts, always, plus what routine means:
  // that sentence is the reason the default is allowed to hold rows back at
  // all. A reader can see exactly how many and change it in one click.
  //
  // COUNT FIRST NOW, definition trailing. The owner could not parse this note
  // where it sat, and the cause was that the reader met a 17-word definition
  // before any number. The three figures are unchanged and still all printed,
  // so hidden plus shown still visibly equals total. Keep this wording IDENTICAL
  // to tit_detail_note() in shortcodes.php: the server prints one of these
  // sentences on the first paint and this function reprints it on every filter
  // change, so a divergence shows up as the sentence rewriting itself.
  var ROUTINE_MEANS = ' A routine filing records only an officer or director' +
    ' change, with no headcount, no money and no location.';

  function detailNote(mode, notable, routine) {
    notable = Number(notable) || 0;
    routine = Number(routine) || 0;
    var total = notable + routine;
    if (!routine) {
      return 'None of the ' + nfmt(total) +
        (total === 1 ? ' update here is a routine filing.'
                     : ' updates here are routine filings.') + ROUTINE_MEANS;
    }
    if (mode === 'all') {
      return 'You are seeing all ' + nfmt(total) + ' updates, including the ' +
        nfmt(routine) + ' routine ones.' + ROUTINE_MEANS;
    }
    return 'You are seeing ' + nfmt(notable) + ' of ' + nfmt(total) +
      ' updates. ' + nfmt(routine) + ' routine filings are hidden.' + ROUTINE_MEANS;
  }

  // Mirrors tit_money_chart() in shortcodes.php: same classes, same
  // data attributes, same title-attribute exact figure. The CSV download and
  // the click-to-filter wiring both read this markup, so it cannot drift.
  function paintMoney(chart, rows, label, money, dim, html) {
    if (!chart) return;
    rows = rows || [];
    var wrap = chart.querySelector('.tit-rank');
    if (wrap) {
      if (!rows.length) {
        // The empty state explains itself; see moneyEmptyNote().
        wrap.innerHTML = '<p class="tit-rank-empty">' +
          esc(moneyEmptyNote(money, dim)) + '</p>';
      } else {
        var max = Math.max.apply(null, rows.map(function (r) { return +r.v; })) || 1;
        wrap.innerHTML = rows.map(function (r) {
          var pct = Math.max(4, Math.round(100 * r.v / max));
          return '<button type="button" class="tit-rank-row" data-k="' + esc(r.k) + '"' +
            ' data-v="' + esc(Math.round(Number(r.v) || 0)) + '" aria-pressed="false">' +
            '<span class="tit-rank-name">' + (html ? label(r.k) : esc(label(r.k))) + '</span> ' +
            '<span class="tit-rank-track"><span class="tit-rank-fill" style="width:' + pct + '%"></span></span> ' +
            '<span class="tit-rank-n" title="' + esc(moneyFull(r.v)) + '">' +
            esc(moneyShort(r.v)) + '</span></button>';
        }).join('');
      }
    }
    var note = chart.querySelector('.tit-money-note');
    if (note) note.textContent = coverageNote(money, dim);
  }

  // Mirrors tit_fresh_stats_html() in shortcodes.php: the freshness panel's
  // four figures, updates / employers / dollars raised / verified updates. The
  // dollar figure keeps its link-plus-title honesty so the sum never travels
  // without its caveat.
  //
  // `ytd` is the same aggregate under the same filters plus since=Jan-1
  // (include=fresh), and when it is present each stat leads with this year's
  // figure and keeps the whole record small beneath it, exactly as the server
  // renders the plain page. It is absent whenever the reader has set a date
  // window of their own, because "all time" under a date filter would be a
  // false label; then the single filtered figure returns.
  var HEADLINE_YEAR = String((TIT && TIT.headlineYear) || new Date().getFullYear());
  function freshStatsHtml(data, total, ytd) {
    var year = HEADLINE_YEAR;
    var all = function (text) {
      return '<span class="tit-fstat-all">' + text + ' all time</span>';
    };
    var h;
    if (ytd) {
      h = '<span class="tit-fstat"><b>' + nfmt(ytd.total) + '</b><span>' +
        (+ytd.total === 1 ? 'update' : 'updates') + ' in ' + year + '</span>' +
        all(nfmt(total)) + '</span>' +
        '<span class="tit-fstat"><b>' + nfmt(ytd.companies) + '</b><span>' +
        (+ytd.companies === 1 ? 'employer' : 'employers') + ' in ' + year + '</span>' +
        all(nfmt(data.companies)) + '</span>';
    } else {
      h = '<span class="tit-fstat"><b>' + nfmt(total) + '</b><span>' +
        (+total === 1 ? 'update' : 'updates') + '</span></span>' +
        '<span class="tit-fstat"><b>' + nfmt(data.companies) + '</b><span>' +
        (+data.companies === 1 ? 'employer' : 'employers') + '</span></span>';
    }
    var mt = data.money && data.money.total;
    if (mt > 0 && moneyShown()) {
      // Same rule as the server: the dollar pair only pairs when this year
      // actually holds a stated sum, so a thin January never prints $0 over a
      // real all-time figure.
      var yt = ytd && ytd.money && ytd.money.total > 0 ? ytd.money.total : 0;
      var title = yt > 0
        ? moneyFull(yt) + ' in ' + year + '; ' + moneyFull(mt) + ' all time. ' +
          coverageFull(data.money)
        : moneyFull(mt) + '. ' + coverageFull(data.money);
      h += '<span class="tit-fstat tit-fstat-money"><a class="tit-fine-money" ' +
        'href="#chart-money-country" title="' + esc(title) + '"><b>' +
        esc(moneyShort(yt > 0 ? yt : mt)) + '</b><span>' +
        (yt > 0 ? 'raised in ' + year : 'raised') + '</span></a>' +
        (yt > 0 ? all(esc(moneyShort(mt))) : '') + '</span>';
    }
    if (ytd) {
      return h + '<span class="tit-fstat"><b>' + nfmt(ytd.verified) +
        '</b><span>verified updates in ' + year + '</span>' +
        all(nfmt(data.verified)) + '</span>';
    }
    return h + '<span class="tit-fstat"><b>' + nfmt(data.verified) +
      '</b><span>verified updates</span></span>';
  }

  function matrixHtml(m) {
    var h = '<div class="tit-matrix-scroll"><table class="tit-matrix" data-own-totals><thead><tr>' +
      '<th scope="col"><span class="tit-sr">Measure</span></th>';
    m.periods.forEach(function (p, i) {
      // The week names its own dates, mirroring tit_glance_matrix_html(): the
      // string is server-derived (m.week_range) so both paints agree.
      h += '<th scope="col">' + esc(p) +
        (i === 0 && m.week_range
          ? '<span class="tit-th-range">' + esc(m.week_range) + '</span>' : '') +
        '</th>';
    });
    h += '</tr></thead><tbody>';
    m.rows.forEach(function (r) {
      if (r.kind === 'money' && !moneyShown()) return;
      var money = r.kind === 'money';
      // Row max, so the heat tint is scaled inside the row, matching the PHP.
      var rowMax = 0;
      r.cells.forEach(function (n) { rowMax = Math.max(rowMax, +n || 0); });
      var cls = 'tit-matrix-row' + (r.key === 'total' ? ' tit-matrix-total' : '') +
        (money ? ' tit-matrix-money' : '');
      h += '<tr class="' + cls + '" data-signal="' + esc(r.key) + '">' +
        '<th scope="row">' + esc(r.label) +
        (money ? '<span class="tit-matrix-unit">sum of dollars</span>' : '') + '</th>';
      r.cells.forEach(function (n, i) {
        n = +n || 0;
        var intensity = (rowMax > 0 && n > 0)
          ? Math.max(0.14, Math.round(Math.sqrt(n / rowMax) * 1000) / 1000) : 0;
        var text = money ? moneyShort(n) : nfmt(n);
        var full = money ? moneyFull(n) : nfmt(n);
        // WCAG 2.5.3 Label in Name: visible "<period> <figure>" stays inside the name.
        var spoken = money
          ? r.label + ', ' + m.periods[i] + ' ' + text + ', ' + full + ' in US dollars'
          : r.label + ', ' + m.periods[i] + ' ' + text;
        h += '<td><button type="button" class="tit-cell' + (n === 0 ? ' tit-cell-zero' : '') +
          (money ? ' tit-cell-money' : '') +
          '" style="--i:' + intensity + '" data-filter="' + esc(r.filter) +
          '" data-since="' + esc(m.starts[i]) + '"' +
          (money ? ' title="' + esc(full) + '"' : '') +
          ' aria-pressed="false" aria-label="' + esc(spoken) + '">' +
          // Mirrors the .tit-cell-p span in tit_glance_matrix_html(). Below
          // 860px the table is laid out as one card per row, which drops the
          // implicit table roles and with them the column header; this is the
          // real text that replaces it. Hidden by CSS on desktop.
          '<span class="tit-cell-p">' + esc(m.periods[i]) + '</span> ' +
          esc(text) + '</button></td>';
      });
      h += '</tr>';
    });
    // ONE FOOTNOTE LINE, IDENTICAL to the server's (tit_glance_matrix_html):
    // what a cell counts and that it filters, that rows overlap, and the USD
    // pointer to the caveat's one home (#tit-usd-note).
    h += '</tbody></table></div>' +
      '<p class="tit-board-note">Each cell counts updates dated inside its ' +
      'window; tap a number to filter the page. Rows overlap, so columns do ' +
      'not add up' + (moneyShown()
        ? ', and Total Raised sums <a href="#tit-usd-note">USD-stated dollars only</a>.'
        : '.') + '</p>';
    return h;
  }

  // The three regions this one call paints. They are separate because they are
  // three places a reader looks, and all three are stale until it answers.
  var AGG_REGIONS = [
    ['tit-fresh-stats', 'Loading the totals'],
    ['tit-zone-insight', 'Loading the charts'],
    ['tit-glance', 'Loading the at a glance board']
  ];
  var lastAggParams = null;

  function refreshAggregate(params) {
    lastAggParams = params;
    var retry = function () { refreshAggregate(lastAggParams); };
    // The charts and the board are COMPANIONS of the tiles, handed to busyTrack
    // rather than begun and ended here. Driving them from this call's then/catch
    // was the bug: a fetch that neither resolves nor rejects reaches neither,
    // so the tiles would report the timeout honestly while the other two spun
    // underneath them forever. One deadline now moves all three.
    // The supersede-abort that used to live in `pendingAgg` lives in busyBegin,
    // so a filter change still cancels the request it replaces, and the
    // rejection that abort produces arrives holding a retired token.
    busyTrack(AGG_REGIONS[0][0], AGG_REGIONS[0][1], function (signal) {
      var opts = signal ? { signal: signal } : {};
      var main = titFetch(TIT.api + 'aggregate?' + params.toString(), opts)
        .then(function (r) {
          // A non-ok response used to resolve to null and reach the same quiet
          // path as success. It is a failure, so it throws and is shown as one.
          if (!r.ok) throw new Error('HTTP ' + r.status);
          return r.json();
        });
      // The current-year slice for the freshness pairing: same filters, since
      // clamped to Jan 1, and include=fresh so the endpoint skips everything
      // the panel does not print. Only fetched when the view has no date
      // window of its own; a date-filtered view paints single figures. If this
      // half fails the main paint still lands, just unpaired, which beats
      // blanking a panel over a companion figure, so it keeps swallowing its
      // own error and is deliberately NOT part of the failed state.
      var ytdReq = null;
      if (!params.get('since') && !params.get('until')) {
        var yp = new URLSearchParams(params.toString());
        yp.set('since', HEADLINE_YEAR + '-01-01');
        if (+HEADLINE_YEAR < new Date().getFullYear()) yp.set('until', HEADLINE_YEAR + '-12-31');
        yp.set('include', 'fresh');
        yp.delete('per_page');
        ytdReq = titFetch(TIT.api + 'aggregate?' + yp.toString(), opts)
          .then(function (r) { return r.ok ? r.json() : null; })
          .catch(function () { return null; });
      }
      // Resolves only once the data that paints all three regions is in hand,
      // so the indicators come down with the new numbers and not before them.
      return Promise.all([main, ytdReq]);
    }, retry, AGG_REGIONS.slice(1)).then(function (both) {
      if (both[0]) paintAggregate(both[0], both[1]);
    }, function () {
      // Every region's state, including an abort that was really the deadline,
      // was already settled by busyTrack. Nothing is left to decide here.
    });
  }

  var lastQuery = '';

  // The querystring people see and share, which is not the one the API gets:
  // per_page is paging, and sort/country_basis at their defaults say nothing.
  // A link should carry the choices someone actually made.
  function shareQuery(params) {
    var out = new URLSearchParams();
    params.forEach(function (value, key) {
      if (key === 'per_page') return;
      if (NEUTRAL[key] === value) return;
      out.set(key, value);
    });
    return out.toString();
  }

  // Restore a shared link. Anything the page does not recognise is left alone
  // rather than guessed at, and the region strip is matched by its code list so
  // a link to "Europe" comes back as the Europe tab and not a bare country
  // filter that looks nothing like what was sent.
  function applyUrlState() {
    var q = new URLSearchParams(location.search);
    if (!q.toString()) return;

    var country = q.get('country') || '';
    var tab = quickFind(tabs, function (t) { return (t.dataset.codes || '') === country; });
    if (country && tab) {
      setRegion(country);
      q.delete('country');
    }

    if (q.get('stated_headcount') === '1') setStated(true);

    // Saved views are matched by their PARAMETERS, never by a token, because a
    // shared link carries the expanded querystring: "Biggest Raises" arrives as
    // funding=1&sort=raised. A view whose every parameter is present in the
    // link is the view that was sent, and its parameters are then removed so
    // the same narrowing does not also appear as a second chip.
    var qv = quickFind(quickButtons, function (b) {
      var spec = b.dataset.qv || '';
      if (!spec) return false;
      return spec.split('&').every(function (pair) {
        var kv = pair.split('=');
        return q.get(kv[0]) === decodeURIComponent(kv[1] || '');
      });
    });
    if (qv) {
      setQuickView(qv.dataset.qv);
      qv.dataset.qv.split('&').forEach(function (pair) { q.delete(pair.split('=')[0]); });
    } else if (q.get('funding') === '1') {
      // funding=1 is the one shareable param with no input of its own, and no
      // button of its own either since the quick views were cut back. It is
      // still applied by the matrix's funding and money cells, so a link
      // carrying it must come back as a funding view rather than as the
      // unfiltered page. Without this a deep link quietly drops the very thing
      // it was sent to show.
      setQuickView('funding=1');
      q.delete('funding');
    }

    Object.keys(inputs).forEach(function (key) {
      var el = inputs[key];
      if (!el || !q.has(key)) return;
      var value = q.get(key);
      if (MULTI[key]) {
        // Facet-driven options may not have arrived yet, same race the single
        // selects have: add what the link asked for rather than dropping it.
        var wanted = value.split(',').filter(Boolean);
        wanted.forEach(function (v) { ensureOption(el, v, facetLabel(key, v)); });
        setMulti(el, wanted);
        return;
      }
      if (el.tagName === 'SELECT') {
        var ok = Array.prototype.some.call(el.options, function (o) { return o.value === value; });
        if (!ok) {
          // Countries, states, cities and funding stages come from /facets,
          // which is still in flight at this point: this runs on the first
          // paint, and that fetch has not answered yet. Dropping the value
          // because its option does not exist YET made every shared link to a
          // single country come back as the whole world. The closed
          // vocabularies (kind, direction, team, industry, evidence, amount
          // band) are all server-rendered, so a value missing from one of
          // those really is a value we do not have, and is still ignored
          // rather than guessed at.
          // A sort a column header chose has no server-rendered option
          // either, so a link carrying one would come back sorted the default
          // way while the select claimed otherwise.
          if (key === 'sort' && SORT_OPTION_LABEL[value]) {
            ensureOption(el, value, SORT_OPTION_LABEL[value]);
          } else if (FACET_SELECT[key]) {
            ensureOption(el, value, facetLabel(key, value));
          } else {
            return;
          }
        }
      }
      el.value = value;
    });
  }

  // Selects whose options are fetched rather than rendered by the server.
  var FACET_SELECT = {
    country: 1, state: 1, city: 1, funding_stage: 1,
    employer_type: 1, work_mode: 1, deal_type: 1, money_basis: 1, site_event: 1
  };

  // --- Filters that take several values at once -----------------------------
  // A recruiter wants "Technology or Healthcare", not one at a time. These are
  // native <select multiple>: keyboard reachable without a line of our own
  // code, scrollable in place, and every choice becomes its own removable chip.
  // Kept single where several genuinely make no sense: Evidence is a floor, and
  // the Amount Raised bands already nest.
  var MULTI = {
    'function': 1, industry: 1, employer_type: 1,
    funding_stage: 1, work_mode: 1, deal_type: 1, money_basis: 1, site_event: 1
  };

  function multiValues(el) {
    if (!el) return [];
    return Array.prototype.filter.call(el.options, function (o) {
      return o.selected && o.value;
    }).map(function (o) { return o.value; });
  }

  function setMulti(el, values) {
    if (!el) return;
    Array.prototype.forEach.call(el.options, function (o) {
      o.selected = values.indexOf(o.value) >= 0;
    });
  }

  // --- Checkboxes over the multi selects ------------------------------------
  //
  // WHY CHECKBOXES AND NOT PILLS, AND NOT A NATIVE LIST BOX.
  //
  // This control has now been three things. It shipped as a native
  // <select multiple size="5">: keyboard reachable for free, but a five-row
  // scroll window that hides fifteen of Industry's twenty options behind a
  // scrollbar with no affordance saying so, and one that needs ctrl-click to
  // add a second value -- an interaction most readers do not know exists.
  // It then became a row of toggle pills, which solved the discoverability
  // and lost the thing that made the list box worth keeping: a pill row is
  // not a list, so seven of them wrapping into a panel read as one
  // undifferentiated wall of options with no boundary between groups. That is
  // the exact complaint this rewrite answers.
  //
  // So: a real checkbox per option, one per line, inside a box with a capped
  // height that SCROLLS. A checkbox is the only control in HTML that says
  // "several of these, independently" without being taught, it is hit-target
  // sized on a phone, it announces its own state to a screen reader with no
  // aria of ours, and a capped scrolling box gives the group a visible edge so
  // one group cannot run into the next.
  //
  // The <select multiple> IS STILL THE STATE and nothing about that moved.
  // The querystring, the chips bar, resets, the matrix cells, click-to-filter,
  // the exports and the facet refills all read and write the select exactly as
  // before; this function re-renders from it after every change. The select is
  // presentation-hidden rather than removed, which is also what keeps a
  // JavaScript-off visitor with a native control (see the <noscript> rule in
  // dashboard.css).
  function pillify(el) {
    if (!el || !el.multiple) return;
    var host = el.closest('label') || el.parentElement;
    if (!host) return;
    host = asDropdown(host, el.getAttribute('aria-describedby'));
    // Before the early return below, not after it: the option set is unchanged
    // on most repaints and that is exactly when a value was just ticked.
    dropCount(host, multiValues(el).length);
    var group = host.querySelector('.tit-optbox');
    if (!group) {
      group = document.createElement('div');
      group.className = 'tit-optbox';
      group.setAttribute('role', 'group');
      // The select carries the group's accessible name (the visible
      // .tit-field-l beside it), so hand the same name to the box that has
      // replaced it rather than leaving a bare scroll container.
      if (el.id) group.setAttribute('data-for', el.id);
      (host.querySelector('.tit-dd-panel') || host).appendChild(group);
      el.classList.add('tit-select-hidden');
      el.tabIndex = -1;
      el.setAttribute('aria-hidden', 'true');
      // `change`, not `click`: a checkbox toggled with the spacebar fires
      // change and not click in every engine, and a keyboard user is exactly
      // who the native control was protecting.
      group.addEventListener('change', function (e) {
        var box = e.target;
        if (!box || box.type !== 'checkbox') return;
        var opt = quickFind(Array.prototype.slice.call(el.options), function (o) {
          return o.value === box.value;
        });
        if (!opt) return;
        opt.selected = box.checked;
        el.dispatchEvent(new Event('change', { bubbles: false }));
        // Re-render from the select, so the boxes can never disagree with the
        // state they drive.
        pillify(el);
      });
    }
    /*
      Re-rendering the whole box would throw away focus mid-keyboard-run, so
      when the option set has not changed only the checked flags are updated.
      The option set DOES change on a facet refill, which is the case the
      rebuild is for.
    */
    var values = Array.prototype.filter.call(el.options, function (o) { return o.value; });
    var existing = group.querySelectorAll('input[type=checkbox]');
    if (existing.length === values.length) {
      var same = true;
      for (var i = 0; i < values.length; i++) {
        if (existing[i].value !== values[i].value) { same = false; break; }
      }
      if (same) {
        for (var j = 0; j < values.length; j++) {
          existing[j].checked = values[j].selected;
          var row = existing[j].closest('.tit-optrow');
          if (row) row.classList.toggle('is-on', values[j].selected);
        }
        return;
      }
    }
    group.innerHTML = values.map(function (o) {
      return '<label class="tit-optrow' + (o.selected ? ' is-on' : '') + '">' +
        '<input type="checkbox" value="' + esc(o.value) + '"' +
        (o.selected ? ' checked' : '') + '>' +
        '<span class="tit-optrow-t">' + esc(o.textContent) + '</span></label>';
    }).join('');
  }

  /* --- CHECKBOX DROPDOWNS ----------------------------------------------------
     WHY THE CHECKBOXES MOVED BEHIND A BUTTON.

     They did not stop being checkboxes. Everything written above pillify() about
     why a checkbox beats a native list box and beats a pill row still holds, and
     the checkboxes it renders are the same checkboxes. What changed is that all
     seven groups no longer have to be on screen AT ONCE.

     That was the whole cost of the sidebar. Seven capped scrolling boxes stacked
     in a column is 262px of width the table cannot have, and the owner read the
     result on the live page: the What Happened column, which carries a headline
     and a read-through, wrapped to one word per line. A group that is a button
     until you want it costs one line of a wrapped bar.

     THE NATIVE SELECT IS STILL THE STATE, and this layer adds no new state
     channel of any kind. The querystring, the chips bar, resets, the matrix
     cells, click-to-filter, the exports and the facet refills all read and write
     the select exactly as before, and pillify() re-renders from it. Everything
     here is built at RUNTIME, so a reader whose script never ran gets the bar
     with plain native controls in it and nothing missing.

     Three things the sibling tracker's version of this control does not do, each
     one a real defect rather than a preference: Escape does not close it and
     focus is never returned to the trigger; the trigger has no :focus-visible
     ring; and the panel is absolutely positioned at left:0 with no flip, so the
     rightmost control on a row pushes a scrollbar onto the body. All three are
     handled below. Its trigger also claims aria-haspopup="listbox" over a panel
     that contains no listbox roles at all; ours does not claim one, because what
     is in there is a group of checkboxes and that is what it says.
  */
  var openDrop = null;

  function closeDrop(returnFocus) {
    if (!openDrop) return;
    var was = openDrop;
    openDrop = null;
    was.panel.hidden = true;
    was.panel.classList.remove('is-flipped');
    was.panel.classList.remove('is-up');
    was.panel.style.maxHeight = '';
    was.btn.setAttribute('aria-expanded', 'false');
    if (returnFocus) was.btn.focus();
  }

  function openDrop_(rec) {
    closeDrop(false);
    rec.panel.hidden = false;
    rec.btn.setAttribute('aria-expanded', 'true');
    openDrop = rec;
    /* Flip only when it would actually run off, and measure rather than guess:
       the trigger's position depends on how the bar happened to wrap, which no
       breakpoint can know. `clientWidth` excludes the scrollbar, which is the
       measurement that decides whether the body gets a SECOND one. */
    var room = document.documentElement.clientWidth;
    if (rec.panel.getBoundingClientRect().right > room - 8) {
      rec.panel.classList.add('is-flipped');
    }
    /* THE SAME MEASUREMENT, VERTICALLY, and for the same reason.
       Team Or Function opened 590px tall and Industry 624px on an 812px
       phone: tapped from the middle of the screen both ran off the bottom,
       and the options past the fold were unreachable because the page behind
       had already scrolled to the trigger. A viewport-unit cap in CSS cannot
       fix that on its own -- it does not know where the trigger is -- so the
       room is measured here, once at open, exactly as `is-flipped` is. */
    rec.panel.style.maxHeight = '';
    var vh = document.documentElement.clientHeight;
    var br = rec.btn.getBoundingClientRect();
    var below = vh - br.bottom - 12;
    var above = br.top - 12;
    if (above > below) {
      rec.panel.classList.add('is-up');
      rec.panel.style.maxHeight = Math.max(140, above) + 'px';
    } else {
      rec.panel.style.maxHeight = Math.max(140, below) + 'px';
    }
  }

  /* Turn a filter cell into a trigger plus a panel, once. Idempotent: pillify()
     runs on every repaint and must find the dropdown it built last time. */
  function asDropdown(field, describedBy) {
    if (!field) return field;
    if (field.classList.contains('tit-dd')) return field;

    /* A <label> forwards a click on itself to its own control, so a <button>
       inside one activates the hidden select as well as the trigger. The
       wrapper therefore stops being a label the moment it contains a button.
       The select it labelled is display:none, tabindex -1 and aria-hidden by
       then, so it is out of the accessibility tree and has no name to lose. */
    if (field.tagName === 'LABEL') {
      var div = document.createElement('div');
      /* EVERY attribute, not a chosen few. Copying only class and id lost
         `hidden`, and `hidden` is what keeps a facet control whose column is
         still empty off the page: five always-empty controls -- Employer Type,
         Work Setup, Funding Stage, Deal Type, Site Change -- appeared on the
         bar offering nothing, which is the exact failure the hidden attribute
         was added to prevent. `for` is dropped because it means nothing on a
         div and would be a dangling reference. */
      for (var a = 0; a < field.attributes.length; a++) {
        var at = field.attributes[a];
        if (at.name !== 'for') div.setAttribute(at.name, at.value);
      }
      while (field.firstChild) div.appendChild(field.firstChild);
      field.parentNode.replaceChild(div, field);
      field = div;
    }
    field.classList.add('tit-dd');

    var lab = field.querySelector('.tit-field-l');
    var name = lab ? lab.textContent.trim() : 'Filter';
    /* The visible label is now the button's own text. Kept in the DOM rather
       than deleted because the date range names its group through it with
       aria-labelledby, and an aria reference resolves to a hidden element. */
    if (lab) lab.hidden = true;

    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'tit-dd-btn';
    // Set at construction, not on first interaction: a trigger that reports no
    // expanded state until somebody has already used it is telling a screen
    // reader nothing at exactly the moment it matters.
    btn.setAttribute('aria-expanded', 'false');
    if (describedBy) btn.setAttribute('aria-describedby', describedBy);
    btn.innerHTML = '<span class="tit-dd-btn-t"></span>' +
      '<span class="tit-dd-n" hidden></span>' +
      '<span class="tit-dd-caret" aria-hidden="true"></span>';
    btn.querySelector('.tit-dd-btn-t').textContent = name;

    var panel = document.createElement('div');
    panel.className = 'tit-dd-panel';
    panel.hidden = true;
    if (field.id) {
      panel.id = field.id + '-panel';
      btn.setAttribute('aria-controls', panel.id);
    }

    field.appendChild(btn);
    field.appendChild(panel);

    var rec = { field: field, btn: btn, panel: panel };

    btn.addEventListener('click', function (e) {
      e.preventDefault();
      e.stopPropagation();
      if (openDrop === rec) closeDrop(false);
      else openDrop_(rec);
    });
    // Ticking a checkbox must not close the panel it is in; one at a time is
    // enforced by openDrop_ rather than by an overlay.
    panel.addEventListener('click', function (e) { e.stopPropagation(); });
    // Tabbing out of the panel closes it. Only when there IS a new focus
    // target: a click on the panel's own padding reports relatedTarget null,
    // and closing on that would shut the panel under the reader's finger.
    field.addEventListener('focusout', function (e) {
      if (openDrop !== rec) return;
      if (e.relatedTarget && !field.contains(e.relatedTarget)) closeDrop(false);
    });
    return field;
  }

  document.addEventListener('click', function () { closeDrop(false); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && openDrop) {
      e.stopPropagation();
      closeDrop(true);
    }
  });
  /* A resize closes whatever is open, and this is not tidiness.
     `is-flipped` is decided ONCE, from where the trigger stood when it opened,
     because deciding it continuously would mean measuring on every scroll of a
     sticky bar. So a panel that survives a resize keeps a decision made about a
     viewport that no longer exists: measured here, a panel opened at 390px and
     then widened to 1280px sat at left:0 of a trigger that had wrapped to the
     right-hand end, ran 59px past the edge and put a horizontal scrollbar on
     the BODY -- the one thing this page is not allowed to do. Closing is also
     the honest response to the reader's viewport changing under them.
     Orientation change fires `resize` in every engine we care about. */
  window.addEventListener('resize', function () { closeDrop(false); });

  /* The count is printed, and the trigger also changes fill and weight. Never
     colour alone, and never the fill alone either: "3" answers "how many" where
     a tinted button only answers "some". */
  function dropCount(field, n) {
    if (!field) return;
    var btn = field.querySelector('.tit-dd-btn');
    var badge = field.querySelector('.tit-dd-n');
    if (!btn || !badge) return;
    badge.textContent = String(n);
    badge.hidden = n === 0;
    btn.classList.toggle('is-on', n > 0);
  }

  /* The one dropdown whose panel is not a checkbox group.

     Two date inputs are about 260px side by side, and on a bar they would say
     "no dates chosen" in that space on almost every page view. Behind a trigger
     they cost one slot and still open to the same two labelled inputs, which is
     the sibling tracker's From/To pattern unchanged. The count is a count of
     BOUNDS set, so a reader who set only a start sees 1 and knows why the page
     narrowed. */
  var dateField = document.getElementById('tit-field-daterange');

  function syncDateDrop() {
    if (!dateField) return;
    asDropdown(dateField);
    var panel = dateField.querySelector('.tit-dd-panel');
    var range = dateField.querySelector('.tit-daterange');
    var period = dateField.querySelector('.tit-period');
    // The inputs are server-rendered inside the cell, so unlike the checkbox
    // groups they are moved rather than built. The Year/Quarter/Month
    // shorthand rides into the same panel, ABOVE the two boxes it writes, so
    // picking a year visibly fills From and To right underneath it and the
    // bar still spends one slot on dates.
    if (panel && period && period.parentNode !== panel) panel.appendChild(period);
    if (panel && range && range.parentNode !== panel) panel.appendChild(range);
    var n = 0;
    if (inputs.since && inputs.since.value) n++;
    if (inputs.until && inputs.until.value) n++;
    dropCount(dateField, n);
  }

  /* Location is a dropdown too, and it is the one where the trade is worth
     stating. Its current value stops being readable ON the bar, which is a real
     loss for the most-used filter here. It buys two things: the qualifier that
     changes what the select MEANS travels with it instead of sitting on the bar
     as a 200px sentence next to an unrelated control, and the bar drops from
     three wrapped rows to two -- 193px of frozen chrome to 150px. The chips bar
     directly under it already names the chosen place in words and offers the
     way out of it, so the value is still on screen, once, where every other
     applied filter is also named. */
  var placeField = document.querySelector('.tit-primary-where');

  function syncPlaceDrop() {
    if (!placeField) return;
    asDropdown(placeField);
    var panel = placeField.querySelector('.tit-dd-panel');
    if (!panel) return;
    ['.tit-where-label', '.tit-basis-check'].forEach(function (sel) {
      var el = placeField.querySelector(sel);
      if (el && el.parentNode !== panel) panel.appendChild(el);
    });
    var n = 0;
    if (placeSel && placeSel.value) n++;
    // Counted, because it narrows the page on its own. A reader who ticked it
    // and chose no place would otherwise see an untouched-looking control.
    var basis = document.getElementById('tit-basis-chk');
    if (basis && basis.checked) n++;
    dropCount(placeField, n);
  }

  function syncAllPills() {
    Object.keys(MULTI).forEach(function (k) { if (inputs[k]) pillify(inputs[k]); });
    syncDateDrop();
    syncPlaceDrop();
  }

  function optionText(el, value) {
    if (!el) return value;
    var hit = quickFind(Array.prototype.slice.call(el.options), function (o) {
      return o.value === value;
    });
    return hit ? hit.textContent : value;
  }

  // A control whose column is still empty is HIDDEN rather than shown returning
  // nothing, and it appears by itself the day the pipeline fills that column.
  // Nothing hardcoded, so nothing to go stale.
  function fillFacetControl(key, values, labels) {
    var el = inputs[key];
    var field = document.getElementById('tit-field-' + key);
    if (!el) return;
    fill(el, values || [], false, labels);
    var has = Array.prototype.some.call(el.options, function (o) { return !!o.value; });
    if (field) field.hidden = !has;
    if (has) pillify(el);
  }

  // --- The two front controls ----------------------------------------------
  // The filter bar used to be twelve controls of equal weight, each labelled
  // with a database column. These two are the visible layer over five of the
  // old ones: they READ and WRITE the same hidden selects, so the querystring,
  // the chips bar, the exports and every click-to-filter chart keep working
  // against exactly the state they always did. Nothing about what a filter
  // means has changed; only what a person has to look at.

  var lookingSel = document.getElementById('tit-f-looking');
  var placeSel = document.getElementById('tit-f-place');

  // "I'm looking for" writes the pillar select, the direction select, or the
  // funding view, depending on which one its option names.
  function applyLooking(spec) {
    if (inputs.pillar) inputs.pillar.value = '';
    if (inputs.direction) inputs.direction.value = '';
    if (quickView === 'funding=1') setQuickView(null);
    if (!spec) return;
    var kv = spec.split('=');
    if (kv[0] === 'funding') { setQuickView('funding=1'); return; }
    if (inputs[kv[0]]) inputs[kv[0]].value = kv[1];
  }

  // And the reverse, so a chart click or a matrix cell leaves the control
  // showing what is actually filtering the page. A control that says "All
  // updates" while the page is filtered to leadership changes is worse than no
  // control at all.
  function syncLooking() {
    if (!lookingSel) return;
    var want = '';
    if (inputs.pillar && inputs.pillar.value) want = 'pillar=' + inputs.pillar.value;
    else if (inputs.direction && inputs.direction.value) want = 'direction=' + inputs.direction.value;
    else if (quickView === 'funding=1') want = 'funding=1';
    var has = Array.prototype.some.call(lookingSel.options, function (o) { return o.value === want; });
    // A combination the control cannot express (two of them at once, or a
    // direction it does not offer) shows as blank rather than as a lie.
    lookingSel.value = has ? want : '';
  }

  // One "Where", three underlying columns. Option values carry which one:
  // country:US, state:CA, city:London.
  function applyPlace(value) {
    if (inputs.country) inputs.country.value = '';
    if (inputs.state) inputs.state.value = '';
    if (inputs.city) inputs.city.value = '';
    if (!value) return;
    var at = value.indexOf(':');
    var key = value.slice(0, at);
    var val = value.slice(at + 1);
    if (!inputs[key]) return;
    ensureOption(inputs[key], val, val);
    inputs[key].value = val;
    // A region and a single country are two answers to one question, and
    // sending both would return nothing while looking like a broken filter.
    if (key === 'country') setRegion(null);
  }

  function syncPlace() {
    if (!placeSel) return;
    var want = '';
    // A region strip selection overrides the country parameter in refresh(),
    // so while a region is on, no single place is what is narrowing the page.
    // Showing "United States" in this box while a Region chip was doing the
    // work made the system's choice look like the reader's.
    if (!region) {
      if (inputs.country && inputs.country.value) want = 'country:' + inputs.country.value;
      else if (inputs.state && inputs.state.value) want = 'state:' + inputs.state.value;
      else if (inputs.city && inputs.city.value) want = 'city:' + inputs.city.value;
    }
    var has = Array.prototype.some.call(placeSel.options, function (o) { return o.value === want; });
    if (!has && want) {
      ensureOption(placeSel, want, placeLabel(want));
      has = true;
    }
    placeSel.value = has ? want : '';
  }

  function placeLabel(value) {
    var at = value.indexOf(':');
    var key = value.slice(0, at), val = value.slice(at + 1);
    return key === 'country' ? countryLabel(val) : val;
  }

  if (lookingSel) {
    lookingSel.addEventListener('change', function () {
      applyLooking(lookingSel.value);
      refresh();
    });
  }
  if (placeSel) {
    placeSel.addEventListener('change', function () {
      applyPlace(placeSel.value);
      refresh();
    });
  }

  // --- Only updates that state a headcount ----------------------------------
  // Its own state rather than a member of `inputs`, because a checkbox has no
  // meaningful .value and everything in that map is read as one.
  var statedBox = document.getElementById('tit-f-stated_headcount');
  var stated = false;

  function setStated(on) {
    stated = !!on;
    if (statedBox) statedBox.checked = stated;
  }

  if (statedBox) {
    statedBox.addEventListener('change', function () {
      setStated(statedBox.checked);
      refresh();
    });
  }

  // --- How places are decided ----------------------------------------------
  // A methodology choice, not a filter, so it stays attached to the Where
  // control rather than floating off as a twelfth dropdown.
  //
  // It is a CHECKBOX now, not a button that rewrote its own label. The button
  // named its destination ("Only use places a source named" when off, "Use head
  // office when no place is named" when on), which meant the words on screen
  // described the state you were NOT in, and the only thing saying which state
  // you were actually in was a three-line paragraph beside it. A checkbox says
  // one thing and shows whether it is on. The explanation moved to the (i) at
  // the top of the panel and reaches this control through aria-describedby.
  //
  // The state itself has not moved: the hidden country_basis select is still
  // what the querystring, the exports and every chart click read and write.
  var basisChk = document.getElementById('tit-basis-chk');

  function basisValue() {
    return (inputs.country_basis && inputs.country_basis.value) || 'any';
  }

  function syncBasis() {
    if (basisChk) basisChk.checked = basisValue() === 'location';
  }

  if (basisChk) {
    basisChk.addEventListener('change', function () {
      if (!inputs.country_basis) return;
      inputs.country_basis.value = basisChk.checked ? 'location' : 'any';
      refresh();
    });
  }

  // --- The filter panel -----------------------------------------------------
  // Nothing to do here any more, deliberately. It shipped as a <details> whose
  // summary read "More filters (1)"; the owner asked three times for that
  // wording to go, so it became a plain <div> that is always open. What was left
  // behind was a syncMore() setting .open on an element that has no .open, a
  // moreActive() nothing called, and a lookup for an id no markup carries. The
  // panel discloses nothing, and the chips bar above the table names what is
  // applied, which is what the summary was standing in for.

  // The CSV and JSON links under the table download exactly what is on screen:
  // the current filters ride along as query params, and the scope word says
  // which set the file will hold. Server-rendered hrefs point at the whole
  // dataset, so a reader without JavaScript still gets a working download.
  function updateExportLinks() {
    // One updater for every download and the feed, so no link can hand over a
    // different set than the page is showing. The admin-post bases already
    // carry ?action=, the REST feed base carries nothing, hence the joiner.
    ['tit-export-csv', 'tit-export-json', 'tit-export-hubspot',
     'tit-export-salesforce', 'tit-export-rss'].forEach(function (id) {
      var a = document.getElementById(id);
      if (!a) return;
      if (!a.getAttribute('data-base')) return;
      // Only the QUERY is rewritten. Scheme, host and path stay exactly as the
      // server painted them through esc_url(), so no DOM text is ever handed
      // back to the browser as a URL (CodeQL js/xss-through-dom). The base
      // query is remembered once, so repeated refreshes never stack filters.
      if (a.titBaseSearch === undefined) a.titBaseSearch = a.search;
      var baseSearch = a.titBaseSearch;
      a.search = lastQuery
        ? (baseSearch ? baseSearch + '&' : '?') + lastQuery : baseSearch;
      var scope = document.getElementById(id + '-scope');
      if (scope) scope.textContent = lastQuery ? ' · filtered' : ' · all';
    });
  }

  // COALESCED (todo#1881 item 4). Chips, tabs and selects call refresh()
  // directly, and each call fires two or three /aggregate and /query requests;
  // at three clicks a second that saturated the host into 500s. The first call
  // after a quiet spell runs at once (first paint and a single click are not
  // delayed); calls inside REFRESH_GAP_MS collapse into one trailing run with
  // the final filters. busyBegin already aborts the request a new one replaces.
  var REFRESH_GAP_MS = 350, REFRESH_MAX_WAIT_MS = 1500, refreshTimer = null, refreshLast = 0;
  function refresh() {
    var now = Date.now();
    // Fetch at once after a quiet spell. Inside a burst it is a trailing run,
    // with a 1.5 s max wait so held keys or steady typing still fetch; the
    // wait is long enough that a cancelled fetch costs little dead work.
    if (now - refreshLast >= (refreshTimer ? REFRESH_MAX_WAIT_MS : REFRESH_GAP_MS)) {
      if (refreshTimer) { clearTimeout(refreshTimer); refreshTimer = null; }
      refreshLast = now;
      refreshNow();
      return;
    }
    // Inside a burst the controls, chips and address bar still follow every
    // click at once (so a chip removed mid-burst is gone and cannot be clicked
    // back on); only the requests wait for the trailing run.
    refreshNow(true);
    // Retire what the burst's first click has in flight: busyBegin aborts it
    // and takes a new token, so a late answer cannot paint old filters under
    // the new chips, and the regions show loading until the trailing run.
    busyBegin('tit-rows', 'Loading the records');
    AGG_REGIONS.forEach(function (rg) { busyBegin(rg[0], rg[1]); });
    geoSeq++;
    if (refreshTimer) clearTimeout(refreshTimer);
    refreshTimer = setTimeout(function () {
      refreshTimer = null;
      refreshLast = Date.now();
      refreshNow();
    }, REFRESH_GAP_MS);
  }
  function refreshNow(stateOnly) {
    var params = new URLSearchParams();
    Object.keys(inputs).forEach(function (key) {
      if (!inputs[key]) return;
      if (MULTI[key]) {
        // Comma separated, and /query checks every value against its closed
        // vocabulary before it reaches SQL.
        var chosen = multiValues(inputs[key]);
        if (chosen.length) params.set(key, chosen.join(','));
        return;
      }
      var value = inputs[key].value.trim();
      // `detail` is the one control whose page default differs from the API's
      // own. The endpoint returns everything unless asked, deliberately: an
      // endpoint that quietly withheld two thirds of its rows would be a worse
      // lie than a cluttered page. So the page asks, every time, even at its
      // default value.
      if (value && (key === 'detail' || value !== NEUTRAL[key])) params.set(key, value);
    });
    // A region is a list of country codes, so it takes the same parameter as the
    // country select. Whichever the person touched last is the one that counts —
    // silently ANDing "Europe" with "Japan" would return nothing and look broken.
    if (region) params.set('country', region);
    if (stated) params.set('stated_headcount', '1');
    // A quick view is a saved set of parameters, applied on top of whatever
    // else is selected rather than replacing it: someone who has picked Europe
    // and then clicks "Raised money" means both.
    if (quickView) {
      quickView.split('&').forEach(function (pair) {
        var kv = pair.split('=');
        // Anything the view wrote into a visible control is already in the
        // inputs loop above; re-applying it here would let a quick view move
        // the window (or the sort) while the control still showed the reader's
        // own choice.
        if (kv[0] && !QV_VISIBLE[kv[0]]) {
          params.set(kv[0], decodeURIComponent(kv[1] || ''));
        }
      });
    }
    params.set('per_page', '50');

    // The visible controls follow the state, never the other way round: a
    // chart click or a matrix cell writes the hidden selects, and these put the
    // two front controls back in agreement with them.
    syncLooking();
    syncPlace();
    syncCountryButtons();
    syncCityButtons();
    syncBasis();
    syncPeriodSelects();

    paintActive();
    syncChartStates();

    // Put the view in the address bar. A dashboard whose URL never changes
    // cannot be sent to anyone: the recipient gets the unfiltered page and no
    // idea what they were meant to be looking at. replaceState, not pushState,
    // so typing in the search box does not bury the back button under a history
    // entry per keystroke.
    // Through writeUrl(), which is also where the expanded card is added, so
    // narrowing the page cannot silently drop the card a link was sent to open.
    lastQuery = shareQuery(params);
    writeUrl();

    updateExportLinks();
    if (stateOnly === true) return;

    // Charts and figures move with the same querystring the table uses, so the
    // two can never disagree about what is being shown.
    refreshAggregate(params);
    // The By location table and Top rounds, same filters, own slim call.
    refreshGeo(params);

    // The supersede-abort moved into busyBegin, which is also where the loading
    // state starts. `refresh` is its own retry: it rebuilds the querystring
    // from the controls as they stand, so a retry after a failure asks for what
    // the reader is looking at now rather than replaying a stale request.
    busyTrack('tit-rows', 'Loading the records', function (signal) {
      return titFetch(TIT.api + 'query?' + params.toString(), signal ? { signal: signal } : {})
        .then(function (r) {
          // A non-ok response used to resolve to null and reach the same quiet
          // path as success. It is a failure, so it throws and is shown as one.
          if (!r.ok) throw new Error('HTTP ' + r.status);
          return r.json();
        });
    }, refresh)
      .then(function (data) {
        if (!data) return;
        // The empty state is a statement of policy, not an apology: showing
        // nothing beats guessing, and it says so where the rows would be.
        // A one-line "nothing matches" in a seven-column table read as a
        // rendering fault; this reads as an answer, and it carries its own
        // way out (handled by delegation on the list, since this markup is
        // re-created on every empty render).
        lastRows = data.rows;
        tbody.innerHTML = data.rows.length
          ? data.rows.map(renderCard).join('')
          : '<li class="tit-cards-empty">' +
            '<div class="tit-table-empty">' +
            '<p class="tit-table-empty-h">Nothing matches those filters</p>' +
            '<p class="tit-table-empty-p">We would rather show you nothing than guess.</p>' +
            '<button type="button" class="tit-empty-clear">Reset all filters</button>' +
            '</div></li>';
        afterRowsPaint();
      })
      .catch(function (err) {
        // An abort is a request this page replaced. Everything else has already
        // been shown as a failure, with a retry, over the rows it could not
        // refresh; the rows themselves stay where they are underneath it.
        if (err && err.name === 'AbortError') return;
      });
  }

  // 503 + Retry-After is the server's cold-compute cap saying "not now"
  // (tit_cold_compute_guard). A few polite retries, then the caller's error path.
  // Also retried, at most twice and with jitter: WordPress's "Error
  // establishing a database connection" page (HTML 500). Measured 2026-11-19
  // after 1.118.2, it is what the remaining 500s under fast clicks are: the
  // host's MySQL connection limit. Nothing else is: a plugin fatal is also an
  // HTML 500, a 502/504 is a slow compute, and re-running either adds load at
  // the worst moment; any other 503 (e.g. tit_geo_unavailable) is final too.
  var TIT_DB_ERR = /Error establishing a database connection|<title>Database Error/i;
  function titRetryWait(r, left) {
    if (r.status === 503 && r.headers.get('Retry-After')) {
      return Promise.resolve(Math.min(5, parseInt(r.headers.get('Retry-After'), 10) || 2) * 1000);
    }
    var ct = r.headers.get('Content-Type') || '';
    if (r.status !== 500 || ct.indexOf('text/html') !== 0 || left <= 1) return Promise.resolve(0);
    return r.clone().text().then(function (t) {
      return TIT_DB_ERR.test(t) ? 2000 + Math.floor(Math.random() * 1000) : 0;
    }, function () { return 0; });
  }
  function titFetch(url, opts, left) {
    if (left === undefined) left = 3;   // up to three retries, inside the 20 s deadline
    return fetch(url, opts).then(function (r) {
      if (left <= 0) return r;
      return titRetryWait(r, left).then(function (wait) {
        if (!wait) return r;
        return new Promise(function (res) { setTimeout(res, wait); }).then(function () {
          if (opts && opts.signal && opts.signal.aborted) throw new DOMException('aborted', 'AbortError');
          return titFetch(url, opts, left - 1);
        });
      });
    });
  }



  var timer;
  function debounced() {
    clearTimeout(timer);
    timer = setTimeout(refresh, 250);
  }

  Object.keys(inputs).forEach(function (key) {
    if (!inputs[key]) return;
    inputs[key].addEventListener(inputs[key].tagName === 'SELECT' ? 'change' : 'input', function () {
      if (key === 'country') setRegion(null);
      // Editing a control a saved view had taken over means leaving that view.
      // "Biggest Raises" is a sort plus a filter; change the sort by hand and
      // the chip would otherwise keep claiming a view the page no longer
      // shows. What the reader just chose is kept, the view is dropped.
      if (QV_VISIBLE[key] && quickView &&
          quickView.split('&').some(function (p) { return p.split('=')[0] === key; })) {
        var kept = inputs[key].value;
        setQuickView(null);
        inputs[key].value = kept;
      }
      debounced();
    });
  });

  // --- Year / Quarter / Month, shorthand for the date boxes ----------------
  //
  // The sibling tracker's period selects, wired as SHORTHAND rather than as
  // state: picking one writes a real window into the since/until inputs where
  // the reader can see it, so the querystring, the chips, the exports, Reset
  // All and the signal board's cells all keep reading the one pair of dates
  // they always read. syncPeriodSelects() is the reverse mapping, run on every
  // refresh: dates that exactly span a year, quarter or month light the
  // selects up (which is what makes a shared link round trip), and any other
  // window blanks them, so hand-editing a date box visibly releases the
  // shorthand.
  var periodSel = {
    year: document.getElementById('tit-f-yearsel'),
    quarter: document.getElementById('tit-f-quartersel'),
    month: document.getElementById('tit-f-monthsel')
  };
  var MONTH_LABEL = ['January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December'];

  function pad2(n) { return (n < 10 ? '0' : '') + n; }
  function daysInMonth(y, m) { return new Date(Date.UTC(y, m, 0)).getUTCDate(); }

  // The window a year / quarter / month choice means, as [since, until].
  // Month and quarter are two grains of one question, so a month wins when
  // both are somehow set; applyPeriod() never lets that happen from the UI.
  function periodWindow(y, q, m) {
    if (!y) return null;
    if (m) return [y + '-' + pad2(m) + '-01',
                   y + '-' + pad2(m) + '-' + pad2(daysInMonth(y, m))];
    if (q) {
      var m2 = q * 3;
      return [y + '-' + pad2(q * 3 - 2) + '-01',
              y + '-' + pad2(m2) + '-' + pad2(daysInMonth(y, m2))];
    }
    return [y + '-01-01', y + '-12-31'];
  }

  function applyPeriod(changed) {
    if (!periodSel.year) return;
    // A month names a quarter's worth of window more precisely, so picking
    // either blanks the other rather than silently ANDing two grains.
    if (changed === 'month' && periodSel.month.value && periodSel.quarter) {
      periodSel.quarter.value = '';
    }
    if (changed === 'quarter' && periodSel.quarter.value && periodSel.month) {
      periodSel.month.value = '';
    }
    // A quarter or month with no year means the newest year we hold, and it is
    // SELECTED rather than assumed, so the reader sees exactly what happened.
    if (!periodSel.year.value &&
        ((periodSel.quarter && periodSel.quarter.value) ||
         (periodSel.month && periodSel.month.value))) {
      var opts = periodSel.year.options;
      if (opts.length > 1) periodSel.year.value = opts[1].value;
    }
    var w = periodWindow(+periodSel.year.value || 0,
                         periodSel.quarter ? +periodSel.quarter.value || 0 : 0,
                         periodSel.month ? +periodSel.month.value || 0 : 0);
    if (inputs.since) inputs.since.value = w ? w[0] : '';
    if (inputs.until) inputs.until.value = w ? w[1] : '';
    refresh();
  }

  Object.keys(periodSel).forEach(function (key) {
    if (!periodSel[key]) return;
    periodSel[key].addEventListener('change', function () { applyPeriod(key); });
  });

  // The reverse read: which year/quarter/month the current window IS, or
  // blanks. Only a value the year select actually offers lights up — the list
  // is derived from the data's own bounds, and a shared link asking for a year
  // we hold nothing in stays a plain From/To.
  function syncPeriodSelects() {
    if (!periodSel.year) return;
    var s = inputs.since ? inputs.since.value : '';
    var u = inputs.until ? inputs.until.value : '';
    var y = '', q = '', m = '';
    if (/^\d{4}-\d{2}-\d{2}$/.test(s) && /^\d{4}-\d{2}-\d{2}$/.test(u)) {
      var ys = +s.slice(0, 4);
      var ms = +s.slice(5, 7);
      if (s === ys + '-01-01' && u === ys + '-12-31') {
        y = String(ys);
      } else if (s.slice(8) === '01') {
        if (u === ys + '-' + pad2(ms) + '-' + pad2(daysInMonth(ys, ms))) {
          y = String(ys); m = String(ms);
        } else if (ms % 3 === 1) {
          var me = ms + 2;
          if (u === ys + '-' + pad2(me) + '-' + pad2(daysInMonth(ys, me))) {
            y = String(ys); q = String((ms + 2) / 3);
          }
        }
      }
    }
    var has = y && Array.prototype.some.call(periodSel.year.options,
      function (o) { return o.value === y; });
    periodSel.year.value = has ? y : '';
    if (periodSel.quarter) periodSel.quarter.value = has ? q : '';
    if (periodSel.month) periodSel.month.value = has ? m : '';
  }

  var region = null;
  var tabs = Array.prototype.slice.call(root.querySelectorAll('.tit-region'));

  function setRegion(codes) {
    region = codes || null;
    tabs.forEach(function (t) {
      var on = (t.dataset.codes || '') === (region || '');
      t.classList.toggle('is-on', on);
      t.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  tabs.forEach(function (t) {
    t.addEventListener('click', function () {
      setRegion(t.dataset.codes);
      // A region and a single country answer the same question. Keeping both
      // would send a country list AND a country, which returns nothing whenever
      // they disagree and reads as a broken filter rather than an empty set.
      if (inputs.country) inputs.country.value = '';
      refresh();
    });
  });
  setRegion(null);

  // --- The country row -----------------------------------------------------
  // Derived from live counts on the server, subordinate to the regions above
  // it, and wired through the SAME country input every other control uses, so
  // one click updates the chips bar, the Where picker, the charts, the address
  // bar and the exports in one pass.
  var cbtns = Array.prototype.slice.call(root.querySelectorAll('.tit-cbtn'));

  function syncCountryButtons() {
    var current = region ? '' : (inputs.country ? inputs.country.value : '');
    cbtns.forEach(function (b) {
      var on = current !== '' && b.getAttribute('data-code') === current;
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  cbtns.forEach(function (b) {
    b.addEventListener('click', function () {
      var code = b.getAttribute('data-code');
      var was = !region && inputs.country && inputs.country.value === code;
      // Picking a country REPLACES the region rather than stacking with it.
      // Regions contain their countries, so this always narrows and can never
      // produce the empty page that Europe-plus-United-States would.
      setRegion(null);
      if (inputs.country) {
        ensureOption(inputs.country, code, countryLabel(code));
        inputs.country.value = was ? '' : code;
      }
      refresh();
    });
  });

  // The city row, wired like the country row through the same city input the
  // Where picker uses. Picking a city clears country and region: a city inside
  // a conflicting country filter is the guaranteed-empty page.
  var citybtns = Array.prototype.slice.call(root.querySelectorAll('.tit-citybtn'));

  function syncCityButtons() {
    var current = inputs.city ? inputs.city.value : '';
    citybtns.forEach(function (b) {
      var on = current !== '' && b.getAttribute('data-city') === current;
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  citybtns.forEach(function (b) {
    b.addEventListener('click', function () {
      var name = b.getAttribute('data-city');
      var was = inputs.city && inputs.city.value === name;
      setRegion(null);
      if (inputs.country) inputs.country.value = '';
      if (inputs.city) {
        ensureOption(inputs.city, name, name);
        inputs.city.value = was ? '' : name;
      }
      refresh();
    });
  });

  var quickView = null;
  var quickButtons = Array.prototype.slice.call(root.querySelectorAll('.tit-qv'));

  // Parameters a quick view writes into a VISIBLE control rather than straight
  // into the querystring. A view that sorts by size while the sort box still
  // reads "Newest first" is a page ordering itself by a rule nothing on screen
  // reports, which is the same failure as a date filter with an empty From box.
  var QV_VISIBLE = { since: 1, until: 1, sort: 1 };

  function setQuickView(v) {
    var prev = quickView;
    quickView = v || null;
    quickButtons.forEach(function (o) {
      var on = (o.dataset.qv || '') === (quickView || '');
      o.classList.toggle('is-on', on);
      o.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    // Leaving a view puts back whatever control it had taken over, or the sort
    // it chose would outlive the view that chose it.
    if (prev && prev !== quickView) {
      prev.split('&').forEach(function (pair) {
        var k = pair.split('=')[0];
        if (QV_VISIBLE[k] && inputs[k]) inputs[k].value = NEUTRAL[k] || '';
      });
    }
    if (quickView) {
      quickView.split('&').forEach(function (pair) {
        var kv = pair.split('=');
        if (QV_VISIBLE[kv[0]] && inputs[kv[0]]) {
          inputs[kv[0]].value = decodeURIComponent(kv[1] || '');
        }
      });
    }
  }

  quickButtons.forEach(function (b) {
    b.addEventListener('click', function () {
      setQuickView(b.dataset.qv);
      refresh();
    });
  });
  if (quickButtons.length) quickButtons[0].classList.add('is-on');

  // --- What is currently being filtered ------------------------------------
  var activeBar = document.getElementById('tit-active');
  var activeChips = document.getElementById('tit-active-chips');
  var resetBtn = document.getElementById('tit-reset');

  // $value is passed only for the multi-value filters, so a chip removes the
  // ONE choice it names rather than the whole filter. Picking three industries
  // and being able to drop only all three would make multi-select pointless.
  // THE SPACES BETWEEN THESE SPANS ARE LOAD-BEARING AND COST NOTHING.
  // .tit-chip is an inline-flex with a gap, so a whitespace-only text node
  // between two flex items is dropped by layout and changes no pixel. It
  // changes the three things layout cannot reach: the accessible name a screen
  // reader announces, the text a reader copies, and what an answer engine
  // scrapes. Without them this chip is "IndustryTechnology x, remove this
  // filter". Same defect the quick views had with "Moves Headcount(1,869)";
  // see the note beside .tit-qv-n in dashboard.css.
  function chip(key, text, value) {
    return '<button type="button" class="tit-chip" data-clear="' + esc(key) + '"' +
      (value == null ? '' : ' data-value="' + esc(value) + '"') + '>' +
      '<span class="tit-chip-k">' + esc(FILTER_LABEL[key] || key) + '</span> ' +
      '<span class="tit-chip-v">' + esc(text) + '</span> ' +
      '<span class="tit-chip-x" aria-hidden="true">&#215;</span>' +
      '<span class="tit-sr">, remove this filter</span></button>';
  }

  function paintActive() {
    if (!activeBar || !activeChips) return;
    var chips = [];

    if (region) {
      var tab = quickFind(tabs, function (t) { return (t.dataset.codes || '') === region; });
      var name = tab && tab.querySelector('.tit-region-name');
      chips.push(chip('region', name ? name.textContent : region));
    }
    if (stated) {
      /* The SAME words as the checkbox. This read "Only with a stated
         headcount", which is a claim about the headcount column: that column is
         non-null on 11 of 15,711 current rows, and this control does not read it
         at all -- it reads signal_direction. One control had three names (the
         checkbox, this chip, and the SQL), and only the checkbox was right. */
      chips.push(chip('stated_headcount', 'Only Updates That Move Headcount'));
    }
    if (quickView) {
      // A view with no button of its own still has to appear here. funding=1
      // is applied by the matrix's funding and money cells and no longer has a
      // chip in the strip, and a filter narrowing the page while nothing on
      // screen names it is exactly what this bar exists to prevent.
      var qb = quickFind(quickButtons, function (b) { return (b.dataset.qv || '') === quickView; });
      chips.push(chip('quickview', qb ? qb.textContent.trim()
                                      : (QV_LABEL[quickView] || quickView)));
    }
    // When the date window IS a period pick, the chips say so in the reader's
    // own words: "Year: 2026", "Quarter: Q3", never two raw dates for a click
    // on a dropdown. syncPeriodSelects() has already run this refresh, so the
    // selects are the derived truth about the window; any hand-made window
    // leaves them blank and the plain From/To chips return.
    var periodChipped = false;
    if (periodSel.year && periodSel.year.value) {
      chips.push(chip('year', periodSel.year.value));
      if (periodSel.quarter && periodSel.quarter.value) {
        chips.push(chip('quarter', 'Q' + periodSel.quarter.value));
      }
      if (periodSel.month && periodSel.month.value) {
        chips.push(chip('month', MONTH_LABEL[+periodSel.month.value - 1] || periodSel.month.value));
      }
      periodChipped = true;
    }

    Object.keys(inputs).forEach(function (key) {
      var el = inputs[key];
      // `detail` gets no chip: the bar above the table states it in full, with
      // both counts and what routine means. A chip would be a quieter copy of
      // something already impossible to miss.
      if (!el || key === 'sort' || key === 'detail') return;
      // The dates behind a period chip are that chip; two more chips
      // restating them as From/To would be three names for one narrowing.
      if (periodChipped && (key === 'since' || key === 'until')) return;
      if (MULTI[key]) {
        multiValues(el).forEach(function (v) {
          chips.push(chip(key, optionText(el, v), v));
        });
        return;
      }
      var value = (el.value || '').trim();
      if (!value || value === NEUTRAL[key]) return;
      // The country select is slaved to the region strip; showing both would
      // be two chips for one narrowing.
      if (key === 'country' && region) return;
      var text = el.tagName === 'SELECT'
        ? ((el.options[el.selectedIndex] || {}).text || value)
        : value;
      chips.push(chip(key, text));
    });

    activeChips.innerHTML = chips.join('');
    syncAllPills();
    activeBar.hidden = chips.length === 0;

    // The phone jump bar's Filters button carries the same count the chips
    // bar shows, so a reader scrolled past the chips still knows the page is
    // narrowed. Looked up per paint: the bar is built later in this file.
    var jumpN = document.getElementById('tit-jump-n');
    if (jumpN) {
      jumpN.textContent = String(chips.length);
      jumpN.hidden = chips.length === 0;
    }
    // The collapsed bar's own count. On a phone the controls are behind this
    // button, so without it a reader who collapsed the bar has no reading of
    // how narrowed the page is except the chips, which scroll away.
    var barN = document.getElementById('tit-bar-n');
    if (barN) {
      barN.textContent = String(chips.length);
      barN.hidden = chips.length === 0;
    }
  }

  function quickFind(list, test) {
    for (var i = 0; i < list.length; i++) { if (test(list[i])) return list[i]; }
    return null;
  }

  function clearOne(key, value) {
    if (key === 'region') setRegion(null);
    else if (key === 'quickview') setQuickView(null);
    else if (key === 'stated_headcount') setStated(false);
    else if (key === 'year') {
      // The quarter and month hang off the year, so dropping the year drops
      // the whole window.
      if (inputs.since) inputs.since.value = '';
      if (inputs.until) inputs.until.value = '';
    } else if (key === 'quarter' || key === 'month') {
      // Dropping the finer grain widens back to the whole year it sat in.
      var yv = periodSel.year ? periodSel.year.value : '';
      var w = periodWindow(+yv || 0, 0, 0);
      if (inputs.since) inputs.since.value = w ? w[0] : '';
      if (inputs.until) inputs.until.value = w ? w[1] : '';
    }
    else if (MULTI[key] && inputs[key]) {
      setMulti(inputs[key], multiValues(inputs[key]).filter(function (v) {
        return v !== value;
      }));
    } else if (inputs[key]) inputs[key].value = NEUTRAL[key] || '';
    refresh();
  }

  if (activeChips) {
    activeChips.addEventListener('click', function (e) {
      var btn = e.target && e.target.closest ? e.target.closest('[data-clear]') : null;
      if (btn) clearOne(btn.getAttribute('data-clear'), btn.getAttribute('data-value'));
    });
  }

  // One reset, two doors: the button in the filter panel and the Clear
  // Filters button inside the empty state. They must do the identical thing,
  // so they are the same function rather than two loops that drift apart.
  function resetAll() {
    Object.keys(inputs).forEach(function (k) {
      if (!inputs[k] || k === 'sort') return;
      if (MULTI[k]) { setMulti(inputs[k], []); return; }
      inputs[k].value = NEUTRAL[k] || '';
    });
    setRegion(null);
    setQuickView(null);
    setStated(false);
    refresh();
  }

  if (resetBtn) {
    resetBtn.addEventListener('click', resetAll);
  }

  // The empty state's own way out. The button is re-created on every empty
  // render, so the listener lives on the tbody and finds it by class.
  if (tbody) {
    tbody.addEventListener('click', function (e) {
      var btn = e.target && e.target.closest ? e.target.closest('.tit-empty-clear') : null;
      if (btn) resetAll();
    });
  }

  // --- The bar's phone form: one button, one sheet --------------------------
  //
  // Thirteen controls at a 150px floor is four wrapped rows on a 390px screen,
  // and a sticky four-row bar pins most of the viewport under chrome. So on a
  // phone the bar is its head, and the controls open beneath it in normal flow.
  //
  // The button is revealed HERE rather than shipped visible, and the collapsing
  // is a class this adds rather than a CSS default, so the served markup is a
  // fully open bar: a reader whose script never ran can never end up looking at
  // a "Filters" button that does not open anything. The stylesheet decides at
  // which width any of it applies, so this code runs identically on a desktop
  // and does nothing there.
  var filterBar = document.getElementById('tit-panel');
  var barToggle = document.getElementById('tit-bar-toggle');

  /* A COLLAPSE IS "NOT RIGHT NOW", NOT A PREFERENCE.
     So it is remembered in sessionStorage and not localStorage: the reader
     who folds the bar away to read a long list gets it to stay folded while
     they are here, and the next visit starts from the state the owner asked
     for rather than from a decision they made once, months ago, about one
     page of results. */
  var COLLAPSE_KEY = 'tit-filters-collapsed';
  function setCollapsed(on) {
    filterBar.classList.toggle('is-collapsed', !!on);
    barToggle.setAttribute('aria-expanded', on ? 'false' : 'true');
    try {
      if (on) sessionStorage.setItem(COLLAPSE_KEY, '1');
      else sessionStorage.removeItem(COLLAPSE_KEY);
    } catch (e) {}
    if (on) closeDrop(false);  // a dropdown belongs to a bar that is open
  }

  if (filterBar && barToggle) {
    barToggle.hidden = false;
    /* A DEEP-LINKED FILTERED VIEW FORCES THE PANEL OPEN, and it beats the
       remembered collapse. Someone opening a shared link lands on a page
       that is already narrowed, and the controls saying so are the only
       thing explaining why the numbers are not the ones on the front page.
       Hiding them there is how a filtered view reads as a broken one. */
    var deepLinked = /[?&](q|country|state|city|pillar|direction|function|industry|confidence|company|since|until|employer_type|work_mode|funding_stage|deal_type|money_basis|site_event|min_funding_usd|looking|place)=/
      .test(location.search);
    var remembered = false;
    try { remembered = sessionStorage.getItem(COLLAPSE_KEY) === '1'; } catch (e) {}
    setCollapsed(deepLinked ? false : remembered);

    barToggle.addEventListener('click', function () {
      setCollapsed(!filterBar.classList.contains('is-collapsed'));
    });
  }

  // --- The phone jump bar ----------------------------------------------------
  // With twelve chart cards sitting between the filters and the rows, a phone
  // reader is several screens from the controls by the time they reach the
  // updates, and further since 1.63.0 than before it. The design proposal
  // solves this with a bottom-sheet filter panel, which would mean a second
  // copy of every control; this is the same reach-it-with-a-thumb idea at
  // none of that cost: a fixed bar, phones only (the stylesheet decides where
  // it exists), that jumps to the filter block or the rows. Built here rather
  // than shipped in markup so a page without JavaScript never shows chrome
  // that does nothing. paintActive() keeps the count on the Filters button in
  // step with the chips it already paints.
  var jumpBar = document.createElement('div');
  jumpBar.className = 'tit-jump';
  jumpBar.innerHTML =
    '<button type="button" class="tit-jump-btn" data-jump="#tit-filter-sec">Filters' +
    '<span class="tit-jump-n" id="tit-jump-n" hidden></span></button>' +
    '<button type="button" class="tit-jump-btn" data-jump=".tit-detail">Updates</button>';
  jumpBar.addEventListener('click', function (e) {
    var btn = e.target && e.target.closest ? e.target.closest('[data-jump]') : null;
    if (!btn) return;
    var target = root.querySelector(btn.getAttribute('data-jump'));
    if (!target) return;
    /* Scrolling a reader to a collapsed bar and leaving them to find the button
       is two taps for one intention. Filters OPENS the bar as well as reaching
       it; Updates does not touch it. */
    if (btn.getAttribute('data-jump') === '#tit-filter-sec' && filterBar
        && barToggle && filterBar.classList.contains('is-collapsed')) {
      setCollapsed(false);
    }
    var still = window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    target.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'start' });
  });
  root.appendChild(jumpBar);

  // PARKED WHILE THE HERO IS ON SCREEN. A fixed bar covers the bottom of the
  // viewport wherever the reader is, and at phone width on first paint that
  // is the hero's own stat tiles: about 44px of the four figures the page
  // opens with, hidden behind the buttons meant to help. The bar has nothing
  // to offer there anyway, the filters are one scroll away. So it stays
  // parked below the viewport until the hero has gone by, and comes back the
  // moment it does; the wrap's reserved padding is unchanged, so the citation
  // line at the foot is never trapped. Without IntersectionObserver the bar
  // simply shows, as it did before.
  var hero = root.querySelector('.tit-hero');
  var updatesList = root.querySelector('.tit-detail');
  if (updatesList && document.body.classList.contains('tit-look-2027') && 'IntersectionObserver' in window) {
    // 2027 look: the bar only shows once the reader has reached the updates list (it used to
    // cover the text under the cards on a phone), and stays once they have gone past it.
    jumpBar.classList.add('is-parked');
    new IntersectionObserver(function (entries) {
      var last = entries[entries.length - 1];
      var notReached = !!last && !last.isIntersecting && last.boundingClientRect.top > 0;
      jumpBar.classList.toggle('is-parked', notReached);
    }, { threshold: 0 }).observe(updatesList);
  } else if (hero && 'IntersectionObserver' in window) {
    jumpBar.classList.add('is-parked');
    new IntersectionObserver(function (entries) {
      var last = entries[entries.length - 1];
      jumpBar.classList.toggle('is-parked', !!(last && last.isIntersecting));
    }, { threshold: 0 }).observe(hero);
  }

  // --- Per-chart controls ---------------------------------------------------
  // Every card gets its own expand, share and download, and each one acts on
  // that card alone. The buttons ship hidden from the shortcode and are
  // revealed here, so a reader without JavaScript is never offered a control
  // that does nothing.
  function flash(btn) {
    btn.classList.add('is-done');
    setTimeout(function () { btn.classList.remove('is-done'); }, 1200);
  }

  function copyText(text, done) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { done(); });
      return;
    }
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); } catch (e) { /* nothing else to try */ }
    document.body.removeChild(ta);
    done();
  }

  // The chart is a list of labelled bars, not a canvas, so the useful download
  // is the numbers rather than a picture of them. Read from the rendered rows
  // so an export can never disagree with what is on screen.
  function chartCsv(chart) {
    var rows = Array.prototype.slice.call(
      chart.querySelectorAll('.tit-rank-row, .tit-pillar'));
    // A money card downloads the exact dollar figure from data-v, never the
    // abbreviation on screen: "$1.2B" in a spreadsheet is a string nobody can
    // add up, which is the problem these views exist to solve.
    var money = chart.classList.contains('tit-chart-money');
    var out = [['label', money ? 'usd' : 'count']];
    rows.forEach(function (r) {
      var name = r.querySelector('.tit-rank-name, .tit-pillar-name');
      var n = r.querySelector('.tit-rank-n, .tit-pillar-n');
      if (!name || !n) return;
      out.push([name.textContent.trim(),
                money ? (r.getAttribute('data-v') || '') : n.textContent.trim()]);
    });
    return out.map(function (cells) {
      return cells.map(function (c) { return '"' + String(c).replace(/"/g, '""') + '"'; }).join(',');
    }).join('\n');
  }

  function download(name, text) {
    var blob = new Blob([text], { type: 'text/csv;charset=utf-8' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  /*
    THE (i), AND WHY IT IS NOT A title= ATTRIBUTE.

    Every chart card's explanatory prose is in a panel of its own now: what it
    counts, what it cannot say, and which figure is based on how much. Nine
    cards each printing two to six lines of that was a page a reader scrolled
    past to reach the bars, and the three money cards printed one identical
    currency sentence three times.

    NONE OF IT BECAME UNREACHABLE, which is the part that matters, because the
    lines in there are the ones that stop each chart overclaiming. Four things
    hold that open:

      1. The panel ships OPEN from the server and the button ships hidden. This
         closes the panel and reveals the button, in that order. A reader whose
         script never ran gets every caveat as plain prose rather than a button
         that opens nothing.
      2. It is a real <button> with aria-expanded, so it is a keyboard control.
      3. The chart's own group carries aria-describedby pointing at the panel,
         so a screen reader reads the caveat as the chart's description whether
         the panel is open or shut. That is the whole reason it is not a title=
         attribute, which is reachable by neither a keyboard nor a screen
         reader and which this repo's card contract already forbids as the only
         home for anything a reader needs.
      4. The button carries no aria-label. Its name is the visually hidden text
         inside it, so the two cannot say different things.
  */
  function noteOf(chart) {
    var btn = chart.querySelector('.tit-chart-info');
    var id = btn && btn.getAttribute('aria-controls');
    // Looked up by id at call time, never cached: the trend card's panel is
    // replaced wholesale on every filter change.
    return id ? document.getElementById(id) : null;
  }

  function setNote(chart, open) {
    var btn = chart.querySelector('.tit-chart-info');
    var note = noteOf(chart);
    if (btn) btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (note) note.hidden = !open;
  }

  // Re-assert every panel's state after a repaint has handed us a fresh one.
  function syncChartNotes() {
    Array.prototype.slice.call(root.querySelectorAll('.tit-chart')).forEach(function (chart) {
      var btn = chart.querySelector('.tit-chart-info');
      if (!btn || btn.hidden) return;
      setNote(chart, btn.getAttribute('aria-expanded') === 'true');
    });
  }

  /*
    EXPANDING IS PART OF THE VIEW, SO IT IS PART OF THE LINK.

    The address bar already carries every filter (see refresh()), and the share
    button already carried the card as a hash. What it could not carry was the
    card being OPEN, so a link sent to show somebody a chart landed them on the
    small version of it and left them to find the control.

    `card` is that state, and it is deliberately NOT one of the API parameters:
    shareQuery() builds what /query and /aggregate are asked, and expansion is
    a property of the page rather than of the query. So it is appended here, in
    one place, and every writer of the address bar goes through pageUrl().
  */
  // Read HERE, at wiring time, and not inside openCardFromUrl() below. The
  // first refresh() rewrites the address bar from the filters alone, and this
  // is what stops that rewrite dropping the very parameter the link was sent
  // to carry. A card id we do not have is cleared when it is looked up.
  var expandedCard = new URLSearchParams(location.search).get('card') || '';

  function pageUrl(cardId) {
    var qs = lastQuery;
    // The By location view, period and sort (geoQuery) ride beside the
    // filters. Guarded: pageUrl can run before that block has been reached.
    var gq = typeof geoQuery === 'function' && geoBar !== undefined ? geoQuery() : '';
    if (gq) qs += (qs ? '&' : '') + gq;
    if (cardId) qs += (qs ? '&' : '') + 'card=' + encodeURIComponent(cardId);
    return location.pathname + (qs ? '?' + qs : '') + (cardId ? '#' + cardId : '');
  }

  function writeUrl() {
    try {
      // replaceState, not pushState: expanding a card is not a page a reader
      // wants the back button to walk through.
      history.replaceState(null, '', pageUrl(expandedCard) +
        (expandedCard ? '' : location.hash));
    } catch (e) { /* a URL we cannot write is not worth failing the render for */ }
  }

  function setExpanded(chart, on) {
    var expand = chart.querySelector('.tit-expand');
    var label = expand && expand.querySelector('.tit-expand-t');
    chart.classList.toggle('is-expanded', on);
    if (expand) {
      expand.setAttribute('aria-expanded', on ? 'true' : 'false');
      expand.title = on ? 'Collapse this chart' : 'Expand this chart';
    }
    if (label) label.textContent = on ? 'Collapse' : 'Expand';
    // One card at a time. Two expanded cards in a three-column grid is a
    // layout, not a view, and it could not be described by one `card` value.
    if (on) {
      Array.prototype.slice.call(root.querySelectorAll('.tit-chart.is-expanded'))
        .forEach(function (other) { if (other !== chart) setExpanded(other, false); });
    }
    expandedCard = on ? chart.id : (expandedCard === chart.id ? '' : expandedCard);
  }

  Array.prototype.slice.call(root.querySelectorAll('.tit-chart')).forEach(function (chart) {
    var expand = chart.querySelector('.tit-expand');
    var share = chart.querySelector('.tit-chart-share');
    var dl = chart.querySelector('.tit-chart-dl');
    var info = chart.querySelector('.tit-chart-info');

    if (info) {
      info.hidden = false;
      setNote(chart, false);
      info.addEventListener('click', function () {
        setNote(chart, info.getAttribute('aria-expanded') !== 'true');
      });
    }

    if (expand) {
      expand.hidden = false;
      expand.addEventListener('click', function () {
        setExpanded(chart, !chart.classList.contains('is-expanded'));
        writeUrl();
      });
    }

    if (share) {
      share.hidden = false;
      share.addEventListener('click', function () {
        // The filters live in the querystring, so the link reproduces the view
        // rather than just the page; the hash lands on this card; and `card`
        // carries it open when it is open. Read off the class rather than off
        // expandedCard, so the link describes THIS card whichever one is open.
        var open = chart.classList.contains('is-expanded');
        var url = location.origin +
          (open ? pageUrl(chart.id)
                : location.pathname + (lastQuery ? '?' + lastQuery : '') +
                  (chart.id ? '#' + chart.id : ''));
        copyText(url, function () { flash(share); });
      });
    }

    // A card carrying tit-chart-nodl (the market trend; formerly the
    // collection-rate card via tit-chart-trend) keeps its download HIDDEN,
    // and that is the honest answer rather than an omission. chartCsv() reads
    // the rendered bar rows, and these cards have none: it would hand over a
    // file containing a header and nothing else, which is worse than no
    // button. The whole page's numbers are the CSV and JSON under Download
    // This View.
    if (dl && !chart.classList.contains('tit-chart-trend')
           && !chart.classList.contains('tit-chart-nodl')) {
      dl.hidden = false;
      dl.addEventListener('click', function () {
        download('talent-' + (dl.dataset.chart || 'chart') + '.csv', chartCsv(chart));
        flash(dl);
      });
    }
  });

  // A shared link that named a card opens it, and scrolls to it, once the
  // controls above are wired. Called after applyUrlState() so it sees the same
  // querystring the filters were restored from.
  function openCardFromUrl() {
    var want = expandedCard;
    if (!want) return;
    var chart = document.getElementById(want);
    // An id we do not have is dropped rather than guessed at, the same rule
    // applyUrlState() follows for every other parameter. Dropped from the
    // address bar too, so a stale link does not keep rewriting itself.
    if (!chart || !chart.classList.contains('tit-chart')) {
      expandedCard = '';
      writeUrl();
      return;
    }
    setExpanded(chart, true);
    var still = window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    chart.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'start' });
  }

  // --- Clickable chart rows -------------------------------------------------
  // Each bar row is a filter. A click routes through the SAME state the
  // dropdowns and quick views use (the pillar/country/direction inputs), so
  // refresh() carries it into the chips bar, the table, the other charts, the
  // address bar and the export links in one pass. Clicking the row again
  // clears it. Delegated to the card, so the server-rendered rows and every
  // JS re-render are wired identically.
  var CHART_FILTER = [
    { el: document.getElementById('chart-kind'), key: 'pillar' },
    { el: document.getElementById('chart-place'), key: 'country' },
    { el: document.getElementById('chart-direction'), key: 'direction' },
    // The money cards are filters like any other chart: same wiring, so a
    // click on "United States" in a dollar ranking narrows the table, the
    // chips bar, the address bar and the export links in one pass.
    { el: document.getElementById('chart-money-country'), key: 'country' },
    { el: document.getElementById('chart-money-city'), key: 'city' },
    { el: document.getElementById('chart-money-industry'), key: 'industry',
      label: function (k) { return INDUSTRY_LABEL[k] || k; } },
    // The two cards that took the grid to nine. Same wiring as the rest, so a
    // click on "Official Filing" narrows the table, the chips bar, the address
    // bar, the other eight charts and both export links in one pass.
    { el: document.getElementById('chart-confidence'), key: 'confidence',
      label: function (k) { return CONFIDENCE_LABEL[k] || k; } },
    { el: document.getElementById('chart-industry'), key: 'industry',
      label: function (k) { return INDUSTRY_LABEL[k] || k; } }
  ];

  function syncChartStates() {
    CHART_FILTER.forEach(function (cf) {
      if (!cf.el) return;
      // A selected region overrides the country select in refresh(), so while
      // a region is on, no single country row is what is filtering the page.
      var current = cf.key === 'country'
        ? (region ? '' : (inputs.country ? inputs.country.value : ''))
        : (inputs[cf.key] ? inputs[cf.key].value : '');
      Array.prototype.forEach.call(cf.el.querySelectorAll('[data-k]'), function (b) {
        var on = current !== '' && b.getAttribute('data-k') === current;
        b.classList.toggle('is-on', on);
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
    });
    syncGlance();
  }

  // /facets lists values from the location columns only, so a place that only
  // ever appears as an employer's head office can show up in a chart with no
  // option to select. Add it rather than letting the click silently do nothing.
  function ensureOption(select, value, text) {
    if (!select || value === '' || value == null) return;
    var has = Array.prototype.some.call(select.options, function (o) { return o.value === value; });
    if (has) return;
    var opt = document.createElement('option');
    opt.value = value;
    opt.textContent = text || value;
    select.appendChild(opt);
  }

  CHART_FILTER.forEach(function (cf) {
    if (!cf.el) return;
    cf.el.addEventListener('click', function (e) {
      var btn = e.target && e.target.closest ? e.target.closest('[data-k]') : null;
      if (!btn || !cf.el.contains(btn)) return;
      var k = btn.getAttribute('data-k');
      if (cf.key === 'country') {
        var was = !region && inputs.country && inputs.country.value === k;
        setRegion(null); // the region strip overrides the country parameter
        ensureOption(inputs.country, k, countryLabel(k));
        if (inputs.country) inputs.country.value = was ? '' : k;
      } else if (inputs[cf.key]) {
        ensureOption(inputs[cf.key], k, cf.label ? cf.label(k) : k);
        inputs[cf.key].value = inputs[cf.key].value === k ? '' : k;
      }
      refresh();
    });
  });

  // --- Clickable at-a-glance matrix cells -----------------------------------
  // A cell is that row's filter PLUS that column's period, routed through the
  // same inputs and quick-view state everything else uses; clicking the lit
  // cell clears both. The "All updates" row carries no row filter, so its
  // click means "everything in this period" and clears the other row filters.
  var glanceBox = root.querySelector('.tit-glance');

  // A ROW'S FILTER IS A LIST OF PAIRS, NOT ONE PAIR. It was one pair, and one
  // pair was enough until the "Total Raised" row's link became
  // `funding=1&money_basis=company_raise` -- two narrowings, because the figure
  // sums company raises inside the funding view and either half alone names a
  // different set of rows. Split on '=' alone, that spec yields a key of
  // `funding` and a value of `1&money_basis`, no input answers to it, and the
  // cell reads as a button that does nothing.
  function glancePairs(f) {
    return (f || '').split('&').filter(Boolean).map(function (p) {
      var i = p.indexOf('=');
      return i < 0 ? [p, ''] : [p.slice(0, i), p.slice(i + 1)];
    });
  }

  // ONE pair per multi-select, exactly. A row filter naming company_raise is on
  // when that is the whole selection, not when it is one of three: "the page is
  // showing what this cell counts" and "the page happens to include it" are
  // different claims, and lighting the cell for the second one tells a reader
  // the figure beside it is the figure they are looking at.
  function glancePairOn(key, value) {
    if (key === 'funding') return quickView === 'funding=1';
    var el = inputs[key];
    if (!el) return false;
    if (!MULTI[key]) return el.value === value;
    var chosen = multiValues(el);
    return chosen.length === 1 && chosen[0] === value;
  }

  function glanceFilterOn(f) {
    var pairs = glancePairs(f);
    if (pairs.length) {
      return pairs.every(function (kv) { return glancePairOn(kv[0], kv[1]); });
    }
    // Total row: on only when no matrix row filter is narrowing the page.
    return !(inputs.direction && inputs.direction.value) &&
           !(inputs.pillar && inputs.pillar.value) &&
           !(inputs.money_basis && multiValues(inputs.money_basis).length) &&
           quickView !== 'funding=1';
  }

  function setGlanceFilter(f, on) {
    var pairs = glancePairs(f);
    if (pairs.length) {
      pairs.forEach(function (kv) {
        if (kv[0] === 'funding') { setQuickView(on ? 'funding=1' : null); return; }
        var el = inputs[kv[0]];
        if (!el) return;
        if (MULTI[kv[0]]) {
          // /facets may not have answered yet, same race applyUrlState runs:
          // add the option the cell is asking for rather than dropping it.
          ensureOption(el, kv[1], facetLabel(kv[0], kv[1]));
          setMulti(el, on ? [kv[1]] : []);
          return;
        }
        el.value = on ? kv[1] : '';
      });
      return;
    }
    if (on) {
      // "All updates": the period is the whole filter. money_basis is cleared
      // with the rest because the money row writes it, and a leftover basis
      // would keep narrowing a row that says it narrows nothing.
      if (inputs.direction) inputs.direction.value = '';
      if (inputs.pillar) inputs.pillar.value = '';
      if (inputs.money_basis) setMulti(inputs.money_basis, []);
      if (quickView === 'funding=1') setQuickView(null);
    }
  }

  function syncGlance() {
    if (!glanceBox) return;
    var since = inputs.since ? inputs.since.value : '';
    Array.prototype.forEach.call(glanceBox.querySelectorAll('.tit-cell'), function (b) {
      var on = since !== '' && b.getAttribute('data-since') === since &&
               glanceFilterOn(b.getAttribute('data-filter') || '');
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  if (glanceBox) {
    glanceBox.addEventListener('click', function (e) {
      var btn = e.target && e.target.closest ? e.target.closest('.tit-cell') : null;
      if (!btn) return;
      var f = btn.getAttribute('data-filter') || '';
      var wasOn = btn.classList.contains('is-on');
      setGlanceFilter(f, !wasOn);
      if (inputs.since) inputs.since.value = wasOn ? '' : (btn.getAttribute('data-since') || '');
      if (!wasOn && inputs.until) inputs.until.value = '';
      refresh();
    });
  }

  // --- The hero's Search button ---------------------------------------------
  // It is a focus, not a navigation: the employer search in the primary filter
  // row is the control the button promises, so it scrolls there and hands the
  // keyboard over. The count on the button is repainted with the aggregate.
  var ctaSearch = document.getElementById('tit-cta-search');
  if (ctaSearch) {
    ctaSearch.addEventListener('click', function () {
      var f = document.getElementById('tit-f-company') ||
              document.getElementById('tit-f-q');
      if (!f) return;
      if (f.scrollIntoView) f.scrollIntoView({ block: 'center', behavior: 'smooth' });
      f.focus({ preventScroll: true });
    });
  }

  // --- Tap-a-date on the trend plot -----------------------------------------
  // The one chart that broke the click contract: its lines and dates were
  // inert while every sibling chart row filters the page. A tap on the plot
  // maps its x position to a day (the .tit-tc wrapper carries data-start,
  // data-n and data-avg from the server, see tit_trend_svg) and narrows the
  // page to the avg-day window ending that day, which is exactly the window
  // the plotted point summarises. Tapping the same spot again clears it. The
  // window goes through the SAME since/until inputs the Date Range control
  // writes, so the chips bar, the address bar, the exports and every other
  // chart follow in one pass, and the Date Range control is the keyboard
  // route (the note panel says so). Delegated to the stable box, because the
  // plot inside it is replaced wholesale on every filter change.
  function pad2(n) { return (n < 10 ? '0' : '') + n; }

  function isoAddDays(iso, days) {
    var p = (iso || '').split('-');
    if (p.length !== 3) return '';
    var d = new Date(Date.UTC(+p[0], +p[1] - 1, +p[2]) + days * 86400000);
    return d.getUTCFullYear() + '-' + pad2(d.getUTCMonth() + 1) + '-' + pad2(d.getUTCDate());
  }

  var trendTap = document.getElementById('tit-trend-box');
  if (trendTap) {
    trendTap.addEventListener('click', function (e) {
      // Only a tap on the plot itself; the note panel and the legend live in
      // the same box and their clicks mean nothing here.
      var plot = e.target && e.target.closest ? e.target.closest('.tit-tc-box') : null;
      if (!plot || !trendTap.contains(plot)) return;
      var tc = plot.closest('.tit-tc');
      if (!tc) return;
      var start = tc.getAttribute('data-start') || '';
      var n = parseInt(tc.getAttribute('data-n'), 10) || 0;
      var avg = parseInt(tc.getAttribute('data-avg'), 10) || 7;
      if (!start || n < 2) return;
      var rect = plot.getBoundingClientRect();
      if (!rect.width) return;
      var frac = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
      var until = isoAddDays(start, Math.round(frac * (n - 1)));
      // NOT clamped to the plot's left edge: the point plotted there averages
      // days the server deliberately reads before the plot starts (the warm-up
      // in tit_signal_trend), so the honest window may begin before data-start.
      var since = isoAddDays(until, -(avg - 1));
      if (!since || !until) return;
      var same = inputs.since && inputs.until &&
        inputs.since.value === since && inputs.until.value === until;
      if (inputs.since) inputs.since.value = same ? '' : since;
      if (inputs.until) inputs.until.value = same ? '' : until;
      refresh();
    });
  }

  /*
    COPY AS POST, BUILT FROM WHAT IS ON SCREEN.

    The rule this button has to satisfy is that it can never hand somebody a
    figure the page is not showing. The sibling's version is scoped only by its
    region tab and ignores the rest of its filter bar, so a reader looking at one
    country could copy a worldwide total; that is a quote-out-of-context bug with
    our own name on it.

    Two things make it honest here. It reads the RENDERED rows out of the DOM
    rather than rebuilding them from an aggregate, so whatever is copied is
    literally what is displayed. And it names the active filters, read from the
    chips bar the page already maintains, so the numbers arrive with the view
    they describe attached rather than as bare worldwide-looking totals. The
    panel itself repaints from /aggregate under those filters (see
    paintAggregate), so the two halves cannot drift.

    The button is rendered `hidden` and revealed here. Its entire function is
    navigator.clipboard, so with no JavaScript, or on a browser without the
    clipboard API, it would be a control that visibly does nothing — worse than
    no control at all.
  */
  var canCopy = !!(navigator.clipboard && navigator.clipboard.writeText);

  /*
    COPY AS POST, off the signal board, as clean text lines.

    The rule is unchanged from the strip it replaces: the button can never
    hand somebody a figure the page is not showing. It reads the RENDERED
    matrix rows out of the DOM at click time (each cell already carries its
    period as real text, .tit-cell-p, for the stacked mobile layout), and the
    board repaints from /aggregate under the active filters, so what is
    copied is literally what is displayed. It names the active filters from
    the chips bar for the same reason.

    Bound once: the button lives in the board's static head, outside the
    #tit-glance element the repaint rewrites, so it survives every filter
    change. Revealed here because its entire function is navigator.clipboard.
  */
  var boardCopy = document.getElementById('tit-dg-copy');
  var boardEl = document.getElementById('tit-board');
  if (boardCopy && boardEl && canCopy) {
    boardCopy.hidden = false;
    boardCopy.addEventListener('click', function () {
      var lines = [];
      var title = boardEl.querySelector('.tit-board-title');
      if (title) lines.push(title.textContent.replace(/\s+/g, ' ').trim());

      Array.prototype.forEach.call(boardEl.querySelectorAll('.tit-matrix-row'), function (row) {
        var th = row.querySelector('th');
        if (!th) return;
        var label = th.childNodes[0] ? String(th.childNodes[0].textContent).trim()
                                     : th.textContent.trim();
        var cells = Array.prototype.map.call(row.querySelectorAll('.tit-cell'), function (b) {
          var p = b.querySelector('.tit-cell-p');
          var period = p ? p.textContent.trim() : '';
          var n = (b.textContent || '').replace(p ? p.textContent : '', '').trim();
          return period + ' ' + n;
        }).filter(Boolean);
        if (cells.length) lines.push(label + ': ' + cells.join(' · '));
      });

      // The all-time figures live in the freshness panel, collected by name.
      var allFig = document.getElementById('tit-fresh-stats');
      if (allFig) {
        lines.push('Everything we hold: ' +
                   allFig.textContent.replace(/\s+/g, ' ').trim());
      }

      // The view these figures describe, from the chips the page is already
      // showing; "no filters" is said out loud rather than left ambiguous.
      var chipEls = activeChips ? activeChips.querySelectorAll('.tit-chip') : [];
      var applied = Array.prototype.map.call(chipEls, function (c) {
        return c.textContent.replace(/\s*×\s*$/, '').replace(/\s+/g, ' ').trim();
      }).filter(Boolean);
      lines.push(applied.length
        ? 'View: ' + applied.join('; ')
        : 'View: everything we hold, unfiltered.');

      lines.push('No figure appears unless its source states it. ' +
                 'Talent Intelligence Tracker: ' + location.origin + location.pathname +
                 (location.search || ''));

      navigator.clipboard.writeText(lines.join('\n')).then(function () {
        var was = boardCopy.textContent;
        boardCopy.textContent = 'Copied';
        setTimeout(function () { boardCopy.textContent = was; }, 1500);
      });
    });
  }

  /*
    --- "Why you can trust this" / Questions, as real tabs -------------------

    THE PANELS ARE ALREADY ON THE PAGE. Both of them, in full, rendered by the
    server. This function does not fetch, build or inject a single word: it puts
    `is-tabbed` on the container and sets `hidden` on the panel that is not
    selected. That ordering is the point — an FAQ that arrives on click is an
    FAQ a crawler never sees, and it is one of the most valuable blocks on the
    page for search. Before this runs, and if it never runs, a reader gets both
    panels stacked under their own headings.

    Full tab semantics, because half of them is worse than none: roving
    tabindex so the strip is one stop rather than two, Left/Right to move
    between tabs, Home/End to jump, and the selected panel focusable so a
    reader who tabs out of the strip lands in the content it just revealed.
  */
  var trust = document.getElementById('tit-trust');
  if (trust) {
    var tabs2 = Array.prototype.slice.call(trust.querySelectorAll('[role="tab"]'));
    var panels = tabs2.map(function (t) {
      return document.getElementById(t.getAttribute('aria-controls'));
    });
    if (tabs2.length > 1 && panels.every(Boolean)) {
      var selectTab = function (i, focus) {
        tabs2.forEach(function (t, j) {
          var on = (i === j);
          t.setAttribute('aria-selected', on ? 'true' : 'false');
          t.tabIndex = on ? 0 : -1;
          panels[j].hidden = !on;
        });
        if (focus) tabs2[i].focus();
      };
      // The class first, so the stylesheet's hiding rules are in force before
      // anything is hidden. The other order paints one panel, hides it, and
      // then reveals the strip, which a reader sees as a flicker.
      trust.classList.add('is-tabbed');
      selectTab(0, false);

      tabs2.forEach(function (t, i) {
        t.addEventListener('click', function () { selectTab(i, false); });
        t.addEventListener('keydown', function (e) {
          var next = null;
          if (e.key === 'ArrowRight') next = (i + 1) % tabs2.length;
          else if (e.key === 'ArrowLeft') next = (i - 1 + tabs2.length) % tabs2.length;
          else if (e.key === 'Home') next = 0;
          else if (e.key === 'End') next = tabs2.length - 1;
          if (next === null) return;
          e.preventDefault();
          selectTab(next, true);
        });
      });
    }
  }

  // --- Sort orderings that no longer have a column header --------------------
  // Four sortable <th> buttons used to set the SAME `sort` parameter the select
  // uses. The results are cards now and have no column headers, so every one of
  // those orderings is a server-rendered <option> in that select instead: the
  // values are unchanged, so a link somebody saved from the old page still
  // lands on the ordering it names.
  //
  // This map stays because applyUrlState() still needs it. A shared link can
  // carry a sort value that arrived before its option did, and dropping the
  // value because the option does not exist YET is what once made every shared
  // link to a single country come back as the whole world.
  var SORT_OPTION_LABEL = {
    employer_desc: 'Employer Z to A',
    place: 'By Place', place_desc: 'By Place, Reversed',
    evidence: 'Strongest Evidence First', evidence_desc: 'Weakest Evidence First'
  };


  /*
    --- WATCHLIST AND THE CARD / TABLE VIEW, both browser-local ---------------

    NO ACCOUNTS, NO SERVER STORAGE, NO PII. The watchlist and the view choice
    live in this browser's localStorage and nowhere else. When localStorage is
    unavailable (private mode on some engines, storage disabled), `store` is
    null and the whole watchlist surface stays hidden: no star, no chip,
    nothing that could be pressed to no effect. The view toggle still works for
    the session; only the memory of it degrades.

    WHY THE WATCHLIST FILTERS CLIENT-SIDE, stated because it is a real limit:
    /query's `company` parameter is a single LIKE over company_key and does not
    take a comma list, so there is no one request that returns "these nine
    employers". Merging nine sequential fetches would hammer the origin and
    still lie about ordering, so the chip narrows what is already on the page
    (the newest 50 of the current view) and the (i) panel says exactly that.

    WHY THE STARS ARE INJECTED AFTER PAINT rather than rendered by
    tit_card_html()/renderCard(): the card markup is a shared contract with the
    sibling tracker (docs/card-contract.json) and both renderers are pinned by
    tests. A runtime enhancement that decorates the rendered card leaves the
    contract untouched, and a reader without JavaScript, who could not use a
    watchlist anyway, never sees a dead control.
  */
  var store = (function () {
    try {
      var probe = '__tit_probe__';
      localStorage.setItem(probe, '1');
      localStorage.removeItem(probe);
      return {
        get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
        set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) { /* full or gone: degrade */ } }
      };
    } catch (e) { return null; }
  })();

  var lastRows = null;

  var watchChip = document.getElementById('tit-watch-chip');
  var watchNEl = document.getElementById('tit-watch-n');
  var watchNewEl = document.getElementById('tit-watch-new');
  var watchHint = document.getElementById('tit-watch-hint');
  var watchShort = document.getElementById('tit-watch-short');
  var watchToast = document.getElementById('tit-watch-toast');
  var watchOn = false;
  var watchSet = {};
  var lastVisit = 0;
  if (store) {
    try { watchSet = JSON.parse(store.get('tit_watchlist') || '{}') || {}; }
    catch (e) { watchSet = {}; }
    lastVisit = parseInt(store.get('tit_last_visit') || '0', 10) || 0;
    // Written now, read next time: "new since your last visit" means since the
    // moment this page last loaded, which is the reading a person expects.
    store.set('tit_last_visit', String(Date.now()));
  }

  function watchCount() { return Object.keys(watchSet).length; }
  function saveWatch() { if (store) store.set('tit_watchlist', JSON.stringify(watchSet)); }

  // The star, on every card's employer. Idempotent per paint: the button is
  // created once per card and re-synced afterwards, and the employer name is
  // captured onto the card BEFORE the button joins the span, so the name can
  // never include the star's own glyph.
  function decorateCards() {
    if (!store || !tbody) return;
    Array.prototype.forEach.call(tbody.querySelectorAll('li.tit-card'), function (li) {
      var emp = li.querySelector('.tit-card-employer');
      if (!emp) return;
      if (!li.getAttribute('data-employer')) {
        li.setAttribute('data-employer', emp.textContent.trim());
      }
      var name = li.getAttribute('data-employer');
      var btn = emp.querySelector('.tit-watch-star');
      if (!btn) {
        btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'tit-watch-star';
        emp.appendChild(btn);
      }
      var on = !!watchSet[name];
      // TWO GLYPHS, not two shades of one. The filled and the hollow star differ
      // in SHAPE, so the state survives a monochrome screen, a colour vision
      // difference, and a print. The colour and the tinted pill on .is-on are
      // reinforcement; neither of them is load bearing on its own.
      btn.textContent = on ? '★' : '☆';
      btn.classList.toggle('is-on', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      // PLAIN WORDS, and the word "watchlist" is not among them. A first-time
      // reader is told what pressing this does and what pressing it again does;
      // "Watch" alone was a label that only made sense to somebody who already
      // knew the feature by name.
      btn.setAttribute('aria-label', on
        ? 'Following ' + name + '. Press to unfollow.'
        : 'Star ' + name + ' to follow it.');
      btn.title = on ? 'Following. Click to unfollow.' : 'Star this company to follow it';
    });
  }

  /*
    THE CONFIRMATION after a star is pressed.

    WHERE IT IS SAVED IS THE MESSAGE, not decoration on it. The owner read the
    star and assumed a cookie. It is not one, and the difference is a privacy
    claim rather than a technicality: a cookie is sent to the server on every
    single request, and localStorage is never transmitted anywhere. So the
    sentence says "Saved in this browser only" and the word cookie appears
    nowhere, because it would be false.

    ONE TIMER, ONE REGION. Starring six employers quickly replaces the text five
    times and leaves one timer running, so nothing stacks and nothing queues.
    The region is aria-live="polite" and permanent in the DOM (see the note in
    shortcodes.php): it is written, never created, which is what makes it
    reliably announced.

    REDUCED MOTION is honoured by the stylesheet, and the message is the part
    that never depends on it: the class that fades is added here regardless and
    the media query drops only the transition. A reader who asks for no motion
    still gets the confirmation, instantly.
  */
  var watchToastTimer = 0;
  function sayWatch(msg) {
    if (!watchToast) return;
    watchToast.textContent = msg;
    watchToast.classList.add('is-on');
    if (watchToastTimer) clearTimeout(watchToastTimer);
    watchToastTimer = setTimeout(function () {
      watchToastTimer = 0;
      watchToast.classList.remove('is-on');
      // Emptied as well as un-tinted: an :empty region takes no space and says
      // nothing to a screen reader that lands on it later.
      watchToast.textContent = '';
    }, 4000);
  }

  // Updates from watched employers dated after the previous visit, counted
  // from the fetched rows when there are any and from the served cards on the
  // first paint. Dates compare as UTC midnights, which is how they render.
  function watchNewCount() {
    if (!watchCount() || !lastVisit) return 0;
    var n = 0;
    if (lastRows) {
      lastRows.forEach(function (r) {
        if (!watchSet[String(r.company || '').trim()]) return;
        var t = Date.parse(String(r.published_date || '').slice(0, 10));
        if (t && t > lastVisit) n++;
      });
      return n;
    }
    Array.prototype.forEach.call(tbody.querySelectorAll('li.tit-card'), function (li) {
      if (!watchSet[li.getAttribute('data-employer')]) return;
      var tm = li.querySelector('time[datetime]');
      var t = tm ? Date.parse(tm.getAttribute('datetime')) : 0;
      if (t && t > lastVisit) n++;
    });
    return n;
  }

  function applyWatchFilter() {
    if (!tbody) return;
    var total = 0, hidden = 0, seen = {}, matched = 0;
    Array.prototype.forEach.call(tbody.querySelectorAll('li.tit-card'), function (li) {
      total++;
      var name = li.getAttribute('data-employer');
      var hide = watchOn && !watchSet[name];
      li.classList.toggle('tit-watch-hide', hide);
      if (hide) { hidden++; return; }
      // Distinct STARRED employers still on the page. Counting rows would say
      // "5 of your 3" the moment one employer had three updates in the window.
      if (watchSet[name] && !seen[name]) { seen[name] = 1; matched++; }
    });
    /*
      THE 50-ROW LIMIT IS SAID WHERE IT IS MET, which is the empty or thin list
      in front of the reader, not in a panel they would have to go and open.

      TWO STATES, because the confusing one is not only the empty one. Star four
      employers, filter, see one card, and the page looks like it lost three
      stars. It did not: the watchlist narrows the rows already loaded (the
      newest 50 of this view) and the other three simply have nothing in that
      window. So the shortfall is named with both numbers whenever fewer starred
      employers appear than are starred, and the empty case is just the shortfall
      at zero, told in the list itself where the missing cards would have been.
    */
    var starred = watchCount();
    var note = document.getElementById('tit-watch-empty');
    var need = watchOn && total > 0 && hidden === total;
    if (need && !note) {
      note = document.createElement('li');
      note.id = 'tit-watch-empty';
      note.className = 'tit-cards-empty';
      note.textContent = 'No loaded update is from an employer you starred. '
        + 'The watchlist narrows the newest 50 updates of this view, so a '
        + 'starred employer with nothing in that window does not appear here. '
        + 'Widen the filters or clear one to reach further back.';
      tbody.appendChild(note);
    } else if (!need && note && note.parentNode) {
      note.parentNode.removeChild(note);
    }
    if (watchShort) {
      var short = watchOn && total > 0 && matched < starred;
      watchShort.textContent = short
        ? 'Showing ' + matched + ' of the ' + starred + ' employers you starred. '
          + 'The watchlist narrows the newest 50 updates of this view; widen the '
          + 'filters to reach further back.'
        : '';
      watchShort.hidden = !short;
    }
    if (tableWrap) {
      Array.prototype.forEach.call(
        tableWrap.querySelectorAll('tbody tr[data-employer]'), function (tr) {
          tr.classList.toggle('tit-watch-hide',
            watchOn && !watchSet[tr.getAttribute('data-employer')]);
        });
    }
  }

  function setWatchOn(on) {
    watchOn = !!on && watchCount() > 0;
    if (watchChip) {
      watchChip.classList.toggle('is-on', watchOn);
      watchChip.setAttribute('aria-pressed', watchOn ? 'true' : 'false');
    }
    applyWatchFilter();
  }

  function paintWatch() {
    if (!store || !watchChip) return;
    watchChip.hidden = false;
    // The sentence that says what the star does is revealed by the SAME pass
    // that reveals the chip, and by nothing else. It is never collapsed, never
    // behind a disclosure, and never conditional on having starred anything:
    // the reader who most needs it has starred nothing yet.
    if (watchHint) watchHint.hidden = false;
    if (watchNEl) watchNEl.textContent = '(' + watchCount() + ')';
    decorateCards();
    var fresh = watchNewCount();
    if (watchNewEl) {
      watchNewEl.textContent = fresh > 0 ? fresh + ' new' : '';
      watchNewEl.hidden = fresh <= 0;
      if (fresh > 0) {
        watchNewEl.title = fresh + (fresh === 1 ? ' update' : ' updates')
          + ' from watched employers since your last visit';
      }
    }
    // A watchlist that just lost its last employer stops filtering: an "on"
    // chip over zero stars would hide every row and look like an outage.
    if (watchOn && watchCount() === 0) setWatchOn(false);
    else applyWatchFilter();
  }

  if (store && watchChip) {
    watchChip.addEventListener('click', function () { setWatchOn(!watchOn); });
  }
  if (store && tbody) {
    // Delegated: the cards are re-created on every repaint.
    tbody.addEventListener('click', function (e) {
      var btn = e.target && e.target.closest ? e.target.closest('.tit-watch-star') : null;
      if (!btn) return;
      e.preventDefault();
      var li = btn.closest('li.tit-card');
      var name = li && li.getAttribute('data-employer');
      if (!name) return;
      var added = !watchSet[name];
      if (added) watchSet[name] = 1; else delete watchSet[name];
      saveWatch();
      paintWatch();
      sayWatch(added
        ? 'Added to your watchlist. Saved in this browser only.'
        : 'Removed from your watchlist.');
    });
  }

  /*
    --- THE COMPACT TABLE, a sibling rendering of the same rows ---------------

    Built entirely client-side from the SAME /query rows the cards render, so
    the two views can never show different sets. The card markup is not touched
    and not restyled: docs/card-contract.json governs the card, and this is a
    second rendering beside it, not a variant of it.

    The sortable headers write the SAME `sort` parameter the select and the
    shared links use, so a header click orders the whole filtered set on the
    server, never the fifty rows on screen. Names here deliberately do NOT
    reuse the retired table-header names; the contract test pins those as gone.
  */
  var viewWrap = document.getElementById('tit-viewtoggle');
  var vtCards = document.getElementById('tit-vt-cards');
  var vtTable = document.getElementById('tit-vt-table');
  var tableWrap = document.getElementById('tit-tablewrap');
  var viewMode = (store && store.get('tit_view')) === 'table' ? 'table' : 'cards';

  var UT_SORT = {
    when: ['newest', 'oldest'], employer: ['employer', 'employer_desc'],
    place: ['place', 'place_desc'], evidence: ['evidence', 'evidence_desc'],
    raised: ['raised']
  };
  // 'when' is the odd one out: newest first IS descending by date. 'raised'
  // has one server ordering (NULL amounts must stay at the bottom either way),
  // so its header is a one-way sort and says so by never flipping.
  var UT_DIR = {
    when: ['descending', 'ascending'], employer: ['ascending', 'descending'],
    place: ['ascending', 'descending'], evidence: ['ascending', 'descending'],
    raised: ['descending']
  };
  var UT_COLS = [
    ['when', 'Date'], ['employer', 'Employer'], ['', 'What Happened'],
    ['', 'What It Means'], ['raised', 'Amount'], ['place', 'Country'],
    ['evidence', 'Evidence'], ['', 'Source']
  ];

  function utWhen(r) {
    var iso = String(r.published_date || '').slice(0, 10);
    var d = iso.split('-');
    if (d.length !== 3) return '<span class="tit-card-nowhere">Not stated</span>';
    return '<time datetime="' + esc(iso) + '">' +
      esc(String(+d[2]) + ' ' + (MONTHS[+d[1] - 1] || '') + ' ' + d[0]) + '</time>';
  }

  function utRow(r) {
    var code = r.country || r.hq_country || '';
    var usd = Number(r.funding_amount_usd || 0);
    return '<tr data-employer="' + esc(String(r.company || '').trim()) + '">' +
      '<td class="tit-ut-when">' + utWhen(r) + '</td>' +
      '<td class="tit-ut-emp">' + esc(r.company) + '</td>' +
      '<td class="tit-ut-signal"' + langAttr(r) + '>' + esc(r.headline) + '</td>' +
      '<td><span class="tit-tag ' + (DIRECTION_CLASS[r.signal_direction] || 'tit-neutral') + '">' +
        esc(DIRECTION_LABEL[r.signal_direction] || r.signal_direction) + '</span></td>' +
      '<td class="tit-ut-amt">' + (usd > 0 ? esc(moneyShort(usd)) : '') + '</td>' +
      '<td>' + (code ? esc(countryLabel(code)) : '<span class="tit-card-nowhere">Not stated</span>') + '</td>' +
      '<td><span class="tit-conf tit-c-' + esc(r.confidence) + '">' +
        esc(tierLabel(r)) + '</span></td>' +
      '<td class="tit-ut-src">' + srcAnchor(r) + '</td>' +
      '</tr>';
  }

  function syncTableSort() {
    if (!tableWrap || !inputs.sort) return;
    var current = inputs.sort.value;
    Array.prototype.forEach.call(tableWrap.querySelectorAll('th.tit-ts'), function (th) {
      var pair = UT_SORT[th.getAttribute('data-ts')] || [];
      var at = pair.indexOf(current);
      var dir = at < 0 ? 'none' : (UT_DIR[th.getAttribute('data-ts')] || [])[at];
      th.setAttribute('aria-sort', dir || 'none');
      var arrow = th.querySelector('.tit-ts-arrow');
      if (arrow) {
        arrow.textContent = dir === 'ascending' ? '▲'
                          : (dir === 'descending' ? '▼' : '⇅');
      }
    });
  }

  function renderTable() {
    if (!tableWrap || lastRows === null) return;
    var head = UT_COLS.map(function (col) {
      if (!col[0] || !inputs.sort) {
        return '<th scope="col">' + esc(col[1]) + '</th>';
      }
      return '<th scope="col" class="tit-ts" aria-sort="none" data-ts="' + col[0] + '">' +
        '<button type="button">' + esc(col[1]) +
        '<span class="tit-ts-arrow" aria-hidden="true"></span></button></th>';
    }).join('');
    tableWrap.innerHTML = '<table class="tit-table tit-ut">' +
      '<caption class="tit-sr">The same updates as the cards, one per row. ' +
      'Sortable headers order the whole filtered set.</caption>' +
      '<thead><tr>' + head + '</tr></thead><tbody>' +
      (lastRows.length ? lastRows.map(utRow).join('')
        : '<tr><td colspan="8"><div class="tit-table-empty">' +
          '<p class="tit-table-empty-h">Nothing matches those filters</p>' +
          '<p class="tit-table-empty-p">We would rather show you nothing than guess.</p>' +
          '<button type="button" class="tit-empty-clear">Reset all filters</button>' +
          '</div></td></tr>') +
      '</tbody></table>';
    syncTableSort();
    applyWatchFilter();
  }

  if (tableWrap) {
    // Delegated: the table is re-created on every repaint.
    tableWrap.addEventListener('click', function (e) {
      var clear = e.target && e.target.closest ? e.target.closest('.tit-empty-clear') : null;
      if (clear) { resetAll(); return; }
      var th = e.target && e.target.closest ? e.target.closest('th.tit-ts') : null;
      if (!th || !inputs.sort) return;
      var pair = UT_SORT[th.getAttribute('data-ts')] || [];
      if (!pair.length) return;
      var next = (pair.length > 1 && inputs.sort.value === pair[0]) ? pair[1] : pair[0];
      // The select must be able to SAY what the header chose, or it would sit
      // there reading "Most Useful First" over a table sorted by employer.
      ensureOption(inputs.sort, next, SORT_OPTION_LABEL[next] || next);
      inputs.sort.value = next;
      refresh();
    });
  }

  function setView(mode, fetchIfEmpty) {
    viewMode = mode === 'table' ? 'table' : 'cards';
    if (store) store.set('tit_view', viewMode);
    var isTable = viewMode === 'table';
    if (vtCards) {
      vtCards.classList.toggle('is-on', !isTable);
      vtCards.setAttribute('aria-pressed', isTable ? 'false' : 'true');
    }
    if (vtTable) {
      vtTable.classList.toggle('is-on', isTable);
      vtTable.setAttribute('aria-pressed', isTable ? 'true' : 'false');
    }
    if (tbody) tbody.hidden = isTable;
    if (tableWrap) tableWrap.hidden = !isTable;
    if (isTable) {
      if (lastRows !== null) renderTable();
      else if (fetchIfEmpty) refresh();
    }
  }

  // Everything a fresh set of rows has to touch, in one place, so the cards,
  // the table, the stars and the watch badge can never disagree about which
  // rows arrived.
  /*
    HEADCOUNT LEADS, NOT-STATED FOLDS (reach audit 2026-11-10).

    About nine in ten updates say nothing about headcount. The rows already
    arrive stated-first (tit_headcount_lead_sql orders both the first paint
    and /query); this folds the "Headcount Not Stated" cards behind one
    button that says how many there are. Progressive: without JavaScript every
    card shows, stated first. Never folds when NOTHING on the page states
    headcount, because a list of zero visible cards reads as a broken page.

    planFold is pure (direction keys in, indices out) so the rule is tested
    on its own; foldUnstated is the thin DOM half.
  */
  function planFold(keys) {
    var shown = [], folded = [];
    keys.forEach(function (k, i) { (k === 'neutral' ? folded : shown).push(i); });
    if (!shown.length) return { shown: folded, folded: [] };
    return { shown: shown, folded: folded };
  }

  var foldOpen = false;
  function foldUnstated() {
    if (!tbody) return;
    var old = tbody.querySelector('li.tit-cards-fold');
    if (old) old.parentNode.removeChild(old);
    var cards = Array.prototype.slice.call(tbody.querySelectorAll('li.tit-card'));
    var plan = planFold(cards.map(function (li) {
      var d = li.querySelector('.tit-card-dir');
      return d && d.classList.contains('tit-neutral') ? 'neutral' : 'stated';
    }));
    cards.forEach(function (li) { li.classList.remove('tit-card-unstated'); li.hidden = false; });
    // A shared link that opens one card must never land on a hidden one.
    if (!plan.folded.length || expandedCard) return;
    var lastShown = cards[plan.shown[plan.shown.length - 1]];
    plan.folded.forEach(function (i) {
      cards[i].classList.add('tit-card-unstated');
      cards[i].hidden = !foldOpen;
    });
    var n = plan.folded.length;
    var li = document.createElement('li');
    li.className = 'tit-cards-fold';
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'tit-cards-fold-btn';
    function label() {
      btn.setAttribute('aria-expanded', foldOpen ? 'true' : 'false');
      btn.textContent = (foldOpen ? 'Hide ' : 'Show ') + n +
        (n === 1 ? ' update' : ' updates') + ' marked Headcount Not Stated';
    }
    label();
    btn.addEventListener('click', function () {
      foldOpen = !foldOpen;
      Array.prototype.forEach.call(tbody.querySelectorAll('li.tit-card-unstated'), function (c) {
        c.hidden = !foldOpen;
      });
      label();
    });
    li.appendChild(btn);
    // The button sits right after the last stated card, and the folded cards
    // move below it, so opening it reveals them where the reader is looking.
    lastShown.parentNode.insertBefore(li, lastShown.nextSibling);
    var at = li;
    plan.folded.forEach(function (i) {
      at.parentNode.insertBefore(cards[i], at.nextSibling);
      at = cards[i];
    });
  }

  function afterRowsPaint() {
    foldUnstated();
    decorateCards();
    if (viewMode === 'table') renderTable();
    paintWatch();
    syncTableSort();
  }

  if (viewWrap && vtCards && vtTable) {
    viewWrap.hidden = false;
    vtCards.addEventListener('click', function () { setView('cards', false); });
    vtTable.addEventListener('click', function () { setView('table', true); });
  }

  // --- By location + Top rounds (1.109.0, owner-approved 2026-10-19) --------
  // The view switch above the board: Time (the board, default) | Region |
  // Country | City. Location views are server-aggregated through
  // /aggregate?include=geo under the SAME filters as everything else; the
  // client only sorts, truncates and paints. The view, period and sort ride
  // in the address bar beside the filters (geoQuery(), read by pageUrl()), so
  // a copied link restores exactly this table. Read client-side only, so the
  // bare URL Cloudflare caches is untouched.
  var GEO_VIEWS = { time: 1, region: 1, country: 1, city: 1 };
  var GEO_PERIODS = { week: 1, month: 1, quarter: 1, ytd: 1 };
  var GEO_COLS = [
    ['label', 'Place', 'text'],
    ['rounds', 'Funding Rounds', 'count'],
    ['money', '$ Raised', 'money'],
    ['hiring', 'Adding Roles', 'count'],
    ['leadership', 'Leadership Moves', 'count'],
    ['pay', 'Pay and Benefits', 'count']
  ];
  var GEO_SORTS = {};
  GEO_COLS.forEach(function (c) { GEO_SORTS[c[0]] = 1; });
  // The dollar column follows the money cards: gone while the totals are held back.
  function geoCols() { return GEO_COLS.filter(function (c) { return c[2] !== 'money' || moneyShown(); }); }
  var GEO_TOP = 25;
  var geoView = 'time', geoPeriod = 'ytd', geoSort = 'rounds', geoDir = 'desc';
  var geoAll = false, geoData = null, geoBase = null;
  var geoBar = document.getElementById('tit-geo-bar');
  // The bar and Top Rounds shell are built here, not server-rendered: the
  // page has a markup byte budget (tests/php/render_dashboard.php).
  if (geoBar) {
    geoBar.innerHTML = '<div class="tit-geo-views" role="group" aria-label="Show the board by">' +
      [['time', 'Time'], ['region', 'Region'], ['country', 'Country'], ['city', 'City']].map(function (v) {
        return '<button type="button" class="tit-geo-view" data-view="' + v[0] + '" aria-pressed="false">' + v[1] + '</button>';
      }).join('') + '</div><label class="tit-geo-period-l">Period <select class="tit-geo-period" id="tit-geo-period">' +
      [['week', 'This week'], ['month', 'This month'], ['quarter', 'This quarter'],
       ['ytd', new Date().getFullYear() + ' YTD']].map(function (p) {
        return '<option value="' + p[0] + '">' + p[1] + '</option>';
      }).join('') + '</select></label><button type="button" class="tit-geo-copy" id="tit-geo-copy">Copy link</button>' +
      '<span class="tit-geo-copied" id="tit-geo-copied" role="status" aria-live="polite"></span>';
  }
  // The "Source: how we count" line for the two text panels is added here, not
  // in the markup: the dashboard markup is byte-budgeted (phones read it).
  ['tit-panel-how', 'tit-panel-faq'].forEach(function (id) {
    var panel = document.getElementById(id);
    if (!panel || panel.querySelector('a.src-how')) return;
    var p = document.createElement('p');
    p.className = 'tit-src-how-line';
    p.innerHTML = 'Source: <a class="src-how" href="' + String(((TIT && TIT.methodology) || '/blog/talent-intelligence-tracker/methodology/')) + '">how we count</a>';
    panel.insertBefore(p, panel.firstChild);
  });
  // Each Indeed figure links the page it was read from. Added here, not in the
  // markup, for the same byte budget, by copying the source line's own links:
  // the first is the national index page, the second (only when an AI source is stored) the AI-share page.
  (function () {
    var sec = document.getElementById('tit-macro');
    var links = sec ? sec.querySelectorAll('.tit-event-meta a[href]') : [];
    if (!links.length) return;
    function mk(src) {
      var a = src.cloneNode(false);
      a.className = 'tit-src-mark';
      a.textContent = 'Indeed';
      // A link inside <small> is a link inside running text, which the tap-size rule exempts.
      var w = document.createElement('small');
      w.className = 'tit-src-wrap';
      w.appendChild(a);
      return w;
    }
    var labels = sec.querySelectorAll('.tit-macro-stats .tit-l');
    // The AI-share figures only link the AI page; with no stored AI source they stay unlinked.
    for (var i = 0; i < labels.length; i++) {
      var src = i < 2 ? links[0] : links[1];
      if (src) labels[i].appendChild(mk(src));
    }
    var sp = sec.querySelector('.tit-macro-spark-l');
    if (sp) sp.appendChild(mk(links[0]));
  })();
  var geoTopEl = document.getElementById('tit-top-rounds');
  if (geoTopEl) {
    geoTopEl.setAttribute('aria-labelledby', 'tit-top-rounds-h');
    geoTopEl.innerHTML = '<h3 class="tit-top-rounds-h" id="tit-top-rounds-h">Top Rounds</h3>' +
      '<p class="tit-src-how-line">Source: <a class="src-how" href="' + String(((TIT && TIT.methodology) || '/blog/talent-intelligence-tracker/methodology/')) + '">how we count</a></p>' +
      '<div class="tit-top-rounds-body" id="tit-top-rounds-body"></div>';
  }
  var geoBox = document.getElementById('tit-geo');
  var geoGlance = root.querySelector('.tit-glance');
  var geoPeriodSel = document.getElementById('tit-geo-period');
  var geoTop = document.getElementById('tit-top-rounds');
  var geoTopBody = document.getElementById('tit-top-rounds-body');
  var geoViewBtns = Array.prototype.slice.call(root.querySelectorAll('.tit-geo-view'));

  // Defaults are left out so a plain page keeps a plain URL.
  function geoQuery() {
    var q = new URLSearchParams();
    if (geoView !== 'time') q.set('geo_view', geoView);
    if (geoPeriod !== 'ytd') q.set('geo_period', geoPeriod);
    if (geoView !== 'time' && (geoSort !== 'rounds' || geoDir !== 'desc')) {
      q.set('geo_sort', geoSort + (geoDir === 'asc' ? '.asc' : ''));
    }
    return q.toString();
  }

  function readGeoUrl() {
    var q = new URLSearchParams(location.search);
    var v = q.get('geo_view'), p = q.get('geo_period'), s = q.get('geo_sort') || '';
    if (v && GEO_VIEWS[v]) geoView = v;
    if (p && GEO_PERIODS[p]) geoPeriod = p;
    var parts = s.split('.');
    if (GEO_SORTS[parts[0]]) {
      geoSort = parts[0];
      geoDir = parts[1] === 'asc' ? 'asc' : 'desc';
    }
  }

  function syncGeoControls() {
    geoViewBtns.forEach(function (b) {
      var on = b.getAttribute('data-view') === geoView;
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    if (geoPeriodSel) geoPeriodSel.value = geoPeriod;
    var loc = geoView !== 'time';
    if (geoGlance) geoGlance.hidden = loc;
    if (geoBox) geoBox.hidden = !loc;
  }

  function geoParams(base) {
    var p = new URLSearchParams((base || new URLSearchParams()).toString());
    p.delete('per_page');
    p.delete('page');
    p.delete('sort');
    p.set('include', 'geo');
    p.set('geo_period', geoPeriod);
    if (geoView !== 'time') p.set('geo', geoView);
    return p;
  }

  // The filters a plain, unfiltered first paint would have sent: refresh()
  // has not run, so take the detail control's default the way it would.
  function geoDefaultBase() {
    var p = new URLSearchParams();
    if (inputs.detail && inputs.detail.value) p.set('detail', inputs.detail.value);
    return p;
  }

  var geoSeq = 0, geoCtrl = null;
  function refreshGeo(base) {
    if (base) geoBase = base;
    if (!geoBar) return;
    var params = geoParams(geoBase || geoDefaultBase());
    if (geoView !== 'time' && geoBox) {
      geoBox.innerHTML = '<p class="tit-geo-empty">Loading…</p>';
    }
    // Supersede: cancel the table request this one replaces, and drop any
    // late answer for older filters (todo#1881 item 4).
    var seq = ++geoSeq;
    if (geoCtrl) { try { geoCtrl.abort(); } catch (e) { /* settled */ } }
    try { geoCtrl = new AbortController(); } catch (e) { geoCtrl = null; }
    titFetch(TIT.api + 'aggregate?' + params.toString(), geoCtrl ? { signal: geoCtrl.signal } : {})
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (data) {
        if (seq !== geoSeq) return;
        geoData = data && data.by_location ? data.by_location : null;
        paintGeo();
        paintTopRounds(data && data.top_rounds ? data.top_rounds : []);
      }, function () {
        if (seq !== geoSeq) return;
        if (geoView !== 'time' && geoBox) {
          geoBox.innerHTML = '<p class="tit-geo-empty">This table could not load. ' +
            'Change the view or period to try again.</p>';
        }
      });
  }

  function geoPlaceLabel(row) {
    if (!geoData) return row.label;
    if (geoData.level === 'country') return countryLabel(row.key);
    return row.label;
  }

  function geoSorted(rows) {
    var col = geoSort, dir = geoDir === 'asc' ? 1 : -1;
    return rows.slice().sort(function (a, b) {
      if (col === 'label') {
        return dir * String(geoPlaceLabel(a)).localeCompare(String(geoPlaceLabel(b)));
      }
      var d = (Number(a[col]) || 0) - (Number(b[col]) || 0);
      return d !== 0 ? dir * d : (Number(b.total) || 0) - (Number(a.total) || 0);
    });
  }

  function paintGeo() {
    syncGeoControls();
    if (!geoBox || geoView === 'time') return;
    if (!geoData || !geoData.rows || !geoData.rows.length) {
      geoBox.innerHTML = '<p class="tit-geo-empty">Nothing in this view for ' +
        esc(geoData ? geoData.period : 'this period') + '.</p>';
      return;
    }
    var rows = geoSorted(geoData.rows);
    var shown = geoAll ? rows : rows.slice(0, GEO_TOP);
    var h = '<div class="tit-geo-scroll"><table class="tit-geo-table"><thead><tr>';
    geoCols().forEach(function (c) {
      var on = c[0] === geoSort;
      var aria = on ? (geoDir === 'asc' ? 'ascending' : 'descending') : 'none';
      h += '<th scope="col" aria-sort="' + aria + '"><button type="button" class="tit-geo-sort" ' +
        'data-col="' + esc(c[0]) + '">' + esc(c[0] === 'label' ? geoTitle() : c[1]) +
        (on ? (geoDir === 'asc' ? ' ▲' : ' ▼') : '') + '</button></th>';
    });
    h += '</tr></thead><tbody>';
    shown.forEach(function (r) {
      var sub = '';
      if (geoData.level === 'city' && r.country) sub = countryLabel(r.country);
      h += '<tr><th scope="row"><button type="button" class="tit-geo-place" data-key="' +
        esc(r.key) + '"' + (r.codes ? ' data-codes="' + esc(r.codes) + '"' : '') +
        ' title="Filter the page to ' + esc(geoPlaceLabel(r)) + '">' + esc(geoPlaceLabel(r)) +
        '</button>' + (sub ? '<span class="tit-geo-sub">' + esc(sub) + '</span>' : '') + '</th>';
      geoCols().slice(1).forEach(function (c) {
        var n = Number(r[c[0]]) || 0;
        h += '<td' + (c[2] === 'money' ? ' title="' + esc(moneyFull(n)) + '"' : '') + '>' +
          esc(c[2] === 'money' ? moneyShort(n) : nfmt(n)) + '</td>';
      });
      h += '</tr>';
    });
    h += '</tbody></table></div>';
    if (rows.length > GEO_TOP) {
      h += '<button type="button" class="tit-geo-more" aria-expanded="' + (geoAll ? 'true' : 'false') +
        '">' + (geoAll ? 'Show top ' + GEO_TOP : 'Show all ' + nfmt(rows.length)) + '</button>';
    }
    h += '<p class="tit-geo-note">' + esc(geoData.period) + ', under the filters above. ' +
      'Tap a place to filter the page to it.' + (moneyShown()
        ? ' $ Raised sums <a href="#tit-usd-note">USD-stated company raises only</a>.' : '') + '</p>';
    geoBox.innerHTML = h;
  }

  function geoTitle() {
    return geoView === 'region' ? 'Region' : geoView === 'city' ? 'City' : 'Country';
  }

  function paintTopRounds(list) {
    if (!geoTop || !geoTopBody) return;
    geoTop.hidden = false;
    var label = geoPeriodSel && geoPeriodSel.selectedIndex >= 0
      ? geoPeriodSel.options[geoPeriodSel.selectedIndex].text : '';
    if (!list.length) {
      geoTopBody.innerHTML = '<p class="tit-geo-empty">No company raise with a stated ' +
        'US dollar figure ' + (label ? esc(label.toLowerCase()) + ' ' : '') + 'in this view.</p>';
      return;
    }
    // Recently funded, now hiring (owner request 2026-10-19): who got the
    // money, a link to their tracker page and a link to their jobs. "See jobs"
    // only for the employer's own board (jobs_kind 'board'); a name search is
    // labelled "Search jobs" so it never reads as their careers page.
    var h = '<p class="tit-tr-sub">Recently funded, now hiring: where the money went, and where to apply.' + (TR_WEEK ? ' <a class="tit-tr-week" href="' + TR_WEEK + '">This week\'s roundup</a>' : '') + '</p><ol class="tit-tr-list">';
    list.forEach(function (r, i) {
      var place = [r.city, r.country ? countryLabel(r.country) : ''].filter(Boolean).join(', ');
      var href = escUrl(r.source_url);
      var co = escUrl(r.company_url);
      var jobs = escUrl(r.jobs_url);
      h += '<li class="tit-tr-item"' + (i >= TR_FIRST ? ' hidden' : '') + '><span class="tit-tr-amt" title="' + esc(moneyFull(r.amount)) + '">' +
        esc(moneyShort(r.amount)) + '</span>' +
        (co ? '<a class="tit-tr-co" href="' + co + '">' + esc(r.company) + '</a>' : '<span class="tit-tr-co">' + esc(r.company) + '</span>') +
        '<span class="tit-tr-meta">' + esc([place, r.date].filter(Boolean).join(' · ')) + '</span>' +
        '<span class="tit-tr-links">' +
        (jobs ? '<a class="tit-tr-jobs" href="' + jobs + '" target="_blank" rel="noopener nofollow">' +
          (r.jobs_kind === 'board' ? 'See jobs' : 'Search jobs') + '</a>' : '') +
        (href ? '<a class="tit-tr-src" href="' + href + '" target="_blank" rel="noopener nofollow">Source</a>' : '') +
        '<a class="tit-tr-tailor" href="' + trTailorUrl(r.company) + '" target="_blank" rel="noopener">Check my resume for free</a>' +
        '</span></li>';
    });
    h += '</ol>';
    if (list.length > TR_FIRST) {
      h += '<button type="button" class="tit-tr-more" id="tit-tr-more">Show all ' + list.length + ' funded companies</button>';
    }
    geoTopBody.innerHTML = h;
    var more = document.getElementById('tit-tr-more');
    if (more) more.addEventListener('click', function () {
      geoTopBody.querySelectorAll('.tit-tr-item[hidden]').forEach(function (li) { li.hidden = false; });
      more.remove();
    });
  }
  var TR_FIRST = 10;
  // The weekly roundup page (includes/funded_week.php), derived from the API
  // base so no markup byte is spent on it: .../blog/wp-json/talent/v1/ -> .../blog/.
  var TR_WEEK = escUrl(String(TIT.api || '').replace(/wp-json\/.*$/, '') + 'talent-intelligence-tracker/funded-this-week/');
  // The free match check, one UTM scheme (todo#1881 items 1-2). The check
  // reads no company param, so the company rides in utm_content for
  // attribution only, and the button promises nothing company-specific.
  var TR_TAILOR = 'https://asktherecruiter.com/resume-score?utm_source=talent_tracker&amp;utm_medium=cta&amp;utm_campaign=funded-card';
  function trTailorUrl(company) {
    var slug = String(company || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60);
    return TR_TAILOR + (slug ? '&amp;utm_content=' + slug : '');
  }

  // Tapping a place applies it through the SAME controls the region strip,
  // country row and city row use, then drills one level down.
  function applyGeoPlace(btn) {
    var key = btn.getAttribute('data-key') || '';
    if (!geoData) return;
    if (geoData.level === 'region') {
      setRegion(btn.getAttribute('data-codes') || null);
      if (inputs.country) inputs.country.value = '';
      if (inputs.city) inputs.city.value = '';
      geoView = 'country';
    } else if (geoData.level === 'country') {
      setRegion(null);
      if (inputs.city) inputs.city.value = '';
      if (inputs.country) {
        ensureOption(inputs.country, key, countryLabel(key));
        inputs.country.value = key;
      }
      geoView = 'city';
    } else {
      setRegion(null);
      if (inputs.country) inputs.country.value = '';
      if (inputs.city) {
        ensureOption(inputs.city, key, key);
        inputs.city.value = key;
      }
    }
    geoAll = false;
    refresh();
  }

  if (geoBar) {
    geoBar.hidden = false;
    geoViewBtns.forEach(function (b) {
      b.addEventListener('click', function () {
        var v = b.getAttribute('data-view');
        if (!GEO_VIEWS[v] || v === geoView) return;
        geoView = v;
        geoAll = false;
        syncGeoControls();
        writeUrl();
        refreshGeo();
      });
    });
    if (geoPeriodSel) {
      geoPeriodSel.addEventListener('change', function () {
        if (!GEO_PERIODS[geoPeriodSel.value]) return;
        geoPeriod = geoPeriodSel.value;
        writeUrl();
        refreshGeo();
      });
    }
    var geoCopy = document.getElementById('tit-geo-copy');
    var geoCopied = document.getElementById('tit-geo-copied');
    if (geoCopy) {
      geoCopy.addEventListener('click', function () {
        writeUrl();
        var url = location.href;
        var done = function (ok) {
          if (geoCopied) geoCopied.textContent = ok ? 'Link copied' : url;
        };
        try {
          navigator.clipboard.writeText(url).then(function () { done(true); }, function () { done(false); });
        } catch (e) { done(false); }
      });
    }
  }

  if (geoBox) {
    geoBox.addEventListener('click', function (e) {
      var t = e.target && e.target.closest ? e.target : null;
      if (!t) return;
      var sort = t.closest('.tit-geo-sort');
      if (sort) {
        var col = sort.getAttribute('data-col');
        if (!GEO_SORTS[col]) return;
        if (col === geoSort) geoDir = geoDir === 'desc' ? 'asc' : 'desc';
        else { geoSort = col; geoDir = col === 'label' ? 'asc' : 'desc'; }
        paintGeo();
        writeUrl();
        return;
      }
      if (t.closest('.tit-geo-more')) {
        geoAll = !geoAll;
        paintGeo();
        return;
      }
      var place = t.closest('.tit-geo-place');
      if (place) applyGeoPlace(place);
    });
  }

  syncAllPills();
  populateFacets();

  // Last, because it needs the inputs, the region tabs and refresh() to exist.
  // Only fetches when the link actually carried a view; the plain page is
  // already rendered by the server.
  applyUrlState();
  readGeoUrl();
  syncGeoControls();
  syncLooking();
  syncPlace();
  syncCountryButtons();
  syncCityButtons();
  syncBasis();
  if (location.search) refresh(); else refreshGeo(null);
  // AFTER refresh(), because refresh() rewrites the address bar from the
  // filters alone and would drop the `card` this is about to read if it ran
  // first. It sets expandedCard, so every later write keeps it.
  openCardFromUrl();

  // The browser-local surfaces, last: the stars decorate the served cards, the
  // remembered view may need a fetch (only when no shared link already
  // triggered one; afterRowsPaint() covers that path), and the watch chip
  // reveals itself only when storage is real.
  foldUnstated();
  paintWatch();
  if (viewMode === 'table') setView('table', !location.search);
})();
