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
            if not os.path.isdir(ONEDRIVE):
                return False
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


def status():
    p = os.path.join(DEST, "attempts.json")
    return {"folder": DEST, "last": int(os.path.getmtime(p)) if os.path.exists(p) else None, "nightly": last_nightly()}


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
