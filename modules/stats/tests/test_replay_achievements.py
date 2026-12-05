"""Run replays (event logs -> timeline) and achievements. Temp files only: nothing reads or writes Launcher\\data."""
import json, os, sys, tempfile, unittest, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import ironstats  # noqa: E402
from ironstats import achievements, events, logdata, replay  # noqa: E402
from test_ironstats import rec, sample_db, ts  # noqa: E402


def rows_of(*recs):
    return [logdata.view(r) for r in recs]


def gen3_events(t0, profile="Emerald Kaizo", n=4):
    def ev(typ, dt, **k):
        return {"type": typ, "t": t0 + dt, "profile": profile, "attempt": n, "game": "Emerald", **k}
    lead = lambda lv, hp=40, mx=40, sp="Mudkip": {"species": sp, "level": lv, "hp": hp, "maxhp": mx}
    return [
        ev("session", 0, team=[{"species": "Mudkip", "level": 5}], seed=123, playtime=0),
        ev("status", 30, badges=0, location="Littleroot Town", playtime=30, lead=lead(5)),
        ev("status", 35, badges=0, location="Littleroot Town", playtime=35, lead=lead(5)),     # spam: no moment
        ev("status", 600, badges=0, location="Route 101", playtime=600, lead=lead(9)),
        ev("battle_end", 900, outcome="won", playtime=900, lead=lead(12, 4, 40),
           battle={"trainer": "Youngster Calvin", "trainerId": 3, "enemy": {"species": "Poochyena", "level": 7}}),
        ev("battle_end", 950, outcome="won", playtime=950, lead=lead(12),
           battle={"wild": True, "trainer": None, "enemy": {"species": "Zigzagoon", "level": 3}}),
        ev("battle_end", 2400, outcome="won", playtime=2400, lead=lead(16, sp="Marshtomp"),
           battle={"trainer": "Leader Roxanne", "group": "Gym", "trainerId": 265,
                   "enemy": {"species": "Nosepass", "level": 15}}),
        ev("status", 2410, badges=1, location="Rustboro Gym", playtime=2410, lead=lead(16, sp="Marshtomp")),
        ev("status", 3000, badges=1, location="Dewford Town", playtime=3000, lead=lead(21, sp="Marshtomp")),
        ev("game_over", 3600, result="lost", playtime=3600, location="Dewford Gym", lead=lead(22, 0, 70, "Marshtomp"),
           battle={"trainer": "Leader Brawly", "enemy": {"species": "Makuhita", "level": 24}},
           screenshot=r"C:\x\Launcher\data\runs\Emerald Kaizo #4 death.png"),
    ]


class Profiles(unittest.TestCase):
    def test_resolve_profile(self):
        r = events.resolve_profile
        self.assertEqual(r("LeafGreen Custom"), "leafgreen-custom")
        self.assertEqual(r("Emerald Kaizo"), "emerald-kaizo")
        self.assertEqual(r("Crystal Super Kaizo"), "crystal-superkaizo")
        self.assertEqual(r("FireRed Kaizo Doubles"), "firered-doubles")
        self.assertEqual(r("RSE Kaizo"), "emerald-kaizo")
        self.assertEqual(r("Emerald Kaizo run-r472j"), "emerald-kaizo@r472j")
        self.assertEqual(r("emerald-kaizo@r472j"), "emerald-kaizo@r472j")
        self.assertIsNone(r("Something Else"))
        self.assertIsNone(r(None))

    def test_attempt_id(self):
        self.assertEqual(events.attempt_id({"profile": "RSE Kaizo", "attempt": 3}), "emerald-kaizo#3")
        self.assertEqual(events.attempt_id({"game": "crystal", "ruleset": "kaizo", "attempt": 2}), "crystal-kaizo#2")
        self.assertIsNone(events.attempt_id({"profile": "RSE Kaizo", "attempt": True}))
        self.assertIsNone(events.attempt_id({"profile": "RSE Kaizo"}))


