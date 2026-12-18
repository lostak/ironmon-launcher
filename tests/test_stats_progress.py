"""Stats tab: the Progress chart (2026-12-12).

Every attempt that's over (died, won or reset), oldest on the left, as a column of how far it got (badges or level),
with a gold column for each new best, a moving average of 5 as a line, and a click on a column opening that attempt's
run card. These check the page reads what /api/stats sends (ironstats.compute.progress), escapes what a player typed,
picks badges or level the way Help says, and that the server sends it per game and mode.
"""
import json
import os
import re
import shutil
import subprocess
import unittest
import urllib.request

import sandbox

box = sandbox.get()
A = box.attempts


def page():
    with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
        return f.read()


def block(html, start, end="\n}\n"):
    i = html.index(start)
    return html[i:html.index(end, i) + len(end)]


class ProgressPanel(unittest.TestCase):
    def test_panel_is_on_the_stats_tab(self):
        html = page()
        stats = html[html.index('<section id="stats"'):html.index("</section>", html.index('<section id="stats"'))]
        self.assertIn('<h3>Progress <span class="note" id="sProgNote"></span></h3><div id="sProg"></div>', stats)
        self.assertLess(stats.index('id="sProg"'), stats.index('id="sBosses"'))
        self.assertIn("renderProgress(d);", block(html, "function renderStats(d){"))

    def test_reads_the_fields_the_api_sends(self):
        js = block(page(), "function renderProgress(d){")
        for field in ("p.runs", "p.total", "p.pbs", "p.since", "r.pb", "r.id", "r.status", "x.progress"):
            self.assertIn(field, js)
        tip = block(page(), "function progTip(r){", "}\n")
        for field in ("r.n", "r.starter", "r.badges", "r.furthest", "r.level"):
            self.assertIn(field, tip)
        self.assertIn('title="${esc(progTip(r))}"', js)                    # a starter typed by hand is escaped
        self.assertIn('data-card="${esc(r.id)}"', js)
        self.assertIn("esc(r.status)", js)

    def test_a_column_opens_the_run_card_and_the_chips_switch(self):
        html = page()
        click = block(html, '$("sProg").onclick=e=>{', "};\n")
        self.assertIn("openCard(b.dataset.card)", click)
        self.assertIn('localStorage.setItem("ironmon.progBy",progBy)', click)
        self.assertIn("renderProgress(progD)", click)                       # no new request to switch

    def test_most_played_game_with_several_in_view(self):
        js = block(page(), "function renderProgress(d){")
        self.assertIn('d.byProfile.find(x=>x.progress)', js)
        self.assertIn("your most played", js)

    def test_line_lines_up_with_the_columns(self):
        html = page()
        js = block(html, "function renderProgress(d){")
        self.assertIn('viewBox="0 0 ${n} 100" preserveAspectRatio="none"', js)
        self.assertIn("`${i+.5},", js)                                     # column i's middle
        self.assertIn("vector-effect:non-scaling-stroke", html)
        self.assertIn(".prog .pin{position:absolute;top:0;bottom:0;left:0;width:min(100%,calc(var(--n) * 30px))}", html)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_scale_and_auto_pick(self):
        html = page()
        script = block(html, "function progScale(p,by){") + r"""
const runs=[{status:"Died",badges:0,level:9},{status:"Died",badges:2,level:24},{status:"Won",badges:8,level:52}];
const b=progScale({runs,cap:8},"badges"),l=progScale({runs,cap:8},"level"),few=progScale({runs:runs.slice(0,2),cap:8},"badges");
const g2=progScale({runs:[{status:"Died",badges:11,level:40}],cap:16},"badges");
console.log(JSON.stringify({b:[b.top,b.val(runs[2]),b.val(runs[1]),b.ticks.map(t=>t[1])],l:[l.top,l.val(runs[2]),l.ticks.map(t=>t[1])],
  few:[few.top,few.ticks.map(t=>t[1])],g2:[g2.top,g2.ticks.map(t=>t[1])]}));"""
        out = json.loads(subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=True, encoding="utf-8", errors="replace").stdout)
        self.assertEqual(out["b"], [9, 9, 2, ["0", "2", "4", "6", "8", "Won"]])  # a win is drawn on a row of its own
        self.assertEqual(out["l"], [60, 52, ["Lv 0", "Lv 10", "Lv 20", "Lv 30", "Lv 40", "Lv 50", "Lv 60"]])
        self.assertEqual(out["few"], [3, ["0", "1", "2", "3"]])               # one badge past the most earned
        self.assertEqual(out["g2"], [12, ["0", "4", "8", "12"]])
        auto = re.search(r'auto=(runs\.filter\(.*?\)\.length\*4>=runs\.length)\?"badges":"level"', page())
        self.assertIsNotNone(auto, "badges once a quarter of the runs earned one, else level")


class ProgressFromTheServer(unittest.TestCase):
    def test_api_stats_sends_progress(self):
        box.reset_log()
        db = A._blank()
        for n, (status, badges, level) in enumerate((("Died", 0, 9), ("Died", 1, 15), ("Reset", 0, 6), ("Died", 2, 21),
                                                     ("Running", 1, 12)), start=1):
            r = A._new("emerald-kaizo", n, 1765000000 + n * 3600)
            r.update(status=status, starter="Mudkip", badges=badges, level=level,
                     ended=None if status == "Running" else r["started"] + 1800)
            db["attempts"][r["id"]] = r
        A.save(db)
        port = box.start_server()
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/stats", timeout=10) as resp:
            d = json.loads(resp.read())
        p = d["overall"]["progress"]
        self.assertEqual([r["n"] for r in p["runs"]], [1, 2, 3, 4])
        self.assertEqual([r["pb"] for r in p["runs"]], [True, True, False, True])
        self.assertEqual((p["total"], p["cap"], p["pbs"], p["since"]), (4, 8, 3, 0))
        self.assertEqual(p["runs"][0]["id"], "emerald-kaizo#1")               # what a click hands to /api/recap
        self.assertEqual(d["byProfile"][0]["progress"]["total"], 4)


if __name__ == "__main__":
    unittest.main()
