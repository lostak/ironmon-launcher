"""Splits (2026-12-18): time per gym against your PB, LiveSplit style. compute.segment_time, split_pb_run, splits,
splits_card and splits_table, current()'s "splits", dashboard()'s "splits" and the overlay server's /api/splits.
Every number here is worked out by hand from the made-up badge times below."""
import json, os, sys, tempfile, unittest, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import ironstats  # noqa: E402
from ironstats import compute, logdata  # noqa: E402
from test_pb_card import run, NOW  # noqa: E402
from test_ironstats import ts  # noqa: E402


def emerald():
    """Four Emerald Kaizo attempts that are over and one going (#5).
    #1 B1 600  B2 1500 B3 2700              segments 600 900 1200, died at 3
    #2 B1 500  B2 1600                      segments 500 1100, died at 2
    #3 B1 700  B2 1400 B3 2300 B4 3600      segments 700 700 900 1300, died at 4: the PB run (most badges)
    #4 (nothing timed: a run from before splits were kept), died at 1 badge
    #5 B1 450  B2 1300, going, in-game 1900 segments 450 850"""
    return [run(1, "Died", 1, {1: 600, 2: 1500, 3: 2700}, playtime=3000),
            run(2, "Died", 2, {1: 500, 2: 1600}, playtime=1700),
            run(3, "Died", 3, {1: 700, 2: 1400, 3: 2300, 4: 3600}, playtime=4000),
            run(4, "Died", 4, None, badges=1, playtime=900),
            run(5, "Running", 5, {1: 450, 2: 1300}, playtime=1900)]


class Segments(unittest.TestCase):
    def test_segment_time(self):
        r = emerald()[0]
        self.assertEqual([compute.segment_time(r, k) for k in (1, 2, 3, 4)], [600, 900, 1200, None])

    def test_a_badge_it_jumped_to_has_no_segment(self):
        r = run(1, "Died", 1, {1: 600, 3: 2000}, badges=3)     # no time for badge 2
        self.assertEqual([compute.segment_time(r, k) for k in (1, 2, 3)], [600, None, None])

    def test_a_time_that_goes_backwards_is_no_segment(self):
        r = run(1, "Died", 1, {1: 900, 2: 800})
        self.assertIsNone(compute.segment_time(r, 2))

    def test_pb_run_is_most_badges_then_fastest(self):
        rows = emerald()
        self.assertEqual(compute.split_pb_run(rows)["n"], 3)
        rows.append(run(6, "Died", 6, {1: 600, 2: 1500, 3: 2500, 4: 3400}))   # 4 badges too, quicker there
        self.assertEqual(compute.split_pb_run(rows)["n"], 6)
        self.assertIsNone(compute.split_pb_run([emerald()[3]]))


