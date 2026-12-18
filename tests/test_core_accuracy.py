"""Round 2 accuracy and regression checks (2026-12-18): today's goal against records as the attempt log really saves
them, the play timer's edges, days and months in local time (a 25-hour day included), and the stats module's
notes, clock, records, pace and stream breaks worked out by hand.

Every attempt here is made up. Times are fixed; nothing depends on the real clock except where a test builds its own
"now" from time.mktime (local time, which is what the launcher uses).
"""
import json
import os
import random
import sys
import time
import unittest
import urllib.request

import sandbox

box = sandbox.get()
A, core = box.attempts, box.core
from app import session  # noqa: E402

sys.path.insert(0, os.path.join(box.root, "modules", "stats"))
from ironstats import compute  # noqa: E402


def local(y, mo, d, h=12, mi=0, s=0):
    return time.mktime((y, mo, d, h, mi, s, 0, 0, -1))


def clean():
    box.reset_log()
    if os.path.exists(session.STORE):
        os.remove(session.STORE)
    session._last_tick[0] = None


def events_to_views(events):
    """Tracker events -> the attempt log -> the rows the server hands to session.status (attempts.safe_views)."""
    os.makedirs(os.path.dirname(core.TRACKER_EVENTS), exist_ok=True)
    with open(core.TRACKER_EVENTS, "w", encoding="utf-8") as f:
        f.write("".join(json.dumps(e) + "\n" for e in events))
    return A.safe_views(A.ingest())


def ev(n, t, typ="status", **kw):
    return {"profile": "emerald-kaizo", "attempt": n, "t": t, "type": typ, **kw}


def beat(n, t, trainer, group="Gym"):
    return ev(n, t, "battle_end", outcome="won", battle={"trainer": trainer, "group": group})


class GoalsFromTheRealLog(unittest.TestCase):
    """A "Beat Roxanne" goal is ticked off from the log's milestones, which the log saves as {"name", "group", "t"}.
    goal_done read them as plain strings, so the Today strip (/api/session) and today's Day recap failed with an
    AttributeError as soon as a run that day had beaten any big fight."""

    def setUp(self):
        clean()
        self.addCleanup(clean)
        self.now = local(2026, 12, 12, 21)   # a fixed evening, so no run lands on another day

    def test_beat_goal_reads_milestones_as_the_log_saves_them(self):
        t = int(self.now) - 600
        rows = events_to_views([ev(1, t, badges=0, lead={"species": "Mudkip", "level": 5}),
                                beat(1, t + 60, "RIVAL MAY", group="Rival")])
        self.assertEqual(rows[0]["milestones"][0]["name"], "Rival May")   # the shape the log keeps
        session.set_goal({"kind": "beat", "target": "roxanne"}, self.now)
        st = session.status(rows, self.now)
        self.assertFalse(st["goal"]["met"])
        rows = events_to_views([ev(1, t, badges=0, lead={"species": "Mudkip", "level": 5}),
                                beat(1, t + 60, "RIVAL MAY", group="Rival"),
                                beat(1, t + 120, "LEADER ROXANNE"), ev(1, t + 121, badges=1)])
        self.assertTrue(session.status(rows, self.now)["goal"]["met"])

    def test_beat_goal_matches_any_case_and_part_of_the_name(self):
        t = int(self.now) - 600
        rows = events_to_views([ev(1, t, badges=0), beat(1, t + 60, "LEADER WATTSON")])
        session.set_goal({"kind": "beat", "target": "WATT"}, self.now)
        self.assertTrue(session.status(rows, self.now)["goal"]["met"])

    def test_a_beat_goal_from_yesterdays_win_is_not_met_today(self):
        y = int(self.now) - 2 * 86400
        rows = events_to_views([ev(1, y, badges=0), beat(1, y + 60, "LEADER ROXANNE")])
        session.set_goal({"kind": "beat", "target": "roxanne"}, self.now)
        self.assertFalse(session.status(rows, self.now)["goal"]["met"])

    def test_todays_day_recap_shows_the_goal(self):
        t = int(self.now) - 600
        rows = events_to_views([ev(1, t, badges=0), beat(1, t + 60, "LEADER ROXANNE"), ev(1, t + 61, badges=1)])
        session.set_goal({"kind": "beat", "target": "Roxanne"}, self.now)
        o = session.day_recap(rows, None, self.now)
        self.assertEqual(o["goal"], {"text": "Beat Roxanne", "met": True})
        self.assertTrue(o["text"].endswith("Goal: Beat Roxanne ✓"), o["text"])

    def test_the_today_strip_endpoint_answers_with_a_beat_goal_set(self):
        port = box.start_server()
        now = time.time()   # the server goes by the real clock: keep the run inside today
        t = max(int(now) - 600, int(session._day_start(session.today(now))))
        events_to_views([ev(1, t, badges=0), beat(1, t + 60, "LEADER ROXANNE"), ev(1, t + 61, badges=1)])
        session.set_goal({"kind": "beat", "target": "roxanne"}, now)
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/session", timeout=10) as resp:
            self.assertEqual(resp.status, 200)
            st = json.loads(resp.read())
        self.assertTrue(st["goal"]["met"])
        self.assertEqual(st["attemptsToday"], 1)


