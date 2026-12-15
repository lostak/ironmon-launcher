"""The stream overlay's Personal bests card (?show=pb, 2026-12-15): compute.pb_card, has_tag, pick_run and the
/api/pbcard route. Which game and mode it follows, the tag filter, the records it shows, and which of them the run going
now just set ("New PB!")."""
import json, os, sys, tempfile, unittest, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import ironstats  # noqa: E402
from ironstats import compute, logdata  # noqa: E402
from test_ironstats import rec, ts  # noqa: E402

NOW = ts(10, 20)


def run(n, status, day, splits=None, tags=None, profile="emerald-kaizo", **kw):
    """An attempt with badge splits {badge: in-game seconds} and tags; badges default to its number of splits."""
    r = rec(profile, n, status, day, badges=kw.pop("badges", len(splits or {})), **kw)
    if splits:
        r["splits"] = {str(k): {"pt": v, "t": ts(day, 13) + k} for k, v in splits.items()}
    if tags is not None:
        r["tags"] = tags
    if status == "Running":
        r["lastSeen"] = NOW
    return logdata.view(r)


def card(rows, run_=None, **kw):
    return compute.pb_card(rows, run_, now=kw.pop("now", NOW), **kw)


class Empty(unittest.TestCase):
    def test_no_attempts(self):
        c = card([])
        self.assertEqual(c["attempts"], 0)
        for k in ("furthest", "longest", "fastestWin", "run", "gameName"):
            self.assertIsNone(c[k], k)
        self.assertEqual((c["splits"], c["newPbs"], c["dayStreak"], c["sinceBest"]), ([], [], 0, 0))

    def test_a_tag_no_attempt_has(self):
        rows = [run(1, "Died", 1, {1: 900}, level=12)]
        c = card(rows, tag="race")
        self.assertEqual((c["attempts"], c["tag"], c["furthest"]), (0, "race", None))
        self.assertEqual((c["gameName"], c["rulesetName"]), ("Emerald", "Kaizo"))    # still says which game

    def test_attempts_that_got_nowhere(self):
        c = card([run(1, "Reset", 1), run(2, "Died", 2, level=None)])
        self.assertEqual(c["attempts"], 2)
        self.assertIsNone(c["furthest"])
        self.assertEqual(c["splits"], [])


class WhichGame(unittest.TestCase):
    def rows(self):
        return [run(1, "Died", 1, {1: 900}, level=14, playtime=2000),
                run(2, "Died", 2, {1: 800, 2: 2000}, level=20, playtime=3000),
                run(1, "Died", 3, {1: 500}, profile="emerald-standard", level=11, playtime=900),
                run(3, "Died", 4, {1: 700}, profile="emerald-kaizo@4K2Q", level=13, playtime=1000),
                run(1, "Died", 5, profile="crystal-kaizo", level=30, badges=3, playtime=8000)]

    def test_follows_the_run(self):
        rows = self.rows()
        c = card(rows, rows[0])
        self.assertEqual((c["game"], c["ruleset"], c["attempts"]), ("emerald", "kaizo", 3))   # with the parallel run
        self.assertEqual(c["splits"][0]["text"], "0:11:40")                                   # #3 on run 4K2Q
        self.assertEqual(c["splits"][0]["n"], 3)
        self.assertEqual(card(rows, rows[2])["ruleset"], "standard")

    def test_no_run_the_latest_played(self):
        self.assertEqual(card(self.rows())["game"], "crystal")

    def test_pinned(self):
        rows = self.rows()
        self.assertEqual(card(rows, rows[4], game="emerald", ruleset="standard")["attempts"], 1)
        self.assertEqual(card(rows, rows[4], game="emerald", ruleset="kaizo")["attempts"], 3)
        self.assertEqual(card(rows, rows[0], game="emerald")["ruleset"], "kaizo")   # the game's latest played mode
        self.assertEqual(card(rows, None, game="yellow")["attempts"], 0)

    def test_custom_setups_apart(self):
        a = rec("emerald-custom", 1, "Died", 1, badges=2, level=20)
        a["setup"] = {"id": "S1", "label": "Random starters"}
        b = rec("emerald-custom", 2, "Died", 2, badges=4, level=30)
        b["setup"] = {"id": "S2", "label": "Wild only"}
        rows = [logdata.view(a), logdata.view(b)]
        c = card(rows, rows[0])
        self.assertEqual((c["ruleset"], c["attempts"], c["setup"]["label"]), ("custom:S1", 1, "Random starters"))
        self.assertEqual(c["rulesetName"], "Custom · Random starters")
        self.assertEqual(card(rows, None, game="emerald", ruleset="custom:S2")["furthest"]["n"], 2)

    def test_pick_run_matches_current(self):
        rows = self.rows() + [run(4, "Running", 6, level=9)]
        got, profile = compute.pick_run(rows, {"last": {"game": "emerald", "ruleset": "kaizo"}})
        self.assertEqual((got["n"], profile), (4, "emerald-kaizo"))
        self.assertEqual(compute.current(rows, {"last": {"game": "emerald", "ruleset": "kaizo"}}, now=NOW)["attempt"], 4)
        self.assertEqual(compute.pick_run(rows, None, {"profile": "crystal-kaizo"})[0]["game"], "crystal")
        self.assertEqual(compute.pick_run([], {"last": {"game": "emerald", "ruleset": "kaizo"}}), (None, "emerald-kaizo"))


