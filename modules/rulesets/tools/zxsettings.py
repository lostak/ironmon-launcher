"""Read, check and write Universal Pokemon Randomizer ZX settings strings and .rnqs files.

Pure Python stdlib. The byte layout comes from zx_fields.json, which gen_decoder.py builds from
the Settings.java source of the installed randomizer (ZX 4.6.1, settings version 322).

A settings string, as shared in the Ironmon gists, is "<3-digit version><base64 body>".
The body is 51 bytes of settings, a 1-byte ROM-name length, the ROM name, then two CRC32 values.
ZX checks only the first CRC (over everything before the last 8 bytes); the second is a checksum of
the randomizer's own config files, which is why the Super Kaizo strings (made with the Smart AI
randomizer) end differently and still load.

A .rnqs file is: int32 big-endian version, int32 big-endian length, then the base64 body as UTF-8.
ZX reads older versions through SettingsUpdater, so writing the string's own version is correct.

CLI:
  python zxsettings.py decode "<string>"          -> JSON of every setting
  python zxsettings.py rnqs-decode <file.rnqs>    -> same, from a settings file
  python zxsettings.py write "<string>" <out.rnqs>
"""
import base64, json, os, struct, sys, zlib


def _read(path, mode="r", **kw):
    with open(path, mode, **kw) as f:
        return f.read()


def _jload(path, **kw):
    with open(path, **kw) as f:
        return json.load(f)


def _jdump(obj, path, mode="w", indent=None, **kw):
    with open(path, mode, **kw) as f:
        json.dump(obj, f, indent=indent)

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "zx_fields.json"), encoding="utf-8") as _f:
    LAYOUT = json.load(_f)
ZX_VERSION = 322          # settings version of Randomizer ZX 4.6.1
OLDEST_UPDATABLE = 173    # Settings.read refuses anything older
EXP_CURVES = {0: "MEDIUM_FAST", 1: "ERRATIC", 2: "FLUCTUATING", 3: "MEDIUM_SLOW", 4: "FAST", 5: "SLOW"}


class SettingsError(ValueError):
    pass


def split(settings_string):
    s = settings_string.strip()
    if len(s) < 4 or not s[:3].isdigit():
        raise SettingsError("settings string must start with a 3-digit version")
    return int(s[:3]), s[3:]


def body_bytes(b64):
    try:
        return base64.b64decode(b64, validate=True)
    except Exception as e:
        raise SettingsError(f"not valid base64: {e}")


def check(data):
    """Raises SettingsError if ZX would reject the body. Returns the ROM name."""
    n = LAYOUT["lengthOfData"]
    if len(data) < n + 1 + 8:
        raise SettingsError(f"body too short ({len(data)} bytes)")
    crc = struct.unpack(">i", data[-8:-4])[0]
    if struct.unpack(">i", struct.pack(">I", zlib.crc32(data[:-8])))[0] != crc:
        raise SettingsError("CRC mismatch: ZX would say 'Malformed input string'")
    name_len = data[n]
    if n + 1 + name_len + 8 != len(data):
        raise SettingsError("ROM-name length does not match body length")
    return data[n + 1:n + 1 + name_len].decode("ascii")


def _bit(data, byte, bit):
    return (data[byte] >> bit) & 1 == 1


def decode(settings_string):
    version, b64 = split(settings_string)
    if version > ZX_VERSION:
        raise SettingsError(f"version {version} is newer than the installed randomizer ({ZX_VERSION})")
    if version < OLDEST_UPDATABLE:
        raise SettingsError(f"version {version} is too old for ZX to update")
    data = body_bytes(b64)
    rom_name = check(data)
    out = {"_version": version, "_romName": rom_name}
    for f in LAYOUT["fields"]:
        k = f["kind"]
        if k == "bool":
            v = _bit(data, f["byte"], f["bit"])
        elif k == "enum":
            on = [i for i, b in enumerate(f["bits"]) if _bit(data, f["byte"], b)]
            if len(on) > 1:
                raise SettingsError(f"{f['name']}: more than one option set (ZX would throw)")
            v = f["values"][on[0] if on else 0]
        elif k == "enumflags":
            on = [i for i, (by, bi) in enumerate(f["refs"]) if _bit(data, by, bi)]
            if len(on) > 1:
                raise SettingsError(f"{f['name']}: more than one option set (ZX would throw)")
            v = f["values"][on[0] if on else 0]
        elif k == "int":
            v = ((data[f["byte"]] & f["mask"]) >> f["shift"]) + f["add"]
        elif k == "expcurve":
            v = EXP_CURVES.get(data[f["byte"]])
        elif k == "starters":
            v = [struct.unpack("<H", data[o:o + 2])[0] + 1 for o in f["offsets"]]
        else:
            raise SettingsError(f"unknown field kind {k}")
        out[f["name"]] = v
    gen = struct.unpack(">i", data[LAYOUT["genLimitOffset"]:LAYOUT["genLimitOffset"] + 4])[0]
    out["genRestrictions"] = None if gen == 0 else gen
    tw = struct.unpack(">i", data[LAYOUT["miscTweaksOffset"]:LAYOUT["miscTweaksOffset"] + 4])[0]
    out["miscTweaks"] = [name for name, bit in LAYOUT["miscTweaks"].items() if tw & bit]
    return out


def with_exp_curve(settings_string, curve):
    """The same settings with only the standardized EXP curve changed (e.g. "MEDIUM_SLOW"); the CRC is redone."""
    version, b64 = split(settings_string)
    data = bytearray(body_bytes(b64))
    check(bytes(data))
    code = {v: k for k, v in EXP_CURVES.items()}[curve]
    data[next(f["byte"] for f in LAYOUT["fields"] if f["name"] == "selectedEXPCurve")] = code
    data[-8:-4] = struct.pack(">I", zlib.crc32(bytes(data[:-8])))
    return f"{version:03d}{base64.b64encode(bytes(data)).decode('ascii')}"


def to_rnqs_bytes(settings_string):
    version, b64 = split(settings_string)
    check(body_bytes(b64))
    raw = b64.encode("utf-8")
    return struct.pack(">ii", version, len(raw)) + raw


def write_rnqs(settings_string, path):
    with open(path, "wb") as fh:
        fh.write(to_rnqs_bytes(settings_string))


def read_rnqs(path):
    """Returns the settings string ("<version><base64>") stored in a .rnqs file."""
    raw = _read(path, "rb")
    version, length = struct.unpack(">ii", raw[:8])
    body = raw[8:8 + length]
    if len(body) != length:
        raise SettingsError("rnqs file is truncated")
    return f"{version}{body.decode('utf-8')}"


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "decode":
        print(json.dumps(decode(sys.argv[2]), indent=1))
    elif cmd == "rnqs-decode":
        print(json.dumps(decode(read_rnqs(sys.argv[2])), indent=1))
    elif cmd == "write":
        write_rnqs(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
