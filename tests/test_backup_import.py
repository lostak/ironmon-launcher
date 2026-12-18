"""Restore from a backup zip (2026-12-14): bring a zip made with Download a backup into this copy of the launcher,
e.g. a fresh install on a new PC.

backup.inspect_upload checks the zip and previews it without changing anything (the zip waits as
data/import/pending.zip behind a token). backup.import_pending restores the parts picked (the attempt log and its
events, the settings, the in-game saves and savestates), after keeping every file it writes over in
data/before-import-<time>.zip; Backups lists that zip and Put back ("Undo it") puts every file back and takes away the
ones the restore added, keeping what it changes the same way (so an undo can be redone). A zip that could write
outside its folders, isn't a backup, is damaged or holds a damaged log is refused and nothing changes; so is a restore
while BizHawk is open, and a write that fails half way is rolled back. All attempts here are made up.
"""
import base64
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
SAVE = os.path.join(core.BIZHAWK, "GBA", "SaveRAM", "Emerald Kaizo AutoRandomized.SaveRAM")
STATE = os.path.join(core.BIZHAWK, "GBA", "State", "Emerald Kaizo AutoRandomized.QuickSave1.State")
RNQS = os.path.join(core.SETTINGS_DIR, "Emerald Kaizo.rnqs")
WIN_EVENTS = "C:\\Users\\someone\\Ironmon\\Launcher\\data\\events\\tracker.jsonl"   # the old PC's path


def log_with(n, note=""):
    db = A._blank()
    for i in range(1, n + 1):
        r = A._new("emerald-kaizo" if i % 3 else "firered-standard", i, 1765000000 + i * 3600)
        r.update(status="Died", starter="Mudkip", notes=note)
        db["attempts"][r["id"]] = r
    return db


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if isinstance(data, bytes) else "w", encoding=None if isinstance(data, bytes) else "utf-8") as f:
        f.write(data)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def backup_zip(n=5, events=b'{"type":"x"}\n' * 4, extra=(), save=b"NEW-SAVE", state=b"NEW-STATE", log=None,
               settings=True):
    """A zip shaped like Download a backup's, built by hand: n attempts whose offsets point at a Windows path."""
    db = log if log is not None else log_with(n, note="from the zip")
    if events is not None and isinstance(db, dict):
        db["offsets"] = {WIN_EVENTS: len(events)}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("data/attempts.json", json.dumps(db) if not isinstance(db, str) else db)
        if events is not None:
            z.writestr("data/events/tracker.jsonl", events)
        if settings:
            z.writestr("data/state.json", json.dumps({"profiles": {"emerald-kaizo": {"attempt": n}}, "last": None}))
            z.writestr("data/bindings.json", "{}")
            z.writestr("data/settings/Emerald Kaizo.rnqs", b"\x00\x00\x01\x44")
        if save is not None:
            z.writestr("saves/GBA/SaveRAM/Emerald Kaizo AutoRandomized.SaveRAM", save)
        if state is not None:
            z.writestr("states/GBA/State/Emerald Kaizo AutoRandomized.QuickSave1.State", state)
        z.writestr("README.txt", "Ironmon Launcher backup, made 2026-12-13 21:30.\r\n")
        for name, data in extra:
            z.writestr(name, data)
    return buf.getvalue()


def clean():
    box.reset_log()
    for p in [core.STATE_FILE, os.path.join(core.DATA, "bindings.json"), B.PENDING]:
        if os.path.exists(p):
            os.remove(p)
    for p in glob.glob(os.path.join(core.DATA, B.SAFETY_GLOB)) + glob.glob(os.path.join(core.DATA, B.UNDO_GLOB)):
        os.remove(p)
    for p in (SAVE, RNQS):
        if os.path.isfile(p):
            os.remove(p)
    for d in (STATE, B.DEST, B.IMPORT_DIR):    # STATE is a folder in the failed-write test
        shutil.rmtree(d, ignore_errors=True)
        if os.path.isfile(d):
            os.remove(d)


