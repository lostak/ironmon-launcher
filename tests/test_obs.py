"""One-click OBS scene (app/obs.py): a scene collection file to import, no obs-websocket, no password."""
import json
import os
import unittest

import sandbox

box = sandbox.get()
from app import obs, stream  # noqa: E402


class Scene(unittest.TestCase):
    def test_collection_shape(self):
        d = obs.collection("http://127.0.0.1:47920/?bg=transparent", {"attempt": r"C:\x\attempt.txt"})
        by = {s["name"]: s for s in d["sources"]}
        scene = by["Ironmon"]
        self.assertEqual(scene["id"], "scene")
        uuids = {s["uuid"] for s in d["sources"]}
        self.assertTrue(all(i["source_uuid"] in uuids for i in scene["settings"]["items"]))   # every item resolves
        game = by["BizHawk (game + tracker)"]["settings"]
        self.assertTrue(game["window"].endswith(":EmuHawk.exe"))
        self.assertEqual(game["priority"], 2)                       # matched by executable, not title
        self.assertEqual(by["Ironmon overlay card"]["settings"]["url"], "http://127.0.0.1:47920/?bg=transparent")
        self.assertEqual(by["Ironmon attempt (text)"]["settings"]["file"], r"C:\x\attempt.txt")
        self.assertFalse(scene["settings"]["items"][2]["visible"])   # the counters start hidden
        self.assertEqual(obs._esc("a:b#c"), "a#3Ab#22c")

    def test_write_scene(self):
        r = obs.write_scene()
        self.addCleanup(lambda: os.path.exists(r["path"]) and os.remove(r["path"]))
        self.assertEqual(os.path.dirname(r["path"]), stream.FOLDER)
        with open(r["path"], encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(d["current_scene"], "Ironmon")
        for s in d["sources"]:
            if s["id"] == "text_gdiplus":
                self.assertTrue(os.path.exists(s["settings"]["file"]))   # made now, so OBS shows no error


if __name__ == "__main__":
    unittest.main()
