// The page's standard keys and right-click menu in headless Chromium (pc-setup#44):
//   node tests/keys_sweep.js <base url>
// Prints a JSON list of problems ([] when clean). Run by test_hotkeys.py with IRONMON_BROWSER=1 or IRONMON_AXE=1.
// Each check does the real thing and looks at the result: Copy puts the selection on the clipboard, Cut takes it out,
// Paste puts it at the caret, Select all selects exactly the box's text, Ctrl+R / F5 bring new data in without leaving
// the tab, the search or the scroll, Esc closes the dialog, Enter submits a one-line form, Ctrl+F goes to the search,
// and none of them fire while typing in a box.
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch({ args: ['--disable-background-networking', '--disable-component-update'] });   // hermetic (pc-setup#25)
  const found = [];
  const bad = (what, detail) => found.push(detail === undefined ? what : `${what}: ${typeof detail === 'string' ? detail : JSON.stringify(detail)}`);
  const eq = (what, got, want) => { if (JSON.stringify(got) !== JSON.stringify(want)) bad(what, { got, want }); };
  try {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, permissions: ['clipboard-read', 'clipboard-write'] });
    await ctx.route(u => !/^(127\.0\.0\.1|localhost)$/.test(u.hostname), r => r.abort());   // hermetic (pc-setup#25)
    const page = await ctx.newPage();
    page.on('pageerror', e => bad('script error', String(e).slice(0, 300)));
    const typingPosts = [];
    page.on('request', r => { if (r.url().endsWith('/api/typing')) typingPosts.push(JSON.parse(r.postData() || '{}').on); });
    await page.goto(base);
    await page.waitForTimeout(3000);   // "New since you last played" may open by itself after 2.5 s
    await page.evaluate(() => { document.querySelectorAll('dialog[open]').forEach(d => d.close()); window.__sameDocument = 1; });
    const clip = () => page.evaluate(() => navigator.clipboard.readText());
    const setClip = t => page.evaluate(t => navigator.clipboard.writeText(t), t);
    const box = () => page.evaluate(() => { const a = document.activeElement; return { id: a.id, v: a.value, s: a.selectionStart, e: a.selectionEnd }; });
    const sameDocument = async what => { if (!await page.evaluate(() => window.__sameDocument === 1)) { bad(`${what}: the page was reloaded (the place is lost)`); await page.evaluate(() => { window.__sameDocument = 1; }); } };

    // ---------------------------------------------------------------- the editing keys in a text box
    await page.evaluate(() => tab('log'));
    await page.waitForTimeout(800);
    await page.click('#logSearch');
    await page.keyboard.type('Mudkip');
    await page.keyboard.press('Control+a');
    eq('Ctrl+A selects exactly the box\'s text', await box(), { id: 'logSearch', v: 'Mudkip', s: 0, e: 6 });
    await page.keyboard.press('Control+c');
    eq('Ctrl+C puts the selection on the clipboard', await clip(), 'Mudkip');
    eq('Ctrl+C leaves the text alone', (await box()).v, 'Mudkip');
    await page.evaluate(() => $('logSearch').setSelectionRange(0, 3));
    await page.keyboard.press('Control+x');
    eq('Ctrl+X takes the selection out', (await box()).v, 'kip');
    eq('Ctrl+X puts it on the clipboard', await clip(), 'Mud');
    await page.evaluate(() => $('logSearch').setSelectionRange(1, 1));
    await setClip('<b>');
    await page.keyboard.press('Control+v');
    eq('Ctrl+V pastes at the caret', await box(), { id: 'logSearch', v: 'k<b>ip', s: 4, e: 4 });
    await page.keyboard.press('Control+z');
    eq('Ctrl+Z undoes the paste', (await box()).v, 'kip');
    await page.keyboard.press(process.platform === 'win32' ? 'Control+y' : 'Control+Shift+z');   // Chromium's redo key on this OS; Edge on Windows takes Ctrl+Y
    eq('redo puts it back', (await box()).v, 'k<b>ip');
    if (process.platform === 'win32') {
      await page.keyboard.press('Control+z');
      await page.keyboard.press('Control+y');
      eq('Ctrl+Y redoes', (await box()).v, 'k<b>ip');
    }
    // nothing on the page blocks the browser's own right-click menu (Cut, Copy, Paste, Select all)
    const ctxMenu = await page.evaluate(() => {
      const out = [];
      const fire = el => { const ev = new MouseEvent('contextmenu', { bubbles: true, cancelable: true, button: 2 }); el.dispatchEvent(ev); return ev.defaultPrevented; };
      for (const el of document.querySelectorAll('input:not([type=file]):not([type=checkbox]):not([type=radio]):not([type=range]), textarea, #tbl td, .panel p, #helpBody'))
        if (fire(el)) out.push(`blocked on ${el.id || el.tagName.toLowerCase() + '.' + el.className}`);
      for (const el of document.querySelectorAll('input, textarea, #tbl td'))
        if (getComputedStyle(el).userSelect === 'none') out.push(`text can't be selected in ${el.id || el.tagName.toLowerCase()}`);
      if (document.oncontextmenu || document.body.oncontextmenu) out.push('a page-wide contextmenu handler');
      return out;
    });
    for (const x of ctxMenu) bad('right-click menu', x);

    // ---------------------------------------------------------------- shortcuts never fire while typing
    await page.evaluate(() => { $('logSearch').value = ''; logS.q = ''; return loadLog(); });
    await page.click('#logSearch');
    const before = await page.evaluate(() => document.documentElement.dataset.refreshed || '0');
    await page.keyboard.type('ab/c');
    eq('"/" types into the box', (await box()).v, 'ab/c');
    await page.keyboard.press('F5');
    await page.keyboard.press('Control+r');
    await page.waitForTimeout(400);
    await sameDocument('F5 while typing');
    eq('F5 and Ctrl+R while typing leave the box alone', await box(), { id: 'logSearch', v: 'ab/c', s: 4, e: 4 });
    eq('F5 and Ctrl+R while typing refresh nothing', await page.evaluate(() => document.documentElement.dataset.refreshed || '0'), before);
    const findWhileTyping = await page.evaluate(() => { const ev = new KeyboardEvent('keydown', { key: 'f', ctrlKey: true, bubbles: true, cancelable: true }); $('logSearch').dispatchEvent(ev); return ev.defaultPrevented; });
    eq('Ctrl+F while typing is the browser\'s Find', findWhileTyping, false);
    // the Ironmon window's own keys (the Rules key `) stand down while a box has the keyboard
    await page.evaluate(() => $('logSearch').blur());
    await page.waitForTimeout(200);
    await page.click('#logSearch');
    await page.waitForTimeout(200);
    if (!typingPosts.includes(true) || !typingPosts.includes(false)) bad('the page tells the window when a box has the keyboard', typingPosts);
    eq('the last word is "typing"', typingPosts[typingPosts.length - 1], true);
    await page.evaluate(() => $('logSearch').blur());
    await page.waitForTimeout(200);
    eq('then "not typing"', typingPosts[typingPosts.length - 1], false);

    // ---------------------------------------------------------------- Ctrl+R / F5 refresh the data in place
    await page.evaluate(() => { $('logSearch').value = 'Emerald'; logS.q = 'Emerald'; logS.status = 'Died'; return loadLog(); });
    await page.waitForTimeout(300);
    await page.evaluate(() => scrollTo(0, 600));
    const y0 = await page.evaluate(() => scrollY);
    const rows0 = await page.evaluate(() => logData.rows.length);
    await page.evaluate(() => api('/api/attempt', { game: 'emerald', ruleset: 'kaizo', status: 'Died', starter: 'Treecko', notes: 'added behind the page' }));
    await page.evaluate(() => document.activeElement && document.activeElement.blur());   // the keyboard on the page, not in a box
    await page.keyboard.press('F5');
    await page.waitForFunction(() => document.documentElement.dataset.refreshed, null, { timeout: 5000 }).catch(() => bad('F5 refreshed nothing'));
    await page.waitForTimeout(300);
    await sameDocument('F5');
    eq('F5 brings the new attempt in', await page.evaluate(() => logData.rows.length), rows0 + 1);
    eq('F5 keeps the tab, the search and the filter', await page.evaluate(() => [curTab, $('logSearch').value, logS.status, $('log').hidden]), ['log', 'Emerald', 'Died', false]);
    const y1 = await page.evaluate(() => scrollY);
    if (Math.abs(y1 - y0) > 2) bad('F5 keeps the scroll', { before: y0, after: y1 });
    const n1 = await page.evaluate(() => document.documentElement.dataset.refreshed);
    await page.evaluate(() => api('/api/attempt', { game: 'emerald', ruleset: 'kaizo', status: 'Died', starter: 'Torchic' }));
    await page.keyboard.press('Control+r');
    await page.waitForFunction(n => document.documentElement.dataset.refreshed !== n, n1, { timeout: 5000 }).catch(() => bad('Ctrl+R refreshed nothing'));
    await sameDocument('Ctrl+R');
    eq('Ctrl+R brings the new attempt in', await page.evaluate(() => logData.rows.length), rows0 + 2);
    eq('Ctrl+R keeps the tab and the search', await page.evaluate(() => [curTab, $('logSearch').value]), ['log', 'Emerald']);
    // on the other tabs too: the tab stays and its data is asked for again
    for (const [t, path] of [['stats', '/api/stats'], ['play', '/api/games'], ['help', '/api/help']]) {
      await page.evaluate(t => tab(t), t);
      await page.waitForTimeout(t === 'stats' ? 1500 : 700);
      await page.evaluate(() => document.activeElement && document.activeElement.blur());
      const asked = page.waitForRequest(r => new URL(r.url()).pathname === path, { timeout: 5000 }).then(() => true, () => false);
      await page.keyboard.press('F5');
      if (!await asked) bad(`F5 on the ${t} tab didn't ask for ${path} again`);
      await page.waitForTimeout(500);
      await sameDocument(`F5 on ${t}`);
      eq(`F5 stays on the ${t} tab`, await page.evaluate(() => curTab), t);
    }

    // ---------------------------------------------------------------- Ctrl+F goes to the tab's search
    await page.evaluate(() => document.querySelectorAll('dialog[open]').forEach(d => d.close()));   // the Run over card the new attempts brought up
    for (const [t, id] of [['log', 'logSearch'], ['help', 'helpSearch']]) {
      await page.evaluate(t => tab(t), t);
      await page.waitForTimeout(600);
      await page.evaluate(id => { $(id).value = 'boss'; document.activeElement && document.activeElement.blur(); }, id);
      await page.keyboard.press('Control+f');
      eq(`Ctrl+F on the ${t} tab focuses its search with the text selected`, await box(), { id, v: 'boss', s: 0, e: 4 });
      await page.evaluate(id => { $(id).value = ''; $(id).dispatchEvent(new Event('input')); $(id).blur(); }, id);
    }
    await page.evaluate(() => tab('stats'));
    await page.waitForTimeout(800);
    const findOnStats = await page.evaluate(() => { const ev = new KeyboardEvent('keydown', { key: 'f', ctrlKey: true, bubbles: true, cancelable: true }); document.body.dispatchEvent(ev); return [ev.defaultPrevented, document.activeElement === document.body]; });
    eq('Ctrl+F on a tab without a search is the browser\'s Find', findOnStats, [false, true]);

    // ---------------------------------------------------------------- Esc closes dialogs; Enter submits one-line forms
    await page.evaluate(() => tab('log'));
    await page.waitForTimeout(800);
    await page.evaluate(() => { logS.q = ''; logS.status = ''; $('logSearch').value = ''; return loadLog(); });
    const rec = await page.evaluate(() => logData.rows.find(r => r.starter === 'Treecko' && r.notes === 'added behind the page').id);
    for (const [id, open] of [['dlg', `openEdit(logData.rows.find(r=>r.id===${JSON.stringify(rec)}))`], ['ctlDlg', 'openControls()'], ['bkDlg', 'openBackups()'], ['shareDlg', 'openShare(sel.game,sel.ruleset,sel.run)']]) {
      await page.evaluate(`(async()=>{await ${open}})()`).catch(e => bad(`open ${id}`, String(e)));
      await page.waitForTimeout(500);
      if (!await page.evaluate(id => $(id).open, id)) { bad(`${id} didn't open`); continue; }
      await page.keyboard.press('Escape');
      await page.waitForTimeout(200);
      eq(`Esc closes ${id}`, await page.evaluate(id => $(id).open, id), false);
    }
    // Esc in a box of the dialog closes it too
    await page.evaluate(`openEdit(logData.rows.find(r=>r.id===${JSON.stringify(rec)}))`);
    await page.waitForTimeout(400);
    await page.focus('#fLoc');
    await page.keyboard.press('Escape');
    eq('Esc in a dialog\'s box closes the dialog', await page.evaluate(() => $('dlg').open), false);
    // the message bar
    await page.evaluate(() => { showMsg('Saved.'); document.activeElement && document.activeElement.blur(); });
    await page.keyboard.press('Escape');
    eq('Esc closes the message bar', await page.evaluate(() => $('msgbar').classList.contains('on')), false);
    // Enter in the edit dialog's one-line box saves the attempt
    await page.evaluate(`openEdit(logData.rows.find(r=>r.id===${JSON.stringify(rec)}))`);
    await page.waitForTimeout(400);
    await page.fill('#fLoc', 'Route 104');
    await page.focus('#fLoc');
    await page.keyboard.press('Enter');
    await page.waitForTimeout(600);
    eq('Enter in a one-line box submits the form and closes the dialog', await page.evaluate(() => $('dlg').open), false);
    const saved = await page.evaluate(id => fetch('/api/log').then(r => r.json()).then(d => d.rows.find(r => r.id === id).location), rec);
    eq('Enter saved what was typed', saved, 'Route 104');
    // Enter in the notes (many lines) is a new line, not a submit
    await page.evaluate(`openEdit(logData.rows.find(r=>r.id===${JSON.stringify(rec)}))`);
    await page.waitForTimeout(400);
    await page.focus('#fNotes');
    await page.keyboard.press('End');
    await page.keyboard.press('Enter');
    eq('Enter in a many-line box is a new line', await page.evaluate(() => [$('dlg').open, $('fNotes').value.endsWith('\n')]), [true, true]);
    await page.keyboard.press('Escape');
    // a one-line box outside a form: Enter presses its button (the friends board's code box: Add)
    await page.evaluate(() => tab('stats'));
    await page.waitForTimeout(1500);
    await page.fill('#bCode', 'not a code');
    await page.focus('#bCode');
    const added = page.waitForRequest(r => r.url().endsWith('/api/board') && r.method() === 'POST', { timeout: 4000 }).then(r => JSON.parse(r.postData()), () => null);
    await page.keyboard.press('Enter');
    eq('Enter in the friend code box presses Add', await added, { action: 'add', code: 'not a code' });
    // ---------------------------------------------------------------- Controls: a combo another program has first
    await page.evaluate(() => openControls());
    await page.waitForTimeout(400);
    const bind = async keys => {
      await page.click('#ctlBody .bind[data-sec="hotkeys"][data-id="speedUp"]');
      await page.keyboard.press(keys);
      return page.evaluate(() => [$('ctlMsg').textContent, $('ctlSave').disabled]);
    };
    eq('a speed key on Ctrl+2 is refused', await bind('Control+Digit2'), ['✕ Ctrl+2 belongs to this launcher (it switches tabs). Pick another key.', true]);
    eq('a speed key on Ctrl+Alt+Space is warned about', await bind('Control+Alt+Space'), ['! Ctrl+Alt+Space is also used by the Claude app: on a PC that has it, the press may not reach the game.', false]);
    eq('a speed key on Ctrl+= is fine', await bind('Control+Equal'), ['', false]);
    await page.evaluate(() => $('ctlDlg').close());
    await page.close();
    await ctx.close();
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify(found));
})().catch(e => { console.error(e); process.exit(2); });
