"""The attempt log can't be wiped by a damaged file, and edits are checked before they're saved.

- A damaged attempts.json (not JSON, or the wrong shape) is kept aside as attempts.broken-<time>.json and the newest
  good backup is put back; with no backup, the log is rebuilt from the tracker's events. The Log tab says so.
- The backup never copies a damaged attempts.json over the good copies.
- Editing an attempt (or logging one by hand) with a bad value is refused with a message for the player, and nothing
  is half-saved. The server answers 400 with that message.

Writes only in the sandbox; the backup folder is a temp folder per test.
"""
import glob
import http.client
import json
import os
import tempfile
import time
import unittest
import zipfile
from unittest import mock

import sandbox

box = sandbox.get()
A, core, backup = box.attempts, box.core, box.backup


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def broken_copies(path):
    stem, ext = os.path.splitext(path)
    return glob.glob(f"{stem}.broken-*{ext}")


class Isolated(unittest.TestCase):
    """Empty log, no leftover broken copies, and a backup folder of its own."""

    def setUp(self):
        box.reset_log()
        self.dest = tempfile.mkdtemp(prefix="backup-", dir=box.root)
        p = mock.patch.object(backup, "DEST", self.dest)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.clean_broken)

    def clean_broken(self):
        for f in glob.glob(os.path.join(core.DATA, "*.broken-*")):
            os.remove(f)

    def good_log(self, notes="kept note"):
        rec = A.add_manual({"game": "emerald", "ruleset": "kaizo", "notes": notes, "cause": "Crit"})
        return rec["id"], A.load()


class DamagedLog(Isolated):
    def test_damaged_log_is_kept_aside_and_restored_from_backup(self):
        rid, db = self.good_log()
        write(os.path.join(self.dest, "attempts.json"), json.dumps(db))
        write(A.LOG_FILE, '{"version": 1, "attempts": {"emer')   # cut off mid-write
        got = A.load()
        self.assertEqual(got["attempts"][rid]["notes"], "kept note")
        self.assertEqual(len(broken_copies(A.LOG_FILE)), 1, "the damaged file should be kept, not overwritten")
        with open(broken_copies(A.LOG_FILE)[0], encoding="utf-8") as f:
            self.assertIn('"emer', f.read())
        # put back on disk right away, so the next load doesn't start empty
        self.assertEqual(A.load()["attempts"][rid]["cause"], "Crit")
        notice = A.summary()["recovered"]
        self.assertIn("damaged", notice)
        self.assertIn("attempts.json", notice)

    def test_daily_snapshot_or_nightly_zip_is_used_when_the_latest_copy_is_damaged_too(self):
        rid, db = self.good_log("from the zip")
        write(os.path.join(self.dest, "attempts.json"), "")          # the latest copy is empty
        os.makedirs(os.path.join(self.dest, "nightly"))
        with zipfile.ZipFile(os.path.join(self.dest, "nightly", "ironmon-2026-12-01.zip"), "w") as z:
            z.writestr("data/attempts.json", json.dumps(db))
        write(os.path.join(self.dest, "nightly", "ironmon-2026-12-02.zip"), "not a zip")
        write(A.LOG_FILE, "\x00\x00\x00")
        self.assertEqual(A.load()["attempts"][rid]["notes"], "from the zip")

        db["attempts"][rid]["notes"] = "from the daily"
        write(os.path.join(self.dest, "daily", "attempts-2026-12-05.json"), json.dumps(db))
        write(A.LOG_FILE, "[]")                                       # JSON, but not a log
        self.assertEqual(A.load()["attempts"][rid]["notes"], "from the daily")

    def test_no_backup_rebuilds_from_events(self):
        write(A.LOG_FILE, "{not json")
        with open(core.TRACKER_EVENTS, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "status", "t": 1_700_000_000, "profile": "Emerald Standard", "attempt": 4,
                                "lead": {"species": "Mudkip", "level": 9}}) + "\n")
        db = A.ingest()
        self.assertEqual(db["attempts"]["emerald-standard#4"]["starter"], "Mudkip")
        self.assertEqual(len(broken_copies(A.LOG_FILE)), 1)
        self.assertIsNone(A.summary()["recovered"])

    def test_notice_goes_after_a_week(self):
        db = {"recovered": {"at": 1_000, "from": "attempts.json", "backupTime": None}}
        self.assertTrue(A.recovered_notice(db, now=1_000 + 3600))
        self.assertIsNone(A.recovered_notice(db, now=1_000 + 8 * 86400))
        self.assertIsNone(A.recovered_notice({}))

    def test_backup_never_copies_a_damaged_log(self):
        _, db = self.good_log()
        write(os.path.join(self.dest, "attempts.json"), json.dumps(db))
        before = os.path.getsize(os.path.join(self.dest, "attempts.json"))
        write(A.LOG_FILE, "{broken")
        future = time.time() + 60
        os.utime(A.LOG_FILE, (future, future))                       # newer than the copy
        with mock.patch.object(backup, "ONEDRIVE", box.root):
            self.assertTrue(backup.run())
        self.assertEqual(os.path.getsize(os.path.join(self.dest, "attempts.json")), before)
        self.assertEqual(glob.glob(os.path.join(self.dest, "daily", "*")), [])


