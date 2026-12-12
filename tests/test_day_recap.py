"""Day recap (2026-12-12): one day's play on the Play tab, to look back on or paste in a chat.

The Today strip's Day recap button opens /api/session/recap (session.day_recap): the day's attempts, deaths and wins,
the time played, the best run, personal bests set that day against the best before it, bosses beaten for the first
time, what ended the runs and the starters picked, with ◀ ▶ to the days played before and after, and Copy (the same
as plain text). Archived attempts are left out, like everywhere else. All attempts here are made up.
"""
import json
import os
import sys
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


def at(day, hour):
    return time.mktime((2026, 12, day, hour, 0, 0, 0, 0, -1))


NOW = at(12, 22)
GYMS = ["Leader Roxanne", "Leader Brawly", "Leader Wattson", "Leader Flannery", "Leader Norman", "Leader Winona",
        "Leaders Tate&Liza", "Leader Juan"]


def make(pid, n, t, status="Died", starter="Mudkip", badges=0, level=10, archived=None, **kw):
    r = A._new(pid, n, t)
    r.update(status=status, starter=starter, badges=badges, level=level, ended=t + 1500, playtime=1200 + badges * 900,
             milestones=[{"name": m, "group": "Gym", "t": t} for m in GYMS[:badges]],
             furthest=GYMS[badges - 1] if badges else None, **kw)
    if archived:
        r["archived"] = archived
    return r


def sample():
    """Dec 9: three Emerald Kaizo runs (best: 2 badges). Dec 12: four runs, one with 3 badges, a FireRed first try."""
    return [
        make("emerald-kaizo", 1, at(9, 19), badges=1, level=16, killerTrainer="Leader Brawly", cause="Crit"),
        make("emerald-kaizo", 2, at(9, 20), badges=2, level=24, killerTrainer="Leader Wattson", cause="Misplay"),
        make("emerald-kaizo", 3, at(9, 21), starter="Treecko", killerTrainer="Rival May", cause="Crit"),
        make("emerald-kaizo", 4, at(12, 18), starter="Torchic", killerTrainer="Youngster Calvin", cause="crit"),
        make("emerald-kaizo", 5, at(12, 19), badges=3, level=31, killerTrainer="Leader Flannery", cause="Crit"),
        make("emerald-kaizo", 6, at(12, 20), "Reset", level=6),
        make("firered-standard", 1, at(12, 21), starter="Squirtle", killerTrainer="Bug Catcher Rick",
             cause="Underleveled"),
        make("emerald-kaizo", 90, at(11, 12), badges=8, level=70, archived=int(at(11, 13))),   # set aside: not counted
    ]


def views(recs):
    return [A.view(r) for r in recs if not r.get("archived")]


