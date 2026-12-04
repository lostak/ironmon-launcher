"""Identify a Pokemon ROM file: which game, region and version it is, and whether it is a clean dump.

identify(path) never raises for a bad file; it returns a result dict:
  status    one of:
            "clean"        hash matches a known good dump the tools support
            "patched"      a ROM this module built (sidecar record matches) from a clean ROM
            "modified"     header is a known game but the hash is unknown (patched, randomized,
                           hacked, or a bad dump); see "problems" for evidence of a bad dump
            "bad_dump"     header or size checks fail (corrupt, trimmed, overdumped)
            "unsupported"  a known game in a region/language the tools don't support
            "unknown"      not a Pokemon ROM the tools know
            "unreadable"   missing, empty or unreadable file
  game, platform, region, version, label, name, sha1, crc32, size,
  problems  list of plain-language findings (empty when clean)
  ok        True only for "clean" (and "patched" when the record checks out)
"""
import hashlib, json, os, zipfile, zlib


def _read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
KNOWN = _load_json(os.path.join(_DATA, "known_roms.json"))
BY_SHA1 = {r["sha1"]: r for r in KNOWN["roms"]}
HEAD = KNOWN["headers"]
ROM_EXTS = (".gba", ".gb", ".gbc")
SIDECAR = ".romtools.json"
MAX_ROM = 64 * 1024 * 1024


def hashes(data):
    return {"sha1": hashlib.sha1(data).hexdigest(), "crc32": f"{zlib.crc32(data) & 0xFFFFFFFF:08x}",
            "md5": hashlib.md5(data).hexdigest(), "size": len(data)}


def read_rom_bytes(path):
    """Bytes of a ROM file, or of the single ROM inside a .zip. Raises OSError/ValueError."""
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith(ROM_EXTS)]
            if len(names) != 1:
                raise ValueError(f"zip must hold exactly one ROM, found {len(names)}")
            info = z.getinfo(names[0])
            if info.file_size > MAX_ROM:
                raise ValueError("ROM inside zip is too large")
            return z.read(names[0])
    if os.path.getsize(path) > MAX_ROM:
        raise ValueError("file is too large to be a GB/GBA ROM")
    with open(path, "rb") as fh:
        return fh.read()


# ---------------------------------------------------------------- header checks
def gba_header(data):
    if len(data) < 0xC0:
        return None
    chk = (-(sum(data[0xA0:0xBD]) + 0x19)) & 0xFF
    return {"title": data[0xA0:0xAC].rstrip(b"\0").decode("ascii", "replace"),
            "code": data[0xAC:0xB0].decode("ascii", "replace"),
            "maker": data[0xB0:0xB2].decode("ascii", "replace"),
            "fixed_ok": data[0xB2] == 0x96,
            "version": data[0xBC],
            "checksum_ok": data[0xBD] == chk}


def gb_header(data):
    if len(data) < 0x150:
        return None
    hc = 0
    for b in data[0x134:0x14D]:
        hc = (hc - b - 1) & 0xFF
    glob = (sum(data) - data[0x14E] - data[0x14F]) & 0xFFFF
    declared = (32 * 1024) << data[0x148] if data[0x148] <= 8 else None
    title = data[0x134:0x144]
    if data[0x143] in (0x80, 0xC0):          # GBC flag: title is 11 or 15 chars
        title = data[0x134:0x143]
    return {"title": title.split(b"\0")[0].decode("ascii", "replace").strip(),
            "cgb": data[0x143] in (0x80, 0xC0),
            "destination": data[0x14A],            # 0 = Japan, 1 = everywhere else
            "version": data[0x14C],
            "header_checksum_ok": data[0x14D] == hc,
            "global_checksum_ok": int.from_bytes(data[0x14E:0x150], "big") == glob,
            "declared_size": declared}


def _gb_title_game(title):
    for t, g in HEAD["gb_titles"].items():
        if title.startswith(t):
            return g
    return None


def _power_of_two(n):
    return n > 0 and n & (n - 1) == 0


def read_sidecar(path):
    p = path + SIDECAR
    if os.path.exists(p):
        try:
            return _load_json(p)
        except (OSError, ValueError):
            return None
    return None


