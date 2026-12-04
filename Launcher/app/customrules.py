"""The Custom ruleset: the owner picks exactly what the randomizer changes (random everything, or only starters, or
nothing at all) and plays with no Ironmon rules. Pick-and-play: the Play tab shows the options, the launcher turns
them into a Randomizer ZX settings string and launches it like any other ruleset.

How a Custom seed's settings are made
  * The base is the game's own Standard settings (the first randomizer pass), from the verified manifests. It
    carries everything the options here don't cover (the ROM name, generation updates, internal flags).
  * The picks (only the options listed in GROUPS) are written over it, bit for bit, using the byte layout in
    modules/rulesets/tools/zx_fields.json (read through that module's zxsettings.py, never edited here), and
    the string's checksum is recomputed. decode(encode(x)) == x for every shipped string (tests).
  * One randomizer pass. No 60% prereq, no patches (Custom has no Ironmon legality to keep).

Picks are stored per run ("emerald-custom", "emerald-custom@r4k2q") in data/custom_rules.json, so every Custom run
keeps its own choices, seeds, saves and attempt count. Presets are named sets of picks that work for any game.
"Run ends when" (whole party or lead faints) is part of the picks: it sets the tracker's game-over condition."""
import base64
import copy
import importlib.util
import json
import os
import struct
import threading
import zlib

from . import catalog

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ZX_TOOLS = os.path.join(ROOT, "modules", "rulesets", "tools", "zxsettings.py")
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
STORE = os.path.join(DATA, "custom_rules.json")
_lock = threading.RLock()
_zx = None

NAME, DESC = "Custom", "Pick exactly what the randomizer changes. No Ironmon rules."
ALL, G2UP, G3 = (1, 2, 3), (2, 3), (3,)


def zx():
    """modules/rulesets/tools/zxsettings.py (owned by the rulesets module; only read here)."""
    global _zx
    if _zx is None:
        spec = importlib.util.spec_from_file_location("ironmon_zxsettings", ZX_TOOLS)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _zx = mod
    return _zx


# ---------------------------------------------------------------- the options
# A group is one card on the Play tab: an optional main dropdown ("mode", the field that says whether that part is
# randomized and how) and details (smaller switches and dropdowns, shown in the card's Details). `gens` says where an
# option exists; elsewhere it's hidden and the base's value is kept.
def _e(field, label, values, gens=ALL, help=""):
    return {"field": field, "label": label, "kind": "enum", "values": values, "gens": list(gens), "help": help}


def _b(field, label, gens=ALL, help=""):
    return {"field": field, "label": label, "kind": "bool", "gens": list(gens), "help": help}


def _i(field, label, choices, gens=ALL, needs=None, help=""):
    return {"field": field, "label": label, "kind": "int", "choices": choices, "gens": list(gens), "needs": needs,
            "help": help}


def _lv(field, label, gens=ALL):
    """A level boost: one dropdown over the pair (<x>LevelsModified, <x>LevelModifier) ZX stores it as."""
    return {"field": field, "label": label, "kind": "level", "choices": [-50, -25, 0, 10, 25, 50, 75], "gens": list(gens)}


