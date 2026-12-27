"""Goes back to the previous version by itself when an update doesn't start (2026-12-15).

After an update is installed, update.json holds a "trial": the new version, the one before it and the folder where
the replaced files are kept. The new version is on trial until its page has loaded once (/api/ping confirms it).
If the new code can't even be imported, or the launcher is started MAX_STARTS times without the page ever loading,
the kept files are put back, the bad version is skipped from then on, and the launcher starts again on the old one.

This module must keep working when the rest of the app is broken, so it uses the standard library only and imports
nothing from the app. ironmon_launcher.pyw imports it before anything else.
"""
import json
import os
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
LAUNCHER = os.path.dirname(APP_DIR)
ROOT = os.path.dirname(LAUNCHER)
STATE = os.path.join(LAUNCHER, "data", "update.json")
INFO = os.path.join(ROOT, "BUILD_INFO.json")
MAX_STARTS = 2   # the third start without the page loading goes back

# what an update may replace (release/README.md "Applying an update"); Launcher/data is never among them
APP_DIRS = ("Launcher", "modules", "docs", "setup")
APP_FILES = ("LICENSE", "THIRD_PARTY_NOTICES.md", "README.txt", "BUILD_INFO.json")
NEVER = ("Launcher/data/",)

_started = [None]   # the version on trial that this process started, until its page loads


def allowed(rel):
    """Is this path (inside the release's Ironmon/ folder) something an update may replace?"""
    rel = rel.replace("\\", "/")
    if any(rel.startswith(n) for n in NEVER) or rel.startswith("/") or ".." in rel.split("/"):
        return False
    top = rel.split("/", 1)[0]
    if top in APP_DIRS and "/" in rel:
        return True
    return rel in APP_FILES or ("/" not in rel and rel.lower().endswith(".bat"))


def read_state(path=None):
    try:
        with open(path or STATE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(d, path=None):
    path = path or STATE
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def installed_version(info=None):
    try:
        with open(info or INFO, encoding="utf-8-sig") as f:
            return (json.load(f) or {}).get("version")
    except (OSError, ValueError, AttributeError):
        return None


def restore(backup, root=None):
    """Puts back the files an update replaced, from its backup folder, and removes the ones it added.
    Returns how many files changed. Raises OSError/ValueError when the kept copy can't be read."""
    root = root or ROOT
    with open(os.path.join(backup, "files.json"), encoding="utf-8") as f:
        files = json.load(f)
    if not isinstance(files, list):
        raise ValueError("files.json isn't a list")
    n = 0
    for rel in files:
        if not isinstance(rel, str) or not allowed(rel):
            continue
        kept = os.path.join(backup, *rel.split("/"))
        target = os.path.join(root, *rel.split("/"))
        if os.path.exists(kept):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            _copy(kept, target)
            n += 1
        elif os.path.exists(target):   # new in the update: it goes
            os.remove(target)
            n += 1
    return n


def _copy(src, dst):
    import shutil
    for i in range(5):   # antivirus or the indexer can hold a file for a moment on Windows
        try:
            shutil.copy2(src, dst)
            return
        except PermissionError:
            if i == 4:
                raise
            time.sleep(0.3)


def _revert(st, trial, reason, root=None, state=None):
    try:
        restore(trial["backup"], root)
    except (OSError, ValueError, KeyError, TypeError):
        st["trial"] = None   # nothing kept to go back to: stop trying, but say so
        st["autoRolledBack"] = {"from": trial.get("version"), "to": None, "t": int(time.time()),
                                "reason": str(reason)[-300:], "failed": True}
        write_state(st, state)
        return None
    st["trial"] = None
    st["rollback"] = None
    st["skip"] = trial.get("version")
    st["applied"] = {"from": trial.get("version"), "to": trial.get("from"), "t": int(time.time()),
                     "rolledBack": True, "auto": True}
    st["autoRolledBack"] = {"from": trial.get("version"), "to": trial.get("from"), "t": int(time.time()),
                            "reason": str(reason)[-300:]}
    write_state(st, state)
    return (f"Version {trial.get('version')} of the launcher didn't start on this PC, so it went back to "
            f"{trial.get('from')}. Your ROMs, saves and attempt log weren't touched.")


def _trial(st, info=None):
    t = st.get("trial")
    if not isinstance(t, dict) or not t.get("version"):
        return None
    if installed_version(info) != t["version"]:   # changed since (gone back by hand, reinstalled): no trial
        return None
    return t


def begin(root=None, state=None, info=None):
    """Called at each launcher start (window mode). Counts starts of a version on trial; after MAX_STARTS without
    its page loading, goes back. Returns a message when it went back (start the launcher again), else None."""
    st = read_state(state)
    t = _trial(st, info)
    if t is None:
        if st.get("trial"):
            st["trial"] = None
            write_state(st, state)
        return None
    try:   # a damaged count must never stop the launcher from starting: count again from here
        starts = int(t.get("starts") or 0)
    except (TypeError, ValueError):
        starts = 0
    t["starts"] = starts + 1
    if t["starts"] > MAX_STARTS:
        return _revert(st, t, f"its window didn't load in {MAX_STARTS} starts", root, state)
    write_state(st, state)
    _started[0] = t["version"]
    return None


def failed(error, at_import=False, root=None, state=None, info=None):
    """The launcher couldn't start (an import or start-up error). If it's a version on trial that hasn't loaded its
    page yet, go back. at_import: the app's code (just read from disk) wouldn't even import; otherwise only a process
    that begin() started on the trial version counts, so a crash in the old copy still running never undoes an update
    it hasn't tried. Returns the message to show, or None when there was nothing to go back from."""
    st = read_state(state)
    t = _trial(st, info)
    if t is None or not (at_import or _started[0] == t["version"]):
        return None
    _started[0] = None
    return _revert(st, t, error, root, state)


def confirm(state=None, info=None):
    """The page loaded (first /api/ping): the version this process started is good. Cheap after the first call."""
    if _started[0] is None:
        return False
    st = read_state(state)
    t = _trial(st, info)
    if t is None or t["version"] != _started[0]:
        _started[0] = None
        return False
    st["trial"] = None
    if isinstance(st.get("applied"), dict):
        st["applied"]["confirmed"] = int(time.time())
    write_state(st, state)
    _started[0] = None
    return True