class Table(unittest.TestCase):
    """The Stats tab's view: every attempt counts (no run put against them)."""

    def setUp(self):
        self.s = compute.splits(emerald()[:4], game="emerald", ruleset="kaizo", now=NOW)
        self.b = {x["badge"]: x for x in self.s["badges"]}

    def test_scope(self):
        s = self.s
        self.assertEqual((s["gameName"], s["rulesetName"], s["cap"], s["attempts"], s["timed"]),
                         ("Emerald", "Kaizo", 8, 4, 3))
        self.assertEqual(len(s["badges"]), 8)
        self.assertEqual(s["shown"], 5)                         # four badges have times, and the next one to get
        self.assertEqual([self.b[k]["leader"] for k in (1, 4, 8)], ["Roxanne", "Flannery", "Juan"])
        self.assertEqual(self.b[3]["label"], "Badge 3 (Wattson)")

    def test_best_segments_and_fastest_to_each_badge(self):
        self.assertEqual([(self.b[k]["best"]["seg"], self.b[k]["best"]["n"]) for k in (1, 2, 3, 4)],
                         [(500, 2), (700, 3), (900, 3), (1300, 3)])
        self.assertEqual([(self.b[k]["fastest"]["time"], self.b[k]["fastest"]["n"]) for k in (1, 2, 3, 4)],
                         [(500, 2), (1400, 3), (2300, 3), (3600, 3)])
        self.assertIsNone(self.b[5]["best"])

    def test_median_segments(self):
        # B1: 500 600 700 -> 600; B2: 700 900 1100 -> 900; B3: 900 1200 -> 1050; B4: 1300
        self.assertEqual([self.b[k]["median"] for k in (1, 2, 3, 4)], [600, 900, 1050, 1300])
        self.assertEqual([self.b[k]["segRuns"] for k in (1, 2, 3, 4, 5)], [3, 3, 2, 1, 0])
        self.assertEqual([self.b[k]["medianCum"] for k in (1, 2, 3, 4)], [600, 1500, 2550, 3850])

    def test_sum_of_best(self):
        self.assertEqual([self.b[k]["sob"] for k in (1, 2, 3, 4)], [500, 1200, 2100, 3400])
        self.assertIsNone(self.b[5]["sob"])
        self.assertEqual(self.s["sumOfBest"], {"badge": 4, "time": 3400})
        # fastest to badge 4 is 3600 (#3); the sum of best says 3400 is in reach: 200 s to gain
        self.assertEqual(self.s["possible"], {"badge": 4, "fastest": 3600, "sob": 3400, "save": 200, "n": 3})

    def test_pb_run_and_where_it_loses_time(self):
        self.assertEqual(self.s["pbRun"], {"id": "emerald-kaizo#3", "n": 3, "status": "Died", "badges": 4, "time": 3600})
        self.assertEqual([self.b[k]["pb"] for k in (1, 2, 3, 4)],
                         [{"time": 700, "seg": 700}, {"time": 1400, "seg": 700}, {"time": 2300, "seg": 900},
                          {"time": 3600, "seg": 1300}])
        self.assertEqual([self.b[k]["gap"] for k in (1, 2, 3, 4)], [200, 0, 0, 0])
        self.assertEqual(self.s["biggestGap"], {"badge": 1, "label": "Badge 1 (Roxanne)", "pb": 700, "best": 500,
                                                "n": 2, "gap": 200})

    def test_comparisons_per_badge(self):
        self.assertEqual(self.b[3]["cmp"], {"pb": 2300, "best": 2300, "sob": 2100, "median": 2550})
        self.assertEqual(self.b[5]["cmp"], {"pb": None, "best": None, "sob": None, "median": None})

    def test_how_many_make_it(self):
        # finished runs' badges: 3, 2, 4, 1 -> B1 4/4, B2 3/4, B3 2/3, B4 1/2, B5 0/1
        self.assertEqual([(self.b[k]["reached"], self.b[k]["arrived"]) for k in (1, 2, 3, 4, 5)],
                         [(4, 4), (3, 4), (2, 3), (1, 2), (0, 1)])
        self.assertEqual(self.b[3]["passRate"], 0.6667)

    def test_a_small_gap_is_not_called_out(self):
        rows = [run(1, "Died", 1, {1: 600, 2: 1220}), run(2, "Died", 2, {1: 610, 2: 1200})]
        s = compute.splits(rows, game="emerald", now=NOW)
        self.assertEqual(s["pbRun"]["n"], 2)
        self.assertEqual(s["badges"][0]["gap"], 10)            # under SPLIT_GAP_MIN (30 s)
        self.assertIsNone(s["biggestGap"])