class EventLogReading(unittest.TestCase):
    def test_incremental_half_lines_and_rewrite(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "tracker.jsonl")
            log = events.EventLog([p, os.path.join(d, "gb.jsonl")])
            self.assertEqual(log.for_attempt("emerald-kaizo#1"), [])               # no files yet
            a = {"type": "status", "t": 2, "profile": "Emerald Kaizo", "attempt": 1}
            b = {"type": "status", "t": 1, "profile": "Emerald Kaizo", "attempt": 1}
            with open(p, "w", encoding="utf-8") as f:
                f.write(json.dumps(a) + "\n" + "not json\n" + json.dumps({"t": 5}) + "\n" + json.dumps(b)[:10])
            self.assertEqual([e["t"] for e in log.for_attempt("emerald-kaizo#1")], [2])
            with open(p, "a", encoding="utf-8") as f:                               # the half line is finished
                f.write(json.dumps(b)[10:] + "\n")
            self.assertEqual([e["t"] for e in log.for_attempt("emerald-kaizo#1")], [1, 2])
            with open(p, "w", encoding="utf-8") as f:                               # rewritten smaller
                f.write(json.dumps({**a, "attempt": 2}) + "\n")
            self.assertEqual(log.for_attempt("emerald-kaizo#1"), [])
            self.assertEqual(log.attempts(), ["emerald-kaizo#2"])


class Reconcile(unittest.TestCase):
    """A faint, then Continue, then a new seed: the launcher logs Reset, but it was a death."""

    def setup(self, after_continue=()):
        row = rows_of(rec("leafgreen-custom", 3, "Reset", 3, 1, 18, killerTrainer="Bug Catcher Marilyn",
                          location="Pokemon Center", playtime=1815))[0]
        t = row["started"]
        ev = lambda typ, dt, pt, **k: {"type": typ, "t": t + dt, "playtime": pt, "profile": "LeafGreen Custom",
                                       "attempt": 3, **k}
        evs = [ev("status", 10, 10, location="Route 1"),
               ev("game_over", 1800, 1815, result="lost", location="Mt. Moon",
                  battle={"trainer": "Bug Catcher Marilyn", "enemy": {"species": "Kakuna", "level": 11}}),
               ev("status", 1803, 1815, location="Pokemon Center"), ev("continued", 1810, 1815)]
        evs += [ev("status", 1810 + p, 1815 + p, location="Route 4") for p in after_continue]
        return row, {row["id"]: evs}

    def test_abandoned_after_continue_is_a_death(self):
        row, by = self.setup()
        fixed = events.reconcile([row], by)[0]
        self.assertEqual((fixed["status"], fixed["statusFrom"], fixed["location"]), ("Died", "events", "Mt. Moon"))
        self.assertEqual(fixed["ended"], row["started"] + 1800)
        rp = replay.replay(fixed, by[row["id"]])
        self.assertEqual(rp["moments"][-1]["kind"], "death")

    def test_kept_playing_after_continue_stays(self):
        row, by = self.setup(after_continue=(10, 120))
        self.assertEqual(events.reconcile([row], by)[0]["status"], "Reset")

    def test_hand_set_status_and_no_events_stay(self):
        row, by = self.setup()
        row["edits"] = {"status": "Reset"}
        self.assertEqual(events.reconcile([row], by)[0]["status"], "Reset")
        row2 = dict(row, edits={})
        self.assertEqual(events.reconcile([row2], {})[0]["status"], "Reset")
        won = dict(row2, status="Won")
        self.assertEqual(events.reconcile([won], by)[0]["status"], "Won")


