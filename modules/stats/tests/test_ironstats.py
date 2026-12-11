"""Run from modules/stats:  python -m unittest discover -s tests -v"""
import datetime as dt, json, os, sys, tempfile, unittest, urllib.error, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import ironstats  # noqa: E402
from ironstats import compute, logdata  # noqa: E402

NOW = dt.datetime(2026, 12, 10, 20, 0).timestamp()


def ts(day, hour=12):
    return int(dt.datetime(2026, 12, day, hour, 0).timestamp())


def rec(profile, n, status, day, badges=0, level=None, starter=None, lead=None, cause="", killerTrainer=None,
        killerMon=None, location=None, playtime=None, milestones=(), furthest=None, edits=None, trainers=0):
    game, rs = profile.split("-", 1)
    t = ts(day)
    return {"id": f"{profile}#{n}", "profile": profile, "game": game, "ruleset": rs,
            "gen": {"emerald": 3, "leafgreen": 3, "crystal": 2, "yellow": 1}[game], "n": n, "started": t,
            "ended": None if status == "Running" else t + 1800, "lastSeen": t + 1800, "status": status,
            "starter": starter, "lead": lead or starter, "level": level, "badges": badges, "location": location,
            "playtime": playtime, "furthest": furthest, "milestones": [{"name": m, "group": "Gym", "t": t} for m in milestones],
            "trainers": trainers, "killerTrainer": killerTrainer, "killerMon": killerMon, "seed": str(n), "cause": cause,
            "notes": "", "edits": edits or {}}


