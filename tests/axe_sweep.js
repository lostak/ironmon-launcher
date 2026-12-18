// axe-core over every tab and dialog of the launcher page, at 1280 and 390 px, in the given palettes.
//   node tests/axe_sweep.js <base url> <themes.json> <axe.min.js> [palette,...]
// themes.json maps a palette to its page CSS variables (app/skins.page_css). Prints a JSON list of the serious and
// critical findings ([] when clean). Run by test_accessibility.py when IRONMON_AXE=1 (needs playwright and axe-core).
const fs = require('fs');
const { chromium } = require('playwright');
const [base, themesFile, axeFile, palArg] = process.argv.slice(2);
const AXE = fs.readFileSync(axeFile, 'utf8');
const THEMES = JSON.parse(fs.readFileSync(themesFile, 'utf8'));
const PALS = palArg ? palArg.split(',') : Object.keys(THEMES);
const TABS = ['play', 'log', 'stats', 'dex', 'mods', 'help'];
// each dialog opened the way the page opens it (log rows exist: the test adds made-up attempts first)
const DIALOGS = {
  chkDlg: 'openSetupCheck()', bkDlg: 'openBackups()', ctlDlg: 'openControls()', dlg: 'openEdit(null)',
  recapDlg: 'showRecap(logData.rows[0].id)', cardDlg: 'openCard(logData.rows[0].id)', dayDlg: 'openDay()',
  vodDlg: 'openVod()', shareDlg: 'openShare(sel.game,sel.ruleset,sel.run)',
  newsDlg: '(()=>{$("newsBody").innerHTML=\'<ul><li><b>New</b><button type="button" data-tab="log">Attempt log</button><span>Text</span></li></ul>\';$("newsDlg").showModal()})()',
};
const closeAll = () => document.querySelectorAll('dialog[open]').forEach(d => d.close());

(async () => {
  const browser = await chromium.launch({ args: ['--disable-background-networking', '--disable-component-update'] });   // hermetic (pc-setup#25)
  const found = [];
  try {
    for (const pal of PALS) for (const width of [1280, 390]) {
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      page.on('pageerror', e => found.push({ pal, width, where: 'page', id: 'script-error', help: String(e).slice(0, 300) }));
      // hermetic (pc-setup#25): the page talks to the launcher only; anything else is a finding and never leaves the PC
      await page.route(u => !/^(127\.0\.0\.1|localhost)$/.test(u.hostname), r => {
        found.push({ pal, width, where: 'page', id: 'went-online', help: r.request().url().slice(0, 160) });
        return r.abort();
      });
      await page.goto(base);
      await page.waitForTimeout(3000);   // "New since you last played" may open by itself after 2.5 s
      await page.evaluate(v => { for (const [k, x] of Object.entries(v)) document.documentElement.style.setProperty(k, x); }, THEMES[pal]);
      await page.addScriptTag({ content: AXE });
      const run = async (where, scope) => {
        const v = await page.evaluate(async scope => (await axe.run(scope ? document.querySelector(scope) : document, { resultTypes: ['violations'] }))
          .violations.filter(v => v.impact === 'serious' || v.impact === 'critical')
          .map(v => ({ id: v.id, impact: v.impact, nodes: v.nodes.slice(0, 5).map(n => n.target.join(' ') + ': ' + (n.failureSummary || '').split('\n').slice(1, 2).join('').trim()) })), scope);
        for (const x of v) found.push({ pal, width, where, ...x });
      };
      for (const t of TABS) {
        await page.evaluate(([t, c]) => { eval(c)(); tab(t); }, [t, `(${closeAll})`]);
        await page.waitForTimeout(t === 'stats' || t === 'dex' ? 1500 : 700);
        await run('tab ' + t);
      }
      await page.evaluate(() => tab('log'));
      await page.waitForTimeout(700);
      for (const [id, open] of Object.entries(DIALOGS)) {
        await page.evaluate(`(${closeAll})()`);
        await page.evaluate(`(async()=>{await ${open}})()`).catch(e => found.push({ pal, width, where: id, id: 'open-failed', help: String(e).slice(0, 200) }));
        await page.waitForTimeout(600);
        if (!await page.evaluate(id => document.getElementById(id).open, id)) { found.push({ pal, width, where: id, id: 'did-not-open' }); continue; }
        await run(id, '#' + id);
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify(found));
})().catch(e => { console.error(e); process.exit(2); });