UNCH = ("UNCHANGED", "Unchanged")
GROUPS = [
    {"id": "starters", "label": "Starters", "mode": _e("startersMod", "Starters", [
        UNCH, ("COMPLETELY_RANDOM", "Random"), ("RANDOM_WITH_TWO_EVOLUTIONS", "Random, from 3-stage lines")]),
     "details": [_b("randomizeStartersHeldItems", "Random held items", G2UP),
                 _b("banBadRandomStarterHeldItems", "No useless held items", G2UP)]},
    {"id": "wild", "label": "Wild Pokemon", "mode": _e("wildPokemonMod", "Wild Pokemon", [
        UNCH, ("RANDOM", "Random, every slot"), ("AREA_MAPPING", "Random per area"),
        ("GLOBAL_MAPPING", "Each species swapped everywhere")]),
     "details": [_e("wildPokemonRestrictionMod", "Limits", [("NONE", "None"), ("SIMILAR_STRENGTH", "Similar strength"),
                                                            ("CATCH_EM_ALL", "Catch 'em all"),
                                                            ("TYPE_THEME_AREAS", "Type-themed areas")]),
                 _b("blockWildLegendaries", "No legendaries"),
                 _b("useMinimumCatchRate", "Easier catching"),
                 _b("randomizeWildPokemonHeldItems", "Random held items", G2UP),
                 _lv("wild", "Wild levels")]},
    {"id": "trainers", "label": "Trainers", "mode": _e("trainersMod", "Trainers' Pokemon", [
        UNCH, ("RANDOM", "Random"), ("DISTRIBUTED", "Random, spread evenly"),
        ("MAINPLAYTHROUGH", "Random, story species"), ("TYPE_THEMED", "Type-themed"),
        ("TYPE_THEMED_ELITE4_GYMS", "Type-themed gyms and Elite Four")]),
     "details": [_b("trainersUsePokemonOfSimilarStrength", "Similar strength"),
                 _b("rivalCarriesStarterThroughout", "Rival keeps their starter"),
                 _b("trainersBlockLegendaries", "No legendaries"),
                 _b("trainersForceFullyEvolved", "Fully evolved late game"),
                 _i("trainersForceFullyEvolvedLevel", "Fully evolved from level", [30, 35, 40, 45, 50, 55, 60, 65],
                    needs="trainersForceFullyEvolved"),
                 _b("betterTrainerMovesets", "Smarter movesets", G3),
                 _b("randomizeTrainerNames", "Random names"),
                 _b("randomizeTrainerClassNames", "Random class names"),
                 _lv("trainers", "Trainer levels")]},
    {"id": "stats", "label": "Base stats", "mode": _e("baseStatisticsMod", "Base stats", [
        UNCH, ("SHUFFLE", "Shuffled per Pokemon"), ("RANDOM", "Random")]),
     "details": [_b("baseStatsFollowEvolutions", "Follow evolutions"),
                 _b("standardizeEXPCurves", "Same EXP curve for everyone")]},
    {"id": "types", "label": "Types", "mode": _e("typesMod", "Types", [
        UNCH, ("RANDOM_FOLLOW_EVOLUTIONS", "Random, kept through evolutions"), ("COMPLETELY_RANDOM", "Random")]),
     "details": [_b("dualTypeOnly", "Always two types")]},
    {"id": "abilities", "label": "Abilities", "gens": [3], "mode": _e("abilitiesMod", "Abilities", [
        UNCH, ("RANDOMIZE", "Random")], G3),
     "details": [_b("abilitiesFollowEvolutions", "Follow evolutions", G3),
                 _b("allowWonderGuard", "Allow Wonder Guard", G3),
                 _b("banTrappingAbilities", "No trapping abilities", G3),
                 _b("banNegativeAbilities", "No harmful abilities", G3),
                 _b("banBadAbilities", "No useless abilities", G3)]},
    {"id": "evolutions", "label": "Evolutions", "mode": _e("evolutionsMod", "Evolutions", [
        UNCH, ("RANDOM", "Random"), ("RANDOM_EVERY_LEVEL", "Random, evolve every level")]),
     "details": [_b("evosSimilarStrength", "Similar strength"),
                 _b("evosSameTyping", "Keep a shared type"),
                 _b("evosMaxThreeStages", "At most three stages"),
                 _b("evosForceChange", "Always change"),
                 _b("changeImpossibleEvolutions", "Trade evolutions by level"),
                 _b("makeEvolutionsEasier", "Evolve earlier"),
                 _b("removeTimeBasedEvolutions", "No day/night evolutions", G2UP)]},
    {"id": "moves", "label": "Movesets", "mode": _e("movesetsMod", "Level-up moves", [
        UNCH, ("RANDOM_PREFER_SAME_TYPE", "Random, prefer own type"), ("COMPLETELY_RANDOM", "Random"),
        ("METRONOME_ONLY", "Metronome only")]),
     "details": [_b("startWithGuaranteedMoves", "Start with several moves"),
                 _i("guaranteedMoveCount", "How many", [2, 3, 4], needs="startWithGuaranteedMoves"),
                 _b("movesetsForceGoodDamaging", "Enough damaging moves"),
                 _i("movesetsGoodDamagingPercent", "Damaging moves at least (%)", [20, 40, 50, 60, 80, 100],
                    needs="movesetsForceGoodDamaging"),
                 _b("blockBrokenMovesetMoves", "No game-breaking moves")]},
    {"id": "tms", "label": "TMs and HMs", "mode": _e("tmsMod", "TM moves", [UNCH, ("RANDOM", "Random")]),
     "details": [_e("tmsHmsCompatibilityMod", "Who can learn them", [
         UNCH, ("RANDOM_PREFER_TYPE", "Random, prefer own type"), ("COMPLETELY_RANDOM", "Random"), ("FULL", "Everyone")]),
                 _b("keepFieldMoveTMs", "Keep field-move TMs"),
                 _b("fullHMCompat", "Everyone learns HMs")]},
    # Crystal has three move tutors (Gold and Silver none): "games" adds games outside "gens" (QA C1)
    {"id": "tutors", "label": "Move tutors", "gens": [3], "games": ["crystal"],
     "mode": dict(_e("moveTutorMovesMod", "Tutor moves", [UNCH, ("RANDOM", "Random")], G3), games=["crystal"]),
     "details": [dict(_e("moveTutorsCompatibilityMod", "Who can learn them", [
         UNCH, ("RANDOM_PREFER_TYPE", "Random, prefer own type"), ("COMPLETELY_RANDOM", "Random"), ("FULL", "Everyone")],
         G3), games=["crystal"]),
                 dict(_b("keepFieldMoveTutors", "Keep field-move tutors", G3), games=["crystal"])]},
    {"id": "movedata", "label": "Move stats", "mode": None,
     "details": [_b("randomizeMovePowers", "Random power"), _b("randomizeMoveAccuracies", "Random accuracy"),
                 _b("randomizeMovePPs", "Random PP"), _b("randomizeMoveTypes", "Random types")]},
    {"id": "items", "label": "Items", "mode": _e("fieldItemsMod", "Items on the ground", [
        UNCH, ("SHUFFLE", "Shuffled"), ("RANDOM", "Random"), ("RANDOM_EVEN", "Random, spread evenly")]),
     "details": [_b("banBadRandomFieldItems", "No useless items"),
                 _e("shopItemsMod", "Shops", [UNCH, ("SHUFFLE", "Shuffled"), ("RANDOM", "Random")], G3),
                 _e("pickupItemsMod", "Pickup items", [UNCH, ("RANDOM", "Random")], G3)]},
    {"id": "statics", "label": "Gifts, legendaries, trades", "mode": _e("staticPokemonMod", "Gift and static Pokemon", [
        UNCH, ("RANDOM_MATCHING", "Random, legendary for legendary"), ("COMPLETELY_RANDOM", "Random"),
        ("SIMILAR_STRENGTH", "Random, similar strength")]),
     "details": [_e("inGameTradesMod", "In-game trades", [UNCH, ("RANDOMIZE_GIVEN", "Random Pokemon you get"),
                                                          ("RANDOMIZE_GIVEN_AND_REQUESTED", "Random both ways")])]},
]
FIELDS = {o["field"]: o for g in GROUPS for o in ([g["mode"]] if g["mode"] else []) + g["details"]}
TWEAK_LABELS = {"fastestText": "Fastest text", "runningShoes": "Running shoes from the start",
                "runWithoutRunningShoes": "Run anywhere", "pcPotion": "Potion in the PC", "nationalDex": "National Dex",
                "luckyEgg": "Lucky Egg", "catchingTutorial": "Catching tutorial", "pikachuEvo": "Pikachu can evolve",
                "fasterHpAndExpBars": "Faster HP and EXP bars", "critRateFix": "Fixed critical hit rate",
                "nerfXAcc": "Weaker X Accuracy", "bwPatch": "Black and white Gen 1 colours",
                "typeEffectiveness": "Modern type chart", "forceChallengeMode": "Challenge mode",
                "lowerCaseNames": "Lower-case names", "balanceStaticLevels": "Balanced gift Pokemon levels", "disableLowHpMusic": "No low-HP beeping"}
