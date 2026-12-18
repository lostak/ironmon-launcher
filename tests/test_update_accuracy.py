"""Updates and going back, worked out exactly (2026-12-18): which paths an update may touch, version order, the
checks install_zip makes before it changes anything, how many files restore() puts back, and the whole chain an
update goes through when the new version never starts: check -> download -> sha/size -> install -> on trial ->
three starts -> back to the old version by itself -> that version skipped -> the next one offered.

Everything runs in a throwaway install folder; http_get is a dict of made-up responses and gh is never called.
"""
import hashlib
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from unittest import mock

import sandbox

box = sandbox.get()
from app import bootguard, updater  # noqa: E402

OLD, NEW, NEWER = "2026.12.3.1", "2026.12.4.1", "2026.12.5.1"


def write(root, rel, data):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w" if isinstance(data, str) else "wb", encoding="utf-8" if isinstance(data, str) else None) as f:
        f.write(data)
    return p


def read(root, rel):
    with open(os.path.join(root, *rel.split("/")), encoding="utf-8") as f:
        return f.read()


def make_zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


SLIM = {"Ironmon/Launcher/app/core.py": "new core", "Ironmon/Launcher/app/server.py": "new server",
        "Ironmon/Launcher/app/brand_new.py": "new file", "Ironmon/Launcher/data/attempts.json": "EVIL",
        "Ironmon/ROM/Emerald.gba": "NOT A ROM", "Ironmon/start.bat": "new bat"}


class Allowed(unittest.TestCase):
    def test_truth_table(self):
        for rel, ok in [("Launcher/app/core.py", True), ("Launcher\\app\\core.py", True), ("modules/stats/x.py", True),
                        ("docs/pages/a.md", True), ("setup/install.ps1", True), ("LICENSE", True),
                        ("THIRD_PARTY_NOTICES.md", True), ("README.txt", True), ("BUILD_INFO.json", True),
                        ("Start Ironmon.bat", True), ("START.BAT", True),
                        ("Launcher", False),                       # a top folder by itself isn't a file
                        ("Launcher/data/attempts.json", False), ("Launcher\\data\\state.json", False),
                        ("ROM/Emerald/Emerald.gba", False), ("BizHawk/EmuHawk.exe", False),
                        ("Ironmon-Tracker/Settings.ini", False), ("notes.txt", False), ("sub/run.bat", False),
                        ("../evil.py", False), ("Launcher/../evil.py", False), ("/etc/passwd", False)]:
            self.assertIs(bootguard.allowed(rel), ok, rel)

    def test_versions_compare_as_numbers(self):
        self.assertEqual(updater.vtuple("v2026.12.10.1"), (2026, 12, 10, 1))
        self.assertGreater(updater.vtuple("2026.12.10.1"), updater.vtuple("2026.12.9.3"))   # "10" < "9" as text
        self.assertGreater(updater.vtuple("2026.12.4.10"), updater.vtuple("2026.12.4.2"))
        self.assertEqual(updater.vtuple("2026.12.x"), ())
        self.assertEqual(updater.vtuple(None), ())


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        write(self.root, "Launcher/app/core.py", "old core")
        write(self.root, "Launcher/app/server.py", "old server")
        write(self.root, "Launcher/data/attempts.json", "MY LOG")
        write(self.root, "start.bat", "old bat")
        self.info = write(self.root, "BUILD_INFO.json", json.dumps({"version": OLD, "repo": "x/y"}))
        self.state = os.path.join(self.root, "Launcher", "data", "update.json")
        bootguard._started[0] = None
        self.addCleanup(bootguard._started.__setitem__, 0, None)
        for p in (mock.patch.object(updater, "INFO", self.info), mock.patch.object(updater, "STATE", self.state),
                  mock.patch.object(updater, "ROOT", self.root),
                  mock.patch.object(updater.core, "bizhawk_running", lambda: False)):
            p.start()
            self.addCleanup(p.stop)

    def slim(self, version=NEW, **extra):
        files = dict(SLIM, **{"Ironmon/BUILD_INFO.json": json.dumps({"version": version, "repo": "x/y"})})
        files.update(extra)
        return make_zip(os.path.join(self.root, f"slim-{version}.zip"), files)

    def guard(self, fn, *a, **k):
        return fn(*a, root=self.root, state=self.state, info=self.info, **k)

    def snapshot(self):
        out = {}
        for d, _, files in os.walk(self.root):
            for f in files:
                p = os.path.join(d, f)
                if not p.endswith(".zip"):
                    with open(p, "rb") as fh:
                        out[os.path.relpath(p, self.root)] = fh.read()
        return out

    def assert_old(self):
        self.assertEqual(read(self.root, "Launcher/app/core.py"), "old core")
        self.assertEqual(read(self.root, "Launcher/app/server.py"), "old server")
        self.assertEqual(read(self.root, "start.bat"), "old bat")
        self.assertFalse(os.path.exists(os.path.join(self.root, "Launcher", "app", "brand_new.py")))
        self.assertEqual(bootguard.installed_version(self.info), OLD)
        self.assertEqual(read(self.root, "Launcher/data/attempts.json"), "MY LOG")