class AgainstARun(unittest.TestCase):
    """The Play tab and the overlay: the run going now against the others (its own times never count)."""

    def setUp(self):
        rows = emerald()
        self.s = compute.splits(rows, rows[-1], now=NOW)
        self.r = self.s["run"]

    def test_run_left_out_of_the_comparisons(self):
        b1 = self.s["badges"][0]
        self.assertEqual((b1["best"]["seg"], b1["best"]["n"]), (500, 2))    # #5's 450 isn't its own record to beat
        self.assertEqual(self.s["pbRun"]["n"], 3)

    def test_deltas(self):
        self.assertEqual((self.r["n"], self.r["badges"], self.r["playtime"]), (5, 2, 1900))
        b1, b2 = self.r["splits"]
        # badge 1 at 450: PB run 700, fastest 500, sum of best 500, median 600
        self.assertEqual(b1["delta"], {"pb": -250, "best": -50, "sob": -50, "median": -150})
        # badge 2 at 1300: PB run 1400, fastest 1400, sum of best 1200, median 1500
        self.assertEqual(b2["delta"], {"pb": -100, "best": -100, "sob": 100, "median": -200})

    def test_gold_segments(self):
        b1, b2 = self.r["splits"]
        self.assertEqual((b1["seg"], b1["segDelta"], b1["gold"], b1["first"]), (450, -50, True, False))
        self.assertEqual((b2["seg"], b2["segDelta"], b2["gold"], b2["first"]), (850, 150, False, False))

    def test_the_segment_going_now(self):
        c = self.r["current"]
        self.assertEqual((c["badge"], c["seg"], c["best"]), (3, 600, 900))      # 1900 - 1300 on badge 3 so far
        self.assertEqual(c["cmp"], {"pb": 2300, "best": 2300, "sob": 2100, "median": 2550})
        self.assertEqual(c["over"], {"pb": None, "best": None, "sob": None, "median": None})

    def test_over_the_comparison_while_on_a_badge(self):
        rows = emerald()
        rows[-1] = run(5, "Running", 5, {1: 450, 2: 1300}, playtime=2400)
        c = compute.splits(rows, rows[-1], now=NOW)["run"]["current"]
        self.assertEqual(c["over"], {"pb": 100, "best": 100, "sob": 300, "median": None})

    def test_new_ground(self):
        rows = emerald()
        rows[-1] = run(5, "Running", 5, {1: 450, 2: 1300, 3: 2200, 4: 3300, 5: 4500}, playtime=4600)
        s = compute.splits(rows, rows[-1], now=NOW)
        b5 = s["run"]["splits"][4]
        self.assertEqual((b5["badge"], b5["seg"], b5["first"], b5["gold"]), (5, 1200, True, False))
        self.assertEqual(b5["delta"], {"pb": None, "best": None, "sob": None, "median": None})
        self.assertEqual(s["shown"], 6)
        self.assertEqual(s["run"]["current"]["badge"], 6)

    def test_a_jump_has_no_current_segment(self):
        rows = emerald()
        rows[-1] = run(5, "Running", 5, {1: 450}, badges=2, playtime=1900)   # badge 2 seen without a time
        r = compute.splits(rows, rows[-1], now=NOW)["run"]
        self.assertEqual([x["badge"] for x in r["splits"]], [1])
        self.assertIsNone(r["current"])

    def test_first_ever_attempt(self):
        only = [run(1, "Running", 1, {1: 800}, playtime=1000)]
        s = compute.splits(only, only[0], now=NOW)
        self.assertIsNone(s["pbRun"])
        self.assertEqual(s["run"]["splits"][0]["first"], True)
        self.assertEqual(s["run"]["current"]["seg"], 200)
        self.assertIsNone(s["possible"])

    def test_sixteen_badges(self):
        rows = [run(1, "Died", 1, {1: 400, 2: 900}, profile="crystal-kaizo", playtime=1000)]
        s = compute.splits(rows, game="crystal", now=NOW)
        self.assertEqual((s["cap"], len(s["badges"]), s["badges"][15]["leader"]), (16, 16, "Blue"))

    def test_other_modes_and_parallel_runs(self):
        rows = emerald() + [run(1, "Died", 6, {1: 100}, profile="emerald-standard"),
                            run(7, "Died", 7, {1: 300}, profile="emerald-kaizo@4K2Q")]
        s = compute.splits(rows, rows[4], now=NOW)
        # a parallel Kaizo run counts with Kaizo (its 300 is the best badge 1), Standard doesn't
        self.assertEqual((s["badges"][0]["best"]["seg"], s["badges"][0]["best"]["n"]), (300, 7))
        self.assertEqual(s["attempts"], 6)


