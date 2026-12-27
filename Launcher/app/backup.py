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
import hashlib
import json
import os
import re
import shutil
import threading
import time
import zipfile
import zlib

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
                "goals.json", "session.json", "picks.json", "discord.json", "friends.json", "variants.json", "hacks.json", "stream.json", "livesession.json",
                "settings", "events")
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


def nightly_json(name, valid):
    """(what Launcher/data/<name> held, the day) in the newest nightly snapshot that has a good one, or (None, None)."""
    for path in sorted(glob.glob(os.path.join(DEST, "nightly", "ironmon-*.zip")), reverse=True):
        try:
            with zipfile.ZipFile(path) as z:
                got = json.loads(z.read("data/" + name).decode("utf-8-sig"))
            if valid(got):
                return got, os.path.basename(path)[len("ironmon-"):-len(".zip")]
        except (OSError, KeyError, ValueError, zipfile.BadZipFile, zlib.error):
            continue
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
    found += [("import", p) for p in glob.glob(os.path.join(core.DATA, SAFETY_GLOB))]
    out = []
    for kind, path in found:
        if not os.path.isfile(path):
            continue
        extra = {}
        if kind == "import":   # the files a restore from a backup zip changed: Put back undoes all of it
            info, n = _safety_info(path)
            if info is None:
                continue
            extra = {"files": info.get("files") or 0, "why": info.get("why") or "import",
                     "from": str(info.get("from") or "")[:120]}
        else:
            n = _count_cached(path)
            if n is None:
                continue
        pid = f"{kind}/" + os.path.basename(path) if kind in ("undo", "import") else \
            os.path.relpath(path, DEST).replace(os.sep, "/")
        out.append(dict({"id": pid, "kind": kind, "at": int(os.path.getmtime(path)), "attempts": n,
                         "_path": path}, **extra))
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
    if point["kind"] == "import":   # undo a restore from a backup zip: every file it changed
        return dict(undo_import(point["_path"]), kind="import")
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


# ---------------------------------------------------------------- Restore from a backup zip (2026-12-14)
# A zip made with Download a backup (or a nightly snapshot), picked on this PC, e.g. on a fresh install. The page
# sends it once to be checked (inspect_upload: nothing is changed, it's kept as data/import/pending.zip and its preview
# comes back with a token), then the parts to restore with that token (import_pending). Every file the restore would
# write over or take away is first kept in data/before-import-<time>.zip, which Backups lists, so it can be undone
# like Put back; undoing keeps what it changes the same way.

IMPORT_DIR = os.path.join(core.DATA, "import")
PENDING = os.path.join(IMPORT_DIR, "pending.zip")
SAFETY_GLOB = "before-import-*.zip"     # in Launcher/data: every file a restore changed, as it was before
SAFETY_INFO = "import.json"             # inside a safety zip: why it was made and the files the restore added
KEEP_SAFETY = 10
UPLOAD_MAX = 256 << 20                  # the zip itself
IMPORT_MAX_BYTES = 1 << 30              # every file in it, unpacked
IMPORT_MAX_FILE = 256 << 20
IMPORT_MAX_FILES = 5000
PARTS = ("log", "settings", "saves")
SETTING_NAMES = {"runs.json": "your runs", "state.json": "attempt counters and last played",
                 "custom_rules.json": "Custom setups", "bindings.json": "controls", "ui_theme.json": "theme",
                 "goals.json": "goals", "session.json": "today's goal", "picks.json": "favorites and nemesis",
                 "discord.json": "Discord", "friends.json": "friends", "variants.json": "variants",
                 "hacks.json": "ROM hacks", "stream.json": "stream mode", "livesession.json": "stream sessions",
                 "settings": "randomizer settings files"}
_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
_BAD_CHARS = re.compile(r'[<>:"|?*\\\x00-\x1f]')


class ImportProblem(ValueError):
    """A backup zip that can't be restored; the message says why in plain words (nothing was changed)."""


