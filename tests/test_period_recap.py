"""Month and Year recap (2026-12-15): the Day recap zoomed out to a month or a year.

/api/session/recap?period=month&key=YYYY-MM (or period=year&key=YYYY) answers session.period_recap: the attempts,
deaths, wins and time played, the days played, a column per day (month) or per month (year), the longest streak of
days in a row, the busiest day, big fights won and badges earned, the best run overall and of each game and mode, new
personal bests against the best before the period, first-time bosses (per game), what ended runs, the starters, and
the same as plain text for Copy. Archived attempts are left out. All attempts here are made up.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

import sandbox

box = sandbox.get()
A = box.attempts
from app import session  # noqa: E402

sys.path.insert(0, os.path.join(box.root, "modules", "stats"))
from ironstats import compute  # noqa: E402

GYMS = ["Leader Roxanne", "Leader Brawly", "Leader Wattson", "Leader Flannery", "Leader Norman", "Leader Winona",
        "Leaders Tate&Liza", "Leader Juan"]
KANTO = ["Leader Brock", "Leader Misty", "Leader Lt. Surge"]


def at(month, day, hour, year=2026):
    return time.mktime((year, month, day, hour, 0, 0, 0, 0, -1))


NOW = at(12, 15, 22)


def make(pid, n, t, status="Died", starter="Mudkip", badges=0, level=10, archived=None, gyms=GYMS, **kw):
    r = A._new(pid, n, t)
    r.update(status=status, starter=starter, badges=badges, level=level, ended=t + 1500, playtime=1200 + badges * 900,
             milestones=[{"name": m, "group": "Gym", "t": t} for m in gyms[:badges]],
             furthest=gyms[badges - 1] if badges else None, **kw)
    if archived:
        r["archived"] = archived
    return r


def sample():
    """Oct 2025: one Emerald Kaizo run. Nov 2026: two (best 2 badges). Dec 2026: three days in a row (Dec 9-11) and
    Dec 14; a 3-badge Emerald run sets new PBs; FireRed played for the first time."""
    E, F = "emerald-kaizo", "firered-standard"
    return [
        make(E, 1, at(10, 4, 20, 2025), badges=1, level=15, killerTrainer="Leader Brawly"),
        make(E, 2, at(11, 20, 19), badges=2, level=22, killerTrainer="Leader Wattson", cause="Crit"),
        make(E, 3, at(11, 21, 19), starter="Treecko", killerTrainer="Leader Roxanne", cause="Crit"),
        make(E, 4, at(12, 9, 18), starter="Torchic", killerTrainer="Leader Roxanne", cause="crit"),
        make(E, 5, at(12, 10, 18), badges=3, level=31, killerTrainer="Leader Flannery", cause="Misplay"),
        make(E, 6, at(12, 11, 18), "Reset", level=6),
        make(E, 7, at(12, 11, 19), starter="Treecko", killerTrainer="Leader Roxanne", cause="Crit"),
        make(F, 1, at(12, 14, 20), starter="Squirtle", badges=2, level=24, gyms=KANTO,
             killerTrainer="Leader Lt. Surge", cause="Underleveled"),
        make(E, 90, at(12, 12, 12), badges=8, level=70, archived=int(at(12, 12, 13))),   # set aside: not counted
    ]


def views(recs):
    return [A.view(r) for r in recs if not r.get("archived")]


class PeriodRecap(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: os.path.exists(session.STORE) and os.remove(session.STORE))

    def recap(self, period="month", key=None, rows=None, c=compute):
        return session.period_recap(views(sample()) if rows is None else rows, period, key, NOW, c)

    def test_month_counts(self):
        o = self.recap()
        self.assertEqual((o["period"], o["key"], o["label"], o["isCurrent"]), ("month", "2026-12", "December 2026", True))
        self.assertEqual((o["attempts"], o["deaths"], o["wins"], o["resets"], o["daysPlayed"]), (5, 4, 0, 1, 4))
        self.assertEqual([g["name"] for g in o["games"]], ["Emerald Kaizo", "FireRed Standard"])
        self.assertEqual((o["best"]["n"], o["best"]["badges"]), (5, 3))
        self.assertEqual((o["bigFights"], o["badgesEarned"]), (5, 5))
        self.assertEqual(o["causes"][0], {"name": "Crit", "count": 2})          # "crit" is the same cause
        self.assertEqual(o["killers"][0], {"name": "Leader Roxanne", "count": 2})
        self.assertNotIn("8 badges", json.dumps(o))                             # the archived run isn't counted

    def test_best_of_each_game_and_mode(self):
        g = {x["name"]: x for x in self.recap()["games"]}
        self.assertEqual((g["Emerald Kaizo"]["count"], g["Emerald Kaizo"]["best"]["n"]), (4, 5))
        self.assertEqual((g["FireRed Standard"]["count"], g["FireRed Standard"]["best"]["furthest"]),
                         (1, "Leader Misty"))

    def test_a_column_per_day_of_the_month(self):
        cols = self.recap()["columns"]
        self.assertEqual(len(cols), 31)
        self.assertEqual(len(self.recap(key="2026-11")["columns"]), 30)
        self.assertEqual(len(self.recap(key="2028-02")["columns"]), 29)          # a leap year
        d = {c["key"]: c for c in cols}
        self.assertEqual((d["2026-12-11"]["attempts"], d["2026-12-11"]["deaths"]), (2, 1))
        self.assertEqual((d["2026-12-10"]["badges"], d["2026-12-10"]["label"], d["2026-12-10"]["title"]),
                         (3, "10", "Thu, Dec 10"))
        self.assertEqual(sum(c["attempts"] for c in cols), 5)

    def test_a_column_per_month_of_the_year(self):
        o = self.recap("year")
        self.assertEqual((o["key"], o["label"], o["attempts"]), ("2026", "2026", 7))
        self.assertEqual([c["label"] for c in o["columns"]][:3], ["Jan", "Feb", "Mar"])
        self.assertEqual([c["attempts"] for c in o["columns"]], [0] * 10 + [2, 5])
        self.assertEqual((o["columns"][11]["days"], o["columns"][11]["title"]), (4, "December 2026"))

    def test_streak_and_busiest_day(self):
        o = self.recap()
        self.assertEqual(o["streak"], {"days": 3, "from": "2026-12-09", "to": "2026-12-11",
                                       "fromLabel": "Wed, Dec 9", "toLabel": "Fri, Dec 11"})
        self.assertEqual(o["busiest"], {"day": "2026-12-11", "date": "Fri, Dec 11", "attempts": 2})
        self.assertIsNone(self.recap("year", "2025")["streak"])                  # one day isn't a streak
        # across a month's end: Nov 30 and Dec 1 are in a row
        rows = views([make("emerald-kaizo", 1, at(11, 30, 20)), make("emerald-kaizo", 2, at(12, 1, 20))])
        self.assertEqual(self.recap("year", rows=rows)["streak"]["days"], 2)

    def test_new_personal_bests_against_before_the_month(self):
        pb = self.recap()["pbs"]
        self.assertEqual([(g["gameName"], g["rulesetName"]) for g in pb], [("Emerald", "Kaizo")])   # FireRed: new
        first = pb[0]["records"][0]
        self.assertEqual((first["id"], first["previousText"], first["attempt"]),
                         ("furthest", "2 badges · Leader Brawly · Lv 22", {"id": "emerald-kaizo#5", "n": 5}))
        self.assertEqual(self.recap("year", "2025")["pbs"], [])                  # the first year sets no "PB"

    def test_first_time_bosses_per_game(self):
        o = self.recap()
        self.assertEqual([(f["name"], f["gameName"]) for f in o["firsts"]],
                         [("Leader Wattson", "Emerald"), ("Leader Brock", "FireRed"), ("Leader Misty", "FireRed")])
        lines = o["text"].split("\n")
        self.assertIn("First time beating (Emerald Kaizo): Leader Wattson", lines)
        self.assertIn("First time beating (FireRed Standard): Leader Brock, Leader Misty", lines)

    def test_months_and_years_played_before_and_after(self):
        o = self.recap()
        self.assertEqual((o["prev"], o["next"]), ("2026-11", None))
        o = self.recap(key="2026-11")
        self.assertEqual((o["label"], o["isCurrent"], o["prev"], o["next"]), ("November 2026", False, "2025-10", "2026-12"))
        o = self.recap(key="2026-06")                                           # no attempts: still knows its neighbours
        self.assertEqual((o["attempts"], o["prev"], o["next"], o["best"]), (0, "2025-10", "2026-11", None))
        self.assertEqual(o["text"], "Ironmon · June 2026: no attempts.")
        o = self.recap("year")
        self.assertEqual((o["prev"], o["next"]), ("2025", None))

    def test_no_attempts_this_month_shows_the_last_one_played(self):
        rows = [r for r in views(sample()) if r["started"] < at(12, 1, 0)]
        self.assertEqual(self.recap(rows=rows)["key"], "2026-11")
        o = self.recap(rows=[])
        self.assertEqual((o["key"], o["attempts"], o["prev"]), ("2026-12", 0, None))
        self.assertEqual(self.recap("year", rows=[])["text"], "Ironmon 2026 in review: no attempts.")

    def test_bad_period_or_key_is_refused(self):
        for period, key in (("month", "2026-13"), ("month", "2026-1"), ("month", "2026"), ("month", "2026-00"),
                            ("year", "26"), ("year", "2026-12"), ("year", "x" * 30), ("week", "2026"),
                            ("month", 5)):
            with self.assertRaises(ValueError, msg=(period, key)):
                self.recap(period, key)

    def test_time_played_from_the_launchers_timer(self):
        with open(session.STORE, "w", encoding="utf-8") as f:
            json.dump({"days": {"2026-12-09": 3600, "2026-12-10": 1800, "2026-11-20": 600, "2025-12-10": 999},
                       "session": None, "goal": None}, f)
        o = self.recap()
        self.assertEqual(o["played"], 5400)
        self.assertEqual({c["key"]: c["played"] for c in o["columns"] if c["played"]},
                         {"2026-12-09": 3600, "2026-12-10": 1800})
        self.assertEqual(self.recap("year")["played"], 6000)                     # not the 2025 one

    def test_text_to_paste(self):
        lines = self.recap("year")["text"].split("\n")
        self.assertEqual(lines[0], "Ironmon 2026 in review")
        self.assertEqual(lines[1], "7 attempts (Emerald Kaizo 6, FireRed Standard 1) over 6 days")
        self.assertEqual(lines[2], "6 deaths · 0 wins · 1 reset · 7 big fights won")
        self.assertEqual(lines[3], "Best: Emerald Kaizo #5 · Mudkip · 3 badges · Leader Wattson · Lv 31")
        self.assertIn("Longest streak: 3 days in a row (Wed, Dec 9 to Fri, Dec 11)", lines)
        self.assertIn("Busiest day: Fri, Dec 11 (2 attempts)", lines)
        self.assertIn("Nemesis: Leader Roxanne (3 runs ended)", lines)
        self.assertIn("Starters: Mudkip ×3, Treecko ×2, Squirtle ×1, Torchic ×1", lines)
        self.assertEqual(self.recap(key="2026-11")["text"].split("\n")[0], "Ironmon · November 2026")

    def test_nemesis_needs_two_runs(self):
        o = self.recap(key="2026-11")
        self.assertFalse(any(x.startswith("Nemesis") for x in o["text"].split("\n")))

    def test_works_without_the_stats_module(self):
        o = self.recap(c=None)
        self.assertEqual((o["attempts"], o["best"]["n"], o["pbs"], o["firsts"], o["daysPlayed"]), (5, 5, [], [], 4))
        self.assertIn("Best: Emerald Kaizo #5", o["text"])


class PeriodRecapServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as resp:
            return json.loads(resp.read())

    def test_endpoint(self):
        box.reset_log()
        db = A._blank()
        for r in sample():
            db["attempts"][r["id"]] = r
        A.save(db)
        o = self.get("/api/session/recap?period=month&key=2026-12")
        self.assertEqual((o["period"], o["attempts"], o["best"]["n"], o["prev"]), ("month", 5, 5, "2026-11"))
        self.assertEqual(len(o["columns"]), 31)
        o = self.get("/api/session/recap?period=year&key=2025")
        self.assertEqual((o["attempts"], o["next"]), (1, "2026"))
        self.assertIn("key", self.get("/api/session/recap?period=year"))
        self.assertIn("day", self.get("/api/session/recap?period=day"))          # the Day recap, as before
        for bad, msg in (("period=month&key=2026-13", "month must be"), ("period=year&key=26", "year must be"),
                         ("period=week", "period must be")):
            with self.assertRaises(urllib.error.HTTPError, msg=bad) as e:
                self.get("/api/session/recap?" + bad)
            self.assertEqual(e.exception.code, 400)
            self.assertIn(msg, json.loads(e.exception.read())["error"])


class PeriodRecapPage(unittest.TestCase):
    def page(self):
        with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_tabs_and_navigation(self):
        html = self.page()
        tabs = html[html.index('<div class="rtabs" id="dayTabs"'):]
        tabs = tabs[:tabs.index("</div>")]
        self.assertEqual(re.findall(r'data-p="(\w+)" aria-pressed="(\w+)"', tabs),
                         [("day", "true"), ("month", "false"), ("year", "false")])
        self.assertIn('api(`/api/session/recap?period=${period}${key?"&key="+encodeURIComponent(key):""}`)', html)
        self.assertIn("RECAP_P===\"day\"?openDay(DAY.prev):openPeriod(RECAP_P,DAY.prev)", html)
        self.assertIn('$("dayVod").hidden=RECAP_P!=="day";', html)               # VOD timestamps are a day's thing
        self.assertIn('if(RECAP_P!=="day")return renderPeriod();', html)
        # a column opens its day (month view) or month (year view); the busiest day opens that day
        self.assertIn('DAY.period==="year"?openPeriod("month",col.dataset.k):openDay(col.dataset.k)', html)
        self.assertIn("openDay(DAY.busiest.day)", html)

    def test_render_reads_the_fields_and_escapes_names(self):
        html = self.page()
        block = html[html.index("function renderPeriod(){"):html.index('$("dayTabs").addEventListener')]
        for field in ("d.label", "d.prev", "d.next", "d.attempts", "d.deaths", "d.wins", "d.played", "d.daysPlayed",
                      "d.columns", "d.streak", "d.busiest", "d.bigFights", "d.badgesEarned", "d.killers", "d.best",
                      "d.games", "d.pbs", "d.firsts", "d.causes", "d.starters"):
            self.assertIn(field, block)
        for name in ("b.gameName", "b.rulesetName", "b.starter", "g.name", "g.gameName", "r.text", "d.killers[0].name",
                     "c.key", "t", "g", "d.streak.fromLabel", "d.busiest.date"):
            self.assertIn(f"esc({name})", block)                     # names typed in by hand are escaped
        self.assertIn("const pill=(t,c)=>`<span${c?` class=\"${c}\"`:\"\"}>${esc(t)}</span>`;", block)
        self.assertIn("d.killers[0].count>1", block)                 # one death doesn't make a nemesis

    def test_year_button_only_in_review_season(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("needs node")
        html = self.page()
        fn = re.search(r"function reviewYear\(now\)\{.*?\n", html).group(0)
        script = fn + "".join(f"console.log(reviewYear(new Date({y},{m},{d})));" for y, m, d in (
            (2026, 11, 1), (2026, 11, 31), (2027, 0, 1), (2027, 0, 15), (2027, 0, 16), (2026, 10, 30), (2026, 5, 1)))
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as t:
            t.write(script)
        self.addCleanup(os.remove, t.name)
        out = subprocess.run([node, t.name], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.split()
        self.assertEqual(out, ["2026", "2026", "2026", "2026", "0", "0", "0"])
        self.assertIn('id="yearOpen"', html[html.index("function renderToday(){"):])
        self.assertIn('if(id==="yearOpen"){openPeriod("year",String(reviewYear()));return}', html)


if __name__ == "__main__":
    unittest.main()
