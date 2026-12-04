"""IPS and BPS patching with hash checks, plus matching patch files to the known Ironmon patches.

apply_ips / apply_bps work on bytes and raise PatchError with a plain-language message.
patch_rom(rom, patch, out) is the safe file-level entry point: it checks the ROM is a clean dump
(or a ROM this module built), checks the patch fits that game and version, applies it, verifies
the result, writes it atomically and records a sidecar (<out>.romtools.json) so identify() can
later confirm the patched ROM is intact.
"""
import datetime, hashlib, json, os, re, zlib

from . import roms as ident


def _read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
REGISTRY = _load_json(os.path.join(_DATA, "patches.json"))["patches"]
PATCH_EXTS = (".ips", ".bps")
MAX_PATCH = 64 * 1024 * 1024


class PatchError(Exception):
    pass


def _crc(b):
    return zlib.crc32(b) & 0xFFFFFFFF


# ---------------------------------------------------------------- IPS
def parse_ips(patch):
    """Records of an IPS patch: list of (offset, bytes), plus truncate size or None."""
    if not patch.startswith(b"PATCH"):
        raise PatchError("Not an IPS patch (missing PATCH header).")
    recs, i, n = [], 5, len(patch)
    while True:
        if i + 3 > n:
            raise PatchError("The IPS patch is cut short (no EOF marker).")
        if patch[i:i + 3] == b"EOF":
            i += 3
            break
        if i + 5 > n:
            raise PatchError("The IPS patch is cut short inside a record.")
        off = int.from_bytes(patch[i:i + 3], "big")
        size = int.from_bytes(patch[i + 3:i + 5], "big")
        i += 5
        if size == 0:
            if i + 3 > n:
                raise PatchError("The IPS patch is cut short inside an RLE record.")
            run = int.from_bytes(patch[i:i + 2], "big")
            recs.append((off, patch[i + 2:i + 3] * run))
            i += 3
        else:
            if i + size > n:
                raise PatchError("The IPS patch is cut short inside a record.")
            recs.append((off, patch[i:i + size]))
            i += size
    trunc = None
    if n - i == 3:
        trunc = int.from_bytes(patch[i:i + 3], "big")
    elif n != i:
        raise PatchError("The IPS patch has unexpected data after EOF.")
    return recs, trunc


def apply_ips(rom, patch):
    recs, trunc = parse_ips(patch)
    out = bytearray(rom)
    for off, data in recs:
        end = off + len(data)
        if end > len(out):
            out.extend(b"\0" * (end - len(out)))
        out[off:end] = data
    if trunc is not None:
        out = out[:trunc]
    return bytes(out)


# ---------------------------------------------------------------- BPS
def _vlq(p, i, end):
    data, shift = 0, 1
    while True:
        if i >= end:
            raise PatchError("The BPS patch is cut short.")
        x = p[i]
        i += 1
        data += (x & 0x7F) * shift
        if x & 0x80:
            return data, i
        shift <<= 7
        data += shift


def bps_info(patch):
    if not patch.startswith(b"BPS1") or len(patch) < 4 + 3 + 12:
        raise PatchError("Not a BPS patch (missing BPS1 header).")
    end = len(patch) - 12
    src_size, i = _vlq(patch, 4, end)
    tgt_size, i = _vlq(patch, i, end)
    meta_size, i = _vlq(patch, i, end)
    return {"source_size": src_size, "target_size": tgt_size,
            "metadata": patch[i:i + meta_size].decode("utf-8", "replace"), "body_start": i + meta_size,
            "source_crc32": int.from_bytes(patch[-12:-8], "little"),
            "target_crc32": int.from_bytes(patch[-8:-4], "little"),
            "patch_crc32": int.from_bytes(patch[-4:], "little"),
            "patch_ok": _crc(patch[:-4]) == int.from_bytes(patch[-4:], "little")}


