"""Badge splits: the in-game time each badge was earned, as personal bests (fastest to each badge) on the Stats tab
and a pace line on the Play tab (2026-12-14).

attempts.note_split stamps a badge only on a step of one, so an attempt the launcher first saw mid-run doesn't give
its earlier badges a late time; backfill_splits gives attempts logged before splits existed theirs, from the event
files, once per log. The page draws them; /api/records and /api/now carry them. All attempts here are made up.
"""
import json
import os
import unittest
import urllib.parse
import urllib.request

import sandbox

box = sandbox.get()
A, core = box.attempts, box.core

T0 = 1765000000


def ev(n, t, badges, playtime=None, typ="status", profile="emerald-kaizo"):
    e = {"profile": profile, "attempt": n, "t": T0 + t, "type": typ, "badges": badges}
    if playtime is not None:
        e["playtime"] = playtime
    return e


def page():
    with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
        return f.read()


def block(html, start):
    i = html.index(start)
    return html[i:html.index("\n}\n", i)]


def write_events(evs):
    os.makedirs(os.path.dirname(core.TRACKER_EVENTS), exist_ok=True)
    with open(core.TRACKER_EVENTS, "w", encoding="utf-8") as f:
        f.write("".join(json.dumps(e) + "\n" for e in evs))


class NoteSplit(unittest.TestCase):
    def setUp(self):
        box.reset_log()

    def test_each_badge_gets_its_in_game_time(self):
        db = A._blank()
        for e in (ev(1, 0, 0, 30), ev(1, 100, 1, 700), ev(1, 150, 1, 760), ev(1, 300, 2, 1900)):
            A.apply_event(db, e)
        self.assertEqual(db["attempts"]["emerald-kaizo#1"]["splits"],
                         {"1": {"pt": 700, "t": T0 + 100}, "2": {"pt": 1900, "t": T0 + 300}})

    def test_a_jump_or_no_time_gives_none(self):
        db = A._blank()
        A.apply_event(db, ev(1, 0, 3, 5000))           # first seen with 3 badges (the launcher started mid-run)
        A.apply_event(db, ev(2, 0, 1))                 # no in-game time
        A.apply_event(db, ev(3, 0, 1, 0))
        A.apply_event(db, ev(4, 0, 1, True))
        for n in (1, 2, 3, 4):
            self.assertNotIn("splits", db["attempts"][f"emerald-kaizo#{n}"], n)
        A.apply_event(db, ev(1, 50, 4, 5600))          # the next badge after it counts
        self.assertEqual(list(db["attempts"]["emerald-kaizo#1"]["splits"]), ["4"])

    def test_a_badge_keeps_its_first_time(self):
        rec = {"badges": 0}
        A.note_split(rec, 1, 700, 1)
        rec["badges"] = 0                              # an edit that took it back can't move the time
        A.note_split(rec, 1, 900, 2)
        self.assertEqual(rec["splits"], {"1": {"pt": 700, "t": 1}})


class Backfill(unittest.TestCase):
    def setUp(self):
        box.reset_log()
        self.addCleanup(box.reset_log)

    def old_log(self):
        """A log written before splits: attempts and offsets past every event, no splitsFilled."""
        evs = [ev(1, 0, 0, 20), ev(1, 100, 1, 800), ev(1, 200, 2, 2000), ev(2, 300, 0, 20), ev(2, 400, 1, 650),
               ev(3, 500, 2, 9000)]
        write_events(evs)
        db = A._blank()
        for e in evs:
            A.apply_event(db, e)
        for r in db["attempts"].values():
            r.pop("splits", None)
        r2 = db["attempts"]["emerald-kaizo#2"]
        r2["splits"] = {"1": {"pt": 640, "t": 1}}      # kept: it was stamped live
        del db["splitsFilled"]
        db["offsets"] = {core.TRACKER_EVENTS: os.path.getsize(core.TRACKER_EVENTS)}
        return db

    def test_fills_once_from_the_events(self):
        db = self.old_log()
        self.assertEqual(A.backfill_splits(db), ["emerald-kaizo#1"])
        recs = db["attempts"]
        self.assertEqual({k: v["pt"] for k, v in recs["emerald-kaizo#1"]["splits"].items()}, {"1": 800, "2": 2000})
        self.assertEqual(recs["emerald-kaizo#2"]["splits"], {"1": {"pt": 640, "t": 1}})
        self.assertNotIn("splits", recs["emerald-kaizo#3"])   # a jump from 0 to 2
        self.assertEqual(db["splitsFilled"], A.SPLITS_FILLED)
        self.assertEqual(A.backfill_splits(db), [])

    def test_ingest_does_it_once(self):
        A.save(self.old_log())
        db = A.ingest()
        self.assertEqual(db["attempts"]["emerald-kaizo#1"]["splits"]["2"]["pt"], 2000)
        self.assertEqual(A.load()["splitsFilled"], A.SPLITS_FILLED)

    def test_a_new_log_needs_none(self):
        self.assertEqual(A._blank()["splitsFilled"], A.SPLITS_FILLED)
        A.ingest()
        self.assertFalse(os.path.exists(A.LOG_FILE))      # no events, nothing to write


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def setUp(self):
        box.reset_log()
        self.addCleanup(box.reset_log)

    def get(self, path, **q):
        url = f"http://127.0.0.1:{self.port}{path}" + ("?" + urllib.parse.urlencode(q) if q else "")
        with urllib.request.urlopen(url, timeout=10) as resp:
            return json.loads(resp.read())

    def test_records_and_pace(self):
        write_events([ev(1, 0, 0, 20), ev(1, 100, 1, 800), ev(1, 200, 2, 2000), ev(1, 250, 2, 2100, "game_over"),
                      ev(2, 300, 0, 20), ev(2, 400, 1, 700)])
        recs = self.get("/api/records", game="emerald", ruleset="kaizo")["records"][0]["records"]
        self.assertEqual((recs["split1"]["text"], recs["split1"]["attempt"]["n"]), ("0:11:40", 2))
        self.assertEqual(recs["split1"]["previous"], {"text": "0:13:20", "n": 1})
        self.assertEqual((recs["split2"]["text"], recs["split2"]["previous"]), ("0:33:20", None))
        pace = self.get("/api/now")["pace"]
        self.assertEqual((pace["badge"], pace["delta"], pace["next"]["badge"], pace["next"]["best"]), (1, -100, 2, 2000))


class Page(unittest.TestCase):
    def test_personal_bests_draws_splits_and_new_records(self):
        html = page()
        self.assertIn("renderRecords(d.records);", block(html, "function renderStatsExtras(){"))
        rr = block(html, "function renderRecords(list){")
        for bit in ("pbsplits", "Fastest to each badge", "pbFresh(x)", "newtag", "x.previous.text", "esc(pbTip("):
            self.assertIn(bit, rr)
        self.assertIn("const PB_FRESH=7*86400;", html)

    def test_pace_line_on_the_scoreboard(self):
        html = page()
        self.assertIn('<div class="pace" id="paceLine" hidden></div>', block(html, "async function renderScore("))
        self.assertIn("renderNextBoss();renderPace();", block(html, "async function pollNow(){"))
        rp = block(html, "function renderPace(){")
        self.assertIn('NOW.profile===scoreKey', rp)    # only for the run picked on the Play tab
        for bit in ("ahead", "behind", "to beat", "p.next.attempt"):
            self.assertIn(bit, rp)


if __name__ == "__main__":
    unittest.main()
