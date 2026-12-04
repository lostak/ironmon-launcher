"""The launcher draws its own title bar: the Pokedex lid at the top of the window IS the title bar, so there's no
separate native caption above it (the owner: "where the colour change is actually angled on the window box").

How: the host window keeps its normal frame styles (WS_CAPTION, WS_THICKFRAME, min/max boxes), so Windows still gives
it a taskbar button, Aero snap, edge resizing, the shadow and the minimise/maximise animations. Its window procedure
is subclassed:
  * WM_NCCALCSIZE: the client area starts at the window's top edge, so the caption Windows would draw is gone (the
    side and bottom borders stay; on Windows 11 they are invisible resize zones).
  * WM_NCHITTEST: the top few px resize; the empty parts of the lid say HTCAPTION, so dragging, double-click to
    maximise, snapping (drag to an edge, Win+arrows) and the right-click system menu all behave like a real caption.
The lid is made of Tk child windows (a canvas and the badge canvas) that would otherwise answer "client" to the hit
test, so those are subclassed too and answer HTTRANSPARENT where the host would say caption, which hands the
question to the window underneath (the host).
Minimise, maximise and close are drawn by host.py in the lid's dark notch, top right."""
import ctypes
import ctypes.wintypes as wt

user32 = ctypes.windll.user32

WM_NCCALCSIZE, WM_NCHITTEST, WM_NCDESTROY = 0x0083, 0x0084, 0x0082
HTTRANSPARENT, HTCLIENT, HTCAPTION = -1, 1, 2
HTTOP, HTTOPLEFT, HTTOPRIGHT = 12, 13, 14
GWLP_WNDPROC = -4
SM_CYFRAME, SM_CXPADDEDBORDER = 33, 92
SWP_FRAMECHANGED = 0x20

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
user32.CallWindowProcW.restype = LRESULT
user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.GetSystemMetricsForDpi.restype = ctypes.c_int
user32.GetDpiForWindow.restype = wt.UINT


class NCCALCSIZE_PARAMS(ctypes.Structure):
    _fields_ = [("rgrc", wt.RECT * 3), ("lppos", ctypes.c_void_p)]


def _pt(lp):
    x, y = lp & 0xFFFF, (lp >> 16) & 0xFFFF
    return (x - 0x10000 if x & 0x8000 else x), (y - 0x10000 if y & 0x8000 else y)


def _frame_y(hwnd):
    """The resize border Windows hangs above a maximised window's screen top (it would cut our lid otherwise)."""
    try:
        dpi = user32.GetDpiForWindow(hwnd) or 96
        return user32.GetSystemMetricsForDpi(SM_CYFRAME, dpi) + user32.GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi)
    except Exception:
        return user32.GetSystemMetrics(SM_CYFRAME) + user32.GetSystemMetrics(SM_CXPADDEDBORDER)


class TitleBar:
    """Install once the window exists. `zone(x, y)` (screen px) says what a point of the lid is: "caption", "button"
    or None; `enabled()` is False in game fullscreen (no frame, no caption, nothing to drag)."""

    def __init__(self, top, zone, enabled=lambda: True, grip=6):
        self.top, self.zone, self.enabled, self.grip = top, zone, enabled, grip
        self.procs = {}   # hwnd -> (our callback, the old proc); the callbacks must stay referenced
        self._hook(top, self._top_proc)
        user32.SetWindowPos(top, 0, 0, 0, 0, 0, 0x1 | 0x2 | 0x4 | 0x10 | SWP_FRAMECHANGED)

    def _hook(self, hwnd, fn):
        if not hwnd or hwnd in self.procs:
            return
        cb = WNDPROC(lambda h, m, wp, lp: fn(h, m, wp, lp))
        old = user32.SetWindowLongPtrW(hwnd, GWLP_WNDPROC, ctypes.cast(cb, ctypes.c_void_p).value)
        self.procs[hwnd] = (cb, old)

    def lid(self, *hwnds):
        """Tk child windows that make up the lid: their empty parts belong to the title bar."""
        for h in hwnds:
            self._hook(h, self._child_proc)

    def _old(self, h, m, wp, lp):
        return user32.CallWindowProcW(self.procs[h][1], h, m, wp, lp)

    def hit(self, x, y):
        """What the host window would answer for a screen point inside it (HTCLIENT where it's just content)."""
        if not self.enabled():
            return HTCLIENT
        try:
            z = self.zone(x, y)
        except Exception:
            z = None
        r = wt.RECT()
        user32.GetWindowRect(self.top, ctypes.byref(r))
        zoomed = bool(user32.IsZoomed(self.top))
        if z == "button" and (zoomed or y >= r.top + self.grip):
            return HTCLIENT   # maximised, min/max/close reach the screen's top edge, like Windows' own
        if not zoomed and y < r.top + self.grip:   # otherwise the top edge resizes, above the buttons too (QA T1)
            if x < r.left + self.grip * 2:
                return HTTOPLEFT
            if x >= r.right - self.grip * 2:
                return HTTOPRIGHT
            return HTTOP
        return HTCAPTION if z == "caption" else HTCLIENT

    def _top_proc(self, h, m, wp, lp):
        try:
            if m == WM_NCCALCSIZE and wp and self.enabled():
                p = ctypes.cast(lp, ctypes.POINTER(NCCALCSIZE_PARAMS)).contents
                top = p.rgrc[0].top
                res = self._old(h, m, wp, lp)          # Windows works out the side and bottom borders...
                p.rgrc[0].top = top + (_frame_y(h) if user32.IsZoomed(h) else 0)  # ...but no caption on top
                return res
            if m == WM_NCHITTEST:
                res = self._old(h, m, wp, lp)
                if res == HTCLIENT:
                    return self.hit(*_pt(lp))
                return res
            if m == WM_NCDESTROY:
                cb, old = self.procs.pop(h)
                user32.SetWindowLongPtrW(h, GWLP_WNDPROC, old)
                self._dead = cb   # keep it alive until this message returns
                return user32.CallWindowProcW(old, h, m, wp, lp)
        except Exception:
            pass
        return self._old(h, m, wp, lp)

    def _child_proc(self, h, m, wp, lp):
        try:
            if m == WM_NCHITTEST and self.hit(*_pt(lp)) != HTCLIENT:
                return HTTRANSPARENT
            if m == WM_NCDESTROY:
                cb, old = self.procs.pop(h)
                user32.SetWindowLongPtrW(h, GWLP_WNDPROC, old)
                self._dead = cb
                return user32.CallWindowProcW(old, h, m, wp, lp)
        except Exception:
            pass
        return self._old(h, m, wp, lp)

    def refresh(self):
        """Re-runs WM_NCCALCSIZE (after the frame styles change, e.g. leaving fullscreen)."""
        user32.SetWindowPos(self.top, 0, 0, 0, 0, 0, 0x1 | 0x2 | 0x4 | 0x10 | SWP_FRAMECHANGED)
