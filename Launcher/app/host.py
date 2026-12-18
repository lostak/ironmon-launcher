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
import ctypes.wintypes as wt
import json
import os
import sys
import threading
import time
import tkinter as tk

from . import core, pixfont, skins, titlebar, winutil as w

TITLE = os.environ.get("IRONMON_TITLE") or "Ironmon"
PAGE_BORDER, PAGE_CAPTION = 7, 30  # Edge app-window frame, in 96-dpi pixels
ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
# One tab bar for everything: the launcher page's own tabs (its header is hidden inside this window) plus
# the game and its console. Page tabs all show the page and tell it which of its tabs to show.
TABS = (("play", "Play"), ("game", "Game"), ("console", "Console"), ("log", "Attempt log"), ("stats", "Stats"),
        ("dex", "Dex"), ("mods", "Mods"), ("help", "Help"))
PAGE_TABS = {"play", "log", "stats", "dex", "mods", "help"}
BAR_H, BAR_STEP = 78, 22  # top bar height and the drop of the Pokedex lid's angled step, in px
MONO = "Consolas"  # becomes Cascadia Mono when Windows has it (checked once Tk is up)
FRAME = 7  # the red shell frame round every tab, in px
RULES_VK = 0xC0  # the ` key (left of 1): opens the Rules panel. BizHawk binds nothing to it, nor do the game keys