class GoalRules(unittest.TestCase):
    def setUp(self):
        clean()
        self.addCleanup(clean)

    def test_number_goals_take_their_whole_range_and_nothing_past_it(self):
        for kind, lo, hi in (("badges", 1, 16), ("attempts", 1, 500), ("minutes", 5, 1440)):
            self.assertEqual(session.clean_goal({"kind": kind, "target": lo}), {"kind": kind, "target": lo})
            self.assertEqual(session.clean_goal({"kind": kind, "target": str(hi)}), {"kind": kind, "target": hi})
            for bad in (lo - 1, hi + 1):
                with self.assertRaises(ValueError, msg=(kind, bad)):
                    session.clean_goal({"kind": kind, "target": bad})

    def test_text_goals_are_squeezed_and_cut_to_80(self):
        g = session.clean_goal({"kind": "text", "target": "  catch   a\n Ralts  "})
        self.assertEqual(g["target"], "catch a Ralts")
        self.assertEqual(len(session.clean_goal({"kind": "text", "target": "x" * 200})["target"]), 80)
        self.assertEqual(session.set_goal({"kind": "badges", "target": "3"}, local(2026, 12, 4))["text"], "Reach 3 badges")

    def test_counting_goals_count_only_todays_attempts(self):
        now = local(2026, 12, 4, 21)
        rows = [{"started": local(2026, 12, 3, 23, 59, 59), "badges": 4},            # last night: doesn't count
                {"started": local(2026, 12, 4, 0, 0, 0), "badges": 2},
                {"started": local(2026, 12, 4, 20), "badges": 3}]
        d = {"days": {}}
        self.assertTrue(session.goal_done({"date": "2026-12-04", "kind": "badges", "target": 3}, rows, d, now))
        self.assertFalse(session.goal_done({"date": "2026-12-04", "kind": "badges", "target": 4}, rows, d, now))
        self.assertTrue(session.goal_done({"date": "2026-12-04", "kind": "attempts", "target": 2}, rows, d, now))
        self.assertFalse(session.goal_done({"date": "2026-12-04", "kind": "attempts", "target": 3}, rows, d, now))
        # minutes: exactly the target counts
        d = {"days": {"2026-12-04": 30 * 60}}
        self.assertTrue(session.goal_done({"date": "2026-12-04", "kind": "minutes", "target": 30}, [], d, now))
        self.assertFalse(session.goal_done({"date": "2026-12-04", "kind": "minutes", "target": 31}, [], d, now))
        # yesterday's goal is never done today
        self.assertFalse(session.goal_done({"date": "2026-12-03", "kind": "attempts", "target": 1}, rows, d, now))

    def test_the_suggested_goal_is_the_next_badge(self):
        self.assertEqual(session.suggest([]), {"kind": "badges", "target": 1})
        self.assertEqual(session.suggest([{"badges": 3}, {"badges": None}, {"badges": 1}]), {"kind": "badges", "target": 4})
        self.assertEqual(session.suggest([{"badges": 8}]), {"kind": "attempts", "target": 3})


