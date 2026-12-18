"""Stats tab: What ends my runs (2026-12-15).

The Stats tab only listed the trainers that ended the most runs ("Who ends runs"). This panel shows, per game and mode,
the trainers, Pokemon and situations that end runs, how many of the latest 10 attempts each ended against the 10
before, the latest 20 attempts as a strip, and a few tips built only from the log (ironstats compute.death_insights).
These go from tracker events to /api/stats, then run the page's renderEnds in node on what it sends. All made up.
"""
import json
import os
import shutil
import subprocess
import unittest
import urllib.request

import sandbox

box = sandbox.get()
A = box.attempts
T0 = 1765000000


def page():
    with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
        return f.read()


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def ev(profile, n, t, typ="status", **kw):
    return {"profile": profile, "attempt": n, "t": T0 + n * 3600 + t, "type": typ, **kw}


def lost(profile, n, badges, battle, location, level=12):
    return [ev(profile, n, 0, badges=0, playtime=20, lead={"species": "Mudkip", "level": 5}, location="Route 101"),
            *[ev(profile, n, 100 + b, "battle_end", outcome="won", badges=b, playtime=600 * b,
                 battle={"trainer": ["LEADER ROXANNE", "LEADER BRAWLY", "LEADER WATTSON"][b - 1], "group": "Gym"})
              for b in range(1, badges + 1)],
            ev(profile, n, 900, badges=badges, playtime=3000, lead={"species": "Marshtomp", "level": level},
               location=location),
            ev(profile, n, 1000, "game_over", result="lost", badges=badges, playtime=3100, location=location,
               battle=battle)]


BRAWLY = {"trainer": "LEADER BRAWLY", "group": "Gym", "enemy": {"species": "Makuhita", "level": 19}}
ZUBAT = {"wild": True, "enemy": {"species": "Zubat", "level": 14}}


def calvin(n):
    return {"trainer": f"YOUNGSTER CALVIN {n}", "group": "Other", "enemy": {"species": f"Mon{n}", "level": 9}}


class FromTheTracker(unittest.TestCase):
    """Tracker events -> the attempt log -> /api/stats, as the page gets it."""

    @classmethod
    def setUpClass(cls):
        box.reset_log()
        events = []
        for n in range(1, 7):
            events += lost("emerald-kaizo", n, 0, calvin(n), f"Route {100 + n}", level=9)
        for n in (7, 9, 10, 12):
            events += lost("emerald-kaizo", n, 1, BRAWLY, "Dewford Gym", level=15)
        for n in (8, 11):
            events += lost("emerald-kaizo", n, 1, ZUBAT, "Granite Cave", level=15)
        events += lost("leafgreen-kaizo", 1, 0, {"trainer": "BUG CATCHER RICK", "group": "Other"}, "Viridian Forest")
        db = A._blank()
        for e in events:
            A.apply_event(db, e)
        A.save(db)
        cls.port = box.start_server()

    def stats(self, query=""):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/stats{query}", timeout=10) as resp:
            return json.loads(resp.read())

    def test_per_game_and_mode(self):
        d = self.stats()
        self.assertIsNone(d["overall"]["insights"])                           # two games: the page picks one
        by = {p["profile"]: p["insights"] for p in d["byProfile"]}
        self.assertEqual((by["emerald-kaizo"]["deaths"], by["leafgreen-kaizo"]["deaths"]), (12, 1))
        self.assertEqual(self.stats("?profile=emerald-kaizo")["overall"]["insights"]["deaths"], 12)

    def test_killers_situations_and_tips(self):
        i = self.stats("?profile=emerald-kaizo")["overall"]["insights"]
        top = i["trainers"][0]
        self.assertEqual({k: top[k] for k in ("name", "count", "recent", "kind", "group", "lead", "foe")},
                         {"name": "Leader Brawly", "count": 4, "recent": 4, "kind": "boss", "group": "Gym",
                          "lead": 15, "foe": 19})
        self.assertEqual({p["name"]: p["kind"] for p in i["pokemon"][:2]}, {"Makuhita": "boss", "Zubat": "wild"})
        s = {x["id"]: (x["count"], x["of"]) for x in i["situations"]}
        self.assertEqual((s["boss"], s["wild"], s["early"]), ((4, 12), (2, 12), (6, 12)))
        self.assertEqual(i["tips"][0]["text"], "4 of your last 10 runs ended at Leader Brawly. Your record against "
                         "them: 0–4. At those deaths your lead averaged Lv 15 and theirs Lv 19: consider arriving a "
                         "few levels higher.")
        self.assertEqual(i["tips"][0]["ended"], "Leader Brawly")
        self.assertEqual([x["n"] for x in i["timeline"]], list(range(1, 13)))
        self.assertEqual(i["timeline"][7]["killer"], "Wild Zubat")
        # the Attempt log's Ended by filter finds the runs the tip names
        q = "profile=emerald-kaizo&status=Died&ended=Leader+Brawly"
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/log?{q}", timeout=10) as resp:
            self.assertEqual(len(json.loads(resp.read())["rows"]), 4)
        q = "profile=emerald-kaizo&status=Died&q=%22Granite+Cave%22"               # a place tip's search
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/log?{q}", timeout=10) as resp:
            self.assertEqual(len(json.loads(resp.read())["rows"]), 2)


