"""A celebration on the stream overlay when the run beats a big fight (2026-12-14).

When the tracker sees a gym leader, an Elite Four member, the champion or a rival beaten, the overlay card shows it for
a few seconds: the badge (or Elite Four, Champion, Rival) in big gold letters, who fell, and what makes it special
(the first time any attempt of the game and mode beat them, further than any run before, your record against them now).
The overlay reads it from /api/current ("milestone", ironstats compute.milestone); ?cheer= sets the seconds (0 turns
it off, show keeps it up). The Stats tab's overlay builder has a picker for it and a "Show a win" button for the
preview. The overlay's JS is run in node on made-up data; the attempts here are made up too.
"""
import json
import os
import re
import shutil
import subprocess
import unittest

import sandbox

box = sandbox.get()
A = box.attempts
from app import obs, statslink  # noqa: E402

UI = ("Launcher", "ui", "index.html")
OVERLAY = ("modules", "stats", "ironstats", "overlay.html")
T0 = 1765000000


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


def ev(n, t, typ="status", **kw):
    return {"profile": "emerald-kaizo", "attempt": n, "t": T0 + t, "type": typ, **kw}


def beat(n, t, trainer, group="Gym"):
    return ev(n, t, "battle_end", outcome="won", battle={"trainer": trainer, "group": group})


class FromTheTracker(unittest.TestCase):
    """Tracker events -> the attempt log -> statslink.current()["milestone"], as the overlay gets it."""

    def setUp(self):
        box.reset_log()

    def play(self, *events):
        db = A._blank()
        for e in events:
            A.apply_event(db, e)
        A.save(db)
        return statslink.current()["milestone"]

    def test_a_first_badge_further_than_ever(self):
        m = self.play(ev(1, 0), beat(1, 60, "LEADER ROXANNE"),
                      ev(1, 100, "game_over", result="lost", battle={"trainer": "LEADER BRAWLY", "group": "Gym"}),
                      ev(2, 200), beat(2, 260, "LEADER ROXANNE"), beat(2, 400, "LEADER BRAWLY"))
        self.assertEqual({k: m[k] for k in ("name", "label", "badge", "t", "first", "furthest", "won", "lost")},
                         {"name": "Leader Brawly", "label": "Badge 2", "badge": 2, "t": T0 + 400, "first": True,
                          "furthest": True, "won": 1, "lost": 1})

    def test_a_win_seen_before_and_a_trainer_that_is_not_a_big_fight(self):
        m = self.play(ev(1, 0), beat(1, 60, "LEADER ROXANNE"), ev(1, 100, "game_over", result="lost"),
                      ev(2, 200), beat(2, 260, "LEADER ROXANNE"), beat(2, 300, "YOUNGSTER CALVIN", "Other"))
        self.assertEqual((m["name"], m["first"], m["furthest"], m["won"]), ("Leader Roxanne", False, False, 2))

    def test_nothing_once_the_run_is_over(self):
        m = self.play(ev(1, 0), beat(1, 60, "LEADER ROXANNE"),
                      ev(1, 100, "game_over", result="lost", battle={"trainer": "LEADER BRAWLY", "group": "Gym"}))
        self.assertIsNone(m)                                                  # the recap card's turn


