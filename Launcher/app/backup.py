"""Copies the attempt log (and each attempt's seed log and death screenshot) into OneDrive.

The log and the in-game saves are backed up: ROMs, seeds and the emulator stay out of OneDrive.
Backup folder: OneDrive\\Desktop\\Ironmon\\Attempt log backup
  attempts.json          always the latest copy
  events\\*.jsonl        the raw tracker events the log is built from
  runs\\                 seed logs and death screenshots
  saves\\<system>\\       the in-game saves (BizHawk .SaveRAM files), latest copy of each
  daily\\attempts-YYYY-MM-DD.json   one snapshot per day, last 30 kept
"""
import glob
import os
import shutil
import threading
import time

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
            if os.path.exists(log):
                daily = os.path.join(DEST, "daily", time.strftime("attempts-%Y-%m-%d.json"))
                os.makedirs(os.path.dirname(daily), exist_ok=True)
                shutil.copy2(log, daily)
                for old in sorted(glob.glob(os.path.join(DEST, "daily", "attempts-*.json")))[:-KEEP_DAILY]:
                    os.remove(old)
            return True
        except OSError:
            return False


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
    return {"folder": DEST, "last": int(os.path.getmtime(p)) if os.path.exists(p) else None}
