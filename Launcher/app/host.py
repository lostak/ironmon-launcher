"""The all-in-one window.

One native window titled "Ironmon" with three tabs:
  Launcher  the launcher page (the Edge app window, docked inside as a true child)
  Game      BizHawk with the tracker
  Console   BizHawk's Lua Console (tracker messages and errors)

Two strategies, one per kind of window:
  - The launcher page (Edge) is a true child (SetParent, winutil.dock): it only shows HTML, and as a child it moves,
    hides and closes with this window for free.
  - BizHawk's windows are *overlaid*, not re-parented: borderless, unowned, and kept exactly over the content area and
    just above this window (pin_above). That way they keep normal keyboard focus (a child window loses game input),
    and if this window ever dies BizHawk keeps running instead of going down with it.
If anything about docking fails, the windows simply stay separate.
"""
import ctypes
import json
import os
import sys
import threading
import time
import tkinter as tk

from . import core, pixfont, skins, winutil as w

TITLE = os.environ.get("IRONMON_TITLE") or "Ironmon"
PAGE_BORDER, PAGE_CAPTION = 7, 30  # Edge app-window frame, in 96-dpi pixels
ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
# One tab bar for everything: the launcher page's own tabs (its header is hidden inside this window) plus
# the game and its console. Page tabs all show the page and tell it which of its tabs to show.
TABS = (("play", "Play"), ("game", "Game"), ("console", "Console"), ("log", "Attempt log"), ("stats", "Stats"),
        ("mods", "Mods"), ("help", "Help"))
PAGE_TABS = {"play", "log", "stats", "mods", "help"}
MONO = "Consolas"  # becomes Cascadia Mono when Windows has it (checked once Tk is up)
FRAME = 7  # the red shell frame round every tab, in px
RULES_VK = 0xC0  # the ` key (left of 1): opens the Rules panel. BizHawk binds nothing to it, nor do the game keys


def _exe_of(hwnd):
    try:
        return w._exe(w._pid(hwnd)).lower()
    except Exception:
        return ""


def dpi_aware():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            core.note_error("host.dpi_aware")


def _lum(c):
    h = c.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def chrome_colours(skin):
    """Window chrome (tab bar, toolbar) colours derived from the Game tab palette. Palettes with a 'shell'
    colour (Dex, Capsule) paint the bars as the device body."""
    shell = skin.get("shell")
    bar = shell or skins.shade(skin["bg"], -0.35)
    fg = skin.get("shellink") or (skin["ink"] if _lum(skin["ink"]) - _lum(bar) > 0.35 else skins.shade(skin["panel"], 0.6))
    muted = skin.get("shellmute") or (skin["mute"] if _lum(skin["mute"]) - _lum(bar) > 0.25 else skins.shade(fg, -0.35))
    line = skins.shade(bar, -0.45) if shell else skins.shade(skin["panel"], 0.12)
    return {"bg": skin["bg"], "bar": bar, "line": line, "fg": fg, "muted": muted,
            "accent": skin["accent"], "onaccent": skin["bg"] if _lum(skin["accent"]) > 0.45 else "#ffffff",
            "alert": skin["accent"] if shell else "#ff6b6b",
            "blue": skin.get("blue") or "#4d86f0", "shadow": skins.shade(bar, -0.7)}


