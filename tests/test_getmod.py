"""Mods tab "Download in a terminal" (app/getmod.py): open_terminal starts the planned PowerShell window (Popen faked,
nothing runs) and check_downloads sets aside downloads that don't match the official release. A fake mods library and
temp folders stand in for modules/mods; one test uses the real ironmods catalog with a junk file."""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
core = box.core
from app import getmod  # noqa: E402

MODS = os.path.join(sandbox.REAL_ROOT, "modules", "mods")
STAMP = "20261219-010203"
NO_TERMINAL = "That mod has no GitHub release file to download. Use its page link."


class FakeLib:
    def __init__(self, root, mods=(), verify=None):
        self.p = {"mods": os.path.join(root, "Mods"), "removed": os.path.join(root, "Mods", "removed")}
        self.mods = list(mods)
        self.verify = verify or {}   # dest path -> result dict, or an Exception to raise
        self.calls = []

    def list(self):
        return self.mods

    def verify_download(self, mod_id, path):
        self.calls.append((mod_id, path))
        r = self.verify.get(path, {"ok": True, "text": "fine"})
        if isinstance(r, Exception):
            raise r
        return r


def write(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


def asset(dest, name=None, **extra):
    a = {"name": name or os.path.basename(dest), "dest": dest}
    a.update(extra)
    return a


class OpenTerminal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def use(self, lib):
        """Patches the mods library, Popen and the console flag; returns the Popen mock (stopped at cleanup)."""
        for p in (mock.patch.object(core, "mods_lib", lambda: lib),
                  mock.patch.object(getmod.subprocess, "CREATE_NEW_CONSOLE", 16, create=True)):
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(getmod.subprocess, "Popen")
        popen = p.start()
        self.addCleanup(p.stop)
        return popen

    def test_no_mods_module(self):
        popen = self.use(None)
        self.assertEqual(getmod.open_terminal("7"), (404, {"error": "The mods module isn't installed."}))
        popen.assert_not_called()

    def test_no_terminal_plan_is_400(self):
        mods = [{"id": "8", "get_it": None}, {"id": "9", "get_it": {"terminal": None}}, {"id": "10", "get_it": {}}]
        lib = FakeLib(self.tmp, mods)
        popen = self.use(lib)
        for mod_id in (99, "8", "9", "10"):   # 99 is unknown
            with self.subTest(mod_id=mod_id):
                self.assertEqual(getmod.open_terminal(mod_id), (400, {"error": NO_TERMINAL}))
        popen.assert_not_called()
        self.assertFalse(os.path.isdir(lib.p["mods"]))

    def test_starts_the_planned_window(self):
        plan = ["powershell.exe", "-NoExit", "x"]
        lib = FakeLib(self.tmp, [{"id": "7", "get_it": {"terminal": plan}}])
        popen = self.use(lib)
        self.assertFalse(os.path.isdir(lib.p["mods"]))
        self.assertEqual(getmod.open_terminal(7), (200, {"ok": True}))
        self.assertTrue(os.path.isdir(lib.p["mods"]))
        popen.assert_called_once_with(plan, creationflags=16, cwd=lib.p["mods"])

    def test_picks_the_mod_with_the_matching_id(self):
        first = ["cmd.exe", "/c", "echo first"]
        second = ["powershell.exe", "-NoExit", "second"]
        lib = FakeLib(self.tmp, [{"id": "6", "get_it": {"terminal": first}},
                                 {"id": "7", "get_it": {"terminal": second}}])
        popen = self.use(lib)
        self.assertEqual(getmod.open_terminal(7), (200, {"ok": True}))
        popen.assert_called_once_with(second, creationflags=16, cwd=lib.p["mods"])

    def test_server_passes_getcmd_through(self):
        plan = ["powershell.exe", "-NoExit", "x"]
        lib = FakeLib(self.tmp, [{"id": "7", "get_it": {"terminal": plan}}])
        popen = self.use(lib)
        with mock.patch.dict("sys.modules", {"ironmods": mock.Mock(ModsError=RuntimeError)}):
            self.assertEqual(box.server.mods_post("getcmd", {"id": "7"}), (200, {"ok": True}))
        popen.assert_called_once_with(plan, creationflags=16, cwd=lib.p["mods"])


class CheckDownloads(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.strftime = mock.patch.object(getmod.time, "strftime", return_value=STAMP)
        self.strftime.start()
        self.addCleanup(self.strftime.stop)

    def lib(self, mods=(), verify=None):
        return FakeLib(self.tmp, mods, verify)

    def away(self, lib, dest):
        return os.path.join(lib.p["removed"], "unverified-" + STAMP + "-" + os.path.basename(dest))

    def test_nothing_to_check(self):
        missing = os.path.join(self.tmp, "Mods", "gone.jar")
        mods = [
            {"id": "m0"},
            {"id": "m1", "get_it": None},
            {"id": "m2", "get_it": {"terminal": ["x"]}},
            {"id": "m3", "get_it": {"assets": [{"name": "gone.jar"}]}},
            {"id": "m4", "get_it": {"assets": [asset(missing)]}},
        ]
        lib = self.lib(mods)
        self.assertEqual(getmod.check_downloads(lib, lib.list()), [])
        self.assertEqual(lib.calls, [])
        self.assertFalse(os.path.isdir(lib.p["removed"]))

    def test_verified_file_stays(self):
        dest = os.path.join(self.tmp, "Mods", "good.jar")
        write(dest, b"good bytes")
        lib = self.lib([{"id": "m1", "get_it": {"assets": [asset(dest)]}}])
        self.assertEqual(getmod.check_downloads(lib, lib.list()), [])
        self.assertEqual(read(dest), b"good bytes")
        self.assertEqual(lib.calls, [("m1", dest)])

    def test_unverified_file_is_set_aside_not_deleted(self):
        dest = os.path.join(self.tmp, "Mods", "bad.jar")
        write(dest, b"junk bytes")
        lib = self.lib([{"id": "m1", "get_it": {"assets": [asset(dest)]}}],
                       {dest: {"ok": False, "text": "Bad hash."}})
        self.assertFalse(os.path.isdir(lib.p["removed"]))
        notes = getmod.check_downloads(lib, lib.list())
        self.assertEqual(len(notes), 1)
        away = self.away(lib, dest)
        self.assertEqual(notes[0]["file"], "bad.jar")
        self.assertFalse(os.path.exists(dest))
        self.assertEqual(read(away), b"junk bytes")
        self.assertEqual(notes[0]["error"],
                         f"didn't match the official release, so it wasn't added (moved to {away}). Bad hash.")
        self.assertTrue(os.path.isdir(lib.p["removed"]))

    def test_source_archive_is_left_alone(self):
        dest = os.path.join(self.tmp, "Mods", "source.zip")
        write(dest, b"archive")
        lib = self.lib([{"id": "m1", "get_it": {"assets": [asset(dest, source_archive=True)]}}],
                       {dest: {"ok": False, "text": "Changed."}})
        self.assertEqual(getmod.check_downloads(lib, lib.list()), [])
        self.assertEqual(read(dest), b"archive")

    def test_failed_check_is_a_failed_check(self):
        dest = os.path.join(self.tmp, "Mods", "raised.jar")
        write(dest, b"raised")
        lib = self.lib([{"id": "m1", "get_it": {"assets": [asset(dest)]}}],
                       {dest: RuntimeError("catalog gone")})
        notes = getmod.check_downloads(lib, lib.list())
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["file"], "raised.jar")
        self.assertFalse(os.path.exists(dest))
        self.assertEqual(read(self.away(lib, dest)), b"raised")
        self.assertTrue(notes[0]["error"].endswith("catalog gone"))

    def test_move_failure_reports_and_keeps_file(self):
        dest = os.path.join(self.tmp, "Mods", "stuck.jar")
        write(dest, b"stuck")
        lib = self.lib([{"id": "m1", "get_it": {"assets": [asset(dest)]}}],
                       {dest: {"ok": False, "text": "Bad hash."}})
        with mock.patch.object(getmod.shutil, "move", side_effect=OSError("disk full")):
            notes = getmod.check_downloads(lib, lib.list())
        self.assertEqual(notes, [{"file": "stuck.jar", "error": "Bad hash. (disk full)"}])
        self.assertEqual(read(dest), b"stuck")

    def test_several_mods_and_assets_in_one_call(self):
        good = os.path.join(self.tmp, "Mods", "good.jar")
        bad1 = os.path.join(self.tmp, "Mods", "bad1.jar")
        bad2 = os.path.join(self.tmp, "Mods", "bad2.jar")
        missing = os.path.join(self.tmp, "Mods", "missing.jar")
        for p in (good, bad1, bad2):
            write(p, os.path.basename(p).encode())
        mods = [
            {"id": "m1", "get_it": {"assets": [asset(good), asset(bad1)]}},
            {"id": "m2", "get_it": {"assets": [asset(bad2)]}},
            {"id": "m3", "get_it": {"assets": [asset(missing)]}},
        ]
        lib = self.lib(mods, {bad1: {"ok": False, "text": "Bad."}, bad2: {"ok": False, "text": "Bad."}})
        notes = getmod.check_downloads(lib, lib.list())
        self.assertEqual([n["file"] for n in notes], ["bad1.jar", "bad2.jar"])
        self.assertEqual(lib.calls, [("m1", good), ("m1", bad1), ("m2", bad2)])
        self.assertEqual(read(good), b"good.jar")
        self.assertFalse(os.path.exists(bad1))
        self.assertFalse(os.path.exists(bad2))
        self.assertEqual(read(self.away(lib, bad1)), b"bad1.jar")
        self.assertEqual(read(self.away(lib, bad2)), b"bad2.jar")

    def test_failure_without_text_does_not_crash(self):
        dest = os.path.join(self.tmp, "Mods", "silent.jar")
        write(dest, b"silent")
        lib = self.lib([{"id": "m1", "get_it": {"assets": [asset(dest)]}}], {dest: {"ok": False}})
        notes = getmod.check_downloads(lib, lib.list())
        away = self.away(lib, dest)
        self.assertEqual(notes, [{"file": "silent.jar",
                                  "error": f"didn't match the official release, so it wasn't added (moved to {away}). "}])
        self.assertEqual(read(away), b"silent")


@unittest.skipUnless(os.path.isdir(MODS), "modules/mods not here")
class RealCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.had = {k for k in sys.modules if k == "ironmods" or k.startswith("ironmods.")}
        sys.path.insert(0, MODS)
        try:
            from ironmods import library
        finally:
            sys.path.remove(MODS)
        cls.library = library

    @classmethod
    def tearDownClass(cls):
        for key in list(sys.modules):
            if (key == "ironmods" or key.startswith("ironmods.")) and key not in cls.had:   # leave other tests' imports
                sys.modules.pop(key, None)

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_junk_file_is_set_aside_against_the_real_catalog(self):
        lib = self.library.Library(root=self.tmp)
        a = lib.get("faster_firered")["get_it"]["assets"][0]
        self.assertTrue(a["dest"].startswith(lib.p["mods"]))
        write(a["dest"], b"not the patch")
        with mock.patch.object(getmod.time, "strftime", return_value=STAMP):
            notes = getmod.check_downloads(lib, lib.list())
            self.assertFalse(os.path.exists(a["dest"]))
            away = os.path.join(lib.p["removed"], "unverified-" + STAMP + "-" + a["name"])
            self.assertEqual(read(away), b"not the patch")
            self.assertEqual(len(notes), 1)
            self.assertEqual(notes[0]["file"], a["name"])
            self.assertIn("doesn't match the release the catalog knows", notes[0]["error"])
            self.assertEqual(getmod.check_downloads(lib, lib.list()), [])


if __name__ == "__main__":
    unittest.main()
