"""Small Win32 helpers (ctypes only): find windows, bring them to the front, dock them inside another window."""
import ctypes
import ctypes.wintypes as wt
import threading

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

GWL_STYLE = -16
WS_CHILD = 0x40000000
WS_POPUP = 0x80000000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_SYSMENU = 0x00080000
WS_VISIBLE = 0x10000000
SW_HIDE, SW_SHOWNORMAL, SW_SHOW, SW_RESTORE = 0, 1, 5, 9
HWND_TOPMOST, HWND_NOTOPMOST, HWND_TOP = -1, -2, 0
SWP_NOSIZE, SWP_NOMOVE, SWP_SHOWWINDOW, SWP_FRAMECHANGED, SWP_NOZORDER = 0x1, 0x2, 0x40, 0x20, 0x4
WM_CLOSE = 0x0010
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.restype = ctypes.c_long
user32.SetParent.restype = wt.HWND
user32.GetParent.restype = wt.HWND
EnumProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def _text(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def _class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _pid(hwnd):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _exe(pid):
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        kernel32.CloseHandle(h)


def top_windows(visible_only=True):
    """[(hwnd, title, class, pid, exe)] for top-level windows."""
    out = []

    def cb(hwnd, _):
        if not visible_only or user32.IsWindowVisible(hwnd):
            pid = _pid(hwnd)
            out.append((hwnd, _text(hwnd), _class(hwnd), pid, _exe(pid)))
        return True
    user32.EnumWindows(EnumProc(cb), 0)
    return out


def find_window(exe_name=None, title=None, title_contains=None, cls=None, visible_only=True):
    for hwnd, t, c, pid, exe in top_windows(visible_only):
        if exe_name and not exe.lower().endswith(exe_name.lower()):
            continue
        if title is not None and t != title:
            continue
        if title_contains and title_contains.lower() not in t.lower():
            continue
        if cls and not c.startswith(cls):
            continue
        return hwnd
    return None


def is_window(hwnd):
    return bool(hwnd) and bool(user32.IsWindow(hwnd))


def bring_to_front(hwnd):
    """Windows only lets the foreground app steal focus, so flash it topmost then normal, which always raises it."""
    if not is_window(hwnd):
        return
    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
    user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
    user32.SetForegroundWindow(hwnd)


def force_foreground(hwnd):
    """Makes `hwnd` the foreground window even while another process (BizHawk) has it: briefly joins the
    foreground thread's input queue, which Windows allows. Never topmost. Returns True if it took."""
    if not is_window(hwnd):
        return False
    fg = user32.GetForegroundWindow()
    if fg == hwnd:
        return True
    k32 = ctypes.windll.kernel32
    me = k32.GetCurrentThreadId()
    other = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = bool(other and other != me and user32.AttachThreadInput(me, other, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(me, other, False)
    return user32.GetForegroundWindow() == hwnd


def dock(hwnd, parent):
    """Turns a top-level window into a borderless child of `parent` (for good: the Edge page is never undocked).
    Returns the old style."""
    old = user32.GetWindowLongW(hwnd, GWL_STYLE)
    mask = WS_POPUP | WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU
    style = ((old & 0xFFFFFFFF) & ~mask & 0xFFFFFFFF) | WS_CHILD | WS_VISIBLE
    user32.SetWindowLongW(hwnd, GWL_STYLE, ctypes.c_long(style - 2**32 if style >= 2**31 else style))
    user32.SetParent(hwnd, parent)
    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)
    user32.ShowWindow(hwnd, SW_SHOW)
    return old


GWLP_HWNDPARENT = -8
SWP_NOACTIVATE = 0x10
SWP_NOOWNERZORDER = 0x200
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]


def _set_style(hwnd, style):
    style &= 0xFFFFFFFF
    user32.SetWindowLongW(hwnd, GWL_STYLE, ctypes.c_long(style - 2**32 if style >= 2**31 else style))


GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x80
WS_EX_APPWINDOW = 0x40000


def overlay(hwnd, owner=None):
    """Makes a window borderless and hides its taskbar button, so it can sit over our content area.
    Deliberately NOT owned by (or a child of) our window: Windows destroys owned and child windows with
    their owner, and BizHawk must survive anything that happens to the launcher. Returns what to restore."""
    old = user32.GetWindowLongW(hwnd, GWL_STYLE) & 0xFFFFFFFF
    old_ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF
    old_owner = user32.GetWindowLongPtrW(hwnd, GWLP_HWNDPARENT)
    mask = WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU
    _set_style(hwnd, (old & ~mask) | WS_POPUP)
    ex = (old_ex & ~WS_EX_APPWINDOW) | WS_EX_TOOLWINDOW
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ctypes.c_long(ex - 2**32 if ex >= 2**31 else ex))
    if owner:
        user32.SetWindowLongPtrW(hwnd, GWLP_HWNDPARENT, owner)
    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED | SWP_NOACTIVATE)
    return old, old_owner, old_ex