class Tags(unittest.TestCase):
    def test_has_tag(self):
        r = {"tags": ["Race", "Séed of the week", "race practice"]}
        for yes in ("race", "RACE", "#race", " race ", "seed  of the week", "SEED OF THE WEEK"):
            self.assertTrue(compute.has_tag(r, yes), yes)
        for no in ("rac", "race p", "", None, "practice"):
            self.assertFalse(compute.has_tag(r, no), no)
        for bad in ({"tags": "race"}, {"tags": None}, {"tags": [3, None]}, {}):
            self.assertFalse(compute.has_tag(bad, "race"), bad)

    def test_only_tagged_attempts_and_the_latest_spelling(self):
        rows = [run(1, "Died", 1, {1: 600, 2: 1500}, tags=["practice"], level=25),
                run(2, "Died", 2, {1: 900}, tags=["race"], level=12, playtime=1500),
                run(3, "Died", 3, {1: 800, 2: 2100}, tags=["Race", "on stream"], level=19, playtime=2600),
                run(4, "Died", 4, {1: 700}, level=13)]
        c = card(rows, rows[3], tag="#RACE")
        self.assertEqual((c["attempts"], c["tag"], c["deaths"]), (2, "Race", 2))
        self.assertEqual(c["furthest"]["n"], 3)                       # not #1, the practice run
        self.assertEqual([(s["badge"], s["text"], s["n"]) for s in c["splits"]], [(1, "0:13:20", 3), (2, "0:35:00", 3)])
        self.assertEqual((c["longest"]["text"], c["longest"]["n"]), ("0:43:20", 3))
        self.assertEqual(card(rows, rows[3])["splits"][0]["n"], 1)    # every attempt: the practice run's 0:10:00


