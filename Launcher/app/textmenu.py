"""Right-click Cut / Copy / Paste / Select all, and the standard editing keys, for the launcher's own Tk text boxes:
the Rules panel's search and text, the Lua console's line and output (pc-setup#44, 2026-12-18).

Tk's boxes have no right-click menu, and their keys differ by platform (no Ctrl+A on Windows, no undo in an Entry),
so attach() gives every box the same set:
  right-click, Shift+F10 or the Menu key  Undo, Redo, Cut, Copy, Paste, Select all (greyed out when not possible)
  Ctrl+Z / Ctrl+Y (and Ctrl+Shift+Z)       undo / redo, also in a one-line Entry
  Ctrl+X / Ctrl+C / Ctrl+V / Ctrl+A        cut / copy / paste (over the selection) / select all
A read-only box (state "disabled" or "readonly") offers Copy and Select all only.

The decisions (what's possible, the undo history) are plain Python so they're tested without a screen; the Tk part
is a thin layer over them.
"""
LABELS = ("Undo", "Redo", "Cut", "Copy", "Paste", "Select all")
ACCEL = {"Undo": "Ctrl+Z", "Redo": "Ctrl+Y", "Cut": "Ctrl+X", "Copy": "Ctrl+C", "Paste": "Ctrl+V", "Select all": "Ctrl+A"}


def menu_state(has_text, has_selection, editable, can_paste, can_undo=False, can_redo=False):
    """{label: enabled} for the right-click menu."""
    return {"Undo": bool(editable and can_undo), "Redo": bool(editable and can_redo),
            "Cut": bool(editable and has_selection), "Copy": bool(has_selection),
            "Paste": bool(editable and can_paste), "Select all": bool(has_text)}


class History:
    """Undo / redo for a one-line box: each change is a step (value, cursor); typing a run of letters is one step."""

    def __init__(self, value="", cursor=0, limit=200):
        self.done = [(value, cursor)]
        self.undone = []
        self.limit = limit
        self._typing = False

    @property
    def value(self):
        return self.done[-1][0]

    def record(self, value, cursor, typed=False):
        """A new value. typed=True: one more letter of a word, merged into the step before it."""
        if value == self.value:
            return False
        merge = typed and self._typing and len(self.done) > 1 and not value.endswith(" ")
        if merge:
            self.done[-1] = (value, cursor)
        else:
            self.done.append((value, cursor))
            del self.done[:-self.limit]
        self._typing = typed
        self.undone.clear()
        return True

    def can_undo(self):
        return len(self.done) > 1

    def can_redo(self):
        return bool(self.undone)

    def undo(self):
        if not self.can_undo():
            return None
        self.undone.append(self.done.pop())
        self._typing = False
        return self.done[-1]

    def redo(self):
        if not self.undone:
            return None
        self.done.append(self.undone.pop())
        self._typing = False
        return self.done[-1]