def apply_bps(rom, patch):
    info = bps_info(patch)
    if not info["patch_ok"]:
        raise PatchError("The BPS patch file is damaged (its own checksum fails). Get a fresh copy.")
    if _crc(rom) != info["source_crc32"] or len(rom) != info["source_size"]:
        raise PatchError("This BPS patch is for a different ROM or version (source checksum doesn't match).")
    out = bytearray(info["target_size"])
    o = 0
    src_rel = tgt_rel = 0
    i, end = info["body_start"], len(patch) - 12
    while i < end:
        data, i = _vlq(patch, i, end)
        cmd, length = data & 3, (data >> 2) + 1
        if o + length > len(out):
            raise PatchError("The BPS patch writes past the end of the target.")
        if cmd == 0:                                   # SourceRead
            if o + length > len(rom):
                raise PatchError("The BPS patch reads past the end of the source.")
            out[o:o + length] = rom[o:o + length]
        elif cmd == 1:                                 # TargetRead
            if i + length > end:
                raise PatchError("The BPS patch is cut short.")
            out[o:o + length] = patch[i:i + length]
            i += length
        else:
            d, i = _vlq(patch, i, end)
            delta = -(d >> 1) if d & 1 else d >> 1
            if cmd == 2:                               # SourceCopy
                src_rel += delta
                if src_rel < 0 or src_rel + length > len(rom):
                    raise PatchError("The BPS patch copies from outside the source.")
                out[o:o + length] = rom[src_rel:src_rel + length]
                src_rel += length
            else:                                      # TargetCopy, may overlap: byte by byte
                tgt_rel += delta
                if tgt_rel < 0 or tgt_rel >= o:
                    raise PatchError("The BPS patch copies from outside the target.")
                for k in range(length):
                    out[o + k] = out[tgt_rel + k]
                tgt_rel += length
        o += length
    if o != len(out):
        raise PatchError("The BPS patch produced the wrong size.")
    if _crc(out) != info["target_crc32"]:
        raise PatchError("The patched ROM failed the BPS target checksum.")
    return bytes(out)


def patch_format(patch):
    if patch.startswith(b"PATCH"):
        return "ips"
    if patch.startswith(b"BPS1"):
        return "bps"
    return None


def apply_patch(rom, patch):
    fmt = patch_format(patch)
    if fmt == "ips":
        return apply_ips(rom, patch)
    if fmt == "bps":
        return apply_bps(rom, patch)
    raise PatchError("Unsupported patch format (only .ips and .bps).")


# ---------------------------------------------------------------- matching files to known patches
def _version_from_name(name):
    m = re.search(r"v?1[._](\d)", name)
    return int(m.group(1)) if m else None


def classify_patch(path, game=None):
    """What known patch a file is, and which game versions it can be applied to.

    Returns {"path","format","sha1","size","patch_id","label","targets":[{game,version}],
             "problems":[...],"ok":bool}. For BPS, "source_crc32" is included.
    """
    res = {"path": path, "format": None, "patch_id": None, "label": None, "targets": [], "problems": [], "ok": False}
    try:
        if os.path.getsize(path) > MAX_PATCH:
            raise OSError("file is too large to be a patch")
        data = _read_bytes(path)
    except OSError as e:
        res["problems"].append(f"Can't read the patch: {e}")
        return res
    name = os.path.basename(path).lower()
    res.update(format=patch_format(data), sha1=hashlib.sha1(data).hexdigest(), size=len(data))
    if res["format"] is None:
        res["problems"].append("Not an IPS or BPS patch.")
        return res
    try:
        if res["format"] == "ips":
            parse_ips(data)
        else:
            info = bps_info(data)
            res["source_crc32"] = f"{info['source_crc32']:08x}"
            if not info["patch_ok"]:
                res["problems"].append("The BPS patch file is damaged (its own checksum fails).")
                return res
    except PatchError as e:
        res["problems"].append(str(e))
        return res
    for entry in REGISTRY:
        if entry["format"] != res["format"]:
            continue
        m = entry.get("match", {})
        if not all(w in name for w in m.get("all", [])) or (m.get("any") and not any(w in name for w in m["any"])):
            continue
        targets = [t for t in entry["targets"] if game is None or t["game"] == game]
        if not targets:
            continue
        sized = [t for t in targets if "size" in t]
        if sized and not any(t["size"] == res["size"] for t in sized):
            res["problems"].append(f"Looks like the {entry['label']} patch, but its size ({res['size']:,} bytes) doesn't match the release. It may be a different or damaged copy.")
            continue
        if entry.get("version_from_name"):
            v = _version_from_name(name)
            game_hint = "leaf" in name and "leafgreen" or ("fire" in name and "firered") or None
            targets = [t for t in targets if (v is None or t["version"] == v) and (game_hint is None or t["game"] == game_hint)]
            if v is None:
                res["problems"].append("The file name doesn't say v1.0 or v1.1; make sure it matches your ROM's version.")
        exact = [t for t in targets if t.get("file", "").lower() == name]
        res.update(patch_id=entry["id"], label=entry["label"], ok=bool(targets),
                   targets=[{"game": t["game"], "version": t["version"]} for t in (exact or targets)])
        return res
    if not res["problems"]:
        res["problems"].append("Not one of the patches the Ironmon rulesets use.")
    return res


