"""Generates zx_fields.json (the settings-string layout) from Randomizer ZX's Settings.java.

Usage: python gen_decoder.py <Settings.java> <MiscTweak.java> <out json>  (sources of the installed ZX version)
Only fromString() is read. Every setter becomes one field spec; unknown shapes stop the script,
so a layout change in a future ZX version cannot be silently misread.
"""
import json, re, sys


def _read(path, mode="r", **kw):
    with open(path, mode, **kw) as f:
        return f.read()


def _jload(path, **kw):
    with open(path, **kw) as f:
        return json.load(f)


def _jdump(obj, path, mode="w", indent=None, **kw):
    with open(path, mode, **kw) as f:
        json.dump(obj, f, indent=indent)

src = _read(sys.argv[1], encoding="utf-8")
enums = {m.group(1): [v.strip() for v in m.group(2).split(",") if v.strip()]
         for m in re.finditer(r"public enum (\w+)\s*\{([^}]*)\}", src)}
body = src[src.index("public static Settings fromString"):src.index("public static class TweakForROMFeedback")]
body = re.sub(r"//[^\n]*", "", body)
fields = []
for m in re.finditer(r"settings\.set(\w+)\((.*?)\);\s*\n", body, re.S):
    name, expr = m.group(1), " ".join(m.group(2).split())
    name = name[0].lower() + name[1:]
    if mm := re.fullmatch(r"restoreState\(data\[(\d+)\], ?(\d)\)", expr):
        fields.append({"name": name, "kind": "bool", "byte": int(mm[1]), "bit": int(mm[2])})
    elif mm := re.fullmatch(r"restoreEnum\((\w+)\.class, ?data\[(\d+)\], ?([\d, ]+)\)", expr):
        bits = [int(x) for x in mm[3].split(",")]
        vals = enums[mm[1]]
        assert len(vals) == len(bits), (name, vals, bits)
        fields.append({"name": name, "kind": "enum", "byte": int(mm[2]), "bits": bits, "values": vals})
    elif mm := re.fullmatch(r"\(data\[(\d+)\] & 0x7F\) - 50", expr):
        fields.append({"name": name, "kind": "int", "byte": int(mm[1]), "mask": 0x7F, "shift": 0, "add": -50})
    elif mm := re.fullmatch(r"\(?\(?data\[(\d+)\] & (0x[0-9A-Fa-f]+|\d+)\)?( >> (\d))?\)?( \+ (\d+))?", expr):
        fields.append({"name": name, "kind": "int", "byte": int(mm[1]), "mask": int(mm[2], 0),
                       "shift": int(mm[4] or 0), "add": int(mm[6] or 0)})
    elif mm := re.fullmatch(r"data\[(\d+)\]", expr):
        fields.append({"name": name, "kind": "int", "byte": int(mm[1]), "mask": 0xFF, "shift": 0, "add": 0})
    elif mm := re.fullmatch(r"ExpCurve\.fromByte\(data\[(\d+)\]\)", expr):
        fields.append({"name": name, "kind": "expcurve", "byte": int(mm[1])})
    elif name == "wildPokemonRestrictionMod":
        refs = re.findall(r"restoreState\(data\[(\d+)\], ?(\d)\)", expr)
        fields.append({"name": name, "kind": "enumflags", "refs": [[int(a), int(b)] for a, b in refs],
                       "values": enums["WildPokemonRestrictionMod"]})
    elif name == "customStarters":
        fields.append({"name": name, "kind": "starters", "offsets": [5, 7, 9]})
    elif name in ("currentRestrictions", "currentMiscTweaks", "romName"):
        continue  # handled explicitly by the decoder
    else:
        sys.exit(f"Unrecognised field shape: {name} = {expr}")
for need in ("int genLimit = FileFunctions.readFullIntBigEndian(data, 28)",
             "int codeTweaks = FileFunctions.readFullIntBigEndian(data, 32)",
             "LENGTH_OF_SETTINGS_DATA = 51"):
    assert need in src, need
misc = {m[2]: int(eval(m[1].replace("<<", "<<"))) for m in re.finditer(r"new MiscTweak\(([^,]+), \"(\w+)\"", _read(sys.argv[2], encoding="utf-8"))}
misc = {k: v for k, v in sorted(misc.items(), key=lambda kv: kv[1])}
_jdump({"fields": fields, "miscTweaks": misc, "lengthOfData": 51, "genLimitOffset": 28, "miscTweaksOffset": 32},
       sys.argv[3], indent=1)
print(len(fields), "fields")
