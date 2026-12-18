"""Safe updates (2026-12-15): download progress, all-or-nothing installs, and going back by itself when a new
version doesn't start (app/bootguard.py). Everything runs in a throwaway install folder; GitHub is never called."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from unittest import mock

import sandbox

box = sandbox.get()
from app import bootguard, updater  # noqa: E402

OLD, NEW, NEWER = "2026.12.3.1", "2026.12.4.1", "2026.12.5.1"


def write(root, rel, data):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(data)
    return p


def read(root, rel):
    with open(os.path.join(root, *rel.split("/")), encoding="utf-8") as f:
        return f.read()


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        write(self.root, "Launcher/app/core.py", "old core")
        write(self.root, "Launcher/app/server.py", "old server")
        write(self.root, "Launcher/data/attempts.json", "MY LOG")
        write(self.root, "BUILD_INFO.json", json.dumps({"version": OLD, "repo": "x/y"}))
        self.state = os.path.join(self.root, "Launcher", "data", "update.json")
        self.info = os.path.join(self.root, "BUILD_INFO.json")
        bootguard._started[0] = None
        self.addCleanup(bootguard._started.__setitem__, 0, None)
        for p in (mock.patch.object(updater, "INFO", self.info), mock.patch.object(updater, "STATE", self.state),
                  mock.patch.object(updater, "ROOT", self.root),
                  mock.patch.object(updater.core, "bizhawk_running", lambda: False)):
            p.start()
            self.addCleanup(p.stop)

    def slim_zip(self, version=NEW):
        import zipfile
        path = os.path.join(self.root, f"slim-{version}.zip")
        with zipfile.ZipFile(path, "w") as z:
            for rel, data in {"Launcher/app/core.py": "new core", "Launcher/app/server.py": "new server",
                              "Launcher/app/brand_new.py": "new file", "Launcher/data/attempts.json": "EVIL",
                              "BUILD_INFO.json": json.dumps({"version": version, "repo": "x/y"})}.items():
                z.writestr("Ironmon/" + rel, data)
        return path

    def install(self, version=NEW):
        """Installs the new version as apply() does, and puts it on trial."""
        res = updater.install_zip(self.slim_zip(version), root=self.root, old_version=OLD)
        bootguard.write_state({"latest": {"version": version}, "applied": {"from": OLD, "to": version},
                               "rollback": {"from": version, "to": OLD, "backup": res["backup"]},
                               "trial": {"version": version, "from": OLD, "backup": res["backup"], "starts": 0}},
                              self.state)
        return res

    def guard(self, fn, *a, **k):
        return fn(*a, root=self.root, state=self.state, info=self.info, **k)

    def assert_old_version(self):
        self.assertEqual(read(self.root, "Launcher/app/core.py"), "old core")
        self.assertEqual(read(self.root, "Launcher/app/server.py"), "old server")
        self.assertFalse(os.path.exists(os.path.join(self.root, "Launcher", "app", "brand_new.py")))
        self.assertEqual(json.loads(read(self.root, "BUILD_INFO.json"))["version"], OLD)
        self.assertEqual(read(self.root, "Launcher/data/attempts.json"), "MY LOG")


class AllOrNothing(Base):
    def test_a_locked_file_puts_every_replaced_file_back(self):
        real, calls = updater._replace, []

        def locked(src, dst, tries=5):
            calls.append(dst)
            if dst.endswith("server.py"):   # Windows: another program has it open
                raise PermissionError(13, "The process cannot access the file")
            real(src, dst, tries=1)
        with mock.patch.object(updater, "_replace", locked):
            with self.assertRaises(updater.UpdateError) as e:
                updater.install_zip(self.slim_zip(), root=self.root, old_version=OLD)
        self.assertGreater(len(calls), 1)   # some files were already replaced when it stopped
        self.assertIn("server.py", str(e.exception))
        self.assertIn("put every file back", str(e.exception))
        self.assert_old_version()
        self.assertFalse(os.path.exists(os.path.join(self.root, ".update-stage")))

    def test_a_brief_lock_is_waited_out(self):
        real, tries = os.replace, []

        def flaky(src, dst):
            tries.append(dst)
            if len(tries) == 1:
                raise PermissionError(13, "busy")
            real(src, dst)
        with mock.patch.object(updater.os, "replace", flaky), mock.patch.object(updater.time, "sleep", lambda s: None):
            src = write(self.root, "a.txt", "A")
            updater._replace(src, os.path.join(self.root, "b.txt"))
        self.assertEqual(read(self.root, "b.txt"), "A")
        self.assertEqual(len(tries), 2)

    def test_no_room_for_the_kept_copy_changes_nothing(self):
        def full(*a, **k):
            raise OSError(28, "No space left on device")
        with mock.patch.object(updater.shutil, "copy2", full):
            with self.assertRaises(updater.UpdateError) as e:
                updater.install_zip(self.slim_zip(), root=self.root, old_version=OLD)
        self.assertIn("nothing was changed", str(e.exception))
        self.assertIn("free space", str(e.exception))
        self.assert_old_version()

    def test_download_progress_text(self):
        seen = []
        cb = updater.download_progress(lambda msg, pct=None: seen.append((msg, pct)), NEW)
        for done in (0, 10_000, 10_500, 1_800_000):   # 10_500 is still 0%: not repeated
            cb(done, 1_800_000)
        cb(2_500_000, None)   # no Content-Length: megabytes only
        self.assertEqual([p for _, p in seen], [0, 100, None])
        self.assertEqual(seen[1][0], f"Downloading {NEW}: 100% (1.8 of 1.8 MB)")
        self.assertEqual(seen[2][0], f"Downloading {NEW}: 2.5 MB")


class GoesBackByItself(Base):
    def test_page_loading_confirms_the_update(self):
        self.install()
        self.assertIsNone(self.guard(bootguard.begin))
        self.assertTrue(bootguard.confirm(state=self.state, info=self.info))
        st = bootguard.read_state(self.state)
        self.assertIsNone(st["trial"])
        self.assertTrue(st["applied"]["confirmed"])
        # once confirmed, a later crash doesn't undo it, and confirming again is a no-op
        self.assertIsNone(self.guard(bootguard.failed, "boom"))
        self.assertFalse(bootguard.confirm(state=self.state, info=self.info))
        self.assertEqual(read(self.root, "Launcher/app/core.py"), "new core")

    def test_window_never_loading_goes_back_on_the_third_start(self):
        self.install()
        for n in (1, 2):
            self.assertIsNone(self.guard(bootguard.begin))
            self.assertEqual(bootguard.read_state(self.state)["trial"]["starts"], n)
        note = self.guard(bootguard.begin)
        self.assertIn(f"Version {NEW} of the launcher didn't start on this PC, so it went back to {OLD}", note)
        self.assert_old_version()
        st = bootguard.read_state(self.state)
        self.assertEqual(st["skip"], NEW)
        self.assertIsNone(st["trial"])
        self.assertIsNone(st["rollback"])
        self.assertEqual((st["autoRolledBack"]["from"], st["autoRolledBack"]["to"]), (NEW, OLD))
        self.assertIsNone(self.guard(bootguard.begin))   # the old version starts normally afterwards

    def test_code_that_wont_import_goes_back_at_once(self):
        self.install()
        note = self.guard(bootguard.failed, "Traceback ...\nSyntaxError: invalid syntax", at_import=True)
        self.assertIn("went back to " + OLD, note)
        self.assert_old_version()
        self.assertIn("SyntaxError", bootguard.read_state(self.state)["autoRolledBack"]["reason"])

    def test_crash_while_starting_goes_back(self):
        self.install()
        self.guard(bootguard.begin)
        self.assertTrue(self.guard(bootguard.failed, "server failed"))
        self.assert_old_version()

    def test_a_crash_in_the_old_copy_still_running_never_undoes_an_untried_update(self):
        self.install()   # the old process applied it and is still running: it never called begin()
        self.assertIsNone(self.guard(bootguard.failed, "old copy crashed"))
        self.assertFalse(bootguard.confirm(state=self.state, info=self.info))   # its pings don't confirm either
        self.assertEqual(read(self.root, "Launcher/app/core.py"), "new core")
        self.assertTrue(bootguard.read_state(self.state)["trial"])

    def test_a_skipped_version_isnt_offered_again_but_the_next_is(self):
        self.install()
        self.guard(bootguard.failed, "x", at_import=True)
        st = bootguard.read_state(self.state)
        st["latest"] = {"version": NEW}
        bootguard.write_state(st, self.state)
        s = updater.status()
        self.assertFalse(s["available"])
        self.assertEqual(s["skipped"], NEW)
        self.assertEqual(s["autoRolledBack"]["to"], OLD)
        st["latest"] = {"version": NEWER}
        bootguard.write_state(st, self.state)
        self.assertTrue(updater.status()["available"])
        self.assertIsNone(updater.dismiss()["autoRolledBack"])

    def test_a_trial_that_no_longer_matches_is_dropped(self):
        self.install()
        write(self.root, "BUILD_INFO.json", json.dumps({"version": NEWER}))   # reinstalled from a full zip
        self.assertIsNone(self.guard(bootguard.begin))
        self.assertIsNone(bootguard.read_state(self.state)["trial"])
        self.assertIsNone(self.guard(bootguard.failed, "x", at_import=True))

    def test_no_kept_copy_says_so_and_stops_trying(self):
        res = self.install()
        shutil.rmtree(res["backup"])
        self.assertIsNone(self.guard(bootguard.failed, "x", at_import=True))
        st = bootguard.read_state(self.state)
        self.assertIsNone(st["trial"])
        self.assertTrue(st["autoRolledBack"]["failed"])

    def test_going_back_by_hand_ends_the_trial(self):
        self.install()
        updater.rollback(root=self.root)
        self.assert_old_version()
        self.assertIsNone(bootguard.read_state(self.state)["trial"])

    def test_restore_never_writes_outside_the_app(self):
        res = self.install()
        with open(os.path.join(res["backup"], "files.json"), "w", encoding="utf-8") as f:
            json.dump(["Launcher/data/attempts.json", "../evil.txt", "Launcher/app/core.py"], f)
        bootguard.restore(res["backup"], self.root)
        self.assertEqual(read(self.root, "Launcher/data/attempts.json"), "MY LOG")
        self.assertEqual(read(self.root, "Launcher/app/core.py"), "old core")


class RealStart(Base):
    """ironmon_launcher.pyw itself: an update whose app code won't import goes back and starts the old version."""

    def test_launcher_with_broken_update_goes_back_and_starts_again(self):
        src = os.path.join(box.root, "Launcher")
        shutil.copy(os.path.join(src, "ironmon_launcher.pyw"), os.path.join(self.root, "Launcher"))
        shutil.copy(os.path.join(src, "app", "bootguard.py"), os.path.join(self.root, "Launcher", "app"))
        write(self.root, "Launcher/app/__init__.py", "")
        marker = os.path.join(self.root, "started-old.txt")
        # the old version's app: importing it notes that it started, then ends the test process quietly
        good = f"import sys\nopen({marker!r}, 'w').write('old')\nsys.exit(0)\n"
        write(self.root, "Launcher/app/core.py", good)
        res = updater.install_zip(self.slim_zip(), root=self.root, old_version=OLD)
        write(self.root, "Launcher/app/core.py", "this is not python (")   # the update's broken code
        bootguard.write_state({"trial": {"version": NEW, "from": OLD, "backup": res["backup"], "starts": 0}},
                              self.state)
        p = subprocess.run([sys.executable, os.path.join(self.root, "Launcher", "ironmon_launcher.pyw")],
                           capture_output=True, text=True, timeout=60, cwd=self.root, encoding="utf-8", errors="replace",
                           env={**os.environ, "IRONMON_NO_DIALOG": "1"})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn(f"didn't start on this PC, so it went back to {OLD}", p.stdout)
        for _ in range(100):   # the old version is started again in its own process
            if os.path.exists(marker):
                break
            time.sleep(0.1)
        self.assertTrue(os.path.exists(marker), "the old version wasn't started again")
        self.assertEqual(read(self.root, "Launcher/app/core.py"), good)
        self.assertEqual(json.loads(read(self.root, "BUILD_INFO.json"))["version"], OLD)
        self.assertEqual(bootguard.read_state(self.state)["skip"], NEW)