def keep_above(upper, lower):
    """Puts `lower` directly beneath `upper` in the stacking order without activating anything."""
    if is_window(upper) and is_window(lower):
        user32.SetWindowPos(lower, upper, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER)


def monitor_rect(hwnd):
    class MI(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]
    mon = user32.MonitorFromWindow(hwnd, 2)
    mi = MI()
    mi.cbSize = ctypes.sizeof(MI)
    user32.GetMonitorInfoW(mon, ctypes.byref(mi))
    r = mi.rcMonitor
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def get_style(hwnd):
    return user32.GetWindowLongW(hwnd, GWL_STYLE) & 0xFFFFFFFF


def set_style(hwnd, style):
    _set_style(hwnd, style)
    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED | SWP_NOACTIVATE)


def set_owner(hwnd, owner):
    if is_window(hwnd):
        user32.SetWindowLongPtrW(hwnd, GWLP_HWNDPARENT, owner or 0)


user32.MonitorFromWindow.restype = wt.HANDLE
user32.MonitorFromPoint.restype = wt.HANDLE
user32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND


def work_area(hwnd=None):
    """(left, top, right, bottom) of the usable area (no taskbar) of the monitor a window is on."""
    class MI(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]
    mon = user32.MonitorFromWindow(hwnd or 0, 2) if hwnd else user32.MonitorFromPoint(wt.POINT(0, 0), 1)
    mi = MI()
    mi.cbSize = ctypes.sizeof(MI)
    if mon and user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
        r = mi.rcWork
        return r.left, r.top, r.right, r.bottom
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def fit_on_screen(hwnd, x, y, w, h):
    """The rect, shrunk and moved so all of it (title bar included) is on the window's monitor."""
    l, t, r, b = work_area(hwnd)
    w, h = min(w, r - l - 40), min(h, b - t - 40)
    x = min(max(x, l + 20), r - w - 20)
    y = min(max(y, t + 20), b - h - 20)
    return x, y, w, h


def restore_overlay(hwnd, saved, x=120, y=80, w=1100, h=760):
    if not is_window(hwnd) or not saved:
        return
    x, y, w, h = fit_on_screen(hwnd, x, y, w, h)
    old, old_owner = saved[0], saved[1]
    _set_style(hwnd, old)
    if len(saved) > 2:
        ex = saved[2]
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ctypes.c_long(ex - 2**32 if ex >= 2**31 else ex))
    user32.SetWindowLongPtrW(hwnd, GWLP_HWNDPARENT, old_owner or 0)
    user32.SetWindowPos(hwnd, 0, x, y, w, h, SWP_NOZORDER | SWP_FRAMECHANGED | SWP_SHOWWINDOW)


def place(hwnd, x, y, w, h):
    """Screen-coordinate move without stealing focus or changing stacking."""
    if is_window(hwnd):
        user32.SetWindowPos(hwnd, 0, x, y, max(w, 1), max(h, 1), SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOOWNERZORDER)


def client_size(hwnd):
    r = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    return r.right - r.left, r.bottom - r.top


def window_rect(hwnd):
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def activate(hwnd):
    if is_window(hwnd):
        user32.SetForegroundWindow(hwnd)


def emuhawk_windows(exe_name="emuhawk.exe"):
    """All top-level EmuHawk windows, visible or not: [(hwnd, title)]."""
    return [(h, t) for h, t, c, pid, exe in top_windows(False) if exe.lower().endswith(exe_name.lower()) and t]


_clipped = {}


def clip(hwnd, w, h):
    """Shows only the top-left w x h of a window (None = whole window)."""
    if not is_window(hwnd):
        return
    key = (w, h)
    if _clipped.get(hwnd) == key:
        return
    _clipped[hwnd] = key
    if w is None:
        user32.SetWindowRgn(hwnd, None, True)
    else:
        rgn = ctypes.windll.gdi32.CreateRectRgn(0, 0, int(w), int(h))
        user32.SetWindowRgn(hwnd, rgn, True)  # the system owns the region afterwards


