"""Watchdog (app/watchdog.py): after the launcher dies, the BizHawk windows it borrowed are restored from docked.json.
Every Win32 call and the process handle are faked, and STATE points at a temp folder, so no real window or process is touched."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
# app.winutil needs ctypes.windll as soon as it is imported. Every test here swaps it for FakeW, so off Windows (the
# hosted CI) an empty stand-in is enough to import the watchdog; it is taken out again for the other test files.
_stub = sys.platform != "win32" and "app.winutil" not in sys.modules
if _stub:
    import types
    import app
    sys.modules["app.winutil"] = app.winutil = types.ModuleType("app.winutil")
from app import watchdog  # noqa: E402
if _stub:
    del sys.modules["app.winutil"], app.winutil

BORDERLESS = 0x80000000          # WS_POPUP, no WS_CAPTION
SAVED = [BORDERLESS, 0x1234, 0x5678]
KERNEL_CALLS = ("OpenProcess", "WaitForSingleObject", "CloseHandle")
DATA = {"pid": 4242, "windows": {"1001": SAVED}, "page": 2002, "console": 3003}


class FakeUser32:
    def __init__(self, w):
        self.w = w
        self.visible = set()

    def IsWindowVisible(self, h):
        self.w.calls.append(("IsWindowVisible", h))
        return h in self.visible


class FakeW:
    """Stands in for app.winutil. Every call is recorded in `calls`."""
    WS_CAPTION = 0x00C00000

    def __init__(self, calls=None):
        self.calls = [] if calls is None else calls
        self.alive = set()
        self.styles = {}
        self.rects = {}
        self.emu = []
        self.emu_error = None
        self.user32 = FakeUser32(self)

    def _rec(self, *args):
        self.calls.append(args)

    def is_window(self, h):
        self._rec("is_window", h)
        return h in self.alive

    def get_style(self, h):
        self._rec("get_style", h)
        return self.styles.get(h, 0)

    def window_rect(self, h):
        self._rec("window_rect", h)
        return self.rects[h]

    def restore_overlay(self, h, saved, x, y, w, h2):
        self._rec("restore_overlay", h, saved, x, y, w, h2)
        self.styles[h] = saved[0] | self.WS_CAPTION   # a real restore brings the title bar back

    def show(self, h, visible):
        self._rec("show", h, visible)

    def unveil(self, h):
        self._rec("unveil", h)

    def normal_frame(self, h):
        self._rec("normal_frame", h)

    def fit_on_screen(self, h, x, y, w, h2):
        self._rec("fit_on_screen", h, x, y, w, h2)
        return (10, 20, w, h2)

    def place(self, h, x, y, w, h2):
        self._rec("place", h, x, y, w, h2)

    def close(self, h):
        self._rec("close", h)

    def emuhawk_windows(self, exe_name):
        self._rec("emuhawk_windows", exe_name)
        if self.emu_error:
            raise self.emu_error
        return list(self.emu)


class FakeKernel:
    """Stands in for ctypes.windll.kernel32. Records into the same list as the fake winutil, so order can be checked."""
    def __init__(self, calls, handle=77):
        self.calls = calls
        self.handle = handle

    def OpenProcess(self, access, inherit, pid):
        self.calls.append(("OpenProcess", access, inherit, pid))
        return self.handle

    def WaitForSingleObject(self, h, timeout):
        self.calls.append(("WaitForSingleObject", h, timeout))
        return 0

    def CloseHandle(self, h):
        self.calls.append(("CloseHandle", h))


class FakeWindll:
    def __init__(self, kernel32):
        self.kernel32 = kernel32


class FakeCtypes:
    """Stands in for the ctypes module: only windll.kernel32 is used by watchdog.main."""
    def __init__(self, kernel32):
        self.windll = FakeWindll(kernel32)


class WatchdogCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.state = os.path.join(folder, "docked.json")
        self.w = FakeW()
        for name, value in (("STATE", self.state), ("w", self.w)):
            p = mock.patch.object(watchdog, name, value)
            p.start()
            self.addCleanup(p.stop)

    def write_state(self, data):
        with open(self.state, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def calls(self, name):
        return [c for c in self.w.calls if c[0] == name]

    def borderless(self, hwnd=1001, rect=(100, 50, 400, 250)):
        self.w.alive.add(hwnd)
        self.w.styles[hwnd] = BORDERLESS
        self.w.rects[hwnd] = rect


class Load(WatchdogCase):
    def test_a_missing_file_gives_none(self):
        self.assertIsNone(watchdog.load())

    def test_invalid_json_gives_none(self):
        with open(self.state, "w", encoding="utf-8") as f:
            f.write("{not json")
        self.assertIsNone(watchdog.load())

    def test_a_valid_file_gives_the_dict_when_no_pid_is_asked(self):
        self.write_state(DATA)
        self.assertEqual(watchdog.load(), DATA)

    def test_the_matching_pid_gives_the_dict(self):
        self.write_state(DATA)
        self.assertEqual(watchdog.load(pid=4242), DATA)

    def test_another_pid_gives_none(self):
        self.write_state(DATA)
        self.assertIsNone(watchdog.load(pid=1))


class Restore(WatchdogCase):
    def test_nothing_to_restore_does_nothing(self):
        self.assertEqual(watchdog.restore(None), 0)
        self.assertEqual(watchdog.restore({}), 0)
        self.assertEqual(self.w.calls, [])

    def test_a_borderless_window_gets_its_frame_back_at_least_640_by_480(self):
        self.borderless(rect=(100, 50, 400, 250))
        n = watchdog.restore({"windows": {"1001": SAVED}})
        self.assertEqual(self.calls("restore_overlay"),
                         [("restore_overlay", 1001, (BORDERLESS, 0x1234, 0x5678), 100, 50, 640, 480)])
        self.assertIn(("show", 1001, True), self.w.calls)
        self.assertEqual(n, 1)

    def test_a_big_window_keeps_its_own_size(self):
        self.borderless(rect=(0, 0, 1000, 900))
        watchdog.restore({"windows": {"1001": SAVED}})
        self.assertEqual(self.calls("restore_overlay"),
                         [("restore_overlay", 1001, (BORDERLESS, 0x1234, 0x5678), 0, 0, 1000, 900)])

    def test_a_window_that_already_has_its_title_bar_is_skipped(self):
        self.borderless()
        self.w.styles[1001] = BORDERLESS | FakeW.WS_CAPTION
        self.assertEqual(watchdog.restore({"windows": {"1001": SAVED}}), 0)
        self.assertEqual(self.calls("restore_overlay"), [])
        self.assertEqual(self.calls("show"), [])

    def test_a_dead_window_is_skipped(self):
        self.borderless()
        self.w.alive.discard(1001)
        self.assertEqual(watchdog.restore({"windows": {"1001": SAVED}}), 0)
        self.assertEqual(self.calls("window_rect"), [])
        self.assertEqual(self.calls("restore_overlay"), [])

    def test_a_live_console_is_unveiled_placed_and_shown_but_not_counted(self):
        self.w.alive.add(3003)
        self.w.rects[3003] = (5, 6, 805, 606)
        n = watchdog.restore({"console": 3003})
        self.assertEqual(self.w.calls, [
            ("is_window", 3003),
            ("unveil", 3003),
            ("normal_frame", 3003),
            ("window_rect", 3003),
            ("fit_on_screen", 3003, 5, 6, 800, 600),
            ("place", 3003, 10, 20, 800, 600),
            ("show", 3003, True),
            ("emuhawk_windows", "emuhawk.exe"),
        ])
        self.assertEqual(n, 0)

    def test_a_dead_console_is_not_touched(self):
        self.assertEqual(watchdog.restore({"console": 3003}), 0)
        self.assertEqual(self.calls("unveil"), [])
        self.assertEqual(self.calls("place"), [])
        self.assertEqual(self.calls("show"), [])

    def test_a_hidden_bizhawk_window_is_shown_on_screen_and_counted(self):
        self.w.emu = [(5005, "BizHawk"), (6006, "Lua Console")]
        self.w.rects[5005] = (0, 0, 300, 200)
        n = watchdog.restore({"pid": 4242})
        self.assertEqual(self.calls("fit_on_screen"), [("fit_on_screen", 5005, 0, 0, 480, 360)])
        self.assertEqual(self.calls("place"), [("place", 5005, 10, 20, 480, 360)])
        self.assertEqual(self.calls("show"), [("show", 5005, True)])
        self.assertEqual(n, 1)
        self.assertEqual([c for c in self.w.calls if 6006 in c[1:]], [], "the Lua Console window was touched")

    def test_a_visible_bizhawk_window_is_left_alone(self):
        self.w.emu = [(5005, "BizHawk")]
        self.w.user32.visible.add(5005)
        self.w.rects[5005] = (0, 0, 300, 200)
        self.assertEqual(watchdog.restore({"pid": 4242}), 0)
        self.assertEqual(self.calls("fit_on_screen"), [])
        self.assertEqual(self.calls("show"), [])

    def test_an_error_while_looking_for_bizhawk_does_not_stop_the_restore(self):
        self.borderless()
        self.w.alive.add(2002)
        self.w.emu_error = RuntimeError("enum failed")
        n = watchdog.restore({"windows": {"1001": SAVED}, "page": 2002})
        self.assertEqual(n, 1)
        self.assertEqual(len(self.calls("restore_overlay")), 1)
        self.assertEqual(self.calls("close"), [("close", 2002)])

    def test_a_live_launcher_page_is_closed(self):
        self.w.alive.add(2002)
        watchdog.restore({"page": 2002})
        self.assertEqual(self.calls("close"), [("close", 2002)])

    def test_a_dead_launcher_page_is_not_closed(self):
        watchdog.restore({"page": 2002})
        self.assertEqual(self.calls("close"), [])

    def test_running_twice_restores_once(self):
        self.borderless()
        d = {"windows": {"1001": SAVED}}
        self.assertEqual(watchdog.restore(d), 1)
        self.assertEqual(watchdog.restore(d), 0)
        self.assertEqual(len(self.calls("restore_overlay")), 1)


class Clear(WatchdogCase):
    def test_removes_the_state_file(self):
        self.write_state(DATA)
        watchdog.clear()
        self.assertFalse(os.path.exists(self.state))

    def test_clearing_twice_is_fine(self):
        watchdog.clear()
        watchdog.clear()
        self.assertFalse(os.path.exists(self.state))


class Main(WatchdogCase):
    def setUp(self):
        super().setUp()
        self.kernel = FakeKernel(self.w.calls)
        p = mock.patch.object(watchdog, "ctypes", FakeCtypes(self.kernel))
        p.start()
        self.addCleanup(p.stop)

    def test_waits_for_the_launcher_then_restores_and_clears(self):
        self.write_state(DATA)
        self.borderless()
        watchdog.main(4242)
        self.assertEqual(self.w.calls[:3], [
            ("OpenProcess", 0x00100000, False, 4242),
            ("WaitForSingleObject", 77, 0xFFFFFFFF),
            ("CloseHandle", 77),
        ])
        restores = [i for i, c in enumerate(self.w.calls) if c[0] == "restore_overlay"]
        self.assertEqual(len(restores), 1)
        self.assertGreater(restores[0], 2, "restored before the launcher ended")
        self.assertEqual(self.calls("restore_overlay"),
                         [("restore_overlay", 1001, (BORDERLESS, 0x1234, 0x5678), 100, 50, 640, 480)])
        self.assertFalse(os.path.exists(self.state))

    def test_a_different_pid_restores_nothing_and_keeps_the_file(self):
        self.write_state(DATA)
        self.borderless()
        watchdog.main(9999)
        self.assertEqual(self.w.calls[0], ("OpenProcess", 0x00100000, False, 9999))
        self.assertEqual(self.calls("restore_overlay"), [])
        self.assertTrue(os.path.exists(self.state))

    def test_a_process_already_gone_skips_the_wait_but_still_restores_and_clears(self):
        self.kernel.handle = 0
        self.write_state(DATA)
        self.borderless()
        watchdog.main(4242)
        self.assertEqual([c for c in self.w.calls if c[0] in KERNEL_CALLS],
                         [("OpenProcess", 0x00100000, False, 4242)])
        self.assertEqual(len(self.calls("restore_overlay")), 1)
        self.assertFalse(os.path.exists(self.state))

    def test_no_docked_file_does_nothing(self):
        watchdog.main(4242)
        self.assertEqual(self.w.calls, [
            ("OpenProcess", 0x00100000, False, 4242),
            ("WaitForSingleObject", 77, 0xFFFFFFFF),
            ("CloseHandle", 77),
        ])
        self.assertFalse(os.path.exists(self.state))


if __name__ == "__main__":
    unittest.main()
