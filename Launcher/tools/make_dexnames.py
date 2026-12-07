"""Builds app/dexnames.json: the proper-case Gen 3 move and ability names ("ThunderPunch", "Swift Swim") the Pokedex
tab shows instead of the ROM's capitals. Taken from the bundled Ironmon Tracker's data files (MIT, Besteon).
Run from the Launcher folder: python tools/make_dexnames.py"""
import json
import os
import re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "..", "Ironmon-Tracker", "ironmon_tracker", "data")


def names(path, table):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    body = text[text.index(table + " = {"):]
    out = {}
    for m in re.finditer(r'\{\s*--[^\n]*\n?\s*id\s*=\s*"?(\d+)"?,\s*name\s*=\s*"([^"]+)"|\{\s*id\s*=\s*"?(\d+)"?,\s*name\s*=\s*"([^"]+)"', body):
        i, n = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        out.setdefault(int(i), n)
    return out


def main():
    moves = names(os.path.join(DATA, "MoveData.lua"), "MoveData.Moves")
    abil = names(os.path.join(DATA, "AbilityData.lua"), "AbilityData.Abilities")
    assert len([i for i in moves if 1 <= i <= 354]) == 354, len(moves)
    assert len([i for i in abil if 1 <= i <= 77]) == 77, len(abil)
    out = {"source": "Ironmon Tracker data files (MIT, Besteon): MoveData.lua, AbilityData.lua",
           "moves": [moves[i] for i in range(1, 355)], "abilities": [abil[i] for i in range(1, 78)]}
    with open(os.path.join(HERE, "app", "dexnames.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=0)
    print("moves", len(out["moves"]), "abilities", len(out["abilities"]))


if __name__ == "__main__":
    main()