GAME_OVER = [("party", "Whole party faints"), ("lead", "Lead Pokemon faints (Ironmon)")]


def _gen(game_id):
    return catalog.GAME[game_id]["gen"]


def _shown(item, game_id):
    """Is this card or option offered for this game? Its generation is in "gens", or the game is in "games"."""
    return _gen(game_id) in item.get("gens", ALL) or game_id in item.get("games", ())


def base_string(game_id):
    """The game's Standard settings (its first randomizer pass): what every Custom pick is written over."""
    r = catalog.ruleset(game_id, "standard")
    if not r or not r.get("steps"):
        raise catalog.ManifestMissing(f"No Standard settings for {catalog.GAME[game_id]['name']} to build Custom on.")
    return r["steps"][0]


def tweaks_for(game_id):
    """The quality-of-life tweaks offered for a game: the ones its generation's Standard settings use (so the
    randomizer is known to support them there) plus fastest text."""
    names = []
    for g in catalog.GAMES:
        if g["gen"] != _gen(game_id):
            continue
        try:
            names += zx().decode(base_string(g["id"]))["miscTweaks"]
        except Exception:
            pass
    if game_id != "yellow":
        names = [n for n in names if n != "pikachuEvo"]
    out = ["fastestText"] + [n for n in names if n != "fastestText"]
    return [n for i, n in enumerate(out) if n not in out[:i] and n in zx().LAYOUT["miscTweaks"]]


