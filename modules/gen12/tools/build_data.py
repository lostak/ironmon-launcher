"""Builds gen12/data/symbols.json and gen12/data/names.json from pret disassembly files.

Inputs (already downloaded into _src/, text files only, never ROMs):
  _src/sym/<game>.sym   from the `symbols` branch of pret/pokered, pokeyellow, pokegold, pokecrystal
  _src/asm/*.asm        name tables and constants from the same repos (master branch)

Usage:  python tools/build_data.py
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYM = os.path.join(ROOT, "_src", "sym")
ASM = os.path.join(ROOT, "_src", "asm")
OUT = os.path.join(ROOT, "gen12", "data")

# WRAM symbols the tracker reads. Everything lives in C000-DFFF (bank 0 / bank 1).
GEN1_SYMS = [
    "wPartyCount", "wPartySpecies", "wPartyMon1", "wPartyMonOT", "wPartyMonNicks",
    "wEnemyPartyCount", "wEnemyPartySpecies", "wEnemyMon1", "wEnemyMonNicks",
    "wEnemyMon", "wEnemyMonNick", "wBattleMon", "wBattleMonNick",
    "wIsInBattle", "wBattleType", "wBattleResult", "wCurOpponent", "wTrainerClass", "wTrainerNo",
    "wPlayerMonNumber", "wEnemyMonPartyPos",
    "wObtainedBadges", "wCurMap", "wPlayerName", "wPlayerID", "wPlayerMoney",
    "wPlayTimeHours", "wPlayTimeMaxed", "wPlayTimeMinutes", "wPlayTimeSeconds",
    "wNumBagItems", "wBagItems", "wOptions", "wLinkState",
    "wPlayerMonStatMods",
]
GEN2_SYMS = [
    "wPartyCount", "wPartySpecies", "wPartyMon1", "wPartyMonOTs", "wPartyMonNicknames",
    "wOTPartyCount", "wOTPartySpecies", "wOTPartyMon1", "wOTPartyMonNicknames",
    "wEnemyMon", "wEnemyMonNickname", "wBattleMon", "wBattleMonNickname",
    "wBattleMode", "wBattleType", "wBattleResult", "wOtherTrainerClass", "wOtherTrainerID",
    "wCurBattleMon", "wCurOTMon",
    "wJohtoBadges", "wKantoBadges", "wMapGroup", "wMapNumber", "wPlayerName", "wPlayerID", "wMoney",
    "wGameTimeCap", "wGameTimeHours", "wGameTimeMinutes", "wGameTimeSeconds",
    "wNumItems", "wItems", "wNumBalls", "wBalls", "wOptions", "wLinkMode",
    "wPlayerStatLevels",
]
# ROM tables the info panel reads from the running (randomized) game, so it shows that seed's real move data,
# growth rates and evolutions. Banks the bridge dumps once per loaded ROM: see ROM_BANKS in lua/gen12_bridge.lua.
GEN1_ROM = ["Moves", "BaseStats", "MewBaseStats", "EvosMovesPointerTable", "TypeEffects"]
GEN2_ROM = ["Moves", "BaseData", "EvosAttacksPointers", "TypeMatchups"]
GAMES = {
    "red": ("pokered.sym", 1), "blue": ("pokeblue.sym", 1), "yellow": ("pokeyellow.sym", 1),
    "gold": ("pokegold.sym", 2), "silver": ("pokesilver.sym", 2),
    "crystal": ("pokecrystal.sym", 2), "crystal11": ("pokecrystal11.sym", 2),
}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def load_sym(name, rom=False):
    """WRAM labels -> (bank, addr); with rom=True, ROM labels -> (bank, addr) instead."""
    out = {}
    for line in read(os.path.join(SYM, name)).splitlines():
        m = re.match(r"^([0-9a-f]{2}):([0-9a-f]{4}) (\S+)$", line.strip())
        if m:
            bank, addr, label = int(m.group(1), 16), int(m.group(2), 16), m.group(3)
            wanted = addr < 0x8000 if rom else 0xC000 <= addr < 0xE000
            if wanted and label not in out:
                out[label] = (bank, addr)
    return out


def symbols():
    data = {}
    for game, (fname, gen) in GAMES.items():
        syms = load_sym(fname)
        want = GEN1_SYMS if gen == 1 else GEN2_SYMS
        table = {}
        for s in want:
            if s not in syms:
                sys.exit(f"{game}: missing symbol {s}")
            bank, addr = syms[s]
            if addr >= 0xD000 and bank not in (0, 1):
                sys.exit(f"{game}: {s} is in WRAM bank {bank}, not readable from the standard dump")
            table[s] = addr
        # Struct field offsets as pret defines them, so tests can check decode.py's layouts against them
        layout = {}
        for prefix in ("wPartyMon1", "wBattleMon", "wEnemyMon"):
            base = syms[prefix if prefix != "wPartyMon1" else "wPartyMon1Species"][1]
            fields = {}
            for label, (_, addr) in syms.items():
                if label.startswith(prefix) and label[len(prefix):][:1].isupper():
                    off = addr - base
                    if 0 <= off < 64:
                        fields[label[len(prefix):]] = off
            layout[prefix] = fields
        rom_syms = load_sym(fname, rom=True)
        rom = {}
        for s in (GEN1_ROM if gen == 1 else GEN2_ROM):
            if s == "MewBaseStats" and s not in rom_syms:
                continue          # Yellow keeps Mew in BaseStats
            if s not in rom_syms:
                sys.exit(f"{game}: missing ROM symbol {s}")
            rom[s] = list(rom_syms[s])
        data[game] = {"gen": gen, "sym": fname, "addr": table, "layout": layout, "rom": rom}
    # Crystal 1.0 and 1.1 share WRAM: keep one table and prove it
    if any(data["crystal"][k] != data["crystal11"][k] for k in ("addr", "layout", "rom")):
        sys.exit("crystal 1.0 / 1.1 WRAM differ; handle versions separately")
    del data["crystal11"]
    return data


def pretty(const):
    s = const.replace("_", " ").title()
    s = re.sub(r"\bPokecenter\b", "Pokecenter", s)
    s = re.sub(r"\bB(\d+)F\b", r"B\1F", s, flags=re.I)
    s = re.sub(r"\b(\d+)F\b", r"\1F", s, flags=re.I)
    for a, b in [("Ss ", "S.S. "), ("Mt ", "Mt. "), ("Lt ", "Lt. "), ("Hm", "HM"), ("Tm", "TM")]:
        s = s.replace(a, b)
    return s


def clean(n):
    n = n.replace("@", "").replace("#", "POKé").replace("<PKMN>", "PKMN").replace("<PK><MN>", "PKMN").strip()
    if not n:
        return ""
    t = n.title().replace("♂", " M").replace("♀", " F").replace("Poké", "Poké").replace("PokéBall", "Poké Ball")
    t = re.sub(r"\bTm(\d)", r"TM\1", t)
    t = re.sub(r"\bHm(\d)", r"HM\1", t).replace("Pkmn", "PKMN")
    return re.sub(r"^Rival\d$", "Rival", t)


def name_list(fname):
    return [clean(m.group(1)) for m in re.finditer(r'^\s*(?:dname|li)\s+"([^"]*)"', read(os.path.join(ASM, fname)), re.M)]


def gen1_maps(fname):
    out = {}
    for m in re.finditer(r"^\s*map_const\s+(\w+),.*?;\s*\$([0-9A-Fa-f]+)", read(os.path.join(ASM, fname)), re.M):
        out[int(m.group(2), 16)] = pretty(m.group(1))
    return out


def gen2_maps(fname):
    out, group, num = {}, 0, 0
    for line in read(os.path.join(ASM, fname)).splitlines():
        line = line.strip()
        if line.startswith("newgroup"):
            group += 1
            num = 0
        elif line.startswith("map_const"):
            num += 1
            out[f"{group}:{num}"] = pretty(line.split()[1].rstrip(","))
    return out


def gen1_classes():
    consts = {}
    for m in re.finditer(r"^\s*trainer_const\s+(\w+)\s*;\s*\$([0-9A-Fa-f]+)", read(os.path.join(ASM, "red_trainer_constants.asm")), re.M):
        consts[int(m.group(2), 16)] = m.group(1)
    names = name_list("red_trainer_names.asm")
    out = {}
    for cid, const in consts.items():
        if cid == 0:
            continue
        out[cid] = {"const": const, "name": names[cid - 1] if cid - 1 < len(names) else pretty(const)}
    return out


def gen2_classes(const_file, name_file):
    consts = {}
    for m in re.finditer(r"^\s*trainerclass\s+(\w+)\s*;\s*([0-9a-fA-F]+)", read(os.path.join(ASM, const_file)), re.M):
        consts[int(m.group(2), 16)] = m.group(1)
    names = name_list(name_file)
    out = {}
    for cid, const in consts.items():
        if cid == 0:
            continue
        out[cid] = {"const": const, "name": names[cid - 1] if cid - 1 < len(names) else pretty(const)}
    return out


def gen1_species():
    """Gen 1 stores the internal index; map it to name and National Dex number."""
    internal = {}
    for m in re.finditer(r"^\s*const\s+(\w+)\s*;\s*\$([0-9A-Fa-f]+)", read(os.path.join(ASM, "red_pokemon_constants.asm")), re.M):
        internal[int(m.group(2), 16)] = m.group(1)
    dex = {}
    for m in re.finditer(r"^\s*const\s+DEX_(\w+)\s*;\s*(\d+)", read(os.path.join(ASM, "red_pokedex_constants.asm")), re.M):
        dex[m.group(1)] = int(m.group(2))
    names = name_list("red_mon_names.asm")
    out = {}
    for idx, const in internal.items():
        if idx == 0 or const.startswith("MISSINGNO") or const not in dex:
            continue
        out[idx] = {"name": names[idx - 1], "dex": dex[const]}
    return out


def charmap(fname):
    out = {}
    for m in re.finditer(r'^\s*charmap\s+"((?:[^"\\]|\\.)*)",\s*\$([0-9A-Fa-f]{2})\s*$', read(os.path.join(ASM, fname)), re.M):
        ch, code = m.group(1), int(m.group(2), 16)
        if code in out:
            continue
        if ch.startswith("<") and ch.endswith(">") and len(ch) > 1:
            special = {"<PK>": "Pk", "<MN>": "Mn", "<PKMN>": "PkMn", "<PLAYER>": "", "<RIVAL>": ""}
            if ch in special:
                out[code] = special[ch]
            continue
        out[code] = ch.replace("\\", "")
    return out


TYPES_G1 = {0: "Normal", 1: "Fighting", 2: "Flying", 3: "Poison", 4: "Ground", 5: "Rock", 6: "Bird", 7: "Bug", 8: "Ghost",
            0x14: "Fire", 0x15: "Water", 0x16: "Grass", 0x17: "Electric", 0x18: "Psychic", 0x19: "Ice", 0x1A: "Dragon"}
TYPES_G2 = {**TYPES_G1, 9: "Steel", 0x13: "???", 0x1B: "Dark"}
BADGES_G1 = ["Boulder", "Cascade", "Thunder", "Rainbow", "Soul", "Marsh", "Volcano", "Earth"]
BADGES_JOHTO = ["Zephyr", "Hive", "Plain", "Fog", "Mineral", "Storm", "Glacier", "Rising"]


def names():
    g1 = {
        "species": gen1_species(),
        "moves": name_list("red_move_names.asm"),
        "items": name_list("red_item_names.asm"),
        "maps_red": gen1_maps("red_map_constants.asm"),
        "maps_yellow": gen1_maps("yellow_map_constants.asm"),
        "classes": gen1_classes(),
        "types": TYPES_G1,
        "badges": BADGES_G1,
        "charmap": charmap("red_charmap.asm"),
    }
    # Gen 1 TMs/HMs are item ids $C4+ and aren't in the name table
    for i in range(5):
        g1.setdefault("tmhm", {})[0xC4 + i] = f"HM0{i + 1}"
    for i in range(50):
        g1["tmhm"][0xC9 + i] = f"TM{i + 1:02d}"
    g2 = {
        "species": {i + 1: n for i, n in enumerate(name_list("crystal_mon_names.asm"))},
        "moves": name_list("crystal_move_names.asm"),
        "items_crystal": name_list("crystal_item_names.asm"),
        "items_gold": name_list("gold_item_names.asm"),
        "maps_crystal": gen2_maps("crystal_map_constants.asm"),
        "maps_gold": gen2_maps("gold_map_constants.asm"),
        "classes_crystal": gen2_classes("crystal_trainer_constants.asm", "crystal_class_names.asm"),
        "classes_gold": gen2_classes("gold_trainer_constants.asm", "gold_class_names.asm"),
        "types": TYPES_G2,
        "badges": BADGES_JOHTO + BADGES_G1,
        "charmap": charmap("crystal_charmap.asm"),
    }
    return {"gen1": g1, "gen2": g2}


def main():
    os.makedirs(OUT, exist_ok=True)
    s = symbols()
    n = names()
    with open(os.path.join(OUT, "symbols.json"), "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    with open(os.path.join(OUT, "names.json"), "w", encoding="utf-8") as f:
        json.dump(n, f, ensure_ascii=False)
    for g, v in s.items():
        print(g, len(v["addr"]), "symbols")
    for gen, v in n.items():
        print(gen, {k: len(x) for k, x in v.items()})


if __name__ == "__main__":
    main()