def _safe_parts(name):
    """The zip entry's path as a list of folder and file names, or None when it could point outside its folder
    (absolute, a drive, .., a backslash, a name Windows can't hold)."""
    if not name or name.startswith("/") or len(name) > 400:
        return None
    segs = name.rstrip("/").split("/")
    for s in segs:
        if s in ("", ".", "..") or _BAD_CHARS.search(s) or s != s.rstrip(" .") or len(s) > 200 \
                or s.split(".")[0].upper() in _RESERVED:
            return None
    return segs


def _dest(segs):
    """(part, path on this PC) for a backup zip entry, or None for one a restore leaves out."""
    if segs[0] == "data" and len(segs) == 2 and segs[1] == "attempts.json":
        return "log", os.path.join(core.DATA, "attempts.json")
    if segs[0] == "data" and len(segs) == 3 and segs[1] == "events" and segs[2].endswith(".jsonl"):
        return "log", os.path.join(core.EVENTS_DIR, segs[2])
    if segs[0] == "data" and len(segs) == 2 and segs[1] in NIGHTLY_DATA and segs[1].endswith(".json"):
        return "settings", os.path.join(core.DATA, segs[1])
    if segs[0] == "data" and 3 <= len(segs) <= 5 and segs[1] == "settings":
        return "settings", os.path.join(core.SETTINGS_DIR, *segs[2:])
    if len(segs) == 4 and segs[0] == "saves" and segs[2] == "SaveRAM" and segs[3].endswith(".SaveRAM"):
        return "saves", os.path.join(core.BIZHAWK, segs[1], "SaveRAM", segs[3])
    if len(segs) == 4 and segs[0] == "states" and segs[2] == "State" and segs[3].endswith(".State"):
        return "saves", os.path.join(core.BIZHAWK, segs[1], "State", segs[3])
    return None


def _plan(z):
    """Checks a backup zip and lists what a restore would write: ({member: (part, dest)}, entries left out).
    Raises ImportProblem when it isn't a backup zip or it isn't safe to open."""
    infos = [i for i in z.infolist() if not i.is_dir()]
    if len(infos) > IMPORT_MAX_FILES:
        raise ImportProblem(f"That zip holds {len(infos)} files, more than a launcher backup ever does, so it wasn't "
                            "opened.")
    if any(i.flag_bits & 1 for i in infos):
        raise ImportProblem("That zip is password-protected. Use the zip as Download a backup made it.")
    if sum(i.file_size for i in infos) > IMPORT_MAX_BYTES or any(i.file_size > IMPORT_MAX_FILE for i in infos):
        raise ImportProblem("That zip unpacks to more than a launcher backup ever holds, so it wasn't opened.")
    names = {}
    for i in infos:
        segs = _safe_parts(i.filename)
        if segs is None:
            raise ImportProblem(f"That zip has a file named \"{i.filename[:80]}\" that could land outside its "
                                "folder, so it wasn't opened.")
        names[i.filename] = segs
    # unzipped and zipped again (Windows' Send to > Compressed folder): everything sits in one folder of its own
    tops = {s[0] for s in names.values()}
    strip = len(tops) == 1 and all(len(s) > 1 for s in names.values()) \
        and next(iter(tops)) not in ("data", "saves", "states")
    plan, skipped = {}, 0
    for member, segs in names.items():
        d = _dest(segs[1:] if strip else segs)
        if d is None:
            skipped += 0 if segs[-1] == "README.txt" else 1
        else:
            plan[member] = d
    if not plan:
        raise ImportProblem("That zip isn't an Ironmon Launcher backup: there's no attempt log, setting or save in "
                            "it. Use a zip made with Download a backup, or a nightly snapshot from the backup folder.")
    return plan, skipped


def _log_member(plan):
    return next((m for m, (part, dest) in plan.items() if dest == os.path.join(core.DATA, "attempts.json")), None)


