"""Badge splits: the fastest in-game time to each badge as personal bests, the records a recent attempt broke, and the
Play tab's pace line (compute.split_time, records, new_pbs, pbs_between, pace, current)."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from ironstats import compute, logdata  # noqa: E402
from test_ironstats import rec, ts  # noqa: E402


def run(n, status, day, splits=None, **kw):
    """An Emerald Kaizo attempt with its badge splits as {badge: in-game seconds}."""
    r = rec(kw.pop("profile", "emerald-kaizo"), n, status, day, badges=kw.pop("badges", len(splits or {})), **kw)
    if splits:
        r["splits"] = {str(k): {"pt": v, "t": ts(day, 13) + k} for k, v in splits.items()}
    return logdata.view(r)


class SplitTime(unittest.TestCase):
    def test_reads_only_good_times(self):
        r = run(1, "Died", 1, {1: 700, 2: 1900})
        self.assertEqual((compute.split_time(r, 1), compute.split_time(r, 2), compute.split_time(r, 3)), (700, 1900, None))
        for bad in ({"1": 5}, {"1": {"pt": 0}}, {"1": {"pt": "700"}}, {"1": {"pt": True}}, "x", None):
            self.assertIsNone(compute.split_time({"splits": bad}, 1), bad)


class Records(unittest.TestCase):
    def rows(self):
        return [run(1, "Died", 1, {1: 900}, level=14),
                run(2, "Died", 2, {1: 700, 2: 2100}, level=20),
                run(3, "Died", 3, {1: 800, 2: 1800}, level=19),
                run(4, "Died", 4, level=8)]

    def test_fastest_to_each_badge(self):
        em = compute.records(self.rows())[0]["records"]
        self.assertEqual((em["split1"]["text"], em["split1"]["attempt"]["n"]), ("0:11:40", 2))
        self.assertEqual((em["split2"]["text"], em["split2"]["attempt"]["n"]), ("0:30:00", 3))
        self.assertEqual(em["split2"]["label"], "Fastest to badge 2")
        self.assertNotIn("split3", em)

    def test_what_a_record_broke_and_when(self):
        em = compute.records(self.rows())[0]["records"]
        self.assertEqual(em["split2"]["previous"], {"text": "0:35:00", "n": 2})
        self.assertEqual(em["split2"]["set"], ts(3, 13) + 2)               # the moment the badge was earned
        self.assertEqual(em["split1"]["previous"], {"text": "0:15:00", "n": 1})
        self.assertEqual(em["level"]["set"], ts(2) + 1800)                 # other records: when the attempt ended
        self.assertEqual(em["level"]["previous"], {"text": "Lv 14", "n": 1})
        first = compute.records(self.rows()[:1])[0]["records"]
        self.assertIsNone(first["split1"]["previous"])                     # nothing beaten yet

    def test_records_without_splits_unchanged(self):
        rows = [run(1, "Died", 1, badges=2, level=20)]
        self.assertFalse([k for k in compute.records(rows)[0]["records"] if k.startswith("split")])


class NewPbs(unittest.TestCase):
    def test_only_the_deepest_split_that_beat_a_time(self):
        rows = [run(1, "Died", 1, {1: 900, 2: 2400}), run(2, "Died", 2, {1: 800, 2: 2000, 3: 3000})]
        pbs = compute.new_pbs(rows, rows[1])
        split = [p for p in pbs if p["id"].startswith("split")]
        # badge 3 is a first ("Most badges" says so); badge 2 is the deepest split with an earlier time to beat
        self.assertEqual([(p["id"], p["text"], p["previousText"]) for p in split], [("split2", "0:33:20", "0:40:00")])
        self.assertIn("badges", [p["id"] for p in pbs])

    def test_slower_split_is_no_pb(self):
        rows = [run(1, "Died", 1, {1: 600}), run(2, "Died", 2, {1: 700})]
        self.assertFalse([p for p in compute.new_pbs(rows, rows[1]) if p["id"].startswith("split")])

    def test_first_attempt_sets_none(self):
        rows = [run(1, "Died", 1, {1: 600})]
        self.assertEqual(compute.new_pbs(rows, rows[0]), [])

    def test_day_recap_keeps_the_deepest(self):
        rows = [run(1, "Died", 1, {1: 900, 2: 2400}), run(2, "Died", 2, {1: 800, 2: 2000})]
        day = compute.pbs_between(rows, ts(2, 0), ts(3, 0))[0]["records"]
        self.assertEqual([r["id"] for r in day if r["id"].startswith("split")], ["split2"])


class Pace(unittest.TestCase):
    def test_ahead_and_the_next_badge(self):
        rows = [run(1, "Died", 1, {1: 900, 2: 2400}), run(2, "Died", 2, {1: 800, 2: 2600, 3: 4000}),
                run(3, "Running", 3, {1: 750, 2: 2300})]
        p = compute.pace(rows, rows[2])
        self.assertEqual((p["badge"], p["time"], p["best"], p["bestAttempt"], p["delta"]), (2, 2300, 2400, 1, -100))
        self.assertEqual(p["next"], {"badge": 3, "best": 4000, "attempt": 2})

    def test_behind(self):
        rows = [run(1, "Died", 1, {1: 600}), run(2, "Running", 2, {1: 750})]
        p = compute.pace(rows, rows[1])
        self.assertEqual((p["delta"], p["next"]), (150, None))

    def test_before_the_first_badge(self):
        rows = [run(1, "Died", 1, {1: 600}), run(2, "Running", 2)]
        p = compute.pace(rows, rows[1])
        self.assertEqual((p["badge"], p["delta"], p["next"]), (None, None, {"badge": 1, "best": 600, "attempt": 1}))

    def test_nothing_to_compare(self):
        rows = [run(1, "Died", 1), run(2, "Running", 2, {1: 600})]
        self.assertIsNone(compute.pace(rows, rows[1]))                      # no earlier time to badge 1 or 2
        self.assertIsNone(compute.pace(rows, rows[0]))                      # a run that's over
        self.assertIsNone(compute.pace([], None))

    def test_a_badge_without_its_time(self):
        rows = [run(1, "Died", 1, {1: 600, 2: 1500, 3: 2500}), run(2, "Running", 2, {1: 700}, badges=2)]
        p = compute.pace(rows, rows[1])   # jumped to 2 badges (no time for it): no delta, badge 3 to beat
        self.assertEqual((p["badge"], p["next"]["badge"]), (None, 3))

    def test_parallel_runs_and_other_modes(self):
        rows = [run(1, "Died", 1, {1: 600}, profile="emerald-kaizo@4K2Q"), run(1, "Died", 1, {1: 300}, profile="emerald-survival"),
                run(2, "Running", 2, {1: 700})]
        p = compute.pace(rows, rows[2])
        self.assertEqual((p["best"], p["delta"]), (600, 100))              # the parallel run counts, Survival doesn't

    def test_current_carries_pace(self):
        rows = [run(1, "Died", 1, {1: 600}), run(2, "Running", 2, {1: 500})]
        cur = compute.current(rows, now=ts(2, 14))
        self.assertEqual(cur["pace"]["delta"], -100)
        self.assertEqual([p["id"] for p in cur["newPbs"] if p["id"].startswith("split")], ["split1"])


if __name__ == "__main__":
    unittest.main()