class Records(unittest.TestCase):
    def test_what_it_shows(self):
        rows = [run(1, "Died", 1, {1: 900}, level=14, playtime=2000, furthest="Leader Roxanne"),
                run(2, "Won", 2, {k: 700 * k for k in range(1, 9)}, level=60, playtime=20000, furthest="Champion Wallace"),
                run(3, "Won", 3, {k: 650 * k for k in range(1, 8)}, badges=8, level=58, playtime=18000),
                run(4, "Died", 4, {1: 600}, level=11, playtime=25000),
                run(5, "Reset", 5)]
        c = card(rows, rows[-1])
        self.assertEqual((c["attempts"], c["wins"], c["deaths"]), (5, 2, 2))
        self.assertEqual((c["furthest"]["text"], c["furthest"]["n"], c["furthest"]["status"]), ("Won", 2, "Won"))
        self.assertEqual((c["longest"]["text"], c["longest"]["n"]), ("6:56:40", 4))
        self.assertEqual((c["fastestWin"]["text"], c["fastestWin"]["n"]), ("5:00:00", 3))
        self.assertEqual([s["badge"] for s in c["splits"]], list(range(1, 9)))
        self.assertEqual(c["splits"][0]["n"], 4)
        self.assertEqual(c["splits"][7]["n"], 2)                      # #3 has no time for badge 8 (a jump)
        self.assertEqual(c["sinceBest"], 3)
        self.assertIsNone(c["run"])                                   # nothing going, nothing just over
        self.assertFalse(any(x["new"] for x in [c["furthest"], c["longest"], c["fastestWin"]] + c["splits"]))

    def test_sixteen_badges_in_order(self):
        rows = [run(1, "Won", 1, {k: 1000 * k for k in range(16, 0, -1)}, profile="crystal-kaizo", level=80, playtime=20000)]
        c = card(rows, rows[0])
        self.assertEqual([s["badge"] for s in c["splits"]], list(range(1, 17)))
        self.assertEqual(c["splits"][15]["text"], "4:26:40")

    def test_day_streak(self):
        rows = [run(1, "Died", 7, level=9), run(2, "Died", 8, level=9), run(3, "Died", 9, level=9),
                run(4, "Died", 10, level=10)]
        self.assertEqual(card(rows, rows[-1])["dayStreak"], 4)
        self.assertEqual(card(rows, rows[-1], now=ts(14))["dayStreak"], 0)   # days ago: broken


class NewPb(unittest.TestCase):
    def rows(self, going=None, **kw):
        rows = [run(1, "Died", 1, {1: 900, 2: 2200}, level=20, playtime=3000, furthest="Leader Brawly", tags=["race"]),
                run(2, "Died", 2, {1: 800}, level=14, playtime=1500, furthest="Leader Roxanne")]
        if going:
            rows.append(run(3, kw.pop("status", "Running"), 10, going, tags=kw.pop("tags", ["race"]), **kw))
        return rows

    def test_the_run_going_now_sets_records(self):
        rows = self.rows({1: 700, 2: 1800, 3: 2600}, level=26, playtime=2700, furthest="Leader Wattson")
        c = card(rows, rows[-1])
        self.assertEqual(c["run"], {"id": "emerald-kaizo#3", "n": 3, "status": "Running"})
        self.assertEqual([x["id"] for x in c["newPbs"]], ["furthest", "split2"])   # most badges, level, trainers: in furthest
        f = c["newPbs"][0]
        self.assertEqual((f["label"], f["previousAttempt"]), ("Furthest run", 1))
        self.assertEqual(f["previousText"], "2 badges · Leader Brawly · Lv 20")
        self.assertTrue(c["furthest"]["new"])
        self.assertEqual([s["new"] for s in c["splits"]], [True, True, False])     # badge 3: nothing to beat yet
        self.assertFalse(c["longest"]["new"])                                      # 2700 < 3000

    def test_a_first_attempt_sets_none(self):
        rows = [run(1, "Running", 10, {1: 700}, level=12, playtime=800)]
        c = card(rows, rows[0])
        self.assertEqual((c["newPbs"], c["furthest"]["new"], c["splits"][0]["new"]), ([], False, False))
        self.assertEqual(c["furthest"]["n"], 1)

    def test_only_a_split(self):
        rows = self.rows({1: 600}, level=9, playtime=700)
        c = card(rows, rows[-1])
        self.assertEqual([x["id"] for x in c["newPbs"]], ["split1"])
        self.assertEqual(c["newPbs"][0]["previousText"], "0:13:20")
        self.assertFalse(c["furthest"]["new"])

    def test_just_over_and_long_over(self):
        rows = self.rows({1: 700, 2: 1800, 3: 2600}, status="Died", level=26, playtime=2700)
        ended = rows[-1]["ended"]
        c = card(rows, rows[-1], now=ended + 60)
        self.assertEqual((c["run"]["status"], c["newPbs"][0]["id"]), ("Died", "furthest"))
        c = card(rows, rows[-1], now=ended + compute.PB_RECENT + 1)
        self.assertEqual((c["run"], c["newPbs"], c["furthest"]["new"]), (None, [], False))

    def test_a_tag_card_compares_tagged_attempts(self):
        rows = self.rows({1: 850}, level=9, playtime=700)            # 850 beats race #1's 900, not #2's 800
        self.assertEqual([x["id"] for x in card(rows, rows[-1], tag="race")["newPbs"]], ["split1"])
        self.assertEqual(card(rows, rows[-1])["newPbs"], [])
        untagged = self.rows({1: 600}, tags=[], level=9, playtime=700)
        c = card(untagged, untagged[-1], tag="race")
        self.assertEqual((c["attempts"], c["run"], c["newPbs"]), (1, None, []))   # the run going now isn't a race

    def test_the_order(self):
        xs = [{"id": i} for i in ("level", "split3", "playtime", "fastestWin", "furthest", "odd")]
        self.assertEqual([x["id"] for x in sorted(xs, key=compute._new_rank)],
                         ["furthest", "fastestWin", "split3", "playtime", "level", "odd"])


