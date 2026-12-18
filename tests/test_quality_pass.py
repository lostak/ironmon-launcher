"""The quality pass (2026-12-15): every tab, dialog and overlay driven in Playwright at 1280 and 390 px with a busy
made-up log, a brand-new install with nothing set up, and error states (no BizHawk or ROM, the update server down).
One test (or more) per problem it fixed, so none comes back:

 1. the keys under the game: four fixed columns split "hold Tab fast forward" and squeezed a phone to a word a line;
 2. the Attempt log's Best run tile drew its whole text in the pixel face, shrunk to an unreadable dotted line once a
    furthest run was long (even "Tate & Liza · Lv 41" at 1280 px);
 3. Stats, Best runs and Starters: a long furthest run took the row and piled its left side into one word a line;
 4. Stats, Where runs end: every chart titled twice (the page's caption and the picture's own title);
 5. the Run over card labelled its sections three different ways;
 6. dialog buttons broke their labels over two lines ("Open in the log", "VOD timestamps…");
 7. Share: the Copy button was pushed past the dialog's edge;
 8. Controls on a phone: the controller column ran off the dialog;
 9. a brand-new player got "New since you last played" over the Getting started card;
10. VOD timestamps with nothing played: an enabled button and a red error for what is an empty state;
11. the update line said "up to date · updates unavailable" when the check had failed, and "check now" could stay
    "checking…" for good;
12. the Pokédex without a ROM had no way to add one;
13. "Add a ROM…" sat inside a line of text and pulled that line apart;
14. the stream overlay's Personal bests card cut a long furthest run's level first ("8 badges · Elite Four Champio…").

The browser half (tests/layout_sweep.js) runs with IRONMON_AXE=1 or IRONMON_BROWSER=1 (needs node and playwright).
"""
import json
import os
import re
import shutil
import subprocess
import time
import unittest
import urllib.request
from unittest import mock

import sandbox

box = sandbox.get()
A, core = box.attempts, box.core
from app import dex, statslink, whatsnew  # noqa: E402

LONG = "Elite Four Champion Wallace's Ever Grande City Rematch (Hard Mode, Second Phase)"


