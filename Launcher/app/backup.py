"""Copies the attempt log (and each attempt's seed log and death screenshot) into OneDrive.

The log and the in-game saves are backed up: ROMs, seeds and the emulator stay out of OneDrive.
Backup folder: OneDrive\\Desktop\\Ironmon\\Attempt log backup
  attempts.json          always the latest copy
  events\\*.jsonl        the raw tracker events the log is built from
  runs\\                 seed logs and death screenshots
  saves\\<system>\\       the in-game saves (BizHawk .SaveRAM files), latest copy of each
  daily\\attempts-YYYY-MM-DD.json   one snapshot per day, last 30 kept
  nightly\\ironmon-YYYY-MM-DD.zip   once a day: the whole log, the launcher's own settings and every in-game save,
                                    so any day of the last two weeks can be put back (last 14 kept)
"""
import glob
import json
import os
import shutil
import threading
import time
import zipfile

from . import core

ONEDRIVE = os.environ.get("OneDrive") or os.path.join(os.path.expanduser("~"), "OneDrive")


def _dest():
    """OneDrive/Desktop/Ironmon/Attempt log backup when OneDrive is set up on this PC (so the copy is
    off the machine); otherwise Launcher/data/backup, so a fresh install never writes somewhere odd."""
    if os.path.isdir(os.path.join(ONEDRIVE, "Desktop")):
        return os.path.join(ONEDRIVE, "Desktop", "Ironmon", "Attempt log backup")
    return os.path.join(core.DATA, "backup")


DEST = _dest()
KEEP_DAILY = 30
KEEP_NIGHTLY = 14
# the launcher's own files worth keeping (not caches, seeds or window pictures)
NIGHTLY_DATA = ("attempts.json", "runs.json", "state.json", "custom_rules.json", "bindings.json", "ui_theme.json",
                "goals.json", "session.json", "picks.json", "discord.json", "friends.json", "variants.json", "hacks.json", "stream.json", "settings", "events")
DELAY = 20  # seconds: batch bursts of changes into one copy

_timer = None
_lock = threading.Lock()


def _copy_if_newer(src, dst):
    if not os.path.exists(src):
        return
    if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src) and os.path.getsize(dst) == os.path.getsize(src):
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)


def run():
    """Does the backup now. Safe to call any time; never raises."""
    global _timer
    with _lock:
        _timer = None
        try:
            # With no OneDrive the copies go to Launcher/data/backup (DEST): the daily snapshots still guard against a
            # damaged log or a bad edit, and the Setup check says they're on this PC only.
            log = os.path.join(core.DATA, "attempts.json")
            if os.path.exists(log) and not good_log(_read(log)):
                log = None  # damaged: never let it replace the good copies (attempts.load sets it aside)
            if log:
                _copy_if_newer(log, os.path.join(DEST, "attempts.json"))
            for f in glob.glob(os.path.join(core.EVENTS_DIR, "*.jsonl")):
                _copy_if_newer(f, os.path.join(DEST, "events", os.path.basename(f)))
            for f in glob.glob(os.path.join(core.RUNS, "*")):
                _copy_if_newer(f, os.path.join(DEST, "runs", os.path.basename(f)))
            # in-game saves (SAVES.md #6): the live .SaveRAM of every game, so a disk failure can't take an Original
            # playthrough or a run in progress with it. The .previous copies stay on this PC only.
            for f in glob.glob(os.path.join(core.BIZHAWK, "*", "SaveRAM", "*.SaveRAM")):
                system = os.path.basename(os.path.dirname(os.path.dirname(f)))
                _copy_if_newer(f, os.path.join(DEST, "saves", system, os.path.basename(f)))
            if log and os.path.exists(log):
                daily = os.path.join(DEST, "daily", time.strftime("attempts-%Y-%m-%d.json"))
                os.makedirs(os.path.dirname(daily), exist_ok=True)
                shutil.copy2(log, daily)
                for old in sorted(glob.glob(os.path.join(DEST, "daily", "attempts-*.json")))[:-KEEP_DAILY]:
                    os.remove(old)
            return True
        except OSError:
            return False


def good_log(db):
    """True for an attempt log worth keeping: {"attempts": {...}, ...}."""
    return isinstance(db, dict) and isinstance(db.get("attempts"), dict)


