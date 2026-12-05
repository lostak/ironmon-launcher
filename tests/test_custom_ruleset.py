"""The Custom ruleset (the owner, 2026-12-04): pick what the randomizer changes, no Ironmon rules, presets.

The settings encoder writes picks over the game's Standard string using modules/rulesets' byte layout; these tests
check it against the decoder for every shipped string and every option, then run the real randomizer on Custom
seeds (Gen 3 ROMs that exist on this PC; Gen 1/2 when a ROM is there)."""
import json
import os
import tempfile
import unittest

import sandbox

box = sandbox.get()
core, catalog = box.core, box.catalog
from app import customrules as cr  # noqa: E402  (the sandbox's copy)

ROMS = {g["id"]: core.find_rom(g["id"]) for g in catalog.GAMES}


class Encoder(unittest.TestCase):
    def test_round_trip_every_shipped_string(self):
        z, n = cr.zx(), 0
        for g in catalog.GAMES:
            for rs in catalog.RULESET_INFO:
                if rs == "custom":
                    continue
                r = catalog.ruleset(g["id"], rs)
                for s in (r["steps"] + ([r["prereq"]] if r["prereq"] else [])) if r else []:
                    d = z.decode(s)
                    vals = {k: v for k, v in d.items() if not k.startswith("_") and k != "genRestrictions"}
                    self.assertEqual(cr.encode(s, vals), s, (g["id"], rs))
                    n += 1
        self.assertGreater(n, 40)

    def test_every_option_value_lands(self):
        z = cr.zx()
        for game in ("yellow", "crystal", "emerald", "firered"):
            base = cr.base_string(game)
            before = z.decode(base)
            for f, o in cr.FIELDS.items():
                if o["kind"] == "enum":
                    choices = [v for v, _ in o["values"]]
                elif o["kind"] == "bool":
                    choices = [True, False]
                elif o["kind"] == "int":
                    choices = o["choices"]
                else:
                    continue
                for v in choices:
                    d = z.decode(cr.encode(base, {f: v}))
                    self.assertEqual(d[f], v, (game, f, v))
                    changed = {k for k in d if d[k] != before[k]} - {f}
                    self.assertFalse(changed, (game, f, v, changed))  # nothing else moved

    def test_levels_and_tweaks(self):
        z = cr.zx()
        p = cr.default_picks("emerald")
        p.update(_level_trainers=25, _level_wild=-25, _tweaks=["fastestText", "runningShoes"])
        d = z.decode(cr.build("emerald", p))
        self.assertEqual((d["trainersLevelModified"], d["trainersLevelModifier"]), (True, 25))
        self.assertEqual((d["wildLevelsModified"], d["wildLevelModifier"]), (True, -25))
        self.assertIn("runningShoes", d["miscTweaks"])
        p.update(_level_trainers=0, _tweaks=[])
        d = z.decode(cr.build("emerald", p))
        self.assertFalse(d["trainersLevelModified"])
        self.assertNotIn("runningShoes", d["miscTweaks"])

    def test_presets_build_for_every_game(self):
        z = cr.zx()
        for g in catalog.GAMES:
            names = {}
            for pid, _, p in cr.builtin_presets(g["id"]):
                names[pid] = z.decode(cr.build(g["id"], p))
            self.assertEqual(names["nothing"]["wildPokemonMod"], "UNCHANGED")
            self.assertEqual(names["nothing"]["trainersMod"], "UNCHANGED")
            self.assertEqual(names["everything"]["wildPokemonMod"], "RANDOM")
            self.assertEqual(names["everything"]["startersMod"], "COMPLETELY_RANDOM")
            if g["gen"] == 3:
                self.assertEqual(names["everything"]["abilitiesMod"], "RANDOMIZE")
            else:  # no abilities before Gen 3: left as the base has it
                self.assertEqual(names["everything"]["abilitiesMod"], "UNCHANGED")

    def test_junk_is_refused(self):
        for bad in ({"startersMod": "BOGUS"}, {"blockWildLegendaries": "yes"}, {"guaranteedMoveCount": 9},
                    {"_gameOver": "never"}, {"_level_wild": 500}, {"_tweaks": "fastestText"}, []):
            with self.assertRaises(ValueError, msg=bad):
                cr.clean(bad, "emerald")
        self.assertNotIn("whatever", cr.clean({"whatever": 1}, "emerald"))  # unknown keys are dropped


