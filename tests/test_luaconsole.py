"""The Console tab (app/luaconsole.py): finding BizHawk's Lua Console controls, reading its output into the view,
the error colouring and unseen-error count, the line limit, sending a typed line, the history keys, copy, clear,
save to file and the "BizHawk's console" button.

winutil (the Win32 calls that read another process's window) is replaced by FakeWin, which records every call in
order. Nothing here touches a real BizHawk window, the clipboard, the network, or os.startfile (that's patched)."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

import sandbox

if not sandbox.HAS_TK:
    raise unittest.SkipTest("needs tkinter (the launcher's Windows UI)")

sandbox.get()
from app import luaconsole  # noqa: E402

CONSOLE, OUT, STATUS, BOX = 100, 11, 12, 13   # the Lua Console window and its controls (fake handles)
RICH = "WindowsForms10.RichEdit20W.app.0.141b42a_r6_ad1"
STATIC = "WindowsForms10.STATIC.app.0.141b42a_r6_ad1"
EDIT = "WindowsForms10.EDIT.app.0.141b42a_r6_ad1"
EMPTY = "The tracker's messages and any script errors show up here while a game is running.\n"
C = {"bg": "#101010", "fg": "#eeeeee", "muted": "#888888", "bar": "#202020", "line": "#333333",
     "accent": "#44aaff", "onaccent": "#000000"}


class FakeWin:
    """Stands in for app.winutil. Every call is recorded in self.calls, in order."""

    def __init__(self):
        self.calls = []        # ("children", h), ("text", h), ("set", h, text), ("enter", h)
        self.kids = []         # what children() returns: (hwnd, class name, width, height)
        self.texts = {}        # hwnd -> control text (missing means None)
        self.lengths = {}      # hwnd -> text_length override (None allowed)
        self.windows = set()   # handles that is_window() reports as alive
        self.set_ok = True     # what set_control_text() returns

    def children(self, h):
        self.calls.append(("children", h))
        return list(self.kids)

    def control_text(self, h):
        self.calls.append(("text", h))
        return self.texts.get(h)

    def is_window(self, h):
        return h in self.windows

    def text_length(self, h):
        if h in self.lengths:
            return self.lengths[h]
        t = self.texts.get(h)
        return None if t is None else len(t)

    def set_control_text(self, h, text):
        self.calls.append(("set", h, text))
        return self.set_ok

    def press_enter(self, h):
        self.calls.append(("enter", h))


def shown(view):
    return view.out.get("1.0", "end-1c")


class FakeWinCase(unittest.TestCase):
    def setUp(self):
        self.fake = FakeWin()
        p = mock.patch.object(luaconsole, "w", self.fake)
        p.start()
        self.addCleanup(p.stop)
        # os.startfile must never run for real: the save tests check the calls on this mock
        s = mock.patch.object(luaconsole.os, "startfile", create=True)
        self.startfile = s.start()
        self.addCleanup(s.stop)


class FindControls(FakeWinCase):
    def test_largest_richedit_wins(self):
        self.fake.kids = [(21, RICH, 100, 100), (22, RICH, 600, 300), (23, RICH, 400, 200)]
        self.assertEqual(luaconsole.find_controls(CONSOLE), (22, None, None))

    def test_status_is_first_static_mentioning_script(self):
        self.fake.kids = [(31, STATIC, 200, 20), (32, STATIC, 200, 20), (33, STATIC, 200, 20)]
        self.fake.texts = {31: "Output", 32: "0 scripts (1 running, 0 paused)", 33: "Script"}
        self.assertEqual(luaconsole.find_controls(CONSOLE), (None, 32, None))
        self.fake.texts = {31: "Output", 32: "Script"}
        self.assertEqual(luaconsole.find_controls(CONSOLE), (None, 32, None))

    def test_entry_is_first_short_edit(self):
        self.fake.kids = [(41, EDIT, 300, 40), (42, EDIT, 300, 20), (43, EDIT, 300, 22)]
        self.assertEqual(luaconsole.find_controls(CONSOLE), (None, None, 42))

    def test_no_children(self):
        self.fake.kids = []
        self.assertEqual(luaconsole.find_controls(CONSOLE), (None, None, None))

    def test_static_without_text_is_skipped(self):
        self.fake.kids = [(51, STATIC, 200, 20), (52, STATIC, 200, 20)]
        self.fake.texts = {52: "0 scripts (0 running, 0 paused)"}   # 51 has no text (None)
        self.assertEqual(luaconsole.find_controls(CONSOLE), (None, 52, None))


class Patterns(unittest.TestCase):
    def test_error_lines_match(self):
        for line in ("attempt to index a nil value", "stack traceback:", "File not found",
                     "LuaInterface Exception", "ERROR"):
            with self.subTest(line=line):
                self.assertIsNotNone(luaconsole.ERROR_RE.search(line))

    def test_plain_line_is_not_an_error(self):
        self.assertIsNone(luaconsole.ERROR_RE.search("Tracker loaded"))

    def test_success_line_is_good(self):
        self.assertIsNotNone(luaconsole.GOOD_RE.search("Successfully loaded"))


@unittest.skipUnless(sandbox.HAS_TK, "needs tkinter")
class ViewCase(FakeWinCase):
    """Tests that build a real ConsoleView on a hidden Tk root."""

    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        try:
            cls.root = tk.Tk()
        except tk.TclError as e:   # no screen (a runner without a display)
            raise unittest.SkipTest(f"needs a screen for Tk: {e}")
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def make_view(self, log_path=None, on_native=None):
        view = luaconsole.ConsoleView(self.root, C, log_path=log_path, on_native=on_native)
        self.addCleanup(view.frame.destroy)
        return view

    def attached(self, view):
        """Attaches to a fake console that has an output box, a status line and an input box."""
        f = self.fake
        f.kids = [(OUT, RICH, 600, 300), (STATUS, STATIC, 200, 20), (BOX, EDIT, 300, 20)]
        f.texts[STATUS] = "0 scripts (0 running, 0 paused)"
        f.windows.update((OUT, STATUS, BOX))
        view.attach(CONSOLE)

    def live_view(self):
        """A view with its controls set directly, for the input-box tests."""
        view = self.make_view()
        self.fake.windows.add(BOX)
        view.controls = (OUT, STATUS, BOX)
        return view

    def feed(self, view, text):
        self.fake.texts[OUT] = text
        return view.poll()

    def reads(self, h):
        return sum(1 for c in self.fake.calls if c == ("text", h))


class Attach(ViewCase):
    def test_detaching_says_no_game(self):
        view = self.make_view()
        self.attached(view)
        self.feed(view, "old\n")
        view.attach(None)
        self.assertEqual(view.status.cget("text"), "No game running")
        self.assertEqual(shown(view), EMPTY)
        self.assertEqual(view.controls, (None, None, None))

    def test_attach_finds_the_controls_once(self):
        view = self.make_view()
        self.fake.kids = [(OUT, RICH, 600, 300), (STATUS, STATIC, 200, 20), (BOX, EDIT, 300, 20)]
        self.fake.texts[STATUS] = "0 scripts (0 running, 0 paused)"
        self.fake.windows.update((OUT, STATUS, BOX))
        view.attach(CONSOLE)
        self.assertEqual(view.controls, (OUT, STATUS, BOX))
        self.assertEqual(view.text, "")
        self.assertEqual(shown(view), "")
        self.assertEqual(self.fake.calls.count(("children", CONSOLE)), 1)
        view.attach(CONSOLE)   # the same handle again: nothing is searched again
        self.assertEqual(self.fake.calls.count(("children", CONSOLE)), 1)


class Poll(ViewCase):
    def test_no_console_returns_zero(self):
        view = self.make_view()
        self.assertEqual(view.poll(), 0)

    def test_reads_lines_and_tags_errors(self):
        view = self.make_view()
        self.attached(view)
        n = self.feed(view, "Tracker loaded\r\nattempt to call nil\r\n")
        self.assertEqual(n, 1)
        self.assertEqual(shown(view), "Tracker loaded\nattempt to call nil\n")
        self.assertEqual(view.text, "Tracker loaded\nattempt to call nil\n")
        self.assertIn("err", view.out.tag_names("2.0"))
        self.assertNotIn("err", view.out.tag_names("1.0"))

    def test_success_line_is_tagged_good(self):
        view = self.make_view()
        self.attached(view)
        self.assertEqual(self.feed(view, "Successfully loaded\n"), 0)
        self.assertIn("good", view.out.tag_names("1.0"))

    def test_errors_counted_only_while_hidden(self):
        view = self.make_view()
        self.attached(view)
        self.assertEqual(self.feed(view, "attempt to x\n"), 1)
        view.set_visible(True)
        self.assertEqual(view.errors_unseen, 0)
        self.assertEqual(self.feed(view, "attempt to x\nfailed here\n"), 0)   # seen while visible: not counted
        view.set_visible(False)
        self.assertEqual(self.feed(view, "attempt to x\nfailed here\nnil value\n"), 1)

    def test_unchanged_length_skips_the_read(self):
        view = self.make_view()
        self.attached(view)
        self.feed(view, "l1\nl2\n")
        self.fake.calls.clear()
        view.poll()
        self.assertEqual(self.reads(OUT), 0)

    def test_new_text_appends_only_the_new_part(self):
        view = self.make_view()
        self.attached(view)
        self.feed(view, "a\n")
        self.feed(view, "a\nb\n")
        self.assertEqual(shown(view), "a\nb\n")
        self.assertEqual(view.text, "a\nb\n")

    def test_cleared_console_starts_over(self):
        view = self.make_view()
        self.attached(view)
        self.feed(view, "old line\n")
        self.feed(view, "new\n")
        self.assertEqual(shown(view), "new\n")
        self.assertEqual(view.text, "new\n")

    def test_no_length_changes_nothing(self):
        view = self.make_view()
        self.attached(view)
        view.errors_unseen = 4
        self.fake.lengths[OUT] = None
        self.assertEqual(self.feed(view, "attempt to x\n"), 4)
        self.assertEqual(shown(view), "")
        self.assertEqual(view.text, "")

    def test_output_gone_is_found_again(self):
        view = self.make_view()
        self.attached(view)
        self.feed(view, "x\n")
        view.errors_unseen = 2
        kids = self.fake.kids
        self.fake.kids = []
        self.fake.windows.discard(OUT)
        before = self.fake.calls.count(("children", CONSOLE))
        self.assertEqual(view.poll(), 2)
        self.assertEqual(self.fake.calls.count(("children", CONSOLE)), before + 1)
        self.assertEqual(view.controls, (None, None, None))
        self.fake.kids = kids
        self.fake.windows.add(OUT)
        self.assertEqual(self.feed(view, "x\nmore\n"), 2)
        self.assertEqual(shown(view), "x\nmore\n")

    def test_status_label_is_throttled(self):
        view = self.make_view()
        self.attached(view)
        view.last_read = 0
        self.fake.texts[STATUS] = "  1 script (1 running)  "
        self.feed(view, "")                       # no output yet; the status line is still read
        self.assertEqual(view.status.cget("text"), "1 script (1 running)")
        self.fake.texts[STATUS] = "2 scripts (2 running)"
        self.feed(view, "")                       # within 2 s of the last read: not updated
        self.assertEqual(view.status.cget("text"), "1 script (1 running)")

    def test_log_file_is_utf8_and_gets_each_chunk(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        log = os.path.join(tmp, "console.log")
        view = self.make_view(log_path=log)
        self.attached(view)
        self.feed(view, "Pokémon · Route 101\n")
        self.feed(view, "Pokémon · Route 101\nsecond\n")
        with open(log, encoding="utf-8") as f:
            self.assertEqual(f.read(), "Pokémon · Route 101\nsecond\n")

    def test_missing_log_folder_does_not_raise(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        view = self.make_view(log_path=os.path.join(tmp, "missing", "console.log"))
        self.attached(view)
        self.feed(view, "x\n")
        self.assertEqual(shown(view), "x\n")


class LineLimit(ViewCase):
    def test_keeps_only_the_last_lines(self):
        view = self.make_view()
        self.attached(view)
        with mock.patch.object(luaconsole, "MAX_LINES", 5):
            self.feed(view, "".join(f"l{i}\n" for i in range(1, 9)))
        # end-1c is line 9 (8 lines plus the empty last one), extra = 4, so lines 1-4 go
        self.assertEqual(shown(view), "l5\nl6\nl7\nl8\n")


class RunLine(ViewCase):
    def test_blank_line_does_nothing(self):
        view = self.live_view()
        for text in ("", "   "):
            with self.subTest(text=text):
                view.entry.delete(0, "end")
                view.entry.insert(0, text)
                view.run_line()
                self.assertEqual(self.fake.calls, [])
                self.assertEqual(view.history, [])

    def test_no_input_box(self):
        view = self.make_view()
        view.controls = (OUT, STATUS, None)
        view.entry.insert(0, "print(1)")
        view.run_line()
        self.assertEqual(view.status.cget("text"), "This BizHawk's console has no input box")
        self.assertEqual(view.entry.get(), "print(1)")
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(view.history, [])

    def test_line_goes_into_the_console_box(self):
        view = self.live_view()
        view.entry.insert(0, "  print(1)  ")
        self.fake.calls.clear()
        view.run_line()
        self.assertEqual(self.fake.calls, [("set", BOX, "print(1)"), ("enter", BOX)])
        self.assertEqual(view.entry.get(), "")
        self.assertEqual(view.history, ["print(1)"])
        self.assertEqual(view.hpos, 1)

    def test_refused_text_is_not_entered(self):
        view = self.live_view()
        self.fake.set_ok = False
        view.entry.insert(0, "print(1)")
        self.fake.calls.clear()
        view.run_line()
        self.assertEqual(self.fake.calls, [("set", BOX, "print(1)")])


class History(ViewCase):
    def type_and_run(self, view, text):
        view.entry.delete(0, "end")
        view.entry.insert(0, text)
        view.run_line()

    def test_up_and_down_walk_the_history(self):
        view = self.live_view()
        self.type_and_run(view, "a")
        self.type_and_run(view, "b")

        def step(d):
            view.history_step(d)
            return view.entry.get()
        self.assertEqual(step(-1), "b")
        self.assertEqual(step(-1), "a")
        self.assertEqual(step(-1), "a")   # clamped at the first line
        self.assertEqual(step(1), "b")
        self.assertEqual(step(1), "")     # past the end: an empty line
        self.assertEqual(step(1), "")

    def test_empty_history_leaves_the_text(self):
        view = self.live_view()
        view.entry.insert(0, "xyz")
        view.history_step(-1)
        self.assertEqual(view.entry.get(), "xyz")


class Actions(ViewCase):
    def test_copy_puts_the_whole_view_on_the_clipboard(self):
        view = self.make_view()
        self.attached(view)
        self.feed(view, "l1\nattempt to x\n")
        cleared, appended = [], []
        view.frame.clipboard_clear = lambda: cleared.append(True)
        view.frame.clipboard_append = lambda s: appended.append(s)
        view.copy()
        self.assertEqual(cleared, [True])
        self.assertEqual(appended, [shown(view)])

    def test_clear_keeps_the_console_text(self):
        view = self.make_view()
        self.attached(view)
        self.feed(view, "one\ntwo\n")
        view.clear()
        self.assertEqual(shown(view), "")
        self.assertEqual(view.text, "one\ntwo\n")
        view.poll()                               # same length as before: nothing comes back
        self.assertEqual(shown(view), "")

    def test_save_writes_the_view_to_a_file(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        view = self.make_view(log_path=os.path.join(tmp, "console.log"))
        self.attached(view)
        self.feed(view, "Pokémon ok\nattempt to x\n")
        with mock.patch.object(luaconsole.time, "strftime", return_value=" 20261219-230000.txt"):
            view.save()
        path = os.path.join(tmp, "console 20261219-230000.txt")
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), shown(view))
        self.startfile.assert_called_once_with(tmp)

    def test_save_without_a_log_path_does_nothing(self):
        view = self.make_view()
        self.attached(view)
        self.feed(view, "x\n")
        with mock.patch("builtins.open") as op:
            view.save()
        op.assert_not_called()
        self.startfile.assert_not_called()

    def test_save_survives_startfile_failing(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        view = self.make_view(log_path=os.path.join(tmp, "console.log"))
        self.attached(view)
        self.feed(view, "x\n")
        self.startfile.side_effect = OSError("no file association")
        with mock.patch.object(luaconsole.time, "strftime", return_value=" 20261219-230000.txt"):
            view.save()                           # no exception
        self.assertTrue(os.path.exists(os.path.join(tmp, "console 20261219-230000.txt")))

    def test_native_calls_on_native_once(self):
        calls = []
        view = self.make_view(on_native=lambda: calls.append("native"))
        view.native()
        self.assertEqual(calls, ["native"])

    def test_native_without_a_callback(self):
        view = self.make_view()
        self.assertIsNone(view.on_native)
        view.native()                             # no error


if __name__ == "__main__":
    unittest.main()
