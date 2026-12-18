"""Right-click Cut / Copy / Paste / Select all and the editing keys in the launcher's own Tk text boxes (pc-setup#44):
the Rules panel's search box and rules, the Lua console's line and output (app/textmenu.py).

The decisions (what's greyed out, the one-line box's undo history) run everywhere; the boxes themselves need tkinter
and a screen, and skip without them."""
import os
import re
import unittest

import sandbox

box = sandbox.get()
from app import textmenu  # noqa: E402  (imports without tkinter)

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(box.root, "Launcher", "app")


class MenuState(unittest.TestCase):
    def test_what_is_greyed_out(self):
        st = textmenu.menu_state
        all_on = st(True, True, True, True, True, True)
        self.assertEqual(all_on, dict.fromkeys(textmenu.LABELS, True))
        # nothing selected: no Cut or Copy
        s = st(has_text=True, has_selection=False, editable=True, can_paste=True)
        self.assertEqual((s["Cut"], s["Copy"], s["Paste"], s["Select all"]), (False, False, True, True))
        # read-only (the rules, the console's output): Copy and Select all only
        s = st(has_text=True, has_selection=True, editable=False, can_paste=True, can_undo=True, can_redo=True)
        self.assertEqual([k for k, v in s.items() if v], ["Copy", "Select all"])
        # an empty box with an empty clipboard: nothing at all
        self.assertFalse(any(st(False, False, True, False).values()))
        # undo / redo only when there is a step to take
        s = st(True, False, True, False, can_undo=True, can_redo=False)
        self.assertEqual((s["Undo"], s["Redo"]), (True, False))

    def test_every_item_has_its_key(self):
        self.assertEqual(textmenu.ACCEL, {"Undo": "Ctrl+Z", "Redo": "Ctrl+Y", "Cut": "Ctrl+X", "Copy": "Ctrl+C",
                                          "Paste": "Ctrl+V", "Select all": "Ctrl+A"})


class OneLineUndo(unittest.TestCase):
    def test_undo_and_redo(self):
        h = textmenu.History("", 0)
        self.assertFalse(h.can_undo())
        for i, word in enumerate(("w", "wa", "wal", "wall")):
            h.record(word, i + 1, typed=True)     # a word typed letter by letter is one step
        h.record("wall ", 5, typed=True)
        h.record("wall Brawly", 11)                # a paste is a step of its own
        self.assertEqual(h.undo(), ("wall ", 5))
        self.assertEqual(h.undo(), ("wall", 4))
        self.assertEqual(h.undo(), ("", 0))
        self.assertIsNone(h.undo())
        self.assertEqual(h.redo(), ("wall", 4))
        self.assertTrue(h.can_redo())
        h.record("walk", 4)                        # a new change drops what was undone
        self.assertFalse(h.can_redo())
        self.assertIsNone(h.redo())
        self.assertFalse(h.record("walk", 4))      # no change, no step

    def test_the_history_is_bounded(self):
        h = textmenu.History(limit=5)
        for i in range(20):
            h.record(str(i), 1)
        self.assertEqual(len(h.done), 5)
        self.assertEqual(h.value, "19")


class EveryBoxHasIt(unittest.TestCase):
    """Each Tk text box the launcher makes is attached (a new one without the menu fails here)."""

    def test_the_boxes(self):
        for name in os.listdir(APP):
            if not name.endswith(".py") or name == "textmenu.py":
                continue
            with open(os.path.join(APP, name), encoding="utf-8") as f:
                src = f.read()
            made = re.findall(r"(\w+(?:\.\w+)?) = (?:tk|ttk)\.(?:Entry|Text)\(", src)
            for var in made:
                with self.subTest(file=name, box=var):
                    self.assertIn(f"textmenu.attach({var})", src)
        host = open(os.path.join(APP, "host.py"), encoding="utf-8").read()
        lua = open(os.path.join(APP, "luaconsole.py"), encoding="utf-8").read()
        self.assertIn("textmenu.attach(ent)", host)
        self.assertIn("textmenu.attach(txt)", host)
        self.assertIn("textmenu.attach(self.entry)", lua)
        self.assertIn("textmenu.attach(self.out)", lua)


