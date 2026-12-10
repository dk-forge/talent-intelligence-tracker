// Live check of the ALT Feedback pop-up (todo#3913). Read-only: never submits.
// Usage: node live_feedback_check.mjs <outdir> <url>
// Per viewport (1280, 375): opens the pop-up, checks the X is >= 44x44 and the
// dialog is not marked modal; outside click closes it, Escape closes it, X closes it;
// with text typed an outside click keeps it open. Exit 0 pass, 1 fail, 3 unknown.
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';

const [out, url] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36';
const browser = await chromium.launch();
const report = [];
let code = 0;
for (const [label, width, height] of [['1280', 1280, 900], ['375', 375, 800]]) {
  const row = { viewport: label, url, checks: {} };
  const ctx = await browser.newContext({ viewport: { width, height }, userAgent: UA });
  const page = await ctx.newPage();
  try {
    await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 });
    // The button is shown to a share of visitors: pick a visitor id the page's own rule shows.
    if (!(await page.locator('.alt-roo-btn').count())) {
      const set = await page.evaluate(() => {
        const r = window.AltRooRule; if (!r) return false;
        for (let i = 0; i < 5000; i++) { const id = 'chk' + i; if (r.show(id, Date.now())) { localStorage.setItem(r.KEY, id); return true; } }
        return false;
      });
      row.forced_visitor = set;
      if (set) await page.reload({ waitUntil: 'networkidle', timeout: 60000 });
    }
    // A first-time visitor sees the cookie banner over the button: decline non-essential, as a visitor would.
    const deny = page.locator('.cmplz-btn.cmplz-deny:visible').first();
    if (process.env.KEEP_BANNER !== '1' && await deny.count()) { await deny.click(); row.cookie_banner = 'declined'; await page.waitForTimeout(500); }
    row.keep_banner = process.env.KEEP_BANNER === '1';
    const btn = page.locator('.alt-roo-btn').first();
    row.checks.button_present = (await btn.count()) > 0;
    if (!row.checks.button_present) throw new Error('Feedback button not found');
    const dlg = page.locator('.alt-roo-dialog');
    const open = async () => { await btn.click(); await dlg.waitFor({ state: 'visible', timeout: 5000 }); };
    const outside = async () => page.evaluate(() => { const o = { bubbles: true, cancelable: true, pointerType: 'mouse' }; document.documentElement.dispatchEvent(new PointerEvent('pointerdown', o)); document.documentElement.dispatchEvent(new MouseEvent('mousedown', o)); document.documentElement.dispatchEvent(new MouseEvent('click', o)); });
    const closed = async () => (await dlg.count()) === 0;
    await open();
    await page.screenshot({ path: path.join(out, `feedback-open-${label}.png`) });
    const box = await page.locator('.alt-roo-close').boundingBox();
    row.checks.x_size = box ? `${Math.round(box.width)}x${Math.round(box.height)}` : null;
    row.checks.x_44 = !!box && box.width >= 43.5 && box.height >= 43.5;
    row.checks.not_marked_modal = (await dlg.getAttribute('aria-modal')) === null;
    await outside();
    await page.waitForTimeout(300);
    row.checks.outside_click_closes = await closed();
    row.checks.focus_returned = await page.evaluate(() => document.activeElement && document.activeElement.classList.contains('alt-roo-btn'));
    await open(); await page.keyboard.press('Escape'); await page.waitForTimeout(300);
    row.checks.escape_closes = await closed();
    await open(); await page.locator('.alt-roo-close').click(); await page.waitForTimeout(300);
    row.checks.x_closes = await closed();
    await open(); await page.locator('textarea').fill('draft text'); await outside(); await page.waitForTimeout(300);
    row.checks.draft_kept_on_outside = !(await closed());
    await page.screenshot({ path: path.join(out, `feedback-draft-${label}.png`) });
    await page.locator('.alt-roo-close').click(); await page.waitForTimeout(300);
    row.checks.closed_after_draft_x = await closed();
    const bad = Object.entries(row.checks).filter(([k, v]) => k !== 'x_size' && v !== true).map(([k]) => k);
    if (bad.length) { code = Math.max(code, 1); row.failed = bad; }
  } catch (e) { row.error = String(e).slice(0, 1800); code = 3;
    try {
      row.probe = await page.evaluate(() => { const b = document.querySelector('.alt-roo-btn'); if (!b) return null; const r = b.getBoundingClientRect(); const cs = getComputedStyle(b); const top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return { rect: [r.x, r.y, r.width, r.height].map(Math.round), vis: cs.visibility, disp: cs.display, op: cs.opacity, topEl: top ? (top.id || top.className || top.tagName) : null, vp: [innerWidth, innerHeight] }; });
      await page.screenshot({ path: path.join(out, `feedback-fail-${label}.png`) });
    } catch (_) {} }
  report.push(row);
  await ctx.close();
}
await browser.close();
fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2));
console.log(JSON.stringify(report, null, 2));
process.exit(code);
