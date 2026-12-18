"""Session timer, daily goals (idea #4) and the nightly OneDrive snapshot (idea #5), the owner 2026-12-04."""
import os
import time
import unittest
import zipfile

import sandbox

box = sandbox.get()
core = box.core
from app import backup, session  # noqa: E402


class Session(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: os.path.exists(session.STORE) and os.remove(session.STORE))
        session._last_tick[0] = None

    def test_play_time_adds_up_only_while_playing(self):
        t = time.mktime((2026, 12, 4, 20, 0, 0, 0, 0, -1))
        for i in range(13):   # a minute of play, ticks every 5 s
            session.tick(True, t + i * 5)
        session.tick(False, t + 70)
        session.tick(False, t + 400)   # not playing: nothing counts
        st = session.status([], t + 401)
        self.assertEqual((st["today"], st["session"]), (60, 60))
        session.tick(True, t + 1000)
        session.tick(True, t + 1300)   # a 5-minute gap between ticks (a sleep, a hang) isn't play
        self.assertEqual(session.status([], t + 1301)["today"], 60)

    def test_long_break_starts_a_new_session(self):
        t = time.mktime((2026, 12, 4, 10, 0, 0, 0, 0, -1))
        session.tick(True, t)
        session.tick(True, t + 30)
        session.tick(False, t + 31)
        later = t + 2 * 3600
        session.tick(True, later)
        session.tick(True, later + 10)
        st = session.status([], later + 11)
        self.assertEqual((st["today"], st["session"]), (40, 10))

    def test_goals_tick_off_from_the_log(self):
        now = time.time()
        g = session.set_goal({"kind": "beat", "target": "  roxanne "}, now)
        self.assertEqual(g["text"], "Beat roxanne")
        rows = [{"started": now - 60, "badges": 0, "milestones": ["Rival 1"], "furthest": "Rival 1"}]
        self.assertFalse(session.status(rows, now)["goal"]["met"])
        rows.append({"started": now - 30, "badges": 1, "milestones": ["Leader Roxanne"], "furthest": "Leader Roxanne"})
        self.assertTrue(session.status(rows, now)["goal"]["met"])
        self.assertTrue(session.status([], now)["goal"]["met"])   # once met, it stays met today
        session.set_goal({"kind": "badges", "target": 3}, now)
        self.assertFalse(session.status(rows, now)["goal"]["met"])
        self.assertIsNone(session.status(rows, now + 2 * 86400)["goal"])   # a new day: no goal yet
        for bad in ({"kind": "badges", "target": 0}, {"kind": "badges", "target": "x"}, {"kind": "beat", "target": " "},
                    {"kind": "nope", "target": 1}, None):
            with self.assertRaises(ValueError, msg=bad):
                session.set_goal(bad, now)

    def test_free_text_goal_is_ticked_by_hand(self):
        now = time.time()
        session.set_goal({"kind": "text", "target": "Try a Nincada run"}, now)
        self.assertFalse(session.status([], now)["goal"]["met"])
        session.clear_goal(done_by_hand=True, now=now)
        self.assertTrue(session.status([], now)["goal"]["met"])
        session.clear_goal()
        self.assertIsNone(session.status([], now)["goal"])

    def test_suggestion_is_the_next_badge(self):
        self.assertEqual(session.suggest([{"badges": 2}, {"badges": 0}]), {"kind": "badges", "target": 3})


class Nightly(unittest.TestCase):
    def test_snapshot_holds_log_settings_and_saves(self):
        os.makedirs(os.path.join(core.BIZHAWK, "GBA", "SaveRAM"), exist_ok=True)
        save = os.path.join(core.BIZHAWK, "GBA", "SaveRAM", "Test.SaveRAM")
        with open(save, "wb") as f:
            f.write(b"\x01" * 128)
        os.makedirs(core.DATA, exist_ok=True)
        with open(os.path.join(core.DATA, "bindings.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        path = backup.nightly(force=True)
        self.assertTrue(path and path.endswith(time.strftime("ironmon-%Y-%m-%d.zip")))
        names = zipfile.ZipFile(path).namelist()
        self.assertIn("saves/GBA/SaveRAM/Test.SaveRAM", names)
        self.assertIn("data/bindings.json", names)
        self.assertIsNone(backup.nightly())   # today's exists: not made again
        self.assertEqual(backup.status()["nightly"]["path"], path)

    def test_rotation_keeps_two_weeks(self):
        folder = os.path.join(backup.DEST, "nightly")
        os.makedirs(folder, exist_ok=True)
        for d in range(1, 21):
            open(os.path.join(folder, f"ironmon-2020-01-{d:02d}.zip"), "wb").close()
        os.makedirs(core.DATA, exist_ok=True)
        with open(os.path.join(core.DATA, "runs.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        self.assertTrue(backup.nightly(force=True))
        self.assertEqual(len([f for f in os.listdir(folder) if f.endswith(".zip")]), backup.KEEP_NIGHTLY)


if __name__ == "__main__":
    unittest.main()
