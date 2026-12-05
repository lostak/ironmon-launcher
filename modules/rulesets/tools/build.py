"""Builds the Gen 3 ruleset module: settings/*.rnqs, manifest.json and validation/report.json.

Run from anywhere:  python modules\\rulesets\\tools\\build.py
Input: sources/gen3_strings_from_gist.json (made by extract_gist.py from the raw settings gist)
and rules/rules.json. Every settings string is decoded with the installed randomizer's layout and
checked against what the rule text says the settings must be; the build fails if any check fails.
"""
import datetime, hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                      # modules/rulesets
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

STRINGS = _jload(os.path.join(ROOT, "sources", "gen3_strings_from_gist.json"), encoding="utf-8")
RULES = _jload(os.path.join(ROOT, "rules", "rules.json"), encoding="utf-8")

MODES = ["standard", "ultimate", "kaizo", "survival", "superkaizo", "doubles"]
VANILLA = "original"      # plays the clean ROM as it is: no steps, no settings, no Ironmon rules
FAMILY_LABEL = {"rse": "RSE", "frlg": "FRLG"}
MODE_FILE = {"standard": "Standard", "ultimate": "Ultimate", "kaizo": "Kaizo", "survival": "Survival",
             "superkaizo": "Super Kaizo", "doubles": "Doubles", "prereq60": "60 Percent Prereq"}

GAMES = {
    "ruby": {"name": "Ruby", "family": "rse", "rom_code": "AXVE", "rom_versions": [0, 1, 2],
             "default_rom": "ROM/Ruby/Ruby.gba", "official_strings": False,
             "win_condition": "Beat the Elite Four (Champion Steven).",
             "note": "The settings gist has no Ruby strings; the Emerald strings are used (same randomizer handler). Ironmon Tracker supports Ruby 1.0-1.2."},
    "sapphire": {"name": "Sapphire", "family": "rse", "rom_code": "AXPE", "rom_versions": [0, 1, 2],
                 "default_rom": "ROM/Sapphire/Sapphire.gba", "official_strings": False,
                 "win_condition": "Beat the Elite Four (Champion Steven).",
                 "note": "The settings gist has no Sapphire strings; the Emerald strings are used (same randomizer handler). Ironmon Tracker supports Sapphire 1.0-1.2."},
    "emerald": {"name": "Emerald", "family": "rse", "rom_code": "BPEE", "rom_versions": [0],
                "default_rom": "ROM/Emerald/Emerald.gba", "official_strings": True,
                "win_condition": "Beat the Elite Four, then Steven in Meteor Falls (no other trainers in between)."},
    "firered": {"name": "FireRed", "family": "frlg", "rom_code": "BPRE", "rom_versions": [0, 1],
                "default_rom": "ROM/FireRed/FireRed.gba", "official_strings": True,
                "win_condition": "Beat the Elite Four and the Champion.",
                "note": "Strings were made on FireRed 1.1; 1.0 works too."},
    "leafgreen": {"name": "LeafGreen", "family": "frlg", "rom_code": "BPGE", "rom_versions": [0, 1],
                  "default_rom": "ROM/LeafGreen/LeafGreen.gba", "official_strings": True,
                  "win_condition": "Beat the Elite Four and the Champion.",
                  "note": "The gist's FRLG strings cover LeafGreen."},
}

PATCHES = {
    "smart_ai_emerald": {
        "label": "Emerald Smart AI patch", "games": ["emerald"], "user_supplied": True,
        "page": "https://github.com/CyanSMP64/Emerald_Smart_AI/releases/tag/smart-ai",
        "apply_to": "clean Emerald ROM, before the 60% prereq step",
        "format": "ips", "release_files": {"emerald": "Emerald.US.All.Trainers.Have.Smart.AI.ips"},
        "what_it_does": "Sets every trainer's AI flags to Check Bad Move, Try To Faint, Check Viability; nothing else.",
        "suggested_path": "ROM/Emerald/",
    },
    "smart_ai_frlg": {
        "label": "FireRed/LeafGreen Smart AI patch", "games": ["firered", "leafgreen"], "user_supplied": True,
        "page": "https://github.com/tom-overton/pokefirered/releases/tag/smart-ai-v2",
        "alt_page": "https://github.com/DrMaple/Faster-FireRed-Super-Kaizo/releases/latest",
        "apply_to": "clean FireRed/LeafGreen ROM (matching version), before randomizing",
        "format": "ips", "release_files": {"firered_v1.0": "Fire.Red.US.v1.0.All.Trainers.Have.Smart.AI.ips",
                                           "firered_v1.1": "Fire.Red.US.v1.1.All.Trainers.Have.Smart.AI.ips",
                                           "leafgreen_v1.0": "Leaf.Green.US.v1.0.All.Trainers.Have.Smart.AI.ips",
                                           "leafgreen_v1.1": "Leaf.Green.US.v1.1.All.Trainers.Have.Smart.AI.ips"},
        "version_specific": "Use the patch matching the ROM's version byte (0xBC: 0 = v1.0, 1 = v1.1).",
        "suggested_path": "ROM/<Game>/",
    },
}