class PlayTimer(unittest.TestCase):
    def setUp(self):
        clean()
        self.addCleanup(clean)

    def test_a_step_of_exactly_a_minute_counts_and_longer_does_not(self):
        t = local(2026, 12, 4, 20)
        session.tick(True, t)
        session.tick(True, t + session.MAX_STEP)           # 60 s: counts
        session.tick(True, t + 2 * session.MAX_STEP + 0.5)  # 60.5 s: a hang, not play
        session.tick(True, t + 2 * session.MAX_STEP + 0.5)  # the same moment again: nothing
        session.tick(True, t + 2 * session.MAX_STEP + 10.5)
        self.assertEqual(session.load()["days"]["2026-12-04"], 70)

    def test_play_over_midnight_goes_to_the_day_it_was_counted_on(self):
        t = local(2026, 12, 4, 23, 59, 50)
        for i in range(5):
            session.tick(True, t + i * 5)   # 23:59:50 .. 00:00:10
        days = session.load()["days"]
        self.assertEqual((days.get("2026-12-04"), days.get("2026-12-05")), (5, 15))
        self.assertEqual(session.load()["session"]["seconds"], 20)   # one session across midnight

    def test_only_the_newest_400_days_are_kept(self):
        d = {"days": {f"2025-{m:02d}-{x:02d}": 1 for m in range(1, 13) for x in range(1, 29)} | {"2026-12-04": 5},
             "session": None, "goal": None}
        self.assertEqual(len(d["days"]), 12 * 28 + 1)   # 337: under the limit, nothing goes
        session._save(d)
        self.assertEqual(len(session.load()["days"]), 337)
        d["days"].update({f"2024-{m:02d}-{x:02d}": 1 for m in range(1, 13) for x in range(1, 29)})
        session._save(d)
        kept = session.load()["days"]
        self.assertEqual(len(kept), session.KEEP_DAYS)
        self.assertEqual(min(kept), "2024-10-22")   # 400 newest: 63 of 2024 (Oct 22-28, Nov, Dec), 2025 and 2026-12-04
        self.assertIn("2026-12-04", kept)


