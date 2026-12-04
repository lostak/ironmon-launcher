"""Mods tab presets (modules/mods presets.json): the launcher passes them through and applies them."""
import unittest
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


if __name__ == "__main__":
    unittest.main()
