// The quality pass's layout checks in headless Chromium, at 1280 and 390 px, on a log with a very long furthest run,
// and one row height in every list (pc-setup#44):
//   node tests/layout_sweep.js <base url>
// Prints a JSON list of problems ([] when clean). Run by test_quality_pass.py with IRONMON_AXE=1 or IRONMON_BROWSER=1.
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const TABS = ['play', 'log', 'stats', 'dex', 'mods', 'help'];
const DIALOGS = { ctlDlg: 'openControls()', shareDlg: 'openShare(sel.game,sel.ruleset,sel.run)', cardDlg: 'openCard(logData.rows[0].id)',
  dayDlg: 'openDay()', bkDlg: 'openBackups()', chkDlg: 'openSetupCheck()' };
const closeAll = () => document.querySelectorAll('dialog[open]').forEach(d => d.close());
// One row height per list (pc-setup#44): [tab or dialog, what, rows, must have rows]. The log the test makes has short
// and very long text (furthest run, who ended it, notes, tags), so a row that grew with its text shows up here.
const LISTS = [
  ['log', 'attempt rows', '#tbl tbody tr:not(.grp)', true], ['log', 'game headings in the log', '#tbl tbody tr.grp', true],
  ['log', 'what ended runs', '#log .bars>.bar', true],
  ['stats', 'best runs', '#sBest .bar', true], ['stats', 'streaks', '#sStreaks .bar', true],
  ['stats', 'starters', '#sStarters .strow', true], ['stats', 'personal bests', '#sRecords tr:not(.pbsplits):not(:first-child)', true],
  ['stats', 'badge splits', '#sRecords tr.pbsplits', false], ['stats', 'every game and mode', '#sProfiles .bar', true],
  ['stats', 'splits by badge', '#sSplits .sprow:not(.sphead)', true],
  ['stats', 'runs', '#sRuns .runrow', false], ['stats', 'friends board', '#sBoard .rectbl tr:not(:first-child)', false],
  ['help', 'help pages', '#helpNav a.hn', true], ['help', 'on this page', '#helpToc a.hn', false],
  ['help:search', 'help search results', '#helpNav a.hn', true],
  ['vodDlg', 'VOD chapters', '#vodList li', true], ['bkDlg', 'backups', '.bklist li', false],
];
// a row's height: a table row's cells inside their borders (a collapsed border shared with the header isn't the row's)
const rowHeights = sel => [...document.querySelectorAll(sel)].filter(r => r.getClientRects().length).map(r => {
  if (getComputedStyle(r).display === 'table-row') return Math.max(...[...r.children].map(c => c.clientHeight));
  return Math.round(r.getBoundingClientRect().height * 4) / 4;
});

