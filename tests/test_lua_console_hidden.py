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


class GameReady(unittest.TestCase):
    """QA W1 (2026-12-04): a new BizHawk was shown and docked while it was still loading the ROM and the tracker, a
    white window with "Rewind started" for ~6 s. Now it stays hidden (the Game tab shows a loading card) until its
    Lua reports in, then it's docked and shown in one go."""
    def setUp(self):
        from app import host
        self.Host = host.Host
        self.calls = []
        self.addCleanup(lambda: os.path.exists(core.SPEED_FILE) and os.remove(core.SPEED_FILE))
        if os.path.exists(core.SPEED_FILE):
            os.remove(core.SPEED_FILE)

    def stub(self, adopted_ago=0.0):
        H, calls = self.Host, self.calls

        class Stub:
            READY_GRACE, READY_TIMEOUT = H.READY_GRACE, H.READY_TIMEOUT
            check_ready = H.check_ready
            game, popped, tab, game_ready, ready_seen = 1234, False, "game", False, None
            adopted_at = time.time() - adopted_ago

            def foreground_is_ours(self, main):
                return False

            def adopt(self, hwnd):
                calls.append(("adopt", hwnd))

            def show(self, tab, activate=True):
                calls.append(("show", tab))
        return Stub()

    def test_waits_for_the_lua_then_docks_and_shows(self):
        s = self.stub()
        s.check_ready()
        self.assertFalse(s.game_ready)
        self.assertEqual(self.calls, [])                 # nothing touches the loading BizHawk
        with open(core.SPEED_FILE, "w") as f:
            f.write("100")
        s.check_ready()
        self.assertFalse(s.game_ready)                   # a moment's grace for its first frames
        s.ready_seen -= s.READY_GRACE + 0.1
        s.check_ready()
        self.assertTrue(s.game_ready)
        self.assertEqual(self.calls, [("adopt", 1234), ("show", "game")])

    def test_shown_anyway_if_the_lua_never_reports(self):
        s = self.stub(adopted_ago=self.Host.READY_TIMEOUT + 1)
        s.check_ready()
        self.assertTrue(s.game_ready)
        self.assertEqual(self.calls, [("adopt", 1234), ("show", "game")])

    def test_popped_out_while_loading_is_left_alone(self):
        s = self.stub(adopted_ago=self.Host.READY_TIMEOUT + 1)
        s.popped = True
        s.check_ready()
        self.assertTrue(s.game_ready)
        self.assertEqual(self.calls, [])

    def test_no_onscreen_messages(self):
        self.assertIs(core.BIZHAWK_LOOK["DisplayMessages"], False)   # "Rewind started" over the first frames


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


class FocusHandover(unittest.TestCase):
    """QA round 18: a quick click on Look or a bar button, already released when forward_focus runs, handed the
    keyboard to BizHawk and could close the menu. The handover is now decided by where the pointer is."""
    def run_with(self, under, zone):
        from app import host, winutil
        H = host.Host
        TOP = 500

        class Stub:
            focus_from_outside = H.focus_from_outside
            top = TOP

            def lid_zone(self, x, y):
                return zone
        u = winutil.user32
        saved = (u.GetCursorPos, u.WindowFromPoint, u.GetAncestor)
        try:
            u.GetCursorPos = lambda p: 1
            u.WindowFromPoint = lambda p: under
            u.GetAncestor = lambda h, f: TOP if h in (TOP, 501) else 999
            return Stub().focus_from_outside()
        finally:
            u.GetCursorPos, u.WindowFromPoint, u.GetAncestor = saved

    def test_hit_test(self):
        self.assertFalse(self.run_with(501, "button"))   # a bar button / the Look menu (one of our child windows)
        self.assertFalse(self.run_with(500, None))       # our window, not the lid
        self.assertTrue(self.run_with(500, "caption"))   # the title bar's empty part
        self.assertTrue(self.run_with(777, None))        # Alt+Tab with the pointer over another app
        self.assertTrue(self.run_with(0, None))          # nothing under the pointer


if __name__ == "__main__":
    unittest.main()