def move(hwnd, x, y, w, h):
    if is_window(hwnd):
        user32.MoveWindow(hwnd, x, y, max(w, 1), max(h, 1), True)


def show(hwnd, visible):
    if is_window(hwnd):
        user32.ShowWindow(hwnd, SW_SHOW if visible else SW_HIDE)


def show_async(hwnd, visible):
    """show() for another program's window that may be too busy to answer (BizHawk while its Lua starts): posted,
    never waited on, so the launcher's own window keeps painting."""
    if is_window(hwnd):
        user32.ShowWindowAsync(ctypes.c_void_p(hwnd), SW_SHOW if visible else SW_HIDE)


def close(hwnd):
    if is_window(hwnd):
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)


def set_app_id(app_id):
    """Own taskbar icon/group instead of Python's."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


# ---------------------------------------------------------------- reading another app's controls
# Used for BizHawk's Lua Console: its output box is a RichEdit and its status line a static label, so the
# launcher can read them and draw its own themed console instead of showing the WinForms one.
WM_GETTEXT, WM_GETTEXTLENGTH, WM_SETTEXT = 0x000D, 0x000E, 0x000C
WM_KEYDOWN, WM_KEYUP, VK_RETURN = 0x0100, 0x0101, 0x0D
SMTO_ABORTIFHUNG = 0x0002
user32.SendMessageTimeoutW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, wt.UINT, wt.UINT, ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t


def children(hwnd):
    """[(hwnd, class, width, height)] for every descendant control."""
    out = []

    def cb(h, _):
        r = wt.RECT()
        user32.GetWindowRect(h, ctypes.byref(r))
        out.append((h, _class(h), r.right - r.left, r.bottom - r.top))
        return True
    if is_window(hwnd):
        user32.EnumChildWindows(hwnd, EnumProc(cb), 0)
    return out


def _send(hwnd, msg, wp, lp, timeout=300):
    res = ctypes.c_size_t(0)
    ok = user32.SendMessageTimeoutW(hwnd, msg, wp, lp, SMTO_ABORTIFHUNG, timeout, ctypes.byref(res))
    return res.value if ok else None


def text_length(hwnd):
    """Length of a control's text, or None if the window doesn't answer (hung, closed)."""
    return _send(hwnd, WM_GETTEXTLENGTH, 0, 0) if is_window(hwnd) else None


def control_text(hwnd, limit=2_000_000):
    """The text of a control in another process (WM_GETTEXT copies it across), or None."""
    n = text_length(hwnd)
    if n is None:
        return None
    n = min(n, limit)
    buf = ctypes.create_unicode_buffer(n + 1)
    got = _send(hwnd, WM_GETTEXT, n + 1, ctypes.addressof(buf), timeout=1000)
    return None if got is None else buf.value


def set_control_text(hwnd, text):
    buf = ctypes.create_unicode_buffer(text)
    return _send(hwnd, WM_SETTEXT, 0, ctypes.addressof(buf)) is not None


def press_enter(hwnd):
    """Sends Enter to a control (WinForms raises KeyDown from the posted message)."""
    if is_window(hwnd):
        user32.PostMessageW(hwnd, WM_KEYDOWN, VK_RETURN, 0x001C0001)
        user32.PostMessageW(hwnd, WM_KEYUP, VK_RETURN, 0xC01C0001)


GW_HWNDPREV = 3
WS_EX_TOPMOST = 0x00000008
user32.GetWindow.restype = wt.HWND
user32.GetWindow.argtypes = [wt.HWND, wt.UINT]


def is_topmost(hwnd):
    return bool(is_window(hwnd) and user32.GetWindowLongW(hwnd, -20) & WS_EX_TOPMOST)


def pin_above(upper, lower):
    """Puts `upper` directly above `lower` in the stacking order, activating nothing and never making it
    topmost. If another app's window is above `lower`, `upper` ends up beneath that window too, so a
    'glued' window is covered whenever its host is."""
    if not (is_window(upper) and is_window(lower)):
        return
    if is_topmost(upper):
        user32.SetWindowPos(upper, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    prev = user32.GetWindow(lower, GW_HWNDPREV)
    if prev == upper:
        return
    # inserting after a topmost window would make `upper` topmost: go to the top of the normal band instead
    after = prev if prev and not is_topmost(prev) else HWND_TOP
    user32.SetWindowPos(upper, after, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER)


def normal_frame(hwnd):
    """Gives a borderless window (one a crashed launcher left as an overlay) its title bar, borders and
    taskbar button back, without moving or showing it."""
    if not is_window(hwnd) or get_style(hwnd) & WS_CAPTION:
        return False
    style = (get_style(hwnd) & ~WS_POPUP) | 0x00CF0000  # WS_OVERLAPPEDWINDOW
    ex = (user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
    _set_style(hwnd, style)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ctypes.c_long(ex - 2**32 if ex >= 2**31 else ex))
    user32.SetWindowLongPtrW(hwnd, GWLP_HWNDPARENT, 0)
    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED | SWP_NOACTIVATE)
    return True


def monitors():
    """[(monitor rect, work-area rect)] of every screen, in physical pixels: rects are (left, top, right, bottom)."""
    class MI(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]
    out = []
    PROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)

    def each(hmon, hdc, rc, lp):
        mi = MI()
        mi.cbSize = ctypes.sizeof(MI)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            m, k = mi.rcMonitor, mi.rcWork
            out.append(((m.left, m.top, m.right, m.bottom), (k.left, k.top, k.right, k.bottom)))
        return True
    user32.EnumDisplayMonitors(None, None, PROC(each), 0)
    return out


def hidden_corner(width, height, screens=None):
    """A top-left point that is still inside a screen's work area (BizHawk only restores a tool window's saved
    position when its corner is on a screen) but puts a width x height window all but one pixel off every screen:
    the bottom-right corner of the screen with nothing to its right and below."""
    screens = screens if screens is not None else monitors()
    best = None
    for _, (l, t, r, b) in screens:
        x, y = r - 1, b - 1
        seen = 0
        for (ml, mt, mr, mb), _ in screens:
            ox = max(0, min(x + width, mr) - max(x, ml))
            oy = max(0, min(y + height, mb) - max(y, mt))
            seen += ox * oy
        if best is None or seen < best[0]:
            best = (seen, x, y)
    return (best[1], best[2]) if best else (0, 0)


_WINEVENTPROC = ctypes.WINFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_long,
                                   ctypes.c_long, ctypes.c_uint32, ctypes.c_uint32)
_hooks = []   # (hook handle, callback): the callbacks must outlive the hooks


def hide_when_shown(title_part, exe_name, skip=lambda: False):
    """Hides any other process's top-level window whose title has title_part and whose program is exe_name, the
    moment it's shown. See when_shown."""
    return when_shown(title_part, exe_name, lambda hwnd: user32.ShowWindowAsync(ctypes.c_void_p(hwnd), 0), skip)