class Replays(unittest.TestCase):
    def setUp(self):
        self.row = rows_of(rec("emerald-kaizo", 4, "Died", 4, 1, 22, "Mudkip", killerTrainer="Leader Brawly",
                               killerMon="Makuhita (Lv 24)", location="Dewford Gym", playtime=3600,
                               milestones=["Leader Roxanne"], trainers=2))[0]
        self.row["notes"] = "[0:20:00 · Route 102] Brock... no, Roxanne has Rock Tomb"
        self.evs = gen3_events(self.row["started"])

    def test_gen3_timeline(self):
        rp = replay.replay(self.row, self.evs)
        kinds = [m["kind"] for m in rp["moments"]]
        self.assertEqual(kinds[0], "start")
        self.assertEqual(kinds[-1], "death")
        self.assertEqual(kinds.count("death"), 1)                                   # not again from the log
        self.assertEqual(kinds.count("boss"), 1)                                    # events and milestones agree
        self.assertIn("close_call", kinds)
        self.assertIn("badge", kinds)
        self.assertIn("lead", kinds)                                                # Mudkip -> Marshtomp
        badge = next(m for m in rp["moments"] if m["kind"] == "badge")
        self.assertEqual((badge["title"], badge["detail"]), ("Badge 1: Roxanne", "1 badge (after Roxanne)"))
        death = rp["moments"][-1]
        self.assertEqual((death["killer"], death["killerMon"], death["screenshot"]),
                         ("Leader Brawly", "Makuhita Lv 24", "Emerald Kaizo #4 death.png"))
        self.assertEqual(death["progress"], 1.0)
        self.assertEqual(len([m for m in rp["moments"] if m["kind"] == "location"]), 4)  # 101, Rustboro Gym, Dewford x2
        note = next(m for m in rp["moments"] if m["kind"] == "note")
        self.assertEqual((note["playtime"], note["detail"]), (1200, "Route 102"))
        progress = [m["progress"] for m in rp["moments"]]
        self.assertEqual(progress, sorted(progress))
        self.assertEqual([p["location"] for p in rp["path"]][:2], ["Littleroot Town", "Route 101"])
        self.assertEqual(rp["path"][-1]["to"], 3600)
        self.assertEqual(rp["levels"][0], {"playtime": 0, "level": 5})
        self.assertEqual(rp["summary"]["closeCalls"], 1)
        self.assertEqual(rp["source"], "events")
        json.dumps(rp)

    def test_rooms_stay_off_the_timeline_and_wild_deaths(self):
        for room in ("Mom's House", "PokéMart", "Pokémon Center", "Prof. Birch's Lab", "May's House 2F", "Mt. Moon B1F"):
            self.assertTrue(replay.INDOORS.search(room), room)
        for place in ("Route 101", "Lavender Town", "Rustboro Gym", "Labyrinth Cave", "Martial Arts Dojo"):
            self.assertFalse(replay.INDOORS.search(place), place)
        self.assertEqual(replay._fainted("Wild Pokemon", "Bagon Lv 3"), "Fainted to a wild Bagon")
        self.assertEqual(replay._fainted("Wild Pokemon", "Zubat (Lv 20)"), "Fainted to a wild Zubat")
        self.assertEqual(replay._fainted(None, None), "Fainted")

    def test_from_the_log_alone(self):
        rp = replay.replay(self.row, [])
        self.assertEqual([m["kind"] for m in rp["moments"]], ["start", "boss", "note", "death"])
        self.assertEqual(rp["source"], "log")
        won = rows_of(rec("crystal-kaizo", 1, "Won", 9, 16, 80, playtime=60000))[0]
        self.assertEqual(replay.replay(won, [])["moments"][-1]["kind"], "won")
        self.assertIsNone(replay.replay(None, []))

    def test_gen12_vocabulary(self):
        row = rows_of(rec("crystal-kaizo", 2, "Running", 10, 1, 14, "Cyndaquil", playtime=1500))[0]
        t = row["started"]
        ev = lambda typ, dt, **k: {"type": typ, "t": t + dt, "game": "crystal", "gen": 2, "ruleset": "kaizo",
                                   "attempt": 2, **k}
        evs = [ev("new_game", 0), ev("starter", 5, species="Cyndaquil"), ev("location", 60, location="Route 29"),
               ev("caught", 100, species="Pidgey"), ev("level_up", 200, slot=0, species="Cyndaquil", **{"from": 9, "to": 10}),
               ev("evolved", 900, **{"from": "Cyndaquil", "to": "Quilava"}),
               ev("boss_defeated", 1000, trainer="Falkner"), ev("badge", 1001, badge="Zephyr", count=1)]
        rp = replay.replay(row, evs)
        titles = [m["title"] for m in rp["moments"]]
        for want in ("Chose Cyndaquil", "Caught Pidgey", "Cyndaquil reached Lv 10", "Cyndaquil evolved into Quilava",
                     "Beat Falkner", "Badge 1: Falkner"):
            self.assertIn(want, titles)
        self.assertEqual(rp["moments"][-1]["kind"], "badge")                       # still running: no end


