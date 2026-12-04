"""QA probe for the Ironmon all-in-one window (read-only Win32 queries + screen capture).

    python qa\\probe.py            list the Ironmon-related windows, z-order and invariant checks
    python qa\\probe.py shot NAME  also save a full-desktop screenshot to qa\\shots\\NAME.png

It never moves, activates or changes any window; scenarios.py does that.
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import struct
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, "shots")
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)      # real pixels, like the launcher (it is per-monitor aware)
except Exception:
    pass
user32, kernel32, gdi32 = ctypes.windll.user32, ctypes.windll.kernel32, ctypes.windll.gdi32
user32.GetWindow.restype = wt.HWND
user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
user32.GetAncestor.restype = wt.HWND
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
EnumProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
GW_HWNDNEXT, GW_OWNER, GA_ROOT = 2, 4, 2
WS_EX_TOPMOST, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x8, 0x80, 0x08000000
WS_CHILD, WS_POPUP, WS_CAPTION = 0x40000000, 0x80000000, 0x00C00000


def text(h):
    n = user32.GetWindowTextLengthW(h)
    b = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(h, b, n + 1)
    return b.value


def cls(h):
    b = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(h, b, 256)
    return b.value


def exe_of(h):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    ph = kernel32.OpenProcess(0x1000, False, pid.value)
    if not ph:
        return pid.value, ""
    try:
        b = ctypes.create_unicode_buffer(1024)
        n = wt.DWORD(1024)
        kernel32.QueryFullProcessImageNameW(ph, 0, b, ctypes.byref(n))
        return pid.value, os.path.basename(b.value)
    finally:
        kernel32.CloseHandle(ph)


def rect(h):
    r = wt.RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def cloaked(h):
    v = ctypes.c_int(0)
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(h, 14, ctypes.byref(v), 4)
    except Exception:
        pass
    return bool(v.value)


def z_order():
    """Visible top-level windows, front to back."""
    out = []
    h = user32.GetTopWindow(None)
    while h:
        if user32.IsWindowVisible(h) and not cloaked(h):
            out.append(h)
        h = user32.GetWindow(h, GW_HWNDNEXT)
    return out


def info(h, z):
    pid, exe = exe_of(h)
    ex = user32.GetWindowLongW(h, -20) & 0xFFFFFFFF
    st = user32.GetWindowLongW(h, -16) & 0xFFFFFFFF
    return {"hwnd": h, "title": text(h), "class": cls(h), "exe": exe, "pid": pid,
            "z": z.index(h) if h in z else None, "visible": bool(user32.IsWindowVisible(h)),
            "iconic": bool(user32.IsIconic(h)), "topmost": bool(ex & WS_EX_TOPMOST),
            "toolwindow": bool(ex & WS_EX_TOOLWINDOW), "caption": bool(st & WS_CAPTION), "child": bool(st & WS_CHILD),
            "owner": user32.GetWindow(h, GW_OWNER) or None, "rect": rect(h), "cloaked": cloaked(h)}


def all_top(visible_only=False):
    hs = []
    cb = EnumProc(lambda h, _: hs.append(h) or True)
    user32.EnumWindows(cb, 0)
    return [h for h in hs if not visible_only or user32.IsWindowVisible(h)]


def ironmon_windows():
    """{'host', 'page', 'game', 'console', 'seam', 'others': [...]} best guesses by exe and title."""
    z = z_order()
    found = {"host": None, "panel": None, "page": None, "game": None, "console": None, "seam": None, "emuhawk_other": [], "python_other": []}
    for h in all_top():
        pid, exe = exe_of(h)
        e = exe.lower()
        t = text(h)
        if e in ("python.exe", "pythonw.exe"):
            if t == "Ironmon divider":
                found["seam"] = h
            elif cls(h) == "TkTopLevel" and user32.IsWindowVisible(h) and (
                    user32.GetWindowLongW(h, -20) & 0x88 or user32.GetWindow(h, 4)):
                found["panel"] = h  # the rules quick-panel (an owned, topmost or tool Tk window), not the host
            elif cls(h) == "TkTopLevel" and (t == "Ironmon" or t.endswith("Ironmon")):
                if found["host"] is None or (not user32.IsWindowVisible(found["host"]) and user32.IsWindowVisible(h)):
                    found["host"] = h
            elif user32.IsWindowVisible(h) and t != "QA cover window":
                found["python_other"].append(h)
        elif e == "emuhawk.exe":
            if "Lua Console" in t:
                found["console"] = h
            elif "BizHawk" in t and found["game"] is None:
                found["game"] = h
            elif t or user32.IsWindowVisible(h):
                found["emuhawk_other"].append(h)
        elif e == "msedge.exe" and "Ironmon" in t and found["page"] is None:
            found["page"] = h
    return found, z


WS_EX_APPWINDOW = 0x40000


def on_taskbar(h):
    """The shell's rule: visible, not cloaked, and either WS_EX_APPWINDOW or (no owner and not a tool window)."""
    if not user32.IsWindowVisible(h) or cloaked(h):
        return False
    ex = user32.GetWindowLongW(h, -20) & 0xFFFFFFFF
    if ex & WS_EX_APPWINDOW:
        return True
    return not user32.GetWindow(h, GW_OWNER) and not (ex & WS_EX_TOOLWINDOW)


