"""Up next on the stream overlay (2026-12-12): the run's next big fight and your record against it.

The overlay (modules/stats/ironstats/overlay.html) reads nextBoss from /api/current and shows it on the card and the
bar while a run is going, and nothing at all with no run, no boss left to name, or ?next=0. Stream mode writes the
same line to next.txt for an OBS Text source; the OBS scene's card is tall enough for it. The Stats tab's overlay
panel has a Copy button per address. All attempts here are made up.
"""
import os
import re
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
from app import obs, stream, statslink  # noqa: E402

BRAWLY = {"label": "Badge 2", "name": "Leader Brawly", "badge": 2, "won": 13, "lost": 5, "fights": 18,
          "winRate": 0.7222}
FIRST = {"label": "Badge 7", "name": "Tate & Liza", "badge": 7, "won": 0, "lost": 0, "fights": 0, "winRate": None}
RUN = {"n": 22, "gameName": "Emerald", "rulesetName": "Kaizo", "status": "Running"}


def read(*parts):
    with open(os.path.join(box.root, *parts), encoding="utf-8") as f:
        return f.read()


def block(text, start):
    i = text.index(start)
    return text[i:text.index("\n}", i)]


class TextCounter(unittest.TestCase):
    def test_up_next_line(self):
        self.assertEqual(stream.up_next(BRAWLY), "Up next: Leader Brawly, 13-5 (72%)")
        self.assertEqual(stream.up_next(FIRST), "Up next: Tate & Liza, first time")
        for nothing in (None, {}, {"name": ""}, "Leader Brawly"):
            self.assertEqual(stream.up_next(nothing), "")

    def test_only_while_a_run_is_going(self):
        self.assertEqual(stream.counters({"run": RUN, "nextBoss": BRAWLY})["next"], "Up next: Leader Brawly, 13-5 (72%)")
        self.assertEqual(stream.counters({"run": {**RUN, "status": "Died"}, "nextBoss": BRAWLY})["next"], "")
        self.assertEqual(stream.counters({"run": RUN, "nextBoss": None})["next"], "")
        self.assertEqual(stream.counters(None)["next"], "")

    def test_stream_mode_writes_next_txt(self):
        with mock.patch.object(statslink, "set_overlay", lambda on: None), \
                mock.patch.object(statslink, "current", lambda: {"run": RUN, "nextBoss": FIRST, "totals": {}}):
            self.addCleanup(lambda: os.path.exists(stream.STORE) and os.remove(stream.STORE))
            st = stream.set_on(True)
            try:
                with open(st["files"]["next"], encoding="utf-8") as f:
                    self.assertEqual(f.read(), "Up next: Tate & Liza, first time")
            finally:
                stream.set_on(False)


class Scene(unittest.TestCase):
    def test_card_is_tall_enough_and_next_is_a_text_source(self):
        self.assertGreaterEqual(obs.CARD[1], 340)          # HP + Up next + a New PB line fit without cutting the footer
        d = obs.collection("http://127.0.0.1:47920/?bg=transparent", {"next": r"C:\x\next.txt"})
        by = {s["name"]: s for s in d["sources"]}
        card = by["Ironmon overlay card"]["settings"]
        self.assertEqual((card["width"], card["height"]), obs.CARD)
        item = by["Ironmon"]["settings"]["items"][1]
        self.assertEqual((item["bounds"]["x"], item["bounds"]["y"]), obs.CARD)
        self.assertEqual(by["Ironmon next (text)"]["settings"]["file"], r"C:\x\next.txt")
        self.assertIn("next", stream.status()["files"])


class Overlay(unittest.TestCase):
    def setUp(self):
        self.html = read("modules", "stats", "ironstats", "overlay.html")

    def test_hidden_with_no_run_no_boss_or_switched_off(self):
        fn = block(self.html, "function nextHtml(n, r) {")
        self.assertIn('if (!SHOW_NEXT || !n || !n.name || !r || r.status !== "Running") return "";', fn)
        self.assertIn("esc(n.name)", fn)
        self.assertIn("esc(n.label)", fn)
        self.assertIn("First time", fn)
        self.assertRegex(self.html, r'const SHOW_NEXT = !\["0", "off", "no", "false"\]\.includes\(\(q\.get\("next"\)')

    def test_shown_after_the_badges(self):
        fn = block(self.html, "function render(d) {")
        self.assertLess(fn.index("Badges"), fn.index("nextHtml(d.nextBoss, r)"))
        self.assertIn("fitBar();", fn)

    def test_record_coloured_like_an_hp_bar(self):
        self.assertIn('function recClass(rate) { return rate >= 0.5 ? "g" : rate >= 0.25 ? "y" : "r"; }', self.html)
        for c in ("g", "y", "r", "m"):
            self.assertRegex(self.html, r"\.rec\.%s\{color:" % c)

    def test_the_bar_drops_it_rather_than_overflowing(self):
        fn = block(self.html, "function fitBar() {")
        self.assertIn('getBoundingClientRect().right > innerWidth', fn)
        self.assertIn("body.bar.no-next .next{display:none}", self.html)

    def test_documented(self):
        self.assertIn("&next=0 (no Up next)", read("modules", "stats", "ironstats", "server.py"))
        self.assertIn("| `next=0` |", read("docs", "pages", "stats-and-overlay.md"))
        self.assertIn("`?next=0`", read("modules", "stats", "INTEGRATION.md"))


class Panel(unittest.TestCase):
    def test_copy_button_and_up_next_switch(self):
        # since 2026-12-14 the overlay builder: one address that follows the switches, with a Copy button, in the plain
        # overlay panel and in stream mode alike (tests/test_overlay_builder.py covers it in full)
        html = read("Launcher", "ui", "index.html")
        fn = block(html, "function renderOverlay(o){")
        self.assertEqual(fn.count("${overlayBuilder(base)}"), 2)
        self.assertIn('data-copyurl="${esc(url)}"', html)
        self.assertIn("navigator.clipboard.writeText(b.dataset.copyurl)", html)
        self.assertIn('ovSwitch("next","Up next"', html)
        self.assertIn('p.push("next=0")', html)

if __name__ == "__main__":
    unittest.main()