class Integration(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: os.path.exists(cr.STORE) and os.remove(cr.STORE))

    def test_every_game_has_custom_without_rules(self):
        from app import rulebook
        for g in catalog.GAMES:
            ids = [r["id"] for r in catalog.rulesets_for(g["id"])]
            self.assertIn("custom", ids, g["id"])
            r = catalog.ruleset(g["id"], "custom")
            self.assertEqual((len(r["steps"]), r["prereq"], r["patches"]), (1, None, []))
            rules = rulebook.rules(g["id"], "custom")
            self.assertEqual(rules["rules"], [])
            self.assertNotIn("error", rules)

    def test_picks_are_per_run_and_set_the_game_over(self):
        p = cr.default_picks("emerald")
        p["_gameOver"] = "lead"
        p["startersMod"] = "UNCHANGED"
        cr.save_picks("emerald", "custom@r1", p)
        self.assertEqual(cr.picks_for("emerald", "custom@r1")["startersMod"], "UNCHANGED")
        self.assertEqual(catalog.ruleset("emerald", "custom@r1")["gameOver"], "LeadPokemonFaints")
        other = cr.default_picks("emerald")
        cr.save_picks("emerald", "custom", other)
        self.assertEqual(catalog.ruleset("emerald", "custom")["gameOver"], "EntirePartyFaints")
        self.assertEqual(cr.picks_for("emerald", "custom@r1")["startersMod"], "UNCHANGED")  # untouched
        self.assertNotEqual(catalog.ruleset("emerald", "custom")["steps"], catalog.ruleset("emerald", "custom@r1")["steps"])

    def test_tracker_gets_the_game_over_condition(self):
        p = cr.default_picks("emerald")
        cr.save_picks("emerald", "custom", p)
        os.makedirs(os.path.dirname(core.TRACKER_PROFILES), exist_ok=True)
        core.configure_tracker("emerald", "custom", "src.gba")
        prof = json.load(open(core.TRACKER_PROFILES, encoding="utf-8"))
        mine = [v for v in prof.values() if v["Name"] == catalog.file_stem("emerald", "custom")]
        self.assertEqual(mine[0]["GameOverCondition"], "EntirePartyFaints")
        with open(core.TRACKER_SETTINGS, encoding="utf-8") as f:
            self.assertIn("Game_Over_condition=EntirePartyFaints", f.read().replace(" ", ""))

    def test_original_run_tells_the_bridge_its_name_and_attempt(self):
        # Original runs logged no events at all (2026-12-04): BizHawk reports a clean ROM by its database name, so
        # the bridge never saw "AutoRandomized", and the settings file was another mode's. The launcher passes both.
        os.makedirs(os.path.dirname(core.TRACKER_PROFILES), exist_ok=True)
        core.configure_tracker("emerald", "original", "src.gba", 3)
        with open(core.TRACKER_SETTINGS, encoding="utf-8") as f:
            ini = f.read().replace(" ", "")
        self.assertIn("LauncherBridge_Profile=EmeraldOriginal", ini)
        self.assertIn("LauncherBridge_Attempt=3", ini)
        core.configure_tracker("emerald", "custom", "src.gba", 5)   # a seeded mode clears it again
        with open(core.TRACKER_SETTINGS, encoding="utf-8") as f:
            ini = f.read().replace(" ", "")
        self.assertNotIn("LauncherBridge_Profile=EmeraldOriginal", ini)
        self.assertIn("LauncherBridge_Profile=", ini)
        with open(os.path.join(os.path.dirname(core.__file__), "..", "lua", "LauncherBridge.lua"), encoding="utf-8") as f:
            lua = f.read()
        self.assertIn('getExtensionSetting(KEY, "Profile")', lua)
        self.assertNotIn("Main.currentSeed or 0", lua)   # run files use the launcher's attempt number too

    def test_presets_saved_and_deleted(self):
        p = cr.default_picks("emerald")
        p["typesMod"] = "UNCHANGED"
        cr.save_preset("  Types stay ", p, "emerald")
        mine = [x for x in cr.presets("crystal") if not x["builtin"]]
        self.assertEqual([x["name"] for x in mine], ["Types stay"])
        self.assertEqual(mine[0]["picks"]["typesMod"], "UNCHANGED")
        cr.delete_preset("Types stay")
        self.assertFalse([x for x in cr.presets("emerald") if not x["builtin"]])
        cr.save_preset("Types stay", p, "emerald")
        cr.delete_preset(mine[0]["id"])   # the id the list gives ("user:Types stay") works too (QA)
        self.assertFalse([x for x in cr.presets("emerald") if not x["builtin"]])
        with self.assertRaises(ValueError):
            cr.save_preset("", p, "emerald")