def identify_bytes(data, path=None):
    res = {"path": path, "status": "unknown", "ok": False, "game": None, "platform": None, "region": None,
           "version": None, "label": None, "name": None, "problems": []}
    if not data:
        res.update(status="unreadable", problems=["The file is empty."])
        return res
    res.update(hashes(data))
    known = BY_SHA1.get(res["sha1"])
    if known:
        res.update(status="clean", ok=True, game=known["game"], platform=known["platform"], region=known["region"],
                   version=known["version"], label=known["label"], name=known["name"])
        return res

    # Not a known clean dump: work out what it is from the header, then why it doesn't match.
    gba = gba_header(data)
    if gba and gba["fixed_ok"] and gba["code"][:3] in HEAD["gba_codes"]:
        game = HEAD["gba_codes"][gba["code"][:3]]
        region = gba["code"][3:]
        res.update(game=game, platform="gba", version=gba["version"],
                   region=HEAD["gba_regions"].get(region, f"region code {region}"), header=gba)
        if region not in HEAD["supported_regions"]["gba"]:
            res["status"] = "unsupported"
            res["problems"].append(f"This is a {res['region']} copy; the randomizer settings and tracker need the English (USA) release.")
            return res
        if not gba["checksum_ok"]:
            res["problems"].append("The header checksum is wrong, so the header is corrupt.")
        if not _power_of_two(len(data)):
            res["problems"].append(f"The size ({len(data):,} bytes) is not a full cartridge size, so the ROM is probably trimmed or damaged.")
        versions = sorted(r["version"] for r in KNOWN["roms"] if r["game"] == game)
        if gba["version"] not in versions:
            res["problems"].append(f"Version byte {gba['version']} is not a known release of this game.")
        return _finish_modified(res, data, path)

    gb = gb_header(data)
    game = _gb_title_game(gb["title"]) if gb else None
    if game:
        res.update(game=game, platform="gbc" if gb["cgb"] else "gb", version=gb["version"],
                   region="Japan" if gb["destination"] == 0 else "International", header=gb)
        if gb["destination"] not in HEAD["supported_regions"]["gb"]:
            res["status"] = "unsupported"
            res["problems"].append("This is the Japanese release; the tools need the English one.")
            return res
        if not gb["header_checksum_ok"]:
            res["problems"].append("The header checksum is wrong, so the header is corrupt.")
        if gb["declared_size"] and gb["declared_size"] != len(data):
            kind = "trimmed or incomplete" if len(data) < gb["declared_size"] else "overdumped (extra data on the end)"
            res["problems"].append(f"The cartridge header says {gb['declared_size']:,} bytes but the file is {len(data):,}: {kind}.")
        if not gb["global_checksum_ok"]:
            res["problems"].append("The whole-ROM checksum doesn't match, so the data has been changed or damaged.")
        return _finish_modified(res, data, path)
    res["problems"].append("This doesn't look like a Pokemon ROM these tools know.")
    return res


def _finish_modified(res, data, path):
    side = read_sidecar(path) if path else None
    if side and side.get("output_sha1") == res["sha1"] and side.get("source_sha1") in BY_SHA1:
        src = BY_SHA1[side["source_sha1"]]
        res.update(status="patched", ok=True, label=src["label"], name=f"{src['name']} + {side.get('patch_label', 'patch')}",
                   region=src["region"], version=src["version"], patched=side)
        res["problems"] = []
        return res
    header_broken = any("header" in p or "trimmed" in p or "overdumped" in p or "not a full" in p for p in res["problems"])
    res["status"] = "bad_dump" if header_broken else "modified"
    if res["status"] == "modified":
        res["problems"].append("The header is fine but the file doesn't match any clean dump: it has been patched, "
                               "randomized or hacked, or it is a bad dump. Use an unmodified ROM.")
    return res


_CACHE = {}


def identify(path):
    """Identify a file (cached by path, size and modification time)."""
    try:
        st = os.stat(path)
        key = (os.path.abspath(path), st.st_size, st.st_mtime_ns,
               os.path.getmtime(path + SIDECAR) if os.path.exists(path + SIDECAR) else None)
        if key in _CACHE:
            return dict(_CACHE[key])
    except OSError:
        key = None
    res = _identify_uncached(path)
    if key:
        _CACHE[key] = dict(res)
    return res


def _identify_uncached(path):
    try:
        data = read_rom_bytes(path)
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        return {"path": path, "status": "unreadable", "ok": False, "game": None, "problems": [f"Can't read the file: {e}"]}
    return identify_bytes(data, path)


def find_roms(folder, game=None, recursive=False):
    """Identify every ROM-like file in a folder. Returns results, clean ones first."""
    out = []
    if not os.path.isdir(folder):
        return out
    walker = os.walk(folder) if recursive else [(folder, [], os.listdir(folder))]
    for base, _, files in walker:
        for f in files:
            if f.lower().endswith(ROM_EXTS + (".zip",)):
                r = identify(os.path.join(base, f))
                if game is None or r.get("game") == game:
                    out.append(r)
    rank = {"clean": 0, "patched": 1, "modified": 2, "unsupported": 3, "bad_dump": 4, "unknown": 5, "unreadable": 6}
    return sorted(out, key=lambda r: (rank.get(r["status"], 9), r["path"]))
