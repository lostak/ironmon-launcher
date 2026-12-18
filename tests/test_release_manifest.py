"""The release script's checks (release/make_release.py, 2026-12-18): SHA-256 against known vectors, the zip check
that keeps personal files out of a public release, MANIFEST.sha256, the release's version numbering, and a zip it
makes going through the launcher's own install_zip. Nothing is built or published; git and gh are stubbed.
Every file here is made up; the owner's name is never written into a fixture (it comes from the script itself).
"""
import datetime as dt
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from unittest import mock

import sandbox

box = sandbox.get()
from app import updater  # noqa: E402

spec = importlib.util.spec_from_file_location("make_release", os.path.join(sandbox.REAL_ROOT, "release",
                                                                           "make_release.py"))
mr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mr)

GBA_HEAD = b"\x00" * 4 + b"\x24\xff\xae\x51" + b"\x00" * 0x108       # the Nintendo logo where a GBA ROM has it


class Tmp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def put(self, rel, data):
        p = os.path.join(self.dir, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode())
        return p


class Sha(Tmp):
    def test_known_vectors(self):
        self.assertEqual(mr.sha256(self.put("empty", b"")),
                         "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
        self.assertEqual(mr.sha256(self.put("abc", b"abc")),
                         "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        big = bytes(range(256)) * 8192 + b"tail"   # 2 MiB + 4: more than one 1 MiB chunk
        self.assertEqual(mr.sha256(self.put("big", big)), hashlib.sha256(big).hexdigest())


class CheckZip(Tmp):
    def zip(self, files):
        p = os.path.join(self.dir, "r.zip")
        with zipfile.ZipFile(p, "w") as z:
            for name, data in files.items():
                z.writestr(name, data)
        return p

    def test_every_kind_of_problem_is_named(self):
        z = self.zip({"Ironmon/ROM/": "", "Ironmon/ROM/README.txt": "put ROMs here",
                      "Ironmon/Launcher/app/core.py": "print('hi')",
                      "Ironmon/Launcher/data/attempts.json": "{}",
                      "Ironmon/ROM/Emerald/Emerald.gba": GBA_HEAD,
                      "Ironmon/saves/run.sav": "x",
                      "Ironmon/modules/thing.bin": GBA_HEAD,
                      "Ironmon/docs/about.md": b"Made by " + mr.FIRST.upper() + b".",
                      "Ironmon/Python/Lib/site.py": b"# by " + mr.FIRST})        # third-party: shipped as published
        self.assertEqual(mr.check_zip(z), [
            "Launcher/data/attempts.json: personal folder",
            "ROM/Emerald/Emerald.gba: personal folder",
            "ROM/Emerald/Emerald.gba: ROM or save file",
            "ROM/Emerald/Emerald.gba: looks like a GBA ROM",
            "saves/run.sav: ROM or save file",
            "modules/thing.bin: looks like a GBA ROM",
            f"docs/about.md: contains the owner's {mr.FIRST.lower().decode()}",
        ])

    def test_a_clean_release_has_no_problems(self):
        self.assertEqual(mr.check_zip(self.zip({"Ironmon/ROM/": "", "Ironmon/ROM/README.txt": "put ROMs here",
                                                "Ironmon/Launcher/app/core.py": "x", "Ironmon/LICENSE": "MIT"})), [])

    def test_save_names_that_only_look_alike_pass(self):
        self.assertEqual(mr.check_zip(self.zip({"Ironmon/docs/saves.md": "how saves work",
                                                "Ironmon/docs/gbatips.txt": "tips"})), [])


class Manifest(Tmp):
    def test_names_scrubbed_and_every_file_listed_with_its_hash(self):
        self.put("LICENSE", b"Copyright (c) 2026 " + mr.FIRST + b" (Ironmon app)\n")
        self.put("docs/notes.md", b"Ask " + mr.FIRST.upper() + b" about it.\n")
        self.put("Launcher/app/core.py", b"print('unchanged')\n")
        self.put("Launcher/assets/icon.bin", b"\x00" + mr.FIRST)              # not a text file: left alone
        self.put("Python/Lib/site.py", b"# " + mr.FIRST + b"\n")             # third-party: left alone
        self.put(mr.build.MARKER, b"")
        self.put("BUILD_INFO.json", json.dumps({"version": "2026.12.18.1"}))
        self.assertEqual(mr.scrub_names(self.dir), 2)
        with open(os.path.join(self.dir, "LICENSE"), "rb") as f:
            self.assertEqual(f.read(), b"Copyright (c) 2026 lostak (Ironmon app)\n")
        with open(os.path.join(self.dir, "docs", "notes.md"), "rb") as f:
            self.assertEqual(f.read(), b"Ask the owner about it.\n")
        with open(os.path.join(self.dir, "MANIFEST.sha256"), "rb") as f:
            lines = f.read().decode().splitlines(keepends=True)
        rels = ["LICENSE", "Launcher/app/core.py", "Launcher/assets/icon.bin", "Python/Lib/site.py", "docs/notes.md"]
        want = []
        for rel in rels:
            with open(os.path.join(self.dir, *rel.split("/")), "rb") as f:
                want.append(f"{hashlib.sha256(f.read()).hexdigest()} *{rel}\n")
        self.assertEqual(lines, want)   # sorted by path; no marker, no BUILD_INFO, no manifest of itself
        self.assertEqual(mr.scrub_names(self.dir), 0)   # a second run changes nothing...
        with open(os.path.join(self.dir, "MANIFEST.sha256"), "rb") as f:
            self.assertEqual(f.read().decode().splitlines(keepends=True), want)   # ...and writes the same list


class NextVersion(unittest.TestCase):
    def test_counts_releases_of_the_day_from_tags_and_github(self):
        today = dt.date(2026, 12, 18)
        done = subprocess.CompletedProcess([], 0, json.dumps([{"tagName": "v2026.12.18.2"}]), "")
        with mock.patch.object(mr, "git", lambda *a: "v2026.12.18.1"), mock.patch.object(mr, "gh", lambda *a, **k: done):
            self.assertEqual(mr.next_version(today), "2026.12.18.3")
        offline = subprocess.CompletedProcess([], 1, "", "no network")
        with mock.patch.object(mr, "git", lambda *a: ""), mock.patch.object(mr, "gh", lambda *a, **k: offline):
            self.assertEqual(mr.next_version(today), "2026.12.18.1")
        with mock.patch.object(mr, "git", lambda *a: "v2026.1.5.1"), mock.patch.object(mr, "gh", lambda *a, **k: offline):
            self.assertEqual(mr.next_version(dt.date(2026, 1, 5)), "2026.1.5.2")   # no zero padding
        self.assertGreater(updater.vtuple("2026.12.18.10"), updater.vtuple("2026.12.18.9"))


class ZipTreeInstalls(Tmp):
    def test_a_zip_the_script_makes_installs_with_its_sha_and_size(self):
        src = os.path.join(self.dir, "src")
        for rel, data in {"Launcher/app/core.py": "new core", "BUILD_INFO.json": json.dumps({"version": "9.9.9.9"}),
                          "ROM/README.txt": "put ROMs here", mr.build.MARKER: ""}.items():
            p = os.path.join(src, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(data)
        z = os.path.join(self.dir, "slim.zip")
        mr.zip_tree(src, z)
        with zipfile.ZipFile(z) as zz:
            self.assertEqual(sorted(zz.namelist()), ["Ironmon/BUILD_INFO.json", "Ironmon/Launcher/app/core.py",
                                                     "Ironmon/ROM/", "Ironmon/ROM/README.txt"])   # no build marker
        self.assertEqual(mr.check_zip(z), [])
        root = os.path.join(self.dir, "install")
        os.makedirs(os.path.join(root, "Launcher", "app"))
        res = updater.install_zip(z, mr.sha256(z), os.path.getsize(z), root=root, old_version="1.0.0.1")
        self.assertEqual(res["files"], 2)   # core.py and BUILD_INFO.json; ROM/ is never touched
        with open(os.path.join(root, "Launcher", "app", "core.py"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "new core")
        self.assertFalse(os.path.exists(os.path.join(root, "ROM")))


if __name__ == "__main__":
    unittest.main()
