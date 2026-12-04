"""Puts BizHawk's windows back to normal if the launcher window dies without cleaning up (a crash or a
forced kill). The launcher starts this as a small separate process: it waits for the launcher's process to
end, then reads data/docked.json (what the launcher had borrowed) and restores those windows: title bar and
borders back, a size that fits the screen, the Lua Console visible again. The launcher's own page window is
closed. A clean exit empties docked.json first, so then there's nothing to do.

    pythonw app/watchdog.py <launcher pid>
"""
import ctypes
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from app import winutil as w  # noqa: E402

STATE = os.path.join(os.path.dirname(HERE), "data", "docked.json")
SYNCHRONIZE, INFINITE = 0x00100000, 0xFFFFFFFF


def load(pid=None):
    try:
        with open(STATE, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if pid is not None and d.get("pid") != pid:
        return None
    return d


def restore(d):
    """Restores everything recorded in `d`. Safe to run twice."""
    if not d:
        return 0
    n = 0
    for key, saved in (d.get("windows") or {}).items():
        hwnd = int(key)
        if not w.is_window(hwnd):
            continue
        style = w.get_style(hwnd)
        if style & w.WS_CAPTION:  # already has its title bar back
            continue
        l, t, r, b = w.window_rect(hwnd)
        w.restore_overlay(hwnd, tuple(saved), l, t, max(r - l, 640), max(b - t, 480))
        w.show(hwnd, True)
        n += 1
    for key in ("console",):
        h = d.get(key)
        if h and w.is_window(h):
            w.unveil(h)   # made transparent before its first show (host.hook_lua_console)
            w.normal_frame(h)
            l, t, r, b = w.window_rect(h)
            x, y, ww, hh = w.fit_on_screen(h, l, t, r - l, b - t)
            w.place(h, x, y, ww, hh)
            w.show(h, True)
    # BizHawk starts hidden when the launcher window runs (core.launch) and is shown once docked: one that never got
    # docked before the launcher died is shown here, on screen, so a run is never left invisible
    try:
        for hwnd, title in w.emuhawk_windows("emuhawk.exe"):
            if "BizHawk" in title and not w.user32.IsWindowVisible(hwnd):
                l, t, r, b = w.window_rect(hwnd)
                x, y, ww, hh = w.fit_on_screen(hwnd, l, t, max(r - l, 480), max(b - t, 360))
                w.place(hwnd, x, y, ww, hh)
                w.show(hwnd, True)
                n += 1
    except Exception:
        pass
    page = d.get("page")
    if page and w.is_window(page):
        w.close(page)
    return n


def clear():
    try:
        os.remove(STATE)
    except OSError:
        pass


def main(pid):
    k = ctypes.windll.kernel32
    h = k.OpenProcess(SYNCHRONIZE, False, pid)
    if h:
        k.WaitForSingleObject(h, INFINITE)
        k.CloseHandle(h)
    d = load(pid)
    if d:
        restore(d)
        clear()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        main(int(sys.argv[1]))