# ---------------------------------------------------------------- what the rules say the settings must be
def expectations(mode):
    """(field, expected, rule id) checks derived from the rule text, not from the strings."""
    if mode == "prereq60":
        return [("trainersLevelModified", True, "60% workaround"), ("trainersLevelModifier", 6, "60% workaround"),
                ("wildLevelsModified", True, "60% workaround"), ("wildLevelModifier", 6, "60% workaround"),
                ("staticLevelModified", False, "kz.settings"), ("startersMod", "UNCHANGED", "prereq changes nothing else"),
                ("trainersMod", "UNCHANGED", "prereq changes nothing else"), ("wildPokemonMod", "UNCHANGED", "prereq changes nothing else"),
                ("movesetsMod", "UNCHANGED", "prereq changes nothing else"), ("fieldItemsMod", "UNCHANGED", "prereq changes nothing else"),
                ("evolutionsMod", "UNCHANGED", "prereq changes nothing else"), ("baseStatisticsMod", "UNCHANGED", "prereq changes nothing else")]
    e = [("trainersLevelModified", True, "std.randomize"), ("trainersLevelModifier", 50, "std.randomize"),
         ("wildLevelsModified", True, "std.randomize"), ("wildLevelModifier", 50, "std.randomize"),
         ("movesetsMod", "COMPLETELY_RANDOM", "std.randomize"), ("fieldItemsMod", "RANDOM", "std.randomize"),
         ("wildPokemonMod", "AREA_MAPPING", "std.randomize"), ("trainersMod", "RANDOM", "std.randomize"),
         ("startersMod", "COMPLETELY_RANDOM", "std.random_starter"), ("blockWildLegendaries", True, "std.no_legendaries"),
         ("shinyChance", False, "std.shiny"), ("_tweak:luckyEgg", True, "std.banned_items")]
    if mode != "standard":
        e += [("standardizeEXPCurves", True, "ult.fluctuating")]
        if mode == "doubles":
            e += [("selectedEXPCurve", "MEDIUM_SLOW", "dbl.settings")]
        else:
            e += [("selectedEXPCurve", "FLUCTUATING", "ult.fluctuating"), ("expCurveMod", "LEGENDARIES", "ult.fluctuating")]
    if mode in ("kaizo", "survival", "superkaizo", "doubles"):
        e += [("staticLevelModified", False, "kz.settings"), ("makeEvolutionsEasier", False, "kz.settings"),
              ("trainersForceFullyEvolved", True, "kz.settings"), ("trainersForceFullyEvolvedLevel", 30, "kz.settings"),
              ("moveTutorMovesMod", "UNCHANGED", "kz.no_random_tms")]
        e += [("additionalBossTrainerPokemon", 5 if mode == "superkaizo" else 3,
               "sk.six_mon_leaders" if mode == "superkaizo" else "kz.settings")]
    if mode == "survival":
        e += [("randomizeHeldItemsForBossTrainerPokemon", True, "sv.trainer_items"),
              ("randomizeHeldItemsForImportantTrainerPokemon", True, "sv.trainer_items"),
              ("sensibleItemsOnlyForTrainers", True, "sv.trainer_items")]
    if mode == "superkaizo":
        e += [("randomizeHeldItemsForBossTrainerPokemon", True, "sk.held_items"),
              ("randomizeHeldItemsForImportantTrainerPokemon", True, "sk.held_items"),
              ("randomizeHeldItemsForRegularTrainerPokemon", True, "sk.held_items"),
              ("sensibleItemsOnlyForTrainers", True, "sk.held_items"),
              ("consumableItemsOnlyForTrainers", True, "sk.held_items")]
    if mode == "doubles":
        e += [("doubleBattleMode", True, "dbl.doubles_only"), ("additionalImportantTrainerPokemon", 1, "dbl.settings"),
              ("additionalRegularTrainerPokemon", 1, "dbl.settings")]
    else:
        e += [("doubleBattleMode", False, "not a doubles mode")]
    return e