def _read_log(z, member):
    try:
        db = json.loads(z.read(member).decode("utf-8-sig"))
    except (ValueError, OSError, zipfile.BadZipFile, RuntimeError, zlib.error):
        db = None
    if not good_log(db):
        raise ImportProblem("The attempt log in that zip can't be read (it's damaged or isn't one), so nothing was "
                            "restored. A nightly snapshot from the backup folder may have a good copy.")
    return db


def _zip_time(z, plan):
    """When the backup was made: its README's line, else its newest file's time (epoch seconds) or None."""
    try:
        m = re.search(rb"made (\d{4}-\d\d-\d\d \d\d:\d\d)", z.read(next(n for n in z.namelist()
                                                                         if n.rsplit("/", 1)[-1] == "README.txt")))
        if m:
            return int(time.mktime(time.strptime(m.group(1).decode(), "%Y-%m-%d %H:%M")))
    except (StopIteration, KeyError, OSError, ValueError, zipfile.BadZipFile, RuntimeError):
        pass
    try:
        return int(max(time.mktime(z.getinfo(m).date_time + (0, 0, -1)) for m in plan))
    except (ValueError, OverflowError):
        return None


def _games(db):
    """[{name, attempts}] for each game and mode in a log, most played first (archived attempts left out)."""
    from . import catalog
    seen = {}
    for a in db["attempts"].values():
        if not isinstance(a, dict) or a.get("archived"):
            continue
        g = (catalog.GAME.get(a.get("game")) or {}).get("name") or str(a.get("game") or "Unknown")
        rs = (catalog.RULESET_INFO.get(a.get("ruleset")) or (str(a.get("ruleset") or ""),))[0]
        key = f"{g} {rs}".strip()
        seen[key] = seen.get(key, 0) + 1
    return [{"name": k, "attempts": v} for k, v in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))]


def preview(path, name=None):
    """What a backup zip holds and what restoring it would change, without changing anything. Raises ImportProblem."""
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError, ValueError):
        raise ImportProblem("That file isn't a zip, or it's damaged.")
    with z:
        plan, skipped = _plan(z)
        try:
            bad = z.testzip()
        except (zipfile.BadZipFile, OSError, RuntimeError, ValueError, NotImplementedError, EOFError, zlib.error):
            bad = "?"
        if bad:
            raise ImportProblem("That zip is damaged (a file in it doesn't unpack), so nothing was restored. Download "
                                "or copy it again.")
        parts = {}
        for member, (part, dest) in plan.items():
            p = parts.setdefault(part, {"files": 0, "replaces": 0})
            p["files"] += 1
            p["replaces"] += os.path.isfile(dest)
        log_m = _log_member(plan)
        if log_m:
            db = _read_log(z, log_m)
            ts = [a.get("lastSeen") or a.get("started") for a in db["attempts"].values()
                  if isinstance(a, dict) and not a.get("archived")]
            ts = [t for t in ts if isinstance(t, (int, float))]
            parts["log"].update(attempts=count(db), games=_games(db)[:8], newest=int(max(ts)) if ts else None,
                                events=sum(1 for m in plan if "/events/" in "/" + m))
        elif "log" in parts:   # events without a log: not worth restoring on their own
            del parts["log"]
        if "settings" in parts:
            got = []
            for member, (part, dest) in plan.items():
                if part == "settings":
                    key = "settings" if os.path.commonpath([os.path.abspath(dest), os.path.abspath(core.SETTINGS_DIR)]) \
                        == os.path.abspath(core.SETTINGS_DIR) else os.path.basename(dest)
                    if SETTING_NAMES.get(key, key) not in got:
                        got.append(SETTING_NAMES.get(key, key))
            parts["settings"]["names"] = got
        if "saves" in parts:
            sv = [d for m, (p, d) in plan.items() if p == "saves"]
            parts["saves"]["saves"] = sum(1 for d in sv if d.endswith(".SaveRAM"))
            parts["saves"]["states"] = sum(1 for d in sv if d.endswith(".State"))
            parts["saves"]["systems"] = sorted({os.path.basename(os.path.dirname(os.path.dirname(d))) for d in sv})
        if not parts:
            raise ImportProblem("That zip isn't an Ironmon Launcher backup: there's no attempt log, setting or save "
                                "in it.")
        made = _zip_time(z, plan)
    from . import attempts
    return {"name": name or os.path.basename(path), "size": os.path.getsize(path), "made": made, "parts": parts,
            "skipped": skipped, "current": count(attempts.load())}


