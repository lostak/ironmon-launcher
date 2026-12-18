"""The Console tab: the launcher's own, themed view of BizHawk's Lua Console.

BizHawk's Lua Console is a WinForms window that can't be themed. It has to stay open (closing it stops the
tracker), so the launcher hides it and reads it instead: its output box is a RichEdit and its status line a
static label, and both answer WM_GETTEXT from another process. A line typed here goes into the console's own
input box, so it runs exactly as if it was typed there. "BizHawk's console" shows the original window again.
"""
import os
import re
import time
import tkinter as tk

from . import winutil as w

ERROR_RE = re.compile(r"(error|exception|attempt to|stack traceback|failed|not found|nil value)", re.I)
GOOD_RE = re.compile(r"(success)", re.I)
MONO = ("Consolas", 10)  # replaced by Cascadia Mono when Windows has it (see ConsoleView)
MAX_LINES = 5000


def find_controls(console):
    """(output RichEdit, status label, input box) of a Lua Console window; any may be None."""
    output = status = entry = None
    best = 0
    for h, cls, cw, ch in w.children(console):
        c = cls.upper()
        if "RICHEDIT" in c and cw * ch > best:
            output, best = h, cw * ch
        elif ".STATIC." in c and status is None:
            t = w.control_text(h) or ""
            if "script" in t.lower():
                status = h
        elif ".EDIT." in c and ch < 40 and entry is None:
            entry = h
    return output, status, entry


