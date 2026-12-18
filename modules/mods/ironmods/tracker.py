"""Ironmon Tracker side: the extensions folder and the [extensions] section of Settings.ini.

The tracker loads every <Key>.lua at the top of its extensions folder and turns on the ones
whose key is true in Settings.ini [extensions]. The tracker rewrites Settings.ini when BizHawk
exits, so the file is only edited while BizHawk is closed (bizhawk_running()).
"""
import hashlib
import locale
import os
import re
import subprocess
import sys

PROTECTED_KEYS = {"LauncherBridge"}   # the launcher's own extension: never listed as a mod, never touched


class TrackerBusy(Exception):
    """BizHawk is open, so Settings.ini can't be edited safely."""


def bizhawk_running():
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq EmuHawk.exe", "/NH", "/FO", "CSV"],
                             capture_output=True, text=True, errors="replace", timeout=10,
                             encoding=getattr(locale, "getencoding", locale.getpreferredencoding)() or "utf-8",
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "emuhawk.exe" in out.lower()


# ---------------------------------------------------------------- Settings.ini
def ini_read(path):
    """{section: {key: value}} (keys keep their case)."""
    out, sec = {}, None
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            s = line.strip()
            if s.startswith("[") and s.endswith("]"):
                sec = s[1:-1]
                out.setdefault(sec, {})
            elif sec is not None and "=" in s and not s.startswith(";"):
                k, v = s.split("=", 1)
                out[sec][k.strip()] = v.strip()
    return out


def ini_update(path, section, updates):
    """Set (value) or delete (None) keys in one section, keeping everything else byte-for-byte.

    Line endings follow the file (the tracker writes CRLF). Writes atomically.
    """
    raw = b""
    if os.path.exists(path):
        with open(path, "rb") as fh:
            raw = fh.read()
    nl = "\r\n" if b"\r\n" in raw or not raw else "\n"
    lines = raw.decode("utf-8", errors="replace").splitlines()
    pending = dict(updates)
    out, cur, sec_end = [], None, None
    for line in lines:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            if cur == section:
                sec_end = len(out)
            cur = s[1:-1]
            out.append(line)
            continue
        if cur == section and "=" in s and not s.startswith(";"):
            k = s.split("=", 1)[0].strip()
            if k in pending:
                v = pending.pop(k)
                if v is not None:
                    out.append(f"{k}={v}")
                continue
        out.append(line)
    if cur == section:
        sec_end = len(out)
    add = [f"{k}={v}" for k, v in pending.items() if v is not None]
    if add:
        if sec_end is None:
            while out and not out[-1].strip():
                out.pop()
            out += ([""] if out else []) + [f"[{section}]"] + add
        else:
            at = sec_end
            while at > 0 and not out[at - 1].strip():
                at -= 1
            out[at:at] = add
    tmp = path + ".mods.tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(nl.join(out) + nl)
    os.replace(tmp, path)


def extension_states(ini_path):
    """{key: True/False} from [extensions], without the launcher's own bridge."""
    sec = ini_read(ini_path).get("extensions", {})
    return {k: v.lower() == "true" for k, v in sec.items() if k not in PROTECTED_KEYS}


def custom_code_enabled(ini_path):
    v = ini_read(ini_path).get("config", {}).get("Enable_custom_extensions")
    return v is None or v.lower() == "true"


# ---------------------------------------------------------------- extension files
_META = {f: re.compile(rf'\b{f}\s*=\s*"([^"\n]*)"') for f in ("name", "author", "version", "description", "github", "url")}


def lua_meta(path):
    """name/author/version/description an extension declares (best effort, from its source)."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            src = fh.read(200_000)
    except OSError:
        return {}
    out = {}
    for field, rx in _META.items():
        m = rx.search(src)
        if m:
            out[field] = m.group(1)
    if not re.search(r"^\s*return\b", src, re.M):
        out["warning"] = "Doesn't look like a tracker extension (it returns nothing)."
    return out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def package_files(src_dir):
    """Relative paths of every file in an extension package folder."""
    out = []
    for root, _, names in os.walk(src_dir):
        for n in names:
            out.append(os.path.relpath(os.path.join(root, n), src_dir).replace(os.sep, "/"))
    return sorted(out)


def package_keys(src_dir):
    """Extension keys a package provides: the .lua files at its top level."""
    return sorted(os.path.splitext(n)[0] for n in os.listdir(src_dir)
                  if n.lower().endswith(".lua") and os.path.isfile(os.path.join(src_dir, n)))


def install(src_dir, ext_dir, owned=None, force=False):
    """Copy a package into the tracker's extensions folder.

    owned: {relpath: sha256} this module installed earlier (may be overwritten).
    A file already there that we don't own is only replaced if identical or force=True.
    Returns {relpath: sha256} of the installed files. Raises FileExistsError listing clashes.
    """
    import shutil
    owned = owned or {}
    files = package_files(src_dir)
    clashes = []
    for rel in files:
        dst = os.path.join(ext_dir, *rel.split("/"))
        if os.path.exists(dst) and rel not in owned and not force:
            if sha256(dst) != sha256(os.path.join(src_dir, *rel.split("/"))):
                clashes.append(rel)
    if clashes:
        raise FileExistsError("These files are already in the tracker's extensions folder and differ: "
                              + ", ".join(clashes) + ". Remove them there first, or reinstall with force.")
    out = {}
    for rel in files:
        src = os.path.join(src_dir, *rel.split("/"))
        dst = os.path.join(ext_dir, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".mods.tmp"
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
        out[rel] = sha256(dst)
    return out


def uninstall(ext_dir, owned):
    """Delete files we installed, unless the user changed them since. Returns (removed, kept)."""
    removed, kept = [], []
    dirs = set()
    for rel, digest in owned.items():
        dst = os.path.join(ext_dir, *rel.split("/"))
        if not os.path.exists(dst):
            continue
        if sha256(dst) == digest:
            os.remove(dst)
            removed.append(rel)
            d = os.path.dirname(dst)
            while os.path.normcase(d) != os.path.normcase(ext_dir) and d.startswith(ext_dir):
                dirs.add(d)
                d = os.path.dirname(d)
        else:
            kept.append(rel)
    for d in sorted(dirs, key=len, reverse=True):
        try:
            os.rmdir(d)   # only if empty
        except OSError:
            pass
    return removed, kept
