"""The known-mods catalog (data/catalog.json) and matching a user's file to an entry."""
import json
import os
import re

from ._paths import CATALOG, MODULE

_cache = {}


def load(path=CATALOG):
    st = os.stat(path)
    key = (path, st.st_mtime_ns, st.st_size)
    if key not in _cache:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        _cache.clear()
        _cache[key] = data
    return _cache[key]


def entries(path=CATALOG):
    return load(path)["mods"]


def by_id(path=CATALOG):
    return {m["id"]: m for m in entries(path)}


def categories(path=CATALOG):
    return load(path)["categories"]


def bundle_dir(entry):
    return os.path.join(MODULE, *entry["bundle_dir"].split("/")) if entry.get("bundle_dir") else None


def _name_matches(entry, filename):
    m = entry.get("match")
    if not m:
        return False
    low = filename.lower()
    if any(w not in low for w in m.get("all", [])):
        return False
    if m.get("any") and not any(w in low for w in m["any"]):
        return False
    if any(w in low for w in m.get("none", [])):
        return False
    return True


def match_patch(filename, sha1, size, path=CATALOG):
    """The catalog ROM patch a file is. Returns (entry, file_entry, how) or (None, None, None).

    how = "sha1" (exact official release), "name" (file name and size match a release), or
    "name_only" (the name looks like the mod but the bytes differ: another version or a re-upload).
    """
    patches = [m for m in entries(path) if m["kind"] == "rom_patch"]
    for m in patches:
        for f in m.get("files", []):
            if f.get("sha1") and f["sha1"] == sha1:
                return m, f, "sha1"
    for m in patches:
        for f in m.get("files", []):
            if f["name"].lower() == filename.lower() and f.get("size") == size:
                return m, f, "name"
    for m in patches:
        if _name_matches(m, filename):
            return m, None, "name_only"
    return None, None, None


def match_extension(key, path=CATALOG):
    """The catalog tracker extension with this Lua file name (without .lua)."""
    for m in entries(path):
        if m["kind"] == "tracker_extension" and (m.get("extension") or {}).get("key", "").lower() == key.lower():
            return m
    return None