class LocalCalendar(unittest.TestCase):
    """Days, months and years are local time. Where the platform can switch zones (not Windows), check a day with
    25 hours and a leap year in a zone with daylight saving."""

    def setUp(self):
        clean()
        self.addCleanup(clean)
        if not hasattr(time, "tzset"):
            self.skipTest("time.tzset is not on Windows")
        old = os.environ.get("TZ")

        def restore():
            if old is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old
            time.tzset()
        self.addCleanup(restore)
        os.environ["TZ"] = "America/New_York"
        time.tzset()

    def row(self, n, t, **kw):
        return {"id": f"emerald-kaizo#{n}", "n": n, "profile": "emerald-kaizo", "game": "emerald", "ruleset": "kaizo",
                "gameName": "Emerald", "rulesetName": "Kaizo", "status": "Died", "started": t, "ended": t + 600,
                "badges": 0, "level": 10, "milestones": [], **kw}

    def test_the_day_the_clocks_go_back_has_25_hours_and_keeps_its_late_runs(self):
        start = session._day_start("2026-11-01")
        self.assertEqual(session._day_start("2026-11-02") - start, 25 * 3600)
        self.assertEqual(session._day_start("2026-03-09") - session._day_start("2026-03-08"), 23 * 3600)
        rows = [self.row(1, local(2026, 10, 31, 20), badges=1, level=15),
                self.row(2, local(2026, 11, 1, 23, 30), badges=2, level=20),   # 24.5 h after midnight
                self.row(3, local(2026, 11, 2, 0, 30), badges=3, level=25)]
        o = session.day_recap(rows, "2026-11-01", local(2026, 11, 5), compute)
        self.assertEqual(o["attempts"], 1)
        self.assertEqual(o["best"]["n"], 2)
        # the late run's new record is that day's, not the next day's
        self.assertEqual([r["attempt"]["n"] for g in o["pbs"] for r in g["records"]][:1], [2])
        self.assertEqual(session.day_recap(rows, "2026-11-02", local(2026, 11, 5), compute)["attempts"], 1)

    def test_months_and_years_by_the_local_calendar(self):
        self.assertEqual(session.period_key("month", local(2028, 2, 29, 23, 59)), "2028-02")
        self.assertEqual(session.period_key("month", local(2028, 3, 1, 0, 0)), "2028-03")
        self.assertEqual(session.period_key("year", local(2026, 12, 31, 23, 59, 59)), "2026")
        feb = session.period_recap([self.row(1, local(2028, 2, 29, 21))], "month", "2028-02", local(2028, 3, 2))
        self.assertEqual(len(feb["columns"]), 29)
        self.assertEqual(feb["columns"][-1]["attempts"], 1)
        self.assertEqual(len(session.period_recap([], "month", "2026-02", local(2026, 3, 2))["columns"]), 28)
        year = session.period_recap([self.row(1, local(2026, 11, 1, 23, 30)), self.row(2, local(2026, 12, 31, 23))],
                                    "year", "2026", local(2027, 1, 2))
        self.assertEqual([c["attempts"] for c in year["columns"]], [0] * 10 + [1, 1])
        self.assertEqual((year["label"], year["daysPlayed"], year["prev"], year["next"]), ("2026", 2, None, None))
        for bad in (("month", "2026-13"), ("month", "2026-1"), ("year", "26"), ("week", "2026")):
            with self.assertRaises(ValueError, msg=bad):
                session.period_recap([], *bad, now=local(2026, 12, 4))

    def test_longest_streak_crosses_a_month_and_a_clock_change(self):
        days = ["2026-10-30", "2026-10-31", "2026-11-01", "2026-11-02", "2026-11-04"]
        self.assertEqual(session._streak(days), {"days": 4, "from": "2026-10-30", "to": "2026-11-02"})
        self.assertEqual(session._streak(["2028-02-28", "2028-02-29", "2028-03-01"])["days"], 3)
        self.assertEqual(session._streak(["2026-02-28", "2026-03-01"])["days"], 2)
        self.assertIsNone(session._streak([]))