class Wiring(unittest.TestCase):
    def test_the_rollback_note_never_waits_for_a_click_in_unattended_runs(self):
        with open(os.path.join(box.root, "Launcher", "ironmon_launcher.pyw"), encoding="utf-8") as f:
            code = f.read()
        box_fn = code[code.index("def message_box"):code.index("def start_again")]
        self.assertLess(box_fn.index('IRONMON_NO_DIALOG'), box_fn.index("MessageBoxW"))
        relaunch = code[code.index("def start_again"):code.index("sys.exit(0)", code.index("def start_again"))]
        for h in ("stdin", "stdout", "stderr"):
            self.assertIn(f"{h}=subprocess.DEVNULL", relaunch)

    def test_bootguard_uses_the_standard_library_only(self):
        with open(bootguard.__file__, encoding="utf-8") as f:
            code = f.read()
        imports = set(re.findall(r"^\s*(?:import|from)\s+([\w.]+)", code, re.M))
        self.assertLessEqual(imports, {"json", "os", "time", "shutil"})

    def test_the_page_shows_progress_and_the_note(self):
        with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
            ui = f.read()
        self.assertIn('JOBKIND==="update"?updBar(j)', ui)
        self.assertIn('<progress class="updbar"', ui)
        self.assertIn("UPD.autoRolledBack", ui)
        self.assertIn("/api/update/dismiss", ui)


