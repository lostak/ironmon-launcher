"""ROM hacks: Gen 3 .gba hacks (Pokemon Unbound, Radical Red, Emerald Rogue...) played from the launcher.

Each hack has a folder, ROM\\Hacks\\<Name>\\, with a README naming the clean ROM it is built on. The player puts the
hack's patch there (.ups, .bps or .ips, from the hack's own release page), or a .gba they already patched. The
launcher never downloads a ROM or a patch.

Building: a UPS or BPS patch names the exact ROM it was made for (its source checksum), so the launcher finds that
ROM among the player's own clean ROMs (ROM\\FireRed, ROM\\Emerald...) and patches a copy into data\\hacks\\<Name>.gba.
The clean ROM is never changed. An IPS patch has no checksum: it goes on the base the hack is known for, or the
player puts the patched .gba in the folder instead.

What a hack can't do, said plainly in the UI:
- Randomize: Randomizer ZX only understands the original games. Hacks built on the Complete FireRed Upgrade engine
  (Unbound, Radical Red) or the expansion decomps rewrite the data it edits, so a seed would be broken.
- Track: the Ironmon Tracker reads the original games' memory. A hack keeps the original game code (Unbound still
  says "FireRed"), so the Tracker would read the wrong places. Hacks open with no Tracker or bridge.
So a hack is played as it is, with its own save. New attempt sets the old save aside (never deleted) and counts.
Attempts are counted in data/hacks.json; dying is the player's call (there is no tracker to see it)."""
import json
import os
import re
import threading
import time
import zlib

from . import core

HACKS_DIR = os.path.join(core.ROMS, "Hacks")
BUILT = os.path.join(core.DATA, "hacks")
STORE = os.path.join(core.DATA, "hacks.json")
PATCH_EXTS = (".ups", ".bps", ".ips")
_lock = threading.RLock()

FR10 = "FireRed (USA) 1.0, the \"1636\" / Squirrels dump: not 1.1, not LeafGreen"
EM = "Emerald (USA, Europe), the clean dump the launcher already uses"
CFRU = ("Built on the Complete FireRed Upgrade engine, which rewrites the game's data: Randomizer ZX can't randomize "
        "it, and the Ironmon Tracker can't read it.")
DECOMP = ("Built from the pokeemerald decompilation with its own data layout: Randomizer ZX can't randomize it, and "
          "the Ironmon Tracker can't read it.")
# Bases are what each hack's own release page asks for; the launcher still checks the patch's own checksum.
KNOWN = [
    {"id": "unbound", "name": "Unbound", "base": "firered", "baseText": FR10, "engine": CFRU,
     "about": "Skeli's FireRed hack: a new region (Borrius), Pokemon from Gen 1-7 and difficulty modes."},
    {"id": "radicalred", "name": "Radical Red", "base": "firered", "baseText": FR10, "engine": CFRU,
     "about": "soupercell's harder Kanto remake with modern mechanics. Ships a .ups patch."},
    {"id": "emeraldrogue", "name": "Emerald Rogue", "base": "emerald", "baseText": EM, "engine": DECOMP,
     "about": "Pokabbie's roguelite take on Emerald: runs through randomized routes. Ships a .ups patch."},
    {"id": "inclement", "name": "Inclement Emerald", "base": "emerald", "baseText": EM, "engine": DECOMP,
     "about": "BLAx501!'s difficulty hack of Emerald with Gen 1-8 Pokemon."},
    {"id": "glazed", "name": "Glazed", "base": "emerald", "baseText": EM,
     "engine": "A binary hack of Emerald that moves the game's data: Randomizer ZX can't randomize it, and the "
               "Ironmon Tracker can't read it.",
     "about": "An Emerald hack with a new region (Tunod) and Pokemon from later generations."},
]
BASES = ("firered", "leafgreen", "emerald", "ruby", "sapphire")
GENERIC_ENGINE = ("A hack the launcher doesn't know: it isn't randomized or tracked, since the randomizer and the "
                  "Ironmon Tracker only understand the original games.")


class HackError(core.LaunchError):
    """Something the player has to fix, in words they can act on."""