class StatsByHand(unittest.TestCase):
    """modules/stats compute: numbers worked out by hand."""

    def test_clock(self):
        self.assertEqual([compute.clock(s) for s in (0, 59, 60, 3599, 3600, 3725, 359999, 360000, -5, 59.9)],
                         ["0:00:00", "0:00:59", "0:01:00", "0:59:59", "1:00:00", "1:02:05", "99:59:59", "100:00:00",
                          "0:00:00", "0:00:59"])
        self.assertEqual(compute.clock(None), "")

    def test_notes_round_trip_whatever_is_typed(self):
        rnd = random.Random(35)
        words = ["Brock", "has", "Mega", "Punch", "]", "[", "·", "Flabébé", "Route 30", "1:02:03", "x" * 30, "#race"]
        notes, want = "", []
        for i in range(60):
            text = " ".join(rnd.choice(words) for _ in range(rnd.randint(1, 6)))
            pt = rnd.choice([None, 0, 59, 3725, 360000 + rnd.randint(0, 9999)])
            where = rnd.choice([None, "", "Pewter Gym", "Odd ] place", "  Route   104 "])
            notes = compute.add_note(notes, text, pt, where)
            clean_where = " ".join(str(where or "").replace("]", ")").split()) or None
            want.append({"time": compute.clock(pt) if pt is not None else None,
                         "where": clean_where if pt is not None else None, "text": " ".join(text.split())})
        got = compute.parse_notes(notes)
        # A note typed with no play time that happens to look like "[0:00:01] ..." reads as timed: none here does.
        self.assertEqual(len(got), 60)
        for i, (g, w) in enumerate(zip(got, want)):
            if w["time"] is None and w["text"].startswith("["):
                continue   # an untimed note starting with "[" can't be told apart; it's kept as text either way
            self.assertEqual(g, w, i)

    def test_pb_text(self):
        r = {"status": "Died", "badges": 1, "furthest": "Leader Roxanne", "level": 14, "playtime": 3725,
             "trainers": 7, "splits": {"1": {"pt": 900, "t": 1}}}
        self.assertEqual(compute.pb_text("furthest", r), "1 badge · Leader Roxanne · Lv 14")
        self.assertEqual(compute.pb_text("furthest", {"badges": 0}), "0 badges")
        self.assertEqual(compute.pb_text("furthest", dict(r, status="Won")), "Won")
        self.assertEqual(compute.pb_text("playtime", r), "1:02:05")
        self.assertEqual(compute.pb_text("split1", r), "0:15:00")
        self.assertEqual(compute.pb_text("level", r), "Lv 14")
        self.assertEqual(compute.pb_text("trainers", r), "7")
        self.assertEqual(compute.pb_text("badges", {"badges": None}), "0")

    def _att(self, n, t, **kw):
        return {"id": f"emerald-kaizo#{n}", "n": n, "game": "emerald", "ruleset": "kaizo", "status": "Died",
                "started": t, "ended": t + 100, **kw}

    def test_a_tied_record_stays_with_the_attempt_that_set_it_first(self):
        rows = [self._att(1, 1000, badges=2, level=20, playtime=3000),
                self._att(2, 2000, badges=2, level=20, playtime=3000),
                self._att(3, 3000, badges=1, level=25, playtime=2000)]
        recs = compute.records(rows)[0]["records"]
        self.assertEqual(recs["badges"]["attempt"]["n"], 1)
        self.assertEqual(recs["playtime"]["attempt"]["n"], 1)
        self.assertEqual(recs["level"]["attempt"]["n"], 3)
        self.assertEqual(recs["level"]["previous"], {"text": "Lv 20", "n": 1})
        # matching a record isn't a new PB
        self.assertEqual([p["id"] for p in compute.new_pbs(rows, rows[1])], [])
        self.assertEqual([p["id"] for p in compute.new_pbs(rows, rows[2])], ["level"])

    def test_pace_ahead_and_behind_by_hand(self):
        def sp(*pts):
            return {str(i + 1): {"pt": p, "t": 1} for i, p in enumerate(pts)}
        rows = [self._att(1, 1000, badges=3, splits=sp(900, 2000, 3500)),
                self._att(2, 2000, badges=2, splits=sp(850, 2100))]
        run = self._att(3, 3000, status="Running", badges=2, splits=sp(800, 1950))
        p = compute.pace(rows + [run], run)
        # badge 2: 1950 against the fastest 2000 (#1): 50 s ahead; next: badge 3 in 3500 (#1)
        self.assertEqual((p["badge"], p["time"], p["best"], p["bestAttempt"], p["delta"]), (2, 1950, 2000, 1, -50))
        self.assertEqual(p["next"], {"badge": 3, "best": 3500, "attempt": 1})
        run1 = self._att(3, 3000, status="Running", badges=1, splits=sp(870))
        p1 = compute.pace(rows + [run1], run1)
        self.assertEqual((p1["best"], p1["bestAttempt"], p1["delta"]), (850, 2, 20))   # 870 - 850: 20 s behind
        self.assertIsNone(compute.pace(rows, dict(run, status="Died")))

    def test_a_stream_break_of_exactly_two_hours_is_the_same_stream(self):
        gap = compute.STREAM_GAP
        a = self._att(1, 10_000)                       # last active 10_100
        b = self._att(2, 10_100 + gap)                 # exactly the gap: same stream
        c = self._att(3, 10_100 + gap + 100 + gap + 1)  # one second more than the gap after b: a new stream
        self.assertEqual(compute.stream_session([a, b], now=b["ended"])["attempts"], 2)
        s = compute.stream_session([a, b, c], now=c["ended"])
        self.assertEqual((s["attempts"], s["start"]), (1, c["started"]))

    def test_run_length(self):
        self.assertEqual(compute.run_length({"started": 100, "ended": 400}), 300)
        self.assertEqual(compute.run_length({"started": 100, "lastSeen": 250}), 150)
        self.assertEqual(compute.run_length({"started": 100, "ended": 50}), 0)   # a clock that went back
        self.assertEqual(compute.run_length({}), 0)


if __name__ == "__main__":
    unittest.main()
