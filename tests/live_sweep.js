// Stream sessions (2026-12-18) in headless Chromium: the Play tab's Session panel (Start with Enter, the clock, Take a
// break / I'm back, F5, the break reminder's bar and Snooze, Recap, End and its recap, Copy, the sessions before, VOD
// chapters) and the overlay's Session card, on the log test_live_session.py makes, with two sessions already kept:
//   node tests/live_sweep.js <launcher url> <overlay url> <S0> <tracker events file>
// New attempts are played by appending tracker events to the events file, as the tracker does.
// Prints a JSON list of problems ([] when clean). Run by test_live_session.py with IRONMON_BROWSER=1 (or IRONMON_AXE=1).
const fs = require('fs');
const { chromium } = require('playwright');
const [base, ov, s0, eventsFile] = process.argv.slice(2);
const closeAll = () => document.querySelectorAll('dialog[open]').forEach(d => d.close());
// a heading's words, in the page: the pixel font draws them as an SVG labelled with them
const WORDS = () => { window.words = e => !e ? '' : [...e.childNodes].map(c => c.nodeType === 3 ? c.textContent : c.classList && c.classList.contains('pix') ? c.getAttribute('aria-label') : c.textContent).join(''); };
const same = hs => hs.length > 1 && Math.max(...hs) - Math.min(...hs) <= 0.5;
const play = ev => fs.appendFileSync(eventsFile, JSON.stringify({ profile: 'emerald-kaizo', t: Math.floor(Date.now() / 1000), ...ev }) + '\n');
const LONG = 'Road to the Elite Four with a title long enough to run past any phone';