def _read(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def latest_log():
    """The newest readable attempt log among the backups, for when data/attempts.json is damaged: the latest copy,
    then the daily snapshots, then the nightly zips, newest first. (db, where it came from) or (None, None)."""
    tries = [os.path.join(DEST, "attempts.json")]
    tries += sorted(glob.glob(os.path.join(DEST, "daily", "attempts-*.json")), reverse=True)
    for path in tries:
        db = _read(path)
        if good_log(db):
            return db, path
    for path in sorted(glob.glob(os.path.join(DEST, "nightly", "ironmon-*.zip")), reverse=True):
        try:
            with zipfile.ZipFile(path) as z:
                db = json.loads(z.read("data/attempts.json").decode("utf-8-sig"))
        except (OSError, KeyError, ValueError, zipfile.BadZipFile):
            continue
        if good_log(db):
            return db, path
    return None, None


def soon():
    """Schedules a backup a few seconds from now (repeated calls are merged)."""
    global _timer
    with _lock:
        if _timer is None:
            _timer = threading.Timer(DELAY, run)
            _timer.daemon = True
            _timer.start()


def on_onedrive():
    """True when the backups go to OneDrive (off this PC), False when they stay in Launcher/data/backup."""
    try:
        return os.path.commonpath([os.path.abspath(DEST), os.path.abspath(ONEDRIVE)]) == os.path.abspath(ONEDRIVE)
    except ValueError:  # another drive
        return False


def status():
    p = os.path.join(DEST, "attempts.json")
    return {"folder": DEST, "last": int(os.path.getmtime(p)) if os.path.exists(p) else None, "nightly": last_nightly(),
            "onedrive": on_onedrive()}


def nightly_files():
    """(path on disk, name in the zip) for everything the nightly snapshot holds."""
    out = []
    for name in NIGHTLY_DATA:
        p = os.path.join(core.DATA, name)
        if os.path.isfile(p):
            out.append((p, "data/" + name))
        elif os.path.isdir(p):
            for root, _, files in os.walk(p):
                for f in files:
                    full = os.path.join(root, f)
                    out.append((full, "data/" + os.path.relpath(full, core.DATA).replace(os.sep, "/")))
    for pattern, top in ((("*", "SaveRAM", "*.SaveRAM"), "saves"), (("*", "State", "*.State"), "states")):
        for f in glob.glob(os.path.join(core.BIZHAWK, *pattern)):
            out.append((f, top + "/" + os.path.relpath(f, core.BIZHAWK).replace(os.sep, "/")))
    return out


def nightly(force=False):
    """Today's snapshot zip, if there isn't one yet (or force). Old ones past KEEP_NIGHTLY are removed.
    Returns the zip's path, or None when nothing was written. Never raises."""
    try:
        folder = os.path.join(DEST, "nightly")
        path = os.path.join(folder, time.strftime("ironmon-%Y-%m-%d.zip"))
        if os.path.exists(path) and not force:
            return None
        files = nightly_files()
        if not files:
            return None
        os.makedirs(folder, exist_ok=True)
        tmp = path + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for src, name in files:
                try:
                    z.write(src, name)
                except OSError:  # a save being written right now: tomorrow's snapshot gets it
                    pass
        os.replace(tmp, path)
        for old in sorted(glob.glob(os.path.join(folder, "ironmon-*.zip")))[:-KEEP_NIGHTLY]:
            os.remove(old)
        return path
    except Exception:
        core.note_error("backup.nightly")
        return None


def last_nightly():
    zips = sorted(glob.glob(os.path.join(DEST, "nightly", "ironmon-*.zip")))
    return {"path": zips[-1], "at": int(os.path.getmtime(zips[-1])), "count": len(zips)} if zips else None


def start_nightly(every=1800):
    """Checks at startup and every half hour that today's snapshot exists, so it happens even if the launcher is
    closed at night."""
    def loop():
        while True:
            nightly()
            time.sleep(every)
    threading.Thread(target=loop, daemon=True, name="nightly-backup").start()


# ---------------------------------------------------------------- Backups dialog (2026-12-14): put a copy back, or take one
UNDO_GLOB = "attempts.before-restore-*.json"   # in Launcher/data: the log as it was before each restore
KEEP_UNDO = 10


def _read_point(path):
    """The attempt log inside a backup file (a .json copy or a nightly .zip), or None."""
    if path.lower().endswith(".zip"):
        try:
            with zipfile.ZipFile(path) as z:
                return json.loads(z.read("data/attempts.json").decode("utf-8-sig"))
        except (OSError, KeyError, ValueError, zipfile.BadZipFile):
            return None
    return _read(path)


def restore_points():
    """Every copy of the attempt log that can be put back, newest first: the latest copy, the daily snapshots, the
    nightly zips, and the log as it was before an earlier restore (to undo it). A copy that can't be read is left out.
    [{id, kind, at, attempts}]: `id` is the only thing the page sends back (never a path)."""
    found = [("latest", os.path.join(DEST, "attempts.json"))]
    found += [("daily", p) for p in glob.glob(os.path.join(DEST, "daily", "attempts-*.json"))]
    found += [("nightly", p) for p in glob.glob(os.path.join(DEST, "nightly", "ironmon-*.zip"))]
    found += [("zip", p) for p in glob.glob(os.path.join(DEST, "*.zip"))]   # a downloaded backup dropped back in
    found += [("undo", p) for p in glob.glob(os.path.join(core.DATA, UNDO_GLOB))]
    out = []
    for kind, path in found:
        if not os.path.isfile(path):
            continue
        n = _count_cached(path)
        if n is None:
            continue
        pid = "undo/" + os.path.basename(path) if kind == "undo" else \
            os.path.relpath(path, DEST).replace(os.sep, "/")
        out.append({"id": pid, "kind": kind, "at": int(os.path.getmtime(path)), "attempts": n,
                    "_path": path})
    out.sort(key=lambda p: (p["at"], p["kind"] == "latest"), reverse=True)
    return out


_COUNTS = {}


def _count_cached(path):
    """count() of the log in a backup file, or None when it can't be read; remembered by path, size and time."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (path, st.st_size, st.st_mtime_ns)
    if key not in _COUNTS:
        db = _read_point(path)
        _COUNTS[key] = count(db) if good_log(db) else None
    return _COUNTS[key]


def count(db):
    """Attempts in a log, leaving out archived ones like the Attempt log does."""
    return sum(1 for a in db["attempts"].values() if isinstance(a, dict) and not a.get("archived"))


def restore(point_id):
    """Puts the attempt log back from one of restore_points(). The log as it is now is kept first (Launcher/data/
    attempts.before-restore-<time>.json, itself a restore point, so a restore can be undone); attempts played since
    the copy come back from the tracker's events on the next read, as after a damaged file. Raises ValueError for an
    unknown id or a copy that can't be read. {attempts, before, kept}."""
    from . import attempts
    point = next((p for p in restore_points() if p["id"] == point_id), None)
    if point is None:
        raise ValueError("That backup isn't there any more. Open Backups again to see what can be put back.")
    db = _read_point(point["_path"])
    if not good_log(db):
        raise ValueError("That backup can't be read.")
    with attempts._lock:
        cur = attempts.LOG_FILE
        before = _read(cur)
        kept = None
        if os.path.exists(cur):
            stem = time.strftime("attempts.before-restore-%Y%m%d-%H%M%S")
            kept = os.path.join(core.DATA, stem + ".json")
            n = 2
            while os.path.exists(kept):   # two restores in one second: never write over a kept log
                kept = os.path.join(core.DATA, f"{stem}-{n}.json")
                n += 1
            shutil.copy2(cur, kept)
        db.pop("recovered", None)
        db["recovered"] = {"at": int(time.time()), "from": point_id, "backupTime": point["at"], "manual": True,
                           "kept": os.path.basename(kept) if kept else None}
        db.setdefault("offsets", {})
        core.save_json(cur, db)
    for old in sorted(glob.glob(os.path.join(core.DATA, UNDO_GLOB)))[:-KEEP_UNDO]:
        if old != kept:
            os.remove(old)
    core._log(f"attempts.json: put back from {point_id} ({count(db)} attempts) at the player's request; "
              f"the log before it is kept as {os.path.basename(kept) if kept else '(none)'}.")
    return {"attempts": count(db), "before": count(before) if good_log(before) else 0,
            "kept": os.path.basename(kept) if kept else None}


def download_zip():
    """A backup zip to keep somewhere else (another drive, a new PC): the same files as the nightly snapshot (the log,
    its events, the launcher's settings, every in-game save and savestate), made now. Returns the zip's bytes."""
    import io
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for src, name in nightly_files():
            try:
                z.write(src, name)
            except OSError:  # a save being written right now
                pass
        z.writestr("README.txt", "Ironmon Launcher backup, made " + time.strftime("%Y-%m-%d %H:%M") + ".\r\n\r\n"
                   "data\\   the attempt log (attempts.json), its tracker events and the launcher's settings\r\n"
                   "saves\\  the in-game saves (BizHawk SaveRAM), by system\r\n"
                   "states\\ BizHawk savestates, by system\r\n\r\n"
                   "To use it on another PC: close the launcher, copy what's in data\\ into Launcher\\data and what's in\r\n"
                   "saves\\ and states\\ into the BizHawk folder, then start it again. To put back only the attempt\r\n"
                   "log, drop this zip in the backup folder and pick it under Attempt log > Backups.\r\n")
    return buf.getvalue()
