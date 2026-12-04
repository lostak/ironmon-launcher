"""Builds the boss data that TPBossCheck.lua carries inside itself (so the extension needs no other file).

Inputs (developer machine only; nothing here runs in the Tracker):
  _src/<repo>.trainer_parties.h, _src/<repo>.opponents.h   from the pret disassemblies (pokeemerald, pokeruby,
                                                            pokefirered); fetched by --fetch
  ../rulesets/manifest.json                                each Ironmon ruleset's randomizer steps and their
                                                            trainersLevelModifier (decoded from the official strings)
Output: the block between "-- BEGIN GENERATED" and "-- END GENERATED" in extensions/TPBossCheck.lua, and
data/bosses.json (the same data, for tests and the launcher).

What is published: each boss's highest vanilla party level (public game data) and each ruleset's public level
modifiers. Nothing is read from the player's randomized ROM.

Usage: python tools/build_data.py [--fetch]
"""
import json, os, re, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "_src")
RULESETS = os.path.join(ROOT, "..", "rulesets", "manifest.json")
LUA = os.path.join(ROOT, "extensions", "TPBossCheck.lua")
PRET = "https://raw.githubusercontent.com/pret/{repo}/master/{path}"
FILES = {"trainer_parties.h": "src/data/trainer_parties.h", "opponents.h": "include/constants/opponents.h"}