class ConsoleView:
    def __init__(self, parent, colours, log_path=None, on_native=None):
        self.C = colours
        self.log_path = log_path
        self.on_native = on_native      # called with True/False when the user wants BizHawk's own window
        self.console = None
        self.controls = (None, None, None)
        self.text = ""                  # everything shown so far (normalized)
        self.errors_unseen = 0
        self.visible = False
        self.last_read = 0

        global MONO
        try:
            from tkinter import font as tkfont
            if "Cascadia Mono" in tkfont.families(parent):
                MONO = ("Cascadia Mono", 10)
        except Exception:
            pass
        C = colours
        self.frame = tk.Frame(parent, bg=C["bg"])
        head = self.head = tk.Frame(self.frame, bg=C["bg"])
        head.pack(side="top", fill="x", padx=22, pady=(16, 8))
        tk.Label(head, text="Lua console", bg=C["bg"], fg=C["fg"], font=(MONO[0], 14, "bold")).pack(side="left")
        self.status = tk.Label(head, text="", bg=C["bg"], fg=C["muted"], font=(MONO[0], 9), padx=14)
        self.status.pack(side="left", pady=(4, 0))
        self.buttons = []
        for label, fn in (("BizHawk's console", self.native), ("Save to file", self.save), ("Copy all", self.copy), ("Clear view", self.clear)):
            b = tk.Label(head, text=label, bg=C["bar"], fg=C["fg"], padx=12, pady=4, font=(MONO[0], 9), cursor="hand2")
            b.pack(side="right", padx=(6, 0))
            b.bind("<Button-1>", lambda e, f=fn: f())
            self.buttons.append(b)

        box = self.box = tk.Frame(self.frame, bg=C["line"], padx=1, pady=1)  # 1px border in the line colour
        box.pack(side="top", fill="both", expand=True, padx=22)
        inner = self.inner = tk.Frame(box, bg=C["bar"])
        inner.pack(fill="both", expand=True)
        self.out = tk.Text(inner, bg=C["bar"], fg=C["fg"], insertbackground=C["fg"], selectbackground=C["accent"],
                           selectforeground=C["onaccent"], relief="flat", bd=0, padx=14, pady=10, wrap="word",
                           font=MONO, state="disabled", cursor="arrow")
        from tkinter import ttk
        self.style = ttk.Style(parent)
        if "clam" in self.style.theme_names():
            self.style.theme_use("clam")  # the only built-in ttk theme whose scrollbar takes colours
        self.scroll = ttk.Scrollbar(inner, command=self.out.yview, style="Iron.Vertical.TScrollbar")
        self.out.configure(yscrollcommand=self.scroll.set)
        self.scroll.pack(side="right", fill="y")
        self.out.pack(side="left", fill="both", expand=True)

        row = self.row = tk.Frame(self.frame, bg=C["bg"])
        row.pack(side="bottom", fill="x", padx=22, pady=(8, 16))
        self.prompt = tk.Label(row, text="›", bg=C["bg"], fg=C["accent"], font=("Consolas", 14, "bold"))
        self.prompt.pack(side="left")
        self.entry = tk.Entry(row, bg=C["bar"], fg=C["fg"], insertbackground=C["fg"], relief="flat", bd=0,
                              font=MONO, highlightthickness=1, highlightbackground=C["line"], highlightcolor=C["accent"])
        self.entry.pack(side="left", fill="x", expand=True, padx=(8, 0), ipady=6)
        self.entry.bind("<Return>", lambda e: self.run_line())
        self.entry.bind("<Up>", lambda e: self.history_step(-1))
        self.entry.bind("<Down>", lambda e: self.history_step(1))
        from . import textmenu   # right-click Cut/Copy/Paste/Select all and the editing keys (pc-setup#44)
        textmenu.attach(self.entry)
        textmenu.attach(self.out)
        self.hint = tk.Label(row, text="Run a line of Lua  ·  Enter", bg=C["bg"], fg=C["muted"], font=(MONO[0], 9), padx=10)
        self.hint.pack(side="right")
        self.history, self.hpos = [], 0
        self.restyle(C)
        self.show_empty()

    # ------------------------------------------------------------ look
    def restyle(self, C):
        self.C = C
        self.style.configure("Iron.Vertical.TScrollbar", background=C["line"], troughcolor=C["bar"], bordercolor=C["bar"],
                             lightcolor=C["line"], darkcolor=C["line"], arrowcolor=C["muted"], gripcount=0, arrowsize=10)
        self.style.map("Iron.Vertical.TScrollbar", background=[("active", C["muted"])])
        self.out.tag_configure("err", foreground="#ff6b6b")
        self.out.tag_configure("good", foreground=C["accent"])
        self.out.tag_configure("dim", foreground=C["muted"])
        self.out.tag_configure("me", foreground=C["accent"], font=MONO + ("bold",))

    def show_empty(self):
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.insert("end", "The tracker's messages and any script errors show up here while a game is running.\n", "dim")
        self.out.configure(state="disabled")

    # ------------------------------------------------------------ reading BizHawk's console
    def attach(self, console):
        if console == self.console:
            return
        self.console = console
        self.controls = find_controls(console) if console else (None, None, None)
        self.text = ""
        if not console:
            self.status.configure(text="No game running")
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.configure(state="disabled")
        if not console:
            self.show_empty()

    def poll(self):
        """Reads new output; cheap when nothing changed. Returns the number of unseen error lines."""
        if not self.console:
            return 0
        output, status, _ = self.controls
        if not w.is_window(output):
            self.controls = find_controls(self.console)
            output, status, _ = self.controls
            if not output:
                return self.errors_unseen
        n = w.text_length(output)
        if n is None:
            return self.errors_unseen
        if status and time.time() - self.last_read > 2:
            self.last_read = time.time()
            s = w.control_text(status)
            if s is not None:
                self.status.configure(text=s.strip())
        if n == len(self.text):
            return self.errors_unseen
        raw = w.control_text(output)
        if raw is None:
            return self.errors_unseen
        new = raw.replace("\r\n", "\n").replace("\r", "\n")
        if new.startswith(self.text):
            self.append(new[len(self.text):])
        else:  # the console was cleared (or rewritten): start over
            self.out.configure(state="normal")
            self.out.delete("1.0", "end")
            self.out.configure(state="disabled")
            self.append(new)
        self.text = new
        return self.errors_unseen

    def append(self, chunk):
        if not chunk:
            return
        at_end = self.out.yview()[1] > 0.98
        self.out.configure(state="normal")
        for line in chunk.splitlines(keepends=True):
            tag = "err" if ERROR_RE.search(line) else ("good" if GOOD_RE.search(line) else "")
            self.out.insert("end", line, tag)
            if tag == "err" and not self.visible:
                self.errors_unseen += 1
        extra = int(self.out.index("end-1c").split(".")[0]) - MAX_LINES
        if extra > 0:
            self.out.delete("1.0", f"{extra + 1}.0")
        self.out.configure(state="disabled")
        if at_end:
            self.out.see("end")
        if self.log_path:
            try:
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(chunk)
            except OSError:
                pass

    def set_visible(self, on):
        self.visible = on
        if on:
            self.errors_unseen = 0

    # ------------------------------------------------------------ actions
    def run_line(self):
        line = self.entry.get().strip()
        _, _, box = self.controls
        if not line:
            return
        if not box or not w.is_window(box):
            self.status.configure(text="This BizHawk's console has no input box")
            return
        self.history.append(line)
        self.hpos = len(self.history)
        self.entry.delete(0, "end")
        if w.set_control_text(box, line):
            w.press_enter(box)

    def history_step(self, d):
        if not self.history:
            return
        self.hpos = max(0, min(len(self.history), self.hpos + d))
        self.entry.delete(0, "end")
        if self.hpos < len(self.history):
            self.entry.insert(0, self.history[self.hpos])

    def copy(self):
        self.frame.clipboard_clear()
        self.frame.clipboard_append(self.out.get("1.0", "end-1c"))

    def clear(self):
        """Clears this view only; BizHawk's console keeps its text."""
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.configure(state="disabled")

    def save(self):
        if not self.log_path:
            return
        path = os.path.splitext(self.log_path)[0] + time.strftime(" %Y%m%d-%H%M%S.txt")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.out.get("1.0", "end-1c"))
            os.startfile(os.path.dirname(path))
        except OSError:
            pass

    def native(self):
        if self.on_native:
            self.on_native()
