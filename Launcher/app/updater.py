"""Auto-update from GitHub releases (the owner, 2026-12-04, idea #9). The release format is in release/README.md.

Only an installed copy updates: BUILD_INFO.json at the install root says which version it is. A copy run from the
git folder has none and never updates itself (it updates with git).

The repo is public (2026-12-05), so releases are read anonymously from GitHub's API (60 calls an hour per IP; the
launcher checks every CHECK_EVERY) and assets come from their browser_download_url. The gh CLI is only a fallback for
when the anonymous call fails or is rate-limited. No token is ever asked for, read or kept.

Applying an update replaces only the app's own code (APP_PATHS) from the slim zip, after checking its size and
SHA-256, and keeps every replaced file in Launcher/data/backup/update-<old version>/ so it can be rolled back. ROMs,
saves, the attempt log (Launcher/data), mods, BizHawk's config and the bundled runtimes are never touched.

Safe updates (2026-12-15): the download reports how far it is; installing is all or nothing (if Windows won't let one
file be replaced, every file already replaced is put back); and the new version is on trial until its page loads.
If it doesn't start, bootguard puts the old version back by itself and that version isn't offered again.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile

from . import bootguard, core
from .bootguard import APP_DIRS, APP_FILES, NEVER, allowed  # noqa: F401  (what an update may replace)

ROOT = core.ROOT
INFO = os.path.join(ROOT, "BUILD_INFO.json")
STATE = os.path.join(core.DATA, "update.json")
BACKUPS = os.path.join(core.DATA, "backup")
CHECK_EVERY = 6 * 3600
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
    p = subprocess.run([exe, *args], capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, creationflags=core.NO_WINDOW,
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


UA = "ironmon-launcher-updater"


def http_get(url, timeout=30, dest=None, progress=None):
    """An anonymous HTTPS GET (no token, no cookies): the body, or with dest the file it was saved to.
    progress(done_bytes, total_bytes_or_None) is called as a download to dest goes."""
    import urllib.error
    import urllib.request
    if not url.startswith("https://"):
        raise UpdateError("Refusing a non-HTTPS download.")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"
                                               if "api.github.com" in url else "application/octet-stream"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if dest is None:
                return r.read()
            try:
                total = int(r.headers.get("Content-Length") or 0) or None
            except (TypeError, ValueError):
                total = None
            done = 0
            with open(dest, "wb") as f:
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
            return dest
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            raise UpdateError("GitHub's limit for checks from this network is used up for now.")
        if e.code == 404:
            raise UpdateError("This PC can't see the launcher's releases.")
        raise UpdateError(f"GitHub answered {e.code}.")
    except (urllib.error.URLError, OSError) as e:
        raise UpdateError(f"Couldn't reach GitHub ({getattr(e, 'reason', e)}).")


def _asset_url(info, rel, name):
    """The release asset's anonymous download link, checked to be this repo's own release download."""
    url = next((a.get("browser_download_url") for a in rel.get("assets") or [] if a.get("name") == name), None)
    if not url or not url.startswith(f"https://github.com/{repo(info)}/releases/download/"):
        raise UpdateError(f"The release has no {name}.")
    return url


def _latest_release(info):
    try:
        rel = json.loads(http_get(f"https://api.github.com/repos/{repo(info)}/releases/latest"))
    except ValueError:
        raise UpdateError("GitHub's answer couldn't be read.")
    if not isinstance(rel, dict) or not rel.get("tag_name"):
        raise UpdateError("GitHub's answer has no release in it.")
    return rel


NOTES_MAX = 12   # changes shown before "and N more"


def release_notes(body, limit=NOTES_MAX):
    """What's in a release, from its notes: the "Changes:" list make_release.py writes (one commit subject a line),
    as plain text without the PR numbers. {"items": [...], "more": n}, or None when the notes have no such list."""
    items, on = [], False
    for line in str(body or "").replace("\r", "").split("\n")[:400]:
        t = line.strip()
        if not on:
            on = t.lower() in ("changes:", "changes")
            continue
        if t.startswith(("- ", "* ")):
            text = re.sub(r"\s*\(#\d+\)$", "", t[2:]).replace("**", "").replace("`", "").strip()
            if text:
                items.append(text[:240])
        elif t:
            break   # the list ended (the notes go on about the zips)
    if not items:
        return None
    return {"items": items[:limit], "more": max(0, len(items) - limit)}


def release_page(info, rel):
    """The release's page on GitHub, only if it's this repo's own."""
    url = rel.get("html_url") if isinstance(rel, dict) else None
    ok = isinstance(url, str) and url.startswith(f"https://github.com/{repo(info)}/releases/") and len(url) < 300
    return url if ok and not any(c in url for c in ' "<>\'') else None


def fetch_manifest(info):
    """release.json of the latest release: anonymously first, through gh only if that fails."""
    try:
        rel = _latest_release(info)
        try:
            m = json.loads(http_get(_asset_url(info, rel, "release.json")))
        except ValueError:
            raise UpdateError("The release's manifest couldn't be read.")
        if isinstance(m, dict):   # what's in it, for the "Version X is out" note (not part of release.json)
            m["notes"], m["page"] = release_notes(rel.get("body")), release_page(info, rel)
        slim = (m.get("assets") or {}).get("slim") or {}
        if slim.get("name"):
            try:
                slim["url"] = _asset_url(info, rel, slim["name"])
            except UpdateError:
                pass
        return m
    except UpdateError as anon:
        try:
            return _fetch_manifest_gh(info)
        except UpdateError as viagh:
            raise UpdateError(f"{anon} The GitHub CLI fallback didn't work either: {viagh}")


