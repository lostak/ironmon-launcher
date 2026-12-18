"""The custom title bar (app/titlebar.py + host.lid_zone / paint_window_buttons).

Regression (2026-12-04): clicking the top bar killed the launcher (pythonw fast-fail 0xc0000409, BizHawk went with
it). The hit-test window procedure asked Tk where the bar was (winfo_*) while Tk was itself in the middle of
dispatching a Windows message; a nested tkinter call clears tkinter's saved thread state, and the next Tk callback
then aborts the whole process. The window procedure must never call into Tk.

Each case runs in a child process, because the failure mode is the process dying."""
import os
import subprocess
import sys
import textwrap
import unittest

LAUNCHER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Launcher")

CHILD = textwrap.dedent(r'''
    import sys, ctypes, ctypes.wintypes as wt, tkinter as tk
    sys.path.insert(0, sys.argv[1])
    from app import host, skins, titlebar, winutil as w
    u = ctypes.windll.user32
    h = host.Host.__new__(host.Host)
    h.root = tk.Tk()
    h.root.geometry("900x300+40+40")
    h.root.attributes("-alpha", 0.01)
    h.root.update_idletasks()
    h.top = u.GetParent(h.root.winfo_id())
    h.skin = skins.merged({"palette": "dex"})
    h.C = host.chrome_colours(h.skin)
    h.popped, h.game, h.fullscreen, h.tab, h.page_tab, h.cap = False, None, False, "play", "play", ""
    class CV: errors_unseen = 0
    h.console_view = CV()
    h.build_bar()
    h.root.update()
    h.titlebar = titlebar.TitleBar(h.top, h.lid_zone, enabled=lambda: not h.fullscreen)
    h.titlebar.lid(h.root.winfo_id(), h.topbar.winfo_id(), h.badge.winfo_id())
    h.root.update()
    results = {}

    def lp(x, y):
        return ((y & 0xFFFF) << 16) | (x & 0xFFFF)

    def probe():
        # runs inside Tk's event dispatch, like a real mouse move or click over the bar
        r = wt.RECT(); u.GetWindowRect(h.topbar.winfo_id(), ctypes.byref(r))
        bar = h.topbar.winfo_id()
        results["lid"] = u.SendMessageW(bar, 0x84, 0, lp(r.left + 300, r.top + 10))
        results["top_lid"] = u.SendMessageW(h.top, 0x84, 0, lp(r.left + 300, r.top + 10))
        bx0, by0, bx1, by1 = h.wbtn_rects["close"]
        results["close"] = u.SendMessageW(bar, 0x84, 0, lp(r.left + (bx0 + bx1) // 2, r.top + 10))
        results["edge"] = u.SendMessageW(h.top, 0x84, 0, lp(r.left + 300, r.top + 1))
        results["close_edge"] = u.SendMessageW(h.top, 0x84, 0, lp(r.left + (bx0 + bx1) // 2, r.top + 1))
        results["close_edge_child"] = u.SendMessageW(bar, 0x84, 0, lp(r.left + (bx0 + bx1) // 2, r.top + 1))
        h.root.after(300, after_probe)

    def after_probe():
        # the hit test must not touch Tk at all: with the bar's Tk object made poisonous it still answers
        class Poison:
            def __getattr__(self, name):
                raise AssertionError("window procedure called Tk: topbar." + name)
        real, h.topbar = h.topbar, Poison()
        r = wt.RECT(); u.GetWindowRect(h.lid_hwnd, ctypes.byref(r))
        results["no_tk"] = h.titlebar.hit(r.left + 300, r.top + 10)
        h.topbar = real
        h.fullscreen = True
        results["fs"] = h.lid_zone(10, 10)
        print("RESULTS", results, flush=True)
        h.root.destroy()

    h.root.after(100, probe)
    h.root.mainloop()
''')


@unittest.skipUnless(sys.platform == "win32", "Windows title bar (win32 APIs)")
class TitleBarTest(unittest.TestCase):
    def test_hit_test_inside_tk_dispatch_does_not_crash(self):
        p = subprocess.run([sys.executable, "-c", CHILD, LAUNCHER], capture_output=True, text=True, timeout=60, encoding="utf-8", errors="replace")
        self.assertEqual(p.returncode, 0, p.stderr[-2000:])
        line = next((l for l in p.stdout.splitlines() if l.startswith("RESULTS")), "")
        self.assertTrue(line, p.stdout + p.stderr)
        res = eval(line[len("RESULTS"):])
        self.assertEqual(res["lid"], -1)        # the lid's own window hands the point to the host...
        self.assertEqual(res["top_lid"], 2)     # ...which calls it caption: drag, double-click, snap
        self.assertEqual(res["close"], 1)       # the drawn buttons stay clickable
        self.assertEqual(res["edge"], 12)       # the top edge resizes
        self.assertEqual(res["close_edge"], 12)  # above the window buttons too (QA T1)...
        self.assertEqual(res["close_edge_child"], -1)  # ...even where the bar's own window is under the mouse
        self.assertIsNone(res["fs"])            # nothing to drag in game fullscreen
        self.assertEqual(res["no_tk"], 2)       # answered without calling Tk (the crash)

    @unittest.skipUnless(os.environ.get("IRONMON_UI_TESTS"), "moves the real mouse: set IRONMON_UI_TESTS=1")
    def test_real_mouse(self):
        """Drags, double-clicks, resizes, snaps and presses the drawn buttons with the real mouse (the crash needed a
        real drag: Tk runs Python callbacks inside Windows' move loop). Before the fix this process aborted."""
        p = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "ui_titlebar_mouse.py")],
                           capture_output=True, text=True, timeout=90, encoding="utf-8", errors="replace")
        self.assertEqual(p.returncode, 0, p.stderr[-2000:])
        steps = {l.split("'")[1]: l for l in p.stdout.splitlines() if l.startswith("(")}
        self.assertIn("True", steps["after dblclick"])
        self.assertIn("True", steps["after drag to top (snap)"])
        self.assertIn("True, False)", steps["after dblclick"])
        self.assertIn("False, True)", steps["after min button"])


if __name__ == "__main__":
    unittest.main()