class Host:
    def __init__(self, page_title, open_page, on_tick=None):
        self.page_title = page_title
        self.open_page = open_page
        self.on_tick = on_tick
        self.page = None        # docked Edge hwnd (child)
        self.game = None        # BizHawk main window (overlay)
        self.console = None     # BizHawk's Lua Console (hidden; the Console tab shows our own view of it)
        self.native_console = False  # the user asked for BizHawk's own console window
        self.cap = ""           # 'Emerald · Kaizo · Attempt 3' while a game runs
        self.saved = {}         # hwnd -> (style, owner) to restore
        self.owned = set()      # other EmuHawk windows (tracker dialogs) kept above this window
        self.aspect = None      # BizHawk's own width/height when it opened (game + tracker panel)
        self.game_aspect = 1.5
        self.placed = None      # BizHawk's client size right after we last placed it
        self.fullscreen = False
        self.hide_tracker = False
        self.popped = False     # the user chose to keep the game in its own window
        self.tab = "launcher"
        self.page_tab = "play"  # which of the launcher page's tabs it shows
        self.started = time.time()
        self.speed = 100
        self.skin_saved = self._state().get("skin") or {}
        self.skin = skins.merged(self.skin_saved)
        self.C = chrome_colours(self.skin)
        try:
            core.save_ui_theme(self.skin, only_if_changed=True)
        except Exception:
            core.note_error("host.__init__")
        self.seam = None        # thin window covering the line between the game and the tracker panel

        w.set_app_id("Ironmon.Launcher")
        dpi_aware()
        self.root = tk.Tk()
        global MONO
        try:
            import tkinter.font as tkfont
            if "Cascadia Mono" in tkfont.families(self.root):
                MONO = "Cascadia Mono"
        except Exception:
            core.note_error("host.__init__")
        self.root.title(TITLE)
        try:
            self.root.iconbitmap(default=os.path.join(ASSETS, "icon.ico"))
        except Exception:
            core.note_error("host.__init__")
        self.root.configure(bg=self.C["bar"])
        # fit the usable screen (not under the taskbar): Tk's size is the inside, so leave room for the
        # title bar and borders (about 40 px at 100% scaling, more on high-DPI screens)
        l, t, r, b = w.work_area()
        k = self.root.winfo_fpixels("1i") / 96
        frame_w, frame_h = round(16 * k), round(40 * k)
        ww = min(1400, r - l - frame_w - 20)
        wh = min(940, b - t - frame_h - 10)
        self.root.geometry(f"{ww}x{wh}+{l + (r - l - ww - frame_w) // 2}+{t + max(0, (b - t - wh - frame_h) // 2)}")
        self.root.minsize(820, 560)
        self.root.update_idletasks()
        self.top = w.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        try:  # dark title bar to match the app
            v = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(self.top, 20, ctypes.byref(v), ctypes.sizeof(v))
        except Exception:
            core.note_error("host.__init__")
        self.paint_caption()

        self.build_bar()
        self.body = tk.Frame(self.root, bg=self.C["bg"])
        # a thin frame of the shell colour (the window's own background) round every tab's content
        self.body.pack(side="top", fill="both", expand=True, padx=FRAME, pady=(0, FRAME))
        self.build_stage()
        from .luaconsole import ConsoleView
        try:
            log = os.path.join(core.DATA, "lua_output.log")
        except Exception:
            log = None
        self.console_view = ConsoleView(self.body, self.console_colours(), log, on_native=self.toggle_native_console)
        self.placeholder = tk.Label(self.body, text="Opening the launcher...", bg=self.C["bg"], fg=self.C["muted"], font=(MONO, 12), justify="center")
        self.placeholder.place(relx=0.5, rely=0.5, anchor="center")
        self.placeholder.bind("<Button-1>", lambda e: self.toggle_native_console(False) if self.tab == "console" and self.native_console else None)
        self.body.bind("<Configure>", lambda e: self.layout())
        self.root.bind("<Configure>", lambda e: self.layout())
        self.root.bind("<Map>", lambda e: self.root.after(50, self.show_current))
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Escape>", lambda e: self.toggle_fullscreen(False) if self.fullscreen else None)
        # Ctrl+1..7 are read in poll_keys (QA V3): a Tk binding only fires while Tk itself has the keyboard, not while
        # the docked page or BizHawk does, so the same keys did different things depending on what had focus.
        self.paint_tabs()

    # ------------------------------------------------------------ chrome
    def build_bar(self):
        bar = self.topbar = tk.Frame(self.root, bg=self.C["bar"], height=56)
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)
        self.topline = tk.Frame(self.root, bg=self.C["line"], height=1)
        self.topline.pack(side="top", fill="x")
        # the device badge: a lens and three lights, then the name in the launcher's pixel font
        self.badge = tk.Canvas(bar, width=44, height=48, bg=self.C["bar"], highlightthickness=0, bd=0)
        self.badge.pack(side="left", padx=(8, 0))
        self.wordmark = tk.Label(bar, bg=self.C["bar"], bd=0)
        self.wordmark.pack(side="left", padx=(2, 14))
        self.paint_badge()
        self.tabs = {}
        for key, label in TABS:
            f = tk.Frame(bar, bg=self.C["bar"])
            f.pack(side="left", padx=(6, 0), pady=10)
            lab = tk.Label(f, bg=self.C["bar"], bd=0, cursor="hand2")
            lab.pack(side="top", fill="both", expand=True, ipadx=10, ipady=7)  # Tk ignores padx on image labels
            lab.pix = label.upper()
            line = tk.Frame(f, bg=self.C["bar"], height=3)
            line.pack(side="bottom", fill="x")
            for wdg in (f, lab):
                wdg.bind("<Button-1>", lambda e, k=key: self.pick(k))
                wdg.bind("<Enter>", lambda e, l=lab, k=key: self.tab_hover(l, k))
                wdg.bind("<Leave>", lambda e: self.paint_tabs())
            self.tabs[key] = (lab, line)
        self.actions = tk.Frame(bar, bg=self.C["bar"])
        self.actions.pack(side="right", padx=8)
        self.popout = self.action("Pop out", self.toggle_popout)
        self.full = self.action("Game fullscreen  F11", self.toggle_fullscreen)
        self.rules_btn = self.action("Rules  `", self.toggle_rules)
        self.status = tk.Label(bar, text="", bg=self.C["bar"], fg=self.C["muted"], padx=10, font=(MONO, 9))
        self.status.pack(side="right")

    # ------------------------------------------------------------ game stage (frame + toolbar)
    def _state(self):
        try:
            return core.state()
        except Exception:
            return {}

    def _save_skin(self):
        try:
            st = core.state()
            st["skin"] = self.skin_saved
            core.save_state(st)
        except Exception:
            core.note_error("host._save_skin")

    def recolour(self, old, new):
        """Swaps every chrome colour on every widget from the old palette to the new one."""
        swap = {old[k].lower(): new[k] for k in old if old[k].lower() != new[k].lower()}

        def walk(wdg):
            for opt in ("bg", "fg", "activebackground"):
                try:
                    v = str(wdg.cget(opt)).lower()
                except tk.TclError:
                    continue
                if v in swap:
                    wdg.configure(**{opt: swap[v]})
            for ch in wdg.winfo_children():
                walk(ch)
        walk(self.root)

    def build_stage(self):
        self.stage = tk.Frame(self.body, bg=self.C["bg"])
        self.canvas = tk.Canvas(self.stage, bg=self.C["bg"], highlightthickness=0, bd=0)
        self.canvas.pack(side="top", fill="both", expand=True)
        tb = self.toolbar = tk.Frame(self.stage, bg=self.C["bar"], height=46)
        tb.pack(side="bottom", fill="x")
        tb.pack_propagate(False)
        self.toolline = tk.Frame(self.stage, bg=self.C["line"], height=1)
        self.toolline.pack(side="bottom", fill="x")
        self.speed_label = tk.Label(tb, bg=self.C["bar"])
        self.speed_label.pack(side="left", padx=(14, 6))
        self.speed_buttons = {}
        for pct, label in ((50, "1/2X"), (100, "1X"), (200, "2X"), (300, "3X"), (400, "4X"), (800, "8X"), (6400, "MAX")):
            b = tk.Label(tb, bg=self.C["bar"], bd=0, cursor="hand2")
            b.pix = label
            b.pack(side="left", padx=3, pady=9, ipadx=8, ipady=5)
            b.bind("<Button-1>", lambda e, p=pct: self.set_speed(p))
            self.speed_buttons[pct] = b
        self.hint = tk.Label(tb, text="Tab fast-fwd · -/= speed · right-click menu",
                             bg=self.C["bar"], fg=self.C["muted"], font=(MONO, 9), padx=14, anchor="w")
        self.tracker_btn = tk.Label(tb, text="Tracker: on", bg=self.C["bar"], fg=self.C["muted"], padx=10, font=(MONO, 9), cursor="hand2")
        self.tracker_btn.bind("<Button-1>", lambda e: self.toggle_tracker())
        fs = tk.Label(tb, text="Fullscreen", bg=self.C["bar"], fg=self.C["muted"], padx=10, font=(MONO, 9), cursor="hand2")
        fs.bind("<Button-1>", lambda e: self.toggle_fullscreen())
        skin_btn = tk.Label(tb, text="Look ▾", bg=self.C["bar"], fg=self.C["fg"], padx=14, pady=5, font=(MONO, 10, "bold"), cursor="hand2")
        skin_btn.pack(side="right", padx=8)
        skin_btn.bind("<Button-1>", lambda e: self.skin_menu(e))
        fs.pack(side="right")
        self.tracker_btn.pack(side="right")
        rb = tk.Label(tb, text="Rules  `", bg=self.C["bar"], fg=self.C["fg"], padx=10, font=(MONO, 9, "bold"), cursor="hand2")
        rb.pack(side="right")
        rb.bind("<Button-1>", lambda e: self.toggle_rules())
        shot = tk.Label(tb, text="Screenshot", bg=self.C["bar"], fg=self.C["muted"], padx=10, font=(MONO, 9), cursor="hand2")
        shot.pack(side="right")
        shot.bind("<Button-1>", lambda e: self.command("screenshot"))
        # packed last, so it only gets the room the buttons leave (and is cut, never drawn under them) (QA Q12)
        self.hint.pack(side="left", fill="x", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.layout())
        self.paint_speed()

    def caption(self):
        return self.cap

    def update_title(self):
        """While a game runs the window (and taskbar) title is the game and mode, e.g. 'Emerald · Kaizo · Attempt 3'."""
        self.cap = self.read_caption() if self.game else ""
        title = f"{self.cap}  —  {TITLE}" if self.cap else TITLE
        if self.root.title() != title:
            self.root.title(title)

    def read_caption(self):
        """e.g. 'Emerald · Kaizo · Attempt 4' for the frame's header."""
        try:
            from . import catalog
            last = core.state().get("last") or {}
            g, r = last.get("game"), last.get("ruleset")
            if not g or not r:
                return ""
            run = last.get("run")
            n = core.attempts_count(g, catalog.with_run(r, run))
            label = core.run_label(g, catalog.with_run(r, run)) if run else ""
            return (f"{catalog.GAME[g]['name']}  ·  {catalog.ruleset_name(r)}" + (f"  ·  {label}" if label else "")
                    + (f"  ·  Attempt {n}" if n else ""))
        except Exception:
            return ""

    def command(self, cmd, arg=""):
        try:
            core.send_bizhawk_command(cmd, arg)
        except Exception:
            core.note_error("host.command")

    def set_speed(self, pct):
        self.speed = pct
        self.command("speed", pct)
        self.paint_speed()
        if self.game:
            w.activate(self.game)

    def paint_speed(self):
        self.speed_label.configure(image=pixfont.image("SPEED", self.C["muted"], 2))
        for pct, b in self.speed_buttons.items():
            on = pct == self.speed
            b.configure(bg=self.C["accent"] if on else self.C["shadow"],
                        image=pixfont.image(b.pix, self.C["onaccent"] if on else self.C["fg"], 2))

    def console_colours(self):
        """The Console tab is a plain dark screen: the shell colour stays on the window frame only."""
        sk = self.skin
        return dict(self.C, bar=sk["well"], line=skins.shade(sk["panel"], 0.12), fg=sk["ink"], muted=sk["mute"])

    def paint_badge(self):
        """The Iron Dex logo, then 'IRONMON' in the pixel font, in the current palette."""
        c, C = self.badge, self.C
        c.delete("all")
        c.configure(bg=C["bar"])
        if not getattr(self, "logo", None):
            try:
                self.logo = tk.PhotoImage(file=os.path.join(ASSETS, "logo-36.png"))
            except Exception:
                self.logo = None
        if self.logo:
            c.create_image(22, 24, image=self.logo)
        word = C["fg"] if self.skin.get("shell") and _lum(C["bar"]) < 0.5 else C["accent"]
        self.wordmark.configure(image=pixfont.image("IRONMON", word, 3, shadow=C["shadow"]))

    def paint_caption(self):
        """Windows 11 title bar in the shell colour (ignored on older Windows)."""
        try:
            def ref(hexc):
                h = hexc.lstrip("#")
                return ctypes.c_int(int(h[4:6] + h[2:4] + h[0:2], 16))
            for attr, col in ((35, self.C["bar"]), (36, self.C["fg"]), (34, self.C["bar"])):
                v = ref(col)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(self.top, attr, ctypes.byref(v), ctypes.sizeof(v))
        except Exception:
            core.note_error("host.paint_caption")

    def tab_hover(self, lab, k):
        if not self.tab_on(k):
            lab.configure(image=pixfont.image(lab.pix, self.C["fg"], 2))

    def skin_menu(self, e):
        m = tk.Menu(self.root, tearoff=0, bg=self.C["bar"], fg=self.C["fg"], activebackground=self.C["accent"],
                    activeforeground=self.C["onaccent"], bd=0, font=(MONO, 10))
        pal = tk.StringVar(value=self.skin["palette"])
        sty = tk.StringVar(value=self.skin["style"])
        m.add_command(label="PALETTE", state="disabled")
        for key, p in skins.PALETTES.items():
            m.add_radiobutton(label="   " + p["name"], variable=pal, value=key, command=lambda k=key: self.set_skin(palette=k))
        m.add_separator()
        m.add_command(label="FRAME", state="disabled")
        for key, label in skins.STYLES.items():
            m.add_radiobutton(label="   " + label, variable=sty, value=key, command=lambda k=key: self.set_skin(style=k))
        m.add_separator()
        m.add_command(label="CUSTOM COLOURS", state="disabled")
        for key, label in (("accent", "Accent"), ("panel", "Panel"), ("well", "Screen surround"), ("bg", "Background"), ("ink", "Text")):
            m.add_command(label=f"   {label}...", command=lambda k=key: self.pick_colour(k))
        m.add_command(label="   Reset to palette", command=lambda: self.set_skin(palette=self.skin["palette"]))
        m.tk_popup(e.x_root, e.y_root)

    def pick_colour(self, key):
        from tkinter import colorchooser
        c = colorchooser.askcolor(color=self.skin[key], parent=self.root, title="Pick a colour")
        if c and c[1]:
            self.set_skin(**{key: c[1]})

    def set_skin(self, **kw):
        custom = dict(self.skin_saved.get("custom") or {})
        if "palette" in kw:
            custom = {}  # picking a palette starts from its own colours
        for k in skins.COLOUR_KEYS:
            if k in kw:
                custom[k] = kw.pop(k)
        self.skin_saved.update(kw)
        self.skin_saved["custom"] = custom
        self.skin = skins.merged(self.skin_saved)
        old, self.C = self.C, chrome_colours(self.skin)
        self.recolour(old, self.C)
        self.console_view.restyle(self.console_colours())
        self.root.configure(bg=self.C["bar"])
        self.paint_badge()
        self.paint_caption()
        self._save_skin()
        self.paint_tabs()
        self.paint_speed()
        self.layout()
        try:
            core.save_ui_theme(self.skin)
        except Exception:
            core.note_error("host.set_skin")

    def ensure_seam(self):
        if self.seam is None:
            self.seam = tk.Toplevel(self.root)
            self.seam.title("Ironmon divider")
            self.seam.overrideredirect(True)
            self.seam.withdraw()
            self.seam_owner = None
        return self.seam

    def place_seam(self, rect):
        """Covers the line between the game and the tracker panel with a strip of the frame colour.
        The strip is owned by BizHawk's window so it always sits on top of it."""
        try:
            if not rect or not self.game or self.popped or self.tab != "game":
                if self.seam is not None:
                    self.seam.withdraw()
                return
            seam = self.ensure_seam()
            seam.configure(bg=self.skin["well"])
            x, y, sw, sh = rect
            if seam.geometry() != f"{sw}x{sh}+{x}+{y}":
                seam.geometry(f"{sw}x{sh}+{x}+{y}")
            hwnd = w.user32.GetParent(seam.winfo_id()) or seam.winfo_id()
            self.seam_hwnd = hwnd
            if seam.state() != "normal":
                # deiconify raises the window above every app, so only when it was hidden, and then put it
                # straight back where it belongs: just above the game, which is just above this window
                seam.deiconify()
                w.pin_above(self.game, self.top)
            w.pin_above(hwnd, self.game)
        except tk.TclError:
            self.seam = None

    def action(self, text, fn):
        b = tk.Label(self.actions, text=text, bg=self.C["bar"], fg=self.C["muted"], padx=10, pady=4, font=(MONO, 9), cursor="hand2")
        b.bind("<Button-1>", lambda e: fn())
        b.bind("<Enter>", lambda e: b.configure(fg=self.C["fg"]))
        b.bind("<Leave>", lambda e: b.configure(fg=self.C["muted"]))
        b.pack(side="right")
        return b

    def tab_on(self, k):
        if k in PAGE_TABS:
            return self.tab == "launcher" and k == self.page_tab
        return k == self.tab

    def pick(self, k):
        """A click on the tab bar."""
        if k in PAGE_TABS:
            self.page_tab = k
            try:
                from . import server
                server.request_tab(k)
            except Exception:
                core.note_error("host.pick")
            self.show("launcher")
        else:
            self.show(k)

    def paint_tabs(self):
        for k, (lab, line) in self.tabs.items():
            on = self.tab_on(k)
            text, fg = lab.pix, (self.C["onaccent"] if on else self.C["muted"])
            if k == "console" and self.console_view.errors_unseen:
                text, fg = f"{lab.pix} !{self.console_view.errors_unseen}", (fg if on else self.C["alert"])
            lab.configure(bg=self.C["accent"] if on else self.C["bar"], image=pixfont.image(text, fg, 2))
            line.configure(bg=self.C["shadow"] if on else self.C["bar"])
        # narrow window (QA Q13): short labels and no wordmark, so nothing in the bar gets clipped
        compact = self.root.winfo_width() < 1240
        if compact != getattr(self, "compact", None):
            self.compact = compact
            self.full.configure(text="F11" if compact else "Game fullscreen  F11")
            if compact:
                self.wordmark.pack_forget()
            else:
                self.wordmark.pack(side="left", padx=(2, 14), after=self.badge)
        self.popout.configure(text=("Dock" if compact else "Dock game") if self.popped else ("Pop out" if compact else "Pop out game"))
        if self.game:
            if not self.popout.winfo_ismapped():
                self.popout.pack(side="right")
        else:
            self.popout.pack_forget()
        self.status.configure(text=("●" if compact else "● Game running") if self.game else "",
                              fg=self.C["accent"] if self.game else self.C["muted"])

    def toggle_fullscreen(self, on=None):
        """Game fullscreen: just the game (and tracker, if shown) filling the screen. F11 toggles, Esc leaves."""
        on = (not self.fullscreen) if on is None else on
        if on and not self.game:
            return
        self.fullscreen = on
        if on:
            self.topbar.pack_forget()
            self.topline.pack_forget()
            self.body.pack_configure(padx=0, pady=0)
            self.toolbar.pack_forget()
            self.toolline.pack_forget()
            # Not Tk's -fullscreen: that re-creates the window, which would lose track of the game
            self.saved_frame = (w.get_style(self.top), w.window_rect(self.top))
            w.set_style(self.top, self.saved_frame[0] & ~(w.WS_CAPTION | w.WS_THICKFRAME))
            w.place(self.top, *w.monitor_rect(self.top))
            if self.tab != "game":
                self.show("game")
        else:
            style, (l, t, r, btm) = self.saved_frame
            w.set_style(self.top, style)
            w.place(self.top, l, t, r - l, btm - t)
            self.body.pack_configure(padx=FRAME, pady=(0, FRAME))
            self.topbar.pack(side="top", fill="x", before=self.body)
            self.topline.pack(side="top", fill="x", before=self.body)
            self.toolbar.pack(side="bottom", fill="x")
            self.toolline.pack(side="bottom", fill="x")
        self.root.update_idletasks()
        self.layout()
        if self.game:
            w.activate(self.game)

    def toggle_tracker(self):
        self.hide_tracker = not self.hide_tracker
        self.tracker_btn.configure(text="Tracker: off" if self.hide_tracker else "Tracker: on")
        self.layout()
        if self.game:
            w.activate(self.game)

    def sync_stacking(self, fg):
        """The game window isn't owned by ours (an owner taking it down would close BizHawk mid-run), so its
        stacking is kept by hand, every poll, whatever app is in front: the game sits directly above this
        window (and the divider above the game), so another app that covers the launcher covers the game
        too. When the game itself is clicked, this window is pulled up right beneath it. Nothing is ever
        made topmost. When this window is minimized the game hides with it."""
        iconic = bool(w.user32.IsIconic(self.top))
        if iconic != getattr(self, "was_iconic", False):
            self.was_iconic = iconic
            self.show(self.tab, activate=False)
        if iconic or self.popped or not (self.tab == "game" and self.game):
            return
        if fg == self.game:
            w.keep_above(self.game, self.top)       # host right beneath the game the user just clicked
        else:
            w.pin_above(self.game, self.top)        # game right above the host, under any other app
        seam = getattr(self, "seam_hwnd", None)
        if seam and self.seam is not None and w.user32.IsWindowVisible(seam):
            w.pin_above(seam, self.game)

    def poll_keys(self):
        """F11 / Esc work even while BizHawk has the keyboard (its window is a separate process)."""
        try:
            fg = w.user32.GetForegroundWindow()
            self.sync_stacking(fg)
            if getattr(self, "rules_win", None) is not None and self.rules_hwnd:
                if fg == self.rules_hwnd:
                    self.rules_had_fg = True
                elif self.rules_had_fg and fg:  # the game or another app took over: the panel steps aside
                    self.close_rules(refocus=False)
            if fg in (self.game, self.top):
                f11 = w.user32.GetAsyncKeyState(0x7A) & 1
                esc = w.user32.GetAsyncKeyState(0x1B) & 1
                grave = w.user32.GetAsyncKeyState(RULES_VK) & 1
                digits = [w.user32.GetAsyncKeyState(0x31 + i) & 1 for i in range(len(TABS))]  # 1..7, pressed since last poll
                ctrl = w.user32.GetAsyncKeyState(0x11) & 0x8000
                if ctrl and any(digits):
                    self.pick(TABS[digits.index(1)][0])
                elif grave and time.time() - getattr(self, "rules_closed_at", 0) > 0.5:
                    self.toggle_rules()
                elif f11:
                    self.toggle_fullscreen()
                elif esc and self.fullscreen:
                    self.toggle_fullscreen(False)
            else:
                w.user32.GetAsyncKeyState(0x7A)
                w.user32.GetAsyncKeyState(0x1B)
                w.user32.GetAsyncKeyState(RULES_VK)
                for i in range(len(TABS)):
                    w.user32.GetAsyncKeyState(0x31 + i)
        except Exception:
            self.log_error("poll")
        self.root.after(80, self.poll_keys)

    # ------------------------------------------------------------ layout
    def body_rect(self):
        return self.body.winfo_rootx(), self.body.winfo_rooty(), self.body.winfo_width(), self.body.winfo_height()

    def layout(self):
        x, y, W, H = self.body_rect()
        if self.page:
            # Edge draws its own title bar inside the window: push it just above the visible area
            k = w.user32.GetDpiForWindow(self.page) / 96 if w.is_window(self.page) else 1
            bx, cap = round(PAGE_BORDER * k), round(PAGE_CAPTION * k)
            w.move(self.page, -bx, -cap, W + 2 * bx, H + cap + bx)
        if self.tab == "game" and self.game and not self.popped:
            cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
            skin = dict(self.skin_saved, style="none") if self.fullscreen else self.skin_saved
            split = self.aspect and self.game_aspect and self.aspect > self.game_aspect * 1.08
            hide = self.hide_tracker and split
            (gx, gy, gw, gh), seam, _ = skins.draw(self.canvas, cw, ch, skin, self.game_aspect if hide else self.aspect,
                                                   self.game_aspect, self.caption())
            cx, cy = self.canvas.winfo_rootx(), self.canvas.winfo_rooty()
            if hide:
                # BizHawk still draws the tracker; size it so the game fills the frame and clip the rest away
                full_w = round(gh * self.aspect)
                w.place(self.game, cx + gx, cy + gy, full_w, gh)
                w.clip(self.game, gw, gh)
                seam = None
            else:
                w.place(self.game, cx + gx, cy + gy, gw, gh)
                w.clip(self.game, None, None)
            self.placed = None if hide else w.client_size(self.game)
            self.place_seam((cx + seam[0], cy + seam[1], seam[2], seam[3]) if seam else None)
        else:
            self.place_seam(None)

    def show_current(self):
        self.show(self.tab, activate=False)

    def show(self, tab, activate=True):
        self.tab = tab
        minimized = bool(w.user32.IsIconic(self.top))
        w.show(self.page, tab == "launcher")
        if tab == "game" and self.game and not self.popped:
            self.stage.place(x=0, y=0, relwidth=1, relheight=1)
            self.stage.lift()
            self.root.update_idletasks()
        else:
            self.stage.place_forget()
        if self.game and not self.popped:
            w.show(self.game, tab == "game" and not minimized)
        if tab == "console" and not self.native_console:
            self.console_view.frame.place(x=0, y=0, relwidth=1, relheight=1)
            self.console_view.frame.lift()
        else:
            self.console_view.frame.place_forget()
        self.console_view.set_visible(tab == "console")
        msg = ""
        if tab == "game" and not self.game:
            msg = "No game running.\nPick a game on the Play tab and press Start: it opens here."
        elif tab == "game" and self.popped:
            msg = "The game is in its own window.\nUse \"Dock game\" at the top right to bring it back."
        elif tab == "console" and self.native_console:
            msg = "BizHawk's own Lua Console is open in its own window.\nDon't close it (that stops the tracker): click here to tuck it away again."
        elif tab == "launcher" and not self.page:
            msg = "Opening the launcher..."
        self.placeholder.configure(text=msg)
        if msg:
            self.placeholder.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.placeholder.place_forget()
        self.layout()
        self.paint_tabs()
        if activate:
            if tab == "game" and self.game:
                w.activate(self.game)
            elif tab == "console" and self.native_console and self.console:
                w.bring_to_front(self.console)
            elif tab == "console":
                self.console_view.entry.focus_set()

    # ------------------------------------------------------------ docking
    def dock_page(self):
        hwnd = w.find_window(exe_name="msedge.exe", title=self.page_title, visible_only=False)
        if hwnd and not w.user32.GetParent(hwnd):
            w.dock(hwnd, self.body.winfo_id())
            self.page = hwnd
            self.close_stray_pages()
            self.record_docked()
            self.show(self.tab, activate=False)

    def close_stray_pages(self):
        """Closes copies of the launcher page that aren't docked here: left behind by a launcher that was
        killed, or the one Edge opened for us when an old copy got docked first."""
        for h, t, c, pid, exe in w.top_windows(False):
            if h != self.page and t == self.page_title and exe.lower().endswith("msedge.exe") and not w.user32.GetParent(h):
                w.close(h)

    def adopt(self, hwnd):
        if hwnd not in self.saved:
            prior = None
            if not (w.get_style(hwnd) & w.WS_CAPTION):
                # still borderless from a launcher that died: use the style it saved, not the borderless one
                try:
                    from . import watchdog
                    prior = ((watchdog.load() or {}).get("windows") or {}).get(str(hwnd))
                except Exception:
                    prior = None
            caption = bool(w.get_style(hwnd) & w.WS_CAPTION)
            saved = w.overlay(hwnd)
            if not prior and not caption:  # borderless with nothing saved: give it a normal window back later
                style, owner, ex = saved
                prior = ((style & ~w.WS_POPUP) | 0x00CF0000, 0, (ex & ~w.WS_EX_TOOLWINDOW) | w.WS_EX_APPWINDOW)
            self.saved[hwnd] = tuple(prior) if prior else saved
            self.record_docked()

    def record_docked(self):
        """Writes what this window has borrowed to data/docked.json, so the watchdog can give it back if this
        process dies without cleaning up."""
        try:
            from . import watchdog
            d = {"pid": os.getpid(), "windows": {str(h): list(v) for h, v in self.saved.items()},
                 "page": self.page, "console": self.console}
            if not self.saved and not self.console:
                watchdog.clear()
                return
            tmp = watchdog.STATE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f)
            os.replace(tmp, watchdog.STATE)
        except Exception:
            core.note_error("host.record_docked")

    def start_watchdog(self):
        try:
            import subprocess
            exe = sys.executable
            if exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
                exe = exe[:-10] + "pythonw.exe"
            args = [exe, os.path.join(os.path.dirname(os.path.abspath(__file__)), "watchdog.py"), str(os.getpid())]
            # its own process group, detached, and out of any job object ours is in, so "End task" on the
            # launcher (or closing its job) doesn't take the watchdog with it
            base = 0x00000008 | 0x08000000 | 0x00000200  # DETACHED_PROCESS | CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
            try:
                subprocess.Popen(args, creationflags=base | 0x01000000, close_fds=True)  # | CREATE_BREAKAWAY_FROM_JOB
            except OSError:  # the job doesn't allow breaking away
                subprocess.Popen(args, creationflags=base, close_fds=True)
        except Exception:
            self.log_error("watchdog")

    def release(self, hwnd, x=120, y=80, ww=1100, hh=760):
        saved = self.saved.pop(hwnd, None)
        if saved:
            w.restore_overlay(hwnd, saved, x, y, ww, hh)
        self.record_docked()

    def scan_emuhawk(self):
        main = console = None
        others = []
        for hwnd, title in w.emuhawk_windows(os.environ.get("IRONMON_GAME_EXE") or "emuhawk.exe"):
            if "Lua Console" in title:
                console = console or hwnd
            elif "BizHawk" in title and not main:
                main = hwnd
            elif w.user32.IsWindowVisible(hwnd) and not os.environ.get("IRONMON_GAME_EXE"):
                others.append(hwnd)
        return main, console, others

    def tick(self):
        try:
            if not w.is_window(self.page):
                self.page = None
                if time.time() - self.started < 90:
                    self.dock_page()
            elif time.time() - self.started < 90 and int(time.time() * 2) % 4 == 0:
                self.close_stray_pages()
            main, console, others = self.scan_emuhawk() if not os.environ.get("IRONMON_NO_GAME") else (None, None, [])
            if main and main != self.game:
                self.aspect, self.game_aspect = self.picture_shape(main)
                self.game, self.popped = main, False
                self.adopt(main)
                fg = w.user32.GetForegroundWindow()
                ours = fg in (self.top, main) or (self.page and fg == self.page) or                     w.user32.GetAncestor(fg, 2) == self.top or (fg and not w.user32.IsWindowVisible(fg)
                                                                 and _exe_of(fg).endswith("msedge.exe"))
                self.show("game", activate=bool(ours))  # don't pull the game over another app
                if ours:
                    w.force_foreground(main)  # the keyboard goes to the game, not the hidden page (QA)
            elif not main and self.game:
                self.saved.pop(self.game, None)
                self.record_docked()
                self.game, self.aspect, self.popped = None, None, False
                if self.tab in ("game", "console"):
                    self.show("launcher", activate=False)
            if console != self.console:
                self.console = console
                if console:
                    w.normal_frame(console)  # an older launcher may have left it borderless
                self.record_docked()
                self.native_console = False
                self.console_view.attach(console)
                self.show(self.tab, activate=False)
            if console and not self.native_console and w.user32.IsWindowVisible(console):
                w.show(console, False)  # it stays open (closing it stops the tracker), just out of sight
            if console and not self.native_console and self.game and w.user32.GetForegroundWindow() == console:
                w.force_foreground(self.game)  # the hidden console kept the keyboard after launch: give it to the game
            self.console_view.poll()
            self.update_title()
            for hwnd in others:  # tracker dialogs and BizHawk tool windows: bring new ones to the front once
                if hwnd not in self.owned:
                    self.owned.add(hwnd)
                    if w.user32.GetForegroundWindow() in (self.top, self.game):  # never over another app
                        w.bring_to_front(hwnd)
            self.owned = {h for h in self.owned if w.is_window(h)}
            try:
                from . import server
                self.page_tab = server.current_tab()
                k = server.take_pick()
                if k:
                    self.pick(k)
            except Exception:
                core.note_error("host.tick")
            self.layout()
            self.paint_tabs()
            if self.on_tick:
                self.on_tick()
            self.check_for_win()
        except Exception:
            self.log_error("tick")
        self.root.after(400 if not self.game else 700, self.tick)

    def log_error(self, where):
        """Notes an unexpected error in data/launcher.log once per minute per place (the loops keep going)."""
        core.note_error("host " + where)

    def check_for_win(self):
        """Shows the win screen once for each completed run."""
        if time.time() - getattr(self, "last_win_check", 0) < 4 or getattr(self, "celebrating", None):
            return
        self.last_win_check = time.time()
        try:
            from . import attempts, core
            db = attempts.load()
            st = core.state()
            seen = set(st.get("celebrated") or [])
            wins = [r for r in db["attempts"].values() if r.get("status") == "Won" and r.get("id") not in seen]
            if not wins:
                return
            rec = max(wins, key=lambda r: r.get("ended") or 0)
            st["celebrated"] = sorted(seen | {r.get("id") for r in wins})
            core.save_state(st)
            if (rec.get("ended") or 0) < time.time() - 6 * 3600:
                return  # an old win (e.g. imported or edited): don't throw a party for it now
            self.celebrate(attempts.view(rec))
        except Exception:
            core.note_error("host.check_for_win")

    def celebrate(self, rec):
        from .celebrate import Celebration
        if self.tab != "game" and self.game:
            self.show("game", activate=False)
        x, y, W, H = self.body_rect()
        self.celebrating = Celebration(self.root, (x, y, W, H), self.skin_saved, rec, on_close=self.after_celebrate)

    def after_celebrate(self):
        self.celebrating = None
        if self.game:
            w.activate(self.game)

    def picture_shape(self, hwnd):
        """(whole picture aspect, game screen aspect) from BizHawk's title, e.g. '... [Gameboy Advance] - BizHawk'.
        The Gen 3 Ironmon Tracker adds a 150-pixel panel to the right of the 240x160 GBA screen."""
        title = w._text(hwnd)
        if "Gameboy Advance" in title or "GBA" in title:
            return (240 + 150) / 160, 1.5
        if "Gameboy" in title or "GBC" in title or "[GB" in title:
            return 10 / 9, 10 / 9
        cw, ch = w.client_size(hwnd)
        a = (cw / ch) if cw > 50 and ch > 50 else None
        return a, (1.5 if (a or 0) > 1.3 else 10 / 9)

    def toggle_popout(self):
        if not self.game:
            return
        if not self.popped:
            x, y, W, H = self.body_rect()
            self.release(self.game, x + 40, y + 40, min(W, 1100), min(H, 760))
            self.popped = True
            w.bring_to_front(self.game)
        else:
            self.popped = False
            self.adopt(self.game)
            self.show("game")
        self.paint_tabs()

    # ------------------------------------------------------------ lifecycle
    def on_close(self):
        if self.game and w.is_window(self.game):
            ans = self.ask_close()
            if ans is None:
                return
            if ans:
                w.close(self.game)
        self.release_all()
        if self.page:
            w.close(self.page)
        self.root.destroy()

    # ------------------------------------------------------------ rules quick-panel
    def toggle_rules(self):
        """A searchable list of the current game + mode's rules, over everything (the docked game included).
        ` or the Rules button opens it; ` / Esc / the X close it and hand the keyboard back to the game."""
        win = getattr(self, "rules_win", None)
        if win is not None and win.winfo_exists():
            return self.close_rules()
        from . import rulebook
        try:
            last = core.state().get("last") or {}
            data = rulebook.rules(last.get("game"), last.get("ruleset")) if last.get("game") and last.get("ruleset") \
                else {"rules": [], "error": "Pick a game and ruleset on the Play tab first."}
        except Exception as e:
            data = {"rules": [], "error": f"Couldn't read the rules: {e}"}
        C, sk = self.C, self.skin
        bg, panel, ink, mute, acc = sk["bg"], sk["panel"], sk["ink"], sk["mute"], C["accent"]
        d = self.rules_win = tk.Toplevel(self.root)
        d.withdraw()
        d.overrideredirect(True)
        d.configure(bg=C["bar"])
        # not system topmost (QA Q9): it opens as the foreground window, so it sits above the docked game, and
        # poll_keys closes it as soon as another window (the game, another app) takes the foreground
        self.rules_hwnd, self.rules_had_fg = None, False
        box = tk.Frame(d, bg=bg, padx=18, pady=14)
        box.pack(fill="both", expand=True, padx=FRAME, pady=FRAME)
        head = tk.Frame(box, bg=bg)
        head.pack(fill="x")
        title = f"RULES  {data.get('game', '')} {data.get('name', '')}".strip().upper()
        tk.Label(head, image=pixfont.image(title, acc, 2, shadow="#000000"), bg=bg).pack(side="left")
        x = tk.Label(head, image=pixfont.image("X", ink, 2), bg=C["hot"] if "hot" in C else sk.get("hot", "#e8372c"),
                     cursor="hand2")
        x.pack(side="right", ipadx=7, ipady=4)
        x.bind("<Button-1>", lambda e: self.close_rules())
        if data.get("summary"):
            tk.Label(box, text=data["summary"], bg=bg, fg=mute, font=(MONO, 9), wraplength=600, justify="left"
                     ).pack(anchor="w", pady=(8, 0))
        q = tk.StringVar()
        ent = tk.Entry(box, textvariable=q, bg=panel, fg=ink, insertbackground=ink, relief="flat", font=(MONO, 11),
                       highlightthickness=2, highlightbackground="#000000", highlightcolor=acc)
        ent.pack(fill="x", pady=(10, 8), ipady=5)
        count = tk.Label(box, bg=bg, fg=mute, font=(MONO, 8), anchor="w")
        count.pack(fill="x")
        body = tk.Frame(box, bg="#000000")
        body.pack(fill="both", expand=True, pady=(4, 0))
        txt = tk.Text(body, bg=sk.get("well", panel), fg=ink, relief="flat", wrap="word", font=(MONO, 10), padx=12,
                      pady=10, highlightthickness=0, cursor="arrow", spacing1=2, spacing3=6)
        sb = tk.Scrollbar(body, command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        txt.pack(side="left", fill="both", expand=True, padx=2, pady=2)
        txt.tag_configure("t", foreground=acc, font=(MONO, 10, "bold"))
        txt.tag_configure("from", foreground=mute, font=(MONO, 8))
        txt.tag_configure("hit", background=C.get("hot", "#e8372c"), foreground="#ffffff")
        rules = data.get("rules") or []

        def fill(*_):
            words = [x for x in q.get().lower().split() if x]
            shown = [r for r in rules if rulebook.matches(r, q.get())]
            txt.configure(state="normal")
            txt.delete("1.0", "end")
            if data.get("error") and not rules:
                txt.insert("end", data["error"])
            for r in shown:
                txt.insert("end", r["title"], "t")
                txt.insert("end", f"   {r.get('from', '')}\n", "from")
                txt.insert("end", r["text"] + "\n\n")
            for x in words:  # mark every match
                start = "1.0"
                while True:
                    pos = txt.search(x, start, "end", nocase=True)
                    if not pos:
                        break
                    end = f"{pos}+{len(x)}c"
                    txt.tag_add("hit", pos, end)
                    start = end
            txt.configure(state="disabled")
            count.configure(text=f"{len(shown)} of {len(rules)} rules" + ("   (type to search, Esc closes)" if not words else ""))
        q.trace_add("write", fill)
        fill()
        for wdg in (d, ent):
            wdg.bind("<Escape>", lambda e: self.close_rules())
            wdg.bind("<grave>", lambda e: (self.close_rules(), "break")[1])
        ent.bind("<Down>", lambda e: txt.yview_scroll(3, "units"))
        ent.bind("<Up>", lambda e: txt.yview_scroll(-3, "units"))
        ent.bind("<Next>", lambda e: txt.yview_scroll(1, "pages"))
        ent.bind("<Prior>", lambda e: txt.yview_scroll(-1, "pages"))
        self.root.update_idletasks()
        ww = min(700, max(480, self.root.winfo_width() - 160))
        hh = min(560, max(360, self.root.winfo_height() - 120))
        x0 = self.root.winfo_rootx() + (self.root.winfo_width() - ww) // 2
        y0 = self.root.winfo_rooty() + max(40, (self.root.winfo_height() - hh) // 2)
        d.geometry(f"{ww}x{hh}+{x0}+{y0}")
        d.deiconify()
        d.lift()
        try:  # an overrideredirect window needs a nudge to take the keyboard from BizHawk
            hwnd = w.user32.GetParent(d.winfo_id()) or d.winfo_id()
            self.rules_hwnd = hwnd
            w.force_foreground(hwnd)
        except Exception:
            core.note_error("host.toggle_rules")
        d.focus_force()
        ent.focus_set()

    def close_rules(self, refocus=True):
        win = getattr(self, "rules_win", None)
        self.rules_win = None
        self.rules_closed_at = time.time()  # the ` that closed it must not reopen it from the key poll
        w.user32.GetAsyncKeyState(RULES_VK)
        if win is not None:
            try:
                win.destroy()
            except tk.TclError:
                pass
        if refocus and self.game and self.tab == "game":
            try:
                w.activate(self.game)
            except Exception:
                core.note_error("host.close_rules")

    def ask_close(self):
        """Themed 'close the game too?' prompt. True = close BizHawk too, False = keep it open, None = cancel."""
        C, sk = self.C, self.skin
        d = tk.Toplevel(self.root)
        d.withdraw()
        d.overrideredirect(True)
        d.configure(bg=C["bar"])
        d.attributes("-topmost", True)  # above the docked game, which sits above this window
        box = tk.Frame(d, bg=sk["bg"], padx=24, pady=20)
        box.pack(padx=3, pady=3)
        tk.Label(box, image=pixfont.image("CLOSE IRONMON?", C["accent"], 3, shadow="#000000"), bg=sk["bg"]).pack(anchor="w")
        tk.Label(box, text="The game is still open.\n\nClose both: BizHawk closes too (the game saves as usual).\n"
                           "Keep game: BizHawk stays open in its own window.", justify="left",
                 bg=sk["bg"], fg=sk["ink"], font=(MONO, 10)).pack(anchor="w", pady=(14, 18))
        row = tk.Frame(box, bg=sk["bg"])
        row.pack(anchor="e")
        result = {"v": None}

        def done(v):
            result["v"] = v
            d.destroy()
        for text, v, bg, fg in (("Cancel", None, sk["panel"], sk["ink"]),
                                ("Keep game", False, sk["panel"], sk["ink"]),
                                ("Close both", True, sk.get("hot") or "#e8372c", "#ffffff")):
            b = tk.Label(row, text=text, bg=bg, fg=fg, font=(MONO, 10, "bold"), cursor="hand2",
                         highlightthickness=3, highlightbackground="#000000")
            b.pack(side="left", padx=(10, 0), ipadx=12, ipady=6)
            b.bind("<Button-1>", lambda e, v=v: done(v))
        d.bind("<Escape>", lambda e: done(None))
        d.bind("<Return>", lambda e: done(True))
        d.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - d.winfo_reqwidth()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - d.winfo_reqheight()) // 3
        d.geometry(f"+{x}+{y}")
        d.deiconify()
        d.focus_force()
        d.grab_set()
        self.root.wait_window(d)
        return result["v"]

    def toggle_native_console(self, on=None):
        """Shows BizHawk's own Lua Console window (for its script list and menus), or hides it again."""
        if not self.console:
            return
        self.native_console = (not self.native_console) if on is None else on
        if self.native_console:
            w.show(self.console, True)
            w.bring_to_front(self.console)
        else:
            w.show(self.console, False)
        self.show("console", activate=False)

    def release_all(self):
        if self.console and w.is_window(self.console):
            w.show(self.console, True)  # don't leave BizHawk with an invisible console
        try:
            x, y, W, H = self.body_rect()
        except tk.TclError:  # the window is already gone
            x, y, W, H = 80, 40, 1100, 760
        for hwnd in list(self.saved):
            self.release(hwnd, x + 40, y + 40, min(W, 1100), min(H, 760))
            w.show(hwnd, True)
        try:
            from . import watchdog
            watchdog.clear()
        except Exception:
            core.note_error("host.release_all")


    def hide_new_page(self, timeout=20):
        """Edge's app window gets its own taskbar button until it's docked (QA Q7b). Watch for it from the moment
        Edge starts and hide it at once; dock_page then shows it again inside this window, as a child (no button)."""
        end = time.time() + timeout
        mine = os.getpid()
        while time.time() < end and not self.page:
            try:
                for h, t, c, pid, exe in w.top_windows(True):
                    if pid == mine or not exe.lower().endswith("msedge.exe") or w.user32.GetParent(h):
                        continue
                    if t == self.page_title or t.startswith("127.0.0.1:") or "127.0.0.1:" in t[:40]:
                        w.user32.ShowWindow(h, w.SW_HIDE)
            except Exception:
                core.note_error("host.hide_new_page")
            time.sleep(0.02)

    def run(self):
        threading.Thread(target=self.open_page, daemon=True).start()
        threading.Thread(target=self.hide_new_page, daemon=True).start()
        self.start_watchdog()
        self.root.after(300, self.tick)
        self.root.after(500, self.poll_keys)
        try:
            self.root.mainloop()
        finally:
            try:
                self.release_all()
            except Exception:
                core.note_error("host.run")
