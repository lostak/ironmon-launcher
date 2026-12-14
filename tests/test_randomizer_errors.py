"""The randomizer's failures in plain words (2026-12-14), and a seed that still gets made on a PC short of memory.

core.run_randomizer gave a failed run's last six lines of Java output and nothing else, so "Could not reserve enough
space for 4718592KB object heap" (a 32-bit Java, or a PC that can't spare 4.5 GB) stopped a player for good. Now:
Java's memory is asked for again with less (2 GB, then 1 GB) when it can't be reserved; a hung randomizer is stopped
after RANDOMIZER_TIMEOUT; and every known failure says what went wrong and what to do on the first line, with the
output under "Details:" (the page folds it away with a Copy button). The randomizer itself is faked here.
"""
import os
import subprocess
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
core = box.core
UI = os.path.join(os.path.dirname(core.__file__), "..", "ui", "index.html")


class FakeJava:
    """Stands in for subprocess.run: answers each run with the next output; "ok" writes the ROM and succeeds."""
    def __init__(self, *outputs):
        self.outputs, self.cmds, self.kw = list(outputs), [], []

    def __call__(self, cmd, **kw):
        self.cmds.append(cmd)
        self.kw.append(kw)
        out = self.outputs.pop(0)
        if isinstance(out, BaseException):
            raise out
        if out == "ok":
            with open(cmd[cmd.index("-o") + 1], "wb") as f:
                f.write(b"rom")
            return subprocess.CompletedProcess(cmd, 0, "Randomized successfully!\n", "")
        return subprocess.CompletedProcess(cmd, 1, "", out)


HEAP = ("Error occurred during initialization of VM\n"
        "Could not reserve enough space for 4718592KB object heap\n")


class RandomizerErrors(unittest.TestCase):
    def setUp(self):
        self.out = os.path.join(core.DATA, "test-seed.gba")
        self.addCleanup(lambda: os.path.exists(self.out) and os.remove(self.out))
        p = mock.patch.object(core, "java_path", lambda: "java")
        p.start()
        self.addCleanup(p.stop)

    def run_with(self, fake):
        with mock.patch.object(core.subprocess, "run", fake):
            core.run_randomizer("s.rnqs", "in.gba", self.out)

    def fails_with(self, fake):
        with self.assertRaises(core.LaunchError) as cm:
            self.run_with(fake)
        return str(cm.exception)

    def test_less_memory_when_java_cant_reserve_it(self):
        fake = FakeJava(HEAP, "ok")
        self.run_with(fake)
        self.assertEqual([c[1] for c in fake.cmds], ["-Xmx4608M", "-Xmx2048M"])
        self.assertTrue(os.path.exists(self.out))
        self.assertEqual(fake.kw[0]["timeout"], core.RANDOMIZER_TIMEOUT)

    def test_not_even_1_gb(self):
        fake = FakeJava(HEAP, HEAP, HEAP)
        msg = self.fails_with(fake)
        self.assertEqual(len(fake.cmds), len(core.RANDOMIZER_HEAPS))
        head, details = msg.split("\nDetails:\n")
        self.assertEqual(head.split(". ")[0], "The randomizer failed")
        self.assertIn("Java couldn't set aside enough memory", head)
        self.assertIn("64-bit Java 21", head)
        self.assertIn("Could not reserve enough space", details)

    def test_other_failures_are_not_retried(self):
        fake = FakeJava("Exception in thread main java.lang.OutOfMemoryError: Java heap space")
        msg = self.fails_with(fake)
        self.assertEqual(len(fake.cmds), 1)
        self.assertIn("It ran out of memory. Close other big programs", msg)

    def test_known_failures_say_what_to_do(self):
        cases = {
            "java.lang.UnsupportedClassVersionError: has been compiled by a more recent version": "too old",
            "Error: Unable to access jarfile PokeRandoZX.jar": "missing or damaged",
            "java.io.IOException: There is not enough space on the disk": "disk is full",
            "java.nio.file.AccessDeniedException: Emerald Kaizo AutoRandomized.gba": "wouldn't let it write",
            "The process cannot access the file because it is being used by another process": "OneDrive",
            "# A fatal error has been detected by the Java Runtime Environment:\n# hs_err_pid123.log": "Java crashed",
            "Invalid settings file": "didn't accept this ruleset's settings",
            "Error: could not load ROM in.gba": "couldn't read the ROM",
        }
        for out, says in cases.items():
            with self.subTest(out=out):
                msg = self.fails_with(FakeJava(out))
                self.assertTrue(msg.startswith("The randomizer failed. "), msg)
                self.assertIn(says, msg.split("\nDetails:\n")[0])
                self.assertIn(out.splitlines()[-1], msg.split("\nDetails:\n")[1])

    def test_an_unknown_failure_still_shows_the_output(self):
        msg = self.fails_with(FakeJava("something odd\nline 2"))
        self.assertIn("didn't say why", msg)
        self.assertTrue(msg.endswith("\nDetails:\nsomething odd\nline 2"))
        msg = self.fails_with(FakeJava(""))
        self.assertNotIn("Details", msg)

    def test_a_hung_randomizer_is_stopped(self):
        msg = self.fails_with(FakeJava(subprocess.TimeoutExpired(["java"], core.RANDOMIZER_TIMEOUT)))
        self.assertIn(f"didn't finish in {core.RANDOMIZER_TIMEOUT // 60} minutes", msg)

    def test_java_that_wont_start(self):
        msg = self.fails_with(FakeJava(OSError("[WinError 193] %1 is not a valid Win32 application")))
        self.assertIn("Java couldn't be started", msg)
        self.assertIn("WinError 193", msg)

    def test_a_seed_file_in_use(self):
        with open(self.out, "wb") as f:
            f.write(b"old")
        with mock.patch.object(core.os, "remove", side_effect=PermissionError(13, "being used by another process")):
            msg = self.fails_with(FakeJava("ok"))
        self.assertIn("Windows wouldn't let it write the new ROM", msg)
        self.assertIn("test-seed.gba", msg)

    def test_no_java(self):
        with mock.patch.object(core, "java_path", lambda: None):
            self.assertIn("Java wasn't found", self.fails_with(FakeJava()))

    def test_explain(self):
        self.assertIsNone(core.explain_randomizer("Randomized successfully"))
        self.assertIsNone(core.explain_randomizer(None))
        what, fix = core.explain_randomizer("Invalid maximum heap size: -Xmx4608M")
        self.assertIn("memory", what)

    def test_page_folds_the_details_away(self):
        with open(UI, encoding="utf-8") as f:
            html = f.read()
        for bit in ("function jobErrHtml(msg)", 'indexOf("\\nDetails:\\n")', '<details class="jobdet">',
                    "<pre>${esc(det)}</pre>", "data-copydet", "Couldn't start.</b> ${jobErrHtml(j.error)}",
                    'if(m.startsWith("the randomizer failed"))return "error.randomizer_failed";'):
            self.assertIn(bit, html)


if __name__ == "__main__":
    unittest.main()
