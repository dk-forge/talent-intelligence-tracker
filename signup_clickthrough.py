#!/usr/bin/env python3
"""Click through the live Talent Intelligence Tracker sign-up pop-up like a reader and fail on what breaks (todo#3906).

Drives the RENDERED page in real Chrome: opens the "Email digest" pop-up, types a
country that is only reachable through the search box, picks an industry and a role,
ticks a list, fills an address, and presses Submit. The submit is intercepted in the
page and its field values recorded; NOTHING is sent. Also closes the pop-up with the
X, Escape and a click outside it, and checks the honeypot and horizontal overflow at
1280 and 375.

Exit 0 = all PASS, 2 = something FAILS, 3 = could not run (UNKNOWN, never a pass).
https on asktherecruiter.com only.   PROBE_URL overrides the page.
"""
import json
import os
import sys
import time
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cdp import Browser, CDPError, CDPUnavailable  # noqa: E402

URL = os.environ.get('PROBE_URL') or 'https://asktherecruiter.com/blog/talent-intelligence-tracker/'
_u = urlparse(URL)
if _u.scheme != 'https' or _u.hostname not in ('asktherecruiter.com', 'www.asktherecruiter.com') or _u.port not in (None, 443):
    sys.exit('refusing %r: https on asktherecruiter.com only' % URL)

LAUNCH = '#alt-digest button'
DIALOG = '#alt-digest-dialog'
FORM = DIALOG + ' form[data-endpoint]'

# Capture the submit in the page and stop it before the page's own handler: nothing leaves the browser.
CAPTURE = r"""
(function () {
  window.__submitted = null;
  window.__sent = [];
  var of = window.fetch;
  window.fetch = function (u, o) { var m = ((o && o.method) || (u && u.method) || 'GET').toUpperCase(); if (m !== 'GET' && m !== 'HEAD') window.__sent.push('fetch ' + m); return of.apply(this, arguments); };
  var ox = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (m) { if (String(m).toUpperCase() !== 'GET') window.__sent.push('xhr ' + m); return ox.apply(this, arguments); };
  if (navigator.sendBeacon) { navigator.sendBeacon = function () { window.__sent.push('beacon'); return true; }; }
  var f = document.querySelector('%s');
  if (!f) return 0;
  f.addEventListener('submit', function (e) {
    e.preventDefault(); e.stopImmediatePropagation();
    var o = {}; new FormData(f).forEach(function (v, k) { o[k] = (o[k] === undefined ? v : [].concat(o[k], v)); });
    o.__places = [].slice.call(f.querySelectorAll('[data-picker=places] select')).map(function (s) { return s.value; });
    o.__industry = (f.querySelector('[data-picker=industry] select') || {}).value;
    o.__role = (f.querySelector('[data-picker=role] select') || {}).value;
    window.__submitted = o;
  }, true);
  return 1;
})()
""" % FORM


def js(b, expr):
    return b.eval_js(expr)