def taskbar_buttons(found):
    """Taskbar buttons that belong to the app: its host, page, BizHawk, console, divider and other windows."""
    hs = [found[k] for k in ("host", "page", "game", "console", "seam") if found[k]] + found["emuhawk_other"] + found["python_other"]
    return [h for h in dict.fromkeys(hs) if user32.GetAncestor(h, GA_ROOT) == h and on_taskbar(h)]


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def checks(found, z):
    """Invariants the window behaviour should keep. Returns [(ok, name, detail)]."""
    res = []
    host, game, console = found["host"], found["game"], found["console"]
    fg = user32.GetForegroundWindow()
    fg_root = user32.GetAncestor(fg, GA_ROOT) if fg else None
    if not host:
        return [(None, "host", "Ironmon window not found")]
    hi = info(host, z)
    for name, h in (("game", game), ("console", console)):
        if not h:
            continue
        i = info(h, z)
        res.append((not i["topmost"], f"{name} not topmost", f"exstyle topmost={i['topmost']}"))
        if hi["iconic"]:
            res.append((not i["visible"] or i["iconic"], f"{name} hidden while Ironmon is minimized",
                        f"visible={i['visible']} iconic={i['iconic']}"))
        elif i["visible"] and i["z"] is not None and hi["z"] is not None:
            # every foreign window above the host that overlaps this one must be above it too
            bad = []
            for fz, fh in enumerate(z[:hi["z"]]):
                if fh in (host, game, console, found.get("page"), found.get("seam")) or fh in found["emuhawk_other"]:
                    continue
                fi = info(fh, z)
                if fi["topmost"] or not overlap(fi["rect"], i["rect"]):
                    continue
                if fz > i["z"]:
                    bad.append(f"{fi['exe']} '{fi['title'][:40]}'")
            res.append((not bad, f"{name} covered when Ironmon is covered",
                        "floats above: " + "; ".join(bad) if bad else "ok"))
            r, H = i["rect"], hi["rect"]
            inside = r[0] >= H[0] - 2 and r[1] >= H[1] - 2 and r[2] <= H[2] + 2 and r[3] <= H[3] + 2
            res.append((inside, f"{name} inside the Ironmon window", f"{name} {r} vs Ironmon {H}"))
    for h in found["emuhawk_other"] + found["python_other"]:
        i = info(h, z)
        if i["visible"] and not i["cloaked"]:
            res.append((False, "no stray windows", f"{i['exe']} '{i['title']}' class {i['class']} at {i['rect']}"))
    tb = taskbar_buttons(found)
    res.append((len(tb) <= 1, "one taskbar button (Q7)",
                "; ".join(f"{exe_of(h)[1]} '{text(h)[:40]}'" for h in tb) or "none"))
    res.append((None, "foreground", f"{exe_of(fg_root)[1] if fg_root else '-'} '{text(fg_root)[:50] if fg_root else ''}'"))
    return res


# ---------------------------------------------------------------- screenshot (no PIL needed)
def screenshot(path):
    SM_XV, SM_YV, SM_CXV, SM_CYV = 76, 77, 78, 79
    x, y = user32.GetSystemMetrics(SM_XV), user32.GetSystemMetrics(SM_YV)
    w, h = user32.GetSystemMetrics(SM_CXV), user32.GetSystemMetrics(SM_CYV)
    hdc = user32.GetDC(None)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mdc, bmp)
    gdi32.BitBlt(mdc, 0, 0, w, h, hdc, x, y, 0x00CC0020 | 0x40000000)   # SRCCOPY | CAPTUREBLT

    class BIH(ctypes.Structure):
        _fields_ = [("biSize", wt.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long), ("biPlanes", wt.WORD),
                    ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                    ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wt.DWORD),
                    ("biClrImportant", wt.DWORD)]
    bi = BIH(ctypes.sizeof(BIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(None, hdc)
    raw = buf.raw
    rows = []
    stride = w * 4
    for r in range(h):
        line = raw[r * stride:(r + 1) * stride]
        rgb = bytearray(w * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = line[2::4], line[1::4], line[0::4]
        rows.append(b"\x00" + bytes(rgb))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(b"".join(rows), 6)) + chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return path


def report(found, z, out=sys.stdout):
    names = {found[k]: k for k in ("host", "page", "game", "console", "seam") if found[k]}
    for h in found["emuhawk_other"]:
        names[h] = "emuhawk?"
    for h in found["python_other"]:
        names[h] = "python?"
    print("z  role      topmost iconic vis  rect                      exe / title", file=out)
    for h, role in sorted(names.items(), key=lambda kv: (info(kv[0], z)["z"] is None, info(kv[0], z)["z"] or 0)):
        i = info(h, z)
        print(f"{str(i['z']):3}{role:10}{str(i['topmost']):8}{str(i['iconic']):7}{str(i['visible']):5}{str(i['rect']):26}"
              f"{i['exe']} '{i['title'][:50]}' owner={i['owner']}", file=out)
    for ok, name, detail in checks(found, z):
        mark = "INFO" if ok is None else ("ok  " if ok else "FAIL")
        print(f"  {mark} {name}: {detail}", file=out)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    f, z = ironmon_windows()
    report(f, z)
    if len(sys.argv) > 2 and sys.argv[1] == "shot":
        print("shot:", screenshot(os.path.join(SHOTS, sys.argv[2] + ".png")))