@unittest.skipUnless(shutil.which("node"), "needs node")
class OverlayPage(unittest.TestCase):
    """cheerFor / cheerHtml from the overlay page, in node with a made-up /api/current."""

    def setUp(self):
        self.html = read(*OVERLAY)

    def run_js(self, query, calls):
        h = self.html.replace("\r\n", "\n")
        js = "\n".join([
            f"const q = new URLSearchParams({json.dumps(query)});",
            between(h, "const CHEER_OPT =", "\nconst esc ="),
            between(h, "const esc =", "\n"),
            between(h, "function recClass(rate)", "\n"),
            between(h, "function cheerFor(d) {", "\n// The bar is one line"),
            f"console.log(JSON.stringify([{calls}]));"])
        return node(js)

    NOW = 1765000500
    RUN = {"status": "Running", "n": 21}
    WATTSON = {"id": "emerald-kaizo#21:2", "name": "Leader Wattson", "label": "Badge 3", "badge": 3, "t": NOW - 3,
               "count": 3, "first": True, "furthest": True, "won": 1, "lost": 2}

    def d(self, **kw):
        base = {"run": self.RUN, "milestone": self.WATTSON, "nextBoss": None, "generated": self.NOW}
        base.update(kw)
        return json.dumps(base)

    def shown(self, query, **kw):
        return self.run_js(query, f"cheerFor({self.d(**kw)})")[0]

    def test_for_a_few_seconds_after_the_win(self):
        self.assertEqual(self.shown("")["id"], "emerald-kaizo#21:2")
        old = {**self.WATTSON, "t": self.NOW - 13}
        self.assertIsNone(self.shown("", milestone=old))                     # 12 s by default
        self.assertIsNotNone(self.shown("cheer=20", milestone=old))
        self.assertIsNone(self.shown("cheer=20", milestone={**old, "t": self.NOW - 21}))
        self.assertIsNotNone(self.shown("cheer=9999", milestone={**old, "t": self.NOW - 100}))   # 120 s at most
        self.assertIsNone(self.shown("cheer=9999", milestone={**old, "t": self.NOW - 121}))
        self.assertIsNotNone(self.shown("", milestone={**old, "t": self.NOW + 3}))   # a clock a little ahead
        for off in ("cheer=0", "cheer=off", "cheer=no"):
            self.assertIsNone(self.shown(off), off)

    def test_only_while_the_run_is_going(self):
        self.assertIsNone(self.shown("", run={**self.RUN, "status": "Died"}))
        self.assertIsNone(self.shown("", run=None))
        self.assertIsNone(self.shown("", milestone=None))

    def test_show_keeps_it_up_or_makes_one_up_marked_preview(self):
        self.assertEqual(self.shown("cheer=show", milestone={**self.WATTSON, "t": 1})["name"], "Leader Wattson")
        brawly = {"label": "Badge 2", "name": "Leader Brawly", "badge": 2, "won": 13, "lost": 5}
        p = self.shown("cheer=show", milestone=None, nextBoss=brawly)
        self.assertEqual((p["preview"], p["name"], p["badge"], p["won"], p["lost"], p["first"]),
                         (True, "Leader Brawly", 2, 14, 5, False))
        p = self.shown("cheer=show", milestone=None)
        self.assertEqual((p["preview"], p["label"], p["name"], p["first"]), (True, "Badge 1", "Gym Leader", True))

    def test_what_the_card_says(self):
        w = json.dumps(self.WATTSON)
        first, again = self.run_js("", f"cheerHtml({w}), cheerHtml({w})")
        self.assertIn('<div class="cheer pop" role="status">', first)       # pops in once per win, not every redraw
        self.assertIn('<div class="cheer" role="status">', again)
        self.assertIn('<div class="big">Badge 3</div>', first)
        self.assertIn("<b>Leader Wattson</b> <span>defeated</span>", first)
        self.assertIn('<span class="chip first">First time ever</span>', first)
        self.assertIn('<span class="chip far">Furthest ever</span>', first)
        self.assertIn('<span class="chip rec y">Record 1&ndash;2</span>', first)   # 33%: yellow, like Up next's record
        e4 = json.dumps({"id": "x", "name": "Elite Four <Sidney>", "label": "Elite Four", "badge": None,
                         "first": False, "furthest": False, "won": 1, "lost": 0})
        h = self.run_js("", f"cheerHtml({e4}), cheerHtml(null)")
        self.assertIn('<div class="big">Elite Four</div>', h[0])
        self.assertIn("Elite Four &lt;Sidney&gt;", h[0])                    # names are escaped
        self.assertNotIn('class="chips"', h[0])                               # one fight: no record, nothing special
        self.assertEqual(h[1], "")
        prev = json.dumps({"id": "preview", "preview": True, "label": "Badge 1", "badge": 1, "name": "Gym Leader",
                           "first": True, "won": 1, "lost": 0})
        self.assertIn('<span class="chip pre">Preview</span>', self.run_js("", f"cheerHtml({prev})")[0])


class CardAndBar(unittest.TestCase):
    def setUp(self):
        self.html = read(*OVERLAY)

    def test_on_the_card_under_the_title(self):
        fn = between(self.html, "function render(d) {", "\n}")
        self.assertLess(fn.index('<span class="att num">'), fn.index("${cheerHtml(cheer)}"))
        self.assertLess(fn.index("${cheerHtml(cheer)}"), fn.index('<span class="lbl">Ironmon</span>'))
        self.assertIn('card.classList.toggle("cheering", !!cheer);', fn)
        self.assertIn("if (cheer && cheerPopped !== cheer.id) flash();", fn)   # the card flashes like a New PB

    def test_the_card_keeps_its_obs_size(self):
        # Up next, Where and Progress step aside while it shows, so the 560 x 440 Browser Source still fits
        self.assertIn(".card.cheering .next,.card.cheering .where,.card.cheering .prog{display:none}", self.html)
        self.assertIn('<div class="row hide-bar where">', self.html)

    def test_the_bar_drops_the_rest_before_the_badge(self):
        fn = between(self.html, "function fitBar() {", "\n}")
        self.assertIn('[[".prog", "no-prog"], [".pace", "no-pace"], [".next", "no-next"], [".cheer", "no-best"],\n'
                      '                 [".cheer .chips", "no-chips"]]', fn)          # Pace (?pace=1) since 2026-12-15
        self.assertIn("body.bar.no-best .best,body.bar.no-chips .cheer .chips{display:none}", self.html)

    def test_sparks_never_jump_on_a_redraw(self):
        # the card is redrawn every 2 s: the sparks' cycle is 2 s, the stars' 1 s
        self.assertIn("animation:spark 2s linear infinite", self.html)
        self.assertIn("animation:twinkle 1s steps(2) infinite", self.html)
        self.assertIn("setInterval(tick, 2000);", self.html)


