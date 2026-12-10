// Live sign-up form check: real Chromium against the PUBLIC page (bare URL,
// browser UA). Read-only: it types into the place search but never submits.
// Usage: node live_signup_check.mjs <outdir> <label=url> [<label=url> ...]
// Exit 0 = every named place resolved at 1280 and 375; 1 = a check failed;
// 3 = a page could not be measured (UNKNOWN is never a pass).
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';

const [out, ...targets] = process.argv.slice(2);
if (!out || !targets.length) { console.error('need an outdir and at least one label=url'); process.exit(3); }
fs.mkdirSync(out, { recursive: true });
const QUERIES = [['Seattle', /Seattle, Washington, United States/], ['Paris', /Paris, .*France/],
  ['Texas', /Texas, United States/], ['Amsterdam', /Amsterdam, .*Netherlands/],
  ['Rotterdam', /Rotterdam, .*Netherlands/], ['Lyon', /Lyon, .*France/]];
const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36';
const report = [];
let failed = 0, unknown = 0;
const browser = await chromium.launch();
for (const target of targets) {
  const [label, url] = [target.split('=')[0], target.slice(target.indexOf('=') + 1)];
  for (const [width, height] of [[1280, 900], [375, 812]]) {
    const row = { label, width, url, checks: [] };
    const ctx = await browser.newContext({ viewport: { width, height }, userAgent: UA });
    const page = await ctx.newPage();
    try {
      await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 });
      let combo = page.locator('.tit-signup [role=combobox]:visible').first();
      if (!(await combo.count())) {
        let opener = page.locator('[data-signup-view] > button').first();
        if (!(await opener.count())) opener = page.getByRole('button', { name: /email|subscribe|updates|alerts|sign up/i }).first();
        if (await opener.count()) { await opener.scrollIntoViewIfNeeded(); await opener.click(); }
        else row.buttons = await page.locator('button').allInnerTexts();
        combo = page.locator('.tit-signup [role=combobox]:visible').first();
      }
      if (!(await combo.isVisible())) {
        // ALT folds its places picker inside a <details>; open it like a reader would.
        const fold = page.locator('details.alt-digest-places > summary').first();
        if (await fold.count()) { await fold.scrollIntoViewIfNeeded(); await fold.click(); }
      }
      await combo.waitFor({ state: 'visible', timeout: 15000 });
      await combo.scrollIntoViewIfNeeded();
      const listId = await combo.getAttribute('aria-controls');
      for (const [q, want] of QUERIES) {
        await combo.fill('');
        await combo.pressSequentially(q, { delay: 40 });
        let rows = [];
        for (let i = 0; i < 25; i++) {   // up to ~10s: the locations file loads lazily on first input
          await page.waitForTimeout(400);
          rows = await page.locator(`#${listId} > *`).allTextContents();
          if (want.test(rows[0] || '')) break;
        }
        const ok = want.test(rows[0] || '') && rows.length <= 6 && /^Not listed/.test(rows[rows.length - 1] || '');
        row.checks.push({ q, ok, rows });
        if (!ok) failed++;
        if (q === 'Seattle')
          await page.screenshot({ path: path.join(out, `${label}-place-search-${width}.png`) });
      }
      const strong = await page.locator('.tit-signup-consent strong, .alt-digest-lists label strong').count();
      row.consent_bold_labels = strong;
      if (strong < 2) failed++;
      const privacy = await page.locator('.tit-signup, .alt-digest').evaluateAll(els => els.map(e => e.innerText).join('\n'));
      row.privacy_copy_new = /We save your choices and sign-up date/.test(privacy);
      row.privacy_copy_old = /WordPress records your choices/.test(privacy);
      if (!row.privacy_copy_new || row.privacy_copy_old) failed++;
      await page.locator('.tit-signup-consent, .alt-digest-lists').first().scrollIntoViewIfNeeded();
      await page.screenshot({ path: path.join(out, `${label}-consent-${width}.png`) });
      if (label === 'alt') {
        // Validation only: the form is never submitted, so no real sign-up is made.
        await page.reload({ waitUntil: 'networkidle', timeout: 60000 });
        row.validation = await page.evaluate(() => {
          const form = document.querySelector('form.alt-digest-form');
          if (!form) return { error: 'no form' };
          const box = n => form.querySelector(`input[name=alt_list_${n}]`);
          const searches = [...form.querySelectorAll('details.alt-digest-places [role=combobox]')].slice(0, 3);
          const set = (n, v) => { const b = box(n); b.checked = v; b.dispatchEvent(new Event('change', { bubbles: true })); };
          form.querySelector('input[name=alt_email]').value = 'validation-only@example.invalid';
          for (const n of ['layoff', 'talent', 'articles']) set(n, false);
          set('layoff', true);
          const layoff = { required: searches.map(x => x.required), valid: form.checkValidity() };
          set('layoff', false); set('articles', true);
          const blog = { required: searches.map(x => x.required), valid: form.checkValidity() };
          return { searches: searches.length, layoff, blog };
        });
        const v = row.validation;
        const ok = v && v.searches >= 3 && v.layoff.required.every(Boolean) && !v.layoff.valid
          && v.blog.required.every(r => !r) && v.blog.valid;
        row.validation_ok = !!ok;
        if (!ok) failed++;
      }
    } catch (e) {
      row.error = String(e).slice(0, 300);
      row.debug = await page.evaluate(() => ({
        signup: document.querySelectorAll('.tit-signup').length,
        combos: document.querySelectorAll('[role=combobox]').length,
        launchers: document.querySelectorAll('[data-signup-view]').length,
        forms: document.querySelectorAll('form').length,
        digest: !!document.querySelector('#alt-digest'),
        buttons: [...document.querySelectorAll('button')].map(b => b.innerText.trim()).filter(Boolean).slice(0, 12),
      })).catch(() => null);
      unknown++;
    }
    report.push(row);
    await ctx.close();
  }
}
await browser.close();
fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 1));
console.log(JSON.stringify(report.map(r => ({ label: r.label, width: r.width, error: r.error,
  places: r.checks.map(c => `${c.q}:${c.ok ? 'ok' : 'FAIL ' + JSON.stringify(c.rows.slice(0, 2))}`),
  bold: r.consent_bold_labels, privacy_new: r.privacy_copy_new, validation: r.validation_ok })), null, 1));
process.exit(unknown ? 3 : failed ? 1 : 0);