(async () => {
  const browser = await chromium.launch({ args: ['--disable-background-networking', '--disable-component-update'] });   // hermetic (pc-setup#25)
  const found = [];
  try {
    for (const width of [1280, 390]) {
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      const where = { v: 'load' };
      page.on('pageerror', e => found.push(`${width} ${where.v}: script error ${String(e).slice(0, 200)}`));
      // a missing optional module answers 404 (the sandbox has no modules/mods): only server errors count
      page.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) found.push(`${width} ${where.v}: console ${m.text().slice(0, 200)}`); });
      page.on('response', r => { if (r.status() >= 500) found.push(`${width} ${where.v}: HTTP ${r.status()} ${r.url().slice(base.length - 1)}`); });
      // hermetic (pc-setup#25): the page talks to the launcher only; anything else is a finding and never leaves the PC
      await page.route(u => !/^(127\.0\.0\.1|localhost)$/.test(u.hostname), r => {
        found.push(`${width} ${where.v}: tried the internet: ${r.request().url().slice(0, 160)}`);
        return r.abort();
      });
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
      // Favorites and nemesis: opening it says what to do and nothing that reads like a refusal, a broken rule names
      // the Pokemon and the fix, and what was typed stays (pc-setup#273)
      where.v = 'picks';
      await page.evaluate(closeAll); await page.evaluate(() => tab('play')); await page.waitForTimeout(600); await page.evaluate(closeAll);
      await page.click('#pEdit');
      const said = await page.textContent('#picks');
      if (!/press Save/.test(said) || /can't|cannot|not allowed/i.test(said)) found.push(`${width} ${where.v}: opens with ${said.slice(0, 300)}`);
      await page.fill('#pf0', 'Ralts'); await page.fill('#pn', 'Ralts'); await page.click('#pSave');
      const why = await page.textContent('#picks .err', { timeout: 5000 }).catch(() => 'nothing');
      if (!/Ralts is both.*change one/.test(why) || await page.inputValue('#pn') !== 'Ralts') found.push(`${width} ${where.v}: a broken rule says ${why}`);
      await page.click('#pCancel');
      await page.evaluate(() => tab('stats')); await page.waitForTimeout(600);
      // Stats: every jump puts its part's heading right under the row, and lights its own chip (Dec 27 2026)
      where.v = 'stats jumps';
      const parts = await page.evaluate(() => S_PARTS.length), chips = await page.$$eval('#sJump [data-part]', l => l.map(b => b.dataset.part));
      if (chips.length !== parts) found.push(`${width} ${where.v}: ${chips.length} chips for ${parts} parts`);
      if (await page.evaluate(() => document.getElementById('sJump').offsetHeight) > 60) found.push(`${width} ${where.v}: the row is more than a line`);
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await page.evaluate(closeAll);   // What's new opens again after a tab change
      for (const id of [...chips].reverse()) {
        await page.click(`#sJump [data-part="${id}"]`);
        await page.waitForTimeout(200);
        const r = await page.evaluate(id => { const nav = document.getElementById('sJump'), n = nav.getBoundingClientRect(), h = sPanel(id).querySelector('h3').getBoundingClientRect(), on = [...nav.querySelectorAll('.on')], c = on[0] && on[0].getBoundingClientRect();
          return { on: on.map(b => b.dataset.part), top: Math.round(h.top - n.bottom), end: innerHeight + scrollY >= document.documentElement.scrollHeight - 2, stuck: Math.round(n.top), low: h.bottom > innerHeight, seen: c && c.left >= n.left - 1 && c.right <= n.right + 1 }; }, id);
        if (r.on.join() !== id || r.stuck !== 0 || r.top < 0 || r.low || (r.top > 60 && !r.end) || !r.seen) found.push(`${width} ${where.v}: ${id} ${JSON.stringify(r)}`);
      }
      // ... and scrolling by hand lights the part you're at
      await page.evaluate(() => scrollTo(0, scrollY + sPanel('sEnds').getBoundingClientRect().top - 60)); await page.waitForTimeout(300);
      const lit = await page.$$eval('#sJump .on', l => l.map(b => b.dataset.part).join());
      if (lit !== 'sEnds') found.push(`${width} ${where.v}: at What ends my runs it lights ${lit}`);
      await page.evaluate(() => scrollTo(0, 0)); await page.waitForTimeout(150);
      if (await page.$('#sJump .on')) found.push(`${width} ${where.v}: lit at the top of the page`);
      // Boss record: the rows you can click stand as far apart as the others
      where.v = 'boss rows';
      const gaps = await page.evaluate(() => { const r = [...document.querySelectorAll('.bosscols>.bar')].map(e => e.getBoundingClientRect()); return r.slice(1).map((b, i) => (Math.abs(b.left - r[i].left) < 2 ? Math.round(b.top - r[i].bottom) : null)).filter(g => g !== null); });
      if (!gaps.length || new Set(gaps).size > 1) found.push(`${width} ${where.v}: uneven ${JSON.stringify(gaps)}`);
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
      // a table makes room for whole words ("Sapphir / e" in the help pages): only a word longer than 24 letters may break
      const halves = sel => page.evaluate(sel => {
        const out = [], rg = document.createRange();
        for (const c of document.querySelectorAll(sel)) {
          if (!c.getClientRects().length) continue;
          const tw = document.createTreeWalker(c, NodeFilter.SHOW_TEXT);
          for (let n = tw.nextNode(); n; n = tw.nextNode()) for (const m of n.data.matchAll(/[\p{L}\d']{2,24}/gu)) {
            rg.setStart(n, m.index); rg.setEnd(n, m.index + m[0].length); const q = [...rg.getClientRects()];
            if (q.length > 1 && q.at(-1).top > q[0].top + q[0].height * 0.6) out.push(m[0]);
          }
        }
        return [...new Set(out)];
      }, sel);
      await page.evaluate(closeAll);
      for (const t of TABS.filter(t => t !== 'help')) {
        await page.evaluate(t => tab(t), t); await page.waitForTimeout(t === 'stats' ? 1500 : 500);
        const w = await halves(`#${t} td, #${t} th`); if (w.length) found.push(`${width} tab ${t}: words broken in two in a table: ${w.join(', ')}`);
      }
      await page.evaluate(() => tab('help')); await page.waitForTimeout(600);
      const pages = await page.evaluate(() => Object.keys((HELP || { pages: {} }).pages));
      if (pages.length < 5) found.push(`${width} help: only ${pages.length} page(s) to read`);
      for (const id of pages) {
        await page.evaluate(id => showHelp(id), id); await page.waitForTimeout(80);
        const w = await halves('#helpBody td, #helpBody th'); if (w.length) found.push(`${width} help page ${id}: words broken in two in a table: ${w.join(', ')}`);
        const by = await page.evaluate(() => { const b = document.getElementById('helpBody').getBoundingClientRect(); return Math.round(Math.max(0, ...[...document.querySelectorAll('#helpBody table')].map(t => Math.max(t.getBoundingClientRect().right - b.right, t.scrollWidth - t.clientWidth - 40)))); });
        if (by > 0) found.push(`${width} help page ${id}: a table is ${by}px too wide`);
      }
      // every row of a list as tall as the others
      for (const [where, what, sel, need] of LISTS) {
        await page.evaluate(closeAll);
        const [t, mode] = where.split(':');
        if (DIALOGS[t] || /Dlg$/.test(t)) {
          await page.evaluate(() => tab('log'));
          await page.waitForTimeout(400);
          await page.evaluate(`(async()=>{await ${DIALOGS[t] || ({ vodDlg: 'openVod()', bkDlg: 'openBackups()' })[t]}})()`).catch(() => {});
        } else {
          await page.evaluate(t => tab(t), t);
          await page.evaluate(mode => { const h = $('helpSearch'); if (h) { h.value = mode === 'search' ? 'the' : ''; h.dispatchEvent(new Event('input')); } }, mode);
        }
        await page.waitForTimeout(t === 'stats' ? 1500 : 700);
        const hs = await page.evaluate(`(${rowHeights})(${JSON.stringify(sel)})`);
        if (hs.length < 2) { if (need) found.push(`${width} ${what}: only ${hs.length} row(s) to compare (${sel})`); continue; }
        if (Math.max(...hs) - Math.min(...hs) > 0.5) found.push(`${width} ${what}: rows of different heights ${JSON.stringify([...new Set(hs)])} (${sel})`);
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify(found));
})().catch(e => { console.error(e); process.exit(2); });
