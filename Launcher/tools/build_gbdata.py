"""Builds app/gbdata.json (Gen 1/2 names) from pret disassembly files.
Usage: python build_gbdata.py <folder with the downloaded .asm files>"""
import json, re, sys, os

src = sys.argv[1]
def read(name): return open(os.path.join(src, name), encoding="utf-8").read()

def pretty(const):
    s = const.replace("_", " ").title()
    for a, b in [("Pokecenter", "Pokecenter"), ("1F", "1F"), ("B1F", "B1F"), ("Ss ", "S.S. "), ("Mt ", "Mt. "), ("Lt ", "Lt. ")]:
        s = s.replace(a, b)
    s = re.sub(r"\b(\d+)F\b", r"\1F", s)
    s = re.sub(r"\bB(\d+)f\b", r"B\1F", s)
    s = re.sub(r"\b(\d+)f\b", r"\1F", s)
    return s

def names(asm):
    out = []
    for m in re.finditer(r'^\s*(?:dname|li)\s+"([^"]*)"', asm, re.M):
        n = m.group(1).replace("@", "").strip()
        out.append(n.title().replace("♂", " M").replace("♀", " F") if n else "")
    return out

# Gen 1: internal species index (1-based) -> name
g1_species = {i + 1: n for i, n in enumerate(names(read("pokered_mon_names.asm"))) if n and n.lower() != "missingno."}
g1_maps = {}
for m in re.finditer(r"^\s*map_const\s+(\w+),.*?;\s*\$([0-9A-Fa-f]+)", read("pokered_map_constants.asm"), re.M):
    g1_maps[int(m.group(2), 16)] = pretty(m.group(1))
g1_classes = {}
for m in re.finditer(r"^\s*trainer_const\s+(\w+)\s*;\s*\$([0-9A-Fa-f]+)", read("pokered_trainer_constants.asm"), re.M):
    g1_classes[int(m.group(2), 16)] = pretty(m.group(1))

# Gen 2: dex number -> name
g2_species = {i + 1: n for i, n in enumerate(names(read("pokecrystal_names.asm")))}
def g2maps(asm):
    out, group = {}, 0
    for line in asm.splitlines():
        line = line.strip()
        if line.startswith("newgroup"):
            group += 1; num = 0
        elif line.startswith("map_const"):
            num += 1
            out[f"{group}:{num}"] = pretty(line.split()[1].rstrip(","))
    return out
def g2classes(asm):
    out = {}
    for m in re.finditer(r"^\s*trainerclass\s+(\w+)\s*;\s*([0-9a-f]+)", asm, re.M):
        out[int(m.group(2), 16)] = pretty(m.group(1))
    return out

data = {
    "gen1": {"species": g1_species, "maps": g1_maps, "classes": g1_classes},
    "gen2_crystal": {"species": g2_species, "maps": g2maps(read("pokecrystal_map_constants.asm")), "classes": g2classes(read("pokecrystal_trainer_constants.asm"))},
    "gen2_gold": {"species": g2_species, "maps": g2maps(read("pokegold_map_constants.asm")), "classes": g2classes(read("pokegold_trainer_constants.asm"))},
}
out = os.path.join(os.path.dirname(__file__), "..", "app", "gbdata.json")
json.dump(data, open(out, "w", encoding="utf-8"), indent=0, ensure_ascii=False)
for k, v in data.items(): print(k, {kk: len(vv) for kk, vv in v.items()})
