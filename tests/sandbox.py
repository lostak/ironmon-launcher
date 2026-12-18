"""A throwaway copy of the Ironmon folder for tests, so nothing touches the real data.

The launcher works out every path from where its code lives (core.ROOT is the folder above
Launcher\\). So the suite copies the launcher's code into a temp folder shaped like the real one and
imports it from there:

    <temp>\\ironmon-tests-XXXX\\
        Launcher\\           app, ui, lua, assets, tools, ironmon_launcher.pyw  (data\\ starts empty)
        modules\\            rulesets, gen12 (without _src), romtools, stats
        docs\\               index.json and pages\\ (the Help tab, /api/help)
        Randomizer\\         PokeRandoZX.jar
        ROM\\Emerald\\       a copy of the real Emerald ROM (only if it exists)
        Ironmon-Tracker\\    empty (roll() writes the attempt counter and the seed here)
        OneDrive\\           the attempt-log backup goes here instead of the real OneDrive

The real attempts.json, state.json, Tracker and OneDrive backup are never opened.
Set IRONMON_KEEP_SANDBOX=1 to keep the folder after the run for a look.
"""
import atexit
import os
import shutil
import socket
import sys
import tempfile
import unittest

import hermetic

REAL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # C:\Users\<you>\Ironmon
REAL_EMERALD = os.path.join(REAL_ROOT, "ROM", "Emerald", "Emerald.gba")
REVIEW = os.path.join(REAL_ROOT, "REVIEW.md")

hermetic.offline()   # however the tests are started (run_tests.py, python -m unittest), none of them reaches the internet

_box = None
KNOWN_ISSUES = {}   # "module.Class.test" -> "REVIEW #n: why"


def known_issue(ref, why=""):
    """Marks a test that fails until the launcher fixes REVIEW.md item `ref` (e.g. "#1").

    It runs as an expected failure. Once the fix lands, the test passes, unittest reports an
    "unexpected success" and the run fails, which is the cue to delete this marker.
    """
    def deco(fn):
        KNOWN_ISSUES[f"{fn.__module__}.{fn.__qualname__}"] = f"REVIEW {ref}: {why}".rstrip(": ")
        fn.__known_issue__ = ref
        return unittest.expectedFailure(fn)
    return deco


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _copytree(src, dst, skip=()):
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", *skip))


class Sandbox:
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="ironmon-tests-")
        launcher = os.path.join(self.root, "Launcher")
        os.makedirs(launcher)
        src = os.path.join(REAL_ROOT, "Launcher")
        for d in ("app", "ui", "lua", "assets", "tools"):
            if os.path.isdir(os.path.join(src, d)):
                _copytree(os.path.join(src, d), os.path.join(launcher, d))
        for f in os.listdir(src):
            if f.endswith((".pyw", ".py", ".md")):
                shutil.copy2(os.path.join(src, f), launcher)
        for m in ("rulesets", "gen12", "romtools", "stats"):
            p = os.path.join(REAL_ROOT, "modules", m)
            if os.path.isdir(p):
                _copytree(p, os.path.join(self.root, "modules", m), skip=("_src",))
        # the Help tab reads docs/ from the install root (server.DOCS_DIR); the build and the updater ship it too
        _copytree(os.path.join(REAL_ROOT, "docs"), os.path.join(self.root, "docs"))
        jar = os.path.join(REAL_ROOT, "Randomizer", "PokeRandoZX.jar")
        os.makedirs(os.path.join(self.root, "Randomizer"))
        if os.path.exists(jar):
            shutil.copy2(jar, os.path.join(self.root, "Randomizer"))
        os.makedirs(os.path.join(self.root, "ROM", "Emerald"))
        self.has_emerald = os.path.exists(REAL_EMERALD)
        if self.has_emerald:
            shutil.copy2(REAL_EMERALD, os.path.join(self.root, "ROM", "Emerald", "Emerald.gba"))
        os.makedirs(os.path.join(self.root, "Ironmon-Tracker"))
        os.makedirs(os.path.join(self.root, "OneDrive"))

        # Environment the launcher reads at import time
        os.environ["OneDrive"] = os.path.join(self.root, "OneDrive")
        self.port = free_port()
        os.environ["IRONMON_PORT"] = str(self.port)
        # no background chores on the test server: the update check would ask GitHub (30 s after the start, so only
        # on a slow run), and the nightly backup would write zips while the backup tests count them
        os.environ["IRONMON_NO_UPDATE_CHECK"] = "1"
        os.environ["IRONMON_NO_NIGHTLY"] = "1"

        sys.path.insert(0, launcher)
        sys.path.insert(0, os.path.join(self.root, "modules", "romtools"))
        from app import core, catalog, attempts, backup, server   # noqa: E402  (sandbox copies)
        assert core.ROOT == self.root, f"launcher resolved ROOT to {core.ROOT}, not the sandbox"
        backup.soon = lambda: None          # no background copies while tests run
        from app import updater
        updater.gh_path = lambda: None      # the GitHub CLI is never run: it would go online behind the socket guard's back
        self.core, self.catalog, self.attempts, self.backup, self.server = core, catalog, attempts, backup, server
        import romtools
        self.romtools = romtools
        self.httpd = None

    def start_server(self):
        if not self.httpd:
            self.httpd = self.server.serve()
        return self.port

    def reset_log(self):
        """Empty attempt log and event files."""
        for p in (self.attempts.LOG_FILE, self.core.TRACKER_EVENTS, self.core.GB_EVENTS):
            if os.path.exists(p):
                os.remove(p)

    def close(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
        if os.environ.get("IRONMON_KEEP_SANDBOX"):
            print(f"\nSandbox kept at {self.root}")
        else:
            shutil.rmtree(self.root, ignore_errors=True)


try:
    import tkinter  # noqa: F401  (the launcher UI; missing on Linux runners without python3-tk)
    HAS_TK = True
except ImportError:
    HAS_TK = False
needs_tk = __import__("unittest").skipUnless(HAS_TK, "needs tkinter (the launcher's Windows UI)")


def get():
    global _box
    if _box is None:
        _box = Sandbox()
        atexit.register(_box.close)
    return _box
