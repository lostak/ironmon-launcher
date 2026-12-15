"""What ends my runs (compute.death_insights): who and what ends runs per game, the latest 10 attempts against the 10
before, the latest 20 as a strip, and tips that only restate the log. All attempts here are made up."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from ironstats import compute, logdata  # noqa: E402
from test_ironstats import rec  # noqa: E402


def died(n, trainer=None, mon=None, badges=0, level=None, cause="", location=None, group=None, profile="emerald-kaizo",
         milestones=()):
    r = rec(profile, n, "Died", 1 + n % 20, badges=badges, level=level, cause=cause, killerTrainer=trainer,
            killerMon=mon, location=location, milestones=milestones)
    r["started"] = 1765000000 + n * 3600   # in attempt order, whatever the day
    r["ended"] = r["lastSeen"] = r["started"] + 1800
    if group:
        r["killerGroup"] = group
    return logdata.view(r)


def other(n, status, badges=0):
    r = rec("emerald-kaizo", n, status, 1, badges=badges)
    r["started"] = 1765000000 + n * 3600
    r["ended"] = r["lastSeen"] = r["started"] + 1800
    return logdata.view(r)


def wild(n, mon="Zubat (Lv 14)", **kw):
    return died(n, "Wild Pokemon", mon, cause="Wild Pokemon", **kw)


def brawly(n, mon="Makuhita (Lv 19)", level=15, **kw):
    return died(n, "Leader Brawly", mon, badges=1, level=level, location="Dewford Gym", group="Gym",
                milestones=["Leader Roxanne"], **kw)


def filler(n):
    """A death that repeats nothing: its own trainer, Pokemon and place, one badge, an even fight, a cause picked."""
    return died(n, f"Hiker {n}", f"Mon{n} (Lv 20)", badges=1, level=20, location=f"Route {100 + n}", cause=f"Cause {n}")


class Shape(unittest.TestCase):
    def test_none_for_several_games_or_nothing_over(self):
        self.assertIsNone(compute.death_insights([died(1, "A"), died(2, "B", profile="leafgreen-kaizo")]))
        self.assertIsNone(compute.death_insights([other(1, "Running")]))
        self.assertIsNone(compute.death_insights([]))

    def test_no_deaths_yet(self):
        d = compute.death_insights([other(1, "Reset"), other(2, "Won", 8)])
        self.assertEqual((d["deaths"], d["over"], d["trainers"], d["pokemon"], d["tips"]), (0, 2, [], [], []))
        self.assertEqual([x["status"] for x in d["timeline"]], ["Reset", "Won"])

    def test_mon_level(self):
        self.assertEqual([compute.mon_level(x) for x in ("Makuhita (Lv 24)", "Zubat (Lv. 7)", "Zubat", None, 3)],
                         [24, 7, None, None, None])

    def test_in_the_summary_per_game_and_mode(self):
        rows = [brawly(1), wild(2), died(3, "Bug Catcher Rick", profile="leafgreen-kaizo")]
        d = compute.dashboard(rows)
        self.assertIsNone(d["overall"]["insights"])                    # two games: one at a time
        by = {p["profile"]: p["insights"] for p in d["byProfile"]}
        self.assertEqual(by["emerald-kaizo"]["deaths"], 2)
        self.assertEqual(by["leafgreen-kaizo"]["trainers"][0]["name"], "Bug Catcher Rick")
        self.assertEqual(compute.dashboard(rows, profile="emerald-kaizo")["overall"]["insights"]["deaths"], 2)


class Killers(unittest.TestCase):
    def test_trainers_and_pokemon_counted_like_the_log(self):
        rows = [brawly(1), brawly(2, mon="Machop (Lv 17)"), died(3, "LEADER BRAWLY", "Makuhita (Lv 20)", level=18),
                wild(4), wild(5, mon="zubat (Lv 15)"), died(6, "Youngster Calvin", "Poochyena (Lv 7)")]
        d = compute.death_insights(rows)
        t = {x["name"]: x for x in d["trainers"]}
        self.assertEqual(set(t), {"Leader Brawly", "Youngster Calvin"})              # wild isn't a trainer
        b = t["Leader Brawly"]
        self.assertEqual((b["count"], b["kind"], b["group"], round(b["share"], 2)), (3, "boss", "Gym", 0.5))
        self.assertEqual(t["Youngster Calvin"]["kind"], "trainer")
        m = {x["name"].lower(): x for x in d["pokemon"]}          # "Zubat" and "zubat": one, as spelled last
        self.assertEqual((m["makuhita"]["count"], m["zubat"]["count"], m["zubat"]["kind"]), (2, 2, "wild"))
        self.assertEqual((m["makuhita"]["lead"], m["makuhita"]["foe"]), (16.5, 19.5))   # Lv 15 vs 19, 18 vs 20

    def test_a_leader_by_name_is_a_big_fight_without_the_trackers_group(self):
        d = compute.death_insights([died(1, "Leader Roxanne", "Nosepass (Lv 15)"), died(2, "Rival May", "Treecko")])
        self.assertEqual({x["name"]: (x["kind"], x["group"]) for x in d["trainers"]},
                         {"Leader Roxanne": ("boss", "Gym"), "Rival May": ("boss", "Rival")})

    def test_recent_is_the_latest_10_over_and_earlier_the_10_before(self):
        rows = [brawly(n) for n in range(1, 6)] + [other(n, "Reset") for n in range(6, 16)] + [brawly(16), wild(17)]
        d = compute.death_insights(rows)
        self.assertEqual(d["window"], {"recent": 10, "earlier": 7})
        b = d["trainers"][0]
        self.assertEqual((b["count"], b["recent"], b["earlier"]), (6, 1, 5))   # 5 before the window, 1 in it

    def test_top_six(self):
        rows = [died(n, f"Trainer {n}", f"Mon{n}") for n in range(1, 10)]
        d = compute.death_insights(rows)
        self.assertEqual((len(d["trainers"]), len(d["pokemon"])), (compute.INSIGHT_TOP, compute.INSIGHT_TOP))


class Situations(unittest.TestCase):
    def test_kinds_early_and_out_levelled(self):
        rows = [brawly(1), wild(2, level=10), died(3, "Youngster Calvin", "Poochyena (Lv 9)", level=3),
                died(4, None, None), other(5, "Won", 8)]
        s = {x["id"]: x for x in compute.death_insights(rows)["situations"]}
        self.assertEqual([x[0] for x in compute.SITUATIONS], ["boss", "trainer", "wild", "early", "outlevelled"])
        self.assertEqual({k: (s[k]["count"], s[k]["of"]) for k in s},
                         {"boss": (1, 4), "trainer": (1, 4), "wild": (1, 4), "early": (3, 4),
                          "outlevelled": (1, 3)})       # Calvin's 6 levels over; Brawly's 4 and the wild 4 aren't
        self.assertEqual((s["early"]["recent"], s["early"]["recentOf"], s["early"]["earlierOf"]), (3, 4, 0))

    def test_causes_picked_by_hand(self):
        rows = [wild(1), died(2, "A", cause="Crit"), died(3, "B", cause="crit "), died(4, "C"), died(5, "D", cause="Crit")]
        d = compute.death_insights(rows)
        self.assertEqual((d["causes"], d["untagged"]), ([{"name": "Crit", "count": 3}], 1))   # Wild Pokemon left out


class Timeline(unittest.TestCase):
    def test_latest_20_oldest_first(self):
        rows = [filler(n) for n in range(1, 24)] + [wild(24), other(25, "Won", 8), brawly(26), other(27, "Running")]
        tl = compute.death_insights(rows)["timeline"]
        self.assertEqual(len(tl), compute.INSIGHT_TIMELINE)
        self.assertEqual([x["n"] for x in tl[-3:]], [24, 25, 26])                  # the run going isn't over
        self.assertEqual({k: tl[-3][k] for k in ("kind", "killer", "mon")}, {"kind": "wild", "killer": "Wild Zubat", "mon": "Zubat"})
        self.assertEqual((tl[-2]["status"], tl[-2]["kind"], tl[-2]["killer"]), ("Won", None, None))
        self.assertEqual((tl[-1]["killer"], tl[-1]["badges"], tl[-1]["kind"]), ("Leader Brawly", 1, "boss"))


class Tips(unittest.TestCase):
    def tips(self, rows):
        return {t["id"]: t for t in compute.death_insights(rows)["tips"]}

    def test_a_trainer_ending_recent_runs_with_record_and_levels(self):
        rows = [filler(n) for n in range(1, 7)] + [brawly(7), filler(8), brawly(9), brawly(10), brawly(11, level=14)]
        rows[0]["milestones"] = [{"name": "Leader Brawly", "group": "Gym", "t": 1}]   # beat him once
        t = self.tips(rows)
        self.assertEqual(t["trainer"]["text"], "4 of your last 10 runs ended at Leader Brawly. Your record against "
                         "them: 1–4. At those deaths your lead averaged Lv 14.8 and theirs Lv 19: consider arriving "
                         "a few levels higher.")
        self.assertEqual((t["trainer"]["tone"], t["trainer"]["ended"]), ("warn", "Leader Brawly"))
        self.assertNotIn("pokemon", t)          # Makuhita ended the same runs: not told twice
        self.assertNotIn("place", t)            # nor Dewford Gym

    def test_no_level_nudge_without_a_gap_but_the_finisher(self):
        rows = [brawly(n, level=18) for n in range(1, 4)]
        self.assertEqual(self.tips(rows)["trainer"]["text"],
                         "3 of your last 3 runs ended at Leader Brawly. Your record against them: 0–3. Makuhita "
                         "landed the final hit in 3 of them.")

    def test_nothing_under_three(self):
        rows = [brawly(1), brawly(2), wild(3), wild(4), filler(5)]
        self.assertEqual({k for k in self.tips(rows)}, set())

    def test_a_pokemon_from_several_places(self):
        rows = [wild(1, location="Granite Cave"), wild(2, location="Granite Cave"),
                died(3, "Hiker Mike", "Zubat (Lv 20)", level=19, location="Route 111"), filler(4)]
        self.assertEqual(self.tips(rows)["pokemon"]["text"],
                         "Zubat ended 3 of your last 4 runs (2 wild, from 1 trainer). 2 of them at Granite Cave.")

    def test_early_deaths_and_where(self):
        rows = [died(n, "Youngster Calvin" if n % 2 else "Lass Tiana", "Poochyena", location="Route 102")
                for n in range(1, 5)] + [brawly(5)]
        t = self.tips(rows)
        self.assertEqual(t["early"]["text"], "4 of your last 5 runs ended before the first badge. 4 of them at Route 102.")
        self.assertNotIn("place", t)

    def test_something_that_stopped_ending_runs(self):
        rows = ([filler(n) for n in range(1, 6)] + [brawly(n) for n in range(6, 11)] + [filler(n) for n in range(11, 16)]
                + [wild(n) for n in range(16, 26)])
        t = self.tips(rows)
        self.assertEqual(t["better"]["text"], "Leader Brawly ended 5 of the 10 runs before your last 10; since then, none.")
        self.assertEqual(t["better"]["tone"], "good")

    def test_out_levelled(self):
        rows = [died(n, f"Trainer {n}", "Geodude (Lv 20)", level=12, location=f"Route {n}") for n in range(1, 6)]
        self.assertEqual(self.tips(rows)["outlevelled"]["text"],
                         "In 5 of the 5 deaths with both levels logged, the Pokemon that ended the run was 5 or more "
                         "levels above your lead.")

    def test_a_place(self):
        rows = [died(n, f"Trainer {n}", f"Mon{n}", badges=2, location="Mt. Chimney") for n in range(1, 4)] + [filler(4)]
        t = self.tips(rows)["place"]
        self.assertEqual((t["text"], t["place"], t["ended"]), ("3 of your last 4 runs ended at Mt. Chimney.", "Mt. Chimney", None))

    def test_untagged_then_a_cause_that_stands_out(self):
        rows = [died(n, f"T{n}", badges=1) for n in range(1, 6)]
        self.assertEqual(self.tips(rows)["untagged"]["text"], "5 of your 5 deaths have no cause picked. Pick one with "
                         "Edit in the Attempt log to see what went wrong, not just who.")
        rows = [died(n, f"T{n}", badges=1, cause="Crit" if n < 4 else "Misplay") for n in range(1, 6)]
        t = self.tips(rows)
        self.assertNotIn("untagged", t)
        self.assertEqual((t["cause"]["text"], t["cause"]["ended"]),
                         ("You picked Crit for 3 of the 5 deaths you gave a cause.", "Crit"))

    def test_at_most_four(self):
        rows = ([filler(n) for n in range(1, 6)] + [brawly(n) for n in range(6, 11)] + [filler(n) for n in range(11, 16)]
                + [died(n, "Hiker Mike", "Geodude (Lv 25)", level=12, location="Route 111") for n in range(16, 20)]
                + [wild(n, mon="Zubat (Lv 22)", level=12, location="Granite Cave") for n in range(20, 26)])
        tips = compute.death_insights(rows)["tips"]
        self.assertEqual(len(tips), compute.TIPS_SHOWN)
        self.assertEqual([t["id"] for t in tips], ["trainer", "pokemon", "early", "better"])


if __name__ == "__main__":
    unittest.main()
