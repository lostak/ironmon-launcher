"""Pace on the stream overlay (2026-12-15): the run's latest badge against your fastest time to it (compute.pace).

The overlay (modules/stats/ironstats/overlay.html) shows a Pace row with ?pace=1, off unless asked for, and keeps to its
560 x 440 Browser Source: with every line showing, Where goes first (fitCard), and Pace itself goes last; on the bar it
goes after Progress. The Stats tab's overlay builder has a switch for it, the OBS scene keeps pace=1, and stream mode
writes the same line to pace.txt for an OBS Text source. The overlay's JS is run in node on made-up data.
"""
import json
import os
import shutil
import subprocess
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
from app import obs, stream, statslink  # noqa: E402

UI = ("Launcher", "ui", "index.html")
OVERLAY = ("modules", "stats", "ironstats", "overlay.html")
RUN = {"n": 31, "gameName": "Emerald", "rulesetName": "Kaizo", "status": "Running"}
AHEAD = {"badge": 2, "time": 1820, "best": 2330, "bestAttempt": 15, "delta": -510,
         "next": {"badge": 3, "best": 3803, "attempt": 3}}


def read(*parts):
    with open(os.path.join(box.root, *parts), encoding="utf-8") as f:
        return f.read()


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def node(js):
    out = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


class TextFile(unittest.TestCase):
    def test_pace_line(self):
        self.assertEqual(stream.pace_line(AHEAD),
                         "Pace: 8:30 ahead at badge 2 (0:30:20, best 0:38:50) - badge 3 to beat: 1:03:23")
        behind = {**AHEAD, "time": 6400, "best": 2330, "delta": 4070, "next": None}
        self.assertEqual(stream.pace_line(behind), "Pace: 1:07:50 behind at badge 2 (1:46:40, best 0:38:50)")
        self.assertEqual(stream.pace_line({**AHEAD, "time": 2330, "delta": 0, "next": None}),
                         "Pace: dead even at badge 2 (0:38:50, best 0:38:50)")
        first = {"badge": None, "time": None, "best": None, "bestAttempt": None, "delta": None,
                 "next": {"badge": 1, "best": 1147, "attempt": 20}}
        self.assertEqual(stream.pace_line(first), "Pace: badge 1 to beat: 0:19:07")
        self.assertEqual(stream.pace_line({**first, "badge": 4, "time": 5000, "next": {"badge": 5, "best": 7000, "attempt": 2}}),
                         "Pace: badge 4 at 1:23:20 - badge 5 to beat: 1:56:40")
        for nothing in (None, {}, "Pace", {"badge": None, "next": None}):
            self.assertEqual(stream.pace_line(nothing), "", nothing)
        self.assertTrue(stream.pace_line(AHEAD).isascii())

    def test_only_while_a_run_is_going(self):
        self.assertTrue(stream.counters({"run": RUN, "pace": AHEAD})["pace"].startswith("Pace: 8:30 ahead"))
        self.assertEqual(stream.counters({"run": {**RUN, "status": "Died"}, "pace": AHEAD})["pace"], "")
        self.assertEqual(stream.counters({"run": RUN, "pace": None})["pace"], "")
        self.assertEqual(stream.counters(None)["pace"], "")

    def test_stream_mode_writes_pace_txt(self):
        self.assertIn("pace", stream.FILES)
        with mock.patch.object(statslink, "set_overlay", lambda on: None), \
                mock.patch.object(statslink, "current", lambda: {"run": RUN, "pace": AHEAD, "totals": {}}):
            self.addCleanup(lambda: os.path.exists(stream.STORE) and os.remove(stream.STORE))
            st = stream.set_on(True)
            try:
                with open(st["files"]["pace"], encoding="utf-8") as f:
                    self.assertEqual(f.read(), stream.pace_line(AHEAD))
            finally:
                stream.set_on(False)


class Scene(unittest.TestCase):
    def test_the_scene_keeps_pace_and_the_card_size(self):
        self.assertEqual(obs.card_query("bg=transparent&next=0&pace=1"), "bg=transparent&next=0&pace=1")
        for bad in ("pace=0", "pace=2", "pace=yes", "pace=1x"):
            self.assertEqual(obs.card_query(bad), "", bad)
        self.assertEqual(obs.card_size("pace=1"), obs.CARD)          # the card fits it as it is (fitCard)
        self.assertEqual(obs.card_size("pace=1&scale=1.5"), (840, 660))

    def test_pace_txt_is_a_text_source(self):
        with mock.patch.object(statslink, "overlay_status", lambda: {"url": "http://127.0.0.1:47920/"}):
            got = obs.write_scene("bg=transparent&pace=1")
        with open(got["path"], encoding="utf-8") as f:
            d = json.load(f)
        by = {s["name"]: s for s in d["sources"]}
        self.assertTrue(by["Ironmon pace (text)"]["settings"]["file"].endswith("pace.txt"))
        self.assertTrue(by["Ironmon overlay card"]["settings"]["url"].endswith("?bg=transparent&pace=1"))
        self.assertTrue(os.path.exists(by["Ironmon pace (text)"]["settings"]["file"]))   # made now, filled later


