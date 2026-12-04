"""Real-mouse check of the custom title bar with the real host bar code: drag, double-click maximise/restore, resize from
top edge and bottom-right corner, drag-to-top snap, min button, Win+Up. Prints what happened; exit code != 0 = crash."""
import sys, ctypes, ctypes.wintypes as wt, tkinter as tk
ctypes.windll.shcore.SetProcessDpiAwareness(2)
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'Launcher'))
from app import host, skins, titlebar
u = ctypes.windll.user32
h = host.Host.__new__(host.Host)
h.root = tk.Tk()
h.root.geometry("900x300+120+120")
h.root.update_idletasks()
h.top = u.GetParent(h.root.winfo_id())
h.skin = skins.merged({"palette": "dex"})
h.C = host.chrome_colours(h.skin)
h.popped, h.game, h.fullscreen, h.tab, h.page_tab, h.cap = False, None, False, "play", "play", "Emerald · Kaizo"
h.page = None


class CV:
    errors_unseen = 0


h.console_view = CV()
h.build_bar()
tk.Frame(h.root, bg="#111").pack(fill="both", expand=True)
h.root.bind("<Configure>", lambda e: None)
h.root.update()
h.titlebar = titlebar.TitleBar(h.top, h.lid_zone, enabled=lambda: not h.fullscreen)
h.titlebar.lid(h.root.winfo_id(), h.topbar.winfo_id(), h.badge.winfo_id())
h.root.update()


def rect():
    r = wt.RECT(); u.GetWindowRect(h.top, ctypes.byref(r)); return (r.left, r.top, r.right, r.bottom)


def lidpt():
    r = wt.RECT(); u.GetWindowRect(h.lid_hwnd, ctypes.byref(r))
    return r.right - 260, r.top + 10   # in the notch, left of the buttons


steps = []


def drag(p0, p1, then, n=10):
    u.SetCursorPos(*p0); u.mouse_event(2, 0, 0, 0, 0)

    def mv(i=1):
        u.SetCursorPos(p0[0] + (p1[0] - p0[0]) * i // n, p0[1] + (p1[1] - p0[1]) * i // n)
        if i < n:
            h.root.after(25, lambda: mv(i + 1))
        else:
            u.mouse_event(4, 0, 0, 0, 0); h.root.after(400, then)
    h.root.after(60, mv)


def log(name):
    steps.append((name, rect(), bool(u.IsZoomed(h.top)), bool(u.IsIconic(h.top))))


def s1():
    log("start"); x, y = lidpt(); drag((x, y), (x + 60, y + 40), s2)


def s2():
    log("after drag"); x, y = lidpt(); u.SetCursorPos(x, y)
    for _ in range(2):
        u.mouse_event(2, 0, 0, 0, 0); u.mouse_event(4, 0, 0, 0, 0)
    h.root.after(600, s3)


def s3():
    log("after dblclick"); x, y = lidpt(); u.SetCursorPos(x, y)
    for _ in range(2):
        u.mouse_event(2, 0, 0, 0, 0); u.mouse_event(4, 0, 0, 0, 0)
    h.root.after(600, s4)


def s4():
    log("after dblclick 2"); l, t, r, b = rect(); drag((l + 400, t + 1), (l + 400, t - 40), s5)


def s5():
    log("after top-edge resize"); l, t, r, b = rect(); drag((r - 4, b - 4), (r + 40, b + 30), s6)


def s6():
    log("after corner resize"); x, y = lidpt(); drag((x, y), (x, 1), s7, n=14)


def s7():
    log("after drag to top (snap)"); h.root.update(); x0, y0, x1, y1 = h.wbtn_rects["max"]
    r = wt.RECT(); u.GetWindowRect(h.lid_hwnd, ctypes.byref(r))
    u.SetCursorPos(r.left + (x0 + x1) // 2, r.top + 10); u.mouse_event(2, 0, 0, 0, 0); u.mouse_event(4, 0, 0, 0, 0)
    h.root.after(600, s8)


def s8():
    log("after max button"); x0, y0, x1, y1 = h.wbtn_rects["min"]
    r = wt.RECT(); u.GetWindowRect(h.lid_hwnd, ctypes.byref(r))
    u.SetCursorPos(r.left + (x0 + x1) // 2, r.top + 10); u.mouse_event(2, 0, 0, 0, 0); u.mouse_event(4, 0, 0, 0, 0)
    h.root.after(600, s9)


def s9():
    log("after min button"); u.ShowWindow(h.top, 9); h.root.after(600, s10)


def s10():
    log("restored")
    for s in steps:
        print(s)
    h.root.destroy()


h.root.after(300, s1)
h.root.mainloop()
