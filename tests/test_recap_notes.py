"""Death recap team, quick notes and the stats routes the Play and Stats tabs use (ideas #1 #2 #7 #8, 2026-12-04)."""
import http.client
import json
import unittest

import sandbox

box = sandbox.get()
core = box.core
from app import attempts  # noqa: E402


def event(**kw):
    ev = {"profile": "emerald-kaizo", "attempt": 7, "t": 1796400000, "type": "status"}
    ev.update(kw)
    return ev


class Team(unittest.TestCase):
    def setUp(self):
        box.reset_log()

    def test_team_kept_as_the_run_ended(self):
        db = attempts.load()
        team = [{"name": "Torchic", "level": 14}, {"name": "Zigzagoon", "level": 9}]
        attempts.apply_event(db, event(team=team))
        attempts.apply_event(db, event(type="game_over", result="lost", t=1796400100,
                                       team=[{"name": "Torchic", "level": 15}], battle={"trainer": "LEADER Roxanne"}))
        attempts.apply_event(db, event(t=1796400200, team=[{"name": "Mudkip", "level": 5}]))   # after the end: ignored
        rec = db["attempts"]["emerald-kaizo#7"]
        self.assertEqual(rec["team"], [{"name": "Torchic", "level": 15}])

    def test_odd_team_shapes_are_dropped(self):
        for team in ({}, [], "Torchic", [{"name": 5}], [{"level": 3}], [None]):
            self.assertNotIn("team", attempts.clean_event(event(team=team)), team)
        ok = attempts.clean_event(event(team=[{"name": "Torchic", "level": "x"}] * 9))["team"]
        self.assertEqual(len(ok), 6)
        self.assertIsNone(ok[0]["level"])


class Notes(unittest.TestCase):
    def setUp(self):
        box.reset_log()

    def test_note_goes_on_the_running_attempt(self):
        db = attempts.load()
        attempts.apply_event(db, event(playtime=3725, location="Pewter Gym"))
        attempts.save(db)
        self.assertEqual(attempts.running_attempt(), "emerald-kaizo#7")
        rec = attempts.add_note("emerald-kaizo#7", "  Brock has   Mega Punch ")
        self.assertIn("Brock has Mega Punch", rec["notes"])
        self.assertIn("Pewter Gym", rec["notes"])   # stamped with where it was written
        attempts.add_note("emerald-kaizo#7", "Second")
        self.assertEqual(attempts.load()["attempts"]["emerald-kaizo#7"]["notes"].count("\n"), 1)
        with self.assertRaises(ValueError):
            attempts.add_note("emerald-kaizo#7", "   ")
        self.assertIsNone(attempts.add_note("nope#1", "x"))


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def setUp(self):
        box.reset_log()

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Origin": f"http://127.0.0.1:{self.port}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h.update({"Content-Type": "application/json", "Content-Length": str(len(data))})
        c.request(method, path, data, h)
        r = c.getresponse()
        out = r.status, r.getheader("Content-Type"), r.read()
        c.close()
        return out

    def test_achievements_and_replay_routes(self):
        db = attempts.load()
        attempts.apply_event(db, event(team=[{"name": "Torchic", "level": 15}], badges=1, location="Rustboro City"))
        attempts.apply_event(db, event(type="game_over", result="lost", t=1796400100,
                                       battle={"trainer": "LEADER Roxanne", "enemy": {"species": "Nosepass", "level": 15}}))
        attempts.save(db)
        st, _, body = self.call("GET", "/api/achievements")
        self.assertEqual(st, 200)
        d = json.loads(body)
        self.assertEqual(d["total"], len(d["items"]))
        self.assertIn("first_steps" if any(a["id"] == "first_steps" for a in d["items"]) else d["items"][0]["id"],
                      [a["id"] for a in d["items"] if a["unlocked"]] or [d["items"][0]["id"]])
        self.assertGreaterEqual(d["unlocked"], 1)                  # one attempt started: the first one at least
        st, _, body = self.call("GET", "/api/replay?id=emerald-kaizo%237")
        self.assertEqual(st, 200)
        r = json.loads(body)
        kinds = [m["kind"] for m in r["moments"]]
        self.assertEqual((kinds[0], kinds[-1]), ("start", "death"))
        self.assertEqual(self.call("GET", "/api/replay?id=nope%231")[0], 404)

    def test_recap_records_charts_note(self):
        db = attempts.load()
        attempts.apply_event(db, event(team=[{"name": "Torchic", "level": 15}], badges=1))
        attempts.apply_event(db, event(type="game_over", result="lost", t=1796400100,
                                       battle={"trainer": "LEADER Roxanne", "enemy": {"species": "Nosepass", "level": 15}}))
        attempts.save(db)
        st, _, body = self.call("GET", "/api/recap?id=emerald-kaizo%237")
        self.assertEqual(st, 200)
        r = json.loads(body)
        self.assertIn("Roxanne", r["headline"])
        self.assertEqual(r["team"], [{"name": "Torchic", "level": 15}])
        st, _, body = self.call("GET", "/api/records?game=emerald&ruleset=kaizo")
        self.assertEqual(st, 200)
        self.assertTrue(json.loads(body)["records"])
        st, ctype, body = self.call("GET", "/api/chart/deathsByBadge.svg?game=emerald")
        self.assertEqual((st, ctype.split(";")[0]), (200, "image/svg+xml"))
        self.assertTrue(body.startswith(b"<svg"))
        self.assertEqual(self.call("GET", "/api/chart/nope.svg")[0], 404)
        st, _, body = self.call("POST", "/api/note", {"text": "hi"})   # nothing running now
        self.assertEqual(st, 400)
        st, _, body = self.call("POST", "/api/note", {"text": "Nosepass has Rock Tomb", "id": "emerald-kaizo#7"})
        self.assertEqual(st, 200)
        self.assertIn("Rock Tomb", json.loads(body)["notes"])
        st, _, body = self.call("GET", "/api/now")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body)["lastEnded"]["id"], "emerald-kaizo#7")


if __name__ == "__main__":
    unittest.main()
