// Live sign-up submit check (owner-approved test addresses only).
// Usage:
//   node live_signup_submit.mjs <outdir> submit <label=url> <email> <consent,consent> [place] 
//   node live_signup_submit.mjs <outdir> confirm <url> [<url> ...]
// submit: opens the public page, fills the real form, submits ONCE, records the REST response.
// confirm: opens each confirmation link in Chromium and records the final page text.
// Exit 0 = ok, 1 = unexpected response, 3 = could not measure.
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';

const [out, mode, ...args] = process.argv.slice(2);
if (!out || !['submit', 'confirm'].includes(mode)) { console.error('usage: see header'); process.exit(3); }
fs.mkdirSync(out, { recursive: true });
// Whole-string checks (no multiline flag): the workflow validates first, this repeats it.
const EMAIL_RE = /^dak\+[A-Za-z0-9._-]+@dakotta\.com$/;
const URL_RE = /^https:\/\/asktherecruiter\.com\/[A-Za-z0-9\/_.?=&%-]*$/;
if (mode === 'submit' && !EMAIL_RE.test(args[1] || '')) { console.error('refusing non-test address'); process.exit(3); }
if (mode === 'confirm' && (!args.length || !args.every(u => URL_RE.test(u)))) { console.error('confirm links must start with https://asktherecruiter.com/'); process.exit(3); }
const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36';
const browser = await chromium.launch();
const report = [];
let code = 0;

async function pick(page, root, label, query) {
  const combo = root.getByRole('combobox', { name: label }).first();
  if (!(await combo.count())) return false;
  await combo.scrollIntoViewIfNeeded();
  if (query) { await combo.pressSequentially(query, { delay: 40 }); await page.waitForTimeout(1500); }
  else await combo.click();
  await combo.press('ArrowDown');
  await combo.press('Enter');
  return true;
}

if (mode === 'submit') {
  const [target, email, consents, place] = args;
  const label = target.split('=')[0], url = target.slice(target.indexOf('=') + 1);
  const row = { label, url, email, consents };
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, userAgent: UA });
  const page = await ctx.newPage();
  try {
    await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 });
    let form = page.locator('.tit-signup form:visible').first();
    if (!(await form.count())) {
      let opener = page.locator('[data-signup-view] > button').first();
      if (!(await opener.count())) opener = page.getByRole('button', { name: /email|subscribe|updates|alerts|sign up/i }).first();
      if (await opener.count()) { await opener.scrollIntoViewIfNeeded(); await opener.click(); }
      form = page.locator('.tit-signup form:visible').first();
    }
    await form.waitFor({ state: 'visible', timeout: 20000 });
    const needsProfile = /talent|layoff/.test(consents);
    if (needsProfile) {
      row.place = await pick(page, form, /where are you based/i, place || 'Amsterdam');
      row.industry = await pick(page, form, /industry/i, '');
      row.role = await pick(page, form, /role/i, '');
    }
    await form.locator('input[name=email]').fill(email);
    for (const c of consents.split(',')) await form.locator(`input[name=consent][value=${c}]`).check();
    await page.screenshot({ path: path.join(out, `${label}-filled.png`), fullPage: false });
    const waiting = page.waitForResponse(r => /talent\/v1\/signup$/.test(r.url()) && r.request().method() === 'POST', { timeout: 30000 });
    await form.locator('button[type=submit]').click();
    const resp = await waiting;
    row.http = resp.status();
    row.body = await resp.text();
    await page.waitForTimeout(1000);
    row.visible_result = (await form.locator('.tit-signup-result').innerText().catch(() => '')).slice(0, 300);
    await page.screenshot({ path: path.join(out, `${label}-submitted.png`) });
    if (row.http !== 200 || !/requested/.test(row.body)) code = 1;
  } catch (e) { row.error = String(e).slice(0, 400); code = 3; }
  report.push(row);
  await ctx.close();
} else {
  for (const [i, url] of args.entries()) {
    const row = { url: url.replace(/[a-f0-9]{64}/, '<token>') };
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, userAgent: UA });
    const page = await ctx.newPage();
    try {
      await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 });
      row.final = page.url().replace(/[a-f0-9]{64}/, '<token>');
      row.text = (await page.locator('body').innerText()).slice(0, 500);
      await page.screenshot({ path: path.join(out, `confirm-${i}.png`) });
    } catch (e) { row.error = String(e).slice(0, 400); code = 3; }
    report.push(row);
    await ctx.close();
  }
}
await browser.close();
fs.writeFileSync(path.join(out, `report-${mode}.json`), JSON.stringify(report, null, 1));
console.log(JSON.stringify(report, null, 1));
process.exit(code);