WS_EX_LAYERED = 0x00080000


def veil(hwnd):
    """Makes a window fully transparent (layered, alpha 0) so that even if it's shown, nothing is seen. Win32 only."""
    ex = user32.GetWindowLongPtrW(hwnd, -20)
    if not ex & WS_EX_LAYERED:
        user32.SetWindowLongPtrW(hwnd, -20, ex | WS_EX_LAYERED)
    user32.SetLayeredWindowAttributes(ctypes.c_void_p(hwnd), 0, 0, 2)   # LWA_ALPHA, alpha 0


def unveil(hwnd):
    """Undoes veil: an ordinary, opaque window again."""
    ex = user32.GetWindowLongPtrW(hwnd, -20)
    if ex & WS_EX_LAYERED:
        user32.SetLayeredWindowAttributes(ctypes.c_void_p(hwnd), 0, 255, 2)
        user32.SetWindowLongPtrW(hwnd, -20, ex & ~WS_EX_LAYERED)


EVENT_CREATE, EVENT_SHOW, EVENT_NAMECHANGE = 0x8000, 0x8002, 0x800C


def on_events(exe_name, action, events=(EVENT_CREATE, EVENT_SHOW, EVENT_NAMECHANGE)):
    """Runs action(event, hwnd, title) for those WinEvents on any other process's top-level window from exe_name,
    shown or not, on a hook thread of its own (like when_shown). action must be Win32 only."""
    exe_name = exe_name.lower()
    buf = ctypes.create_unicode_buffer(256)

    def on_event(hook, event, hwnd, obj, child, thread, when):
        try:
            if obj != 0 or not hwnd or user32.GetAncestor(ctypes.c_void_p(hwnd), 2) != hwnd:
                return
            if not _exe(_pid(hwnd)).lower().endswith(exe_name):
                return
            user32.GetWindowTextW(ctypes.c_void_p(hwnd), buf, 256)
            action(event, hwnd, buf.value)
        except Exception:
            pass
    return _hook_thread(list(events), on_event, "events")