# ---------------------------------------------------------------- picks <-> settings values
def ironmon_picks(game_id):
    """The game's Standard settings as picks (a starting point that plays like a normal Ironmon seed)."""
    d = zx().decode(base_string(game_id))
    p = {f: d[f] for f in FIELDS if f in d and FIELDS[f]["kind"] != "level"}
    for f, o in FIELDS.items():  # an unused number (its switch off) may sit outside the dropdown: take the nearest
        if o["kind"] == "int" and p.get(f) not in o["choices"]:
            p[f] = min(o["choices"], key=lambda c: abs(c - int(p.get(f) or 0)))
    for key, flag, mod in (("trainers", "trainersLevelModified", "trainersLevelModifier"),
                           ("wild", "wildLevelsModified", "wildLevelModifier")):
        p["_level_" + key] = d[mod] if d[flag] else 0
    p["_tweaks"] = [t for t in d["miscTweaks"] if t in tweaks_for(game_id)]
    p["_gameOver"] = "lead"
    return p


def _picks_with(mode_pick, bools, extra):
    p = {}
    for g in GROUPS:
        if g["mode"]:
            vals = [v for v, _ in g["mode"]["values"]]
            p[g["mode"]["field"]] = mode_pick(g["id"], vals)
        for o in g["details"]:
            if o["kind"] == "bool":
                p[o["field"]] = bools(o["field"])
            elif o["kind"] == "enum":
                p[o["field"]] = o["values"][0][0]
            elif o["kind"] == "int":
                p[o["field"]] = o["choices"][0]
            elif o["kind"] == "level":
                p["_level_" + o["field"]] = 0
    p.update(extra)
    return p


EVERYTHING_MODE = {"starters": "COMPLETELY_RANDOM", "wild": "RANDOM", "trainers": "RANDOM", "stats": "RANDOM",
                   "types": "COMPLETELY_RANDOM", "abilities": "RANDOMIZE", "evolutions": "RANDOM",
                   "moves": "COMPLETELY_RANDOM", "tms": "RANDOM", "tutors": "RANDOM", "items": "RANDOM",
                   "statics": "COMPLETELY_RANDOM"}
EVERYTHING_ON = {"randomizeStartersHeldItems", "randomizeWildPokemonHeldItems", "randomizeTrainerNames",
                 "randomizeTrainerClassNames", "randomizeMovePowers", "randomizeMoveAccuracies", "randomizeMovePPs",
                 "randomizeMoveTypes", "startWithGuaranteedMoves", "changeImpossibleEvolutions",
                 "removeTimeBasedEvolutions", "banBadRandomFieldItems", "banBadRandomStarterHeldItems",
                 "blockBrokenMovesetMoves"}


def builtin_presets(game_id):
    """[(id, name, picks)]: the game's Ironmon Standard picks, everything random, nothing random."""
    everything = _picks_with(lambda gid, vals: EVERYTHING_MODE.get(gid, vals[-1]), lambda f: f in EVERYTHING_ON,
                             {"tmsHmsCompatibilityMod": "COMPLETELY_RANDOM", "moveTutorsCompatibilityMod": "COMPLETELY_RANDOM",
                              "shopItemsMod": "RANDOM", "pickupItemsMod": "RANDOM",
                              "inGameTradesMod": "RANDOMIZE_GIVEN_AND_REQUESTED", "guaranteedMoveCount": 4,
                              "trainersForceFullyEvolvedLevel": 40, "movesetsGoodDamagingPercent": 50,
                              "_tweaks": ["fastestText"], "_gameOver": "party"})
    nothing = _picks_with(lambda gid, vals: "UNCHANGED", lambda f: False,
                          {"trainersForceFullyEvolvedLevel": 40, "movesetsGoodDamagingPercent": 50,
                           "_tweaks": ["fastestText"], "_gameOver": "party"})
    return [("everything", "Random everything", everything), ("ironmon", ironmon_preset_name(game_id), ironmon_picks(game_id)),
            ("nothing", "Nothing random", nothing)]


