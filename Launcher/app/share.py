"""Seed sharing (the owner, 2026-12-04, idea #3): send a friend your settings, or the exact seed you played.

Two ways to share:
  * a settings code, short enough to paste in a chat: "IRON1-..." holds the game, the ruleset and its randomizer
    settings (and a Custom ruleset's picks). Your friend gets the same rules on a fresh seed of their own.
  * a seed file, "<name>.ironseed": the code plus a patch from the clean ROM to the seed you played, so your
    friend plays the very same seed. The patch is applied to their own clean ROM (checked by CRC), so no ROM is
    ever shared, and the randomizer doesn't have to reproduce anything.

Importing either makes a new run of that game and ruleset (its own saves and attempt count); a seed file also
installs the seed as that run's first attempt.
"""
import base64
import io
import json
import os
import re
import time
import zipfile
import zlib

from . import catalog, core

PREFIX = "IRON1-"
SHARES = os.path.join(core.DATA, "shares")
MAX_PATCH = 64 * 1024 * 1024
MAX_MEMBER = 16 * 1024 * 1024   # one file inside a .ironseed, unpacked (a real seed patch is ~100 KB): no zip bombs


def _read_member(z, name, limit=MAX_MEMBER):
    """A zip member's bytes, refusing one that says (or turns out) to unpack bigger than limit (QA, 2026-12-04)."""
    info = z.getinfo(name)
    if info.file_size > limit:
        raise ShareError("That seed file is far bigger than a seed, so it wasn't opened.")
    with z.open(info) as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ShareError("That seed file is far bigger than a seed, so it wasn't opened.")
    return data


class ShareError(ValueError):
    pass


# ---------------------------------------------------------------- IPS patches (offsets up to 16 MB: every GB/GBA ROM)
def ips_make(old, new):
    if len(new) > 0x1000000:
        raise ShareError("That ROM is too big to share as a patch.")
    out = [b"PATCH"]
    i, n = 0, len(new)
    while i < n:
        if i < len(old) and old[i] == new[i]:
            i += 1
            continue
        start = i
        if start == 0x454F46:   # an offset that reads "EOF" would end the patch early: start a byte sooner
            start -= 1
        end = i
        while end < n and end - start < 0xFFFF and not (end < len(old) and old[end] == new[end]
                                                         and end + 1 < n and end + 1 < len(old)
                                                         and old[end + 1] == new[end + 1]):
            end += 1
        end = max(end, start + 1)
        out.append(start.to_bytes(3, "big") + (end - start).to_bytes(2, "big") + new[start:end])
        i = end
    out.append(b"EOF")
    if len(new) < len(old):
        out.append(len(new).to_bytes(3, "big"))   # the truncate extension
    return b"".join(out)


def ips_apply(old, patch):
    if not patch.startswith(b"PATCH"):
        raise ShareError("The seed file's patch is damaged.")
    data = bytearray(old)
    i = 5
    while True:
        if patch[i:i + 3] == b"EOF":
            rest = patch[i + 3:]
            if len(rest) == 3:
                del data[int.from_bytes(rest, "big"):]
            return bytes(data)
        if i + 5 > len(patch):
            raise ShareError("The seed file's patch is cut short.")
        off = int.from_bytes(patch[i:i + 3], "big")
        size = int.from_bytes(patch[i + 3:i + 5], "big")
        i += 5
        if size:
            chunk = patch[i:i + size]
            i += size
        else:   # RLE record
            run = int.from_bytes(patch[i:i + 2], "big")
            chunk = patch[i + 2:i + 3] * run
            i += 3
        if off + len(chunk) > len(data):
            data.extend(b"\0" * (off + len(chunk) - len(data)))
        data[off:off + len(chunk)] = chunk


# ---------------------------------------------------------------- codes
def _encode(obj):
    raw = zlib.compress(json.dumps(obj, separators=(",", ":")).encode(), 9)
    return PREFIX + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_code(code):
    code = re.sub(r"\s+", "", str(code or ""))
    if not code.startswith(PREFIX):
        raise ShareError("That isn't a seed code. Codes start with IRON1-.")
    body = code[len(PREFIX):]
    try:
        obj = json.loads(zlib.decompress(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))))
    except Exception:
        raise ShareError("That code is damaged or cut short. Copy the whole thing.")
    if not isinstance(obj, dict) or obj.get("g") not in catalog.GAME:
        raise ShareError("That code is for a game this launcher doesn't have.")
    if not catalog.ruleset(obj["g"], str(obj.get("r") or "")):
        raise ShareError("That code is for a ruleset this launcher doesn't have.")
    return obj


def settings_of(game_id, rs_id):
    r = catalog.ruleset(game_id, rs_id)
    return list(r["steps"]) if r else []


def make_code(game_id, rs_id):
    """The settings code for this game + ruleset (a run's own Custom picks included)."""
    base = catalog.base_ruleset(rs_id)
    obj = {"v": 1, "g": game_id, "r": base, "s": settings_of(game_id, rs_id)}
    if base == "custom":
        from . import customrules
        obj["p"] = customrules.picks_for(game_id, rs_id)
    return _encode(obj)