def sample_db():
    A = [
        rec("emerald-kaizo", 1, "Died", 1, 0, 9, "Torchic", cause="Crit", killerTrainer="Youngster Calvin",
            killerMon="Poochyena (Lv 7)", location="Route 102", playtime=900, trainers=2),
        rec("emerald-kaizo", 2, "Died", 2, 1, 18, "Mudkip", cause="Crit", killerTrainer="Leader Brawly",
            killerMon="Makuhita (Lv 24)", location="Dewford Gym", playtime=3600, milestones=["Leader Roxanne"],
            furthest="Leader Roxanne", trainers=12),
        rec("emerald-kaizo", 3, "Reset", 3, 0, 5, "Treecko"),
        rec("emerald-kaizo", 4, "Died", 4, 2, 25, "Mudkip", killerTrainer="Wild Pokemon", killerMon="Zubat (Lv 20)",
            location="Granite Cave", playtime=5400, milestones=["Leader Roxanne", "Leader Brawly"], furthest="Leader Brawly",
            edits={"cause": "ignored here", "level": 26}, trainers=20),
        rec("crystal-kaizo", 1, "Won", 9, 16, 80, "Totodile", playtime=60000,
            milestones=["Leader Falkner", "Red"], furthest="Red", trainers=200),
        rec("crystal-kaizo", 2, "Running", 10, 1, 14, "Cyndaquil", location="Violet City", playtime=1500, trainers=8),
    ]
    return {"version": 1, "attempts": {r["id"]: r for r in A}, "offsets": {}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = os.path.join(self.tmp.name, "attempts.json")
        self.state = os.path.join(self.tmp.name, "state.json")
        self.theme = os.path.join(self.tmp.name, "ui_theme.json")
        with open(self.log, "w", encoding="utf-8") as f:
            json.dump(sample_db(), f)
        self.rows = logdata.AttemptLog(self.log).load()

    def tearDown(self):
        self.tmp.cleanup()


class TestLog(Base):
    def test_view_applies_edits_but_not_cause(self):
        r = {x["id"]: x for x in self.rows}["emerald-kaizo#4"]
        self.assertEqual(r["level"], 26)              # edit wins
        self.assertEqual(r["cause"], "")              # cause/notes come from their own fields, as in the launcher
        self.assertEqual(r["gameName"], "Emerald")
        self.assertEqual(r["rulesetName"], "Kaizo")

    def test_odd_but_readable_files(self):
        cases = {'[1, 2]': 0, '{"attempts": [{"id": "a-1", "ruleset": "crystal-kaizo"}]}': 1, '{"attempts": null}': 0,
                 '{"attempts": {"a": 5}}': 0, '﻿{"attempts": {"a-1": {"id": "a-1"}}}': 1}
        for text, n in cases.items():
            with self.subTest(text):
                with open(self.log, "w", encoding="utf-8") as f:
                    f.write(text)
                rows = logdata.AttemptLog(self.log).load()
                self.assertEqual(len(rows), n)
                compute.dashboard(rows)
        with open(self.state, "w", encoding="utf-8") as f:
            f.write('﻿{"x": 1}')
        self.assertEqual(logdata.read_json(self.state), {"x": 1})

    def test_missing_and_broken_file(self):
        self.assertEqual(logdata.AttemptLog(os.path.join(self.tmp.name, "nope.json")).load(), [])
        lg = logdata.AttemptLog(self.log)
        self.assertEqual(len(lg.load()), 6)
        with open(self.log, "w", encoding="utf-8") as f:
            f.write("{ half written")
        os.utime(self.log, ns=(1, 10**18))
        self.assertEqual(len(lg.load()), 6)           # keeps the last good copy

    def test_reads_real_launcher_log_if_present(self):
        if not os.path.exists(logdata.DEFAULT_LOG):
            self.skipTest("no launcher log")
        rows = logdata.AttemptLog().load()
        compute.dashboard(rows)
        compute.current(rows, logdata.read_json(logdata.DEFAULT_STATE))


class TestCompute(Base):
    def test_overall(self):
        s = compute.summarize(self.rows, NOW)
        self.assertEqual((s["attempts"], s["deaths"], s["wins"], s["resets"], s["running"]), (6, 3, 1, 1, 1))
        self.assertEqual(s["winRate"], 0.25)
        self.assertEqual(s["best"][0]["id"], "crystal-kaizo#1")
        self.assertEqual(s["best"][1]["id"], "emerald-kaizo#4")
        self.assertEqual(s["time"]["playtime"], 900 + 3600 + 5400 + 60000 + 1500)
        self.assertEqual(s["time"]["longestRun"]["id"], "crystal-kaizo#1")
        self.assertEqual(s["causes"][0], {"name": "Crit", "count": 2})
        self.assertIn({"name": "Not recorded", "count": 1}, s["causes"])
        self.assertEqual([k["name"] for k in s["killerPokemon"]], ["Makuhita", "Poochyena", "Zubat"])
        self.assertIn({"name": "Wild Pokemon", "count": 1}, s["killerTrainers"])
        self.assertEqual(s["deathsByBadges"][:3], [1, 1, 1])
        self.assertEqual(len(s["deathsByBadges"]), 17)    # a Gen 2 game is in the mix: 16 badges
        self.assertEqual(s["milestonesBeaten"][0], {"name": "Leader Roxanne", "count": 2})
        self.assertEqual(s["starters"][0]["name"], "Mudkip")
        self.assertEqual(s["starters"][0]["bestBadges"], 2)
        self.assertEqual(s["endedAfter"][0]["count"], 1)

    def test_streaks(self):
        s = compute.streaks(self.rows, NOW)
        self.assertEqual(s["playDays"], {"current": 2, "longest": 4, "total": 6})
        self.assertEqual(s["wins"], {"current": 1, "longest": 1})
        self.assertEqual(s["firstBadge"], {"current": 3, "longest": 3})
        self.assertEqual(s["withoutWin"], {"current": 0, "longest": 3})
        self.assertEqual(s["attemptsSinceBest"], 1)

    def test_personal_bests(self):
        pb = [b["id"] for b in compute.personal_bests(self.rows)]
        self.assertEqual(pb, ["emerald-kaizo#1", "emerald-kaizo#2", "emerald-kaizo#4", "crystal-kaizo#1"])

    def test_dashboard_filters_and_groups(self):
        d = compute.dashboard(self.rows, game="emerald", now=NOW)
        self.assertEqual(d["overall"]["attempts"], 4)
        self.assertEqual([p["profile"] for p in d["byProfile"]], ["emerald-kaizo"])
        self.assertEqual(len(d["options"]), 2)
        all_ = compute.dashboard(self.rows, now=NOW)
        self.assertEqual({p["profile"]: p["attempts"] for p in all_["byProfile"]}, {"emerald-kaizo": 4, "crystal-kaizo": 2})
        self.assertEqual(all_["byGame"][0]["best"]["id"], "emerald-kaizo#4")
        self.assertEqual(compute.dashboard(self.rows, gen=2, now=NOW)["overall"]["wins"], 1)
        self.assertEqual(compute.dashboard(self.rows, since=ts(9), now=NOW)["overall"]["attempts"], 2)
        json.dumps(all_)  # must be JSON-safe

    def test_current(self):
        c = compute.current(self.rows, None, None, NOW)
        self.assertEqual(c["run"]["id"], "crystal-kaizo#2")
        self.assertEqual(c["attempt"], 2)
        self.assertEqual(c["best"]["id"], "crystal-kaizo#1")
        self.assertEqual(c["today"]["attempts"], 1)
        self.assertFalse(c["isBest"])
        # state.json says Emerald was played last: its latest attempt is shown
        c = compute.current(self.rows, {"last": {"game": "emerald", "ruleset": "kaizo"}}, None, NOW)
        self.assertEqual(c["run"]["id"], "emerald-kaizo#4")
        self.assertTrue(c["isBest"])
        # values pushed by the app win
        c = compute.current(self.rows, None, {"profile": "crystal-kaizo", "level": 15, "hp": 30, "maxHp": 40}, NOW)
        self.assertEqual((c["run"]["level"], c["run"]["hp"]), (15, 30))

    def test_empty(self):
        s = compute.summarize([], NOW)
        self.assertEqual(s["attempts"], 0)
        self.assertIsNone(compute.current([], None, None, NOW)["run"])
        self.assertEqual(compute.dashboard([], now=NOW)["byProfile"], [])

    def test_no_progress_is_not_a_best(self):
        rows = [logdata.view(rec("emerald-kaizo", 1, "Reset", 1))]
        self.assertIsNone(compute.current(rows, None, None, NOW)["best"])
        self.assertEqual(compute.personal_bests(rows), [])


class TestHowFarRunsGet(unittest.TestCase):
    """funnel / wall / form: badge-by-badge survival and whether recent runs get further."""

    @staticmethod
    def runs(badges, profile="emerald-kaizo", start_day=1, won=()):
        """One finished run per entry of `badges` (in order, a day apart); indexes in `won` are wins."""
        return [logdata.view(rec(profile, i + 1, "Won" if i in won else "Died", start_day + i, b, level=10 + 5 * b))
                for i, b in enumerate(badges)]

    def test_funnel_counts_runs_reaching_each_badge(self):
        steps = compute.funnel(self.runs([0, 0, 1, 1, 2, 3]))
        self.assertEqual([s["badges"] for s in steps], [1, 2, 3, 4])   # one past the best: the next badge to beat
        self.assertEqual([s["reached"] for s in steps], [4, 2, 1, 0])
        self.assertEqual([s["arrived"] for s in steps], [6, 4, 2, 1])
        self.assertEqual(steps[0]["pct"], round(4 / 6, 4))
        self.assertEqual(steps[1]["passRate"], 0.5)
        self.assertEqual(steps[0]["label"], "Badge 1 (Roxanne)")
        self.assertEqual(steps[3]["leader"], "Flannery")

    def test_funnel_skips_resets_and_running(self):
        rows = self.runs([1, 2]) + [logdata.view(rec("emerald-kaizo", 9, "Reset", 9, 0)),
                                    logdata.view(rec("emerald-kaizo", 10, "Running", 10, 5))]
        self.assertEqual(compute.funnel(rows)[0]["arrived"], 2)

    def test_win_counts_every_badge_and_adds_a_won_step(self):
        steps = compute.funnel(self.runs([0, 8, 8], won=(2,)))
        self.assertEqual(len(steps), 9)
        self.assertEqual(steps[7]["label"], "Badge 8 (Juan)")
        self.assertEqual(steps[7]["reached"], 2)
        self.assertEqual(steps[-1], {"step": "won", "badges": None, "leader": None, "label": "Won the game",
                                     "reached": 1, "pct": round(1 / 3, 4), "arrived": 2, "passRate": 0.5})

    def test_gen2_goes_to_16_badges(self):
        steps = compute.funnel(self.runs([10, 15, 16], profile="crystal-kaizo", won=(2,)))
        self.assertEqual(steps[15]["label"], "Badge 16 (Blue)")
        self.assertEqual(steps[-1]["step"], "won")

    def test_no_funnel_across_games_or_without_finished_runs(self):
        self.assertEqual(compute.funnel(self.runs([1, 2]) + self.runs([3], profile="leafgreen-kaizo")), [])
        self.assertEqual(compute.funnel([]), [])
        self.assertEqual(compute.funnel([logdata.view(rec("emerald-kaizo", 1, "Running", 1, 2))]), [])

    def test_wall_is_the_hardest_step_with_enough_runs(self):
        # badge 1: 5 of 6 pass; badge 2: 1 of 5 pass (the wall); badge 3: 0 of 1 (too few runs to count)
        steps = compute.funnel(self.runs([0, 1, 1, 1, 1, 2]))
        w = compute.wall(steps)
        self.assertEqual((w["badges"], w["arrived"], w["reached"]), (2, 5, 1))
        self.assertIsNone(compute.wall(compute.funnel(self.runs([0, 3]))))   # 2 runs: too few for a wall
        self.assertIsNone(compute.wall([]))

    def test_form_up_down_steady(self):
        self.assertEqual(compute.form(self.runs([0, 0, 0, 0, 2, 3, 2]))["trend"], "up")
        self.assertEqual(compute.form(self.runs([3, 3, 3, 0, 0, 0]))["trend"], "down")
        self.assertEqual(compute.form(self.runs([1, 1, 1, 1, 1, 1]))["trend"], "steady")

    def test_form_compares_the_latest_runs_with_the_rest(self):
        f = compute.form(self.runs([0] * 20 + [2] * 10))
        self.assertEqual((f["recent"]["runs"], f["earlier"]["runs"]), (10, 20))
        self.assertEqual((f["recent"]["avgBadges"], f["earlier"]["avgBadges"]), (2, 0))
        self.assertEqual((f["recent"]["avgLevel"], f["earlier"]["avgLevel"]), (20, 10))
        self.assertEqual((f["trend"], f["by"]), ("up", "badges"))

    def test_form_falls_back_to_level_when_badges_dont_move(self):
        rows = [logdata.view(rec("emerald-kaizo", i + 1, "Died", 1 + i, 0, level=lv)) for i, lv in enumerate([8, 9, 8, 14, 15, 13])]
        f = compute.form(rows)
        self.assertEqual((f["trend"], f["by"]), ("up", "level"))

    def test_form_needs_enough_runs_of_one_game(self):
        self.assertIsNone(compute.form(self.runs([0, 1, 2, 3, 4])))    # 5 runs: 2 recent vs 3 earlier is too few
        self.assertIsNone(compute.form(self.runs([0, 1, 2]) + self.runs([0, 1, 2], profile="leafgreen-kaizo", start_day=5)))

    def test_summary_and_dashboard_carry_them(self):
        rows = self.runs([0, 1, 1, 1, 1, 2])
        s = compute.summarize(rows, NOW)
        self.assertEqual(s["funnel"], compute.funnel(rows))
        self.assertEqual(s["wall"]["badges"], 2)
        self.assertEqual(s["form"]["trend"], "up")
        d = compute.dashboard(rows + self.runs([4], profile="leafgreen-kaizo", start_day=20), now=NOW)
        self.assertEqual(d["overall"]["funnel"], [])   # two games mixed: per game only
        self.assertEqual([p["funnel"] != [] for p in d["byProfile"]], [True, True])


class TestServer(Base):
    def test_endpoints(self):
        with open(self.theme, "w", encoding="utf-8") as f:
            json.dump({"css": {"--bg": "#000000", "--em": "#ff00ff", "bad": "x"}, "t": 5}, f)
        srv = ironstats.OverlayServer(ironstats.Stats(self.log, self.state, self.theme), port=0)
        url = srv.start()
        try:
            get = lambda p: urllib.request.urlopen(url + p, timeout=5)
            page = get("").read().decode()
            self.assertIn("/api/current", page)
            cur = json.load(get("api/current"))
            self.assertEqual(cur["attempt"], 2)
            st = json.load(get("api/stats?game=emerald&gen=3"))
            self.assertEqual(st["overall"]["attempts"], 4)
            th = json.load(get("api/theme"))
            self.assertEqual(th["css"]["--em"], "#ff00ff")
            self.assertEqual(th["css"]["--gold"], "#e0b84a")
            self.assertNotIn("bad", th["css"])
            req = urllib.request.Request(url + "api/live", data=json.dumps({"profile": "crystal-kaizo", "level": 33}).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
            self.assertEqual(json.load(urllib.request.urlopen(req, timeout=5)), {"ok": True})
            self.assertEqual(json.load(get("api/current"))["run"]["level"], 33)
            # a plain-text POST (what a web page could send without a preflight) is refused
            bad = urllib.request.Request(url + "api/live", data=b"{}", headers={"Content-Type": "text/plain"}, method="POST")
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(bad, timeout=5)
            self.assertEqual(e.exception.code, 415)
            e.exception.close()
            urllib.request.urlopen(urllib.request.Request(url + "api/live", method="DELETE"), timeout=5)
            self.assertEqual(json.load(get("api/current"))["run"]["level"], 14)
            with self.assertRaises(urllib.error.HTTPError) as e:
                get("nope")
            e.exception.close()
        finally:
            srv.stop()

    def test_bad_body_length_is_refused_quickly(self):
        import socket
        srv = ironstats.OverlayServer(ironstats.Stats(self.log, self.state, self.theme), port=0)
        url = srv.start()
        try:
            host, port = urllib.parse.urlparse(url).netloc.split(":")
            for n in ("-1", str(10 ** 9)):
                with self.subTest(n), socket.create_connection((host, int(port)), timeout=5) as c:
                    head = "POST /api/live HTTP/1.1|Host: x|Content-Type: application/json|Content-Length: %s||" % n   # no body: an unread body makes Windows reset the socket
                    c.sendall(head.replace("|", "\r\n").encode())
                    self.assertIn(b" 413 ", c.recv(200))      # answered, not left waiting for a body
        finally:
            srv.stop()

    def test_binds_localhost_only(self):
        srv = ironstats.OverlayServer(ironstats.Stats(self.log, self.state, self.theme), port=0)
        srv.start()
        try:
            self.assertEqual(srv.httpd.server_address[0], "127.0.0.1")
        finally:
            srv.stop()


if __name__ == "__main__":
    unittest.main()