def ironmon_preset_name(game_id):
    """'Like Ironmon Standard', unless that game's Standard is more than the one randomizer pass Custom makes (QA C2:
    Gen 1 adds a slow-curve second pass, Crystal the pseudo-fluctuating patch). Then the name says what's missing."""
    try:
        r = catalog.ruleset(game_id, "standard") or {}
    except Exception:
        r = {}
    extra = []
    if len(r.get("steps") or []) > 1:
        extra.append("no second pass")
    if r.get("patches"):
        extra.append("no patches")
    return "Like Ironmon Standard" + (" (main pass only)" if extra else "")


def clean(picks, game_id):
    """Only known options with allowed values; anything missing comes from the default. Raises ValueError on junk."""
    if not isinstance(picks, dict):
        raise ValueError("The picks must be a set of options.")
    out = default_picks(game_id)
    for k, v in picks.items():
        if k == "_tweaks":
            if not isinstance(v, list):
                raise ValueError("_tweaks must be a list.")
            out[k] = [t for t in v if t in zx().LAYOUT["miscTweaks"]]
        elif k == "_gameOver":
            if v not in dict(GAME_OVER):
                raise ValueError("Run ends when: 'party' or 'lead'.")
            out[k] = v
        elif k.startswith("_level_"):
            o = FIELDS.get(k[7:])
            if not o or o["kind"] != "level" or not isinstance(v, int) or isinstance(v, bool) or not -50 <= v <= 77:
                raise ValueError(f"{k}: a level change from -50 to 77 (%).")
            out[k] = v
        elif k in FIELDS:
            o = FIELDS[k]
            if o["kind"] == "bool":
                if not isinstance(v, bool):
                    raise ValueError(f"{o['label']}: on or off.")
            elif o["kind"] == "enum":
                if v not in [x for x, _ in o["values"]]:
                    raise ValueError(f"{o['label']}: not one of the choices.")
            elif o["kind"] == "int":
                if not isinstance(v, int) or isinstance(v, bool) or v not in o["choices"]:
                    raise ValueError(f"{o['label']}: not one of the choices.")
            out[k] = v
        # anything else (old or unknown keys) is dropped
    return out


def default_picks(game_id):
    """'Random everything' (the owner's example: random everything, no Ironmon rules)."""
    return copy.deepcopy(next(p for i, _, p in builtin_presets(game_id) if i == "everything"))


# ---------------------------------------------------------------- the encoder (inverse of zxsettings.decode)
def _setbit(data, byte, bit, on):
    if on:
        data[byte] |= 1 << bit
    else:
        data[byte] &= ~(1 << bit) & 0xFF


def encode(base, values):
    """`base` (a settings string) with `values` ({field: value}, decode's names and kinds, plus 'miscTweaks')
    written over it. Returns a new settings string with a valid checksum."""
    z = zx()
    version, b64 = z.split(base)
    data = bytearray(z.body_bytes(b64))
    z.check(bytes(data))
    by_name = {f["name"]: f for f in z.LAYOUT["fields"]}
    for name, v in values.items():
        if name == "miscTweaks":
            bits = 0
            for t in v:
                bits |= z.LAYOUT["miscTweaks"][t]
            off = z.LAYOUT["miscTweaksOffset"]
            data[off:off + 4] = struct.pack(">i", bits)
            continue
        f = by_name[name]
        k = f["kind"]
        if k == "bool":
            _setbit(data, f["byte"], f["bit"], bool(v))
        elif k == "enum":
            idx = f["values"].index(v)
            for i, b in enumerate(f["bits"]):
                _setbit(data, f["byte"], b, i == idx)
        elif k == "enumflags":
            idx = f["values"].index(v)
            for i, (by, bi) in enumerate(f["refs"]):
                _setbit(data, by, bi, i == idx)
        elif k == "int":
            raw = int(v) - f["add"]
            if raw < 0 or (raw << f["shift"]) & ~f["mask"] & 0xFF:
                raise ValueError(f"{name}: {v} doesn't fit")
            data[f["byte"]] = (data[f["byte"]] & ~f["mask"] & 0xFF) | ((raw << f["shift"]) & f["mask"])
        elif k == "expcurve":
            data[f["byte"]] = {n: i for i, n in z.EXP_CURVES.items()}[v]
        elif k == "starters":
            for o, sp in zip(f["offsets"], v):
                data[o:o + 2] = struct.pack("<H", int(sp) - 1)
        else:
            raise ValueError(f"can't write {k} fields")
    data[-8:-4] = struct.pack(">I", zlib.crc32(bytes(data[:-8])) & 0xFFFFFFFF)
    out = f"{version:03d}{base64.b64encode(bytes(data)).decode('ascii')}"
    z.check(z.body_bytes(out[3:]))
    return out