# (group, label, where, trainer constant(s), party symbol(s)); the first-time fights, in story order
BOSSES = {
    "emerald": ("pokeemerald", [
        ("Gym", "Leader Roxanne", "Rustboro City", ["TRAINER_ROXANNE_1"], ["sParty_Roxanne1"]),
        ("Gym", "Leader Brawly", "Dewford Town", ["TRAINER_BRAWLY_1"], ["sParty_Brawly1"]),
        ("Gym", "Leader Wattson", "Mauville City", ["TRAINER_WATTSON_1"], ["sParty_Wattson1"]),
        ("Gym", "Leader Flannery", "Lavaridge Town", ["TRAINER_FLANNERY_1"], ["sParty_Flannery1"]),
        ("Gym", "Leader Norman", "Petalburg City", ["TRAINER_NORMAN_1"], ["sParty_Norman1"]),
        ("Gym", "Leader Winona", "Fortree City", ["TRAINER_WINONA_1"], ["sParty_Winona1"]),
        ("Gym", "Tate & Liza", "Mossdeep City", ["TRAINER_TATE_AND_LIZA_1"], ["sParty_TateAndLiza1"]),
        ("Gym", "Leader Juan", "Sootopolis City", ["TRAINER_JUAN_1"], ["sParty_Juan1"]),
        ("Elite 4", "Elite Four Sidney", "Ever Grande City", ["TRAINER_SIDNEY"], ["sParty_Sidney"]),
        ("Elite 4", "Elite Four Phoebe", "Ever Grande City", ["TRAINER_PHOEBE"], ["sParty_Phoebe"]),
        ("Elite 4", "Elite Four Glacia", "Ever Grande City", ["TRAINER_GLACIA"], ["sParty_Glacia"]),
        ("Elite 4", "Elite Four Drake", "Ever Grande City", ["TRAINER_DRAKE"], ["sParty_Drake"]),
        ("Champion", "Champion Wallace", "Ever Grande City", ["TRAINER_WALLACE"], ["sParty_Wallace"]),
        ("Final", "Steven", "Meteor Falls", ["TRAINER_STEVEN"], ["sParty_Steven"]),
    ]),
    "rs": ("pokeruby", [
        ("Gym", "Leader Roxanne", "Rustboro City", ["TRAINER_ROXANNE"], ["gTrainerParty_Roxanne"]),
        ("Gym", "Leader Brawly", "Dewford Town", ["TRAINER_BRAWLY"], ["gTrainerParty_Brawly"]),
        ("Gym", "Leader Wattson", "Mauville City", ["TRAINER_WATTSON"], ["gTrainerParty_Wattson"]),
        ("Gym", "Leader Flannery", "Lavaridge Town", ["TRAINER_FLANNERY"], ["gTrainerParty_Flannery"]),
        ("Gym", "Leader Norman", "Petalburg City", ["TRAINER_NORMAN"], ["gTrainerParty_Norman"]),
        ("Gym", "Leader Winona", "Fortree City", ["TRAINER_WINONA"], ["gTrainerParty_Winona"]),
        ("Gym", "Tate & Liza", "Mossdeep City", ["TRAINER_TATE_AND_LIZA"], ["gTrainerParty_TateAndLiza"]),
        ("Gym", "Leader Wallace", "Sootopolis City", ["TRAINER_WALLACE"], ["gTrainerParty_Wallace"]),
        ("Elite 4", "Elite Four Sidney", "Ever Grande City", ["TRAINER_SIDNEY"], ["gTrainerParty_Sidney"]),
        ("Elite 4", "Elite Four Phoebe", "Ever Grande City", ["TRAINER_PHOEBE"], ["gTrainerParty_Phoebe"]),
        ("Elite 4", "Elite Four Glacia", "Ever Grande City", ["TRAINER_GLACIA"], ["gTrainerParty_Glacia"]),
        ("Elite 4", "Elite Four Drake", "Ever Grande City", ["TRAINER_DRAKE"], ["gTrainerParty_Drake"]),
        ("Champion", "Champion Steven", "Ever Grande City", ["TRAINER_STEVEN"], ["gTrainerParty_Steven"]),
    ]),
    "frlg": ("pokefirered", [
        ("Gym", "Leader Brock", "Pewter City", ["TRAINER_LEADER_BROCK"], ["sParty_LeaderBrock"]),
        ("Gym", "Leader Misty", "Cerulean City", ["TRAINER_LEADER_MISTY"], ["sParty_LeaderMisty"]),
        ("Gym", "Leader Lt. Surge", "Vermilion City", ["TRAINER_LEADER_LT_SURGE"], ["sParty_LeaderLtSurge"]),
        ("Gym", "Leader Erika", "Celadon City", ["TRAINER_LEADER_ERIKA"], ["sParty_LeaderErika"]),
        ("Gym", "Leader Koga", "Fuchsia City", ["TRAINER_LEADER_KOGA"], ["sParty_LeaderKoga"]),
        ("Gym", "Leader Sabrina", "Saffron City", ["TRAINER_LEADER_SABRINA"], ["sParty_LeaderSabrina"]),
        ("Gym", "Leader Blaine", "Cinnabar Island", ["TRAINER_LEADER_BLAINE"], ["sParty_LeaderBlaine"]),
        ("Gym", "Leader Giovanni", "Viridian City", ["TRAINER_LEADER_GIOVANNI"], ["sParty_LeaderGiovanni"]),
        ("Elite 4", "Elite Four Lorelei", "Indigo Plateau", ["TRAINER_ELITE_FOUR_LORELEI"], ["sParty_EliteFourLorelei"]),
        ("Elite 4", "Elite Four Bruno", "Indigo Plateau", ["TRAINER_ELITE_FOUR_BRUNO"], ["sParty_EliteFourBruno"]),
        ("Elite 4", "Elite Four Agatha", "Indigo Plateau", ["TRAINER_ELITE_FOUR_AGATHA"], ["sParty_EliteFourAgatha"]),
        ("Elite 4", "Elite Four Lance", "Indigo Plateau", ["TRAINER_ELITE_FOUR_LANCE"], ["sParty_EliteFourLance"]),
        ("Champion", "Champion (your rival)", "Indigo Plateau",
         ["TRAINER_CHAMPION_FIRST_SQUIRTLE", "TRAINER_CHAMPION_FIRST_BULBASAUR", "TRAINER_CHAMPION_FIRST_CHARMANDER"],
         ["sParty_ChampionFirstSquirtle", "sParty_ChampionFirstBulbasaur", "sParty_ChampionFirstCharmander"]),
    ]),
}
GAME_FAMILY = {"emerald": "emerald", "ruby": "rs", "sapphire": "rs", "firered": "frlg", "leafgreen": "frlg"}


