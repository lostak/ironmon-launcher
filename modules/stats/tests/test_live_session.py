"""A stream session (2026-12-18): compute.live_session, Stats.live_session and the overlay's /api/livesession.

The launcher's Start session / End session stores a window (start, end, breaks); everything shown about it is worked
out here from the attempt log, so the Play tab's panel, its recap and the overlay's Session card agree. Every number
below is worked out by hand from the made-up attempts.
"""
import json, os, sys, tempfile, unittest, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ironstats  # noqa: E402
from ironstats import compute, logdata  # noqa: E402

S = 1_800_000_000          # the session's start
E = S + 6000               # and its end (1 h 40 m)


def att(n, start, status, end=None, badges=0, level=None, killer=None, mon=None, group=None, ms=(), starter="Mudkip",
        profile="emerald-kaizo", last=None):
    """An attempt as the log keeps it; ms: [(boss, t)] big fights won (Gym)."""
    game, rs = profile.split("-", 1)
    r = {"id": f"{profile}#{n}", "profile": profile, "game": game, "ruleset": rs, "gen": 3, "n": n, "started": start,
         "ended": end, "lastSeen": last if last is not None else (end or start), "status": status, "starter": starter,
         "lead": starter, "level": level, "badges": badges, "location": "Route 110", "playtime": 600, "furthest": None,
         "milestones": [{"name": m, "group": "Gym", "t": t} for m, t in ms], "trainers": 0, "killerTrainer": killer,
         "killerMon": mon, "seed": str(n), "cause": "", "notes": "", "edits": {}}
    if ms:
        r["furthest"] = ms[-1][0]
    if group:
        r["killerGroup"] = group
    return logdata.view(r)


def rows():
    return [
        # before the session
        att(1, S - 7200, "Died", S - 6000, badges=2, level=20, killer="Leader Wattson", group="Gym",
            ms=[("Leader Roxanne", S - 7000), ("Leader Brawly", S - 6500)]),
        att(2, S - 3600, "Died", S - 1800, level=7, killer="Youngster Calvin"),
        # going when the session started (carried in): Norman before the start is neither a boss win nor a first
        att(3, S - 1200, "Died", S + 600, badges=1, level=14, killer="Wild Pokemon", mon="Geodude (Lv 12)",
            ms=[("Leader Norman", S - 900)]),
        # the session's best: three gyms, Wattson for the first time ever; Flannery is a big fight by her title
        att(4, S + 900, "Died", S + 2400, badges=3, level=28, killer="Leader Flannery", mon="Torkoal (Lv 30)",
            ms=[("Leader Roxanne", S + 1200), ("Leader Brawly", S + 1600), ("Leader Wattson", S + 2000)]),
        att(5, S + 2700, "Reset", S + 3000, starter="Treecko"),
        att(6, S + 3300, "Died", S + 3900, level=9, killer="Bug Catcher Rick", mon="Wurmple (Lv 9)", starter="Torchic"),
        att(7, S + 4200, "Died", S + 4500),                                   # the log doesn't say what ended it
        # still going at End: it died later, and Winona fell after the end (not this session's)
        att(8, S + 4800, "Died", S + 9000, badges=1, level=16, killer="Leader Winona",
            ms=[("Leader Roxanne", S + 5000), ("Leader Winona", S + 7000)]),
        att(9, S + 6500, "Died", S + 6800),                                  # after the session
    ]


SESS = {"id": S, "start": S, "end": E, "title": "Road to 4 badges", "breaks": [{"start": S + 3000, "end": S + 3300}]}


class Ended(unittest.TestCase):
    def setUp(self):
        self.s = compute.live_session(rows(), SESS, now=E + 50000)

    def test_which_attempts(self):
        s = self.s
        self.assertEqual([x["n"] for x in s["strip"]], [3, 4, 5, 6, 7, 8])
        self.assertEqual((s["attempts"], s["carried"], s["deaths"], s["wins"], s["resets"]), (6, 1, 4, 0, 1))
        # #8 died after End: still going as far as the session knows
        self.assertEqual([x["status"] for x in s["strip"]], ["Died", "Died", "Reset", "Died", "Died", "Running"])
        self.assertEqual([x["best"] for x in s["strip"]], [False, True, False, False, False, False])
        self.assertIsNone(s["running"])                                     # nothing goes on in an ended session
        self.assertEqual(s["games"], [{"name": "Emerald Kaizo", "count": 6}])

    def test_times(self):
        s = self.s
        self.assertEqual((s["start"], s["end"], s["live"]), (S, E, False))
        self.assertEqual((s["elapsed"], s["breakTime"], s["playTime"], s["breaks"]), (6000, 300, 5700, 1))
        self.assertEqual((s["onBreak"], s["breakStart"]), (False, None))
        self.assertEqual(s["perHour"], 3.8)                                 # 6 attempts in 5700 s

    def test_best_and_big_fights(self):
        s = self.s
        self.assertEqual((s["best"]["n"], s["best"]["badges"], s["best"]["furthest"]), (4, 3, "Leader Wattson"))
        self.assertEqual(s["bossWins"], 4)                                  # #4's three and #8's Roxanne
        self.assertEqual([(f["name"], f["n"]) for f in s["firsts"]], [("Leader Wattson", 4)])

    def test_what_ended_runs(self):
        s = self.s
        self.assertEqual([(x["id"], x["label"], x["count"]) for x in s["deathsBy"]],
                         [("boss", "Big fights", 1), ("trainer", "Trainers", 1), ("wild", "Wild Pokemon", 1),
                          ("unknown", "Not recorded", 1)])
        self.assertEqual(s["killers"], [{"name": "Bug Catcher Rick", "count": 1}, {"name": "Leader Flannery", "count": 1},
                                        {"name": "Wild Geodude", "count": 1}])
        self.assertEqual(s["avgDeathLevel"], 17.0)                          # (14 + 28 + 9) / 3; #7 has no level

    def test_new_pbs_against_before_the_session(self):
        pbs = self.s["pbs"]
        self.assertEqual(len(pbs), 1)
        furthest = next(x for x in pbs[0]["records"] if x["id"] == "furthest")
        self.assertEqual(furthest["attempt"], {"id": "emerald-kaizo#4", "n": 4})
        self.assertTrue(furthest["text"].startswith("3 badges"))
        self.assertTrue(furthest["previousText"].startswith("2 badges"))   # #1, before the session

    def test_most_deaths_first(self):
        more = rows() + [att(10, S + 5500, "Died", S + 5800, level=11, killer="Youngster Calvin"),
                         att(11, S + 5850, "Died", S + 5900, level=13, killer="youngster calvin "),
                         att(12, S + 5910, "Died", S + 5950, level=13, killer="Youngster Calvin")]
        s = compute.live_session(more, SESS, now=E)
        self.assertEqual(s["deathsBy"][0], {"id": "trainer", "label": "Trainers", "count": 4})
        # one name in any case, spelled the way it's spelled most
        self.assertEqual(s["killers"][0], {"name": "Youngster Calvin", "count": 3})