def _fetch_manifest_gh(info):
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
           "rollback": st.get("rollback"), "skipped": st.get("skip"), "autoRolledBack": st.get("autoRolledBack"),
           "trial": bool(st.get("trial"))}
    if info is None:
        out["message"] = "This copy runs from the developer folder, so it updates with git, not by itself."
        out["available"] = False
        return out
    latest = st.get("latest") or {}
    # a version that didn't start on this PC (bootguard went back from it) isn't offered again; a newer one is
    out["available"] = bool(latest.get("version") and vtuple(latest["version"]) > vtuple(info["version"])
                            and latest["version"] != st.get("skip"))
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
                          "built": m.get("built"), "slim": (m.get("assets") or {}).get("slim"),
                          "notes": m.get("notes"), "page": m.get("page")},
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


def _replace(src, dst, tries=5):
    """os.replace, retried for a moment: on Windows antivirus or the search indexer can hold a fresh file briefly."""
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.3)


def _mb(n):
    return f"{n / 1e6:.1f}"


def download_progress(progress, version):
    """A progress(done, total) for http_get that tells the job how far the download is (at most every 1%)."""
    last = [-1]

    def cb(done, total):
        pct = int(done * 100 / total) if total else None
        if pct is not None and pct == last[0]:
            return
        last[0] = pct
        if total:
            progress(f"Downloading {version}: {pct}% ({_mb(done)} of {_mb(total)} MB)", pct)
        else:
            progress(f"Downloading {version}: {_mb(done)} MB", None)
    return cb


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
    try:
        shutil.rmtree(backup, ignore_errors=True)   # a kept copy from an earlier try at this same update
        os.makedirs(backup, exist_ok=True)
        try:   # keep a copy of everything first: a full disk here changes nothing
            for _, rel in todo:
                target = os.path.join(root, *rel.split("/"))
                if os.path.exists(target):
                    keep = os.path.join(backup, *rel.split("/"))
                    os.makedirs(os.path.dirname(keep), exist_ok=True)
                    shutil.copy2(target, keep)
            with open(os.path.join(backup, "files.json"), "w", encoding="utf-8") as f:
                json.dump([rel for _, rel in todo], f)
        except OSError as e:
            raise UpdateError(f"Couldn't keep a copy of the current version ({e.strerror or e}), so nothing was "
                              "changed. Check there's free space on the drive, then try again.")
        done = []
        try:
            for _, rel in todo:
                target = os.path.join(root, *rel.split("/"))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                _replace(os.path.join(stage, *rel.split("/")), target)
                done.append(rel)
        except OSError as e:
            undo_partial(done, backup, root)   # all or nothing: never leave half of one version and half of another
            raise UpdateError(f"Windows wouldn't let the update replace {rel.split('/')[-1]} ({e.strerror or e}), so "
                              "the launcher put every file back as it was. Close other programs that might have it "
                              "open (an editor, a backup or antivirus scan), then try again.")
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return {"files": len(todo), "backup": backup}


def undo_partial(done, backup, root):
    """Puts back the files of an install that stopped part way (best effort, each file on its own)."""
    for rel in done:
        kept = os.path.join(backup, *rel.split("/"))
        target = os.path.join(root, *rel.split("/"))
        try:
            if os.path.exists(kept):
                bootguard._copy(kept, target)
            elif os.path.exists(target):
                os.remove(target)
        except OSError:
            core.note_error("updater.undo_partial")


def apply(progress=lambda msg, pct=None: None):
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
            progress(f"Downloading {latest['version']}", 0 if slim.get("size") else None)
            try:   # anonymously; gh only if that fails
                if not slim.get("url"):
                    raise UpdateError("no download link")
                http_get(slim["url"], timeout=600, dest=os.path.join(tmp, slim["name"]),
                         progress=download_progress(progress, latest["version"]))
            except UpdateError as anon:
                try:
                    gh("release", "download", latest["tag"], "--repo", repo(info), "--pattern", slim["name"], "--dir",
                       tmp, "--clobber", timeout=600)
                except UpdateError as viagh:
                    raise UpdateError(f"Couldn't download the update: {anon} (GitHub CLI: {viagh})")
            progress("Checking and installing it", 100)
            res = install_zip(os.path.join(tmp, slim["name"]), slim.get("sha256"), slim.get("size"),
                              old_version=info["version"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        s = _state()
        s.update(applied={"from": info["version"], "to": latest["version"], "t": int(time.time())},
                 rollback={"from": latest["version"], "to": info["version"], "backup": res["backup"]},
                 # on trial until its page loads: if it doesn't start, bootguard goes back by itself
                 trial={"version": latest["version"], "from": info["version"], "backup": res["backup"],
                        "starts": 0, "t": int(time.time())},
                 autoRolledBack=None)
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
                json.load(f)
        except (OSError, ValueError):
            raise UpdateError("The kept copy is incomplete, so nothing was changed.")
        try:
            bootguard.restore(backup, root)
        except (OSError, ValueError) as e:
            raise UpdateError(f"Couldn't put every file back ({e}). Close other programs and try again.")
        s["rollback"] = None
        s["trial"] = None
        s["applied"] = {"from": rb["from"], "to": rb["to"], "t": int(time.time()), "rolledBack": True}
        _save_state(s)
        return {"version": rb["to"]}


def dismiss():
    """Hides the "went back by itself" note."""
    with _lock:
        s = _state()
        s["autoRolledBack"] = None
        _save_state(s)
        return status()
