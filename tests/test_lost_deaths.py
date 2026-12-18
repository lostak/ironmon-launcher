"""A faint, then Continue on the Tracker's game-over screen, then a new attempt: a death, not a reset (2026-12-04).
Before this, attempts.apply_event set the attempt Running on "continued" and _get marked it Reset when the next
attempt started, so eight real deaths read as resets. restore_lost_deaths repairs logs written before the fix."""
import json
import os
import unittest

import sandbox

box = sandbox.get()
core, attempts = box.core, box.attempts


def ev(n, t, typ="status", **kw):
    e = {"profile": "emerald-kaizo", "attempt": n, "t": t, "type": typ, "location": "Route 103"}
    e.update(kw)
    return e


DIED = dict(result="lost", location="Route 104",
            battle={"trainer": "LEADER Roxanne", "group": "Gym", "enemy": {"species": "Nosepass", "level": 12}})


class LostDeaths(unittest.TestCase):
    def setUp(self):
        box.reset_log()

    def run_events(self, evs):
        db = attempts.load()
        for e in evs:
            attempts.apply_event(db, e)
        return db

    def test_continue_then_new_attempt_is_a_death(self):
        db = self.run_events([ev(1, 100, playtime=300), ev(1, 200, "game_over", playtime=400, **DIED),
                              ev(1, 210, "continued", playtime=400), ev(1, 220, playtime=410), ev(2, 300)])
        r = db["attempts"]["emerald-kaizo#1"]
        self.assertEqual((r["status"], r["ended"], r["location"], r["statusFrom"]), ("Died", 200, "Route 104", "events"))
        self.assertEqual((r["killerTrainer"], r["killerMon"]), ("Leader Roxanne", "Nosepass (Lv 12)"))

    def test_played_on_after_continue_is_a_reset(self):
        db = self.run_events([ev(1, 200, "game_over", playtime=400, **DIED), ev(1, 210, "continued", playtime=400),
                              ev(1, 500, playtime=900), ev(2, 600)])
        self.assertEqual(db["attempts"]["emerald-kaizo#1"]["status"], "Reset")

    def test_plain_reset_and_win_unchanged(self):
        db = self.run_events([ev(1, 100, playtime=50), ev(2, 200)])
        self.assertEqual(db["attempts"]["emerald-kaizo#1"]["status"], "Reset")
        db = self.run_events([ev(3, 300, "game_over", result="won", playtime=9000), ev(3, 310, "continued", playtime=9000),
                              ev(4, 400)])
        self.assertEqual(db["attempts"]["emerald-kaizo#3"]["status"], "Reset")   # a win, continued: no faint to restore

    def test_restore_lost_deaths(self):
        db = attempts.load()
        evs = [ev(1, 200, "game_over", playtime=400, **DIED), ev(1, 210, "continued", playtime=400), ev(2, 300),
               ev(2, 350, "game_over", playtime=100, **DIED), ev(2, 360, "continued", playtime=100),
               ev(2, 700, playtime=500), ev(3, 800)]
        for e in evs:   # the old behaviour: what the real log holds
            attempts.apply_event(db, e)
        for k in ("emerald-kaizo#1", "emerald-kaizo#2"):
            db["attempts"][k].update(status="Reset", ended=db["attempts"][k]["lastSeen"])
            db["attempts"][k].pop("faint", None)
            db["attempts"][k].pop("continuedAt", None)
        db["attempts"]["emerald-kaizo#3"] = dict(db["attempts"]["emerald-kaizo#3"], status="Reset", edits={"status": "Reset"})
        path = os.path.join(core.DATA, "events", "lost.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(e) for e in evs + [ev(3, 900, "game_over", playtime=5, **DIED),
                                                              ev(3, 901, "continued", playtime=5)]) + "\n")
        self.addCleanup(os.remove, path)
        self.assertEqual(attempts.restore_lost_deaths(db, [path]), ["emerald-kaizo#1"])   # #2 played on; #3 set by hand
        r = db["attempts"]["emerald-kaizo#1"]
        self.assertEqual((r["status"], r["ended"], r["location"]), ("Died", 200, "Route 104"))
        self.assertEqual(attempts.restore_lost_deaths(db, [path]), [])   # once only


if __name__ == "__main__":
    unittest.main()
