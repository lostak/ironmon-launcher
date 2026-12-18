// Splits (2026-12-18) in headless Chromium: the Play tab's Splits table while a run is going, the Stats tab's Splits
// panel and the overlay's Splits card, on the log test_splits_ui.py makes (Emerald Kaizo #1-#4 over, #5 going):
//   node tests/splits_sweep.js <launcher url> <overlay url>
// Prints a JSON list of problems ([] when clean). Run by test_splits_ui.py with IRONMON_BROWSER=1 (or IRONMON_AXE=1).
const { chromium } = require('playwright');
const [base, ov] = process.argv.slice(2);
const closeAll = () => document.querySelectorAll('dialog[open]').forEach(d => d.close());
const same = hs => hs.length > 1 && Math.max(...hs) - Math.min(...hs) <= 0.5;

(async () => {
  const browser = await chromium.launch({ args: ['--disable-background-networking', '--disable-component-update'] });
  const found = [];
  const bad = (w, what, v) => found.push(`${w} ${what}${v === undefined ? '' : ': ' + JSON.stringify(v)}`);
  try {
    // a desktop window, a Pixel 10 (412 x 923) and a small phone
    for (const [width, height] of [[1280, 900], [412, 923], [390, 844]]) {
      const page = await browser.newPage({ viewport: { width, height } });
      page.on('pageerror', e => bad(width, 'script error', String(e).slice(0, 200)));
      page.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) bad(width, 'console', m.text().slice(0, 200)); });
      await page.route(u => !/^(127\.0\.0\.1|localhost)$/.test(u.hostname), r => { bad(width, 'tried the internet', r.request().url()); return r.abort(); });
      await page.goto(base);
      await page.evaluate(() => localStorage.clear());
      await page.reload();
      await page.waitForTimeout(1800);
      await page.evaluate(closeAll);
      await page.evaluate(() => tab('play'));
      await page.waitForSelector('#splitsBox:not([hidden]) tbody tr', { timeout: 15000 }).catch(() => bad(width, 'play: no Splits table'));
      const play = () => page.evaluate(() => {
        const box = document.getElementById('splitsBox'), rows = [...box.querySelectorAll('tbody tr')];
        return { open: !!box.querySelector('details[open]'), n: rows.length, vs: (box.querySelector('#spVs') || {}).value,
          heights: rows.map(r => Math.round(r.getBoundingClientRect().height * 4) / 4),
          cls: rows.map(r => r.className), d: rows.map(r => r.querySelector('td.d').textContent),
          seg: rows.map(r => r.querySelector('td.seg').textContent),
          right: Math.max(...[...box.querySelectorAll('td,th,summary,select')].map(e => e.getBoundingClientRect().right)),
          vw: document.documentElement.clientWidth,
          sideways: document.documentElement.scrollWidth - document.documentElement.clientWidth,
          stored: localStorage.getItem('ironmon.splitVs'), summary: (box.querySelector('summary .rec') || {}).textContent };
      });
      let p = await play();
      if (p.n !== 5) bad(width, 'play: rows', p.n);
      if (!same(p.heights)) bad(width, 'play: rows of different heights', p.heights);
      if (p.right > p.vw + 0.5 || p.sideways > 1) bad(width, 'play: past the window', { right: p.right, vw: p.vw, sideways: p.sideways });
      if (p.vs !== 'pb' || p.d[0] !== '−4:10' || p.d[1] !== '−1:40' || p.summary !== '−1:40') bad(width, 'play: deltas against the PB run', p);
      if (JSON.stringify(p.cls) !== JSON.stringify(['gold', '', 'cur', 'up', 'up'])) bad(width, 'play: row kinds', p.cls);
      if (p.seg[0] !== '7:30' || p.seg[2] !== '10:00') bad(width, 'play: segments', p.seg);
      // Compare with: the sum of best puts badge 2 behind; the pick survives Ctrl+R (data refresh) and a reload
      await page.selectOption('#spVs', 'sob');
      await page.waitForTimeout(300);
      p = await play();
      if (p.d[1] !== '+1:40' || p.stored !== 'sob' || p.summary !== '+1:40') bad(width, 'play: sum of best', p);
      await page.evaluate(() => document.activeElement && document.activeElement.blur());
      await page.keyboard.press('F5');
      await page.waitForTimeout(1500);
      p = await play();
      if (p.vs !== 'sob' || p.d[1] !== '+1:40') bad(width, 'play: after F5', p);
      await page.reload();
      await page.waitForTimeout(1800);
      await page.evaluate(closeAll);
      await page.waitForSelector('#splitsBox:not([hidden]) tbody tr', { timeout: 15000 }).catch(() => {});
      p = await play();
      if (p.vs !== 'sob') bad(width, 'play: the pick is forgotten after a reload', p.vs);
      // folding it away is remembered too
      await page.click('#splitsBox summary');
      await page.waitForTimeout(200);
      p = await play();
      if (p.open) bad(width, 'play: Splits did not fold away');
      await page.reload();
      await page.waitForTimeout(1800);
      await page.evaluate(closeAll);
      p = await play();
      if (p.open) bad(width, 'play: folded Splits opened again after a reload');
      await page.click('#splitsBox summary');
      await page.selectOption('#spVs', 'pb');

      // Stats tab: the panel's rows are one height (a card each on a phone), nothing runs past the panel
      await page.evaluate(() => tab('stats'));
      await page.waitForTimeout(1800);
      await page.evaluate(closeAll);
      const st = await page.evaluate(() => {
        const el = document.getElementById('sSplits'), pr = el.getBoundingClientRect();
        const rows = [...el.querySelectorAll('.sprow:not(.sphead)')];
        const over = [...el.querySelectorAll('.sprow span, .sptile, .spstrip')].filter(e => e.getBoundingClientRect().right > pr.right + 1)
          .map(e => e.textContent.slice(0, 20));
        const cut = rows.flatMap(r => [...r.children].filter(c => c.scrollWidth > c.clientWidth + 1).map(c => c.textContent.slice(0, 24)));
        return { n: rows.length, heights: rows.map(r => Math.round(r.getBoundingClientRect().height * 4) / 4), over, cut,
          tiles: [...el.querySelectorAll('.sptile b')].map(b => b.textContent),
          sideways: document.documentElement.scrollWidth - document.documentElement.clientWidth };
      });
      if (st.n !== 5) bad(width, 'stats: rows', st.n);
      if (!same(st.heights)) bad(width, 'stats: rows of different heights', st.heights);
      if (st.over.length) bad(width, 'stats: past the panel', st.over);
      if (st.cut.length) bad(width, 'stats: a number cut off', st.cut);
      if (st.sideways > 1) bad(width, 'stats: the page scrolls sideways', st.sideways);
      if (JSON.stringify(st.tiles) !== JSON.stringify(['0:55:50', '1:00:00', '4:10', '1:00:00'])) bad(width, 'stats: tiles', st.tiles);
      await page.click('#sSplits .sprow:nth-child(4) .spn');      // Wattson's best segment: #3's run card
      await page.waitForTimeout(800);
      const card = await page.evaluate(() => { const d = document.getElementById('cardDlg'); return d && d.open && cardRec ? cardRec.attempt : null; });
      if (card !== 3) bad(width, 'stats: #3 did not open its run card', card);
      await page.evaluate(closeAll);
      await page.close();
    }

    // the overlay's Splits card in its 560 x 440 Browser Source
    for (const [q, want] of [['', '−1:40'], ['&vs=sob', '+1:40']]) {
      const page = await browser.newPage({ viewport: { width: 560, height: 440 } });
      page.on('pageerror', e => bad('overlay', 'script error', String(e).slice(0, 200)));
      await page.goto(`${ov}?bg=transparent&show=splits${q}`);
      await page.waitForTimeout(1200);
      const o = await page.evaluate(() => {
        const c = document.getElementById('card'), rows = [...c.querySelectorAll('.srw')];
        return { bottom: c.getBoundingClientRect().bottom, right: c.getBoundingClientRect().right, n: rows.length,
          heights: rows.map(r => r.getBoundingClientRect().height), cls: rows.map(r => r.className.replace('srw', '').trim()),
          d: rows.map(r => r.querySelector('.d').textContent.trim()),
          cut: rows.filter(r => [...r.children].some(x => x.scrollWidth > x.clientWidth + 1 && !x.classList.contains('bn'))).length };
      });
      if (o.bottom + 6 > 440.5 || o.right + 6 > 560.5) bad('overlay' + q, 'card past its Browser Source', o);
      if (o.n !== 8 || !same(o.heights)) bad('overlay' + q, 'rows', o);
      if (o.cls[0] !== 'gold' || o.cls[2] !== 'cur' || o.cut) bad('overlay' + q, 'row kinds', o);
      if (o.d[1] !== want) bad('overlay' + q, 'badge 2', o.d);
      await page.close();
    }
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify(found));
})().catch(e => { console.error(e); process.exit(2); });
