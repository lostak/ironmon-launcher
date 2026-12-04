"""BizHawk's Lua Console must never be seen (the owner, 2026-12-04: "I don't want to see anything else pop up - even
if it quickly closes itself").

Two layers: core.hide_lua_console saves the console's position at the screen's bottom-right pixel (so BizHawk opens
it off screen), and winutil.hide_when_shown hides it the moment it's shown. The hook test opens a real window called
"Lua Console" in another process and checks it's hidden within a few milliseconds of appearing."""
import json
import os
import subprocess
import sys
import time
import unittest

import sandbox

box = sandbox.get()
core = box.core
from app import winutil as w  # noqa: E402

CHILD = r'''
import tkinter as tk, sys
r = tk.Tk(); r.title("Lua Console"); r.geometry("300x200-6000-6000")  # off screen: tests never flash a window at the player
r.after(1500, r.destroy); r.mainloop()
'''


class HiddenCorner(unittest.TestCase):
    def test_one_screen(self):
        x, y = w.hidden_corner(1229, 634, [((0, 0, 1920, 1080), (0, 0, 1920, 1040))])
        self.assertEqual((x, y), (1919, 1039))   # inside the work area (BizHawk restores it), the rest off screen

    def test_two_screens_side_by_side(self):
        screens = [((0, 0, 1920, 1080), (0, 0, 1920, 1040)), ((1920, 0, 3840, 1080), (1920, 0, 3840, 1040))]
        self.assertEqual(w.hidden_corner(800, 600, screens), (3839, 1039))   # the right-hand one

    def test_config_written(self):
        cfg = {"CommonToolSettings": {core.LUA_CONSOLE_TOOL: {"_wndx": 76, "_wndy": 66, "Width": 1229, "Height": 634,
                                                              "SaveWindowPosition": False}}}
        self.assertTrue(core.hide_lua_console(cfg))
        lua = cfg["CommonToolSettings"][core.LUA_CONSOLE_TOOL]
        x, y = w.hidden_corner(1229, 634)
        self.assertEqual((lua["_wndx"], lua["_wndy"], lua["SaveWindowPosition"]), (x, y, True))
        self.assertFalse(core.hide_lua_console(cfg))   # already there: no rewrite
        fresh = {}
        self.assertTrue(core.hide_lua_console(fresh))   # a BizHawk that never opened its console yet
        self.assertIn(core.LUA_CONSOLE_TOOL, fresh["CommonToolSettings"])


@unittest.skipIf(os.environ.get("IRONMON_FAST"), "IRONMON_FAST")
class Hook(unittest.TestCase):
    def test_hidden_as_it_appears(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        exe = os.path.basename(sys.executable)
        self.assertTrue(w.hide_when_shown("Lua Console", exe))
        child = subprocess.Popen([sys.executable, "-c", CHILD])
        seen = None
        hidden_after = None
        t0 = time.time()
        while time.time() - t0 < 8 and child.poll() is None:
            root.update()   # pumps messages: the hook's events arrive here
            for h, title, *_ in w.top_windows(False):
                if title == "Lua Console" and w._pid(h) == child.pid:
                    if seen is None:
                        seen = time.time()
                    if not w.user32.IsWindowVisible(h) and hidden_after is None:
                        hidden_after = time.time() - seen
            if hidden_after is not None:
                break
            time.sleep(0.002)
        child.kill()
        root.destroy()
        self.assertIsNotNone(seen, "the test window never appeared")
        self.assertIsNotNone(hidden_after, "the window stayed visible")
        self.assertLess(hidden_after, 0.05)


if __name__ == "__main__":
    unittest.main()