def find_patches(folder, game=None, patch_id=None):
    out = []
    if os.path.isdir(folder):
        for f in sorted(os.listdir(folder)):
            if f.lower().endswith(PATCH_EXTS):
                c = classify_patch(os.path.join(folder, f), game)
                if patch_id is None or c["patch_id"] == patch_id:
                    out.append(c)
    return out


# ---------------------------------------------------------------- file-level patching
def patch_rom(rom_path, patch_path, out_path, allow_modified=False):
    """Apply a patch file to a ROM file safely. Returns a result dict; raises PatchError on any problem."""
    src = ident.identify(rom_path)
    if src["status"] not in ("clean", "patched") and not allow_modified:
        raise PatchError(f"The ROM isn't a clean dump ({src['status']}): " + " ".join(src["problems"]))
    rom = ident.read_rom_bytes(rom_path)
    pinfo = classify_patch(patch_path, src.get("game"))
    patch = _read_bytes(patch_path)
    if pinfo["format"] is None:
        raise PatchError("Not an IPS or BPS patch.")
    if pinfo["format"] == "ips" and pinfo["patch_id"]:
        if not any(t["game"] == src["game"] and t["version"] == src["version"] for t in pinfo["targets"]):
            want = ", ".join(f"{t['game']} v1.{t['version']}" for t in pinfo["targets"]) or "another game"
            raise PatchError(f"This patch is for {want}, but the ROM is {src['game']} v1.{src['version']}.")
    out = apply_patch(rom, patch)
    if out == rom:
        raise PatchError("The patch changed nothing; the ROM may already be patched.")
    h = ident.hashes(out)
    tmp = out_path + ".tmp"
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(tmp, "wb") as fh:
        fh.write(out)
    os.replace(tmp, out_path)
    record = {"tool": "romtools", "created": datetime.datetime.now().isoformat(timespec="seconds"),
              "source_sha1": src["patched"]["source_sha1"] if src["status"] == "patched" else src["sha1"],
              "input_sha1": src["sha1"],
              "source_name": src.get("name"), "patch_file": os.path.basename(patch_path),
              "patch_sha1": pinfo["sha1"], "patch_id": pinfo["patch_id"], "patch_label": pinfo["label"] or os.path.basename(patch_path),
              "output_sha1": h["sha1"], "output_crc32": h["crc32"], "output_size": h["size"]}
    if src["status"] == "patched":
        record["patch_label"] = f"{src['patched'].get('patch_label')} + {record['patch_label']}"
        record["chain"] = src["patched"].get("chain", [src["patched"]["patch_sha1"]]) + [pinfo["sha1"]]
    with open(out_path + ident.SIDECAR, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=1)
    return {"ok": True, "out": out_path, "record": record, "source": {k: src.get(k) for k in ("game", "version", "label", "status")},
            "patch": {k: pinfo.get(k) for k in ("patch_id", "label", "format", "problems")}}
