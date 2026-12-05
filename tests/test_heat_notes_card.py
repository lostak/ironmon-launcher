"""When-you-play heatmap, last attempt's notes carried to the next one, and the replay share card (2026-12-04)."""
import base64
import json
import os
import time
import unittest
import urllib.error
import urllib.request

import sandbox

box = sandbox.get()
core, attempts = box.core, box.attempts


def ev(n, t, **kw):
    e = {"profile": "emerald-kaizo", "attempt": n, "t": t, "type": "status"}
    e.update(kw)
    return e


class HeatNotesCard(unittest.TestCase):
    def setUp(self):
        box.reset_log()
        db = attempts.load()
        self.t = time.mktime((2026, 12, 4, 21, 15, 0, 0, 0, -1))   # a Friday, 9 pm local
        attempts.apply_event(db, ev(1, self.t, badges=1))
        attempts.apply_event(db, ev(1, self.t + 60, type="game_over", result="lost"))
        attempts.apply_event(db, ev(2, self.t + 120))
        attempts.apply_event(db, ev(3, self.t + 180))
        attempts.save(db)

    def test_heatmap(self):
        h = attempts.heatmap()
        self.assertEqual(h["total"], 3)
        cell = next(c for c in h["cells"] if c["n"] == 3)
        self.assertEqual((cell["d"], cell["h"], cell["deaths"], cell["badges"]), (4, 21, 1, 1))
        self.assertEqual(h["max"], 3)

    def test_previous_notes(self):
        self.assertIsNone(attempts.previous_notes("emerald-kaizo#3"))
        attempts.add_note("emerald-kaizo#1", "Roxanne's Nosepass has Rock Tomb")
        p = attempts.previous_notes("emerald-kaizo#3")
        self.assertEqual(p["n"], 1)
        self.assertIn("Rock Tomb", p["notes"])
        attempts.add_note("emerald-kaizo#2", "Skip Route 104 grass")
        self.assertEqual(attempts.previous_notes("emerald-kaizo#3")["n"], 2)   # the latest one wins
        self.assertIsNone(attempts.previous_notes("emerald-kaizo#1"))         # nothing before the first

    def test_replay_card_saved(self):
        port = box.start_server()
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 20

        def post(body):
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/replay/card", json.dumps(body).encode(),
                                         {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.load(r)
            except urllib.error.HTTPError as e:
                return e.code, json.load(e)
        st, d = post({"id": "emerald-kaizo#1", "png": "data:image/png;base64," + base64.b64encode(png).decode()})
        self.assertEqual(st, 200)
        self.addCleanup(os.remove, d["path"])
        self.assertTrue(d["path"].endswith(" #1 replay.png"), d["path"])
        with open(d["path"], "rb") as f:
            self.assertEqual(f.read(), png)
        self.assertEqual(post({"id": "emerald-kaizo#1", "png": "data:image/png;base64,aGVsbG8="})[0], 400)
        self.assertEqual(post({"id": "nope#1", "png": ""})[0], 400)
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/heatmap") as r:
            self.assertEqual(json.load(r)["total"], 3)


if __name__ == "__main__":
    unittest.main()
