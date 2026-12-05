"""Mods tab presets (modules/mods presets.json): the launcher passes them through and applies them."""
import json
import unittest
import urllib.request
from unittest import mock

import sandbox

box = sandbox.get()
core, server = box.core, box.server


class FakeLib:
    def __init__(self):
        self.calls = []

    def apply_preset(self, pid, game, mode=None, on=True):
        self.calls.append((pid, game, mode, on))
        return {"ok": True, "missing": [{"id": "x", "name": "X", "get_it": {"terminal": "echo"}}]}


class Presets(unittest.TestCase):
    def test_apply_passes_through(self):
        lib = FakeLib()
        with mock.patch.object(core, "mods_lib", lambda: lib), mock.patch.dict("sys.modules", {"ironmods": mock.Mock(ModsError=RuntimeError)}):
            code, body = server.mods_post("preset", {"id": "fast_start", "game": "emerald", "mode": "kaizo"})
            self.assertEqual((code, body["missing"][0]["id"]), (200, "x"))
            server.mods_post("preset", {"id": "fast_start", "game": "emerald", "on": False})
            self.assertEqual(lib.calls, [("fast_start", "emerald", "kaizo", True), ("fast_start", "emerald", None, False)])
            code, _ = server.mods_post("preset", {"id": "fast_start", "game": "nope"})
            self.assertEqual(code, 400)

    def test_summary_line_for_the_play_tab(self):
        class Lib:
            def summary(self, game, mode=None):
                return {"count": 5, "text": "5 mods on: a, b, c and 2 more.", "errors": 1, "warnings": 0,
                        "first_problem": f"{game} {mode} clash"}
        box.start_server()
        url = f"http://127.0.0.1:{box.port}/api/mods/summary?game=emerald&mode=kaizo"
        with mock.patch.object(core, "mods_lib", lambda: Lib()):
            with urllib.request.urlopen(url) as r:
                d = json.load(r)
        self.assertEqual((d["text"], d["errors"], d["first_problem"]), ("5 mods on: a, b, c and 2 more.", 1, "emerald kaizo clash"))
        with mock.patch.object(core, "mods_lib", lambda: None):   # no mods module: an empty line, not an error
            with urllib.request.urlopen(url) as r:
                self.assertEqual(json.load(r)["text"], "")


if __name__ == "__main__":
    unittest.main()
