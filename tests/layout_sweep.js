// The quality pass's layout checks in headless Chromium, at 1280 and 390 px, on a log with a very long furthest run:
//   node tests/layout_sweep.js <base url>
// Prints a JSON list of problems ([] when clean). Run by test_quality_pass.py with IRONMON_AXE=1 or IRONMON_BROWSER=1.
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const TABS = ['play', 'log', 'stats', 'dex', 'mods', 'help'];
const DIALOGS = { ctlDlg: 'openControls()', shareDlg: 'openShare(sel.game,sel.ruleset,sel.run)', cardDlg: 'openCard(logData.rows[0].id)',
  dayDlg: 'openDay()', bkDlg: 'openBackups()', chkDlg: 'openSetupCheck()' };
const closeAll = () => document.querySelectorAll('dialog[open]').forEach(d => d.close());

(async () => {
  const browser = await chromium.launch();
  const found = [];
  try {
    for (const width of [1280, 390]) {
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      const where = { v: 'load' };
      page.on('pageerror', e => found.push(`${width} ${where.v}: script error ${String(e).slice(0, 200)}`));
      // a missing optional module answers 404 (the sandbox has no modules/mods): only server errors count
      page.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) found.push(`${width} ${where.v}: console ${m.text().slice(0, 200)}`); });
      page.on('response', r => { if (r.status() >= 500) found.push(`${width} ${where.v}: HTTP ${r.status()} ${r.url().slice(base.length - 1)}`); });
      await page.goto(base);
      await page.waitForTimeout(1500);
      await page.evaluate(closeAll);
      for (const t of TABS) {
        where.v = 'tab ' + t;
        await page.evaluate(t => tab(t), t);
        await page.waitForTimeout(t === 'stats' ? 1500 : 600);
        const sw = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        if (sw > 1) found.push(`${width} ${where.v}: the page scrolls sideways by ${sw}px`);
      }
      // the Attempt log's Best run tile: a readable value and the level shown whole beside the long name
      where.v = 'best run tile';
      await page.evaluate(() => tab('log'));
      await page.waitForTimeout(800);
      const kpi = await page.evaluate(() => {
        const k = [...document.querySelectorAll('#kpis .kpi')].find(x => /best run/i.test(x.textContent));
        if (!k) return null;
        const svg = k.querySelector('b svg'), lv = k.querySelector('.kpisub .lv'), nm = k.querySelector('.kpisub .nm');
        return { scale: svg ? svg.getBoundingClientRect().height : 0, lv: lv ? lv.textContent : '', lvW: lv ? lv.scrollWidth - lv.clientWidth : 0,
          nmClips: nm ? nm.scrollWidth > nm.clientWidth : false, inside: lv ? lv.getBoundingClientRect().right <= k.getBoundingClientRect().right + 1 : false };
      });
      if (!kpi) found.push(`${width} ${where.v}: no Best run tile`);
      else {
        if (kpi.scale && kpi.scale < 12) found.push(`${width} ${where.v}: the value is drawn ${kpi.scale}px high (unreadable)`);
        if (!/Lv 58/.test(kpi.lv) || kpi.lvW > 0 || !kpi.inside) found.push(`${width} ${where.v}: the level isn't shown whole (${JSON.stringify(kpi)})`);
      }
      // Stats: a long furthest run wraps on the right and never piles the row's left side into one word a line
      where.v = 'stats rows';
      await page.evaluate(() => tab('stats'));
      await page.waitForTimeout(1500);
      // every part of the row but the furthest run (.v) stays within two lines, and nothing runs past the row
      const rows = await page.evaluate(() => [...document.querySelectorAll('#sBest .bar, #sStarters .strow')].map(r => {
        const rr = r.getBoundingClientRect(), lh = parseFloat(getComputedStyle(r).lineHeight) || 20;
        const tall = [...r.children].filter(c => !c.classList.contains('v')).map(c => c.getBoundingClientRect().height).filter(h => h > lh * 2.2);
        return { text: r.textContent.slice(0, 40), tall, over: [...r.children].some(c => c.getBoundingClientRect().right > rr.right + 1) };
      }));
      if (!rows.length) found.push(`${width} ${where.v}: no rows`);
      for (const r of rows) if (r.over || r.tall.length) found.push(`${width} ${where.v}: ${JSON.stringify(r)}`);
      // dialogs: nothing past the dialog's right edge, and each button's label on one line
      await page.evaluate(() => tab('log'));
      await page.waitForTimeout(600);
      for (const [id, open] of Object.entries(DIALOGS)) {
        where.v = 'dialog ' + id;
        await page.evaluate(closeAll);
        await page.evaluate(`(async()=>{await ${open}})()`).catch(e => found.push(`${width} ${where.v}: open failed ${e}`));
        await page.waitForTimeout(700);
        const r = await page.evaluate(id => {
          const d = document.getElementById(id);
          if (!d.open) return { closed: true };
          const dr = d.getBoundingClientRect(), out = [], two = [];
          for (const el of d.querySelectorAll('button, input, .crow2 .bind, .sharecode')) {
            const b = el.getBoundingClientRect();
            if (b.width && b.right > dr.right + 1) out.push((el.id || el.textContent || el.className).trim().slice(0, 30));
          }
          for (const b of d.querySelectorAll('.acts button')) {
            const lh = parseFloat(getComputedStyle(b).lineHeight) || 18;
            if (b.offsetParent && b.clientHeight > lh * 1.9 + 16) two.push(b.textContent.trim());
          }
          return { out, two };
        }, id);
        if (r.closed) { found.push(`${width} ${where.v}: did not open`); continue; }
        if (r.out.length) found.push(`${width} ${where.v}: past the dialog's edge: ${r.out.join(', ')}`);
        if (r.two.length) found.push(`${width} ${where.v}: button label on two lines: ${r.two.join(', ')}`);
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify(found));
})().catch(e => { console.error(e); process.exit(2); });