def read(*parts):
    with open(os.path.join(box.root, *parts), encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n")


def page():
    return read("Launcher", "ui", "index.html")


def overlay():
    return read("modules", "stats", "ironstats", "overlay.html")


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def node(js):
    if not shutil.which("node"):
        raise unittest.SkipTest("needs node")
    out = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


class KeysUnderTheGame(unittest.TestCase):
    def test_groups_wrap_whole(self):
        h = page()
        self.assertIn(".keys{display:flex;flex-wrap:wrap;", h)
        self.assertIn(".keys>span{white-space:nowrap}", h)
        self.assertNotIn("repeat(4,auto)", h)
        fn = between(h, "function renderKeysRow(d){", "\n}")
        self.assertIn('slower / faster</span><span>hold <kbd>', fn)          # two groups, each kept whole
        self.assertIn('<span class="keysnote">New seed after a death:', fn)
        self.assertNotIn("grid-column:1/-1", fn)


class BestRunTile(unittest.TestCase):
    def kpi(self, rec):
        h = page()
        js = "\n".join([between(h, "const esc=", "\n"), between(h, "function bestKpi(r){", "\nfunction bestText(r){"),
                        f"console.log(JSON.stringify(bestKpi({json.dumps(rec)})))"])
        return node(js)

    def test_a_short_value_and_the_level_kept_whole(self):
        v, sub = self.kpi({"n": 137, "status": "Died", "badges": 8, "level": 58, "furthest": LONG})
        self.assertEqual(v, "8 badges")
        self.assertIn('<span class="nm">Champion Wallace&#39;s Ever Grande City Rematch (Hard Mode, Second Phase)</span>', sub)
        self.assertIn('<span class="lv">&nbsp;· Lv 58</span>', sub)
        self.assertIn('title="Champion Wallace&#39;s', sub)
        self.assertIn("#137", sub)                                                # the whole thing on hover

    def test_won_none_and_no_place(self):
        self.assertEqual(self.kpi(None), ["None yet", ""])
        v, sub = self.kpi({"n": 9, "status": "Won", "badges": 8, "level": 61, "furthest": "Champion Wallace"})
        self.assertEqual(v, "Won!")
        self.assertNotIn('class="nm"', sub)
        self.assertIn("Lv 61 · #9", sub)
        v, sub = self.kpi({"n": 3, "status": "Died", "badges": 1, "level": None, "furthest": None})
        self.assertEqual(v, "1 badge")
        self.assertIn('<span class="lv">#3</span>', sub)

    def test_the_tile_and_its_css(self):
        h = page()
        self.assertIn('["Best run",...bestKpi(best)]', h)
        self.assertIn('<span>${k}</span>${sub||""}</div>', h)
        self.assertIn(".kpisub .nm{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis}", h)
        self.assertIn(".kpi .kpisub .lv{flex:none", h)
        # the pixel face draws only the short value: the sub-line is a <small>, not inside the <b> PIX_SEL picks
        self.assertIn('[".kpi b",0]', h)


class StatsRows(unittest.TestCase):
    def test_a_long_furthest_run_is_cut_in_its_row(self):
        # 2026-12-18 (pc-setup#44, "consistent height between rows - across everything"): it used to wrap on the right,
        # which made that row taller than the others; now it gets at most half the row, on one line, cut with "…",
        # and the whole text shows on hover
        h = page()
        line = between(h, "function runLine(b){", "\nfunction renderStats")
        self.assertIn('class="bar bestrow"', line)
        self.assertIn('class="v far" title="${esc(where)}"', line)
        self.assertIn('<span title="${esc(`${b.gameName}', line)
        self.assertNotIn("max-content", line)
        self.assertIn(".bar.bestrow{grid-template-columns:minmax(0,1fr) fit-content(50%)", h)
        self.assertIn(".strow{grid-template-columns:max-content minmax(0,1fr) fit-content(45%)", h)
        self.assertIn(".bar .v.far,.strow .v{width:auto;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}", h)


class ChartsTitledOnce(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as r:
            return r.read().decode()

    def test_the_page_asks_for_no_title(self):
        h = page()
        fn = between(h, "function renderStatsExtras(){", "\n}")
        self.assertIn("<figcaption>${l}</figcaption>", fn)
        self.assertEqual(fn.count("title=0"), 2)                     # the phone layout and the desktop one

    def test_the_svg(self):
        plain, bare = self.get("/api/chart/deathsByBadge.svg"), self.get("/api/chart/deathsByBadge.svg?title=0")
        self.assertIn(">Deaths by badge</text>", plain)
        self.assertNotIn(">Deaths by badge</text>", bare)
        self.assertIn('aria-label="Deaths by badge"', bare)          # still named for a screen reader
        self.assertIn(">Deaths by badge</text>", self.get("/api/chart/deathsByBadge.svg?title=1&w=320"))
        self.assertIsNone(statslink.chart_svg("nope", {"title": "0"}))


class RunCardAndDialogs(unittest.TestCase):
    def test_run_card_sections_share_one_label_style(self):
        h = page()
        fn = between(h, "async function openCard(id){", "\n}")
        self.assertIn('<div class="sec pbsec"><span class="k">New personal best', fn)
        self.assertIn('<div class="sec"><span class="k">Notes</span>', fn)
        self.assertNotIn('<div class="note"><b>New personal best', fn)
        self.assertIn(".cardin .sec .k{font-size:11px;color:var(--mute);text-transform:uppercase", h)

    def test_dialog_buttons_keep_one_line(self):
        h = page()
        self.assertIn(".acts{grid-column:1/-1;display:flex;flex-wrap:wrap;", h)
        self.assertIn(".acts button{white-space:nowrap}", h)
        self.assertIn(".acts .left{margin-right:auto;flex:1 1 9em;min-width:0}", h)

    def test_share_copy_stays_in_the_dialog(self):
        h = page()
        self.assertIn(".sharerow>button,.sharerow>.filebtn{flex:none}", h)
        self.assertIn("#shareOut{display:grid;gap:10px}", h)
        self.assertRegex(h, r"\.sharecode\{flex:1;min-width:0;")
        # on a phone the long code scrolls inside its box: the box takes the keyboard focus so it can be scrolled (axe)
        self.assertIn('id="shareMine" tabindex="0" role="region" aria-label="Your code to send"', h)

    def test_controls_fit_a_phone(self):
        h = page()
        self.assertIn(".ctlsec{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(380px,100%),1fr))", h)
        self.assertIn(".crow2{display:grid;grid-template-columns:minmax(4.5em,1fr) minmax(0,130px) minmax(0,150px)", h)
        self.assertNotRegex(h, r"minmax\(380px,1fr\)")


class BrandNewPlayer(unittest.TestCase):
    def setUp(self):
        s = core.state()
        s.pop("whatsnewSeen", None)
        core.save_state(s)
        box.reset_log()

    def test_no_whats_new_before_a_first_game(self):
        self.assertEqual(whatsnew.unseen(), [])
        self.assertEqual(core.state().get("whatsnewSeen"), whatsnew.ENTRIES[0]["id"])   # their first update shows only what's after
        self.assertEqual(whatsnew.unseen(), [])

    def test_a_player_with_attempts_still_gets_the_newest(self):
        A.add_manual({"game": "emerald", "ruleset": "kaizo", "status": "Died", "badges": 1})
        self.assertEqual([e["id"] for e in whatsnew.unseen()], [whatsnew.ENTRIES[0]["id"]])

    def test_vod_with_nothing_played_is_an_empty_state(self):
        h = page()
        self.assertIn('$("dayVod").disabled=!d.attempts&&!d.prev;', between(h, "function renderDay(){", "\n}"))
        fn = between(h, "function renderVod(){", "\n}")
        self.assertIn('$("vodNotes").innerHTML=!s?"":', fn)              # no red note when there's no stream at all
        self.assertIn("Once you've played a stream, its chapters show here.", fn)


class UpdateLine(unittest.TestCase):
    def test_a_failed_check_never_says_up_to_date(self):
        h = page()
        fn = between(h, "function renderUpdateLine(){", "\n}")
        self.assertIn(':UPD.error?"":" · up to date"', fn)
        self.assertIn("couldn't check for updates: ${esc(updWhy(UPD.error))}", fn)
        self.assertIn('${UPD.error?"try again":"check now"}', fn)
        self.assertNotIn("updates unavailable", h)

    def test_the_reason_in_short(self):
        h = page()
        js = between(h, "function updWhy(e){", "\n") + """
console.log(JSON.stringify([updWhy("Couldn't reach GitHub (timed out). The GitHub CLI fallback didn't work either: x."),
  updWhy("GitHub answered 502."), updWhy(""), updWhy("x".repeat(200))]))"""
        a, b, c, d = node(js)
        self.assertEqual(a, "Couldn't reach GitHub (timed out)")
        self.assertEqual(b, "GitHub answered 502")
        self.assertEqual(c, "")
        self.assertEqual(len(d), 89)

    def test_check_now_never_sticks(self):
        h = page()
        block = between(h, 'if(e.target.id==="updCheck")', "checkBuild()}")
        self.assertIn('try{UPD=await api("/api/update/check",{})}catch(x){', block)


class PokedexWithoutARom(unittest.TestCase):
    def test_it_offers_add_a_rom(self):
        with mock.patch.object(dex, "_rom_for", lambda g: (None, None)):
            d = dex.data("emerald")
        self.assertTrue(d["needsRom"])
        self.assertIn("Add one, or put it in ROM\\Emerald", d["error"])
        self.assertNotIn("needsRom", dex.data("crystal"))                 # Gen 2: no ROM would help
        h = page()
        fn = between(h, "function renderDex(){", "\n  $(\"dexNote\").innerHTML")
        self.assertIn("${d.needsRom?`<button type=\"button\" data-romadd", fn)
        self.assertIn('<div class="banner warn dexnorom">', fn)
        self.assertIn(".dexnorom{flex-wrap:wrap}.dexnorom .grow{flex:1 1 16em}", h)
        self.assertIn('<div id="dexRomAdd" class="romadd" role="status" aria-live="polite" hidden></div>', fn)
        add = between(h, "async function addRoms(files){", "\n}")
        self.assertIn('!$("dex").hidden&&$("dexRomAdd")?$("dexRomAdd"):$("romAdd")', add)
        self.assertIn("if(first&&!$(\"dex\").hidden&&DEX&&DEX.needsRom){DEX=null;loadDex(dexGame)}", add)
        self.assertIn('!$("dex").hidden&&$("dexRomAdd")?$("dexRomAdd"):$("romAdd")', between(h, "function romAddShow(res){", "\n  const add="))


class AddARomOnItsOwnLine(unittest.TestCase):
    def test_button_under_the_text(self):
        h = page()
        self.assertIn(".romacts{display:flex;flex-wrap:wrap;", h)
        self.assertEqual(len(re.findall(r'<span class="romacts">', h)), 3)   # Getting started, no ROM, a ROM with problems
        self.assertNotRegex(h, r'ROMs\.<button type="button" class="romaddbtn"')
        self.assertNotIn(".romaddbtn{margin-left:6px}", h)


class PbCardKeepsTheLevel(unittest.TestCase):
    def pb(self, text):
        h = overlay()
        js = "\n".join([between(h, "const esc =", "\n"), between(h, "function pbText(t) {", "\n}") + "\n}",
                        f"console.log(JSON.stringify(pbText({json.dumps(text)})))"])
        return node(js)

    def test_the_place_gives_way(self):
        got = self.pb(f"8 badges · {LONG} · Lv 58")
        self.assertEqual(got, f'<b>8 badges</b><b class="pn">&nbsp;&middot; {LONG}</b><span class="m">&nbsp;&middot; Lv 58</span>'
                         .replace("'", "'"))
        self.assertEqual(self.pb("1:31:23"), "<b>1:31:23</b>")
        self.assertEqual(self.pb("Won! · 1:59:00"), '<b>Won!</b><b class="pn">&nbsp;&middot; 1:59:00</b>')
        self.assertIn('<span class="m long">', self.pb("a · b · a very long grey end that may give way"))

    def test_css(self):
        h = overlay()
        self.assertIn(".pbrow .who b{font-weight:800;flex:none}", h)
        self.assertIn(".pbrow .who b.pn{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis}", h)
        self.assertIn(".pbrow .m{color:var(--mute);font-size:12.5px;flex:none}", h)


@unittest.skipUnless(os.environ.get("IRONMON_AXE") or os.environ.get("IRONMON_BROWSER"),
                     "browser sweep: set IRONMON_BROWSER=1 (needs node and playwright)")
class LayoutSweep(unittest.TestCase):
    """tests/layout_sweep.js on the real server with a made-up log whose best run has a very long name."""

    def test_layout(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("needs node")
        saved = open(A.LOG_FILE, encoding="utf-8").read() if os.path.exists(A.LOG_FILE) else None
        self.addCleanup(self.put_back, A.LOG_FILE, saved)
        db, now = A.load(), time.time()
        gyms = ["Leader Roxanne", "Leader Brawly", "Leader Wattson", "Leader Flannery"]
        for i in range(1, 13):
            t, b = now - (13 - i) * 4 * 3600, i % 5
            r = A._new("emerald-kaizo", i, t)
            r.update(status="Died", starter=["Mudkip", "Treecko", "Torchic"][i % 3], badges=b, level=8 + 6 * b,
                     ended=t + 1500, playtime=1200 + 900 * b, furthest=gyms[b - 1] if b else None,
                     milestones=[{"name": m, "group": "Gym", "t": t + 60 * k} for k, m in enumerate(gyms[:b])],
                     killerTrainer="Leader Norman", cause="Crit",
                     splits={str(k): {"pt": 600 * k + 37 * i, "t": t + 600 * k} for k in range(1, b + 1)})
            if i % 3 == 0:   # short and very long text side by side: every row the same height anyway (pc-setup#44)
                r.update(notes=LONG + " " + LONG, tags=["seed of the week", "practice", "race"], location=LONG,
                         killerTrainer=LONG, killerMon="Exploud", cause="Status (sleep, para, burn, poison)")
            elif i % 3 == 1:
                r.update(notes="short", tags=["race"])
            db["attempts"][r["id"]] = r
        for i in range(1, 3):   # a second game: two of each heading, Personal bests row and game-and-mode row
            r = A._new("firered-standard", i, now - 7200 * i)
            r.update(status="Died", starter="Charmander", badges=1, level=14, ended=now - 7200 * i + 900, playtime=900,
                     furthest="Leader Brock", killerTrainer="Leader Brock")
            db["attempts"][r["id"]] = r
        r = A._new("emerald-kaizo", 13, now - 3600)
        r.update(status="Died", starter="Mudkip", badges=8, level=58, ended=now - 600, playtime=5400, furthest=LONG,
                 killerTrainer="Elite Four Sidney", cause="Crit")
        db["attempts"][r["id"]] = r
        A.save(db)
        port = box.start_server()
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "layout_sweep.js")
        out = subprocess.run([node_bin, script, f"http://127.0.0.1:{port}/"], capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
        if out.returncode == 2 and "Cannot find module 'playwright'" in out.stderr:
            self.skipTest("needs playwright for node")
        self.assertEqual(out.returncode, 0, out.stderr[-1500:])
        found = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(found, [], json.dumps(found, indent=1)[:4000])

    @staticmethod
    def put_back(path, text):
        if text is None:
            if os.path.exists(path):
                os.remove(path)
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)


if __name__ == "__main__":
    unittest.main()