def describe(obj):
    g = catalog.GAME[obj["g"]]
    name = catalog.RULESET_INFO.get(obj["r"], (obj["r"],))[0]
    out = {"game": obj["g"], "gameName": g["name"], "ruleset": obj["r"], "rulesetName": name,
           "seed": obj.get("seed"), "attempt": obj.get("n"), "exact": bool(obj.get("crc")),
           "from": obj.get("by"), "made": obj.get("t")}
    # a different launcher version may build a fixed ruleset differently: say so, the seed file is exact anyway
    if obj["r"] != "custom" and obj.get("s") and obj["s"] != settings_of(obj["g"], obj["r"]):
        out["note"] = "Your launcher's version of this ruleset is a little different from your friend's."
    if obj["r"] == "custom" and obj.get("p"):
        from . import customrules
        try:
            out["summary"] = customrules.summary(obj["g"], customrules.clean(obj["p"], obj["g"]))
        except ValueError:
            out["note"] = "Some of the Custom picks aren't available in this launcher."
    return out


# ---------------------------------------------------------------- seed files
def _vanilla_bytes(game_id):
    rom = core.find_rom(game_id)
    if not rom or not rom["ok"]:
        raise ShareError(f"Put your own clean {catalog.GAME[game_id]['name']} ROM in its folder first.")
    path = rom["path"]
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith((".gba", ".gb", ".gbc"))]
            if not names:
                raise ShareError("Your ROM zip has no ROM inside.")
            return z.read(names[0])
    return core.read_bytes(path)


def export_seed(game_id, rs_id, folder=None):
    """Writes a .ironseed file for the seed this run is on now. Returns {path, code, name}."""
    rom = core.current_rom(game_id, rs_id)
    if not os.path.exists(rom):
        raise ShareError("This run has no seed yet. Play it once first.")
    if catalog.base_ruleset(rs_id) == "original":
        raise ShareError("Original isn't randomized: share the settings code instead.")
    new = core.read_bytes(rom)
    old = _vanilla_bytes(game_id)
    log = ""
    if os.path.exists(rom + ".log"):
        with open(rom + ".log", encoding="utf-8", errors="replace") as f:
            log = f.read()
    seed = core.read_seed(rom + ".log")
    n = core.attempts_count(game_id, rs_id)
    obj = {"v": 1, "g": game_id, "r": catalog.base_ruleset(rs_id), "s": settings_of(game_id, rs_id),
           "seed": seed, "n": n, "crc": zlib.crc32(old), "out": zlib.crc32(new), "t": int(time.time())}
    if obj["r"] == "custom":
        from . import customrules
        obj["p"] = customrules.picks_for(game_id, rs_id)
    folder = folder or SHARES
    os.makedirs(folder, exist_ok=True)
    g = catalog.GAME[game_id]["name"]
    rname = catalog.RULESET_INFO.get(obj["r"], (obj["r"],))[0]
    name = f"{g} {rname} seed {seed or n}.ironseed"
    path = os.path.join(folder, name)
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("share.json", json.dumps(obj, indent=1))
        z.writestr("seed.ips", ips_make(old, new))
        if log:
            z.writestr("seed.log", log)
    os.replace(tmp, path)
    return {"path": path, "name": name, "code": _encode({k: v for k, v in obj.items() if k not in ("crc", "out")})}


def read_seed_file(data):
    """(share object, patch bytes, log text) from a .ironseed file's bytes."""
    if len(data) > MAX_PATCH:
        raise ShareError("That file is too big to be a seed file.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            obj = json.loads(_read_member(z, "share.json", 1024 * 1024))
            patch = _read_member(z, "seed.ips")
            log = _read_member(z, "seed.log").decode("utf-8", "replace") if "seed.log" in z.namelist() else ""
    except (zipfile.BadZipFile, KeyError, ValueError):
        raise ShareError("That isn't a seed file (.ironseed).")
    decode_code(_encode(obj))   # same checks as a code: a game and ruleset this launcher has
    return obj, patch, log


def inspect(code=None, data=None):
    if data is not None:
        obj, _, _ = read_seed_file(data)
    else:
        obj = decode_code(code)
    return describe(obj)


def import_share(code=None, data=None, progress=lambda m: None):
    """Makes a new run from a code or a seed file. Returns {game, ruleset (with the run), run, attempt, ...}."""
    patch = log = None
    if data is not None:
        obj, patch, log = read_seed_file(data)
    else:
        obj = decode_code(code)
    game, base = obj["g"], obj["r"]
    picks = None
    if base == "custom" and obj.get("p"):
        from . import customrules
        try:
            picks = customrules.clean(obj["p"], game)
        except ValueError as e:
            raise ShareError(f"The Custom picks don't fit this launcher: {e}")
    rom = None
    if patch is not None:
        old = _vanilla_bytes(game)
        if zlib.crc32(old) != obj.get("crc"):
            raise ShareError(f"Your {catalog.GAME[game]['name']} ROM isn't the same version as your friend's, so "
                             "the seed can't be rebuilt. Ask them for the settings code instead.")
        rom = ips_apply(old, patch)
        if obj.get("out") is not None and zlib.crc32(rom) != obj["out"]:
            raise ShareError("The seed file is damaged: the rebuilt ROM doesn't match.")
    who = f" from {obj['by']}" if obj.get("by") else ""
    name = f"Shared seed {obj.get('seed') or ''}".strip() if patch is not None else f"Shared settings{who}"
    run = core.new_run(game, base, name=name[:40])
    rs = run["qualified"]
    if picks is not None:
        from . import customrules
        customrules.save_picks(game, rs, picks)
    out = {"game": game, "ruleset": base, "run": run["id"], "profile": catalog.profile_id(game, rs),
           "exact": patch is not None, **describe(obj)}
    if rom is not None:
        path, n = core.roll(game, rs, progress, prebuilt=(rom, log))
        out["attempt"] = n
    return out