@unittest.skipUnless(shutil.which("node"), "needs node")
class Builder(unittest.TestCase):
    """The Stats tab's overlay builder: a Celebrate a big win picker and Show a win for the preview."""

    def run_js(self, calls, stored="{}"):
        html = read(*UI)
        js = (f"const localStorage = {{getItem: () => {json.dumps(stored)}}};\n"
              + html[html.index("const OV_KEY="):html.index("let ovBase=")]
              + f"\nconsole.log(JSON.stringify([{calls}]));")
        return node(js)

    def test_the_address(self):
        b = "http://127.0.0.1:47920/"
        got = self.run_js(", ".join(f'overlayUrl("{b}", {o})' for o in
                                    ('{}', '{cheer: "12"}', '{cheer: "0"}', '{cheer: "30"}', '{cheer: 8}',
                                     '{cheer: "15"}', '{cheer: "show"}', '{recap: "40", cheer: "20"}')))
        self.assertEqual(got, [b + "?bg=transparent", b + "?bg=transparent", b + "?bg=transparent&cheer=0",
                               b + "?bg=transparent&cheer=30", b + "?bg=transparent&cheer=8", b + "?bg=transparent",
                               b + "?bg=transparent", b + "?bg=transparent&recap=40&cheer=20"])
        self.assertEqual(self.run_js("ovOpts.cheer", stored=json.dumps({"cheer": "20"})), ["20"])
        self.assertEqual(self.run_js("ovOpts.cheer", stored=json.dumps({"cheer": "<x>"})), ["12"])

    def test_show_a_win_is_only_in_the_preview(self):
        b = "http://127.0.0.1:47920/"
        got = self.run_js(", ".join(f'ovFrameUrl("{b}", {o}, {d})' for o, d in
                                    (('{}', "true"), ('{}', "false"), ('{cheer: "30"}', "true"), ('{bg: false}', "true"),
                                     ('{cheer: "0"}', "true"))))
        self.assertEqual(got, [b + "?bg=transparent&cheer=show", b + "?bg=transparent",
                               b + "?bg=transparent&cheer=show", b + "?cheer=show", b + "?bg=transparent&cheer=0"])
        html = read(*UI)
        fn = between(html, "function overlayBuilder(base){", "\n// The preview is")
        self.assertIn('ovSelect("cheer","Celebrate a big win",OV_CHEERS)', fn)
        self.assertIn('data-ovdemo aria-pressed="${ovDemo&&o.cheer!=="0"}"', fn)
        self.assertIn('<code>${esc(url)}</code>', fn)                        # Copy address never gets cheer=show
        self.assertIn('data-copyurl="${esc(url)}"', fn)

    def test_the_overlay_reads_every_value(self):
        page, html = read(*OVERLAY), read(*UI)
        values = re.findall(r'\["(\d+)","', between(html, "const OV_CHEERS=", "\n"))
        self.assertEqual(values, ["0", "8", "12", "20", "30"])
        self.assertIn('const CHEER_OPT = (q.get("cheer") || "").toLowerCase();', page)
        self.assertIn('+CHEER_OPT > 0 ? Math.min(+CHEER_OPT, 120) : 12', page)   # the builder's default is the page's

    def test_the_obs_scene_keeps_it(self):
        self.assertEqual(obs.card_query("bg=transparent&cheer=20"), "bg=transparent&cheer=20")
        for v in ("0", "8", "20", "30"):
            self.assertEqual(obs.card_query("cheer=" + v), "cheer=" + v)
        for bad in ("cheer=12", "cheer=show", "cheer=99", "cheer=-1", "cheer=20x"):
            self.assertEqual(obs.card_query(bad), "", bad)
        self.assertEqual(obs.card_size("cheer=30"), obs.CARD)                 # it fits the card as it is


class Documented(unittest.TestCase):
    def test_help_and_whats_new(self):
        help_page = read("docs", "pages", "stats-and-overlay.md")
        self.assertIn("cheer=", help_page)
        self.assertIn("Show a win", help_page)
        self.assertIn("Celebrate a big win", read("Launcher", "app", "whatsnew.py"))


if __name__ == "__main__":
    unittest.main()
