"""Static check that each Gen 3 settings file applies fully to every supported ROM version.

Reads gen3_offsets.ini out of the installed PokeRandoZX.jar and mirrors Gen3RomHandler
.miscTweaksAvailable() (ZX 4.6.1); all other Settings.tweakForRom() changes cannot trigger in
Gen 3 (starter held items and 4 starting moves are always supported, no gen restrictions are set,
trainersMod is RANDOM not MAINPLAYTHROUGH). Writes validation/compat.json.
"""
import json, os, re, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import zxsettings as zx


def _read(path, mode="r", **kw):
    with open(path, mode, **kw) as f:
        return f.read()


def _jload(path, **kw):
    with open(path, **kw) as f:
        return json.load(f)


def _jdump(obj, path, mode="w", indent=None, **kw):
    with open(path, mode, **kw) as f:
        json.dump(obj, f, indent=indent)
M = _jload(os.path.join(ROOT, "manifest.json"), encoding="utf-8")
jar = os.path.normpath(os.path.join(ROOT, M["randomizer"]["jar"]))
ini = zipfile.ZipFile(jar).read("com/dabomstew/pkrandom/config/gen3_offsets.ini").decode("utf-8", "replace")
entries, cur = {}, None
for line in ini.splitlines():
    line = line.split("//")[0].strip()
    if m := re.fullmatch(r"\[(.+)\]", line): cur = entries.setdefault(m[1], {})
    elif cur is not None and "=" in line:
        k, v = line.split("=", 1); cur.setdefault(k.strip(), v.strip())
def get(name, key, depth=0):
    e = entries[name]
    if key in e: return e[key]
    return get(e["CopyFrom"], key, depth + 1) if "CopyFrom" in e and depth < 5 else None
def num(v):
    try: return int(v, 0)
    except (TypeError, ValueError): return 0
def available(name):
    a = {"lowerCaseNames", "nationalDex", "typeEffectiveness", "luckyEgg", "runWithoutRunningShoes"}
    if num(get(name, "RunIndoorsTweakOffset")) > 0: a.add("runningShoes")
    if num(get(name, "TextSpeedValuesOffset")) > 0 or get(name, "InstantTextTweak"): a.add("fastestText")
    if num(get(name, "CatchingTutorialOpponentMonOffset")) > 0 or num(get(name, "CatchingTutorialPlayerMonOffset")) > 0: a.add("catchingTutorial")
    if num(get(name, "PCPotionOffset")) != 0: a.add("pcPotion")
    if get(name, "Game", ) and get(name, "Game")[:3] in ("BPR", "BPG"): a.add("balanceStaticLevels")
    return a
out, problems = {}, 0
for gid, g in M["games"].items():
    for name in entries:
        if get(name, "Game") != g["rom_code"] or num(get(name, "Version")) not in g["rom_versions"]: continue
        av = available(name)
        for key, f in M["settings_files"].items():
            if not key.startswith(g["family"] + "_"): continue
            tw = zx.decode(f["string"])["miscTweaks"]
            dropped = sorted(set(tw) - av)
            problems += bool(dropped)
            out.setdefault(gid, {}).setdefault(name, {})[key] = {"tweaks": tw, "dropped_by_randomizer": dropped}
_jdump({"checked_against": "gen3_offsets.ini in " + os.path.basename(jar), "games": out},
       os.path.join(ROOT, "validation", "compat.json"), indent=1)
for gid, v in out.items(): print(gid, list(v))
print("settings dropped on some ROM:", problems)