(async () => {
  const browser = await chromium.launch({ args: ['--disable-background-networking', '--disable-component-update'] });
  const found = [];
  const bad = (w, what, v) => found.push(`${w} ${what}${v === undefined ? '' : ': ' + JSON.stringify(v)}`);
  try {
    let n = 20;
    // a desktop window, a Pixel 10 (412 x 923) and a small phone
    for (const [width, height] of [[1280, 900], [412, 923], [390, 844]]) {
      const ctx = await browser.newContext({ viewport: { width, height }, permissions: ['clipboard-read', 'clipboard-write'] });
      await ctx.addInitScript(WORDS);
      const page = await ctx.newPage();
      page.on('pageerror', e => bad(width, 'script error', String(e).slice(0, 200)));
      page.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) bad(width, 'console', m.text().slice(0, 200)); });
      await page.route(u => !/^(127\.0\.0\.1|localhost)$/.test(u.hostname), r => { bad(width, 'tried the internet', r.request().url()); return r.abort(); });
      await page.goto(base);
      await page.evaluate(() => localStorage.clear());
      await page.reload();
      await page.waitForTimeout(1800);
      await page.evaluate(closeAll);
      await page.evaluate(() => tab('play'));
      await page.waitForSelector('#lvStart', { timeout: 15000 }).catch(() => bad(width, 'no Start session button'));
      const panel = () => page.evaluate(() => {
        const el = document.getElementById('live'), pr = el.getBoundingClientRect(), vw = document.documentElement.clientWidth;
        const q = s => [...el.querySelectorAll(s)];
        const h = e => Math.round(e.getBoundingClientRect().height * 4) / 4;
        return { state: (el.querySelector('.lstate') || {}).textContent || '', clock: (el.querySelector('#lvClock') || {}).textContent || '',
          title: words(el.querySelector('h3')), brk: el.classList.contains('brk'),
          facts: q('.lfacts > div').map(d => d.textContent), factH: q('.lfacts > div').map(h), lineH: q('.lline').map(h),
          active: document.activeElement && document.activeElement.id,
          over: q('*:not(option)').filter(e => e.getBoundingClientRect().right > pr.right + 1 || e.getBoundingClientRect().left < pr.left - 1)
            .map(e => (e.id || e.className || e.tagName) + ''),
          cut: q('.lfacts b, .lacts button').filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.textContent),
          panel: { left: pr.left, right: pr.right, vw }, sideways: document.documentElement.scrollWidth - vw };
      });
      const fits = (p, what) => {
        if (p.panel.left < -0.5 || p.panel.right > p.panel.vw + 0.5 || p.sideways > 1) bad(width, what + ': past the window', p.panel);
        if (p.over.length) bad(width, what + ': past the panel', p.over.slice(0, 6));
        if (p.cut.length) bad(width, what + ': cut off', p.cut);
      };
      await page.evaluate(() => fetch('/api/livesession', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"action":"discard"}' }));
      await page.evaluate(() => loadLive());
      await page.waitForTimeout(300);
      let p = await panel();
      fits(p, 'not started');
      if (!(await page.$('#lvPast'))) bad(width, 'no Past sessions button with two sessions kept');

      // Start: a title, a 30-minute reminder, Enter in the title starts it (and Esc, Ctrl+F stay the page's)
      await page.click('#lvTitle');
      await page.keyboard.type('Road to 4 badges');
      await page.keyboard.press('Control+a');
      await page.keyboard.press('Control+x');
      if ((await page.inputValue('#lvTitle')) !== '') bad(width, 'cut did not empty the title');
      await page.keyboard.press('Control+v');
      await page.selectOption('#lvEvery', '30');
      await page.click('#lvTitle');
      await page.keyboard.press('End');
      await page.keyboard.press('Enter');
      await page.waitForSelector('#lvClock', { timeout: 5000 }).catch(() => bad(width, 'Enter did not start the session'));
      p = await panel();
      if (p.state !== 'LIVE' || !p.title.includes('Road to 4 badges')) bad(width, 'started', { state: p.state, title: p.title });
      if (p.active !== 'lvBreak') bad(width, 'focus after Start', p.active);
      if ((await page.evaluate(() => localStorage.getItem('ironmon.liveEvery'))) !== '30') bad(width, 'the reminder pick is not remembered');
      if (JSON.stringify(p.facts) !== JSON.stringify(['0Attempts', '0Deaths', '0Boss wins', '0mPlayed'])) bad(width, 'fresh facts', p.facts);
      if (!same(p.factH)) bad(width, 'fact tiles of different heights', p.factH);
      fits(p, 'live');
      const c1 = p.clock;
      await page.waitForTimeout(2100);
      p = await panel();
      if (p.clock === c1 || !/^0:00:0\d$/.test(p.clock)) bad(width, 'the clock does not tick', [c1, p.clock]);
      // F5 keeps it going
      await page.evaluate(() => document.activeElement && document.activeElement.blur());
      await page.keyboard.press('F5');
      await page.waitForTimeout(1800);
      await page.evaluate(closeAll);
      await page.waitForSelector('#lvClock', { timeout: 5000 }).catch(() => {});
      p = await panel();
      if (p.state !== 'LIVE' || !p.title.includes('Road to 4 badges')) bad(width, 'after F5', { title: p.title, html: await page.evaluate(() => document.getElementById('live').innerHTML.slice(0, 300) + ' tab:' + document.querySelector('.tab.on, [aria-selected=true]')?.textContent) });

      // Take a break / I'm back
      await page.click('#lvBreak');
      await page.waitForSelector('#lvBack', { timeout: 5000 }).catch(() => bad(width, 'no I\'m back button'));
      p = await panel();
      if (p.state !== 'BRB' || !p.brk || p.active !== 'lvBack' || !p.title.startsWith('On a break')) bad(width, 'on a break', p);
      fits(p, 'on a break');
      await page.click('#lvBack');
      await page.waitForSelector('#lvBreak', { timeout: 5000 }).catch(() => {});
      p = await panel();
      if (p.state !== 'LIVE' || p.brk) bad(width, 'back from the break', p.state);

      // the tracker plays an attempt: it counts on the panel at the next refresh
      const att = n++;
      play({ attempt: att, type: 'status', badges: 0, playtime: 20, lead: { species: 'Torchic', level: 5 }, location: 'Route 101' });
      play({ attempt: att, type: 'game_over', result: 'lost', playtime: 300, location: 'Route 102',
        battle: { wild: true, enemy: { species: 'Poochyena', level: 4 } } });
      for (let k = 0; k < 25; k++) {   // the tracker's file is read on the server's own clock: up to 5 s on a busy PC
        await page.evaluate(() => loadLive()); await page.waitForTimeout(200);
        p = await panel();
        if (p.facts[0] === '1Attempts' && p.facts[1] === '1Deaths') break;
      }
      if (p.facts[0] !== '1Attempts' || p.facts[1] !== '1Deaths') bad(width, 'an attempt played', p.facts);

      // long content and the reminder falling due (the panel's data, made longer): one height a row, nothing past
      // the panel; the bar over the page, then Snooze (on the real server) puts it away
      await page.route('**/api/livesession', async r => {
        if (r.request().method() !== 'GET') return r.continue();
        const res = await r.fetch(), d = await res.json(), c = d.current;
        if (c) {
          const g = c.generated;
          Object.assign(c, { title: LONG, reminder: { every: 30, since: g - 1900, at: g - 100, due: true, snoozed: false },
            killers: [{ name: 'Leader Flannery of the Lavaridge Town Gym', count: 3 }, { name: 'Wild Geodude', count: 2 }],
            deathsBy: [{ id: 'boss', label: 'Big fights', count: 3 }, { id: 'trainer', label: 'Trainers', count: 2 }, { id: 'wild', label: 'Wild Pokemon', count: 1 }, { id: 'unknown', label: 'Not recorded', count: 1 }],
            pbs: [{ gameName: 'Emerald', rulesetName: 'Kaizo', records: [{ id: 'furthest', label: 'Furthest run', text: '8 badges · Champion Wallace · Lv 58' }] }],
            strip: Array.from({ length: 40 }, (_, i) => ({ id: 'x' + i, n: i + 1, status: i % 5 ? 'Died' : 'Reset', badges: i % 9, best: i === 8 })),
            attempts: 123, deaths: 99, bossWins: 456, playTime: 36000 });
        }
        return r.fulfill({ response: res, json: d });
      });
      await page.evaluate(() => loadLive());
      await page.waitForSelector('#breakBanner:not([hidden]) #bbSnooze', { timeout: 5000 }).catch(() => bad(width, 'the reminder bar did not show'));
      p = await panel();
      fits(p, 'long content');
      if (!same(p.factH)) bad(width, 'long: fact tiles of different heights', p.factH);
      if (!same(p.lineH)) bad(width, 'long: rows of different heights', p.lineH);
      const bar = await page.evaluate(() => { const b = document.getElementById('breakBanner'), r = b.getBoundingClientRect();
        return { text: b.textContent, left: r.left, right: r.right, top: r.top, vw: document.documentElement.clientWidth,
          sideways: document.documentElement.scrollWidth - document.documentElement.clientWidth }; });
      if (!bar.text.includes('Time for a break.') || bar.left < -0.5 || bar.right > bar.vw + 0.5 || bar.sideways > 1) bad(width, 'the reminder bar', bar);
      await page.unroute('**/api/livesession');
      await page.click('#bbSnooze');
      await page.waitForTimeout(500);
      if (!(await page.evaluate(() => document.getElementById('breakBanner').hidden))) bad(width, 'Snooze did not put the bar away');
      p = await panel();
      if (p.title.includes(LONG)) bad(width, 'the made-up data stayed after Snooze');

      // Recap so far: a dialog Esc closes
      await page.click('#lvRecap');
      await page.waitForSelector('#lsDlg[open]', { timeout: 5000 }).catch(() => bad(width, 'Recap did not open'));
      const t0 = await page.evaluate(() => words(document.getElementById('lsTitle')));
      if (!t0.startsWith('This session so far')) bad(width, 'recap title', t0);
      await page.keyboard.press('Escape');
      if (await page.evaluate(() => document.getElementById('lsDlg').open)) bad(width, 'Esc did not close the recap');

      // End: twice (the second press confirms), then the recap opens with the attempt, Copy, the sessions before
      await page.click('#lvEnd');
      await page.waitForTimeout(150);
      if (await page.evaluate(() => document.getElementById('lsDlg').open)) bad(width, 'one press of End ended it');
      await page.click('#lvEnd');
      await page.waitForSelector('#lsDlg[open]', { timeout: 5000 }).catch(() => bad(width, 'End did not open the recap'));
      const rc = await page.evaluate(() => {
        const d = document.getElementById('lsDlg'), dr = d.getBoundingClientRect();
        const rows = [...d.querySelectorAll('.lshist button')];
        return { title: words(document.getElementById('lsTitle')), facts: [...d.querySelectorAll('.pfacts > div')].map(x => x.textContent),
          rows: rows.length, rowH: rows.map(r => Math.round(r.getBoundingClientRect().height * 4) / 4), on: rows.findIndex(r => r.classList.contains('on')),
          over: [...d.querySelectorAll('.lshist button, .pfacts > div, .acts button')].filter(e => e.getBoundingClientRect().right > dr.right + 1).map(e => e.textContent.slice(0, 20)),
          dlg: { left: dr.left, right: dr.right, top: dr.top, vw: document.documentElement.clientWidth },
          prev: !document.getElementById('lsPrev').disabled, next: !document.getElementById('lsNext').disabled, text: LS && LS.text };
      });
      if (!rc.title.startsWith('Session recap') || rc.facts[0] !== 'Attempts1' || rc.facts[1] !== 'Deaths1') bad(width, 'the recap', rc);
      if (rc.rows < 3 || rc.on !== 0 || !same(rc.rowH)) bad(width, 'the sessions list', { rows: rc.rows, on: rc.on, h: rc.rowH });
      if (rc.over.length || rc.dlg.left < -0.5 || rc.dlg.right > rc.dlg.vw + 0.5 || rc.dlg.top < -0.5) bad(width, 'recap past the window', rc);
      if (!rc.prev || rc.next) bad(width, 'recap: the sessions before and after', rc);
      await page.click('#lsCopy');
      await page.waitForTimeout(200);
      const clip = await page.evaluate(() => navigator.clipboard.readText());
      if (clip !== rc.text || !clip.includes('Road to 4 badges')) bad(width, 'Copy', clip.slice(0, 120));
      if (!(await page.textContent('#lsMsg')).startsWith('Copied')) bad(width, 'Copy said nothing');
      // VOD chapters from the session's start
      await page.click('#lsVod');
      await page.waitForSelector('#vodDlg[open]', { timeout: 5000 }).catch(() => bad(width, 'VOD chapters did not open'));
      const vd = await page.evaluate(() => ({ title: words(document.getElementById('vodTitle')),
        items: [...document.querySelectorAll('#vodList li')].map(l => l.textContent.trim()),
        live: document.getElementById('vodLive').disabled }));
      // (all of it in the same minute here: one chapter at 0:00, what happened in it joined with ·)
      if (!vd.title.startsWith('VOD chapters') || !vd.title.includes('Session') || !vd.items.length || !vd.items[0].startsWith('0:00') || !vd.items.join(' ').includes('Torchic') || !vd.live) bad(width, 'VOD chapters', vd);
      await page.keyboard.press('Escape');
      await page.waitForTimeout(100);
      const open = await page.evaluate(() => [...document.querySelectorAll('dialog[open]')].map(d => d.id));
      if (JSON.stringify(open) !== '["lsDlg"]') bad(width, 'Esc in VOD chapters', open);
      // the session before: the long title kept earlier, #3's
      await page.click('#lsPrev');
      await page.waitForTimeout(400);
      const pv = await page.evaluate(() => ({ id: LS.id, title: words(document.getElementById('lsTitle')), on: [...document.querySelectorAll('.lshist button')].findIndex(r => r.classList.contains('on')) }));
      if (pv.on !== 1) bad(width, 'recap: ◀ did not go to the session before', pv);
      await page.keyboard.press('Escape');
      await page.waitForTimeout(100);
      p = await panel();
      if (!(await page.$('#lvStart')) || !(await page.$('#lvPast'))) bad(width, 'not back to Start after End');
      fits(p, 'after End');
      await ctx.close();
    }

    // the overlay's Session card in its 560 x 440 Browser Source: going, on a break, and the last one once ended
    const lp = await browser.newPage();
    await lp.goto(base);
    const act = body => lp.evaluate(b => fetch('/api/livesession', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }).then(r => r.status), body);
    for (const [label, steps, want] of [
      ['going', [{ action: 'start', title: LONG, every: 60 }], { title: 'This session', brb: false }],
      ['on a break', [{ action: 'break' }], { title: 'On a break', brb: true }],
      ['ended', [{ action: 'back' }, { action: 'discard' }], { title: 'Last session', brb: false }]]) {
      for (const s of steps) if ((await act(s)) !== 200) bad('overlay', label + ': ' + s.action + ' refused');
      for (const scale of ['', '&scale=1.5']) {
        const w = scale ? 840 : 560, h = scale ? 660 : 440;
        const page = await browser.newPage({ viewport: { width: w, height: h } });
        page.on('pageerror', e => bad('overlay', 'script error', String(e).slice(0, 200)));
        await page.route(u => !/^(127\.0\.0\.1|localhost)$/.test(u.hostname), r => { bad('overlay', 'tried the internet', r.request().url()); return r.abort(); });
        await page.goto(`${ov}?bg=transparent&show=live${scale}`);
        await page.waitForTimeout(1500);
        const o = await page.evaluate(() => {
          const c = document.getElementById('card'), r = c.getBoundingClientRect(), cut = [...c.querySelectorAll('.sgrid b, .lc')].filter(e => e.scrollWidth > e.clientWidth + 1);
          return { bottom: r.bottom, right: r.right, text: c.textContent, brb: !!c.querySelector('.lb'), cut: cut.map(e => e.textContent) };
        });
        if (o.bottom + 6 > h + 0.5 || o.right + 6 > w + 0.5) bad('overlay ' + label + scale, 'card past its Browser Source', o);
        if (!o.text.includes(want.title) || o.brb !== want.brb || o.cut.length) bad('overlay ' + label + scale, 'card', o);
        await page.close();
      }
    }
    await lp.close();
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify(found));
})().catch(e => { console.error(e); process.exit(2); });