def _hook_thread(events, callback, name):
    set_hook = ctypes.windll.user32.SetWinEventHook
    set_hook.restype = ctypes.c_void_p
    set_hook.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, _WINEVENTPROC, ctypes.c_uint32,
                         ctypes.c_uint32, ctypes.c_uint32]
    ready, ok = threading.Event(), []

    def run():
        proc = _WINEVENTPROC(callback)
        hs = [set_hook(e, e, None, proc, 0, 0, 0x0002) for e in events]   # WINEVENT_OUTOFCONTEXT|SKIPOWNPROCESS
        for x in hs:
            if x:
                _hooks.append((x, proc))
        ok.append(all(hs))
        ready.set()
        if not any(hs):
            return
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
    threading.Thread(target=run, daemon=True, name=f"hook-{name}").start()
    ready.wait(3)
    return bool(ok and ok[0])


def park_offscreen(hwnd):
    """Moves a window far off screen without waiting on its program (SWP_ASYNCWINDOWPOS). Win32 only: safe inside
    a WinEvent callback."""
    user32.SetWindowPos(ctypes.c_void_p(hwnd), None, -32000, -32000, 0, 0,
                        0x0001 | 0x0004 | 0x0010 | 0x4000)   # NOSIZE | NOZORDER | NOACTIVATE | ASYNCWINDOWPOS


def when_shown(title_part, exe_name, action, skip=lambda: False):
    """Runs action(hwnd) on any other process's top-level window whose title has title_part and whose program is
    exe_name, the moment it's shown (an EVENT_OBJECT_SHOW WinEvent hook). The hook lives on its own thread with its own message
    loop, so a busy Tk loop (docking the game, drawing a page) can't delay it: on the Tk thread the console stayed
    up for ~2 s in the live check. The callback is Win32 only and must stay that way: a Tk call from inside it
    would crash the launcher (see titlebar.py), and so must action. Actions use the async Win32 calls
    (ShowWindowAsync, SWP_ASYNCWINDOWPOS), so a BizHawk that's busy loading can't block the hook either. Returns
    True when the hooks are in place.

    BizHawk shows its tool windows before it titles them (live check 2026-12-04: the Lua Console appears as
    "(will take value from WindowTitle/...)" and becomes "Lua Console" ~90 ms later), so the title is also
    watched (EVENT_OBJECT_NAMECHANGE): a visible window that takes the name is hidden then."""
    exe_name = exe_name.lower()
    buf = ctypes.create_unicode_buffer(256)

    def on_show(hook, event, hwnd, obj, child, thread, when):
        try:
            if obj != 0 or not hwnd or skip():   # OBJID_WINDOW only
                return
            if event == 0x800C and not user32.IsWindowVisible(ctypes.c_void_p(hwnd)):   # renamed while hidden
                return
            if user32.GetAncestor(ctypes.c_void_p(hwnd), 2) != hwnd:   # GA_ROOT: top-level windows only
                return
            user32.GetWindowTextW(ctypes.c_void_p(hwnd), buf, 256)
            if title_part not in buf.value or not _exe(_pid(hwnd)).lower().endswith(exe_name):
                return
            action(hwnd)
        except Exception:
            pass
    set_hook = ctypes.windll.user32.SetWinEventHook
    set_hook.restype = ctypes.c_void_p
    set_hook.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, _WINEVENTPROC, ctypes.c_uint32,
                         ctypes.c_uint32, ctypes.c_uint32]
    ready, ok = threading.Event(), []

    def run():
        proc = _WINEVENTPROC(on_show)
        # EVENT_OBJECT_SHOW and EVENT_OBJECT_NAMECHANGE, every process and thread,
        # WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS: delivered to this thread's message loop
        h = set_hook(0x8002, 0x8002, None, proc, 0, 0, 0x0002)
        h2 = set_hook(0x800C, 0x800C, None, proc, 0, 0, 0x0002)
        for x in (h, h2):
            if x:
                _hooks.append((x, proc))
        ok.append(bool(h and h2))
        ready.set()
        if not (h or h2):
            return
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
    threading.Thread(target=run, daemon=True, name=f"hide-{title_part}").start()
    ready.wait(3)
    return bool(ok and ok[0])