def slug(name):
    return re.sub(r"[^a-z0-9]+", "", name.lower()) or "hack"


# ---------------------------------------------------------------- patches
def _vlq(b, i):
    data, shift = 0, 1
    while True:
        if i >= len(b):
            raise HackError("The patch file is cut short. Get a fresh copy from the hack's release page.")
        x = b[i]
        i += 1
        data += (x & 0x7F) * shift
        if x & 0x80:
            return data, i
        shift <<= 7
        data += shift


def ups_info(patch):
    if not patch.startswith(b"UPS1") or len(patch) < 4 + 2 + 12:
        raise HackError("Not a UPS patch (missing UPS1 header).")
    src_size, i = _vlq(patch, 4)
    tgt_size, i = _vlq(patch, i)
    return {"source_size": src_size, "target_size": tgt_size, "body_start": i,
            "source_crc32": int.from_bytes(patch[-12:-8], "little"),
            "target_crc32": int.from_bytes(patch[-8:-4], "little"),
            "patch_ok": zlib.crc32(patch[:-4]) & 0xFFFFFFFF == int.from_bytes(patch[-4:], "little")}


def apply_ups(rom, patch):
    info = ups_info(patch)
    if not info["patch_ok"]:
        raise HackError("The UPS patch file is damaged (its own checksum fails). Get a fresh copy.")
    if zlib.crc32(rom) & 0xFFFFFFFF != info["source_crc32"] or len(rom) != info["source_size"]:
        raise HackError("This UPS patch is for a different ROM or version (source checksum doesn't match).")
    out = bytearray(info["target_size"])
    n = min(len(rom), len(out))
    out[:n] = rom[:n]
    i, end, pos = info["body_start"], len(patch) - 12, 0
    while i < end:
        skip, i = _vlq(patch, i)
        pos += skip
        while True:
            if i >= end:
                raise HackError("The UPS patch is cut short. Get a fresh copy.")
            x = patch[i]
            i += 1
            if pos < len(out):
                out[pos] ^= x
            pos += 1
            if not x:
                break
    if zlib.crc32(out) & 0xFFFFFFFF != info["target_crc32"]:
        raise HackError("Patching didn't give the ROM the patch expects (target checksum doesn't match).")
    return bytes(out)


def source_crc(patch):
    """The CRC32 of the ROM a UPS/BPS patch was made for, or None (IPS says nothing)."""
    if patch.startswith(b"UPS1"):
        return ups_info(patch)["source_crc32"]
    if patch.startswith(b"BPS1"):
        return int.from_bytes(patch[-12:-8], "little")
    return None


def apply(rom, patch):
    if patch.startswith(b"UPS1"):
        return apply_ups(rom, patch)
    rt = core.require_romtools()
    try:
        return bytes(rt.apply_patch(rom, patch))
    except rt.PatchError as e:
        raise HackError(str(e))


def _read_rom(path):
    return core.require_romtools().roms.read_rom_bytes(path)


def base_roms():
    """The player's own Gen 3 ROMs that a hack can be built on: [(game_id, path, bytes, crc)]."""
    out = []
    for g in BASES:
        try:
            hit = core.find_rom(g)
        except Exception:
            hit = None
        if hit and hit.get("ok"):
            try:
                st = os.stat(hit["path"])
                key = (hit["path"], st.st_size, st.st_mtime)
                if key not in _bases:   # reading + CRC of a 16 MB ROM is slow: once per file version
                    data = _read_rom(hit["path"])
                    _bases[key] = (data, zlib.crc32(data) & 0xFFFFFFFF)
                data, crc = _bases[key]
            except Exception:
                continue
            out.append((g, hit["path"], data, crc))
    return out


_bases = {}


# ---------------------------------------------------------------- folders
README_MARK = core.README_MARK


