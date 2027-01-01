"""Changeable controls (the owner, 2026-12-04): keyboard keys, controller buttons, speed and launcher hotkeys, the
new-seed combo. Saved in data/bindings.json, written into BizHawk's config.ini and the tracker's Settings.ini when a
game opens. The defaults are the keys the launcher always used, so nothing changes until the player changes it."""
import http.client
import json
import os
import shutil
import unittest

import sandbox

box = sandbox.get()
core, server = box.core, box.server
from app import bindings  # noqa: E402  (the sandbox's copy)

CFG = {"AllTrollers": {
    "GBA Controller": {b: "" for b in ("Up", "Down", "Left", "Right", "A", "B", "L", "R", "Start", "Select", "Power")},
    "Gameboy Controller": {**{b: "" for b in ("Up", "Down", "Left", "Right", "A", "B", "Start", "Select")},
                           **{"P1 " + b: "" for b in ("Up", "A")}}},
    "HotkeyBindings": {"Fast Forward": "Tab", "Increase Speed": "Equals", "Decrease Speed": "Minus",
                       "Frame Advance": "F", "Pause": "Pause"}}


class Bindings(unittest.TestCase):
    def setUp(self):
        self.addCleanup(bindings.reset)

    def test_defaults_are_the_old_keys(self):
        d = bindings.describe(bindings.defaults())
        self.assertEqual((d["move"], d["a"], d["b"], d["l"], d["r"], d["start"], d["select"]),
                         ("W A S D", "K", "J", "U", "O", "Enter", "Space"))
        self.assertEqual((d["rules"], d["fullscreen"], d["speedUp"], d["speedDown"]), ("`", "F11", "=", "-"))
        self.assertEqual(bindings.tracker_combo(bindings.defaults()), "A, B, Start")
        self.assertEqual(bindings.conflicts(bindings.defaults(), CFG["HotkeyBindings"]), [])

    def test_conflicts(self):
        b = bindings.defaults()
        b["launcher"]["rules"]["key"] = "K"
        c = bindings.conflicts(b)
        self.assertEqual([x["level"] for x in c], ["error"])
        self.assertIn("Rules panel", c[0]["text"])
        with self.assertRaises(ValueError):
            bindings.save(b)
        b = bindings.defaults()
        b["buttons"]["A"]["key"] = "F"   # BizHawk's frame advance: allowed, but flagged
        c = bindings.conflicts(b, CFG["HotkeyBindings"])
        self.assertEqual([x["level"] for x in c], ["warn"])
        b = bindings.defaults()
        b["buttons"]["B"]["pad"] = ["X1 A"]
        self.assertTrue(any(x["level"] == "error" and x["kind"] == "pad" for x in bindings.conflicts(b)))

    def test_a_combo_another_program_takes(self):
        """Bradley, 2027-01-01: "for any hotkeys moving forward - in any app - lets make sure they are actually usable
        and not overridden"."""
        def with_key(key):
            b = bindings.defaults()
            b["hotkeys"]["speedUp"]["key"] = key
            return b
        for key, who in (("Alt+Tab", "Windows"), ("Alt+F4", "Windows"), ("Ctrl+Number1", "this launcher"),
                         ("Ctrl+Number8", "this launcher"), ("Alt+Ctrl+Delete", "Windows")):
            c = bindings.conflicts(with_key(key))
            self.assertEqual([x["level"] for x in c], ["error"], key)
            self.assertIn(who, c[0]["text"])
            with self.assertRaises(ValueError, msg=key):
                bindings.save(with_key(key))
        for key, who in (("Ctrl+Alt+Space", "Claude"), ("Alt+Z", "NVIDIA")):   # only where that app runs: said, not refused
            c = bindings.conflicts(with_key(key))
            self.assertEqual([x["level"] for x in c], ["warn"], key)
            self.assertIn(who, c[0]["text"])
            bindings.save(with_key(key))
        for key in ("Ctrl+Equals", "Shift+R", "Ctrl+Number9", "Alt+Number1", "F4"):
            self.assertEqual(bindings.conflicts(with_key(key)), [], key)
            self.assertIsNone(bindings.taken(key), key)
        # no default is one of them, each can be pressed in the Controls panel, and the page gets the same list and words
        d = bindings.defaults()
        for sec in ("buttons", "hotkeys", "launcher"):
            for v in d[sec].values():
                self.assertIsNone(bindings.taken(v["key"]), v["key"])
        sent = bindings.catalog_for_ui()["taken"]
        for level, keys in bindings.TAKEN.items():
            for k, who in keys.items():
                self.assertTrue(bindings.valid_key(k, modifiers=True), k)
                self.assertEqual(bindings.taken(k), (level, who), k)     # written in the order the panel writes them
                self.assertEqual(sent[k], {"level": level, "text": bindings.taken_text(k, who, level)})

    def test_junk_is_refused(self):
        for bad in ({"buttons": {"A": {"key": "Escape"}}}, {"buttons": {"A": {"key": "Ctrl+K"}}},
                    {"launcher": {"rules": {"key": "Nope"}}}, {"buttons": {"A": {"pad": ["Q"]}}},
                    {"combo": ["A"]}, {"combo": ["A", "A"]}, {"combo": ["A", "Z"]}, []):
            with self.assertRaises(ValueError, msg=bad):
                bindings.clean(bad)
        self.assertEqual(bindings.clean({"hotkeys": {"speedUp": {"key": "Ctrl+Equals"}}})["hotkeys"]["speedUp"]["key"],
                         "Ctrl+Equals")

    @sandbox.needs_tk
    def test_written_into_bizhawk_and_tracker(self):
        b = bindings.defaults()
        b["buttons"]["A"] = {"key": "L", "pad": ["X1 B"]}
        b["buttons"]["L"]["key"] = "Q"
        b["hotkeys"]["speedUp"]["key"] = "Ctrl+Equals"
        b["combo"] = ["L", "R", "Select"]
        bindings.save(b)
        os.makedirs(core.BIZHAWK, exist_ok=True)
        path = os.path.join(core.BIZHAWK, "config.ini")
        with open(path, "wb") as f:
            f.write(b"\xef\xbb\xbf" + json.dumps(CFG).encode())
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        core.ensure_controls()
        with open(path, encoding="utf-8-sig") as f:
            cfg = json.load(f)
        gba, gb = cfg["AllTrollers"]["GBA Controller"], cfg["AllTrollers"]["Gameboy Controller"]
        self.assertEqual(gba["A"], "L, X1 B")
        self.assertEqual(gba["L"].split(",")[0], "Q")
        self.assertTrue(gb["A"].startswith("L") and gb["P1 A"].startswith("L"))
        self.assertNotIn("L", gb)   # no shoulder buttons on a Game Boy
        self.assertEqual(cfg["HotkeyBindings"]["Increase Speed"], "Ctrl+Equals")
        self.assertEqual(cfg["HotkeyBindings"]["Pause"], "Pause")   # BizHawk's own are left alone (bare F is not: see below)
        self.assertEqual(bindings.tracker_combo(bindings.load()), "L, R, Select")
        self.assertEqual(bindings.launcher_keys()["rules"][0], 0xC0)

    def test_state_hotkey_clash_is_an_error_and_others_are_taken_off(self):
        # QA K2: Rules on F2 also ran BizHawk's Load State 2 (mid-run, that loads an old state)
        hk = dict(CFG["HotkeyBindings"], **{"Load State 2": "F2", "Save State 2": "Shift+F2"})
        b = bindings.defaults()
        b["launcher"]["rules"]["key"] = "F2"
        c = bindings.conflicts(b, hk)
        self.assertEqual([x["level"] for x in c], ["error"])
        self.assertIn("Load State 2", c[0]["text"])
        with self.assertRaises(ValueError):
            bindings.save(b, hk)
        # any other BizHawk hotkey on a player's key is taken off it when BizHawk's config is written
        b = bindings.defaults()
        b["buttons"]["A"]["key"] = "F"
        cfg = json.loads(json.dumps(CFG))
        cfg["HotkeyBindings"]["Frame Advance"] = "F, X1 Y"
        self.assertTrue(bindings.apply_to_bizhawk(cfg, b))
        self.assertEqual(cfg["HotkeyBindings"]["Frame Advance"], "X1 Y")
        self.assertEqual(cfg["HotkeyBindings"]["Pause"], "Pause")

    def test_defaults_leave_bizhawk_config_alone(self):
        cfg = json.loads(json.dumps(CFG))
        bindings.apply_to_bizhawk(cfg, bindings.defaults())
        again = json.loads(json.dumps(cfg))
        self.assertFalse(bindings.apply_to_bizhawk(again, bindings.defaults()))   # second pass: nothing to change

    def test_bare_letter_hotkeys_are_taken_off(self):
        # the owner's "frozen" run (2026-12-04): BizHawk's Frame Advance sat on F, next to D, and one slip paused the
        # game. P (Quick Load) and I (Quick Save) sat by O and U. Bare letters and digits come off; Shift+F etc. stay.
        cfg = json.loads(json.dumps(CFG))
        cfg["HotkeyBindings"].update({"Frame Advance": "F", "Quick Load": "P", "Quick Save": "I, X1 Back",
                                      "Toggle Follow Cursor": "Shift+F", "Pause": "Pause", "Save State 3": "Shift+F3"})
        bindings.apply_to_bizhawk(cfg, bindings.defaults())
        hk = cfg["HotkeyBindings"]
        self.assertEqual((hk["Frame Advance"], hk["Quick Load"], hk["Quick Save"]), ("", "", "X1 Back"))
        self.assertEqual((hk["Toggle Follow Cursor"], hk["Pause"], hk["Save State 3"]), ("Shift+F", "Pause", "Shift+F3"))
        self.assertTrue(bindings.stray_key("F") and bindings.stray_key("7"))
        self.assertFalse(bindings.stray_key("F1") or bindings.stray_key("Tab") or bindings.stray_key("Shift+F"))


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def setUp(self):
        self.addCleanup(bindings.reset)

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Origin": f"http://127.0.0.1:{self.port}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h.update({"Content-Type": "application/json", "Content-Length": str(len(data))})
        c.request(method, path, data, h)
        r = c.getresponse()
        out = r.status, json.loads(r.read() or b"{}")
        c.close()
        return out

    def test_get_save_reset(self):
        st, d = self.call("GET", "/api/bindings")
        self.assertEqual(st, 200)
        self.assertEqual(d["bindings"], bindings.defaults())
        self.assertIn("catalog", d)
        b = d["bindings"]
        b["launcher"]["fullscreen"]["key"] = "F10"
        st, d = self.call("POST", "/api/bindings", {"bindings": b})
        self.assertEqual((st, d["describe"]["fullscreen"]), (200, "F10"))
        b["launcher"]["fullscreen"]["key"] = "W"
        st, d = self.call("POST", "/api/bindings", {"bindings": b})
        self.assertEqual(st, 400)
        self.assertIn("both on", d["error"])
        self.assertEqual(bindings.load()["launcher"]["fullscreen"]["key"], "F10")   # the bad save changed nothing
        st, d = self.call("POST", "/api/bindings/reset", {})
        self.assertEqual((st, d["bindings"]), (200, bindings.defaults()))

    def test_capture_quiets_the_launcher_keys(self):
        self.call("POST", "/api/bindings/capture", {"on": True})
        self.assertTrue(server.capturing())
        self.call("POST", "/api/bindings/capture", {"on": False})
        self.assertFalse(server.capturing())


if __name__ == "__main__":
    unittest.main()
