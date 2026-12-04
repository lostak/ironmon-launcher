"""Auto-update from GitHub releases (the owner, 2026-12-04, idea #9). The release format is in release/README.md.

Only an installed copy updates: BUILD_INFO.json at the install root says which version it is. A copy run from the
git folder has none and never updates itself (it updates with git).

The repo is private, so it's reached through the gh CLI, signed in as its owner. No token is asked for, read or kept:
without gh, or signed out, updates are simply unavailable.

Applying an update replaces only the app's own code (APP_PATHS) from the slim zip, after checking its size and
SHA-256, and keeps every replaced file in Launcher/data/backup/update-<old version>/ so it can be rolled back. ROMs,
saves, the attempt log (Launcher/data), mods, BizHawk's config and the bundled runtimes are never touched.
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile

from . import core

ROOT = core.ROOT
INFO = os.path.join(ROOT, "BUILD_INFO.json")
STATE = os.path.join(core.DATA, "update.json")
BACKUPS = os.path.join(core.DATA, "backup")
CHECK_EVERY = 6 * 3600
# what an update may replace (release/README.md "Applying an update"); Launcher/data is never among them
APP_DIRS = ("Launcher", "modules", "docs", "setup")
APP_FILES = ("LICENSE", "THIRD_PARTY_NOTICES.md", "README.txt", "BUILD_INFO.json")
NEVER = ("Launcher/data/",)
_lock = threading.Lock()


class UpdateError(Exception):
    pass


def vtuple(v):
    try:
        return tuple(int(x) for x in str(v).lstrip("v").split("."))
    except ValueError:
        return ()


def build_info():
    try:
        with open(INFO, encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and d.get("version") else None
    except (OSError, ValueError):
        return None


def _state():
    try:
        with open(STATE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(d):
    os.makedirs(core.DATA, exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, STATE)


def gh_path():
    return shutil.which("gh") or next((p for p in (r"C:\Program Files\GitHub CLI\gh.exe",
                                                    os.path.expandvars(r"%LOCALAPPDATA%\Programs\GitHub CLI\gh.exe"))
                                       if os.path.exists(p)), None)


def gh(*args, timeout=120):
    exe = gh_path()
    if not exe:
        raise UpdateError("Updates need the GitHub CLI (gh), which isn't installed on this PC.")
    p = subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout, creationflags=core.NO_WINDOW,
                       env=dict(os.environ, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1"))
    if p.returncode != 0:
        err = (p.stderr or p.stdout or "").strip().splitlines()
        msg = err[-1] if err else "gh failed"
        if "auth login" in msg or "not logged" in msg.lower() or "authentication" in msg.lower():
            raise UpdateError("Updates are unavailable: the GitHub CLI isn't signed in on this PC.")
        if "release not found" in msg.lower() or "could not resolve" in msg.lower() or "404" in msg:
            raise UpdateError("Updates are unavailable: this PC can't see the launcher's releases.")
        raise UpdateError(f"Couldn't reach GitHub: {msg}")
    return p.stdout


def repo(info=None):
    return (info or build_info() or {}).get("repo") or "lostak/ironmon-launcher"


def fetch_manifest(info):
    tmp = tempfile.mkdtemp(prefix="ironmon-update-")
    try:
        tag = json.loads(gh("release", "view", "--repo", repo(info), "--json", "tagName"))["tagName"]
        gh("release", "download", tag, "--repo", repo(info), "--pattern", "release.json", "--dir", tmp, "--clobber")
        with open(os.path.join(tmp, "release.json"), encoding="utf-8") as f:
            return json.load(f)
    except (ValueError, KeyError, OSError) as e:
        raise UpdateError(f"The release's manifest couldn't be read: {e}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def status():
    info = build_info()
    st = _state()
    out = {"installed": (info or {}).get("version"), "dev": info is None, "latest": st.get("latest"),
           "checked": st.get("checked"), "error": st.get("error"), "applied": st.get("applied"),
           "rollback": st.get("rollback")}
    if info is None:
        out["message"] = "This copy runs from the developer folder, so it updates with git, not by itself."
        out["available"] = False
        return out
    latest = st.get("latest") or {}
    out["available"] = bool(latest.get("version") and vtuple(latest["version"]) > vtuple(info["version"]))
    out["needsFull"] = bool(out["available"] and latest.get("components") and info.get("components")
                            and latest["components"] != info["components"])
    return out


def check(force=False):
    """Looks for a newer release (at most every CHECK_EVERY unless forced). Never raises."""
    info = build_info()
    if info is None:
        return status()
    st = _state()
    if not force and time.time() - (st.get("checked") or 0) < CHECK_EVERY:
        return status()
    try:
        m = fetch_manifest(info)
        st.update(latest={"version": m.get("version"), "tag": m.get("tag"), "components": m.get("components"),
                          "built": m.get("built"), "slim": (m.get("assets") or {}).get("slim")},
                  error=None)
    except UpdateError as e:
        st["error"] = str(e)
    except Exception as e:  # a timeout or anything odd: try again next time
        st["error"] = f"Couldn't check for updates: {e}"
    st["checked"] = int(time.time())
    _save_state(st)
    return status()


def start_checks():
    def loop():
        time.sleep(30)   # let the launcher settle first
        while True:
            check()
            time.sleep(CHECK_EVERY)
    threading.Thread(target=loop, daemon=True, name="update-check").start()


def allowed(rel):
    """Is this path (inside the release's Ironmon/ folder) something an update may replace?"""
    rel = rel.replace("\\", "/")
    if any(rel.startswith(n) for n in NEVER) or rel.startswith("/") or ".." in rel.split("/"):
        return False
    top = rel.split("/", 1)[0]
    if top in APP_DIRS and "/" in rel:
        return True
    return rel in APP_FILES or ("/" not in rel and rel.lower().endswith(".bat"))


def install_zip(zip_path, sha256=None, size=None, root=ROOT, old_version="unknown"):
    """Checks and installs a slim zip into root. Returns {"files": n, "backup": folder}."""
    if size is not None and os.path.getsize(zip_path) != size:
        raise UpdateError("The download is the wrong size. Try again.")
    if sha256:
        h = hashlib.sha256()
        with open(zip_path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest().lower() != sha256.lower():
            raise UpdateError("The download didn't match its checksum, so nothing was changed. Try again.")
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        if not names or any(not n.startswith("Ironmon/") or ".." in n.replace("\\", "/").split("/") for n in names):
            raise UpdateError("The update zip isn't laid out like a release (one Ironmon folder).")
        todo = [(n, n[len("Ironmon/"):]) for n in names if allowed(n[len("Ironmon/"):])]
        if not any(rel == "BUILD_INFO.json" for _, rel in todo):
            raise UpdateError("The update zip has no BUILD_INFO.json.")
        backup = os.path.join(root, "Launcher", "data", "backup", f"update-{old_version}")
        stage = os.path.join(root, ".update-stage")
        shutil.rmtree(stage, ignore_errors=True)
        for n, rel in todo:   # extract everything first: a bad zip changes nothing
            dest = os.path.join(stage, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(n) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
    replaced = []
    os.makedirs(backup, exist_ok=True)
    try:
        for _, rel in todo:
            target = os.path.join(root, *rel.split("/"))
            if os.path.exists(target):
                keep = os.path.join(backup, *rel.split("/"))
                os.makedirs(os.path.dirname(keep), exist_ok=True)
                shutil.copy2(target, keep)
            replaced.append(rel)
        with open(os.path.join(backup, "files.json"), "w", encoding="utf-8") as f:
            json.dump([rel for _, rel in todo], f)
        for _, rel in todo:
            target = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            os.replace(os.path.join(stage, *rel.split("/")), target)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return {"files": len(todo), "backup": backup}


def apply(progress=lambda m: None):
    with _lock:
        info = build_info()
        if info is None:
            raise UpdateError("This copy runs from the developer folder: update it with git.")
        if core.bizhawk_running():
            raise UpdateError("Close the game first, then update.")
        st = status()
        if not st["available"]:
            raise UpdateError("You already have the newest version.")
        if st["needsFull"]:
            raise UpdateError("This update changes BizHawk, the tracker or another bundled program, which the small "
                              "update can't carry. Download the full zip from the release page instead.")
        latest = _state()["latest"]
        slim = latest.get("slim") or {}
        if not slim.get("name"):
            raise UpdateError("The release has no update zip.")
        tmp = tempfile.mkdtemp(prefix="ironmon-update-")
        try:
            progress(f"Downloading {latest['version']}")
            gh("release", "download", latest["tag"], "--repo", repo(info), "--pattern", slim["name"], "--dir", tmp,
               "--clobber", timeout=600)
            progress("Checking and installing it")
            res = install_zip(os.path.join(tmp, slim["name"]), slim.get("sha256"), slim.get("size"),
                              old_version=info["version"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        s = _state()
        s.update(applied={"from": info["version"], "to": latest["version"], "t": int(time.time())},
                 rollback={"from": latest["version"], "to": info["version"], "backup": res["backup"]})
        _save_state(s)
        return dict(res, version=latest["version"])


def rollback(root=ROOT):
    """Puts back the files the last update replaced (the version before it)."""
    with _lock:
        s = _state()
        rb = s.get("rollback")
        if not rb or not os.path.isdir(rb.get("backup") or ""):
            raise UpdateError("There's no earlier version kept to go back to.")
        backup = rb["backup"]
        try:
            with open(os.path.join(backup, "files.json"), encoding="utf-8") as f:
                files = json.load(f)
        except (OSError, ValueError):
            raise UpdateError("The kept copy is incomplete, so nothing was changed.")
        for rel in files:
            if not allowed(rel):
                continue
            kept = os.path.join(backup, *rel.split("/"))
            target = os.path.join(root, *rel.split("/"))
            if os.path.exists(kept):
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy2(kept, target)
            elif os.path.exists(target):   # new in the update: it goes
                os.remove(target)
        s["rollback"] = None
        s["applied"] = {"from": rb["from"], "to": rb["to"], "t": int(time.time()), "rolledBack": True}
        _save_state(s)
        return {"version": rb["to"]}
