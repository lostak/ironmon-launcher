"""Watch for windows that flash up: every visible top-level window that appears while this runs, with how long it
stayed visible. Read-only: it never touches, focuses or clicks a window.
    python qa\\flash_watch.py SECONDS [--all]
By default it reports only windows whose title or class look like BizHawk, Lua, Java, a console or the launcher's
own helpers; --all lists every new window. Polls every 15 ms, so even a 1-frame flash is usually caught."""
import ctypes
import sys
import time
from ctypes import wintypes

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
psapi = ctypes.windll.psapi
EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
WATCH = ("lua", "console", "bizhawk", "emuhawk", "java", "cmd", "python", "tk", "ironmon", "randomizer", "conhost")


def text(h):
    b = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(h, b, 256)
    return b.value


def cls(h):
    b = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(h, b, 256)
    return b.value


def exe(h):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    hp = kernel32.OpenProcess(0x1000, False, pid.value)
    if not hp:
        return "?"
    b = ctypes.create_unicode_buffer(260)
    n = wintypes.DWORD(260)
    kernel32.QueryFullProcessImageNameW(hp, 0, b, ctypes.byref(n))
    kernel32.CloseHandle(hp)
    return b.value.rsplit("\\", 1)[-1]


def visible():
    out = {}

    def cb(h, _):
        if user32.IsWindowVisible(h):
            r = wintypes.RECT()
            user32.GetWindowRect(h, ctypes.byref(r))
            if r.right - r.left > 1 and r.bottom - r.top > 1:
                out[h] = (r.left, r.top, r.right, r.bottom)
        return True
    user32.EnumWindows(EnumProc(cb), 0)
    return out


def main(seconds, show_all):
    start = time.time()
    before = set(visible())
    seen = {}  # hwnd -> [first, last, title, class, exe, rect]
    while time.time() - start < seconds:
        now = time.time()
        for h, rect in visible().items():
            if h in before:
                continue
            if h not in seen:
                seen[h] = [now, now, text(h), cls(h), exe(h), rect]
            else:
                seen[h][1] = now
                if not seen[h][2]:
                    seen[h][2] = text(h)
        time.sleep(0.015)
    for h, (a, b, t, c, e, r) in sorted(seen.items(), key=lambda kv: kv[1][0]):
        key = f"{t} {c} {e}".lower()
        if show_all or any(w in key for w in WATCH):
            print(f"+{a - start:6.2f}s  visible {1000 * (b - a) + 15:6.0f} ms  {e:16} {c:28} {t!r}  {r}")
    print(f"{len(seen)} new windows in {seconds}s")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 30, "--all" in sys.argv)
