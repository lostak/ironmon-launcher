"""Backups (2026-12-14): put the attempt log back from any copy, or download a backup zip to keep somewhere else.

backup.restore_points lists every copy of the log that can be put back (the latest copy, the daily snapshots, the
nightly zips, a downloaded zip dropped in the backup folder, and the log as it was before an earlier restore), newest
first, with how many attempts each holds. backup.restore keeps the log as it is now first (so a restore can be undone)
and marks the log so the Log tab says what happened. The page only ever sends a point's id, never a path.
backup.download_zip is the nightly snapshot's files, made now. With no OneDrive the copies stay on this PC
(Launcher/data/backup) and the page says so. All attempts here are made up.
"""
import glob
import http.client
import io
import json
import os
import shutil
import time
import unittest
import zipfile

import sandbox

box = sandbox.get()
A, B, core = box.attempts, box.backup, box.core
UI = os.path.join(os.path.dirname(core.__file__), "..", "ui", "index.html")


def log_with(n, archived=0, note=""):
    db = A._blank()
    for i in range(1, n + archived + 1):
        r = A._new("emerald-kaizo", i, 1765000000 + i * 3600)
        r.update(status="Died", starter="Mudkip", notes=note)
        if i > n:
            r["archived"] = 1765900000
        db["attempts"][r["id"]] = r
    return db


def write(path, db, at):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(db, f)
    os.utime(path, (at, at))


class Backups(unittest.TestCase):
    def setUp(self):
        box.reset_log()
        shutil.rmtree(B.DEST, ignore_errors=True)
        for p in glob.glob(os.path.join(core.DATA, B.UNDO_GLOB)):
            os.remove(p)
        self.addCleanup(shutil.rmtree, B.DEST, True)
        self.now = int(time.time())

    def points(self):
        """Every copy, as the page gets them: {id: (kind, attempts)}."""
        return {p["id"]: (p["kind"], p["attempts"]) for p in B.restore_points()}

    def make_copies(self):
        write(os.path.join(B.DEST, "attempts.json"), log_with(9), self.now - 60)
        write(os.path.join(B.DEST, "daily", "attempts-2026-12-12.json"), log_with(5, archived=2), self.now - 2 * 86400)
        write(os.path.join(B.DEST, "daily", "attempts-2026-12-13.json"), log_with(7), self.now - 86400)
        with open(os.path.join(B.DEST, "daily", "attempts-2026-12-11.json"), "w", encoding="utf-8") as f:
            f.write('{"attempts": ')                                    # cut off: left out
        os.makedirs(os.path.join(B.DEST, "nightly"))
        z = os.path.join(B.DEST, "nightly", "ironmon-2026-12-10.zip")
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("data/attempts.json", json.dumps(log_with(3)))
        os.utime(z, (self.now - 3 * 86400,) * 2)
        with zipfile.ZipFile(os.path.join(B.DEST, "nightly", "ironmon-2026-12-09.zip"), "w") as zf:
            zf.writestr("data/state.json", "{}")                       # no log inside: left out

    # ------------------------------------------------------------ what can be put back
    def test_restore_points_newest_first_with_counts(self):
        self.make_copies()
        pts = B.restore_points()
        self.assertEqual([(p["id"], p["kind"], p["attempts"]) for p in pts], [
            ("attempts.json", "latest", 9),
            ("daily/attempts-2026-12-13.json", "daily", 7),
            ("daily/attempts-2026-12-12.json", "daily", 5),      # archived attempts aren't counted, like the log
            ("nightly/ironmon-2026-12-10.zip", "nightly", 3),
        ])
        self.assertTrue(all(isinstance(p["at"], int) for p in pts))

    def test_a_downloaded_zip_dropped_in_the_backup_folder_counts(self):
        A.save(log_with(4))
        data = B.download_zip()
        os.makedirs(B.DEST, exist_ok=True)
        with open(os.path.join(B.DEST, "ironmon-backup-2026-12-14.zip"), "wb") as f:
            f.write(data)
        self.assertEqual(self.points()["ironmon-backup-2026-12-14.zip"], ("zip", 4))

    # ------------------------------------------------------------ putting one back
    def test_restore_keeps_the_log_first_and_can_be_undone(self):
        self.make_copies()
        A.save(log_with(12, note="mine"))
        res = B.restore("daily/attempts-2026-12-13.json")
        self.assertEqual(res["attempts"], 7)
        self.assertEqual(res["before"], 12)
        kept = os.path.join(core.DATA, res["kept"])
        self.assertTrue(res["kept"].startswith("attempts.before-restore-"))
        self.assertEqual(len(A.load()["attempts"]), 7)
        with open(kept, encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)["attempts"]), 12)
        # the Log tab says so (for a week), and how to undo it
        note = A.recovered_notice(A.load())
        self.assertIn("as you asked", note)
        self.assertIn(res["kept"], note)
        self.assertNotIn("damaged", note)
        # the log from before is a point of its own: put it back and the restore is undone
        undo = "undo/" + res["kept"]
        self.assertEqual(self.points()[undo], ("undo", 12))
        again = B.restore(undo)          # in the same second: a name of its own, the first kept log isn't written over
        self.assertNotEqual(again["kept"], res["kept"])
        db = A.load()
        self.assertEqual(len(db["attempts"]), 12)
        self.assertEqual(db["attempts"]["emerald-kaizo#1"]["notes"], "mine")

    def test_restore_from_a_nightly_zip(self):
        self.make_copies()
        self.assertEqual(B.restore("nightly/ironmon-2026-12-10.zip")["attempts"], 3)
        self.assertEqual(len(A.load()["attempts"]), 3)
        self.assertIsNotNone(B.restore("attempts.json")["kept"])     # a log was there, so it was kept
        self.assertEqual(len(A.load()["attempts"]), 9)

    def test_only_listed_ids_are_put_back(self):
        self.make_copies()
        A.save(log_with(2))
        outside = os.path.join(core.ROOT, "evil.json")
        write(outside, log_with(50), self.now)
        self.addCleanup(os.remove, outside)
        for bad in ("../../evil.json", outside, "daily/attempts-2026-12-11.json", "daily", "",
                    "nightly/ironmon-2026-12-09.zip", "undo/../attempts.json"):
            with self.assertRaises(ValueError, msg=bad):
                B.restore(bad)
        self.assertEqual(len(A.load()["attempts"]), 2)
        self.assertEqual(glob.glob(os.path.join(core.DATA, B.UNDO_GLOB)), [])   # nothing was kept for nothing

    def test_old_undo_copies_are_trimmed(self):
        A.save(log_with(1))
        for i in range(B.KEEP_UNDO + 3):
            write(os.path.join(core.DATA, f"attempts.before-restore-202612{i:02d}-000000.json"), log_with(1), self.now)
        write(os.path.join(B.DEST, "attempts.json"), log_with(2), self.now)
        B.restore("attempts.json")
        self.assertEqual(len(glob.glob(os.path.join(core.DATA, B.UNDO_GLOB))), B.KEEP_UNDO)

    # ------------------------------------------------------------ a backup to keep somewhere else
    def test_download_zip(self):
        A.save(log_with(3))
        with zipfile.ZipFile(io.BytesIO(B.download_zip())) as z:
            names = z.namelist()
            self.assertIn("data/attempts.json", names)
            self.assertIn("README.txt", names)
            self.assertEqual(len(json.loads(z.read("data/attempts.json"))["attempts"]), 3)
            self.assertIn("Launcher\\data", z.read("README.txt").decode())

    def test_no_onedrive_still_backs_up_on_this_pc(self):
        self.assertFalse(B.status()["onedrive"])      # the sandbox has no OneDrive\Desktop
        self.assertEqual(B.DEST, os.path.join(core.DATA, "backup"))
        A.save(log_with(2))
        self.assertTrue(B.run())
        self.assertTrue(os.path.exists(os.path.join(B.DEST, "attempts.json")))
        self.assertEqual(self.points()["attempts.json"], ("latest", 2))


class BackupsServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def setUp(self):
        box.reset_log()
        shutil.rmtree(B.DEST, ignore_errors=True)
        self.addCleanup(shutil.rmtree, B.DEST, True)

    def call(self, method, path, body=None, origin=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        h = {"Host": f"127.0.0.1:{self.port}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h.update({"Content-Type": "application/json", "Origin": origin or f"http://127.0.0.1:{self.port}"})
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        raw = r.read()
        c.close()
        return r.status, dict(r.getheaders()), raw

    def test_list_and_restore(self):
        A.save(log_with(6))
        write(os.path.join(B.DEST, "attempts.json"), log_with(4), int(time.time()))
        code, _, raw = self.call("GET", "/api/backups")
        d = json.loads(raw)
        self.assertEqual(code, 200)
        self.assertEqual(d["current"], 6)
        self.assertFalse(d["onedrive"])
        self.assertEqual([p["id"] for p in d["points"]], ["attempts.json"])
        self.assertNotIn("_path", d["points"][0])                     # no paths go to the page
        code, _, raw = self.call("POST", "/api/backup/restore", {"id": "attempts.json"})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["attempts"], 4)
        self.assertEqual(json.loads(raw)["now"], 4)       # no tracker events here to bring later attempts back
        self.assertEqual(json.loads(raw)["before"], 6)
        self.assertEqual(len(A.load()["attempts"]), 4)

    def test_bad_requests(self):
        A.save(log_with(1))
        self.assertEqual(self.call("POST", "/api/backup/restore", {})[0], 400)
        self.assertEqual(self.call("POST", "/api/backup/restore", {"id": 5})[0], 400)
        self.assertEqual(self.call("POST", "/api/backup/restore", {"id": "../attempts.json"})[0], 404)
        write(os.path.join(B.DEST, "attempts.json"), log_with(9), int(time.time()))
        self.assertEqual(self.call("POST", "/api/backup/restore", {"id": "attempts.json"},
                                   origin="http://evil.example")[0], 403)
        self.assertEqual(len(A.load()["attempts"]), 1)

    def test_download(self):
        A.save(log_with(2))
        code, headers, raw = self.call("GET", "/api/backup/download")
        self.assertEqual(code, 200)
        self.assertEqual(headers["Content-Type"], "application/zip")
        self.assertRegex(headers["Content-Disposition"], r'attachment; filename="ironmon-backup-\d{4}-\d\d-\d\d\.zip"')
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            self.assertIn("data/attempts.json", z.namelist())


class BackupsPage(unittest.TestCase):
    def test_page(self):
        with open(UI, encoding="utf-8") as f:
            html = f.read()
        for bit in ('id="bkDlg"', 'id="backupOpen"', '"/api/backups"', '"/api/backup/restore"',
                    'href="/api/backup/download"', "on this PC only", 'data-bkput="${esc(p.id)}"',
                    'aria-labelledby="bkTitle"'):
            self.assertIn(bit, html)
        self.assertIn("if(!armed(isImp?", html)   # asks first
        self.assertIn(":`Put back the attempt log from ${t.dataset.bkwhen}?", html)


if __name__ == "__main__":
    unittest.main()