class Route(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        rows = {}
        for n, (status, day, splits, tags) in enumerate([("Died", 1, {1: 900, 2: 2200}, ["race"]),
                                                          ("Died", 2, {1: 800}, []),
                                                          ("Running", 10, {1: 700}, ["Race"])], 1):
            r = rec("emerald-kaizo", n, status, day, badges=len(splits), level=10 + 5 * len(splits), playtime=500 * n)
            r["splits"] = {str(k): {"pt": v, "t": ts(day) + v} for k, v in splits.items()}
            r["tags"] = tags
            rows[r["id"]] = r
        self.log = os.path.join(self.tmp.name, "attempts.json")
        with open(self.log, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "attempts": rows, "offsets": {}}, f)
        self.state = os.path.join(self.tmp.name, "state.json")
        with open(self.state, "w", encoding="utf-8") as f:
            json.dump({"last": {"game": "emerald", "ruleset": "kaizo"}}, f)
        self.srv = ironstats.OverlayServer(ironstats.Stats(self.log, self.state, os.path.join(self.tmp.name, "t.json")),
                                           port=0)
        self.url = self.srv.start()

    def tearDown(self):
        self.srv.stop()
        self.tmp.cleanup()

    def get(self, path):
        with urllib.request.urlopen(self.url + path, timeout=5) as r:
            return json.load(r)

    def status(self, path):
        try:
            urllib.request.urlopen(self.url + path, timeout=5).close()
            return 200
        except urllib.error.HTTPError as e:
            e.close()
            return e.code

    def test_the_card(self):
        c = self.get("api/pbcard")
        self.assertEqual((c["gameName"], c["attempts"], c["run"]["n"]), ("Emerald", 3, 3))
        self.assertEqual(c["splits"][0]["n"], 3)
        self.assertEqual(self.get("api/pbcard?tag=race")["attempts"], 2)
        self.assertEqual(self.get("api/pbcard?tag=%23RACE&game=emerald&ruleset=kaizo")["tag"], "Race")
        self.assertEqual(self.get("api/pbcard?tag=nope")["attempts"], 0)
        self.assertEqual(self.get("api/pbcard?game=crystal")["attempts"], 0)

    def test_live_values_count(self):
        req = urllib.request.Request(self.url + "api/live", method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"profile": "emerald-kaizo", "n": 3, "badges": 3, "level": 40}).encode())
        urllib.request.urlopen(req, timeout=5).close()
        c = self.get("api/pbcard")
        self.assertEqual(c["newPbs"][0]["id"], "furthest")
        self.assertTrue(c["furthest"]["new"])

    def test_bad_values(self):
        self.assertEqual(self.status("api/pbcard?tag=" + "x" * 61), 400)
        self.assertEqual(self.status("api/pbcard?game=emerald&ruleset=" + "k" * 61), 400)
        self.assertEqual(self.status("api/pbcard?ruleset=kaizo"), 400)            # a ruleset needs its game
        self.assertEqual(self.status("api/pbcard?tag=ra%07ce"), 400)
        self.assertEqual(self.status("api/pbcard?tag=" + "x" * 60), 200)

    def test_the_page_asks_for_it(self):
        with urllib.request.urlopen(self.url + "?show=pb", timeout=5) as r:
            page = r.read().decode()
        self.assertIn('fetch("/api/pbcard"', page)


if __name__ == "__main__":
    unittest.main()