class TextBox:
    """One Entry or Text with the menu and keys. Made by attach()."""

    def __init__(self, widget):
        import tkinter as tk
        self.tk = tk
        self.w = widget
        self.is_text = isinstance(widget, tk.Text)
        if self.is_text and self.editable():
            widget.configure(undo=True, autoseparators=True, maxundo=-1)
        self.history = None if self.is_text else History(widget.get(), self._cursor())
        self.menu = None
        widget._textbox = self
        for seq in ("<Button-3>", "<Shift-F10>", "<App>"):
            try:
                widget.bind(seq, self.popup, add="+")
            except tk.TclError:   # <App> (the Menu key) only exists on Windows
                pass
        keys = {"z": self.undo, "y": self.redo, "x": self.cut, "c": self.copy, "v": self.paste, "a": self.select_all}
        for k, fn in keys.items():
            for key in (k, k.upper()):   # Caps Lock on
                widget.bind(f"<Control-Key-{key}>", lambda e, f=fn: (f(), "break")[1])
        widget.bind("<Control-Shift-Key-Z>", lambda e: (self.redo(), "break")[1])
        if not self.is_text:
            widget.bind("<KeyRelease>", self._typed, add="+")

    # ------------------------------------------------------------ state
    def editable(self):
        return str(self.w.cget("state")) == "normal"

    def text(self):
        return self.w.get("1.0", "end-1c") if self.is_text else self.w.get()

    def selection(self):
        """(start, end) of the selection, or None."""
        try:
            if self.is_text:
                r = self.w.tag_ranges("sel")
                return (str(r[0]), str(r[1])) if r else None
            if self.w.selection_present():
                return (self.w.index("sel.first"), self.w.index("sel.last"))
        except self.tk.TclError:
            pass
        return None

    def selected_text(self):
        s = self.selection()
        if not s:
            return ""
        return self.w.get(*s) if self.is_text else self.w.get()[s[0]:s[1]]

    def clipboard(self):
        try:
            return self.w.clipboard_get()
        except self.tk.TclError:   # empty, or not text
            return ""

    def can_undo(self):
        if self.is_text:
            try:
                return bool(self.w.edit("canundo"))
            except self.tk.TclError:   # Tk before 8.7: no way to ask; offer it while editable
                return self.editable()
        return self.history.can_undo()

    def can_redo(self):
        if self.is_text:
            try:
                return bool(self.w.edit("canredo"))
            except self.tk.TclError:
                return self.editable()
        return self.history.can_redo()

    def state(self):
        return menu_state(bool(self.text()), self.selection() is not None, self.editable(), bool(self.clipboard()),
                          self.can_undo(), self.can_redo())

    # ------------------------------------------------------------ actions
    def _cursor(self):
        return self.w.index("insert")

    def _note(self, typed=False):
        if self.history is not None:
            self.history.record(self.w.get(), self.w.index("insert"), typed)

    def _typed(self, e):
        if e.keysym in ("Control_L", "Control_R", "Shift_L", "Shift_R") or e.state & 0x4:
            return
        self._note(typed=len(e.char or "") == 1 and e.char.isprintable())

    def _set(self, value, cursor):
        self.w.delete(0, "end")
        self.w.insert(0, value)
        self.w.icursor(cursor)
        self.w.selection_clear()

    def copy(self):
        t = self.selected_text()
        if t:
            self.w.clipboard_clear()
            self.w.clipboard_append(t)
        return bool(t)

    def cut(self):
        s = self.selection()
        if not s or not self.editable():
            return False
        self.copy()
        self.w.delete(*s)
        if self.is_text:
            self.w.edit_separator()
        self._note()
        return True

    def paste(self):
        t = self.clipboard()
        if not t or not self.editable():
            return False
        s = self.selection()
        if s:   # over the selection, on every platform (Tk on Linux pastes beside it)
            self.w.delete(*s)
        if not self.is_text:
            t = t.replace("\r", "").replace("\n", " ")   # one line
        self.w.insert("insert", t)
        if self.is_text:
            self.w.edit_separator()
            self.w.see("insert")
        self._note()
        return True

    def select_all(self):
        if self.is_text:
            self.w.tag_remove("sel", "1.0", "end")
            if self.text():
                self.w.tag_add("sel", "1.0", "end-1c")
            self.w.mark_set("insert", "end-1c")
        else:
            self.w.selection_range(0, "end")
            self.w.icursor("end")
        return bool(self.text())

    def undo(self):
        if not self.editable():
            return False
        if self.is_text:
            try:
                self.w.edit_undo()
                return True
            except self.tk.TclError:   # nothing to undo
                return False
        step = self.history.undo()
        if step:
            self._set(*step)
        return bool(step)

    def redo(self):
        if not self.editable():
            return False
        if self.is_text:
            try:
                self.w.edit_redo()
                return True
            except self.tk.TclError:
                return False
        step = self.history.redo()
        if step:
            self._set(*step)
        return bool(step)

    # ------------------------------------------------------------ the menu
    def build_menu(self):
        """The menu as it should be now (rebuilt each time it opens, so the greyed items are up to date)."""
        tk = self.tk
        if self.menu is None:
            opts = {}
            try:   # in the box's own colours
                opts = {"bg": self.w.cget("bg"), "fg": self.w.cget("fg"), "activebackground": self.w.cget("selectbackground"),
                        "activeforeground": self.w.cget("selectforeground") or self.w.cget("fg")}
            except tk.TclError:
                pass
            self.menu = tk.Menu(self.w, tearoff=0, **opts)
        m = self.menu
        m.delete(0, "end")
        st = self.state()
        acts = {"Undo": self.undo, "Redo": self.redo, "Cut": self.cut, "Copy": self.copy, "Paste": self.paste,
                "Select all": self.select_all}
        for label in LABELS:
            if label in ("Undo", "Redo") and not self.editable():
                continue   # a read-only box has nothing to undo
            if label == "Cut" and m.index("end") is not None:
                m.add_separator()
            if label == "Select all":
                m.add_separator()
            m.add_command(label=label, accelerator=ACCEL[label], command=acts[label],
                          state="normal" if st[label] else "disabled")
        return m

    def popup(self, e=None):
        self.w.focus_set()
        m = self.build_menu()
        if e is not None and getattr(e, "x_root", None) and e.type == self.tk.EventType.ButtonPress:
            x, y = e.x_root, e.y_root
            if self.is_text and not self.selection():   # a right-click with no selection puts the caret there
                self.w.mark_set("insert", f"@{e.x},{e.y}")
        else:   # from the keyboard: at the caret
            try:
                bx = self.w.bbox("insert")
                x = self.w.winfo_rootx() + (bx[0] if bx else 0)
                y = self.w.winfo_rooty() + (bx[1] + bx[3] if bx else self.w.winfo_height())
            except (self.tk.TclError, TypeError):
                x, y = self.w.winfo_rootx(), self.w.winfo_rooty() + self.w.winfo_height()
        try:
            m.tk_popup(x, y)
        finally:
            m.grab_release()
        return "break"


def attach(widget):
    """Gives a tk.Entry, ttk.Entry or tk.Text the right-click menu and the editing keys. Returns its TextBox."""
    return getattr(widget, "_textbox", None) or TextBox(widget)