def settings_values(game_id, picks):
    """The picks as decode-style values for this game (options it doesn't have are left as the base has them)."""
    vals = {}
    for f, o in FIELDS.items():
        group = next(g for g in GROUPS if g["mode"] is o or o in g["details"])
        if not (_shown(o, game_id) and _shown(group, game_id)):
            # not offered for this game: a "random" left over from the Standard base string must not sneak in
            # (QA C1: Crystal's tutors stayed RANDOM under "Nothing random")
            if o["kind"] == "enum" and "UNCHANGED" in [v for v, _ in o["values"]]:
                vals[f] = "UNCHANGED"
            continue
        if o["kind"] == "level":
            pct = int(picks.get("_level_" + f, 0))
            flag, mod = ("trainersLevelModified", "trainersLevelModifier") if f == "trainers" else \
                ("wildLevelsModified", "wildLevelModifier")
            vals[flag], vals[mod] = pct != 0, pct if pct else 0
        elif f in picks:
            vals[f] = picks[f]
    offered = set(tweaks_for(game_id))
    base = zx().decode(base_string(game_id))
    keep = [t for t in base["miscTweaks"] if t not in offered]  # tweaks the options don't show stay as they were
    vals["miscTweaks"] = keep + [t for t in picks.get("_tweaks", []) if t in offered]
    return vals


def build(game_id, picks):
    return encode(base_string(game_id), settings_values(game_id, clean(picks, game_id)))


# ---------------------------------------------------------------- storage
def _load():
    try:
        with open(STORE, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            d.setdefault("picks", {})
            d.setdefault("presets", {})
            d.setdefault("setups", {})
            return d
    except (OSError, ValueError):
        pass
    return {"version": 1, "picks": {}, "presets": {}, "setups": {}, "last": None}


def _save(d):
    os.makedirs(DATA, exist_ok=True)
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, STORE)


def picks_for(game_id, rs_id):
    """This run's picks: saved ones, else the last picks used anywhere, else 'Random everything'."""
    with _lock:
        d = _load()
        p = d["picks"].get(catalog.profile_id(game_id, rs_id)) or d.get("last") or {}
    try:
        return clean(p, game_id)
    except ValueError:
        return default_picks(game_id)


def save_picks(game_id, rs_id, picks):
    p = clean(picks, game_id)
    build(game_id, p)  # refuse picks that can't make a settings string
    with _lock:
        d = _load()
        locked = d["setups"].get(catalog.profile_id(game_id, rs_id))
        if locked and locked["id"] != setup_id(p):
            raise SetupLocked(f"This run already uses the setup \"{locked['label']}\". To randomize something "
                              "else, start a new run: each Custom setup keeps its own runs, attempts and records.")
        d["picks"][catalog.profile_id(game_id, rs_id)] = p
        d["last"] = p
        _save(d)
    return p


def presets(game_id):
    with _lock:
        user = _load()["presets"]
    out = [{"id": i, "name": n, "builtin": True, "picks": p} for i, n, p in builtin_presets(game_id)]
    for name, p in sorted(user.items(), key=lambda kv: kv[0].lower()):
        try:
            out.append({"id": "user:" + name, "name": name, "builtin": False, "picks": clean(p, game_id)})
        except ValueError:
            pass
    return out


def save_preset(name, picks, game_id):
    name = " ".join(str(name or "").split())[:40]
    if not name:
        raise ValueError("Give the preset a name.")
    p = clean(picks, game_id)
    with _lock:
        d = _load()
        d["presets"][name] = p
        _save(d)
    return name


def delete_preset(name):
    """By name, or by the id the presets list gives ("user:<name>")."""
    name = str(name)
    with _lock:
        d = _load()
        if name not in d["presets"] and name.startswith("user:"):
            name = name[len("user:"):]
        if d["presets"].pop(name, None) is None:
            raise ValueError(f"No preset called '{name}'.")
        _save(d)


