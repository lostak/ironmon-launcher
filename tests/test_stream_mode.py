"""Stream mode (idea #6, 2026-12-04): one switch for the overlay, hidden paths and OBS text counters."""
import os
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
from app import stream, statslink  # noqa: E402

CUR = {"attempt": 12, "run": {"n": 12, "gameName": "Emerald", "rulesetName": "Kaizo", "status": "Running"},
       "best": {"status": "Died", "furthest": "Leader Brawly", "badges": 1}, "totals": {"deaths": 11}}


class Stream(unittest.TestCase):
    def setUp(self):
        self.calls = []
        for p in (mock.patch.object(statslink, "set_overlay", lambda on: self.calls.append(on)),
                  mock.patch.object(statslink, "current", lambda: CUR)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: os.path.exists(stream.STORE) and os.remove(stream.STORE))

    def test_on_writes_counters_and_starts_overlay(self):
        st = stream.set_on(True)
        self.assertTrue(st["on"])
        self.assertEqual(self.calls, [True])
        def read(k):
            with open(st["files"][k], encoding="utf-8") as f:
                return f.read()
        self.assertEqual((read("attempt"), read("deaths"), read("best"), read("run")),
                         ("Attempt 12", "Deaths 11", "Best: Leader Brawly", "Emerald Kaizo"))
        stream.restore()   # a restart with it left on: the overlay comes back
        self.assertEqual(self.calls, [True, True])
        stream.set_on(False)
        self.assertFalse(stream.is_on())
        stream.restore()
        self.assertEqual(self.calls, [True, True, False])

    def test_paths_masked(self):
        h = os.path.expanduser("~")
        self.assertEqual(stream.mask(h + "\\Ironmon\\ROM"), "~\\Ironmon\\ROM")
        self.assertEqual(stream.mask("D:\\Games"), "D:\\Games")

    def test_counters_before_any_run(self):
        self.assertEqual(stream.counters(None)["attempt"], "Attempt 0")
        self.assertEqual(stream.counters({"totals": {}})["best"], "Best: None yet")


if __name__ == "__main__":
    unittest.main()