def _readme(h):
    lines = [f"Pokemon {h['name']} (ROM hack)", "", h.get("about") or "", "",
             "What goes here: the hack's patch file (.ups, .bps or .ips) from its own release page, or a .gba you",
             "already patched yourself. Any file name works. The launcher never downloads ROMs or patches.", "",
             f"Built on: {h['baseText']}.",
             f"Put that clean ROM in ROM\\{core.catalog.GAME[h['base']]['name']} as usual. With a .ups or .bps patch the "
             "launcher", "checks the patch's own checksum, patches a copy into Launcher\\data\\hacks and never changes "
             "your clean ROM.", "",
             f"Randomizing and tracking: {h['engine']}",
             "It plays as it is, with its own save: New attempt sets the old save aside (never deleted).", "",
             README_MARK]
    return "\n".join(lines) + "\n"


GENERAL_README = """ROM hacks

One folder per hack. Folders for some well-known Gen 3 hacks are made for you; for any other .gba hack, make a
folder with its name and put its patch (.ups, .bps or .ips) or your patched .gba in it. It shows up on the
Play tab under ROM hacks.

The launcher never downloads ROMs or patches. Hacks are played as they are: Randomizer ZX and the Ironmon Tracker
only understand the original games.

""" + README_MARK + "\n"


def ensure_folders():
    """ROM\\Hacks with a README, and a folder + README for each known hack. Never touches a ROM or a patch, and
    keeps a README the player wrote."""
    try:
        os.makedirs(HACKS_DIR, exist_ok=True)
        _write_readme(os.path.join(HACKS_DIR, "README.txt"), GENERAL_README)
        for h in KNOWN:
            d = os.path.join(HACKS_DIR, h["name"])
            os.makedirs(d, exist_ok=True)
            _write_readme(os.path.join(d, "README.txt"), _readme(h))
    except OSError:
        core.note_error("hacks.ensure_folders")


def _write_readme(path, text):
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                old = f.read()
        except OSError:
            return
        if README_MARK not in old or old == text:
            return
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


# ---------------------------------------------------------------- the list
def _load():
    try:
        with open(STORE, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("hacks"), dict):
            return d
    except (OSError, ValueError):
        pass
    return {"version": 1, "hacks": {}}