class Card(unittest.TestCase):
    def test_follows_the_run_going_now(self):
        rows = emerald()
        c = compute.splits_card(rows, rows[-1], now=NOW)
        self.assertEqual(c["run"]["n"], 5)

    def test_a_finished_run_shows_for_a_while_then_the_pb(self):
        rows = emerald()[:4]
        last = dict(rows[2], ended=NOW - 60)
        self.assertEqual(compute.splits_card(rows, last, now=NOW)["run"]["n"], 3)
        last = dict(rows[2], ended=NOW - compute.PB_RECENT - 1)
        c = compute.splits_card(rows, last, now=NOW)
        self.assertIsNone(c["run"])
        self.assertEqual((c["gameName"], c["pbRun"]["n"]), ("Emerald", 3))

    def test_pinned_game(self):
        rows = emerald() + [run(1, "Died", 6, {1: 100}, profile="emerald-standard")]
        c = compute.splits_card(rows, rows[4], game="emerald", ruleset="standard", now=NOW)
        self.assertEqual((c["ruleset"], c["run"], c["attempts"]), ("standard", None, 1))

    def test_nothing(self):
        self.assertIsNone(compute.splits_card([], None, now=NOW))


class Dashboard(unittest.TestCase):
    def test_splits_per_game_and_mode(self):
        rows = emerald() + [run(1, "Died", 6, {1: 100}, profile="emerald-standard"),
                            run(1, "Died", 7, None, profile="crystal-kaizo", badges=0)]
        d = compute.dashboard(rows, now=NOW)
        self.assertEqual([(s["game"], s["ruleset"], s["attempts"]) for s in d["splits"]],
                         [("emerald", "kaizo", 5), ("emerald", "standard", 1)])     # Crystal has no badge time
        self.assertEqual(compute.dashboard(rows, profile="emerald-standard", now=NOW)["splits"][0]["attempts"], 1)

    def test_current_carries_the_run_against_its_splits(self):
        rows = emerald()
        cur = compute.current(rows, now=NOW)
        self.assertEqual(cur["splits"]["run"]["splits"][0]["delta"]["pb"], -250)
        live = {"profile": "emerald-kaizo", "n": 5, "playtime": 2400}
        self.assertEqual(compute.current(rows, live=live, now=NOW)["splits"]["run"]["current"]["seg"], 1100)
        self.assertIsNone(compute.current(emerald()[:4], now=NOW)["splits"])   # no run going: none


class Route(unittest.TestCase):
    """GET /api/splits on the overlay server."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        log = os.path.join(cls.tmp, "attempts.json")
        rows = emerald()
        with open(log, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "attempts": {r["id"]: {k: v for k, v in r.items() if k in (
                "id", "profile", "game", "ruleset", "gen", "n", "started", "ended", "lastSeen", "status", "badges",
                "playtime", "splits", "level")} for r in rows}}, f)
        stats = ironstats.Stats(log_path=log, state_path=os.path.join(cls.tmp, "state.json"),
                                theme_path=os.path.join(cls.tmp, "theme.json"), event_paths=[])
        cls.srv = ironstats.OverlayServer(stats, port=0)
        cls.url = cls.srv.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.stop()

    def get(self, q=""):
        with urllib.request.urlopen(self.url + "api/splits" + q, timeout=10) as r:
            return json.loads(r.read())

    def test_the_run_going_now(self):
        d = self.get()
        self.assertEqual((d["gameName"], d["run"]["n"], d["pbRun"]["n"]), ("Emerald", 5, 3))
        self.assertEqual(d["run"]["splits"][1]["delta"]["sob"], 100)

    def test_bad_arguments(self):
        for q in ("?ruleset=kaizo", "?game=" + "x" * 61):
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.get(q)
            self.assertEqual(e.exception.code, 400)

    def test_the_page_knows_the_card(self):
        with urllib.request.urlopen(self.url + "?show=splits", timeout=10) as r:
            page = r.read().decode("utf-8")
        self.assertIn('/api/splits', page)


if __name__ == "__main__":
    unittest.main()
