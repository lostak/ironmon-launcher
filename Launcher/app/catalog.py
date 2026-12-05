"""Games and rulesets. The randomizer settings for each ruleset are read from the module manifests.

The strings there were checked against the official Ironmon settings gist:
https://gist.github.com/UTDZac/a147c497424dfbd537d8c4b0c22b5621
Each string is "<version><base64 body>"; the first 3 characters are the randomizer settings version.
"""
import json
import os

GIST_URL = "https://gist.github.com/UTDZac/a147c497424dfbd537d8c4b0c22b5621"
RULES_URL = "https://gist.github.com/valiant-code/adb18d248fa0fae7da6b639e2ee8f9c1"
SUPER_KAIZO_URL = "https://github.com/PyroMikeGit/SuperKaizoIronMON"

# ---------------------------------------------------------------- settings strings
# None are kept here: they come from the verified module manifests (modules/rulesets for Gen 3,
# modules/gen12 for Gen 1/2), so there is one copy of each string to check and update.

# ---------------------------------------------------------------- patches the user supplies
# The launcher never downloads anything. Drop the patch file into the game's ROM folder.
PATCHES = {
    "smart_ai": {
        "label": "Smart AI patch (.ips)",
        "keywords": ["smart"],
        "why": "Super Kaizo needs every trainer to have Smart AI.",
        "links": {
            "firered": "https://github.com/tom-overton/pokefirered/releases/tag/smart-ai-v2",
            "leafgreen": "https://github.com/tom-overton/pokefirered/releases/tag/smart-ai-v2",
            "emerald": "https://github.com/CyanSMP64/Emerald_Smart_AI/releases/tag/smart-ai",
        },
    },
    "pseudo_fluct": {
        "label": "Pseudo-Fluctuating growth patch (.bps)",
        "keywords": ["pseudo", "fluct"],
        "why": "Crystal needs this so Pokemon can't evolve into legendaries.",
        "links": {"crystal": "https://www.stealmylyrics.com/kaizo/patch/"},
    },
}

# ---------------------------------------------------------------- rulesets
RULESET_INFO = {
    "original": ("Original", "The unmodified game: no randomizer, no Ironmon rules."),
    "standard": ("Standard", "The base Ironmon rules."),
    "ultimate": ("Ultimate", "Standard plus dungeon, healing and item limits."),
    "kaizo": ("Kaizo", "The classic: one Pokemon, tough trainers, very limited healing."),
    "survival": ("Survival", "Kaizo variant with a few PC heals but harsher encounters."),
    "superkaizo": ("Super Kaizo", "Kaizo with Smart AI trainers, 6-mon gym leaders and a mid-game pivot."),
    "doubles": ("Kaizo Doubles", "Every trainer battle is a 2v2 double battle."),
    # unofficial (Corvimae/kaizo-ironmon-plus): shows for a game once modules/rulesets has "<game>-kaizoplus"
    "kaizoplus": ("Kaizo Ironmon+", "Unofficial: a party of 3, catch only at or below your level, any starter under 600 BST."),
    "custom": ("Custom", "Pick exactly what the randomizer changes. No Ironmon rules."),
}

# ---------------------------------------------------------------- games
# header: how to recognise the right ROM. GBA: 4-char game code at 0xAC. GB: title at 0x134.
GAMES = [
    {"id": "red", "name": "Red", "gen": 1, "family": "rby", "exts": [".gb"], "header": ("title", "POKEMON RED"),
     "note": "The gist recommends Yellow over Red/Blue (Brock is easier, later gyms tougher)."},
    {"id": "blue", "name": "Blue", "gen": 1, "family": "rby", "exts": [".gb"], "header": ("title", "POKEMON BLUE"),
     "note": "The gist recommends Yellow over Red/Blue (Brock is easier, later gyms tougher)."},
    {"id": "yellow", "name": "Yellow", "gen": 1, "family": "rby", "exts": [".gb", ".gbc"], "header": ("title", "POKEMON YELLOW"),
     "note": "Recommended Gen 1 game. Seeds are made in two randomizer passes, as the gist requires."},
    {"id": "gold", "name": "Gold", "gen": 2, "family": "gsc", "exts": [".gbc", ".gb"], "header": ("title", "POKEMON_GLD"),
     "note": "Unofficial: the gist says there's no growth patch for Gold/Silver yet, so seeds may not be fully Ironmon-legal."},
    {"id": "silver", "name": "Silver", "gen": 2, "family": "gsc", "exts": [".gbc", ".gb"], "header": ("title", "POKEMON_SLV"),
     "note": "Unofficial: the gist says there's no growth patch for Gold/Silver yet, so seeds may not be fully Ironmon-legal."},
    {"id": "crystal", "name": "Crystal", "gen": 2, "family": "gsc", "exts": [".gbc"], "header": ("title", "PM_CRYSTAL"),
     "patch": "pseudo_fluct"},
    {"id": "ruby", "name": "Ruby", "gen": 3, "family": "rse", "exts": [".gba"], "header": ("code", "AXV")},
    {"id": "sapphire", "name": "Sapphire", "gen": 3, "family": "rse", "exts": [".gba"], "header": ("code", "AXP")},
    {"id": "emerald", "name": "Emerald", "gen": 3, "family": "rse", "exts": [".gba"], "header": ("code", "BPE")},
    {"id": "firered", "name": "FireRed", "gen": 3, "family": "frlg", "exts": [".gba"], "header": ("code", "BPR")},
    {"id": "leafgreen", "name": "LeafGreen", "gen": 3, "family": "frlg", "exts": [".gba"], "header": ("code", "BPG")},
]
GAME = {g["id"]: g for g in GAMES}