def _save(d):
    os.makedirs(core.DATA, exist_ok=True)
    with open(STORE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(STORE + ".tmp", STORE)


def _files(folder):
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return [], []
    patches = [os.path.join(folder, n) for n in names if n.lower().endswith(PATCH_EXTS)]
    gbas = [os.path.join(folder, n) for n in names if n.lower().endswith(".gba")]
    return patches, gbas


def scan():
    """Every hack folder under ROM\\Hacks: [{id, name, folder, known, base, baseName, baseText, engine, about,
    source: patch|gba|None, file, state: ready|needs_file|needs_base|error, message, attempt, built,
    canRandomize: False, canTrack: False}]."""
    known = {h["name"].lower(): h for h in KNOWN}
    try:
        folders = sorted(n for n in os.listdir(HACKS_DIR) if os.path.isdir(os.path.join(HACKS_DIR, n)))
    except OSError:
        folders = []
    store = _load()["hacks"]
    out = []
    for name in folders:
        k = known.get(name.lower())
        hid = k["id"] if k else slug(name)
        folder = os.path.join(HACKS_DIR, name)
        patches, gbas = _files(folder)
        h = {"id": hid, "name": name, "folder": folder, "known": bool(k), "about": (k or {}).get("about", ""),
             "base": (k or {}).get("base"), "baseText": (k or {}).get("baseText", ""),
             "engine": (k or {}).get("engine", GENERIC_ENGINE), "canRandomize": False, "canTrack": False,
             "attempt": (store.get(hid) or {}).get("attempt", 0), "built": os.path.exists(built_path(name)),
             "source": None, "file": None, "state": "needs_file", "message": ""}
        h["baseName"] = core.catalog.GAME[h["base"]]["name"] if h["base"] else ""
        if gbas:
            h.update(source="gba", file=gbas[0], state="ready")
        elif patches:
            h.update(source="patch", file=patches[0], state="ready")
            if not h["built"]:
                h.update(_check_base(patches[0], h))
        else:
            h["message"] = (f"Put the {name} patch (.ups, .bps or .ips) from its release page in this folder, or a "
                            ".gba you patched. The launcher never downloads ROMs or patches.")
        out.append(h)
    return out


def _check_base(patch_path, h):
    """Whether one of the player's clean ROMs fits this patch: {} if so, else {state, message}."""
    try:
        with open(patch_path, "rb") as f:
            patch = f.read()
        want = source_crc(patch)
    except (OSError, HackError) as e:
        return {"state": "error", "message": f"{os.path.basename(patch_path)}: {e}"}
    bases = base_roms()
    if want is not None:
        hit = next((b for b in bases if b[3] == want), None)
        if hit:
            return {"base": hit[0], "baseName": core.catalog.GAME[hit[0]]["name"]}
        need = h["baseText"] or "the clean ROM the hack's release page names"
        return {"state": "needs_base", "message": f"None of your ROMs is the one this patch was made for ({need}). "
                                                  "Put that clean ROM in its folder under ROM."}
    if h["base"] and any(b[0] == h["base"] for b in bases):
        return {}
    return {"state": "needs_base", "message": ("An .ips patch doesn't say which ROM it's for. " + (
        f"Put a clean {h['baseName']} ROM in ROM\\{h['baseName']}." if h["base"] else
        "Patch it yourself and put the .gba here instead."))}


def built_path(name):
    return os.path.join(BUILT, f"{name}.gba")


def build(h, progress=lambda m: None):
    """The playable ROM for this hack: the folder's .gba as it is, or the patch on the matching clean ROM (rebuilt
    when the patch changes). Returns its path."""
    if h["source"] == "gba":
        return h["file"]
    if h["source"] != "patch":
        raise HackError(h["message"] or "Nothing to play yet.")
    out = built_path(h["name"])
    stamp = out + ".from"
    pst = os.stat(h["file"])
    key = f"{os.path.basename(h['file'])}|{pst.st_size}|{int(pst.st_mtime)}"
    if os.path.exists(out) and os.path.exists(stamp):
        with open(stamp, encoding="utf-8") as f:
            if f.read().strip() == key:
                return out
    progress(f"Patching {h['name']}")
    with open(h["file"], "rb") as f:
        patch = f.read()
    want = source_crc(patch)
    bases = base_roms()
    if want is not None:
        base = next((b for b in bases if b[3] == want), None)
    else:
        base = next((b for b in bases if b[0] == h["base"]), None)
    if not base:
        raise HackError(_check_base(h["file"], h).get("message") or "Its clean ROM is missing.")
    data = apply(base[2], patch)
    os.makedirs(BUILT, exist_ok=True)
    with open(out + ".tmp", "wb") as f:
        f.write(data)
    os.replace(out + ".tmp", out)
    with open(stamp, "w", encoding="utf-8") as f:
        f.write(key)
    return out


def find(hid):
    h = next((x for x in scan() if x["id"] == hid), None)
    if not h:
        raise HackError("That hack's folder isn't there any more.")
    return h


def launch(hid, new_attempt=False, progress=lambda m: None):
    """Opens BizHawk on the hack with no Tracker. new_attempt (or the first play) sets the old save aside and
    counts an attempt. Returns {rom, attempt}."""
    if core.bizhawk_running():
        raise core.LaunchError("BIZHAWK_RUNNING")
    if not os.path.exists(core.EMUHAWK):
        raise core.LaunchError(f"BizHawk wasn't found at {core.EMUHAWK}")
    h = find(hid)
    if h["state"] not in ("ready",) and not h["built"]:
        raise HackError(h["message"])
    rom = build(h, progress)
    with _lock:
        d = _load()
        rec = d["hacks"].setdefault(hid, {"attempt": 0})
        if new_attempt or not rec.get("attempt"):
            if rec.get("attempt"):
                core.clear_save(rom)
            rec["attempt"] = int(rec.get("attempt") or 0) + 1
            rec.setdefault("started", []).append(int(time.time()))
        rec.update(name=h["name"], last=int(time.time()))
        _save(d)
    core.ensure_controls()
    progress("Opening BizHawk")
    core.open_bizhawk(rom)
    return {"rom": rom, "attempt": rec["attempt"], "name": h["name"]}


def status():
    hacks = scan()
    return {"folder": HACKS_DIR, "hacks": hacks,
            "note": "Hacks play as they are: Randomizer ZX and the Ironmon Tracker only understand the original games."}