class Served(Base):
    """Through the launcher's own server: the first /api/ping confirms an update, and a job's progress is served."""

    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as r:
            return json.load(r)

    def test_first_ping_confirms_the_started_version(self):
        self.install()
        with mock.patch.object(bootguard, "STATE", self.state), mock.patch.object(bootguard, "INFO", self.info):
            bootguard.begin(root=self.root)
            self.assertEqual(bootguard._started[0], NEW)
            self.assertTrue(self.get(f"/api/ping?build={box.server.BUILD}")["ok"])   # the page sends its build
        self.assertIsNone(bootguard.read_state(self.state)["trial"])
        self.assertIsNone(bootguard._started[0])

    def test_dismiss_route(self):
        bootguard.write_state({"autoRolledBack": {"from": NEW, "to": OLD}}, self.state)
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/update/dismiss", data=b"{}",
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            self.assertIsNone(json.load(r)["autoRolledBack"])
        self.assertIsNone(bootguard.read_state(self.state)["autoRolledBack"])

    def test_job_progress_is_served(self):
        srv, gate = box.server, __import__("threading").Event()

        def job(progress):
            progress("Downloading 2026.12.4.1: 42% (0.8 of 1.8 MB)", 42)
            gate.wait(5)
            return {"version": NEW}
        self.assertTrue(srv.start_job(job))
        try:
            for _ in range(50):
                j = self.get("/api/job")
                if j.get("pct") == 42:
                    break
                time.sleep(0.05)
            self.assertTrue(j["running"])
            self.assertEqual(j["pct"], 42)
            self.assertIn("42%", j["message"])
        finally:
            gate.set()
        for _ in range(50):
            if not srv.job["running"]:
                break
            time.sleep(0.05)
        self.assertEqual(srv.job["result"], {"version": NEW})


if __name__ == "__main__":
    unittest.main()