@unittest.skipUnless(shutil.which("node"), "needs node")
class OverlayRow(unittest.TestCase):
    """paceHtml from the overlay page, in node."""

    def run_js(self, query, calls):
        h = read(*OVERLAY).replace("\r\n", "\n")
        js = "\n".join([
            f"const q = new URLSearchParams({json.dumps(query)});",
            between(h, "const SHOW_PACE =", "\n"),
            between(h, "const esc =", "\n"),
            between(h, "const clockT =", "\n// Progress (compute.overlay_progress)"),
            f"console.log(JSON.stringify([{calls}]));"])
        return node(js)

    def row(self, query, p, run=RUN):
        return self.run_js(query, f"paceHtml({json.dumps(p)}, {json.dumps(run)})")[0]

    def test_off_unless_asked_for(self):
        self.assertEqual(self.row("", AHEAD), "")
        self.assertEqual(self.row("pace=0", AHEAD), "")
        for on in ("pace=1", "pace=on", "pace=true"):
            self.assertIn('<div class="row pace">', self.row(on, AHEAD), on)

    def test_ahead_behind_and_even(self):
        ahead = self.row("pace=1", AHEAD)
        self.assertIn('<span class="rec g">&#9650; 8:30</span>', ahead)
        self.assertIn("Badge 2 <b>0:30:20</b>", ahead)
        self.assertIn('<span class="sub hide-bar">best 0:38:50</span>', ahead)
        self.assertIn('<span class="rec r">&#9660; 1:07:50</span>', self.row("pace=1", {**AHEAD, "time": 6400, "delta": 4070}))
        self.assertIn('<span class="rec m">Even</span>', self.row("pace=1", {**AHEAD, "time": 2330, "delta": 0}))

    def test_the_time_to_beat_before_there_is_one_to_compare(self):
        first = {"badge": None, "time": None, "best": None, "delta": None, "next": {"badge": 1, "best": 1147, "attempt": 20}}
        got = self.row("pace=1", first)
        self.assertIn("Badge 1 to beat <b>0:19:07</b>", got)
        self.assertNotIn('class="rec', got)

    def test_nothing_with_no_run_going_or_no_pace(self):
        self.assertEqual(self.row("pace=1", AHEAD, {**RUN, "status": "Died"}), "")
        self.assertEqual(self.row("pace=1", AHEAD, None), "")
        self.assertEqual(self.row("pace=1", None), "")
        self.assertEqual(self.row("pace=1", {"badge": None, "next": None}), "")


class CardBudget(unittest.TestCase):
    def setUp(self):
        self.html = read(*OVERLAY)

    def test_under_up_next(self):
        fn = between(self.html, "function render(d) {", "\n}")
        self.assertLess(fn.index("${nextHtml(d.nextBoss, r)}"), fn.index("${paceHtml(d.pace, r)}"))
        self.assertLess(fn.index("${paceHtml(d.pace, r)}"), fn.index('class="row hide-bar where"'))

    def test_the_card_still_fits_560_x_440(self):
        fn = between(self.html, "function fitCard() {", "\n}")
        self.assertIn('[[".where", "fit-where"], [".pbs", "fit-pb"], [".prog .row", "fit-cap"], [".pace", "fit-pace"]]', fn)
        self.assertIn(".card.fit-pace .pace{display:none}", self.html)
        self.assertEqual(obs.CARD, (560, 440))
        # during a celebration it stays: it's the moment the badge time is new
        self.assertIn(".card.cheering .next,.card.cheering .where,.card.cheering .prog{display:none}", self.html)

    def test_the_bar_drops_it_after_progress(self):
        fn = between(self.html, "function fitBar() {", "\n}")
        self.assertIn('[[".prog", "no-prog"], [".pace", "no-pace"], [".next", "no-next"], [".cheer", "no-best"],', fn)
        self.assertIn("body.bar.no-pace .pace{display:none}", self.html)


@unittest.skipUnless(shutil.which("node"), "needs node")
class Builder(unittest.TestCase):
    def run_js(self, calls, stored="{}"):
        html = read(*UI)
        js = (f"const localStorage = {{getItem: () => {json.dumps(stored)}}};\n"
              + html[html.index("const OV_KEY="):html.index("let ovBase=")]
              + f"\nconsole.log(JSON.stringify([{calls}]));")
        return node(js)

    def test_off_by_default_and_in_the_address_when_on(self):
        b = "http://127.0.0.1:47920/"
        got = self.run_js(", ".join(f'overlayUrl("{b}", {o})' for o in
                                    ("{}", "{pace: true}", "{pace: false}", "{pace: 1}", "{pace: true, next: false}",
                                     '{pace: true, layout: "bar"}')))
        self.assertEqual(got, [b + "?bg=transparent", b + "?bg=transparent&pace=1", b + "?bg=transparent",
                               b + "?bg=transparent", b + "?bg=transparent&next=0&pace=1",
                               b + "?layout=bar&bg=transparent&pace=1"])
        self.assertEqual(self.run_js("ovOpts.pace", stored=json.dumps({"pace": True})), [True])
        self.assertEqual(self.run_js("ovOpts.pace"), [False])
        # the Browser Source size doesn't change
        self.assertEqual(self.run_js("ovSize({pace: true}), ovSize({pace: true, prog: false})"), [[560, 440], [560, 360]])

    def test_a_switch_under_up_next(self):
        fn = between(read(*UI), "function overlayBuilder(base){", "\n// The preview is")
        self.assertLess(fn.index('ovSwitch("next","Up next"'), fn.index('ovSwitch("pace","Pace"'))
        self.assertIn("off by default", between(fn, 'ovSwitch("pace"', "\n"))


class Documented(unittest.TestCase):
    def test_help_whats_new_and_module_docs(self):
        help_page = read("docs", "pages", "stats-and-overlay.md")
        self.assertIn("`pace=1`", help_page)
        self.assertIn("`pace.txt`", help_page)
        self.assertIn("Pace on stream", read("Launcher", "app", "whatsnew.py"))
        self.assertIn("&pace=1", read("modules", "stats", "ironstats", "server.py"))
        self.assertIn("`pace=1`", read("modules", "stats", "INTEGRATION.md"))


if __name__ == "__main__":
    unittest.main()