class Live(unittest.TestCase):
    def test_going_now_on_a_break(self):
        rs = [r for r in rows() if r["n"] <= 7]
        rs.append(att(8, S + 4800, "Running", None, badges=1, level=16, ms=[("Leader Roxanne", S + 5000)],
                      last=S + 5100))
        sess = {"id": S, "start": S, "end": None, "breaks": [{"start": S + 3000, "end": S + 3300},
                                                             {"start": S + 5200, "end": None}]}
        s = compute.live_session(rs, sess, now=S + 5600)
        self.assertEqual((s["live"], s["end"], s["onBreak"], s["breakStart"]), (True, None, True, S + 5200))
        self.assertEqual((s["elapsed"], s["breakTime"], s["playTime"], s["breaks"]), (5600, 700, 4900, 2))
        self.assertEqual(s["running"]["n"], 8)
        self.assertEqual((s["attempts"], s["deaths"]), (6, 4))
        self.assertEqual(s["generated"], S + 5600)

    def test_a_break_from_before_the_start_counts_from_the_start(self):
        sess = {"id": S, "start": S, "end": None, "breaks": [{"start": S - 500, "end": S + 100}]}
        s = compute.live_session([], sess, now=S + 1000)
        self.assertEqual((s["breakTime"], s["playTime"]), (100, 900))

    def test_just_started(self):
        s = compute.live_session(rows()[:2], {"id": S, "start": S, "end": None}, now=S + 120)
        self.assertEqual((s["attempts"], s["deaths"], s["best"], s["perHour"], s["strip"]), (0, 0, None, None, []))
        self.assertEqual((s["elapsed"], s["playTime"], s["title"]), (120, 120, ""))

    def test_an_attempt_long_over_is_not_carried(self):
        s = compute.live_session(rows(), {"id": S, "start": S + 600.5, "end": None}, now=S + 700)
        self.assertNotIn(3, [x["n"] for x in s["strip"]])                  # #3 ended at S + 600


class Overlay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.log = os.path.join(self.tmp, "attempts.json")
        self.sess = os.path.join(self.tmp, "livesession.json")
        with open(self.log, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "attempts": {r["id"]: r for r in rows()}}, f)
        self.stats = ironstats.Stats(self.log, os.path.join(self.tmp, "state.json"), os.path.join(self.tmp, "t.json"),
                                     event_paths=[], session_path=self.sess)

    def write(self, d):
        with open(self.sess, "w", encoding="utf-8") as f:
            json.dump(d, f)

    def test_states(self):
        self.assertIsNone(self.stats.live_session())                       # no file
        self.write([1, 2])
        self.assertIsNone(self.stats.live_session())                       # not a session file
        self.write({"current": None, "history": [dict(SESS, attempts=6)]})
        d = self.stats.live_session(now=E + 10)
        self.assertEqual((d["state"], d["session"]["attempts"], d["session"]["live"]), ("over", 6, False))
        self.write({"current": {"id": S, "start": S, "breaks": []}, "history": [dict(SESS, attempts=6)]})
        d = self.stats.live_session(now=S + 100)
        self.assertEqual((d["state"], d["session"]["live"], d["session"]["elapsed"]), ("live", True, 100))

    def test_the_route(self):
        srv = ironstats.OverlayServer(self.stats, port=0)
        url = srv.start()
        self.addCleanup(srv.stop)
        get = lambda: json.loads(urllib.request.urlopen(url + "api/livesession", timeout=10).read())
        self.assertEqual(get(), {"state": "none", "session": None})
        self.write({"current": None, "history": [SESS]})
        d = get()
        self.assertEqual((d["state"], d["session"]["attempts"], d["session"]["title"]), ("over", 6, "Road to 4 badges"))


if __name__ == "__main__":
    unittest.main()