GENERATIONS = {
    1: {"name": "Generation 1", "games": "Red, Blue, Yellow", "tracker": "Tracker: party, badges, bosses"},
    2: {"name": "Generation 2", "games": "Gold, Silver, Crystal", "tracker": "Tracker: party, badges, bosses"},
    3: {"name": "Generation 3", "games": "Ruby, Sapphire, Emerald, FireRed, LeafGreen", "tracker": "Full Ironmon Tracker"},
}


# ---------------------------------------------------------------- verified Gen 3 rulesets
# modules/rulesets/manifest.json holds settings strings checked against the official gist and the
# randomizer's own code, with the exact step order. When it's there, Gen 3 recipes come from it.
MANIFEST_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                             "modules", "rulesets", "manifest.json")


def _load_manifest():
    try:
        with open(MANIFEST_PATH, encoding="utf-8") as f:
            m = json.load(f)
        files = {v["file"]: v["string"] for v in m.get("settings_files", {}).values()}
        return {r["id"]: (r, files) for r in m.get("rulesets", [])}
    except (OSError, ValueError, KeyError):
        return {}


MANIFEST = _load_manifest()

# modules/gen12/manifest.json: Gen 1/2 rulesets, with the settings as the randomizer's own .rnqs files
GEN12_DIR = os.path.join(os.path.dirname(os.path.dirname(MANIFEST_PATH)), "gen12")
GEN12_MANIFEST_PATH = os.path.join(GEN12_DIR, "manifest.json")
GEN12_PATCHES = {"pseudo_fluct_crystal": "pseudo_fluct"}  # gen12 patch id -> PATCHES key


def read_rnqs(path):
    """The settings string stored in a randomizer .rnqs file (4-byte version, 4-byte length, text)."""
    import struct
    with open(path, "rb") as f:
        raw = f.read()
    version, n = struct.unpack(">ii", raw[:8])
    return f"{version}{raw[8:8 + n].decode('ascii')}"