@sandbox.needs_tk
class TkBoxes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        try:
            cls.root = tk.Tk()
        except tk.TclError as e:   # no screen (a Linux runner without a display)
            raise unittest.SkipTest(f"needs a screen for Tk: {e}")
        cls.root.geometry("400x300-6000-6000")   # off screen: tests never flash a window at the player
        cls.tk = tk

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        tk = self.tk
        self.entry = tk.Entry(self.root)
        self.entry.pack()
        self.text = tk.Text(self.root, height=4)
        self.text.pack()
        self.addCleanup(self.entry.destroy)
        self.addCleanup(self.text.destroy)
        self.e = textmenu.attach(self.entry)
        self.t = textmenu.attach(self.text)
        self.root.clipboard_clear()
        self.root.update()

    def put(self, s):
        self.root.clipboard_clear()
        self.root.clipboard_append(s)

    def items(self, tb):
        m = tb.build_menu()
        out = {}
        for i in range(m.index("end") + 1):
            if m.type(i) == "command":
                out[m.entrycget(i, "label")] = m.entrycget(i, "state")
        return m, out

    def click(self, tb, label):
        m, _ = self.items(tb)
        for i in range(m.index("end") + 1):
            if m.type(i) == "command" and m.entrycget(i, "label") == label:
                return m.invoke(i)
        self.fail(f"no {label} in the menu")

    def key(self, widget, seq):
        widget.focus_force()
        self.root.update()
        widget.event_generate(seq)
        self.root.update()

    # ------------------------------------------------------------ one-line box
    def test_entry_copy_cut_paste_select_all(self):
        self.entry.insert(0, "Leader Brawly")
        self.entry.selection_range(7, 13)               # "Brawly"
        self.click(self.e, "Copy")
        self.assertEqual(self.root.clipboard_get(), "Brawly")
        self.assertEqual(self.entry.get(), "Leader Brawly")   # copy leaves the text alone
        self.click(self.e, "Cut")
        self.assertEqual(self.root.clipboard_get(), "Brawly")
        self.assertEqual(self.entry.get(), "Leader ")
        self.put("Roxanne")
        self.entry.icursor(0)
        self.click(self.e, "Paste")                     # at the caret
        self.assertEqual(self.entry.get(), "RoxanneLeader ")
        self.entry.selection_range(0, 7)
        self.put("Gym ")
        self.click(self.e, "Paste")                     # over the selection
        self.assertEqual(self.entry.get(), "Gym Leader ")
        self.click(self.e, "Select all")
        self.assertEqual(self.e.selected_text(), "Gym Leader ")
        self.assertEqual(self.e.selection(), (0, len("Gym Leader ")))

    def test_entry_paste_is_one_line(self):
        self.put("one\ntwo\r\n")
        self.click(self.e, "Paste")
        self.assertEqual(self.entry.get(), "one two ")

    def test_entry_greyed_out(self):
        _, it = self.items(self.e)
        self.assertEqual(it, {"Undo": "disabled", "Redo": "disabled", "Cut": "disabled", "Copy": "disabled",
                              "Paste": "disabled", "Select all": "disabled"})
        self.entry.insert(0, "abc")
        self.e._note()
        self.put("x")
        _, it = self.items(self.e)
        self.assertEqual((it["Cut"], it["Copy"], it["Paste"], it["Select all"], it["Undo"]),
                         ("disabled", "disabled", "normal", "normal", "normal"))
        self.entry.selection_range(0, 1)
        _, it = self.items(self.e)
        self.assertEqual((it["Cut"], it["Copy"]), ("normal", "normal"))
        self.entry.configure(state="readonly")
        _, it = self.items(self.e)
        self.assertEqual(it, {"Cut": "disabled", "Copy": "normal", "Paste": "disabled", "Select all": "normal"})
        self.assertFalse(self.e.paste())
        self.assertFalse(self.e.cut())
        self.assertEqual(self.entry.get(), "abc")

    def test_entry_keys(self):
        self.entry.insert(0, "Kaizo run")
        self.e._note()
        self.key(self.entry, "<Control-a>")
        self.assertEqual(self.e.selected_text(), "Kaizo run")
        self.key(self.entry, "<Control-c>")
        self.assertEqual(self.root.clipboard_get(), "Kaizo run")
        self.entry.selection_range(0, 6)
        self.key(self.entry, "<Control-x>")
        self.assertEqual((self.entry.get(), self.root.clipboard_get()), ("run", "Kaizo "))
        self.entry.icursor("end")
        self.key(self.entry, "<Control-v>")
        self.assertEqual(self.entry.get(), "runKaizo ")
        self.key(self.entry, "<Control-z>")
        self.assertEqual(self.entry.get(), "run")
        self.key(self.entry, "<Control-z>")
        self.assertEqual(self.entry.get(), "Kaizo run")
        self.key(self.entry, "<Control-y>")
        self.assertEqual(self.entry.get(), "run")
        self.key(self.entry, "<Control-Shift-Z>")
        self.assertEqual(self.entry.get(), "runKaizo ")

    # ------------------------------------------------------------ many-line box
    def test_text_copy_cut_paste_select_all_undo(self):
        self.text.insert("1.0", "Rule 1\nNo items in battle")
        self.text.edit_reset()
        self.text.tag_add("sel", "2.0", "2.8")       # "No items"
        self.click(self.t, "Copy")
        self.assertEqual(self.root.clipboard_get(), "No items")
        self.click(self.t, "Cut")
        self.assertEqual(self.t.text(), "Rule 1\n in battle")
        self.text.mark_set("insert", "1.0")
        self.click(self.t, "Paste")
        self.assertEqual(self.t.text(), "No itemsRule 1\n in battle")
        self.click(self.t, "Select all")
        self.assertEqual(self.t.selected_text(), "No itemsRule 1\n in battle")
        self.click(self.t, "Undo")
        self.assertEqual(self.t.text(), "Rule 1\n in battle")
        self.key(self.text, "<Control-y>")
        self.assertEqual(self.t.text(), "No itemsRule 1\n in battle")

    def test_read_only_text_offers_copy_and_select_all(self):
        self.text.insert("1.0", "The rules")
        self.text.configure(state="disabled")      # how the Rules panel and the console's output are
        ro = textmenu.attach(self.text)
        _, it = self.items(ro)
        self.assertEqual(it, {"Cut": "disabled", "Copy": "disabled", "Paste": "disabled", "Select all": "normal"})
        self.click(ro, "Select all")
        _, it = self.items(ro)
        self.assertEqual(it["Copy"], "normal")
        self.click(ro, "Copy")
        self.assertEqual(self.root.clipboard_get(), "The rules")
        self.put("x")
        self.assertFalse(ro.paste())
        self.assertEqual(ro.text(), "The rules")

    def test_right_click_and_menu_key_open_it(self):
        self.entry.insert(0, "abc")
        opened = []
        self.e.build_menu()
        self.e.menu.tk_popup = lambda x, y: opened.append((x, y))   # don't really show it (it would wait for a click)
        self.key(self.entry, "<Shift-F10>")
        self.entry.event_generate("<Button-3>", x=5, y=5)
        self.root.update()
        self.assertEqual(len(opened), 2)
        self.assertEqual(self.root.focus_get(), self.entry)


if __name__ == "__main__":
    unittest.main()