def inspect_upload(data, name=None):
    """Keeps an uploaded backup zip as data/import/pending.zip (replacing an earlier one) and returns its preview()
    with a token for import_pending. A zip that can't be restored isn't kept. Raises ImportProblem."""
    if not data or len(data) > UPLOAD_MAX:
        raise ImportProblem("That file is empty." if not data else
                            f"That file is over {UPLOAD_MAX >> 20} MB, more than a launcher backup ever is.")
    if not data.startswith(b"PK"):
        raise ImportProblem("That file isn't a zip. Pick the .zip that Download a backup made.")
    os.makedirs(IMPORT_DIR, exist_ok=True)
    name = os.path.basename(str(name or "backup.zip").replace("\\", "/"))[:120] or "backup.zip"
    token = hashlib.sha256(data).hexdigest()[:20]
    with open(PENDING + ".tmp", "wb") as f:
        f.write(data)
    os.replace(PENDING + ".tmp", PENDING)
    try:
        info = preview(PENDING, name)
    except ImportProblem:
        discard_pending()
        raise
    with open(os.path.join(IMPORT_DIR, "pending.json"), "w", encoding="utf-8") as f:
        json.dump({"token": token, "name": name, "at": int(time.time())}, f)
    info["token"] = token
    return info


def discard_pending():
    for p in (PENDING, os.path.join(IMPORT_DIR, "pending.json")):
        try:
            os.remove(p)
        except OSError:
            pass