class GameSpecific(unittest.TestCase):
    """QA C1/C2 (2026-12-04)."""
    def tutors(self, game, preset):
        p = next(x for i, _, x in cr.builtin_presets(game) if i == preset)
        return cr.zx().decode(cr.build(game, p))["moveTutorMovesMod"]

    def test_crystal_has_tutors_and_nothing_means_nothing(self):
        self.assertIn("tutors", [g["id"] for g in cr.options("crystal")["groups"]])
        self.assertNotIn("tutors", [g["id"] for g in cr.options("gold")["groups"]])
        self.assertEqual(self.tutors("crystal", "nothing"), "UNCHANGED")
        self.assertEqual(self.tutors("crystal", "everything"), "RANDOM")
        self.assertEqual(self.tutors("gold", "everything"), "UNCHANGED")   # no tutors to randomize

    def test_hidden_options_never_inherit_random(self):
        for g in ("red", "gold", "crystal"):
            d = cr.zx().decode(cr.build(g, next(x for i, _, x in cr.builtin_presets(g) if i == "nothing")))
            self.assertEqual(d["abilitiesMod"], "UNCHANGED", g)

    def test_standard_preset_name_says_when_it_is_only_part_of_standard(self):
        names = {g: dict((i, n) for i, n, _ in cr.builtin_presets(g))["ironmon"] for g in ("red", "crystal", "emerald")}
        self.assertEqual(names["emerald"], "Like Ironmon Standard")
        self.assertIn("main pass only", names["red"])
        self.assertIn("main pass only", names["crystal"])


class Setups(unittest.TestCase):
    """the owner (2026-12-04): Custom runs are grouped by the setup they started with, not lumped together."""
    def setUp(self):
        self.addCleanup(lambda: os.path.exists(cr.STORE) and os.remove(cr.STORE))
        box.reset_log()

    def test_a_played_run_keeps_its_setup(self):
        from app import attempts
        p = dict(cr.builtin_presets("emerald")[0][2])
        cr.save_picks("emerald", "custom@r1", p)
        s = cr.lock("emerald", "custom@r1")
        self.assertEqual(s["label"], cr.builtin_presets("emerald")[0][1])   # a preset goes by its name
        cr.save_picks("emerald", "custom@r1", p)   # the same picks: fine
        q = dict(p, typesMod="UNCHANGED")
        with self.assertRaises(cr.SetupLocked):
            cr.save_picks("emerald", "custom@r1", q)
        cr.save_picks("emerald", "custom@r2", q)   # another run: its own setup
        s2 = cr.lock("emerald", "custom@r2")
        self.assertNotEqual(s["id"], s2["id"])
        self.assertTrue(s2["label"].startswith("Random"))
        db = attempts.load()
        attempts.apply_event(db, {"profile": "emerald-custom@r1", "attempt": 1, "type": "status"})
        attempts.apply_event(db, {"profile": "emerald-custom@r2", "attempt": 1, "type": "status"})
        recs = db["attempts"]
        self.assertEqual(recs["emerald-custom@r1#1"]["setup"]["id"], s["id"])
        self.assertEqual(recs["emerald-custom@r2#1"]["setup"]["id"], s2["id"])
        self.assertTrue(attempts.view(recs["emerald-custom@r2#1"])["rulesetName"].endswith(s2["label"]))

    def test_attempts_from_before_setups_join_the_run(self):
        from app import attempts
        db = attempts.load()
        attempts.apply_event(db, {"profile": "emerald-custom@r3", "attempt": 1, "type": "status"})
        db["attempts"]["emerald-custom@r3#1"].pop("setup", None)   # played before setups existed
        attempts.save(db)
        s = cr.lock("emerald", "custom@r3")
        self.assertEqual(attempts.stamp_setup("emerald-custom@r3", s), 1)
        self.assertEqual(attempts.load()["attempts"]["emerald-custom@r3#1"]["setup"]["id"], s["id"])
        self.assertEqual(attempts.stamp_setup("emerald-custom@r3", s), 0)   # once only

    def test_main_run_label(self):
        cr.save_picks("emerald", "custom", cr.default_picks("emerald"))
        self.assertEqual(core.run_label("emerald", "custom"), "Main run")
        s = cr.lock("emerald", "custom")
        self.assertEqual(core.run_label("emerald", "custom"), "Main · " + s["label"])


@unittest.skipIf(os.environ.get("IRONMON_FAST") or not core.java_path() or not os.path.exists(core.JAR),
                 "IRONMON_FAST, or no Java or randomizer")
class RealRandomizer(unittest.TestCase):
    def test_custom_seeds_randomize(self):
        tmp = tempfile.mkdtemp()
        tried = 0
        for g in catalog.GAMES:
            rom = ROMS.get(g["id"])
            if not rom or not rom["ok"]:
                continue
            for pid, _, p in cr.builtin_presets(g["id"]):
                rn = core.write_rnqs(os.path.join(tmp, f"{g['id']}-{pid}.rnqs"), cr.build(g["id"], p))
                out = os.path.join(tmp, f"{g['id']}-{pid}{os.path.splitext(rom['path'])[1]}")
                core.run_randomizer(rn, rom["path"], out)   # raises if ZX refuses the settings
                with open(out + ".log", encoding="utf-8", errors="replace") as f:
                    log = f.read()
                self.assertEqual("--Random Starters--" in log, pid != "nothing", (g["id"], pid))
                tried += 1
            if tried >= 6:
                break
        if not tried:
            self.skipTest("no ROMs in the sandbox")


if __name__ == "__main__":
    unittest.main()