def every_few_seconds(playing):
    """Background chores on the launcher's clock: the play timer and stream mode's OBS text files."""
    from . import discord, session, stream
    for job in (lambda: session.tick(playing), stream.tick, discord.tick):
        try:
            job()
        except Exception:
            core.note_error("host.every_few_seconds")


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
        try:
            from . import server
            server.HOSTED["on"] = True
        except Exception:
            pass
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
        # no native caption: the lid is the title bar (drag, double-click, snap, resize; titlebar.py)
        try:
            self.root.update_idletasks()
            self.titlebar = titlebar.TitleBar(self.top, self.lid_zone, enabled=lambda: not self.fullscreen)
            self.titlebar.lid(self.root.winfo_id(), self.topbar.winfo_id(), self.badge.winfo_id())
        except Exception:
            self.titlebar = None
            core.note_error("host.titlebar")
        self.hook_lua_console()
        self.hook_game_window()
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
        # Ctrl+1..8 are read in poll_keys (QA V3): a Tk binding only fires while Tk itself has the keyboard, not while
        # the docked page or BizHawk does, so the same keys did different things depending on what had focus.
        self.paint_tabs()

    # ------------------------------------------------------------ chrome
    def build_bar(self):
        # The bar is a canvas so it can be drawn as the Pokedex lid (paint_bar): the left part is raised and holds the
        # lens, the three lights, the wordmark and the MON logo; an angled step drops to the lower edge the tabs sit on.
        bar = self.topbar = tk.Canvas(self.root, bg=self.C["bar"], height=BAR_H, highlightthickness=0, bd=0)
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)
        self.lid_hwnd = bar.winfo_id()  # for lid_zone, which may not call Tk
        self.topline = tk.Frame(self.root, bg=self.C["line"], height=1)
        self.topline.pack(side="top", fill="x")
        self.badge = tk.Canvas(bar, width=200, height=BAR_H - 10, bg=self.C["bar"], highlightthickness=0, bd=0)
        self.badge.pack(side="left", padx=(10, 0), pady=5)
        self.tabs = {}
        for key, label in TABS:
            f = tk.Frame(bar, bg=self.C["bar"])
            f.pack(side="left", padx=(6, 0), pady=(BAR_STEP + 8, 6))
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
        self.actions.pack(side="right", padx=8, pady=(BAR_STEP + 6, 4))
        self.popout = self.action("Pop out", self.toggle_popout)
        self.full = self.action("Game fullscreen  F11", self.toggle_fullscreen)
        self.rules_btn = self.action("Rules  `", self.toggle_rules)
        self.label_keys()
        self.status = tk.Label(bar, text="", bg=self.C["bar"], fg=self.C["muted"], padx=10, font=(MONO, 9))
        self.status.pack(side="right", pady=(BAR_STEP + 6, 4))
        bar.bind("<Configure>", lambda e: self.paint_bar())
        self.paint_badge()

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
        rb = self.rules_btn2 = tk.Label(tb, text="Rules  `", bg=self.C["bar"], fg=self.C["fg"], padx=10, font=(MONO, 9, "bold"), cursor="hand2")
        rb.pack(side="right")
        rb.bind("<Button-1>", lambda e: self.toggle_rules())
        shot = tk.Label(tb, text="Screenshot", bg=self.C["bar"], fg=self.C["muted"], padx=10, font=(MONO, 9), cursor="hand2")
        shot.pack(side="right")
        shot.bind("<Button-1>", lambda e: self.command("screenshot"))
        # packed last, so it only gets the room the buttons leave (and is cut, never drawn under them) (QA Q12)
        self.hint.pack(side="left", fill="x", expand=True)
        self.label_keys()   # the bar's key names are the player's (bindings.py)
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
            self.paint_window_buttons()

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

    def sync_speed(self):
        """The speed buttons follow BizHawk's real speed, however it changed (QA: - and = changed the game but not the
        buttons). A speed between buttons lights none and shows its value next to SPEED."""
        pct = core.bizhawk_speed()
        if pct and pct != self.speed:
            self.speed = pct
            self.paint_speed()

    def paint_speed(self):
        odd = self.speed not in self.speed_buttons  # e.g. 150% from pressing - and = in BizHawk
        self.speed_label.configure(image=pixfont.image(f"SPEED {self.speed}%" if odd else "SPEED", self.C["muted"], 2))
        for pct, b in self.speed_buttons.items():
            on = pct == self.speed
            b.configure(bg=self.C["accent"] if on else self.C["shadow"],
                        image=pixfont.image(b.pix, self.C["onaccent"] if on else self.C["fg"], 2))

    def console_colours(self):
        """The Console tab is a plain dark screen: the shell colour stays on the window frame only."""
        sk = self.skin
        return dict(self.C, bar=sk["well"], line=skins.shade(sk["panel"], 0.12), fg=sk["ink"], muted=sk["mute"])

    def paint_badge(self):
        """The lid's raised section, like the Pokedex: the big blue lens in a white ring, three small lights (red,
        yellow, green), 'IRONMON' in the pixel font under the lights. Compact windows drop the wordmark. Redraws the bar shape too, since the step sits right after this section."""
        c, C = self.badge, self.C
        c.delete("all")
        c.configure(bg=C["bar"])
        h = BAR_H - 10
        # lens: dark rim, white ring, blue glass with a highlight
        cx, cy, r = 30, h // 2, 25
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=C["shadow"], outline="")
        c.create_oval(cx - r + 2, cy - r + 2, cx + r - 2, cy + r - 2, fill="#f4f6f8", outline="")
        g = r - 8
        c.create_oval(cx - g, cy - g, cx + g, cy + g, fill=skins.shade(C["blue"], -0.35), outline="")
        c.create_oval(cx - g + 2, cy - g + 2, cx + g - 1, cy + g - 1, fill=C["blue"], outline="")
        c.create_oval(cx - g + 4, cy - g + 3, cx - 1, cy - 3, fill=skins.shade(C["blue"], 0.55), outline="")
        x = cx + r + 14
        # three lights
        for i, col in enumerate(("#e8372c", "#ffd23a", "#3ee07a")):
            lx = x + 4 + i * 17
            c.create_oval(lx - 6, 6, lx + 6, 18, fill=C["shadow"], outline="")
            c.create_oval(lx - 5, 7, lx + 5, 17, fill=col, outline="")
            c.create_oval(lx - 3, 9, lx, 12, fill=skins.shade(col, 0.6), outline="")
        right = x + 3 * 17
        if not getattr(self, "compact", False):
            word = C["fg"] if self.skin.get("shell") and _lum(C["bar"]) < 0.5 else C["accent"]
            self.word_img = pixfont.image("IRONMON", word, 3, shadow=C["shadow"])
            c.create_image(x - 2, h - 8, image=self.word_img, anchor="sw")
            right = max(right, x - 2 + self.word_img.width())
        # no MON logo on the lid (the owner, 2026-12-04): the lens, the lights and IRONMON are enough. The taskbar and
        # window icons keep it.
        c.configure(width=right + 10)
        self.paint_bar()

    def paint_bar(self):
        """The lid shape behind the bar's widgets: raised on the left, then an angled step down to the lower edge.
        Above the lower edge is the window's dark background; a darker groove follows the step, as on the device."""
        bar, C = self.topbar, self.C
        bar.delete("shape")
        W = max(bar.winfo_width(), 1)
        try:
            sx = self.badge.winfo_x() + int(self.badge.cget("width")) + 14
        except Exception:
            sx = 260
        d, H = BAR_STEP, BAR_H
        notch = skins.shade(C["bar"], -0.55)
        bar.configure(bg=C["bar"])
        # the dark area above the lower part, so the raised lid reads as a step
        bar.create_polygon(sx, 0, W, 0, W, d, sx + d, d, fill=notch, outline="", tags="shape")
        # rim along the top edge of the lid and the step, then a groove a few px inside it (the device's inset line)
        hi = skins.shade(C["bar"], 0.18)
        bar.create_line(0, 1, sx, 1, sx + d, d + 1, W, d + 1, fill=hi, width=2, tags="shape")
        bar.create_line(sx + 2, 5, sx + d + 1, d + 5, W, d + 5, fill=C["shadow"], width=2, tags="shape")
        bar.tag_lower("shape")
        self.paint_window_buttons()

    # ------------------------------------------------------------ the lid is the title bar
    WBTN_W, WBTN_H, WBTN_GAP = 32, 16, 5

    def paint_window_buttons(self, hover=None):
        """Minimise, maximise/restore and close, drawn as the Pokedex's small rounded buttons in the lid's dark notch
        (top right), and the game/mode/attempt caption left of them (the window has no native title bar)."""
        bar, C = self.topbar, self.C
        bar.delete("wbtn")
        self.wbtn_rects = {}
        if self.fullscreen:
            return
        W = max(bar.winfo_width(), 1)
        bw, bh, gap = self.WBTN_W, self.WBTN_H, self.WBTN_GAP
        y0 = (BAR_STEP - bh) // 2
        zoomed = bool(w.user32.IsZoomed(self.top))
        x = W - 10
        for key in ("close", "max", "min"):
            x0 = x - bw
            self.wbtn_rects[key] = (x0, 0, x + gap // 2, BAR_STEP)  # the click area reaches the window's top edge
            hot = hover == key
            dark = _lum(C["bar"]) < 0.25  # on a near-black lid the buttons are lighter than it, not darker
            fill = ("#e8372c" if key == "close" else skins.shade(C["bar"], 0.4 if dark else 0.12)) if hot                 else skins.shade(C["bar"], 0.2 if dark else -0.2)
            r = bh // 2
            pts = (x0 + r, y0, x - r, y0, x, y0, x, y0 + r, x, y0 + bh - r, x, y0 + bh, x - r, y0 + bh,
                   x0 + r, y0 + bh, x0, y0 + bh, x0, y0 + bh - r, x0, y0 + r, x0, y0)
            bar.create_polygon(*[v + (1 if i % 2 else 0) for i, v in enumerate(pts)], smooth=True, fill=C["shadow"],
                               outline="", tags=("wbtn", "wb_" + key))
            bar.create_polygon(*pts, smooth=True, fill=fill, outline="", tags=("wbtn", "wb_" + key))
            gc = "#ffffff" if hot else C["fg"]
            cx, cy = (x0 + x) // 2, y0 + bh // 2
            if key == "min":
                bar.create_line(cx - 5, cy + 3, cx + 5, cy + 3, fill=gc, width=2, tags=("wbtn", "wb_" + key))
            elif key == "max" and not zoomed:
                bar.create_rectangle(cx - 5, cy - 4, cx + 5, cy + 4, outline=gc, width=2, tags=("wbtn", "wb_" + key))
            elif key == "max":
                bar.create_rectangle(cx - 2, cy - 5, cx + 6, cy + 2, outline=gc, width=1, tags=("wbtn", "wb_" + key))
                bar.create_rectangle(cx - 6, cy - 2, cx + 2, cy + 5, outline=gc, fill=fill, width=2, tags=("wbtn", "wb_" + key))
            else:
                bar.create_line(cx - 4, cy - 4, cx + 5, cy + 5, fill=gc, width=2, tags=("wbtn", "wb_" + key))
                bar.create_line(cx - 4, cy + 4, cx + 5, cy - 5, fill=gc, width=2, tags=("wbtn", "wb_" + key))
            x = x0 - gap
        cap = getattr(self, "cap", "") or ""
        if cap and not getattr(self, "compact", False):
            bar.create_text(x - 10, BAR_STEP // 2, text=cap, anchor="e", fill=C["muted"], font=(MONO, 9),
                            tags=("wbtn", "wcap"))
        if not getattr(self, "_wbtn_bound", False):
            self._wbtn_bound = True
            bar.bind("<Motion>", self._wbtn_motion, add="+")
            bar.bind("<Leave>", lambda e: self._wbtn_hover(None), add="+")
            bar.bind("<ButtonRelease-1>", self._wbtn_click, add="+")

    def _wbtn_at(self, x, y):
        for key, (x0, y0, x1, y1) in (getattr(self, "wbtn_rects", None) or {}).items():
            if x0 <= x < x1 and y0 <= y < y1:
                return key
        return None

    def _wbtn_hover(self, key):
        if key != getattr(self, "_wbtn_hot", None):
            self._wbtn_hot = key
            self.paint_window_buttons(key)

    def _wbtn_motion(self, e):
        self._wbtn_hover(self._wbtn_at(e.x, e.y))

    def _wbtn_click(self, e):
        key = self._wbtn_at(e.x, e.y)
        if key == "min":
            w.user32.ShowWindow(self.top, 6)       # SW_MINIMIZE
        elif key == "max":
            w.user32.ShowWindow(self.top, 9 if w.user32.IsZoomed(self.top) else 3)  # restore / maximise
        elif key == "close":
            self.on_close()
        if key:
            self._wbtn_hot = None
            self.root.after(50, self.paint_window_buttons)

    def lid_zone(self, x, y):
        """For titlebar.py: a screen point on the top bar is "button" (min/max/close), "caption" (empty lid: drags
        the window) or None. The tabs and action buttons are their own windows, so they never get here.
        Runs inside the window procedure, so it must not call Tk (no winfo_*): a tkinter call made there clears
        tkinter's saved thread state, and the next Tk callback (e.g. while the window is dragged) aborts the whole
        process. That was the 'clicking the top bar crashes' bug. Plain Win32 and cached numbers only."""
        hwnd = getattr(self, "lid_hwnd", None)
        if self.fullscreen or not hwnd or not w.user32.IsWindowVisible(hwnd):
            return None
        import ctypes.wintypes as wt
        r = wt.RECT()
        w.user32.GetWindowRect(hwnd, ctypes.byref(r))
        if not (r.left <= x < r.right and r.top <= y < r.bottom):
            return None
        return "button" if self._wbtn_at(x - r.left, y - r.top) else "caption"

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
        compact = self.root.winfo_width() < 1400  # 1240 before the Dex tab (2026-12-08: "Game running" was clipped at 1330)
        if compact != getattr(self, "compact", None):
            self.compact = compact
            self.label_keys()
            self.paint_badge()  # compact drops the wordmark from the lid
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

    def launcher_keys(self):
        """The Rules and fullscreen keys (and controller buttons) the player picked (bindings.py), re-read when the
        Controls panel saves them. {id: (virtual-key code or None, XInput button mask)}."""
        from . import bindings
        try:
            mt = os.path.getmtime(bindings.STORE)
        except OSError:
            mt = 0
        if getattr(self, "_lkeys_mt", None) != mt:
            self._lkeys_mt = mt
            try:
                self._lkeys = bindings.launcher_keys()
            except Exception:
                core.note_error("host.launcher_keys")
                self._lkeys = {"rules": (RULES_VK, 0), "fullscreen": (0x7A, 0)}
        return self._lkeys

    def pad_pressed(self, mask):
        """True once per press of any XInput button in `mask` (controller 1), like GetAsyncKeyState's low bit."""
        if not mask:
            return False
        try:
            if not hasattr(self, "_xinput"):
                class XS(ctypes.Structure):
                    _fields_ = [("packet", ctypes.c_uint32), ("buttons", ctypes.c_uint16), ("lt", ctypes.c_uint8),
                                ("rt", ctypes.c_uint8), ("lx", ctypes.c_int16), ("ly", ctypes.c_int16),
                                ("rx", ctypes.c_int16), ("ry", ctypes.c_int16)]
                self._xs = XS()
                self._xinput = None
                for dll in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
                    try:
                        self._xinput = getattr(ctypes.windll, dll).XInputGetState
                        break
                    except OSError:
                        continue
                self._pad_prev = {}   # mask -> buttons seen at its last check
            if not self._xinput or self._xinput(0, ctypes.byref(self._xs)) != 0:
                return False
            now = self._xs.buttons
            first = mask not in self._pad_prev
            hit = not first and bool(now & mask & ~self._pad_prev[mask])
            self._pad_prev[mask] = now
            return hit
        except Exception:
            return False

    def label_keys(self):
        """The top bar's buttons show the player's keys for fullscreen and the Rules panel."""
        from . import bindings
        try:
            d = bindings.describe()
            full, rules = d["fullscreen"] or "", d["rules"] or ""
        except Exception:
            full, rules = "F11", "`"
        compact = getattr(self, "compact", False)
        self.full.configure(text=full if compact and full else f"Game fullscreen  {full}".strip())
        self.rules_btn.configure(text=f"Rules  {rules}".strip())
        if hasattr(self, "rules_btn2"):   # the Game tab's bottom bar says the same (QA K1)
            self.rules_btn2.configure(text=f"Rules  {rules}".strip())
            try:
                ff, up, down = d["fastForward"], d["speedUp"], d["speedDown"]
            except (NameError, KeyError):
                ff, up, down = "Tab", "=", "-"
            bits = [f"{ff} fast-fwd" if ff else "", "/".join(k for k in (down, up) if k) + " speed" if down or up else "",
                    "right-click menu"]
            self.hint.configure(text=" · ".join(b for b in bits if b))
        self._labelled_mt = getattr(self, "_lkeys_mt", None)

    def poll_keys(self):
        """F11 / Esc work even while BizHawk has the keyboard (its window is a separate process). The Rules and
        fullscreen keys are the player's (Controls panel); Esc and Ctrl+1..8 are fixed."""
        from . import server  # up here: an import inside the branch below left `server` unbound for the key checks
        try:
            fg = w.user32.GetForegroundWindow()
            self.sync_stacking(fg)
            if getattr(self, "rules_win", None) is not None and getattr(self, "rules_target", None):
                if server.rules_target() != self.rules_target:  # the pick changed while it's open: show the new rules
                    self.close_rules(refocus=False)
                    self.toggle_rules()
            if getattr(self, "rules_win", None) is not None and self.rules_hwnd:
                if fg == self.rules_hwnd:
                    self.rules_had_fg = True
                elif self.rules_had_fg and fg:  # the game or another app took over: the panel steps aside
                    self.close_rules(refocus=False)
            keys = self.launcher_keys()
            if getattr(self, "_labelled_mt", None) != getattr(self, "_lkeys_mt", None):
                self.label_keys()
            (rules_vk, rules_pad), (full_vk, full_pad) = keys.get("rules", (None, 0)), keys.get("fullscreen", (None, 0))
            # the docked page (Edge, a child of this window) can hold the foreground itself: that's ours too
            ours = fg in (self.game, self.top) or (fg and (fg == self.page or w.user32.GetAncestor(fg, 2) == self.top))
            if ours:
                full_key = w.user32.GetAsyncKeyState(full_vk) & 1 if full_vk else 0
                rules_key = w.user32.GetAsyncKeyState(rules_vk) & 1 if rules_vk else 0
                # a text box on the page has the keyboard: a key that types there isn't a shortcut (pc-setup#44)
                if fg not in (self.game, self.top) and server.typing():
                    from . import bindings
                    full_key = 0 if bindings.types_text(full_vk) else full_key
                    rules_key = 0 if bindings.types_text(rules_vk) else rules_key
                f11 = full_key or self.pad_pressed(full_pad)
                esc = w.user32.GetAsyncKeyState(0x1B) & 1
                grave = rules_key or self.pad_pressed(rules_pad)
                digits = [w.user32.GetAsyncKeyState(0x31 + i) & 1 for i in range(len(TABS))]  # 1..8, pressed since last poll
                if server.capturing():  # the Controls panel is reading a key: it's for the binding, not for us
                    f11 = grave = esc = 0
                    digits = [0] * len(TABS)
                # a quick Ctrl+digit tap can be over by the next poll (80 ms): Ctrl counts if it was down just now
                if w.user32.GetAsyncKeyState(0x11) & 0x8001:
                    self._ctrl_seen = time.time()
                ctrl = time.time() - getattr(self, "_ctrl_seen", 0) < 0.25
                if ctrl and any(digits):
                    self.pick(TABS[digits.index(1)][0])
                elif grave and time.time() - getattr(self, "rules_closed_at", 0) > 0.5:
                    self.toggle_rules()
                elif f11:
                    self.toggle_fullscreen()
                elif esc and self.fullscreen:
                    self.toggle_fullscreen(False)
            else:  # flush presses made in other apps
                for vk in (full_vk, rules_vk, 0x1B):
                    if vk:
                        w.user32.GetAsyncKeyState(vk)
                self.pad_pressed(rules_pad)
                self.pad_pressed(full_pad)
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
            if not self.game_ready:
                self.draw_loading(gx, gy, gw, gh)
                self.place_seam(None)
                return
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
            self.placed_rect = w.window_rect(self.game)
            core.GAME_SPOT = self.placed_rect[:2]   # the next BizHawk opens right here (core.park_main_window)
            self.place_seam((cx + seam[0], cy + seam[1], seam[2], seam[3]) if seam else None)
        else:
            self.place_seam(None)

    def show_current(self):
        self.show(self.tab, activate=False)

    def show(self, tab, activate=True):
        self.tab = tab
        minimized = bool(w.user32.IsIconic(self.top))
        if tab == "launcher" or not (self.page and w.user32.IsWindowVisible(self.page)):
            w.show(self.page, tab == "launcher")
        else:
            # the page (Edge, docked in the body) goes once the tab replacing it is up and painted (below)
            self.root.after(60, lambda: self.tab != "launcher" and w.show(self.page, False))
        revealing = tab == "game" and self.game and not self.popped and not self.stage.winfo_ismapped()
        if tab == "game" and self.game and not self.popped:
            self.stage.place(x=0, y=0, relwidth=1, relheight=1)
            self.stage.lift()
            self.root.update_idletasks()
        else:
            self.stage.place_forget()
        game_visible = tab == "game" and not minimized and self.game_ready
        if self.game and not self.popped and not game_visible:
            w.show_async(self.game, False)   # async: BizHawk's thread may be busy starting the tracker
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
        if self.game and not self.popped and game_visible:
            w.show_async(self.game, True)    # shown only once it's drawing (game_ready) and placed (layout)
            if not self.game_nudged:
                self.game_nudged = True
                self.root.after(300, self.nudge_game)
        self.paint_tabs()
        if revealing and not getattr(self, "_painting", False):
            # Paint the Game tab now, not when this tick returns to the event loop: a new BizHawk is adopted in the
            # middle of a tick, and until then the newly shown stage was a white rectangle over the page for
            # 0.2-0.4 s (live check 2026-12-04, second and later launches).
            self._painting = True
            try:
                self.root.update()
            finally:
                self._painting = False
        if activate:
            if tab == "game" and self.game and self.game_ready:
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
        try:
            w.unveil(hwnd)   # created with a placeholder title, it may have been made transparent (hook_lua_console)
        except Exception:
            core.note_error("host.adopt unveil")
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

    def hook_lua_console(self):
        """Hides BizHawk's Lua Console the moment it's shown (winutil.hide_when_shown), not at the next tick: no
        flash when a game starts. Showing it from the Console tab (native_console) turns that off."""
        exe = os.environ.get("IRONMON_GAME_EXE") or "emuhawk.exe"

        # No veil needed: the console's saved spot (core.hide_lua_console) puts its visible frame past the screen's
        # right edge (Windows 10/11 frames have ~7 px invisible borders), so the ~50 ms before the hook hides it show
        # nothing: checked live with DwmGetWindowAttribute(EXTENDED_FRAME_BOUNDS), 2026-12-04.
        try:
            self._lua_hook = w.hide_when_shown("Lua Console", exe,
                                               skip=lambda: self.native_console)
        except Exception:
            self._lua_hook = None
            core.note_error("host.hook_lua_console")

    def hook_game_window(self):
        """BizHawk's own window used to open where it last was for a moment (~1 s) before the launcher docked it
        into the Game tab: a window popping up (the owner: nothing else may pop up). Now a new BizHawk window is
        parked off screen the instant it's shown, while no game is docked, and the next tick docks it into place.
        If it isn't docked within a few seconds (it was popped out, or something went wrong) it's put back on
        screen (tick, unpark_stale)."""
        self.parked = {}
        self.adopted_at, self.placed_rect, self.need_layout = 0.0, None, False
        self.game_ready, self.ready_seen, self.game_nudged = True, None, True

        def park(hwnd):   # Win32 only (runs in the hook's thread): no Tk here
            if os.environ.get("IRONMON_NO_GAME") or self.popped:
                return
            if self.game and hwnd != self.game:
                return   # another BizHawk while ours is docked: not ours to move
            if hwnd == self.game and not self.game_ready:
                w.user32.ShowWindowAsync(ctypes.c_void_p(hwnd), 0)   # shown before it draws: hidden till ready
                return
            if hwnd == self.game:
                # docked already, but BizHawk shows its window where it likes once it's ready (live check: the
                # launcher adopts it while it's still hidden). Only in the first seconds, and never once it's where
                # the frame put it, so later title changes can't move a docked game.
                if time.time() - self.adopted_at > 5 or w.window_rect(hwnd) == self.placed_rect:
                    return
            elif hwnd in self.parked:
                return
            self.parked[hwnd] = time.time()
            w.park_offscreen(hwnd)
            self.need_layout = True   # the next tick puts it in the frame
        try:
            self._game_hook = w.when_shown("BizHawk", os.environ.get("IRONMON_GAME_EXE") or "emuhawk.exe", park)
        except Exception:
            self._game_hook = None
            core.note_error("host.hook_game_window")

    READY_GRACE = 0.4     # s after BizHawk's Lua first reports in: its first frames are on screen by then
    READY_TIMEOUT = 15.0  # s: shown anyway if it never reports (no tracker, or the script failed)

    def foreground_is_ours(self, main):
        fg = w.user32.GetForegroundWindow()
        return bool(fg in (self.top, main) or (self.page and fg == self.page) or w.user32.GetAncestor(fg, 2) == self.top
                    or (fg and not w.user32.IsWindowVisible(fg) and _exe_of(fg).endswith("msedge.exe")))

    def check_ready(self):
        """A just-started BizHawk is ready once its Lua (LauncherBridge.lua, gen12_launcher.lua) writes its speed:
        that happens from its frame event, so the tracker is up and real frames are being drawn. Then it's docked,
        shown and given the keyboard, in one go."""
        now = time.time()
        if self.ready_seen is None and core.bizhawk_speed() is not None:
            self.ready_seen = now
        if not ((self.ready_seen and now - self.ready_seen >= self.READY_GRACE) or now - self.adopted_at > self.READY_TIMEOUT):
            return
        self.game_ready = True
        if self.popped:   # popped out while it loaded: it's the user's own window now
            return
        ours = self.foreground_is_ours(self.game)
        self.adopt(self.game)
        self.show(self.tab, activate=bool(ours) and self.tab == "game")
        if ours and self.tab == "game":
            w.force_foreground(self.game)

    def forward_focus(self, tries=0):
        """On the Game tab the keyboard belongs to the game: when this window is activated (Alt+Tab, a click on the
        title bar or the bars) it's handed straight to BizHawk, so WASD and -/= work without clicking the game first
        (QA F1). Waits for the mouse button to come up first, so a title-bar drag or a button press isn't cut short."""
        if not (self.tab == "game" and self.game and self.game_ready and not self.popped):
            return
        if w.user32.GetForegroundWindow() != self.top:
            return   # the game has it already, or another app, or a dialog of ours (the Rules panel)
        if tries == 0 and not self.focus_from_outside():
            return   # the pointer is on a button, a menu or the bars: that click keeps the keyboard
        if w.user32.GetAsyncKeyState(0x01) & 0x8000 or w.user32.GetAsyncKeyState(0x02) & 0x8000:
            if tries < 200:
                self.root.after(50, lambda: self.forward_focus(tries + 1))
            return
        w.force_foreground(self.game)

    def focus_from_outside(self):
        """forward_focus may hand the keyboard over only if this activation didn't come from a click on one of our
        controls. Decided by where the pointer is (a hit test), not by the mouse button: a quick click on Look or
        a bar button is already released by the time forward_focus runs (QA round 18). Pointer over this window:
        only the title bar's empty part counts. Pointer anywhere else (Alt+Tab, the taskbar): fine."""
        pt = wt.POINT()
        try:
            w.user32.GetCursorPos(ctypes.byref(pt))
            under = w.user32.WindowFromPoint(pt)
            if not under or (under != self.top and w.user32.GetAncestor(under, 2) != self.top):
                return True
            return self.lid_zone(pt.x, pt.y) == "caption"
        except Exception:
            return False

    def nudge_game(self):
        """BizHawk's picture can stay blank (black, then grey) when its window was created hidden and is shown
        without being resized afterwards (live check 2026-12-04: it opens at the dock spot already the dock's size,
        so docking it changed nothing). A 1-pixel resize and back makes it draw again."""
        if not (self.game and self.game_ready and not self.popped and w.user32.IsWindowVisible(self.game)):
            return
        l, t, r, b = w.window_rect(self.game)
        w.place(self.game, l, t, r - l + 1, b - t)
        w.place(self.game, l, t, r - l, b - t)

    def draw_loading(self, gx, gy, gw, gh):
        """The Game tab's frame with a loading card where the game will be, while BizHawk starts (check_ready)."""
        cv = self.canvas
        cv.delete("loading")
        mx, my = gx + gw // 2, gy + gh // 2
        try:
            self._loading_img = pixfont.image("LOADING", self.C["accent"], 3, shadow=self.C["shadow"])
            cv.create_image(mx, my - 14, image=self._loading_img, tags="loading")
        except Exception:
            cv.create_text(mx, my - 14, text="LOADING", fill=self.C["accent"], font=(MONO, 18, "bold"), tags="loading")
        cv.create_text(mx, my + 22, text="Starting the game and the tracker…", fill=self.C["muted"], font=(MONO, 10),
                       tags="loading")

    def unpark_stale(self):
        """A parked BizHawk window that hasn't been docked after 6 s comes back on screen."""
        for hwnd, t in list(getattr(self, "parked", {}).items()):
            if hwnd == self.game or not w.is_window(hwnd):
                self.parked.pop(hwnd, None)
            elif time.time() - t > 6:
                self.parked.pop(hwnd, None)
                l, tp, r, b = w.window_rect(hwnd)
                w.move(hwnd, 80, 80, r - l, b - tp)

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
            from . import restart
            if restart.requested():   # Restart now (the page asked): close as usual; the launcher starts the new copy
                return self.close_for_restart()
        except Exception:
            self.log_error("restart")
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
                self.adopted_at, self.ready_seen = time.time(), None
                # A BizHawk that's already running (the launcher restarted) is ready now. A new one isn't until its
                # Lua reports in (check_ready): until then the Game tab shows a loading card and BizHawk stays hidden
                # and untouched, because its thread is busy loading the ROM and the tracker (QA W1: a white window
                # with "Rewind started" for ~6 s, and the launcher's own window frozen on PLAY while it waited).
                self.game_ready = core.bizhawk_speed() is not None
                self.game_nudged = False   # its first showing gets a nudge (nudge_game)
                ours = self.foreground_is_ours(main)
                if self.game_ready:
                    self.adopt(main)
                self.show("game", activate=bool(ours))  # don't pull the game over another app
                if ours and self.game_ready:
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
            if self.game and not self.game_ready:
                self.check_ready()
            if console and not self.native_console and self.game and self.game_ready and w.user32.GetForegroundWindow() == console:
                w.force_foreground(self.game)  # the hidden console kept the keyboard after launch: give it to the game
            self.unpark_stale()
            if not self.game and not core.GAME_SPOT:   # no game docked yet: the frame's corner is close enough
                bx, by, _, _ = self.body_rect()
                core.GAME_SPOT = (bx + 60, by + 60)
            if self.need_layout and self.game:
                self.need_layout = False
                self.layout()
            if self.game_ready or not self.game:   # a starting BizHawk doesn't answer: don't wait on it every tick
                self.console_view.poll()
            self.update_title()
            if self.game:
                self.sync_speed()
                if self.game_aspect == 10 / 9 and self.aspect:   # Game Boy: the tracker's panel may come or go
                    a = (160 + self.gb_panel_width()) / 144
                    if abs(a - self.aspect) > 0.01:
                        self.aspect = a
                        self.layout()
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
            if time.time() - getattr(self, "_sess_t", 0) > 5:  # the play timer counts while a game is open
                self._sess_t = time.time()
                threading.Thread(target=every_few_seconds, args=(bool(self.game),), daemon=True).start()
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
            from . import attempts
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

    def gb_panel_width(self):
        """Width of the Gen 1/2 tracker's info panel beside the Game Boy screen (modules/gen12 panel.py: the bridge
        pads BizHawk's picture by it), or 0 when there's no panel. Read from the panel file's header
        ("G12P|v|width|height|..."), cached by its modification time."""
        path = os.path.join(core.DATA, "gen12", "panel.txt")
        try:
            mt = os.path.getmtime(path)
        except OSError:
            return 0
        if getattr(self, "_panel_mt", None) != mt:
            width = 0
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    head = f.readline().strip().split("|")
                if head[0] == "G12P":
                    width = max(0, min(400, int(float(head[2])) if len(head) > 2 and head[2] else 150))
            except (OSError, ValueError):
                width = 0
            self._panel_mt, self._panel_w = mt, width
        return self._panel_w

    def picture_shape(self, hwnd):
        """(whole picture aspect, game screen aspect) from BizHawk's title, e.g. '... [Gameboy Advance] - BizHawk'.
        The Gen 3 Ironmon Tracker adds a 150-pixel panel to the right of the 240x160 GBA screen."""
        title = w._text(hwnd)
        if "Gameboy Advance" in title or "GBA" in title:
            return (240 + 150) / 160, 1.5
        if "Gameboy" in title or "GBC" in title or "[GB" in title:
            return (160 + self.gb_panel_width()) / 144, 10 / 9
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

    def close_for_restart(self):
        """Like closing the window, without the "close the game too?" question: the server only asks for a restart
        with no game open. If one opened since, the restart is called off and the window carries on."""
        from . import restart
        if self.game and w.is_window(self.game):
            restart.cancel()
            self.root.after(400, self.tick)
            return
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
            from . import server
            game, mode = self.rules_target = server.rules_target()  # the Play tab's pick, or the game being played
            data = rulebook.rules(game, mode) if game and mode \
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
        try:   # the player's favorites and nemesis (Play tab), for the starter pick in the lab
            from . import picks
            mine = picks.summary()
        except Exception:
            mine = ""
        if mine:
            tk.Label(box, text=mine, bg=bg, fg=acc, font=(MONO, 10, "bold"), wraplength=600, justify="left"
                     ).pack(anchor="w", pady=(6, 0))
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
        from . import textmenu   # right-click Cut/Copy/Paste/Select all and the editing keys (pc-setup#44)
        textmenu.attach(ent)
        textmenu.attach(txt)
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

    def console_into_view(self):
        """BizHawk's console opens parked off screen (core.hide_lua_console): bring it over the launcher to show it."""
        try:
            w.unveil(self.console)   # it was made transparent before its first show (hook_lua_console)
            r, c = wt.RECT(), wt.RECT()
            w.user32.GetWindowRect(self.top, ctypes.byref(r))
            w.user32.GetWindowRect(self.console, ctypes.byref(c))
            cw, ch = min(c.right - c.left, r.right - r.left - 80), min(c.bottom - c.top, r.bottom - r.top - 80)
            x, y = r.left + (r.right - r.left - cw) // 2, r.top + (r.bottom - r.top - ch) // 2
            w.user32.SetWindowPos(self.console, 0, x, y, max(cw, 400), max(ch, 300), 0x0014)  # NOZORDER|NOACTIVATE
        except Exception:
            core.note_error("host.console_into_view")

    def toggle_native_console(self, on=None):
        """Shows BizHawk's own Lua Console window (for its script list and menus), or hides it again."""
        if not self.console:
            return
        self.native_console = (not self.native_console) if on is None else on
        if self.native_console:
            self.console_into_view()
            w.show(self.console, True)
            w.bring_to_front(self.console)
        else:
            w.show(self.console, False)
        self.show("console", activate=False)

    def release_all(self):
        if self.console and w.is_window(self.console):
            self.console_into_view()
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
        self.root.bind("<FocusIn>", lambda e: self.root.after(60, self.forward_focus), add="+")
        try:
            self.root.mainloop()
        finally:
            try:
                self.release_all()
            except Exception:
                core.note_error("host.run")