def _load_gen12():
    try:
        with open(GEN12_MANIFEST_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


GEN12 = _load_gen12()


def _from_gen12(game_id, rs_id):
    r = ((GEN12.get("games") or {}).get(game_id) or {}).get("rulesets", {}).get(rs_id)
    if r is not None and rs_id == "original":
        return _original(r.get("notes"))
    if not r or not r.get("steps"):
        return None
    try:
        steps = [read_rnqs(os.path.join(GEN12_DIR, p)) for p in r["steps"]]
        prereq = read_rnqs(os.path.join(GEN12_DIR, r["source_settings"])) if r.get("source_settings") else None
    except (OSError, ValueError, Exception) as e:
        raise ManifestMissing(f"Can't read a Gen 1/2 settings file: {e}")
    name, desc = RULESET_INFO[rs_id]
    return {
        "id": rs_id, "name": name, "desc": desc, "steps": steps, "prereq": prereq,
        "patches": [GEN12_PATCHES.get(p, p) for p in r.get("patches") or []],
        "status": "official" if r.get("official") else "unofficial", "notes": r.get("notes") or [],
    }


def _original(notes=None):
    """The Original ruleset: the ROM exactly as it is. No steps (nothing to randomize), no prereq, no patches."""
    name, desc = RULESET_INFO["original"]
    return {"id": "original", "name": name, "desc": desc, "steps": [], "prereq": None, "patches": [],
            "status": "vanilla", "notes": notes or [], "vanilla": True}


def is_original(rs_id):
    return rs_id == "original"


def _from_manifest(game_id, rs_id):
    entry = MANIFEST.get(f"{game_id}-{rs_id}")
    if not entry:
        return None
    r, files = entry
    if rs_id == "original" or r.get("vanilla"):
        return _original(r.get("notes"))
    if r.get("status") == "unsupported" or not r.get("steps"):
        return False
    steps = r["steps"]
    final = [st for st in steps if st.get("output") == "attempt_rom"]
    prereq = [st for st in steps if st.get("kind") == "randomize" and st.get("output") == "source_rom"]
    if not final or final[0]["settings"] not in files:
        return None
    g = GAME[game_id]
    patches = [p for p in [g.get("patch")] if p]
    if any(st.get("kind") == "patch" for st in steps):
        patches.append("smart_ai")
    name, desc = RULESET_INFO[rs_id]
    return {
        "id": rs_id, "name": name, "desc": desc,
        "steps": [files[final[0]["settings"]]],
        "prereq": files.get(prereq[0]["settings"]) if prereq else None,
        "patches": patches, "status": r.get("status"), "notes": r.get("notes") or [],
    }


class ManifestMissing(RuntimeError):
    """A module manifest the catalog needs is missing or unreadable."""


# ---------------------------------------------------------------- runs (parallel runs, SAVES.md part 2)
# A run is one game + ruleset save slot. The default run of each pair is the ruleset id itself ("kaizo"), with the
# names it always had. Extra runs are "<ruleset>@<run id>" ("kaizo@r4k2q"): that qualified id flows through the
# launcher unchanged, and every name derived from it (ROM, save, attempts file, tracker notes, profile) is its own.
def base_ruleset(rs_id):
    """'kaizo@r4k2q' -> 'kaizo' (a plain ruleset id comes back as is)."""
    return str(rs_id).split("@", 1)[0]


def run_of(rs_id):
    """'kaizo@r4k2q' -> 'r4k2q'; None for the default run."""
    parts = str(rs_id).split("@", 1)
    return parts[1] if len(parts) == 2 and parts[1] else None


def with_run(rs_id, run_id):
    return f"{base_ruleset(rs_id)}@{run_id}" if run_id else base_ruleset(rs_id)


def ruleset_name(rs_id):
    return (RULESET_INFO.get(base_ruleset(rs_id)) or (base_ruleset(rs_id),))[0]


def ruleset(game_id, rs_id):
    """Resolved recipe for one game + ruleset, or None if that combination doesn't exist.
    Raises ManifestMissing when the manifest for the game's generation can't be read: playing with
    out-of-date settings silently would be worse than saying so. A run-qualified id gets its ruleset's recipe."""
    full, rs_id = rs_id, base_ruleset(rs_id)
    g = GAME[game_id]
    if rs_id not in RULESET_INFO:
        return None
    if rs_id == "custom":  # built from the run's own picks (customrules.py), on the game's Standard settings
        from . import customrules
        return customrules.recipe(game_id, full)
    if g["gen"] == 3:
        if not MANIFEST:
            raise ManifestMissing(f"Can't read {MANIFEST_PATH}")
        r = _from_manifest(game_id, rs_id) or None
        if r and MANIFEST.get(f"{game_id}-{rs_id}", ({},))[0].get("variants"):  # Kaizo Ironmon+ Touring / Minus
            from . import variants
            r = variants.apply(game_id, full, r, MANIFEST[f"{game_id}-{rs_id}"][1])
        return r
    if not GEN12:
        raise ManifestMissing(f"Can't read {GEN12_MANIFEST_PATH}")
    return _from_gen12(game_id, rs_id)


def rulesets_for(game_id):
    out = []
    for rs_id in RULESET_INFO:
        try:
            r = ruleset(game_id, rs_id)
        except ManifestMissing:
            r = None
        if r:
            out.append(r)
    return out


def profile_id(game_id, rs_id):
    return f"{game_id}-{rs_id}"


def profile_name(game_id, rs_id):
    """Human name; also the stem of the settings file and the generated ROM. Extra runs add ' run-<id>'."""
    run = run_of(rs_id)
    return f"{GAME[game_id]['name']} {ruleset_name(rs_id)}" + (f" run-{run}" if run else "")


# Emerald Kaizo keeps the file names of the setup that existed before the launcher, so the
# attempt count, current seed, save file and tracker notes all carry over.
LEGACY_STEMS = {"emerald-kaizo": "RSE Kaizo"}


def file_stem(game_id, rs_id):
    """Stem of the settings file, generated ROM, attempts counter and tracker notes."""
    return LEGACY_STEMS.get(profile_id(game_id, rs_id), profile_name(game_id, rs_id))


def split_profile(pid):
    """'emerald-kaizo' -> ('emerald', 'kaizo'); a run's 'emerald-kaizo@r4k2q' -> ('emerald', 'kaizo@r4k2q')."""
    game_id, rs_id = pid.split("-", 1)
    return game_id, rs_id


def win_condition(game_id):
    """The game's win condition, from the rulesets (Gen 3) or gen12 (Gen 1/2) manifest; '' if neither has it."""
    for path in (MANIFEST_PATH, GEN12_MANIFEST_PATH):
        try:
            with open(path, encoding="utf-8") as f:
                v = (json.load(f).get("games") or {}).get(game_id) or {}
            if isinstance(v, dict) and v.get("win_condition"):
                return str(v["win_condition"])
        except (OSError, ValueError, AttributeError):
            pass
    return ""


def game_note(game_id):
    """What the Play tab shows under the game list: the game's own note, then its win condition."""
    g = GAME.get(game_id) or {}
    win = win_condition(game_id)
    parts = [g.get("note") or "", f"Win condition: {win}" if win else ""]
    return "  ".join(p for p in parts if p)