# ---------------------------------------------------------------- what the launcher uses
def recipe(game_id, rs_id):
    """The catalog's recipe for game + custom (+ run): one randomizer pass of the picks, no prereq, no patches."""
    picks = picks_for(game_id, rs_id)
    return {"id": "custom", "name": NAME, "desc": DESC, "steps": [build(game_id, picks)], "prereq": None,
            "patches": [], "status": "custom", "notes": [summary(game_id, picks)], "custom": True,
            "gameOver": "LeadPokemonFaints" if picks.get("_gameOver") == "lead" else "EntirePartyFaints"}


def summary(game_id, picks):
    """One line for the Play tab: what's random in these picks."""
    on = []
    for g in GROUPS:
        if not _shown(g, game_id):
            continue
        if g["mode"] and picks.get(g["mode"]["field"], "UNCHANGED") != "UNCHANGED":
            on.append(g["label"].lower())
        elif not g["mode"] and any(picks.get(o["field"]) for o in g["details"]):
            on.append(g["label"].lower())
    end = "the whole party faints" if picks.get("_gameOver") != "lead" else "the lead faints"
    what = ("Random: " + ", ".join(on) + ".") if on else "Nothing randomized."
    return f"{what} The run ends when {end}."


def options(game_id):
    """The option list for the Play tab, for this game's generation."""
    def keep(o):
        return _shown(o, game_id)

    groups = []
    for g in GROUPS:
        if not _shown(g, game_id):
            continue
        groups.append({"id": g["id"], "label": g["label"],
                       "mode": ({**g["mode"], "values": [{"v": v, "label": l} for v, l in g["mode"]["values"]]}
                                if g["mode"] else None),
                       "details": [({**o, "values": [{"v": v, "label": l} for v, l in o["values"]]}
                                    if o["kind"] == "enum" else dict(o)) for o in g["details"] if keep(o)]})
    return {"groups": groups, "tweaks": [{"id": t, "label": TWEAK_LABELS.get(t, t)} for t in tweaks_for(game_id)],
            "gameOver": [{"v": v, "label": l} for v, l in GAME_OVER]}


# ---------------------------------------------------------------- setups: runs grouped by the picks they started with
# the owner (2026-12-04): Custom runs are sorted by the setup they started with, not lumped together. A run's picks
# are locked the first time it's played (lock()); its attempts carry {"id", "label"} of that setup, and the log,
# stats, PBs and runs list group by it. A different setup means a new run.
class SetupLocked(ValueError):
    pass


def setup_id(picks):
    import hashlib
    return "s" + hashlib.sha1(json.dumps(picks, sort_keys=True).encode()).hexdigest()[:6]


def setup_label(game_id, picks):
    """The preset these picks are (its name), or a short "Random: starters, wild + 3 more"."""
    for x in presets(game_id):
        if x["picks"] == picks:
            return x["name"]
    on = [g["label"] for g in GROUPS if _shown(g, game_id) and (
        (g["mode"] and picks.get(g["mode"]["field"], "UNCHANGED") != "UNCHANGED")
        or (not g["mode"] and any(picks.get(o["field"]) for o in g["details"])))]
    if not on:
        return "Nothing random"
    return "Random " + ", ".join(on[:2]).lower() + (f" + {len(on) - 2} more" if len(on) > 2 else "")


def setup_for(game_id, rs_id):
    """{"id", "label", "picks", "t"} this run is locked to, or None if it hasn't been played yet."""
    with _lock:
        return _load()["setups"].get(catalog.profile_id(game_id, rs_id))


def lock(game_id, rs_id):
    """Locks this run to its current picks (first launch). Returns its setup."""
    with _lock:
        d = _load()
        pid = catalog.profile_id(game_id, rs_id)
        if pid not in d["setups"]:
            p = picks_for(game_id, rs_id)
            d["picks"][pid] = p
            d["setups"][pid] = {"id": setup_id(p), "label": setup_label(game_id, p), "picks": p,
                                "t": int(__import__("time").time())}
            _save(d)
        return d["setups"][pid]


def setup_brief(game_id, rs_id):
    """What an attempt records: {"id", "label"} of the run's setup (locked, else its current picks)."""
    s = setup_for(game_id, rs_id)
    if s:
        return {"id": s["id"], "label": s["label"]}
    p = picks_for(game_id, rs_id)
    return {"id": setup_id(p), "label": setup_label(game_id, p)}
