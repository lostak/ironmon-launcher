"""Progress on the stream overlay (2026-12-14): the Stats tab's Progress chart, cut down for stream size.

The overlay (modules/stats/ironstats/overlay.html) reads `progress` from /api/current (compute.overlay_progress: the
latest 30 attempts of the run's game and mode that are over) and draws them as columns under the best line: gold for a
new best, green a win, grey a reset, red a death, the run going now as an outlined column at the right end, and the
average of the last 5 as a line. ?progress=0 leaves it out, ?progress=badges / =level picks the measure. The bar
layout shows a small strip and drops it first when space runs out. The OBS scene's card is tall enough for it, and
the Stats tab's overlay panel says how to turn it off.

Also ?bg=transparent: it cleared the body only, so the page's own (html) background still painted the whole Browser
Source dark around the card; now the page is clear too, and so is the OBS scene's custom CSS. All attempts here are
made up.
"""
import json
import os
import re
import shutil
import subprocess
import unittest

import sandbox

box = sandbox.get()
from app import obs  # noqa: E402

OVERLAY = ("modules", "stats", "ironstats", "overlay.html")


def read(*parts):
    with open(os.path.join(box.root, *parts), encoding="utf-8") as f:
        return f.read()


def block(text, start, end="\n}\n"):
    i = text.index(start)
    return text[i:text.index(end, i) + len(end)]


# Emerald Kaizo: two deaths, a reset and a new best; Gen 3, so 8 badges
P = {"total": 34, "cap": 8, "pbs": 3, "since": 1, "by": "badges", "runs": [
    {"n": 31, "status": "Died", "badges": 1, "level": 15, "pb": False, "avgBadges": 1, "avgLevel": 15},
    {"n": 32, "status": "Reset", "badges": 0, "level": 6, "pb": False, "avgBadges": 0.5, "avgLevel": 10.5},
    {"n": 33, "status": "Died", "badges": 3, "level": 27, "pb": True, "avgBadges": 1.33, "avgLevel": 16},
    {"n": 34, "status": "Died", "badges": 2, "level": 22, "pb": False, "avgBadges": 1.5, "avgLevel": 17.5}]}


@unittest.skipUnless(shutil.which("node"), "needs node")
class Strip(unittest.TestCase):
    """progHtml run in node on made-up data: what a viewer sees."""

    def run_js(self, calls, opt=""):
        html = read(*OVERLAY)
        js = ('const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",\'"\':"&quot;"}[c]));\n'
              f"const PROG_OPT = {json.dumps(opt)}, SHOW_PROG = !['0','off','no','false'].includes(PROG_OPT);\n"
              + block(html, "function progScale(p, by, live) {") + block(html, "function progHtml(p, r, isBest, caption) {")
              + f"const P = {json.dumps(P)};\nconsole.log(JSON.stringify([{calls}]));")
        out = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def cols(self, h):
        return re.findall(r'<span class="pc ([^"]*)"><i style="height:([\d.]+)%"></i></span>', h)

    def test_columns_new_bests_and_the_run_going_now(self):
        h, = self.run_js('progHtml(P, {status: "Running", badges: 4, level: 30}, false)')
        cols = self.cols(h)
        self.assertEqual([c for c, _ in cols], ["Died", "Reset", "Died pb", "Died", "Running now"])
        # badges, one past the most earned (4 with the run going now): 1 of 5 is 20%, a reset with none still shows
        self.assertEqual([float(v) for _, v in cols], [20, 0, 60, 40, 80])
        self.assertIn('<span class="pn">Last 4 &middot; <b class="g">3</b> new bests &middot; newest <b>1</b> run ago</span>', h)
        self.assertIn('<svg viewBox="0 0 5 100" preserveAspectRatio="none"', h)        # n counts the run going now
        self.assertIn('points="0.5,80.00 1.5,90.00 2.5,73.40 3.5,70.00"', h)            # column i's middle, its average

    def test_the_run_going_now_is_gold_while_it_is_the_best(self):
        h, = self.run_js('progHtml(P, {status: "Running", badges: 4, level: 30}, true)')
        self.assertEqual(self.cols(h)[-1][0], "Running pb now")

    def test_no_live_column_once_the_run_is_over(self):
        for status in ("Died", "Won"):
            h, = self.run_js(f'progHtml(P, {{status: "{status}", badges: 3}}, false)')
            self.assertEqual(len(self.cols(h)), 4)
            self.assertIn('viewBox="0 0 4 100"', h)

    def test_a_win_gets_the_top_row(self):
        h, = self.run_js('progHtml({...P, runs: [...P.runs, {n: 35, status: "Won", badges: 8, level: 60, pb: true, avgBadges: 2.8}]}, null, false)')
        self.assertEqual(float(self.cols(h)[-1][1]), 100)
        self.assertAlmostEqual(float(self.cols(h)[2][1]), 100 * 3 / 9, places=1)          # 9 rows: 8 badges and Won

    def test_level_when_the_server_says_or_the_address_asks(self):
        by_level = 'progHtml({...P, by: "level"}, null, false)'
        h, = self.run_js(by_level)
        self.assertEqual([float(v) for _, v in self.cols(h)], [50, 20, 90, 73.33])          # up to Lv 30
        h, = self.run_js(by_level, opt="badges")
        self.assertEqual([float(v) for _, v in self.cols(h)], [25, 0, 75, 50])              # up to 4 badges
        h, = self.run_js("progHtml(P, null, false)", opt="level")
        self.assertEqual(float(self.cols(h)[0][1]), 50)

    def test_few_runs_and_wording(self):
        one = '{total: 1, cap: 8, pbs: 0, since: 1, by: "level", runs: [{n: 1, status: "Died", badges: 0, level: 9, pb: false, avgLevel: 9}]}'
        h, = self.run_js(f"progHtml({one}, null, false)")
        self.assertIn('<span class="pn">1 run &middot; <b class="g">0</b> new bests</span>', h)
        self.assertNotIn("<svg", h)                                                        # one point is no line
        self.assertIn("--n:1", h)
        h, = self.run_js('progHtml({...P, since: 0, total: 4}, null, false)')
        self.assertIn("4 runs &middot;", h)
        self.assertIn("&middot; newest: last run</span>", h)

    def test_nothing_without_attempts_over_or_switched_off(self):
        self.assertEqual(self.run_js('progHtml(null, null, false), progHtml({...P, runs: []}, null, false)'), ["", ""])
        for off in ("0", "off"):
            self.assertEqual(self.run_js("progHtml(P, null, false)", opt=off), [""])

    def test_server_numbers_are_escaped(self):
        h, = self.run_js('progHtml({...P, pbs: "<b>", since: "<i>", runs: P.runs.map(r => ({...r, status: "<x>"}))}, null, false)')
        self.assertNotIn("<x>", h)
        self.assertNotIn("<i>", h.replace('<i style', ""))
        self.assertIn("&lt;b&gt;", h)