class OtherDataFiles(Isolated):
    def test_broken_state_file_is_kept_aside(self):
        write(core.STATE_FILE, "{oops")
        self.addCleanup(lambda: os.path.exists(core.STATE_FILE) and os.remove(core.STATE_FILE))
        self.assertEqual(core.state(), {"profiles": {}, "last": None})
        self.assertEqual(len(broken_copies(core.STATE_FILE)), 1)
        self.assertFalse(os.path.exists(core.STATE_FILE))

    # file -> (what it holds, how the launcher reads it)
    def stores(self):
        from app import bindings, board, customrules, discord, hacks, livesession, picks, stream, variants
        keys = bindings.defaults()
        keys["buttons"]["Up"]["key"] = "Number7"
        return {
            "picks.json": ({"favorites": ["Mudkip"], "nemesis": "Zubat", "set": 5}, picks.load),
            "friends.json": ({"me": "Ash", "friends": {"gary": {"name": "Gary", "t": 1, "boards": []}}}, board.load),
            "stream.json": ({"on": True, "onTimes": [10]}, stream.load),
            "discord.json": ({"on": True, "client_id": "12345678901234567"}, discord.load),
            "livesession.json": ({"current": None, "history": [{"start": 1, "end": 2}]}, livesession.load),
            "hacks.json": ({"version": 1, "hacks": {"unbound": {"name": "Unbound"}}}, hacks._load),
            "variants.json": ({"version": 1, "runs": {"emerald-kaizo": {"id": "x"}}}, variants._load),
            "custom_rules.json": ({"version": 1, "picks": {}, "presets": {"mine": {"a": 1}}, "setups": {}, "last": None},
                                  customrules._load),
            "bindings.json": (keys, bindings.load),
            "state.json": ({"profiles": {"emerald-kaizo": {"attempt": 412}}, "last": None}, core.state),
            "runs.json": ({"version": 1, "runs": {"r1": {"id": "r1"}}}, core._runs_db),
        }

    def nightly(self, day, files):
        path = os.path.join(self.dest, "nightly", f"ironmon-{day}.zip")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with zipfile.ZipFile(path, "w") as z:
            for name, text in files.items():
                z.writestr("data/" + name, text)

    def test_every_file_the_player_fills_in_comes_back_from_the_nightly_snapshot(self):
        stores = self.stores()
        self.nightly("2026-12-24", {n: json.dumps(v[0]) for n, v in stores.items()})
        self.nightly("2026-12-25", {n: "" for n in stores})                  # taken after the damage: passed over
        with open(os.path.join(self.dest, "nightly", "ironmon-2026-12-26.zip"), "w", encoding="utf-8") as f:
            f.write("not a zip")
        for name, (held, read) in stores.items():
            path = os.path.join(core.DATA, name)
            self.addCleanup(lambda p=path: os.path.exists(p) and os.remove(p))
            for damage in ("", '{"favor', "[]", "\0" * 200):
                with self.subTest(name, damage=damage[:8]):
                    write(path, damage)
                    self.assertEqual(read(), held)
                    self.assertEqual(len(broken_copies(path)), 1, "the damaged one is kept")
                    with open(path, encoding="utf-8") as f:
                        self.assertEqual(json.load(f), held, "and the file is whole again")
                    self.clean_broken()

    def test_without_a_snapshot_the_damaged_file_is_still_kept(self):
        for name, (held, read) in self.stores().items():
            path = os.path.join(core.DATA, name)
            self.addCleanup(lambda p=path: os.path.exists(p) and os.remove(p))
            with self.subTest(name):
                write(path, '{"half')
                self.assertIsNotNone(read())
                self.assertNotEqual(read(), held)
                self.assertEqual(len(broken_copies(path)), 1)

    def test_all_of_them_are_in_the_nightly_snapshot(self):
        self.assertEqual(set(self.stores()) - set(backup.NIGHTLY_DATA), set())

    def test_saving_waits_for_a_file_that_is_held_open(self):
        path, real, tries = os.path.join(core.DATA, "save-test.json"), os.replace, []
        self.addCleanup(os.remove, path)

        def busy(a, b):
            tries.append(1)
            if len(tries) < 3:
                raise PermissionError(13, "in use")
            real(a, b)
        with mock.patch.object(core.os, "replace", busy), mock.patch.object(core.time, "sleep", lambda s: None):
            core.save_json(path, {"a": 2})
        self.assertEqual(core.load_json(path, None), {"a": 2})
        with mock.patch.object(core.os, "replace", mock.Mock(side_effect=PermissionError(13, "in use"))), \
                mock.patch.object(core.time, "sleep", lambda s: None), self.assertRaises(PermissionError):
            core.save_json(path, {"a": 3})
        self.assertEqual(core.load_json(path, None), {"a": 2})
        os.remove(path + ".tmp")

    def test_missing_file_is_just_the_default(self):
        self.assertEqual(core.load_json(os.path.join(core.DATA, "nope.json"), {"x": 1}), {"x": 1})
        self.assertEqual(broken_copies(os.path.join(core.DATA, "nope.json")), [])

    def test_files_outside_launcher_data_and_caches_are_left_in_place(self):
        for path in (os.path.join(core.TRACKER, "ironmon_tracker", "NewRunProfiles.json"),
                     os.path.join(core.CACHE, "dex-test.json")):
            write(path, "{bad")
            self.addCleanup(os.remove, path)
            self.assertEqual(core.load_json(path, {}), {})
            self.assertTrue(os.path.exists(path), f"{path} must not be moved")
            self.assertEqual(broken_copies(path), [])

    def test_save_leaves_no_temp_file(self):
        path = os.path.join(core.DATA, "save-test.json")
        self.addCleanup(os.remove, path)
        core.save_json(path, {"a": 1})
        self.assertEqual(core.load_json(path, None), {"a": 1})
        self.assertFalse(os.path.exists(path + ".tmp"))