def run_checks(key, decoded, mode):
    out = []
    for field, want, rule in (kp_expectations(key[10:]) if key.startswith("kaizoplus_") else expectations(mode)):
        got = (field[7:] in decoded["miscTweaks"]) if field.startswith("_tweak:") else decoded[field]
        out.append({"field": field, "expected": want, "actual": got, "rule": rule, "ok": got == want})
    return out


# ---------------------------------------------------------------- Kaizo Ironmon+ (unofficial, Corvimae)
# One settings file for every game (made on Emerald, settings version 321; ZX ignores the ROM name), shipped as
# published. Kaizo Ironmon- is the same file with only the EXP curve standardized to Medium Slow (minus.md 3.01).
KP_SOURCE = os.path.join(ROOT, "sources", "kaizoplus", "kaizo-ironmon-plus-randomizer-settings.rnqs")
KP_GAMES = ["emerald", "firered", "leafgreen"]
KP_PAGE = "https://github.com/Corvimae/kaizo-ironmon-plus"


def kp_expectations(variant):
    """(field, expected, rule id) from the Kaizo Ironmon+ rule text (rules.md section 6, minus.md 3.01)."""
    e = [("baseStatisticsMod", "SHUFFLE", "kp.randomize"), ("baseStatsFollowEvolutions", False, "kp.randomize"),
         ("updateBaseStats", False, "kp.randomize"), ("standardizeEXPCurves", True, "kp.randomize"),
         ("expCurveMod", "LEGENDARIES", "kp.randomize"), ("typesMod", "UNCHANGED", "kp.randomize"),
         ("abilitiesMod", "RANDOMIZE", "kp.randomize"), ("allowWonderGuard", False, "kp.randomize"),
         ("banTrappingAbilities", True, "kp.randomize"), ("weighDuplicateAbilitiesTogether", True, "kp.randomize"),
         ("abilitiesFollowEvolutions", False, "kp.randomize"), ("banNegativeAbilities", False, "kp.randomize"),
         ("banBadAbilities", False, "kp.randomize"), ("evolutionsMod", "RANDOM", "kp.randomize"),
         ("startersMod", "COMPLETELY_RANDOM", "kp.any_starter"), ("staticPokemonMod", "COMPLETELY_RANDOM", "kp.randomize"),
         ("inGameTradesMod", "RANDOMIZE_GIVEN", "kp.randomize"), ("randomizeMovePowers", False, "kp.randomize"),
         ("randomizeMoveTypes", False, "kp.randomize"), ("movesetsMod", "COMPLETELY_RANDOM", "kp.randomize"),
         ("startWithGuaranteedMoves", True, "kp.randomize"), ("guaranteedMoveCount", 4, "kp.randomize"),
         ("trainersMod", "RANDOM", "kp.randomize"), ("additionalBossTrainerPokemon", 3, "kp.randomize"),
         ("trainersForceFullyEvolved", True, "kp.randomize"), ("trainersForceFullyEvolvedLevel", 30, "kp.randomize"),
         ("trainersLevelModified", True, "kp.randomize"), ("trainersLevelModifier", 50, "kp.randomize"),
         ("trainersUsePokemonOfSimilarStrength", False, "kp.randomize"), ("rivalCarriesStarterThroughout", True, "kp.randomize"),
         ("trainersBlockEarlyWonderGuard", True, "kp.randomize"), ("wildPokemonMod", "AREA_MAPPING", "kp.randomize"),
         ("wildPokemonRestrictionMod", "NONE", "kp.randomize"), ("blockWildLegendaries", True, "kp.randomize"),
         ("wildLevelsModified", True, "kp.randomize"), ("wildLevelModifier", 50, "kp.randomize"),
         ("randomizeWildPokemonHeldItems", True, "kp.randomize"), ("banBadRandomWildPokemonHeldItems", True, "kp.randomize"),
         ("useMinimumCatchRate", True, "kp.randomize"), ("minimumCatchRateLevel", 4, "kp.randomize"),
         ("tmsMod", "RANDOM", "kp.randomize"), ("tmsHmsCompatibilityMod", "FULL", "kp.randomize"),
         ("fieldItemsMod", "RANDOM", "kp.randomize"), ("banBadRandomFieldItems", True, "kp.randomize"),
         ("shopItemsMod", "UNCHANGED", "kp.randomize"), ("pickupItemsMod", "UNCHANGED", "kp.randomize"),
         ("_tweak:luckyEgg", True, "kp.held_items"), ("_tweak:nationalDex", True, "kp.randomize"),
         ("doubleBattleMode", False, "not a doubles mode")]
    e.append(("selectedEXPCurve", "MEDIUM_SLOW" if variant == "minus" else "FLUCTUATING",
              "kpm.exp_curve" if variant == "minus" else "kp.randomize"))
    return e