class Achievements(unittest.TestCase):
    def test_sample_log(self):
        rows = [logdata.view(r) for r in sample_db()["attempts"].values()]
        a = achievements.achievements(rows)
        by = {x["id"]: x for x in a["items"]}
        self.assertEqual(a["total"], len(achievements.DEFS))
        self.assertTrue(by["attempts1"]["unlocked"])
        self.assertEqual(by["attempts1"]["attempt"]["id"], "emerald-kaizo#1")
        self.assertEqual(by["badge1"]["attempt"]["id"], "emerald-kaizo#2")
        self.assertEqual(by["champion"]["attempt"]["id"], "crystal-kaizo#1")
        self.assertTrue(by["kaizoChampion"]["unlocked"])
        self.assertFalse(by["attempts10"]["unlocked"])
        self.assertEqual(by["attempts10"]["progress"], {"value": 6, "goal": 10})
        self.assertEqual(by["gens"]["progress"]["value"], 2)
        self.assertTrue(by["trainers10"]["unlocked"])
        self.assertEqual(a["unlocked"], sum(x["unlocked"] for x in a["items"]))
        self.assertLessEqual(len(a["recent"]), 5)
        json.dumps(a)

    def test_flags(self):
        night = rec("emerald-kaizo", 1, "Died", 1, playtime=120)
        night["started"] = ts(1, 3)
        rows = rows_of(night)
        by = {x["id"]: x for x in achievements.achievements(rows)["items"]}
        self.assertTrue(by["nightOwl"]["unlocked"])
        self.assertTrue(by["speedBump"]["unlocked"])
        self.assertFalse(by["comeback"]["unlocked"])

    def test_comeback_and_daily(self):
        recs = [rec("emerald-kaizo", n, "Died", 5, badges=0, level=5) for n in range(1, 11)]
        recs.append(rec("emerald-kaizo", 11, "Died", 5, badges=1, level=12))
        rows = rows_of(*recs)
        by = {x["id"]: x for x in achievements.achievements(rows)["items"]}
        self.assertEqual(by["comeback"]["attempt"]["n"], 11)
        self.assertEqual(by["dailyTen"]["attempt"]["n"], 10)
        self.assertEqual(by["attempts10"]["attempt"]["n"], 10)

    def test_new_for(self):
        rows = rows_of(rec("emerald-kaizo", 1, "Died", 1, badges=0, level=5),
                       rec("emerald-kaizo", 2, "Running", 2, badges=1, level=11))
        new = {x["id"] for x in achievements.new_for(rows, rows[1])}
        self.assertEqual(new, {"badge1", "kaizoBadge"})
        self.assertEqual({x["id"] for x in achievements.new_for(rows, rows[0])}, {"attempts1"})
        self.assertEqual(achievements.new_for(rows, None), [])


class Routes(unittest.TestCase):
    def test_achievements_replay_and_current(self):
        with tempfile.TemporaryDirectory() as d:
            row = rec("emerald-kaizo", 4, "Died", 4, 1, 22, "Mudkip", playtime=3600, milestones=["Leader Roxanne"])
            log = os.path.join(d, "attempts.json")
            with open(log, "w", encoding="utf-8") as f:
                json.dump({"attempts": {row["id"]: row}}, f)
            ev = os.path.join(d, "tracker.jsonl")
            with open(ev, "w", encoding="utf-8") as f:
                f.writelines(json.dumps(e) + "\n" for e in gen3_events(row["started"]))
            st = ironstats.Stats(log, os.path.join(d, "s.json"), os.path.join(d, "t.json"), event_paths=[ev])
            srv = ironstats.OverlayServer(st, port=0)
            url = srv.start()
            try:
                get = lambda p: json.loads(urllib.request.urlopen(url.rstrip("/") + p, timeout=5).read())
                a = get("/api/achievements")
                self.assertTrue(any(x["id"] == "badge1" and x["unlocked"] for x in a["items"]))
                rp = get("/api/replay?id=emerald-kaizo%234")
                self.assertEqual(rp["source"], "events")
                self.assertEqual(get("/api/replay")["id"], "emerald-kaizo#4")
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(url.rstrip("/") + "/api/replay?id=nope%231", timeout=5)
                cm.exception.close()
                self.assertIn("newAchievements", get("/api/current"))
            finally:
                srv.stop()


if __name__ == "__main__":
    unittest.main()
