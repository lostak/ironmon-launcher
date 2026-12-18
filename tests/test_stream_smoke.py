"""End-to-end smoke (2026-12-18): tracker events on disk -> the attempt log -> statslink.current() -> the OBS text
files stream mode writes -> Download a backup -> a fresh copy restores it and shows the same lines.

Offline and deterministic: two made-up Emerald Kaizo attempts with fixed tracker times (T0 is in 2025, so the
"cheer" window has long passed on any real clock; the cheer line itself is checked with a fixed clock). Every line
below is worked out by hand from the events, not copied from a run:

  attempt 1: badge 1 at 0:15:00, badge 2 at 0:33:20 (2000 s), lost to Leader Wattson    -> the best run so far
  attempt 2: badge 1 at 0:13:20, badge 2 at 0:31:40 (1900 s), still running            -> 100 s = 1:40 ahead
"""
import glob
import json
import os
import shutil
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
A, B, core = box.attempts, box.backup, box.core
from app import statslink, stream  # noqa: E402

T0 = 1765000000


def ev(n, t, typ="status", **kw):
    return {"profile": "emerald-kaizo", "attempt": n, "t": T0 + t, "type": typ, **kw}


def beat(n, t, trainer):
    return ev(n, t, "battle_end", outcome="won", battle={"trainer": trainer, "group": "Gym"})


EVENTS = [
    ev(1, 0, badges=0, playtime=30, lead={"species": "Treecko", "level": 5}),
    beat(1, 100, "LEADER ROXANNE"), ev(1, 101, badges=1, playtime=900),
    beat(1, 200, "LEADER BRAWLY"), ev(1, 201, badges=2, playtime=2000),
    ev(1, 300, "game_over", result="lost", playtime=2500,
       battle={"trainer": "LEADER WATTSON", "group": "Gym", "enemy": {"species": "Magneton", "level": 22}}),
    ev(2, 400, badges=0, playtime=20, lead={"species": "Mudkip", "level": 5}),
    beat(2, 500, "LEADER ROXANNE"), ev(2, 501, badges=1, playtime=800),
    beat(2, 600, "LEADER BRAWLY"), ev(2, 601, badges=2, playtime=1900),
]

EXPECTED = {
    "attempt": "Attempt 2",
    "deaths": "Deaths 1",
    "best": "Best: Leader Brawly",
    "run": "Emerald Kaizo",
    "next": "Up next: Leader Wattson, 0-1 (0%)",                     # lost to him once, never beaten
    "cheer": "",                                                     # the win was long ago on the real clock
    "pace": "Pace: 1:40 ahead at badge 2 (0:31:40, best 0:33:20)",   # 1900 - 2000 = -100 s
    "pb": "NEW PB! Fastest to badge 2: 0:31:40 (was 0:33:20)",
    "session": "",                                                   # no stream session going
}


def clean():
    box.reset_log()
    for p in (core.TRACKER_EVENTS, stream.STORE, B.PENDING):
        if os.path.exists(p):
            os.remove(p)
    for p in glob.glob(os.path.join(core.DATA, B.SAFETY_GLOB)) + glob.glob(os.path.join(core.DATA, B.UNDO_GLOB)):
        os.remove(p)
    for d in (stream.FOLDER, B.IMPORT_DIR):
        shutil.rmtree(d, ignore_errors=True)
    stream._last.clear()


class EventsToObsText(unittest.TestCase):
    def setUp(self):
        clean()
        self.addCleanup(clean)
        p = mock.patch.object(statslink, "set_overlay", lambda on: None)   # no overlay server in a test
        p.start()
        self.addCleanup(p.stop)

    def test_events_to_stream_files_and_through_a_backup(self):
        os.makedirs(os.path.dirname(core.TRACKER_EVENTS), exist_ok=True)
        with open(core.TRACKER_EVENTS, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(e) + "\n" for e in EVENTS))
        db = A.ingest()
        self.assertEqual(sorted(db["attempts"]), ["emerald-kaizo#1", "emerald-kaizo#2"])
        one, two = db["attempts"]["emerald-kaizo#1"], db["attempts"]["emerald-kaizo#2"]
        self.assertEqual((one["status"], one["killerTrainer"], one["killerMon"]),
                         ("Died", "Leader Wattson", "Magneton (Lv 22)"))
        self.assertEqual(one["splits"], {"1": {"pt": 900, "t": T0 + 101}, "2": {"pt": 2000, "t": T0 + 201}})
        self.assertEqual(two["splits"], {"1": {"pt": 800, "t": T0 + 501}, "2": {"pt": 1900, "t": T0 + 601}})
        self.assertEqual(A.ingest()["attempts"], db["attempts"])   # read again: nothing counted twice

        cur = statslink.current()
        self.assertEqual(cur["totals"], {"attempts": 2, "wins": 0, "deaths": 1})
        self.assertEqual({k: cur["pace"][k] for k in ("badge", "time", "best", "bestAttempt", "delta")},
                         {"badge": 2, "time": 1900, "best": 2000, "bestAttempt": 1, "delta": -100})
        self.assertEqual(stream.counters(cur), EXPECTED)
        # with a fixed clock: 10 s after Brawly fell cheer.txt celebrates (beaten in both runs: 2-0, not a first,
        # not further than run 1); 21 s after, past CHEER_SECONDS (20), it's empty again
        self.assertEqual(stream.counters(dict(cur, generated=T0 + 610))["cheer"],
                         "Badge 2: Leader Brawly defeated! Record 2-0")
        self.assertEqual(stream.counters(dict(cur, generated=T0 + 621))["cheer"], "")

        # stream mode on: the eight OBS text files hold exactly those lines
        st = stream.set_on(True)
        for k, want in EXPECTED.items():
            with open(st["files"][k], encoding="utf-8") as f:
                self.assertEqual(f.read(), want, k)
        stream.set_on(False)

        # Download a backup, start from an empty copy, restore it: the same lines come back
        zipped = B.download_zip()
        box.reset_log()
        if os.path.exists(core.TRACKER_EVENTS):   # reset_log takes the events away too
            os.remove(core.TRACKER_EVENTS)
        self.assertEqual(stream.counters(statslink.current())["attempt"], "Attempt 0")
        info = B.inspect_upload(zipped, "ironmon-backup.zip")
        self.assertEqual(info["parts"]["log"]["attempts"], 2)
        res = B.import_pending(info["token"], ["log"])
        self.assertEqual((res["attempts"], res["before"]), (2, 0))
        self.assertEqual(stream.counters(statslink.current()), EXPECTED)
        self.assertEqual(A.load()["attempts"]["emerald-kaizo#2"]["splits"], two["splits"])


if __name__ == "__main__":
    unittest.main()