def _pending(token):
    try:
        with open(os.path.join(IMPORT_DIR, "pending.json"), encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        meta = None
    if not isinstance(meta, dict) or not os.path.isfile(PENDING) or not isinstance(token, str) \
            or meta.get("token") != token:
        raise ImportProblem("That backup zip isn't waiting to be restored any more. Pick it again.")
    with open(PENDING, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest()[:20] != token:
            raise ImportProblem("That backup zip changed since it was checked. Pick it again.")
    return meta


def _rebased_log(db, made, label, kept, events):
    """The imported log made ready for this PC: its event offsets point at this PC's event files (the backup's own
    when they come with it, so attempts aren't read twice; else past this PC's, which belong to the log it replaces),
    and the Log tab says what happened."""
    old = db.get("offsets") if isinstance(db.get("offsets"), dict) else {}
    by_name = {os.path.basename(str(k).replace("\\", "/")): v for k, v in old.items() if isinstance(v, int)}
    offsets = {}
    for cur in (core.TRACKER_EVENTS, core.GB_EVENTS):
        base = os.path.basename(cur)
        if base in events:
            offsets[cur] = by_name.get(base, 0)
        elif os.path.isfile(cur):
            offsets[cur] = os.path.getsize(cur)
    db["offsets"] = offsets
    db.pop("recovered", None)
    db["recovered"] = {"at": int(time.time()), "from": label, "backupTime": made, "manual": True, "imported": label,
                       "kept": kept}
    return db


def _new_safety():
    stem = time.strftime("before-import-%Y%m%d-%H%M%S")
    path, n = os.path.join(core.DATA, stem + ".zip"), 2
    while os.path.exists(path):   # two in one second: never write over one
        path = os.path.join(core.DATA, f"{stem}-{n}.zip")
        n += 1
    return path


def _name_for(dest):
    """The name a file on this PC has in a backup zip: data/..., saves/<system>/SaveRAM/... or states/<system>/State/..."""
    rel = os.path.relpath(dest, core.BIZHAWK).replace(os.sep, "/")
    if not rel.startswith("../"):
        return ("saves/" if rel.split("/")[1:2] == ["SaveRAM"] else "states/") + rel
    return "data/" + os.path.relpath(dest, core.DATA).replace(os.sep, "/")


def _apply(z, writes, removes, why, label, made=None):
    """Writes each (member of z, dest) and takes away each (name, dest) in `removes`, keeping every file it changes in
    a new safety zip first (under the names a backup zip gives them, so the safety zip is a backup zip too). If a
    write fails, what was done is put back and nothing changes. {kept, written, replaced, added, removed}."""
    from . import attempts
    safety = _new_safety()
    added, replaced = [], 0
    os.makedirs(core.DATA, exist_ok=True)
    write_dests = {d for m, d in writes}
    with zipfile.ZipFile(safety + ".tmp", "w", zipfile.ZIP_DEFLATED) as out:
        for dest in [d for m, d in writes] + [d for n, d in removes]:
            if os.path.isfile(dest):
                out.write(dest, _name_for(dest))
                replaced += 1
            elif dest in write_dests:
                added.append(_name_for(dest))
        out.writestr(SAFETY_INFO, json.dumps({"at": int(time.time()), "why": why, "from": label,
                                              "added": added, "files": len(writes) + len(removes)}))
    os.replace(safety + ".tmp", safety)
    kept = os.path.basename(safety)
    events = {os.path.basename(d) for m, d in writes if os.path.dirname(d) == core.EVENTS_DIR}
    done, removed, dest = [], 0, None
    try:
        for member, dest in writes:
            data = z.read(member)
            if dest == attempts.LOG_FILE:
                db = json.loads(data.decode("utf-8-sig"))
                if why == "import":
                    db = _rebased_log(db, made, label, kept, events)
                else:
                    db.pop("recovered", None)
                    db["recovered"] = {"at": int(time.time()), "from": label, "backupTime": made, "manual": True,
                                       "undone": True, "kept": kept}
                data = json.dumps(db, indent=1).encode("utf-8")
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest + ".import-tmp", "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(dest + ".import-tmp", dest)
            done.append(dest)
        for name, dest in removes:
            if os.path.isfile(dest):
                os.remove(dest)
                done.append(dest)
                removed += 1
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, zlib.error) as e:
        try:
            os.remove(dest + ".import-tmp")
        except (OSError, TypeError):
            pass
        _undo_partial(safety, done, added)
        bad = os.path.basename(dest) if dest else "a file"
        raise ImportProblem(f"Couldn't write {bad} ({getattr(e, 'strerror', None) or e}). Nothing was changed: what "
                            "had been written was put back.")
    for old in sorted(glob.glob(os.path.join(core.DATA, SAFETY_GLOB)))[:-KEEP_SAFETY]:
        if old != safety:
            try:
                os.remove(old)
            except OSError:   # the one being undone is still open (Windows): the next restore trims it
                pass
    return {"kept": kept, "written": len(writes), "replaced": replaced, "added": len(added), "removed": removed}


def _undo_partial(safety, done, added):
    try:
        with zipfile.ZipFile(safety) as s:
            have = set(s.namelist())
            for dest in done:
                name = _name_for(dest)
                if name in have:
                    with open(dest + ".import-tmp", "wb") as f:
                        f.write(s.read(name))
                    os.replace(dest + ".import-tmp", dest)
                elif name in added and os.path.isfile(dest):
                    os.remove(dest)
        os.remove(safety)
    except (OSError, zipfile.BadZipFile):
        core.note_error("backup._undo_partial")


def import_pending(token, parts=PARTS):
    """Restores the picked parts ("log": the attempt log and its events, "settings", "saves": in-game saves and
    savestates) of the backup zip inspect_upload checked. Raises ImportProblem (nothing changed) for a token that
    doesn't match, no part picked, BizHawk open, or a write that fails.
    {attempts, before, kept, written, replaced, added, parts}."""
    from . import attempts
    meta = _pending(token)
    parts = [p for p in PARTS if p in (parts or ())]
    if not parts:
        raise ImportProblem("Pick what to restore: the attempt log, the settings or the saves.")
    if core.bizhawk_running():
        raise ImportProblem("Close BizHawk first: while a game is open it keeps writing its save and the tracker's "
                            "events, and would write over what's restored.")
    with zipfile.ZipFile(PENDING) as z:
        plan, _ = _plan(z)
        log_m = _log_member(plan)
        if "log" in parts and log_m:
            _read_log(z, log_m)
        made = _zip_time(z, plan)
        writes = [(m, d) for m, (p, d) in sorted(plan.items()) if p in parts and (p != "log" or log_m)]
        if not writes:
            raise ImportProblem("That zip has nothing of what you picked.")
        with attempts._lock:
            before = attempts.load()
            res = _apply(z, writes, [], "import", meta.get("name") or "a backup zip", made)
    discard_pending()
    core._log(f"Restored {res['written']} files ({', '.join(parts)}) from the backup zip {meta.get('name')}; the files "
              f"it changed are kept in {res['kept']}.")
    now = attempts.load()
    return dict(res, attempts=count(now), before=count(before), parts=parts)


def _safety_info(path):
    """(info from the safety zip, attempt count or None when it doesn't touch the log), cached like the counts."""
    try:
        st = os.stat(path)
    except OSError:
        return None, None
    key = ("safety", path, st.st_size, st.st_mtime_ns)
    if key not in _COUNTS:
        try:
            with zipfile.ZipFile(path) as z:
                info = json.loads(z.read(SAFETY_INFO).decode("utf-8"))
                names = set(z.namelist())
                n = None
                if "data/attempts.json" in names:
                    db = json.loads(z.read("data/attempts.json").decode("utf-8-sig"))
                    n = count(db) if good_log(db) else None
                elif "data/attempts.json" in (info.get("added") or []):
                    n = 0   # there was no log before: undoing leaves none
            _COUNTS[key] = (info if isinstance(info, dict) else None, n)
        except (OSError, KeyError, ValueError, zipfile.BadZipFile, RuntimeError):
            _COUNTS[key] = (None, None)
    return _COUNTS[key]


def undo_import(path):
    """Puts back every file a restore (or an earlier undo) changed, from its safety zip: the files it wrote over come
    back, the ones it added are taken away. What this changes is kept in a new safety zip first, so it can be redone."""
    from . import attempts
    if core.bizhawk_running():
        raise ValueError("Close BizHawk first: while a game is open it keeps writing its save and the tracker's events.")
    info, _ = _safety_info(path)
    if info is None:
        raise ValueError("That backup can't be read.")
    with zipfile.ZipFile(path) as z:
        writes, removes = [], []
        for name in z.namelist():
            if name == SAFETY_INFO or name.endswith("/"):
                continue
            segs = _safe_parts(name)
            d = _dest(segs) if segs else None
            if d:
                writes.append((name, d[1]))
        for name in info.get("added") or []:
            segs = _safe_parts(str(name))
            d = _dest(segs) if segs else None
            if d:
                removes.append((name, d[1]))
        label = f"before restoring {info.get('from')}" if info.get("why") == "import" else "an undo"
        with attempts._lock:
            before = attempts.load()
            try:
                res = _apply(z, writes, removes, "undo", label, info.get("at"))
            except ImportProblem as e:
                raise ValueError(str(e))
    core._log(f"Undid a restore from {os.path.basename(path)}: {res['written']} files put back, {res['removed']} "
              f"taken away; kept in {res['kept']}.")
    return dict(res, attempts=count(attempts.load()), before=count(before) if good_log(before) else 0)
