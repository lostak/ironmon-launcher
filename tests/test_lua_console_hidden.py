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
# BizHawk's way: shown first with a placeholder title, named "Lua Console" a moment later
CHILD_RENAMED = r'''
import tkinter as tk, sys
r = tk.Tk(); r.title("(will take value from WindowTitle/WindowTitleStatic)"); r.geometry("300x200-6000-6000")
r.after(300, lambda: r.title("Lua Console")); r.after(1800, r.destroy); r.mainloop()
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


class GameWindow(unittest.TestCase):
    """BizHawk's own window never pops up either (live check 2026-12-04): with the launcher window running it opens at
    the dock spot and starts hidden (STARTUPINFO SW_HIDE); the Game tab shows it once it's docked."""
    def setUp(self):
        self.addCleanup(setattr, core, "GAME_SPOT", core.GAME_SPOT)

    def test_opens_at_the_dock_spot_only_with_the_window(self):
        cfg = {"MainWindowPosition": "73, 134", "MainWindowSize": "480, 320"}
        core.GAME_SPOT = None
        self.assertFalse(core.park_main_window(cfg))   # no launcher window: BizHawk opens where it was
        core.GAME_SPOT = (300, 200)
        self.assertTrue(core.park_main_window(cfg))
        self.assertEqual((cfg["MainWindowPosition"], cfg["SaveWindowPosition"]), ("300, 200", True))
        self.assertFalse(core.park_main_window(cfg))

    def test_console_frame_is_past_the_screen_edge(self):
        # the visible frame starts ~7 px right of the window's corner (Windows 10/11 invisible borders): the corner
        # point is the last pixel of the work area, so not one pixel of the frame is on screen
        x, y = w.hidden_corner(1229, 634, [((0, 0, 1366, 768), (0, 0, 1366, 720))])
        self.assertEqual((x, y), (1365, 719))


@unittest.skipIf(os.environ.get("IRONMON_FAST"), "IRONMON_FAST")
class Hook(unittest.TestCase):
    def test_hidden_as_it_appears(self):
        self.check(CHILD)

    def test_hidden_when_named_after_showing(self):
        self.check(CHILD_RENAMED)

    def check(self, code):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        exe = os.path.basename(sys.executable)
        self.assertTrue(w.hide_when_shown("Lua Console", exe))
        child = subprocess.Popen([sys.executable, "-c", code])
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