def fetch():
    os.makedirs(SRC, exist_ok=True)
    for repo, _ in BOSSES.values():
        for name, path in FILES.items():
            url = PRET.format(repo=repo, path=path)
            with urllib.request.urlopen(url, timeout=60) as r:
                data = r.read()
            with open(os.path.join(SRC, f"{repo}.{name}"), "wb") as f:
                f.write(data)
            print("fetched", url)


def read(repo, name):
    with open(os.path.join(SRC, f"{repo}.{name}"), encoding="utf-8") as f:
        return f.read()


def party_levels(text):
    """{party symbol: [levels]} from a trainer_parties.h."""
    out = {}
    for m in re.finditer(r"(\w+)\[\]\s*=\s*\{(.*?)\n\};", text, re.S):
        levels = [int(x) for x in re.findall(r"\.(?:lvl|level)\s*=\s*(\d+)", m.group(2))]
        if levels:
            out[m.group(1)] = levels
    return out


def constants(text):
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"#define\s+(TRAINER_\w+)\s+(\d+)", text)}


def zx_level(level, modifier):
    """Randomizer ZX: level * (1 + modifier/100), rounded, capped at 100."""
    import math
    return min(100, int(math.floor(level * (1 + modifier / 100.0) + 0.5)))


def modifiers():
    """{game: {mode: [trainersLevelModifier per randomizer pass, in order]}} from the rulesets manifest."""
    with open(RULESETS, encoding="utf-8") as f:
        m = json.load(f)
    files = {v["file"]: v for v in m["settings_files"].values()}
    out = {}
    for r in m["rulesets"]:
        mods = [files[s["settings"]]["key_settings"].get("trainersLevelModifier", 0)
                for s in r.get("steps", []) if s.get("kind") == "randomize" and s.get("settings") in files]
        if mods:
            out.setdefault(r["game"], {})[r["mode"]] = mods
    return out


def build():
    data = {"source": "pret pokeemerald / pokeruby / pokefirered (vanilla parties); modules/rulesets manifest",
            "families": {}, "modifiers": modifiers(), "gameFamily": GAME_FAMILY}
    for fam, (repo, bosses) in BOSSES.items():
        levels = party_levels(read(repo, "trainer_parties.h"))
        consts = constants(read(repo, "opponents.h"))
        rows = []
        for group, label, where, cnames, parties in bosses:
            ids = [consts[c] for c in cnames]
            ace = max(max(levels[p]) for p in parties)
            size = max(len(levels[p]) for p in parties)
            rows.append({"ids": ids, "group": group, "label": label, "where": where, "ace": ace, "size": size})
        data["families"][fam] = rows
    return data


def lua_value(v, indent=""):
    if isinstance(v, dict):
        inner = indent + "\t"
        items = []
        for k, x in v.items():
            key = k if re.match(r"^[A-Za-z_]\w*$", k) else f'["{k}"]'
            items.append(f"{inner}{key} = {lua_value(x, inner)},")
        return "{\n" + "\n".join(items) + f"\n{indent}}}"
    if isinstance(v, list):
        if all(not isinstance(x, (dict, list)) for x in v):
            return "{ " + ", ".join(lua_value(x) for x in v) + " }"
        inner = indent + "\t"
        return "{\n" + "\n".join(f"{inner}{lua_value(x, inner)}," for x in v) + f"\n{indent}}}"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def write(data):
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "bosses.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    with open(LUA, encoding="utf-8", newline="") as f:
        lua = f.read()
    block = ("-- BEGIN GENERATED (tools/build_data.py; do not edit by hand)\n"
             "\tlocal DATA = " + lua_value({k: data[k] for k in ("families", "modifiers", "gameFamily")}, "\t") +
             "\n\t-- END GENERATED")
    new, n = re.subn(r"-- BEGIN GENERATED.*?-- END GENERATED", lambda _: block, lua, flags=re.S)
    if n != 1:
        sys.exit("TPBossCheck.lua has no generated block")
    with open(LUA, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    print("wrote data/bosses.json and the block in", os.path.relpath(LUA, ROOT))


if __name__ == "__main__":
    if "--fetch" in sys.argv:
        fetch()
    write(build())