KEY_FIELDS = ["trainersLevelModifier", "wildLevelModifier", "staticLevelModified", "selectedEXPCurve",
              "standardizeEXPCurves", "trainersForceFullyEvolvedLevel", "additionalBossTrainerPokemon",
              "additionalImportantTrainerPokemon", "additionalRegularTrainerPokemon", "doubleBattleMode",
              "sensibleItemsOnlyForTrainers", "consumableItemsOnlyForTrainers", "moveTutorMovesMod",
              "tmsHmsCompatibilityMod", "miscTweaks"]


def main():
    os.makedirs(os.path.join(ROOT, "settings"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "validation"), exist_ok=True)
    files, report, failed = {}, {"strings": {}}, False
    for key, s in STRINGS.items():
        fam, mode = key.split("_", 1)
        decoded = zx.decode(s)
        checks = run_checks(key, decoded, mode)
        failed |= not all(c["ok"] for c in checks)
        name = f"{FAMILY_LABEL[fam]} {MODE_FILE[mode]}.rnqs"
        path = os.path.join(ROOT, "settings", name)
        zx.write_rnqs(s, path)
        assert zx.read_rnqs(path) == s, "rnqs round trip failed"
        data = _read(path, "rb")
        files[key] = {"file": f"settings/{name}", "string": s, "sha256": hashlib.sha256(data).hexdigest(),
                      "made_for_rom": decoded["_romName"], "settings_version": decoded["_version"],
                      "key_settings": {k: decoded[k] for k in KEY_FIELDS}}
        report["strings"][key] = {"file": files[key]["file"], "crc_ok": True, "rom_name": decoded["_romName"],
                                  "checks": checks, "decoded": decoded}

    kp = zx.read_rnqs(KP_SOURCE)
    for variant, s, name in (("plus", kp, "Kaizo Ironmon Plus.rnqs"),
                             ("minus", zx.with_exp_curve(kp, "MEDIUM_SLOW"), "Kaizo Ironmon Minus.rnqs")):
        key = f"kaizoplus_{variant}"
        decoded = zx.decode(s)
        checks = run_checks(key, decoded, key)
        failed |= not all(c["ok"] for c in checks)
        path = os.path.join(ROOT, "settings", name)
        zx.write_rnqs(s, path)
        assert zx.read_rnqs(path) == s, "rnqs round trip failed"
        files[key] = {"file": f"settings/{name}", "string": s, "sha256": hashlib.sha256(_read(path, "rb")).hexdigest(),
                      "made_for_rom": decoded["_romName"], "settings_version": decoded["_version"],
                      "key_settings": {k: decoded[k] for k in KEY_FIELDS},
                      "source": KP_PAGE + "/blob/main/randomizer-settings/kaizo-ironmon-plus-randomizer-settings.rnqs"
                                + (" (EXP curve set to Medium Slow)" if variant == "minus" else "")}
        report["strings"][key] = {"file": files[key]["file"], "crc_ok": True, "rom_name": decoded["_romName"],
                                  "checks": checks, "decoded": decoded}

    rulesets = []
    for gid, g in GAMES.items():
        fam = g["family"]
        for mode in MODES:
            rs = {"id": f"{gid}-{mode}", "game": gid, "mode": mode,
                  "name": f"{g['name']} {RULES['modes'][mode]['name']}", "steps": [], "notes": [], "needs_from_user": []}
            if not g["official_strings"]:
                rs["notes"].append(g["note"])
            status = "official" if g["official_strings"] else "adapted"
            if mode == "superkaizo" and gid in ("ruby", "sapphire"):
                rs.update(status="unsupported", notes=[
                    "No Smart AI patch exists for Ruby or Sapphire, and the Super Kaizo ruleset only covers FireRed/LeafGreen and Emerald in Gen 3.",
                    "The Smart AI Randomizer (a separate randomizer build) could add Smart AI, but it is not installed and not part of this module."])
                rulesets.append(rs)
                continue
            if mode == "superkaizo":
                status = "unofficial"
                patch = "smart_ai_emerald" if gid == "emerald" else "smart_ai_frlg"
                rs["steps"].append({"kind": "patch", "patch": patch, "input": "clean_rom", "output": "patched_rom",
                                    "once_per_rom": True,
                                    "why": "Super Kaizo needs Smart AI trainers; the patch goes on the clean ROM first."})
                rs["needs_from_user"].append(f"{PATCHES[patch]['label']} file (from {PATCHES[patch]['page']})")
            prereq = fam == "rse" and mode in ("kaizo", "survival", "superkaizo")
            src = "patched_rom" if mode == "superkaizo" else "clean_rom"
            if prereq:
                rs["steps"].append({"kind": "randomize", "settings": files[f"{fam}_prereq60"]["file"], "input": src,
                                    "output": "source_rom", "once_per_rom": True,
                                    "why": "60% level boost workaround: +6% here, then +50% in the next step (1.06 x 1.5 = 1.59). Only levels change, so make it once and reuse it as the Source ROM for every attempt."})
                src = "source_rom"
                if gid != "emerald":
                    rs["notes"].append("The gist names the 60% step for Emerald only; it is applied to Ruby/Sapphire Kaizo, Survival too because they share the section and the randomizer handler.")
            rs["steps"].append({"kind": "randomize", "settings": files[f"{fam}_{mode}"]["file"], "input": src,
                                "output": "attempt_rom", "once_per_rom": False,
                                "why": "The Ironmon seed for one attempt (the tracker's New Run tool redoes this step each attempt)."})
            if mode == "doubles" and fam == "rse":
                rs["notes"].append("No 60% step: the gist's 60% rule names Kaizo and Survival only. (The launcher's catalog currently adds it to Doubles.)")
            if mode == "superkaizo":
                rs["notes"].append("Super Kaizo is the creator's unofficial, experimental ruleset (see rules).")
            rs["status"] = status
            rs["settings_string"] = files[f"{fam}_{mode}"]["string"]
            rs["tracker"] = {"source_rom": "source_rom" if prereq else ("patched_rom" if mode == "superkaizo" else "clean_rom"),
                             "settings_file": files[f"{fam}_{mode}"]["file"]}
            rs["rules"] = {"mode": mode, "inherits": RULES["modes"][mode]["inherits"],
                           "game_rule_ids": [r["id"] for r in RULES["game_rules"][fam]
                                             if mode in r["modes"] and gid in r.get("games", [gid])]}
            rulesets.append(rs)
        if gid in KP_GAMES:
            rulesets.append({
                "id": f"{gid}-kaizoplus", "game": gid, "mode": "kaizoplus", "name": f"{g['name']} Kaizo Ironmon+",
                "steps": [{"kind": "randomize", "settings": files["kaizoplus_plus"]["file"], "input": "clean_rom",
                           "output": "attempt_rom", "once_per_rom": False,
                           "why": "The Kaizo Ironmon+ seed for one attempt, from the author's own settings file."}],
                "notes": ["Unofficial: Corvimae's Kaizo Ironmon+ (" + KP_PAGE + "), a stand-alone take on Kaizo with its own rules; it does not inherit the IronMon rules.",
                          "The author's settings file is used as published. It leaves evolutions on plain Random, while the rule text (6.06) also asks for similar strength, same typing and a forced change.",
                          "For Gen 3 the author recommends the Itemless variant (no held items).",
                          "Variants: Ironmon+ Touring uses the same seed (rules mode kaizoplus_touring); Kaizo Ironmon- uses settings/Kaizo Ironmon Minus.rnqs (rules mode kaizoplus_minus)."],
                "needs_from_user": [], "status": "unofficial",
                "settings_string": files["kaizoplus_plus"]["string"],
                "tracker": {"source_rom": "clean_rom", "settings_file": files["kaizoplus_plus"]["file"]},
                "rules": {"mode": "kaizoplus", "inherits": [],
                          "game_rule_ids": [r["id"] for r in RULES["game_rules"][fam]
                                            if "kaizoplus" in r["modes"] and gid in r.get("games", [gid])]},
                "variants": [
                    {"id": "touring", "name": "Ironmon+ Touring", "rules_mode": "kaizoplus_touring",
                     "settings": files["kaizoplus_plus"]["file"], "settings_string": files["kaizoplus_plus"]["string"]},
                    {"id": "minus", "name": "Kaizo Ironmon-", "rules_mode": "kaizoplus_minus",
                     "settings": files["kaizoplus_minus"]["file"], "settings_string": files["kaizoplus_minus"]["string"]}]})
        rulesets.append({
            "id": f"{gid}-{VANILLA}", "game": gid, "mode": VANILLA, "name": f"{g['name']} {RULES['modes'][VANILLA]['name']}",
            "status": "vanilla", "vanilla": True, "steps": [], "plays": "clean_rom",
            "notes": ["Plays your clean ROM as it is: no randomizer, no patches, no 60% step, no Ironmon rules."],
            "needs_from_user": [],
            "tracker": {"source_rom": "clean_rom", "settings_file": None},
            "rules": {"mode": VANILLA, "inherits": [], "game_rule_ids": []}})

    manifest = {
        "schema": 1,
        "generated": datetime.date.today().isoformat(),
        "about": "Gen 3 Ironmon rulesets: verified randomizer settings files, the steps to build a seed, and rule text. Paths are relative to this folder.",
        "randomizer": {"name": "Universal Pokemon Randomizer ZX", "installed_version": "4.6.1", "settings_version": 322,
                       "gist_requires": "4.6.0 or later", "jar": "../../Randomizer/PokeRandoZX.jar",
                       "cli": "java -jar PokeRandoZX.jar cli -s <settings.rnqs> -i <input.gba> -o <output.gba> -l"},
        "sources": RULES["sources"],
        "rules_file": "rules/rules.json",
        "modes": {m: {k: RULES["modes"][m][k] for k in ("name", "official", "summary", "inherits")}
                  | ({"status_note": RULES["modes"][m]["status_note"]} if "status_note" in RULES["modes"][m] else {})
                  for m in MODES + ["kaizoplus", "kaizoplus_touring", "kaizoplus_minus", VANILLA]},
        "games": {gid: {k: v for k, v in g.items()} for gid, g in GAMES.items()},
        "patches": PATCHES,
        "settings_files": files,
        "rulesets": rulesets,
        "status_meaning": {"official": "Official string for this game, used as published.",
                           "adapted": "No string published for this game; the same-family official string is used.",
                           "unofficial": "Published, but the ruleset itself is unofficial (Super Kaizo, Kaizo Ironmon+).",
                           "unsupported": "Cannot be built for this game.",
                           "vanilla": "The unmodified game: no steps; play the clean ROM (slot clean_rom) directly."},
    }
    _jdump(manifest, os.path.join(ROOT, "manifest.json"), "w", encoding="utf-8", indent=1)
    _jdump(report, os.path.join(ROOT, "validation", "settings_checks.json"), "w", encoding="utf-8", indent=1)
    n = sum(len(v["checks"]) for v in report["strings"].values())
    bad = [(k, c) for k, v in report["strings"].items() for c in v["checks"] if not c["ok"]]
    print(f"{len(files)} settings files, {len(rulesets)} rulesets, {n} rule checks, {len(bad)} failed")
    for k, c in bad:
        print("  FAIL", k, c)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