class DayRecap(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: os.path.exists(session.STORE) and os.remove(session.STORE))

    def recap(self, day=None, rows=None, c=compute):
        return session.day_recap(views(sample()) if rows is None else rows, day, NOW, c)

    def test_counts_the_days_attempts(self):
        o = self.recap()
        self.assertEqual((o["day"], o["label"], o["date"], o["isToday"]), ("2026-12-12", "Today", "Sat, Dec 12", True))
        self.assertEqual((o["attempts"], o["deaths"], o["wins"], o["resets"]), (4, 3, 0, 1))
        self.assertEqual(o["games"], [{"name": "Emerald Kaizo", "count": 3}, {"name": "FireRed Standard", "count": 1}])
        self.assertEqual((o["best"]["n"], o["best"]["badges"], o["best"]["furthest"]), (5, 3, "Leader Wattson"))
        self.assertEqual(o["causes"][0], {"name": "Crit", "count": 2})   # "crit" is the same cause
        self.assertEqual(o["inGame"], 1200 + 3900 + 1200 + 1200)

    def test_new_personal_bests_against_the_days_before(self):
        pb = self.recap()["pbs"]
        self.assertEqual([(g["gameName"], g["rulesetName"]) for g in pb], [("Emerald", "Kaizo")])   # FireRed: first try
        first = pb[0]["records"][0]
        self.assertEqual((first["id"], first["text"], first["previousText"]),
                         ("furthest", "3 badges · Leader Wattson · Lv 31", "2 badges · Leader Brawly · Lv 24"))
        self.assertEqual(first["attempt"], {"id": "emerald-kaizo#5", "n": 5})
        self.assertIn("badges", [r["id"] for r in pb[0]["records"]])
        self.assertEqual(self.recap("2026-12-09")["pbs"], [])                # the very first day sets no "PB"
        # the archived 8-badge run doesn't count: it's out of every total, so it isn't the best to beat either
        self.assertNotIn("8 badges", json.dumps(self.recap()))

    def test_first_time_beating_a_boss(self):
        self.assertEqual([f["name"] for f in self.recap()["firsts"]], ["Leader Wattson"])
        self.assertEqual([f["name"] for f in self.recap("2026-12-09")["firsts"]], ["Leader Roxanne", "Leader Brawly"])

    def test_days_played_before_and_after(self):
        o = self.recap()
        self.assertEqual((o["prev"], o["next"]), ("2026-12-09", None))
        o = self.recap("2026-12-09")
        self.assertEqual((o["label"], o["prev"], o["next"], o["isToday"]), ("Wed, Dec 9", None, "2026-12-12", False))
        self.assertEqual(self.recap("2026-12-11")["label"], "Yesterday")
        self.assertEqual(self.recap("2026-12-11")["attempts"], 0)            # only the archived run was that day

    def test_no_attempts_today_shows_the_last_day_played(self):
        rows = [r for r in views(sample()) if r["started"] < at(10, 0)]
        self.assertEqual(self.recap(rows=rows)["day"], "2026-12-09")
        o = self.recap(rows=[])
        self.assertEqual((o["day"], o["attempts"], o["best"], o["prev"]), ("2026-12-12", 0, None, None))
        self.assertEqual(o["text"], "Ironmon · Sat, Dec 12: no attempts.")

    def test_bad_day_is_refused(self):
        for bad in ("2026-13-01", "12/12/2026", "2026-12-12x", "x" * 20, 5):
            with self.assertRaises(ValueError):
                self.recap(bad)

    def test_play_time_and_goal_today(self):
        session.set_goal({"kind": "badges", "target": 3}, NOW - 3600)
        with open(session.STORE, encoding="utf-8") as f:
            d = json.load(f)
        d["days"]["2026-12-12"] = 2 * 3600 + 900
        with open(session.STORE, "w", encoding="utf-8") as f:
            json.dump(d, f)
        o = self.recap()
        self.assertEqual(o["played"], 8100)
        self.assertEqual(o["goal"], {"text": "Reach 3 badges", "met": True})
        self.assertIsNone(self.recap("2026-12-09")["goal"])                 # a goal is for today only

    def test_text_to_paste_in_a_chat(self):
        lines = self.recap()["text"].split("\n")
        self.assertEqual(lines[0], "Ironmon day recap · Sat, Dec 12")
        self.assertEqual(lines[1], "4 attempts (Emerald Kaizo 3, FireRed Standard 1)")
        self.assertEqual(lines[2], "3 deaths · 0 wins · 1 reset")
        self.assertEqual(lines[3], "Best: Emerald Kaizo #5 · Mudkip · 3 badges · Leader Wattson · Lv 31")
        self.assertTrue(lines[4].startswith("New PB (Emerald Kaizo): furthest run 3 badges · Leader Wattson · Lv 31 "
                                            "(was 2 badges · Leader Brawly · Lv 24); also most badges"))
        self.assertIn("First time beating: Leader Wattson", lines)
        self.assertIn("Ended by: Crit (2), Underleveled (1), ", "\n".join(lines))
        self.assertIn("Starters: Mudkip ×2, Squirtle ×1, Torchic ×1", lines)

    def test_works_without_the_stats_module(self):
        o = self.recap(c=None)
        self.assertEqual((o["attempts"], o["best"]["n"], o["pbs"], o["firsts"]), (4, 5, [], []))
        self.assertIn("Best: Emerald Kaizo #5", o["text"])


class DayRecapServer(unittest.TestCase):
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
        o = self.get("/api/session/recap?day=2026-12-12")
        self.assertEqual((o["attempts"], o["best"]["n"], o["prev"]), (4, 5, "2026-12-09"))
        self.assertEqual(o["pbs"][0]["records"][0]["previousText"], "2 badges · Leader Brawly · Lv 24")
        self.assertIn("text", o)
        self.assertIn("day", self.get("/api/session/recap"))
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.get("/api/session/recap?day=2026-02-30")
        self.assertEqual(e.exception.code, 400)
        self.assertIn("date like", json.loads(e.exception.read())["error"])


class DayRecapPage(unittest.TestCase):
    def page(self):
        with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_button_dialog_and_copy(self):
        html = self.page()
        self.assertIn('id="dayOpen"', html[html.index("function renderToday(){"):])
        self.assertIn('if(id==="dayOpen"){openDay();return}', html)
        self.assertIn('<dialog id="dayDlg" class="dayrecap" aria-labelledby="dayTitle">', html)
        self.assertIn('api("/api/session/recap"+(day?"?day="+encodeURIComponent(day):""))', html)
        self.assertIn("navigator.clipboard.writeText(DAY.text)", html)
        block = html[html.index("function renderDay(){"):html.index('$("dayPrev").onclick')]
        for field in ("d.label", "d.date", "d.prev", "d.next", "d.attempts", "d.deaths", "d.wins", "d.played", "d.best",
                      "d.pbs", "d.firsts", "d.causes", "d.killers", "d.starters", "d.goal"):
            self.assertIn(field, block)
        for name in ("b.gameName", "b.rulesetName", "b.starter", "g.gameName", "r.text", "r.previousText"):
            self.assertIn(f"esc({name})", block)                     # names typed in by hand are escaped
        self.assertIn("const pill=(t,c)=>`<span${c?` class=\"${c}\"`:\"\"}>${esc(t)}</span>`;", block)
        self.assertIn("pill(x.name,", block)


if __name__ == "__main__":
    unittest.main()