class Overlay(unittest.TestCase):
    def setUp(self):
        self.html = read(*OVERLAY)

    def test_under_the_best_line(self):
        fn = block(self.html, "function render(d) {")
        self.assertLess(fn.index("bestLine(d.best)"), fn.index("progHtml(d.progress, r, d.isBest)"))
        self.assertLess(fn.index("progHtml(d.progress"), fn.index('class="foot"'))

    def test_address_options(self):
        self.assertIn('const PROG_OPT = (q.get("progress") || "").toLowerCase();', self.html)
        self.assertIn('const SHOW_PROG = !["0", "off", "no", "false"].includes(PROG_OPT);', self.html)

    def test_legible_at_stream_size(self):
        self.assertRegex(self.html, r"\.pplot\{position:relative;height:(4[89]|[5-9]\d)px")      # at least 48 px tall
        self.assertIn(".pc i{display:block;width:100%;min-height:3px", self.html)            # a run with nothing shows
        self.assertIn("calc(var(--n) * 18px)", self.html)                                   # a few runs stay columns
        self.assertIn("vector-effect:non-scaling-stroke", self.html)

    def test_the_bar_drops_progress_before_up_next(self):
        fn = block(self.html, "function fitBar() {")
        # one list of steps, tried in order until the bar fits (a celebration adds two more after these, 2026-12-14)
        self.assertIn('[[".prog", "no-prog"], [".pace", "no-pace"], [".next", "no-next"],', fn)   # Pace: 2026-12-15
        self.assertIn("b.classList.remove(...steps.map(x => x[1]))", fn)
        self.assertIn("body.bar.no-prog .prog{display:none}", self.html)
        self.assertIn("body.bar .pc:nth-last-child(n+21){display:none}", self.html)        # the latest 20 in a bar


class TransparentBackground(unittest.TestCase):
    def test_the_page_and_the_body_are_clear(self):
        html = read(*OVERLAY)
        self.assertIn('if (q.get("bg") === "transparent") document.documentElement.classList.add("clear");', html)
        self.assertIn("html.clear,html.clear body{background:transparent}", html)
        self.assertIn("html,body{background:var(--bg)", html)              # without it, the dark page as before
        self.assertNotIn("body.clear", html)

    def test_obs_clears_both(self):
        d = obs.collection("http://127.0.0.1:47920/?bg=transparent", {})
        css = {s["name"]: s for s in d["sources"]}["Ironmon overlay card"]["settings"]["css"]
        self.assertEqual(css, "html, body { background-color: rgba(0,0,0,0); }")


class SceneAndDocs(unittest.TestCase):
    def test_obs_card_fits_every_line(self):
        self.assertGreaterEqual(obs.CARD[1], 420)
        d = obs.collection("http://127.0.0.1:47920/?bg=transparent", {})
        card = {s["name"]: s for s in d["sources"]}["Ironmon overlay card"]["settings"]
        self.assertEqual((card["width"], card["height"]), obs.CARD)

    def test_documented(self):
        self.assertIn("&progress=0", read("modules", "stats", "ironstats", "server.py"))
        page = read("docs", "pages", "stats-and-overlay.md")
        self.assertIn("| `progress=0` |", page)
        self.assertIn("560 × 440", page)
        self.assertIn("`?progress=0`", read("modules", "stats", "INTEGRATION.md"))
        # the Stats tab's overlay builder (2026-12-14) has a switch for it instead of a note to edit the address
        html = read("Launcher", "ui", "index.html")
        self.assertIn('ovSwitch("prog","Progress"', html)
        self.assertIn('p.push("progress=0")', html)


if __name__ == "__main__":
    unittest.main()