class InstallZip(Base):
    def test_counts_only_what_an_update_may_replace(self):
        z = self.slim()
        with open(z, "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        res = updater.install_zip(z, sha.upper(), os.path.getsize(z), root=self.root, old_version=OLD)
        # core, server, brand_new, start.bat, BUILD_INFO: 5 (not Launcher/data, not ROM)
        self.assertEqual(res["files"], 5)
        self.assertEqual(res["backup"], os.path.join(self.root, "Launcher", "data", "backup", f"update-{OLD}"))
        with open(os.path.join(res["backup"], "files.json"), encoding="utf-8") as f:
            self.assertEqual(sorted(json.load(f)), ["BUILD_INFO.json", "Launcher/app/brand_new.py",
                                                    "Launcher/app/core.py", "Launcher/app/server.py", "start.bat"])
        self.assertEqual(read(self.root, "Launcher/app/brand_new.py"), "new file")
        self.assertEqual(read(self.root, "Launcher/data/attempts.json"), "MY LOG")
        self.assertFalse(os.path.exists(os.path.join(self.root, "ROM")))
        self.assertFalse(os.path.exists(os.path.join(self.root, ".update-stage")))
        # going back: 4 kept files copied back + brand_new.py removed = 5 changes
        self.assertEqual(bootguard.restore(res["backup"], self.root), 5)
        self.assert_old()

    def test_refused_downloads_change_nothing(self):
        before = self.snapshot()
        z = self.slim()
        size = os.path.getsize(z)
        cases = [(lambda: updater.install_zip(z, None, size + 1, root=self.root), "wrong size"),
                 (lambda: updater.install_zip(z, "0" * 64, size, root=self.root), "checksum"),
                 (lambda: updater.install_zip(make_zip(os.path.join(self.root, "nobi.zip"), SLIM), root=self.root),
                  "no BUILD_INFO"),
                 (lambda: updater.install_zip(make_zip(os.path.join(self.root, "top.zip"),
                                                       {"Other/BUILD_INFO.json": "{}"}), root=self.root),
                  "one Ironmon folder"),
                 (lambda: updater.install_zip(make_zip(os.path.join(self.root, "slip.zip"),
                                                       {"Ironmon/../BUILD_INFO.json": "{}"}), root=self.root),
                  "one Ironmon folder"),
                 (lambda: updater.install_zip(make_zip(os.path.join(self.root, "empty.zip"), {}), root=self.root),
                  "one Ironmon folder")]
        for run, why in cases:
            with self.assertRaises(updater.UpdateError, msg=why) as cm:
                run()
            self.assertIn(why, str(cm.exception))
            self.assertEqual(self.snapshot(), before, why)


class Guard(Base):
    def trial(self, starts=0):
        res = updater.install_zip(self.slim(), root=self.root, old_version=OLD)
        bootguard.write_state({"trial": {"version": NEW, "from": OLD, "backup": res["backup"], "starts": starts},
                               "rollback": {"from": NEW, "to": OLD, "backup": res["backup"]}}, self.state)
        return res

    def test_state_and_version_files_that_cant_be_read(self):
        for text, want in (("[1, 2]", {}), ("not json", {}), ("", {}), ('{"a": 1}', {"a": 1})):
            with open(self.state, "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(bootguard.read_state(self.state), want, text)
        self.assertEqual(bootguard.read_state(os.path.join(self.root, "missing.json")), {})
        for text, want in (("\ufeff" + json.dumps({"version": NEW}), NEW), ("null", None), ("[1]", None),
                           ("{}", None), ("oops", None)):
            with open(self.info, "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(bootguard.installed_version(self.info), want, text)

    def test_a_damaged_start_count_counts_again_instead_of_stopping_the_launcher(self):
        """Regression: begin() raised ValueError on a non-number "starts" (a hand edit, a half-written file), so
        the launcher couldn't start at all. It now counts from there: two more starts, the third goes back."""
        for bad in ("lots", [1], {"n": 2}):
            self.trial()
            st = bootguard.read_state(self.state)
            st["trial"]["starts"] = bad
            bootguard.write_state(st, self.state)
            self.assertIsNone(self.guard(bootguard.begin), bad)
            self.assertEqual(bootguard.read_state(self.state)["trial"]["starts"], 1, bad)
            self.assertEqual(bootguard._started[0], NEW)
            self.assertIsNone(self.guard(bootguard.begin))
            self.assertIn("went back to", self.guard(bootguard.begin))
            self.assert_old()

    def test_a_count_written_as_text_still_counts(self):
        self.trial(starts="2")
        self.assertIn(f"Version {NEW} of the launcher didn't start on this PC, so it went back to {OLD}.",
                      self.guard(bootguard.begin))

    def test_reason_keeps_its_last_300_characters(self):
        self.trial()
        reason = "x" * 500 + "ImportError: cannot import name 'thing'"
        self.guard(bootguard.failed, reason, at_import=True)
        st = bootguard.read_state(self.state)
        self.assertEqual(st["autoRolledBack"]["reason"], reason[-300:])
        self.assertEqual(len(st["autoRolledBack"]["reason"]), 300)
        self.assertEqual((st["skip"], st["trial"], st["rollback"]), (NEW, None, None))
        self.assertEqual({k: st["applied"][k] for k in ("from", "to", "rolledBack", "auto")},
                         {"from": NEW, "to": OLD, "rolledBack": True, "auto": True})

    def test_a_kept_list_that_isnt_a_list_stops_trying_and_says_so(self):
        res = self.trial()
        with open(os.path.join(res["backup"], "files.json"), "w", encoding="utf-8") as f:
            json.dump({"Launcher/app/core.py": True}, f)
        with self.assertRaises(ValueError):
            bootguard.restore(res["backup"], self.root)
        self.assertIsNone(self.guard(bootguard.failed, "boom", at_import=True))
        st = bootguard.read_state(self.state)
        self.assertIsNone(st["trial"])
        self.assertEqual((st["autoRolledBack"]["from"], st["autoRolledBack"]["to"], st["autoRolledBack"]["failed"]),
                         (NEW, None, True))
        self.assertNotIn("skip", st)

    def test_restore_skips_entries_it_must_never_write(self):
        res = self.trial()
        with open(os.path.join(res["backup"], "files.json"), "w", encoding="utf-8") as f:
            json.dump(["Launcher/app/core.py", "Launcher/data/attempts.json", "../outside.txt", 7, None], f)
        self.assertEqual(bootguard.restore(res["backup"], self.root), 1)   # core.py only
        self.assertEqual(read(self.root, "Launcher/app/core.py"), "old core")
        self.assertEqual(read(self.root, "Launcher/data/attempts.json"), "MY LOG")


class Status(Base):
    def latest(self, **st):
        bootguard.write_state(st, self.state)
        return updater.status()

    def test_what_is_offered(self):
        s = self.latest(latest={"version": NEW})
        self.assertEqual((s["installed"], s["available"], s["needsFull"], s["trial"]), (OLD, True, False, False))
        self.assertFalse(self.latest(latest={"version": OLD})["available"])
        self.assertFalse(self.latest(latest={"version": "2026.12.2.9"})["available"])
        self.assertFalse(self.latest(latest={"version": NEW}, skip=NEW)["available"])
        self.assertTrue(self.latest(latest={"version": NEWER}, skip=NEW)["available"])
        self.assertTrue(self.latest(latest={"version": "2026.12.10.1"})["available"])   # 10 > 3, not "1" < "3"
        self.assertFalse(self.latest()["available"])

    def test_needs_the_full_zip_only_when_bundled_programs_change(self):
        write(self.root, "BUILD_INFO.json", json.dumps({"version": OLD, "components": {"bizhawk": "2.9"}}))
        self.assertTrue(self.latest(latest={"version": NEW, "components": {"bizhawk": "2.10"}})["needsFull"])
        self.assertFalse(self.latest(latest={"version": NEW, "components": {"bizhawk": "2.9"}})["needsFull"])
        self.assertFalse(self.latest(latest={"version": NEW})["needsFull"])
        self.assertFalse(self.latest(latest={"version": OLD, "components": {"bizhawk": "2.10"}})["needsFull"])

    def test_developer_folder(self):
        os.remove(self.info)
        s = updater.status()
        self.assertEqual((s["dev"], s["available"], s["installed"]), (True, False, None))


class WholeChain(Base):
    """apply() -> three starts without the page loading -> the old version back, NEW skipped, NEWER offered."""

    def web(self, version):
        z = self.slim(version)
        with open(z, "rb") as f:
            data = f.read()
        dl = f"https://github.com/x/y/releases/download/v{version}/"
        manifest = {"version": version, "tag": f"v{version}",
                    "assets": {"slim": {"name": "slim.zip", "size": len(data),
                                        "sha256": hashlib.sha256(data).hexdigest()}}}
        files = {"https://api.github.com/repos/x/y/releases/latest": json.dumps(
                     {"tag_name": f"v{version}", "body": "Made-up notes.",
                      "assets": [{"name": "release.json", "browser_download_url": dl + "release.json"},
                                 {"name": "slim.zip", "browser_download_url": dl + "slim.zip"}]}).encode(),
                 dl + "release.json": json.dumps(manifest).encode(), dl + "slim.zip": data}

        def get(url, timeout=30, dest=None, progress=None):
            if url not in files:
                raise updater.UpdateError("404")
            if dest:
                with open(dest, "wb") as f:
                    f.write(files[url])
                return dest
            return files[url]
        return get

    def run_update(self, version):
        def no_gh(*a, **k):
            raise AssertionError("gh must not be needed")
        orig = updater.install_zip
        with mock.patch.object(updater, "http_get", self.web(version)), mock.patch.object(updater, "gh", no_gh), \
                mock.patch.object(updater, "install_zip", lambda *a, **k: orig(*a, **dict(k, root=self.root))):
            self.assertTrue(updater.check(force=True)["available"])
            return updater.apply()

    def test_a_version_that_never_loads_goes_back_and_the_next_is_offered(self):
        res = self.run_update(NEW)
        self.assertEqual((res["version"], res["files"]), (NEW, 5))
        self.assertEqual(read(self.root, "Launcher/app/core.py"), "new core")
        self.assertEqual(bootguard.installed_version(self.info), NEW)
        self.assertTrue(updater.status()["trial"])

        self.assertIsNone(self.guard(bootguard.begin))   # start 1
        self.assertIsNone(self.guard(bootguard.begin))   # start 2
        self.assertEqual(bootguard.read_state(self.state)["trial"]["starts"], 2)
        msg = self.guard(bootguard.begin)                # start 3: goes back
        self.assertEqual(msg, f"Version {NEW} of the launcher didn't start on this PC, so it went back to {OLD}. "
                              "Your ROMs, saves and attempt log weren't touched.")
        self.assert_old()
        s = updater.status()
        self.assertEqual((s["installed"], s["available"], s["skipped"], s["trial"]), (OLD, False, NEW, False))
        self.assertEqual(s["autoRolledBack"]["reason"], f"its window didn't load in {bootguard.MAX_STARTS} starts")
        self.assertIsNone(self.guard(bootguard.begin))   # the old version starts normally from now on

        res = self.run_update(NEWER)                     # the next release is offered and goes on trial
        self.assertEqual(res["version"], NEWER)
        bootguard._started[0] = None
        self.assertIsNone(self.guard(bootguard.begin))
        self.assertTrue(bootguard.confirm(self.state, self.info))   # its page loaded: it stays
        s = updater.status()
        self.assertEqual((s["installed"], s["trial"]), (NEWER, False))
        self.assertIsInstance(bootguard.read_state(self.state)["applied"]["confirmed"], int)


if __name__ == "__main__":
    unittest.main()