@unittest.skipUnless(shutil.which("node"), "needs node")
class Page(unittest.TestCase):
    """renderEnds from the page, in node, with a stub for the elements it fills."""

    def run_js(self, d, pick=""):
        html = page()
        js = "\n".join([
            "const els = {}; const $ = id => els[id] || (els[id] = {innerHTML: '', textContent: ''});",
            "let statsF = {};",
            between(html, "const esc=s=>", "\n"),
            between(html, "let endsPick=", "\n$(\"sEnds\").onclick="),
            f"endsPick = {json.dumps(pick)};",
            f"renderEnds({json.dumps(d)});",
            "console.log(JSON.stringify({html: $('sEnds').innerHTML, note: $('sEndsNote').textContent}));"])
        out = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
        if out.returncode:
            raise AssertionError(out.stderr)
        return json.loads(out.stdout)

    INS = {"deaths": 5, "over": 6, "window": {"recent": 6, "earlier": 0}, "untagged": 2, "causes": [],
           "trainers": [{"name": "Leader <Brawly>", "count": 3, "share": 0.6, "recent": 3, "earlier": 0, "kind": "boss",
                         "group": "Gym", "lead": 15, "foe": 19}],
           "pokemon": [{"name": "Zubat", "count": 2, "share": 0.4, "recent": 2, "earlier": 0, "kind": "wild",
                        "group": None, "lead": None, "foe": None}],
           "situations": [{"id": "boss", "label": "Big fights", "count": 3, "of": 5, "recent": 3, "recentOf": 5,
                           "earlier": 0, "earlierOf": 0},
                          {"id": "outlevelled", "label": "Out-levelled 5+", "count": 0, "of": 0, "recent": 0,
                           "recentOf": 0, "earlier": 0, "earlierOf": 0}],
           "timeline": [{"id": "emerald-kaizo#1", "n": 1, "status": "Died", "badges": 1, "kind": "boss",
                         "killer": "Leader <Brawly>", "mon": "Makuhita"},
                        {"id": "emerald-kaizo#2", "n": 2, "status": "Won", "badges": 8, "kind": None, "killer": None,
                         "mon": None}],
           "tips": [{"id": "trainer", "text": "3 of your last 6 runs ended at Leader <Brawly>.", "tone": "warn",
                     "ended": "Leader <Brawly>", "place": None},
                    {"id": "place", "text": "3 of your last 6 runs ended at Route 104.", "tone": "warn", "ended": None,
                     "place": "Route 104"}]}

    def d(self, *profiles):
        return {"overall": {}, "byProfile": [{"profile": p, "gameName": g, "rulesetName": "Kaizo", "insights": i}
                                             for p, g, i in profiles]}

    def test_tips_columns_and_strip(self):
        got = self.run_js(self.d(("emerald-kaizo", "Emerald", self.INS)))
        h = got["html"]
        self.assertNotIn("<Brawly>", h)                                       # names typed by hand are escaped
        self.assertIn('<li class="etip warn">', h)
        self.assertIn('data-ended="Leader &lt;Brawly&gt;"', h)                # See runs: the Attempt log's Ended by
        self.assertIn('data-place="Route 104"', h)                            # a place: its search
        self.assertIn("<h4><span>Trainers</span><span>All</span><span>Last 6</span></h4>", h)
        self.assertIn('<div class="fill ek-boss" style="width:100%"></div>', h)
        self.assertIn("<b>3</b>/6", h)
        self.assertNotIn("Out-levelled", h)                                   # no deaths with both levels: no row
        self.assertIn('data-card="emerald-kaizo#1"', h)
        self.assertIn('class="ek-Won"', h)
        self.assertNotIn("Last 6 vs the", h)                                  # nothing before the window to compare
        self.assertNotIn('class="filters"', h)                                # one game and mode: no chips
        self.assertEqual(got["note"], "")

    def test_chips_pick_the_game_and_mode(self):
        other = {**self.INS, "tips": [], "trainers": []}
        d = self.d(("emerald-kaizo", "Emerald", self.INS), ("firered-kaizo", "FireRed", other))
        h = self.run_js(d)["html"]
        self.assertIn('data-ends="firered-kaizo" aria-pressed="false"', h)
        got = self.run_js(d, pick="firered-kaizo")
        self.assertEqual(got["note"], "· FireRed Kaizo")
        self.assertIn("No trainer has ended a run", got["html"])

    def test_empty(self):
        self.assertIn("Once a run is over", self.run_js(self.d())["html"])
        none = {**self.INS, "deaths": 0, "tips": [], "trainers": [], "pokemon": []}
        self.assertIn("No deaths in Emerald Kaizo yet", self.run_js(self.d(("emerald-kaizo", "Emerald", none)))["html"])


