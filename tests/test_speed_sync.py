"""The Game tab's speed buttons follow BizHawk's real speed (the owner, 2026-12-04: "using -/= for speed works in the
game but doesn't update on the bottom").

BizHawk's Lua (LauncherBridge.lua for Gen 3, gen12_launcher.lua for Gen 1/2) writes client.getconfig().SpeedPercent
to data\\bizhawk_speed.txt whenever it changes, however it changed; the window's tick reads it (Host.sync_speed)."""
import os
import re
import unittest

import sandbox


class SpeedSync(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = sandbox.get()
        cls.core = cls.box.core

    def write(self, text):
        with open(self.core.SPEED_FILE, "w", encoding="utf-8") as f:
            f.write(text)
        self.addCleanup(lambda: os.path.exists(self.core.SPEED_FILE) and os.remove(self.core.SPEED_FILE))

    def test_reads_what_bizhawk_reports(self):
        for text, want in (("150\n", 150), ("400", 400), ("6400\n", 6400), ("75.0\n", 75),
                           ("", None), ("junk", None), ("0", None), ("99999", None)):
            self.write(text)
            self.assertEqual(self.core.bizhawk_speed(), want, text)
        os.remove(self.core.SPEED_FILE)
        self.assertIsNone(self.core.bizhawk_speed())

    @sandbox.needs_tk
    def test_buttons_follow_the_game(self):
        from app import host  # the sandbox's copy
        h = host.Host.__new__(host.Host)
        h.speed, painted = 100, []
        h.paint_speed = lambda: painted.append(h.speed)
        self.write("200\n")       # = pressed in BizHawk
        h.sync_speed()
        self.assertEqual((h.speed, painted), (200, [200]))
        h.sync_speed()            # unchanged: no repaint
        self.assertEqual(painted, [200])
        self.write("150\n")       # a speed between the buttons
        h.sync_speed()
        self.assertEqual(h.speed, 150)
        os.remove(self.core.SPEED_FILE)
        h.sync_speed()            # nothing reported (no game yet): keep what's shown
        self.assertEqual(h.speed, 150)

    def test_both_lua_bridges_report_the_speed(self):
        name = os.path.basename(self.core.SPEED_FILE)
        for lua in ("LauncherBridge.lua", "gen12_launcher.lua"):
            with open(os.path.join(self.core.LAUNCHER, "lua", lua), encoding="utf-8") as f:
                src = f.read()
            self.assertIn(name, src, lua)
            self.assertIn("client.getconfig().SpeedPercent", src, lua)
            # called from the polled frame callback, next to the command check
            self.assertRegex(src, r"pcall\(reportSpeed\)", lua)
            # written next to the commands file the launcher gives the script
            self.assertTrue(re.search(r"match\(\"\^\(\.\*\[/\\\\\]\)\"\)", src), lua)


if __name__ == "__main__":
    unittest.main()
