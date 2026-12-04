"""Writes settings/*.rnqs and manifest.json from gen12/settings.py and rules/rules.json.
Usage: python tools/build_manifest.py"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from gen12 import settings, rules, games  # noqa: E402

files = settings.write_all()
rel = lambda p: os.path.relpath(p, ROOT).replace("\\", "/")

WIN = {1: "Beat the Champion (your rival) after the Elite Four.", 2: "Beat Red at the top of Mt. Silver."}
ROM_FILES = {"red": "Red.gb", "blue": "Blue.gb", "yellow": "Yellow.gb", "gold": "Gold.gbc", "silver": "Silver.gbc", "crystal": "Crystal.gbc"}

modes = {}
for mid, m in rules.RULES["modes"].items():
    modes[mid] = {k: m[k] for k in ("name", "official", "summary", "inherits", "run_ends")}
    for k in ("status_note", "seed_supported", "games"):
        if k in m:
            modes[mid][k] = m[k]

game_out = {}
for gid, g in games.GAMES.items():
    recipes = {}
    for mid in modes:
        r = settings.recipe(gid, mid)
        if r is None:
            continue
        entry = {
            "patches": r["patches"],
            "source_settings": rel(files[r["source"]]) if r["source"] else None,
            "steps": [rel(files[k]) for k in r["steps"]],
            "official": r["official"],
            "notes": r["notes"],
        }
        if g["gen"] == 1 and r["steps"]:
            alt = settings.recipe(gid, mid, gen1_patched=True)
            entry["with_growth_patch"] = {"patches": alt["patches"], "steps": [rel(files[k]) for k in alt["steps"]]}
        recipes[mid] = entry
    game_out[gid] = {
        "name": g["name"], "gen": g["gen"],
        "header_title": next(p for p, x in games.TITLES if x == gid),
        "default_rom": f"ROM/{g['name']}/{ROM_FILES[gid]}",
        "official_strings": gid in ("yellow", "red", "blue", "crystal"),
        "win_condition": WIN[g["gen"]],
        "rulesets": recipes,
    }

manifest = {
    "schema": 1,
    "generated": "2026-12-04",
    "about": "Gen 1/2 Ironmon: randomizer settings files, steps to build a seed, rule text, and the tracking module. Paths are relative to this folder.",
    "module": {"python_package": "gen12", "bridge_script": "lua/gen12_bridge.lua", "integration": "INTEGRATION.md", "version": "1.0.0"},
    "randomizer": {
        "name": "Universal Pokemon Randomizer ZX", "installed_version": "4.6.1", "settings_version": 322,
        "strings_version": 321, "jar": "../../Randomizer/PokeRandoZX.jar",
        "cli": "java -jar PokeRandoZX.jar cli -s <settings.rnqs> -i <input> -o <output.gbc> -l",
    },
    "sources": rules.RULES["sources"],
    "rules_file": "rules/rules.json",
    "patches": settings.PATCHES,
    "settings_strings": {k: {"file": rel(files[k]), "string": v, "rom_name": settings.check_string(v)} for k, v in settings.STRINGS.items()},
    "modes": modes,
    "games": game_out,
}
with open(os.path.join(ROOT, "manifest.json"), "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=1, ensure_ascii=False)
print("wrote manifest.json with", len(game_out), "games,", sum(len(g["rulesets"]) for g in game_out.values()), "game+ruleset recipes")