class Layout(unittest.TestCase):
    def test_on_the_stats_tab_instead_of_who_ends_runs(self):
        html = page()
        stats = between(html, '<section id="stats"', "</section>")
        self.assertIn("<h3>What ends my runs", stats)
        self.assertIn('<div id="sEnds"></div>', stats)
        self.assertNotIn("sKillers", html)
        self.assertLess(stats.index('id="sBosses"'), stats.index('id="sEnds"'))
        self.assertIn('<div id="sBadges"></div>', stats)
        self.assertIn('<div id="sLevels"></div>', stats)
        self.assertIn("renderEnds(d);", between(html, "function renderStats(d){", "\n}"))

    def test_clicks_open_the_log_or_the_run_card(self):
        fn = between(page(), '$("sEnds").onclick=', "\n// Runs:")
        self.assertIn('logS={q,status:"Died",ended:b.dataset.ended||"",starter:"",tag:""}', fn)
        self.assertIn('const q=b.dataset.place?`"${b.dataset.place}"`:"";', fn)    # the words together
        self.assertIn("openCard(k.dataset.card)", fn)
        self.assertIn("logF=endsProfile?{profile:endsProfile}:{};", fn)

    def test_phone_layout(self):
        html = page()
        self.assertIn("@media(max-width:640px){.ecols{grid-template-columns:minmax(0,1fr)}", html)

    def test_documented(self):
        with open(os.path.join(box.root, "docs", "pages", "stats-and-overlay.md"), encoding="utf-8") as f:
            self.assertIn("**What ends my runs:**", f.read())
        with open(os.path.join(box.root, "Launcher", "app", "whatsnew.py"), encoding="utf-8") as f:
            self.assertIn('"What ends my runs"', f.read())


if __name__ == "__main__":
    unittest.main()
