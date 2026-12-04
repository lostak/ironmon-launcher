"""Auto-update (idea #9, 2026-12-04): only the app's own files change, checksums are checked, rollback works,
a developer copy (no BUILD_INFO.json) never updates itself. GitHub is replaced by a fake gh."""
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
from app import updater  # noqa: E402


def make_zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for rel, data in files.items():
            z.writestr("Ironmon/" + rel, data)
    return path


class Updater(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        for rel, data in {"Launcher/app/core.py": "old core", "Launcher/data/attempts.json": "MY LOG",
                          "ROM/Emerald/Emerald.gba": "ROM", "BizHawk/config.ini": "cfg", "Play Ironmon.bat": "old bat",
                          "BUILD_INFO.json": json.dumps({"version": "2026.12.3.1", "repo": "x/y",
                                                         "components": {"bizhawk": "2.10"}})}.items():
            p = os.path.join(self.root, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                f.write(data)
        self.state = os.path.join(self.root, "update.json")
        for p in (mock.patch.object(updater, "INFO", os.path.join(self.root, "BUILD_INFO.json")),
                  mock.patch.object(updater, "STATE", self.state),
                  mock.patch.object(updater, "ROOT", self.root),
                  mock.patch.object(updater.core, "bizhawk_running", lambda: False)):
            p.start()
            self.addCleanup(p.stop)

    def read(self, rel):
        with open(os.path.join(self.root, *rel.split("/"))) as f:
            return f.read()

    def release_zip(self):
        return make_zip(os.path.join(self.root, "slim.zip"), {
            "Launcher/app/core.py": "new core", "Launcher/app/brand_new.py": "new file",
            "Launcher/data/attempts.json": "EVIL", "ROM/Emerald/Emerald.gba": "EVIL", "BizHawk/config.ini": "EVIL",
            "Play Ironmon.bat": "new bat", "BUILD_INFO.json": json.dumps({"version": "2026.12.4.1", "repo": "x/y"})})

    def test_versions(self):
        self.assertGreater(updater.vtuple("v2026.12.10.1"), updater.vtuple("2026.12.9.3"))
        self.assertEqual(updater.vtuple("junk"), ())

    def test_only_app_files_change_and_rollback(self):
        z = self.release_zip()
        with open(z, "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        with self.assertRaises(updater.UpdateError):
            updater.install_zip(z, "0" * 64, root=self.root)
        self.assertEqual(self.read("Launcher/app/core.py"), "old core")   # a bad checksum changes nothing
        res = updater.install_zip(z, sha, os.path.getsize(z), root=self.root, old_version="2026.12.3.1")
        self.assertEqual(self.read("Launcher/app/core.py"), "new core")
        self.assertEqual(self.read("Play Ironmon.bat"), "new bat")
        self.assertEqual(self.read("Launcher/data/attempts.json"), "MY LOG")
        self.assertEqual(self.read("ROM/Emerald/Emerald.gba"), "ROM")
        self.assertEqual(self.read("BizHawk/config.ini"), "cfg")
        with open(self.state, "w") as f:
            json.dump({"rollback": {"from": "2026.12.4.1", "to": "2026.12.3.1", "backup": res["backup"]}}, f)
        updater.rollback(root=self.root)
        self.assertEqual(self.read("Launcher/app/core.py"), "old core")
        self.assertFalse(os.path.exists(os.path.join(self.root, "Launcher", "app", "brand_new.py")))
        self.assertIn("2026.12.3.1", self.read("BUILD_INFO.json"))

    def test_zip_slip_and_layout_refused(self):
        bad = make_zip(os.path.join(self.root, "bad.zip"), {"../../evil.py": "x", "BUILD_INFO.json": "{}"})
        with self.assertRaises(updater.UpdateError):
            updater.install_zip(bad, root=self.root)
        self.assertFalse(updater.allowed("Launcher/data/attempts.json"))
        self.assertFalse(updater.allowed("Launcher/../ROM/x"))
        self.assertTrue(updater.allowed("modules/stats/ironstats/compute.py"))

    def test_check_and_apply_through_gh(self):
        z = self.release_zip()
        with open(z, "rb") as f:
            zsha = hashlib.sha256(f.read()).hexdigest()
        manifest = {"version": "2026.12.4.1", "tag": "v2026.12.4.1", "components": {"bizhawk": "2.10"},
                    "assets": {"slim": {"name": "slim.zip", "size": os.path.getsize(z),
                                        "sha256": zsha}}}

        def fake_gh(*args, timeout=120):
            if args[:2] == ("release", "view"):
                return json.dumps({"tagName": "v2026.12.4.1"})
            out = args[args.index("--dir") + 1]
            pattern = args[args.index("--pattern") + 1]
            if pattern == "release.json":
                with open(os.path.join(out, "release.json"), "w") as f:
                    json.dump(manifest, f)
            else:
                shutil.copy(z, os.path.join(out, pattern))
            return ""
        with mock.patch.object(updater, "gh", fake_gh), \
                mock.patch.object(updater, "install_zip",
                                  lambda *a, **k: updater.install_zip.__wrapped__(*a, **k, root=self.root)
                                  if hasattr(updater.install_zip, "__wrapped__") else real(*a, root=self.root, **k)):
            real = updater.__dict__["install_zip"]
            st = updater.check(force=True)
            self.assertTrue(st["available"])
            self.assertFalse(st["needsFull"])
        with mock.patch.object(updater, "gh", fake_gh):
            orig = updater.install_zip
            with mock.patch.object(updater, "install_zip", lambda *a, **k: orig(*a, **dict(k, root=self.root))):
                res = updater.apply()
        self.assertEqual(res["version"], "2026.12.4.1")
        self.assertEqual(self.read("Launcher/app/core.py"), "new core")
        self.assertTrue(updater.status()["rollback"])

    def test_components_change_needs_the_full_zip(self):
        with open(self.state, "w") as f:
            json.dump({"latest": {"version": "2026.12.5.1", "components": {"bizhawk": "2.11"}}}, f)
        st = updater.status()
        self.assertTrue(st["available"] and st["needsFull"])
        with self.assertRaises(updater.UpdateError):
            updater.apply()

    def test_developer_copy_never_updates(self):
        os.remove(os.path.join(self.root, "BUILD_INFO.json"))
        st = updater.check(force=True)
        self.assertTrue(st["dev"])
        self.assertFalse(st["available"])
        with self.assertRaises(updater.UpdateError):
            updater.apply()

    def test_gh_missing_is_a_calm_message(self):
        with mock.patch.object(updater, "gh_path", lambda: None):
            st = updater.check(force=True)
        self.assertIn("GitHub CLI", st["error"])
        self.assertFalse(st["available"])


if __name__ == "__main__":
    unittest.main()