def wait_for(b, expr, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        if js(b, expr):
            return True
        time.sleep(0.4)
    return False


def type_into(b, selector, text):
    ok = js(b, "(function(){var e=document.querySelector(%s);if(!e)return false;e.scrollIntoView({block:'center'});e.focus();e.select&&e.select();return true;})()" % json.dumps(selector))
    if not ok:
        return False
    try:
        b.call('Emulation.setFocusEmulationEnabled', {'enabled': True})
    except CDPError:
        pass
    b.call('Input.insertText', {'text': text})
    time.sleep(0.5)
    if js(b, "document.querySelector(%s).value===''" % json.dumps(selector)):
        js(b, "(function(){var e=document.querySelector(%s);e.value=%s;e.dispatchEvent(new Event('input',{bubbles:true}));})()" % (json.dumps(selector), json.dumps(text)))
        print('INFO typing fell back to value+input event for', selector)
        time.sleep(0.5)
    return True


def pick(b, list_selector, want=None, wait=10):
    end = time.time() + wait
    last = None
    while time.time() < end:
        last = js(b, """(function(){var l=document.querySelector(%s);if(!l||l.hidden)return null;
          var items=[].slice.call(l.querySelectorAll('li[role=option]'));
          var w=%s;var it=items.find(function(i){return !w||i.textContent.toLowerCase().indexOf(w)>=0;});
          if(!it)return JSON.stringify({options:items.map(function(i){return i.textContent.trim().slice(0,40);}).slice(0,6)});
          var t=it.textContent.trim();it.click();return JSON.stringify({picked:t});})()""" % (json.dumps(list_selector), json.dumps((want or '').lower())))
        if last and 'picked' in last:
            return last
        time.sleep(0.5)
    return last


def open_dialog(b):
    # Click the first launcher button that is actually visible (the page can hold more than one).
    js(b, """(function(){var bs=[].slice.call(document.querySelectorAll('%s'));
      var v=bs.filter(function(x){return x.getClientRects().length;})[0]||bs[0];
      if(v){v.scrollIntoView({block:'center'});v.click();}})()""" % LAUNCH)
    ok = wait_for(b, "!!document.querySelector('%s[open] form[data-endpoint]')" % DIALOG, 12)
    if not ok:
        print('DIAG', js(b, """JSON.stringify({buttons:document.querySelectorAll('%s').length,
          dialogs:document.querySelectorAll('dialog').length,
          status:[].slice.call(document.querySelectorAll('[data-signup-view] [role=status]')).map(function(e){return e.textContent;}),
          ids:[].slice.call(document.querySelectorAll('[data-signup-view]')).map(function(e){return e.id;}),
          title:document.title,ready:document.readyState})""" % LAUNCH))
    if not ok:
        js(b, """(function(){var u=document.querySelector('[data-signup-view]').dataset.signupView;window.__diag='pending';
          fetch(u,{credentials:'same-origin'}).then(function(r){return r.text().then(function(t){window.__diag=JSON.stringify({url:u,status:r.status,ct:r.headers.get('content-type'),head:t.slice(0,160)});});}).catch(function(e){window.__diag=JSON.stringify({url:u,err:String(e)});});})()""")
        wait_for(b, "window.__diag&&window.__diag!=='pending'", 10)
        diag = js(b, 'window.__diag') or ''
        print('DIAG-FETCH', diag)
        if '"status":403' in diag and 'Just a moment' in diag:
            raise Challenged('Cloudflare challenged the form request (403)')
    return ok


def is_open(b):
    return bool(js(b, "!!document.querySelector('%s[open]')" % DIALOG))


def press_escape(b):
    for kind in ('keyDown', 'keyUp'):
        b.call('Input.dispatchKeyEvent', {'type': kind, 'key': 'Escape', 'code': 'Escape', 'windowsVirtualKeyCode': 27})
    time.sleep(0.5)


class Challenged(Exception):
    pass


def challenged(b):
    return bool(js(b, "/just a moment|attention required/i.test(document.title)"))


def run(b, width, results):
    def check(name, ok, detail=''):
        results.append((bool(ok), '%s @%d: %s %s' % ('PASS' if ok else 'FAIL', width, name, detail)))

    b.resize(width, 900)
    b.navigate(URL)
    wait_for(b, "document.readyState==='complete'&&document.querySelectorAll('%s').length>0" % LAUNCH, 15)
    if challenged(b):
        raise Challenged('Cloudflare interstitial on the page at %d' % width)
    launcher = js(b, "document.querySelectorAll('%s').length" % LAUNCH)
    check('Email digest launcher is on the page', launcher, 'launchers=%s' % launcher)
    if not launcher:
        return
    check('pop-up opens with the form', open_dialog(b))
    if not is_open(b):
        return

    # Close paths: X, Escape, click outside. Each must close it, and it must reopen after.
    js(b, "document.querySelector('%s [aria-label=Close]').click()" % DIALOG)
    time.sleep(0.5)
    check('X closes the pop-up', not is_open(b))
    check('pop-up reopens after X', open_dialog(b))
    press_escape(b)
    check('Escape closes the pop-up', not is_open(b))
    check('pop-up reopens after Escape', open_dialog(b))
    js(b, "(function(){var d=document.querySelector('%s');d.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));d.click();})()" % DIALOG)
    time.sleep(0.5)
    check('click outside closes the pop-up', not is_open(b))
    check('pop-up reopens after outside click', open_dialog(b))
    if not is_open(b):
        return

    check('form capture installed', js(b, CAPTURE))
    pid = js(b, "document.querySelector('%s [data-picker=places] select').id" % FORM)
    check('type Germany in the place box', type_into(b, '#%s-search' % pid, 'Germany'))
    res = pick(b, '#%s-results' % pid, 'germany')
    check('pick Germany from the results', res and 'picked' in res, res or 'no list')
    check('place value is stored', js(b, "document.querySelector('%s [data-picker=places] select').value" % FORM))

    for kind in ('industry', 'role'):
        sid = js(b, "document.querySelector('%s [data-picker=%s] select').id" % (FORM, kind))
        count = js(b, "document.querySelector('%s [data-picker=%s] select').options.length" % (FORM, kind))
        check('%s list is not empty' % kind, count is not None and count > 3, 'options=%s' % count)
        first = js(b, "(function(){var o=[].slice.call(document.querySelector('%s [data-picker=%s] select').options).filter(function(x){return x.value&&x.value!=='other';});return o.length?o[0].textContent.trim():null;})()" % (FORM, kind))
        if first:
            type_into(b, '#%s-search' % sid, first[:4])
            res = pick(b, '#%s-results' % sid)
            v = js(b, "document.querySelector('%s [data-picker=%s] select').value" % (FORM, kind))
            check('pick a %s' % kind, v, 'picked=%s value=%r' % (res, v))

    js(b, "(function(){var c=document.querySelector('%s [name=consent]');if(c&&!c.checked)c.click();})()" % FORM)
    check('a list can be ticked', js(b, "!!document.querySelector('%s [name=consent]:checked')" % FORM))
    js(b, "(function(){var e=document.querySelector('%s [name=email]');e.scrollIntoView({block:'center'});e.focus();})()" % FORM)
    b.call('Input.insertText', {'text': 'clickthrough-test@example.invalid'})
    # Visible to a reader = the field or its label has a real rendered box that is on screen, not
    # clipped away and not transparent. aria-hidden does not hide anything from a sighted reader.
    hp = js(b, """(function(){var h=document.querySelector('%s [name=website]');if(!h)return 'absent';
      function shown(n){if(!n)return false;var r=n.getBoundingClientRect(),c=getComputedStyle(n);
        return r.width>2&&r.height>2&&r.right>0&&r.bottom>0&&r.left<innerWidth&&c.visibility!=='hidden'&&c.display!=='none'&&parseFloat(c.opacity)>0.05&&!(c.clip&&c.clip!=='auto'&&/rect\\(0/.test(c.clip));}
      var lab=h.labels&&h.labels[0];
      function clipped(n){for(var a=n.parentElement;a&&a.tagName!=='FORM';a=a.parentElement){var c=getComputedStyle(a),r=a.getBoundingClientRect();
        if(c.clipPath&&c.clipPath!=='none'&&/inset\\(\\s*(50|100)%%/.test(c.clipPath))return true;
        if((r.width<=2||r.height<=2)&&c.overflow!=='visible')return true;}return false;}
      var vis=(shown(h)||shown(lab))&&!clipped(h);
      return JSON.stringify({visibleToReaders:vis,value:h.value});})()""" % FORM)
    hpj = json.loads(hp) if hp not in ('absent', None) else None
    check('honeypot is empty', hpj is not None and hpj['value'] == '', hp)
    check('honeypot is not visible to readers', hpj is not None and hpj['visibleToReaders'] is False, hp)

    js(b, "document.querySelector('%s [type=submit]').click()" % FORM)
    time.sleep(0.8)
    sub = js(b, "JSON.stringify(window.__submitted)")
    subj = json.loads(sub) if sub and sub != 'null' else None
    check('Submit reaches the form handler', subj is not None, 'blocked by validation' if subj is None else '')
    sent = js(b, "JSON.stringify(window.__sent||['guard missing'])")
    check('nothing was sent (no POST fetch, XHR or beacon)', sent == '[]', sent)
    if subj:
        check('submitted place, industry, role and list are present',
              bool(subj.get('__places')) and bool(subj['__places'][0]) and bool(subj.get('__industry')) and bool(subj.get('__role')) and bool(subj.get('consent')),
              json.dumps({k: subj.get(k) for k in ('__places', '__industry', '__role', 'consent')}))
        check('honeypot submitted empty', subj.get('website', '') == '')
    else:
        invalid = js(b, "JSON.stringify([].slice.call(document.querySelectorAll('%s :invalid')).map(function(e){return e.name||e.id}).slice(0,6))" % FORM)
        results.append((True, 'INFO validation blocked on: %s' % invalid))
    over = js(b, "document.documentElement.scrollWidth-document.documentElement.clientWidth")
    check('no horizontal overflow', over is not None and over <= 1, 'overflow=%s' % over)


def main():
    results = []
    try:
        with Browser(width=1280, height=900) as b:
            for w in (1280, 375):
                run(b, w, results)
    except Challenged as exc:
        print('UNKNOWN: the runner was challenged by Cloudflare, nothing proven: %s' % exc)
        return 3
    except (CDPUnavailable, CDPError) as exc:
        print('UNKNOWN: could not run: %s' % exc)
        return 3
    for _, line in results:
        print(line)
    bad = [line for ok, line in results if not ok]
    print('RESULT %d checks, %d FAIL' % (len(results), len(bad)))
    return 2 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