class EditChecks(Isolated):
    def test_good_edits_are_tidied(self):
        rid, _ = self.good_log()
        rec = A.update(rid, {"level": "42", "badges": 3.0, "status": "won", "starter": "  Treecko ", "junk": "x"})
        self.assertEqual((rec["level"], rec["badges"], rec["status"], rec["starter"]), (42, 3, "Won", "Treecko"))
        self.assertNotIn("junk", A.load()["attempts"][rid])
        rec = A.update(rid, {"level": "", "status": None})          # blank clears the edit
        self.assertNotIn("level", A.load()["attempts"][rid]["edits"])
        self.assertEqual(rec["status"], "Died")

    def test_bad_edits_are_refused_with_a_message_and_nothing_saved(self):
        rid, before = self.good_log()
        cases = [({"level": "0"}, "Level must be from 1 to 100"),
                 ({"level": "abc"}, "Level must be a whole number"),
                 ({"level": "12.5"}, "Level must be a whole number"),
                 ({"badges": 9}, "Badges must be from 0 to 8"),
                 ({"badges": -1}, "Badges"),
                 ({"status": "Fainted"}, "Result must be one of"),
                 ({"notes": "x" * 5001}, "Notes is too long"),
                 ({"starter": "y" * 121}, "Starter is too long"),
                 ({"killerMon": ["a"]}, "must be text"),
                 # one bad value means none of the good ones are saved either
                 ({"starter": "Mudkip", "level": 500}, "Level")]
        for fields, msg in cases:
            with self.subTest(fields=list(fields)), self.assertRaises(ValueError) as cm:
                A.update(rid, fields)
            self.assertIn(msg, str(cm.exception))
        self.assertEqual(A.load()["attempts"][rid], before["attempts"][rid])

    def test_gold_silver_crystal_allow_sixteen_badges(self):
        rs = box.catalog.rulesets_for("gold")[0]["id"]
        rec = A.add_manual({"game": "gold", "ruleset": rs, "badges": "16"})
        self.assertEqual(rec["badges"], 16)
        with self.assertRaises(ValueError):
            A.update(rec["id"], {"badges": 17})

    def test_manual_entry_checks_every_field_first(self):
        A.add_manual({"game": "emerald", "ruleset": "kaizo"})
        before = A.load()["attempts"]
        for fields in ({"status": "Fainted"}, {"badges": "12"}, {"n": "abc"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                A.add_manual({"game": "emerald", "ruleset": "kaizo", **fields})
        self.assertEqual(A.load()["attempts"], before)

    def test_server_answers_400_with_the_message(self):
        rid, _ = self.good_log()
        port = box.start_server()
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        body = json.dumps({"level": "150"}).encode()
        c.request("POST", "/api/attempt/" + rid.replace("#", "%23"), body,
                  {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"})
        r = c.getresponse()
        status, out = r.status, json.loads(r.read())
        c.close()
        self.assertEqual(status, 400)
        self.assertEqual(out["error"], "Level must be from 1 to 100.")


if __name__ == "__main__":
    unittest.main()