class ImportZip(unittest.TestCase):
    def setUp(self):
        clean()
        self.addCleanup(clean)

    def points(self):
        return {p["id"]: p for p in B.restore_points()}

    # ------------------------------------------------------------ a fresh install
    def test_fresh_install_preview_restore_and_undo(self):
        info = B.inspect_upload(backup_zip(), "ironmon-backup-2026-12-13.zip")
        # nothing has changed yet: only the zip waits to be restored
        self.assertFalse(os.path.exists(A.LOG_FILE))
        self.assertFalse(os.path.exists(SAVE))
        self.assertTrue(os.path.exists(B.PENDING))
        self.assertEqual(info["name"], "ironmon-backup-2026-12-13.zip")
        self.assertEqual(info["current"], 0)
        self.assertEqual(info["made"], int(time.mktime(time.strptime("2026-12-13 21:30", "%Y-%m-%d %H:%M"))))
        log = info["parts"]["log"]
        self.assertEqual((log["attempts"], log["files"], log["replaces"], log["events"]), (5, 2, 0, 1))
        self.assertEqual(log["games"], [{"name": "Emerald Kaizo", "attempts": 4},
                                        {"name": "FireRed Standard", "attempts": 1}])
        self.assertIsInstance(log["newest"], int)
        self.assertEqual(info["parts"]["settings"]["names"],
                         ["attempt counters and last played", "controls", "randomizer settings files"])
        sv = info["parts"]["saves"]
        self.assertEqual((sv["saves"], sv["states"], sv["systems"], sv["replaces"]), (1, 1, ["GBA"], 0))
        self.assertEqual(info["skipped"], 0)

        res = B.import_pending(info["token"], ["log", "settings", "saves"])
        self.assertEqual((res["attempts"], res["before"], res["replaced"], res["added"]), (5, 0, 0, 7))
        self.assertFalse(os.path.exists(B.PENDING))                   # used once
        self.assertEqual(read(SAVE), b"NEW-SAVE")
        self.assertEqual(read(STATE), b"NEW-STATE")
        self.assertTrue(os.path.exists(RNQS))
        db = A.load()
        self.assertEqual(len(db["attempts"]), 5)
        self.assertEqual(db["attempts"]["emerald-kaizo#1"]["notes"], "from the zip")
        # the old PC's event path becomes this PC's, so the events that came along aren't read twice
        self.assertEqual(db["offsets"], {core.TRACKER_EVENTS: 4 * len(b'{"type":"x"}\n')})
        self.assertEqual(len(A.ingest()["attempts"]), 5)
        note = A.recovered_notice(A.load())
        self.assertIn("restored from ironmon-backup-2026-12-13.zip", note)
        self.assertIn("undo", note)

        # Backups lists what was there before (nothing): Undo it takes the restored files away again
        pid = "import/" + res["kept"]
        p = self.points()[pid]
        self.assertEqual((p["kind"], p["attempts"], p["files"], p["why"], p["from"]),
                         ("import", 0, 7, "import", "ironmon-backup-2026-12-13.zip"))
        undo = B.restore(pid)
        self.assertEqual((undo["kind"], undo["removed"], undo["attempts"], undo["before"]), ("import", 7, 0, 5))
        for path in (A.LOG_FILE, SAVE, STATE, core.STATE_FILE, core.TRACKER_EVENTS):
            self.assertFalse(os.path.exists(path), path)
        # ...and the undo is kept the same way, so it can be redone
        redo = "import/" + undo["kept"]
        self.assertEqual(self.points()[redo]["why"], "undo")
        self.assertEqual(self.points()[redo]["attempts"], 5)
        B.restore(redo)
        self.assertEqual(len(A.load()["attempts"]), 5)
        self.assertEqual(read(SAVE), b"NEW-SAVE")

    def test_over_an_install_keeps_what_it_replaces(self):
        A.save(log_with(3, note="mine"))
        put(SAVE, b"MY-SAVE")
        put(core.TRACKER_EVENTS, b'{"mine":1}\n')
        info = B.inspect_upload(backup_zip(), "b.zip")
        self.assertEqual(info["current"], 3)
        self.assertEqual(info["parts"]["log"]["replaces"], 2)          # the log and its events
        self.assertEqual(info["parts"]["saves"]["replaces"], 1)
        res = B.import_pending(info["token"], ["saves"])                # only the saves
        self.assertEqual((res["written"], res["replaced"], res["added"]), (2, 1, 1))
        self.assertEqual(read(SAVE), b"NEW-SAVE")
        self.assertEqual(A.load()["attempts"]["emerald-kaizo#1"]["notes"], "mine")   # the log wasn't touched
        p = self.points()["import/" + res["kept"]]
        self.assertIsNone(p["attempts"])                                # the page says "log not changed"
        with zipfile.ZipFile(os.path.join(core.DATA, res["kept"])) as z:  # the save it replaced, kept first
            self.assertEqual(z.read("saves/GBA/SaveRAM/Emerald Kaizo AutoRandomized.SaveRAM"), b"MY-SAVE")
        B.restore("import/" + res["kept"])
        self.assertEqual(read(SAVE), b"MY-SAVE")
        self.assertFalse(os.path.exists(STATE))                         # the savestate it added is taken away

    def test_a_zip_without_events_leaves_this_pcs_events_for_the_log_it_replaces(self):
        A.save(log_with(2))
        put(core.TRACKER_EVENTS, b'{"type":"session"}\n' * 3)
        info = B.inspect_upload(backup_zip(events=None, save=None, state=None, settings=False), "b.zip")
        B.import_pending(info["token"], ["log"])
        self.assertEqual(A.load()["offsets"], {core.TRACKER_EVENTS: os.path.getsize(core.TRACKER_EVENTS)})
        self.assertEqual(read(core.TRACKER_EVENTS), b'{"type":"session"}\n' * 3)

    def test_zipped_again_in_a_folder_of_its_own(self):
        # unzipped and zipped again with Windows' Send to > Compressed folder: everything under one folder
        src = zipfile.ZipFile(io.BytesIO(backup_zip()))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for n in src.namelist():
                z.writestr("ironmon-backup-2026-12-13/" + n, src.read(n))
        put(SAVE, b"MY-SAVE")
        info = B.inspect_upload(buf.getvalue(), "again.zip")
        self.assertEqual(info["parts"]["log"]["attempts"], 5)
        res = B.import_pending(info["token"], ["log", "saves"])
        self.assertEqual(read(SAVE), b"NEW-SAVE")
        with zipfile.ZipFile(os.path.join(core.DATA, res["kept"])) as z:   # kept under a backup's own names
            self.assertEqual(sorted(z.namelist()), [B.SAFETY_INFO,
                                                    "saves/GBA/SaveRAM/Emerald Kaizo AutoRandomized.SaveRAM"])
            self.assertEqual(json.loads(z.read(B.SAFETY_INFO))["added"], [
                "data/attempts.json", "data/events/tracker.jsonl",
                "states/GBA/State/Emerald Kaizo AutoRandomized.QuickSave1.State"])
        B.restore("import/" + res["kept"])
        self.assertEqual(read(SAVE), b"MY-SAVE")
        self.assertFalse(os.path.exists(A.LOG_FILE))
        self.assertFalse(os.path.exists(STATE))

    def test_files_that_arent_part_of_a_backup_are_left_out(self):
        extra = [("Launcher/app/core.py", "print('hi')"), ("data/evil.py", "x"), ("data/runs/x.png", b"p"),
                 ("saves/GBA/SaveRAM/notes.txt", "x"), ("data/launcher.log", "x")]
        info = B.inspect_upload(backup_zip(extra=extra), "b.zip")
        self.assertEqual(info["skipped"], 5)
        res = B.import_pending(info["token"], list(B.PARTS))
        self.assertEqual(res["written"], 7)
        self.assertFalse(os.path.exists(os.path.join(core.DATA, "evil.py")))
        self.assertFalse(os.path.exists(os.path.join(core.BIZHAWK, "GBA", "SaveRAM", "notes.txt")))

    # ------------------------------------------------------------ refused: nothing changes
    def refused(self, data, says):
        A.save(log_with(2))
        before = read(A.LOG_FILE)
        with self.assertRaises(B.ImportProblem) as cm:
            B.inspect_upload(data, "x.zip")
        self.assertIn(says, str(cm.exception))
        self.assertEqual(read(A.LOG_FILE), before)
        self.assertFalse(os.path.exists(B.PENDING))                    # a zip that can't be restored isn't kept
        self.assertEqual(glob.glob(os.path.join(core.DATA, B.SAFETY_GLOB)), [])

    def test_refuses_what_isnt_a_backup_or_isnt_safe(self):
        self.refused(b"", "empty")
        self.refused(b"hello", "isn't a zip")
        self.refused(b"PK\x03\x04broken", "isn't a zip, or it's damaged")
        bad_names = ["../evil.json", "data/../../evil.json", "/etc/evil", "data/settings/CON.rnqs",
                     "saves/GBA/SaveRAM/a:b.SaveRAM"]
        if os.sep == "/":   # on Windows zipfile itself turns a backslash into "/" (then ".." etc. are caught)
            bad_names.append("data\\..\\evil.json")
        for bad in bad_names:
            self.refused(backup_zip(extra=[(bad, "x")]), "could land outside its folder")
        self.assertFalse(os.path.exists(os.path.join(core.ROOT, "evil.json")))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("photos/cat.jpg", b"x")
        self.refused(buf.getvalue(), "isn't an Ironmon Launcher backup")
        self.refused(backup_zip(log='{"attempts": '), "attempt log in that zip can't be read")
        self.refused(backup_zip(log=json.dumps({"attempts": []})), "attempt log in that zip can't be read")

    def test_refuses_a_damaged_zip(self):
        data = bytearray(backup_zip(save=b"S" * 5000))
        i = data.find(b"saves/GBA/SaveRAM") + 60          # inside that file's packed bytes
        data[i:i + 8] = b"\xff" * 8
        self.refused(bytes(data), "damaged")

    def test_refuses_a_zip_bigger_than_a_backup(self):
        old = B.IMPORT_MAX_BYTES
        B.IMPORT_MAX_BYTES = 1000
        self.addCleanup(setattr, B, "IMPORT_MAX_BYTES", old)
        self.refused(backup_zip(save=b"S" * 2000), "unpacks to more")

    def test_a_token_works_once_and_only_for_its_zip(self):
        A.save(log_with(2))
        info = B.inspect_upload(backup_zip(), "b.zip")
        for bad in ("", None, "nope", info["token"][:-1] + "x"):
            with self.assertRaises(B.ImportProblem):
                B.import_pending(bad, list(B.PARTS))
        with self.assertRaises(B.ImportProblem) as cm:
            B.import_pending(info["token"], [])
        self.assertIn("Pick what to restore", str(cm.exception))
        with open(B.PENDING, "ab") as f:                              # swapped after the check
            f.write(b"x")
        with self.assertRaises(B.ImportProblem) as cm:
            B.import_pending(info["token"], list(B.PARTS))
        self.assertIn("changed since it was checked", str(cm.exception))
        self.assertEqual(len(A.load()["attempts"]), 2)
        info = B.inspect_upload(backup_zip(), "b.zip")
        B.import_pending(info["token"], ["log"])
        with self.assertRaises(B.ImportProblem):
            B.import_pending(info["token"], ["log"])                   # used up

    def test_not_while_bizhawk_is_open(self):
        A.save(log_with(2))
        info = B.inspect_upload(backup_zip(), "b.zip")
        real = core.bizhawk_running
        core.bizhawk_running = lambda: True
        self.addCleanup(setattr, core, "bizhawk_running", real)
        with self.assertRaises(B.ImportProblem) as cm:
            B.import_pending(info["token"], list(B.PARTS))
        self.assertIn("Close BizHawk first", str(cm.exception))
        self.assertEqual(len(A.load()["attempts"]), 2)
        self.assertFalse(os.path.exists(SAVE))
        self.assertEqual(glob.glob(os.path.join(core.DATA, B.SAFETY_GLOB)), [])
        self.assertTrue(os.path.exists(B.PENDING))                     # close the game and press Restore again

    def test_a_write_that_fails_puts_back_what_was_written(self):
        A.save(log_with(2, note="mine"))
        os.makedirs(STATE)              # a folder where the savestate goes: that write fails (after the log's)
        info = B.inspect_upload(backup_zip(), "b.zip")
        with self.assertRaises(B.ImportProblem) as cm:
            B.import_pending(info["token"], list(B.PARTS))
        self.assertIn("Nothing was changed", str(cm.exception))
        self.assertEqual(A.load()["attempts"]["emerald-kaizo#1"]["notes"], "mine")
        self.assertEqual(len(A.load()["attempts"]), 2)
        self.assertFalse(os.path.exists(SAVE))                          # added, then taken away again
        self.assertFalse(os.path.exists(STATE + ".import-tmp"))
        self.assertFalse(os.path.exists(core.STATE_FILE))
        self.assertEqual(glob.glob(os.path.join(core.DATA, B.SAFETY_GLOB)), [])

    def test_old_safety_zips_are_trimmed(self):
        for i in range(B.KEEP_SAFETY + 2):
            with zipfile.ZipFile(os.path.join(core.DATA, f"before-import-202612{i:02d}-000000.zip"), "w") as z:
                z.writestr(B.SAFETY_INFO, json.dumps({"why": "import", "from": "old.zip", "added": [], "files": 0}))
        info = B.inspect_upload(backup_zip(), "b.zip")
        res = B.import_pending(info["token"], ["saves"])
        left = glob.glob(os.path.join(core.DATA, B.SAFETY_GLOB))
        self.assertEqual(len(left), B.KEEP_SAFETY)
        self.assertIn(os.path.join(core.DATA, res["kept"]), left)

    def test_setup_check_offers_it_on_an_empty_log(self):
        rep = core.setup_report()
        log = next(i for g in rep["groups"] for i in g["items"] if i["id"] == "log")
        self.assertEqual(log["action"], {"kind": "restorezip"})
        self.assertIn("Restore from a backup zip", log["fix"])
        A.save(log_with(1))
        rep = core.setup_report()
        log = next(i for g in rep["groups"] for i in g["items"] if i["id"] == "log")
        self.assertNotIn("action", log)


class ImportServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def setUp(self):
        clean()
        self.addCleanup(clean)

    def call(self, path, body, origin=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        c.request("POST", path, body=json.dumps(body).encode(), headers={
            "Host": f"127.0.0.1:{self.port}", "Content-Type": "application/json",
            "Origin": origin or f"http://127.0.0.1:{self.port}"})
        r = c.getresponse()
        raw = r.read()
        c.close()
        return r.status, json.loads(raw)

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        c.request("GET", path, headers={"Host": f"127.0.0.1:{self.port}"})
        r = c.getresponse()
        raw = r.read()
        c.close()
        return json.loads(raw)

    def test_inspect_import_and_undo(self):
        A.save(log_with(1))
        url = "data:application/zip;base64," + base64.b64encode(backup_zip()).decode()
        code, d = self.call("/api/backup/import/inspect", {"file": url, "name": "C:\\fakepath\\b.zip"})
        self.assertEqual(code, 200)
        self.assertEqual(d["name"], "b.zip")
        self.assertEqual(d["parts"]["log"]["attempts"], 5)
        self.assertNotIn(core.DATA, json.dumps(d))                      # no paths go to the page
        code, r = self.call("/api/backup/import", {"token": d["token"], "parts": ["log", "saves"]})
        self.assertEqual(code, 200)
        self.assertEqual((r["now"], r["before"], r["parts"]), (5, 1, ["log", "saves"]))
        self.assertFalse(os.path.exists(core.STATE_FILE))              # settings weren't picked
        pts = self.get("/api/backups")["points"]
        imp = [p for p in pts if p["kind"] == "import"]
        self.assertEqual(len(imp), 1)
        self.assertNotIn("_path", imp[0])
        code, r = self.call("/api/backup/restore", {"id": imp[0]["id"]})
        self.assertEqual(code, 200)
        self.assertEqual((r["kind"], r["now"]), ("import", 1))

    def test_bad_requests(self):
        self.assertEqual(self.call("/api/backup/import/inspect", {"file": "data:;base64,@@@"})[0], 400)
        code, d = self.call("/api/backup/import/inspect", {"file": base64.b64encode(b"nope").decode()})
        self.assertEqual(code, 400)
        self.assertIn("isn't a zip", d["error"])
        code, d = self.call("/api/backup/import", {"token": "nope", "parts": ["log"]})
        self.assertEqual(code, 409)
        self.assertIn("Pick it again", d["error"])
        url = base64.b64encode(backup_zip()).decode()
        self.assertEqual(self.call("/api/backup/import/inspect", {"file": url}, origin="http://evil.example")[0], 403)
        self.assertFalse(os.path.exists(B.PENDING))
        code, d = self.call("/api/backup/import/inspect", {"file": url})
        self.assertEqual(code, 200)
        self.assertEqual(self.call("/api/backup/import/cancel", {})[0], 200)
        self.assertFalse(os.path.exists(B.PENDING))
        self.assertEqual(self.call("/api/backup/import", {"token": d["token"], "parts": ["log"]})[0], 409)


class ImportPage(unittest.TestCase):
    def test_page(self):
        with open(UI, encoding="utf-8") as f:
            html = f.read()
        for bit in ('id="bkFile"', 'id="bkPick"', "Restore from a backup zip…", '"/api/backup/import/inspect"',
                    '"/api/backup/import"', '"/api/backup/import/cancel"', 'data-imppart="${k}"', 'id="bkImpGo"',
                    'data-chk="restorezip"', "Nothing has changed yet", "Undo it", "readAsDataURL(f)",
                    "${esc(d.name)}", "${esc(g.name)}"):
            self.assertIn(bit, html)
        self.assertIn('addEventListener("close",impReset)', html)       # closing the dialog forgets the zip


if __name__ == "__main__":
    unittest.main()
