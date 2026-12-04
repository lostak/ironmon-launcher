"""Seed-build step: apply the enabled ROM patches, in order, to the ROM a ruleset starts from."""
import datetime
import hashlib
import json
import os

from . import formats
from ._paths import romtools
from .library import GAME_NAMES, ModsError


def _sha1(b):
    return hashlib.sha1(b).hexdigest()


def build_rom(lib, game, mode, rom, out_dir=None, clean_rom=None, force=False):
    """Make the modded ROM for one game + ruleset.

    rom: the ROM the ruleset's randomize steps would use (clean, or romtools-patched e.g. Smart AI).
    Returns {"ok", "rom", "changed", "cached", "applied": [...], "skipped": [...], "issues": [...],
             "skip_ruleset_patches": [...], "skip_prereq": bool}. When skip_prereq is true the ROM
    already holds the 60% prereq's changes (Faster Emerald 6%): don't run that randomizer pass. "rom" is the file to use from here on (the input itself
    when no patch applies). Raises ModsError when the check finds errors (unless force=True).
    The output gets a romtools sidecar, so romtools.identify() reports it as "patched".
    """
    report = lib.check(game, mode, rom=rom, clean_rom=clean_rom)
    errors = [i for i in report["issues"] if i["level"] == "error"]
    if errors and not force:
        raise ModsError("Mods can't be applied: " + " ".join(i["text"] for i in errors))
    views = {m["id"]: m for m in lib.list("rom_patch")}
    todo = [views[p["id"]] for p in report["patches"] if p["status"] == "apply"]
    res = {"ok": True, "rom": rom, "changed": False, "cached": False, "applied": [],
           "skipped": [p for p in report["patches"] if p["status"] != "apply"],
           "issues": report["issues"], "skip_ruleset_patches": report["skip_ruleset_patches"],
           "skip_prereq": report["skip_prereq"]}
    if not todo:
        return res
    info = romtools.identify(rom)
    in_bytes = romtools.roms.read_rom_bytes(rom)
    key = _sha1((info["sha1"] + "|" + "|".join(m["sha1"] for m in todo)).encode())[:10]
    out_dir = out_dir or os.path.join(lib.p["built"], GAME_NAMES.get(game, game))
    stem = os.path.splitext(os.path.basename(rom))[0]
    ext = os.path.splitext(rom)[1].lower()
    if ext not in (".gba", ".gb", ".gbc"):
        ext = ".gba" if info.get("platform") == "gba" else ".gbc" if info.get("platform") == "gbc" else ".gb"
    out = os.path.join(out_dir, f"{stem} + mods {key}{ext}")
    applied = [{"id": m["id"], "name": m["name"], "version": m["version"], "sha1": m["sha1"]} for m in todo]
    res["applied"] = applied
    if os.path.exists(out):
        side = romtools.roms.read_sidecar(out)
        cur = romtools.identify(out)
        if side and side.get("tool") == "ironmods" and cur["status"] == "patched":
            res.update(rom=out, changed=True, cached=True)
            return res
    clean = lib._clean_bytes(rom, info, clean_rom)
    csha = _sha1(clean)
    buf = bytearray(in_bytes)
    for m in todo:
        try:
            lib._effect(m, clean, csha).apply_to(buf)
        except formats.PatchError as e:
            raise ModsError(f"{m['name']} couldn't be applied: {e}")
    data = bytes(buf)
    h = romtools.hashes(data)
    os.makedirs(out_dir, exist_ok=True)
    tmp = out + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, out)
    src_sha1 = info["patched"]["source_sha1"] if info["status"] == "patched" else info["sha1"]
    earlier = info["patched"].get("patch_label") + " + " if info["status"] == "patched" else ""
    record = {"tool": "ironmods", "created": datetime.datetime.now().isoformat(timespec="seconds"),
              "source_sha1": src_sha1, "input_sha1": info["sha1"], "source_name": info.get("name"),
              "patch_label": earlier + "mods: " + ", ".join(m["name"] for m in todo),
              "patch_sha1": key, "patch_id": None, "mods": applied, "game": game, "mode": mode,
              "output_sha1": h["sha1"], "output_crc32": h["crc32"], "output_size": h["size"]}
    with open(out + romtools.roms.SIDECAR, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=1)
    check = romtools.identify(out)
    if check["status"] != "patched":
        raise ModsError("The modded ROM didn't verify after writing: " + " ".join(check.get("problems", [])))
    res.update(rom=out, changed=True)
    return res


def clean_built(lib, keep_latest=3):
    """Delete old modded ROMs in Mods\\built, keeping the newest few per game (they're rebuilt on demand)."""
    removed = []
    if not os.path.isdir(lib.p["built"]):
        return removed
    for g in os.listdir(lib.p["built"]):
        d = os.path.join(lib.p["built"], g)
        roms = sorted((f for f in os.listdir(d) if not f.endswith(".json") and not f.endswith(".tmp")),
                      key=lambda f: os.path.getmtime(os.path.join(d, f)), reverse=True)
        for f in roms[keep_latest:]:
            for p in (os.path.join(d, f), os.path.join(d, f) + romtools.roms.SIDECAR):
                if os.path.exists(p):
                    os.remove(p)
            removed.append(f)
    return removed
