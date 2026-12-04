"""Tests for the Gen 1/2 Ironmon module. Run:  python -m unittest discover -s tests -v   (from modules/gen12)"""
import base64, json, os, struct, sys, tempfile, unittest, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import gen12  # noqa: E402
from gen12 import games, decode, memory, rules, settings, Tracker, Session  # noqa: E402
from fake_game import FakeGame  # noqa: E402


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        self.t += 1
        return self.t


def types(events):
    return [e["type"] for e in events]


class TestAddresses(unittest.TestCase):
    """Addresses must match pret's published symbol files (values checked by hand against the .sym files)."""

    KNOWN = {
        "red": {"wPartyCount": 0xD163, "wPartyMon1": 0xD16B, "wObtainedBadges": 0xD356, "wCurMap": 0xD35E,
                "wIsInBattle": 0xD057, "wEnemyMon": 0xCFE5, "wBattleMon": 0xD014, "wEnemyMon1": 0xD8A4},
        "yellow": {"wPartyCount": 0xD162, "wPartyMon1": 0xD16A, "wObtainedBadges": 0xD355, "wCurMap": 0xD35D},
        "gold": {"wPartyCount": 0xDA22, "wPartyMon1": 0xDA2A, "wJohtoBadges": 0xD57C, "wBattleMode": 0xD116,
                 "wBattleMon": 0xCB0C, "wEnemyMon": 0xD0EF, "wOTPartyMon1": 0xDD5D},
        "crystal": {"wPartyCount": 0xDCD7, "wPartyMon1": 0xDCDF, "wJohtoBadges": 0xD857, "wMapGroup": 0xDCB5,
                    "wBattleMode": 0xD22D, "wBattleMon": 0xC62C, "wEnemyMon": 0xD206, "wOTPartyMon1": 0xD288},
    }

    def test_known_addresses(self):
        for game, syms in self.KNOWN.items():
            a = games.GameData(game).addr
            for s, v in syms.items():
                self.assertEqual(a[s], v, f"{game} {s}")

    def test_struct_sizes_match_symbols(self):
        for game in games.GAMES:
            g = games.GameData(game)
            L = decode.G1_PARTY if g.gen == 1 else decode.G2_PARTY
            # wPartyMon2 isn't in the table, but the nickname/OT buffers sit right after 6 structs
            ot = g.addr["wPartyMonOT" if g.gen == 1 else "wPartyMonOTs"]
            self.assertEqual(g.addr["wPartyMon1"] + 6 * L["size"], ot, game)

    def test_struct_layouts_match_pret(self):
        """decode.py's field offsets must equal the offsets of pret's per-field labels."""
        names = {"species": "Species", "hp": "HP", "status": "Status", "type1": "Type", "moves": "Moves", "dvs": "DVs",
                 "level": "Level", "maxhp": "MaxHP", "stats": "Attack", "pp": "PP", "exp": "Exp", "item": "Item",
                 "happiness": "Happiness", "pokerus": "PokerusStatus"}
        for game in games.GAMES:
            gen = games.GAMES[game]["gen"]
            lay = games.SYMBOLS[game]["layout"]
            for prefix, L in (("wPartyMon1", decode.G1_PARTY if gen == 1 else decode.G2_PARTY),
                              ("wBattleMon", decode.G1_BATTLE if gen == 1 else decode.G2_BATTLE),
                              ("wEnemyMon", decode.G1_BATTLE if gen == 1 else decode.G2_BATTLE)):
                checked = 0
                for key, label in list(names.items()) + [("otid", "OTID" if gen == 1 else "ID")]:
                    if key in L and label in lay[prefix]:
                        self.assertEqual(L[key], lay[prefix][label], f"{game} {prefix}{label}")
                        checked += 1
                self.assertGreaterEqual(checked, 9, f"{game} {prefix}")

    def test_all_games_have_all_symbols(self):
        for game in games.GAMES:
            g = games.GameData(game)
            self.assertGreaterEqual(len(g.addr), 30)
            for v in g.addr.values():
                self.assertTrue(0xC000 <= v < 0xE000)


class TestNames(unittest.TestCase):
    def test_gen1_internal_index(self):
        g = games.GameData("red")
        self.assertEqual(g.species(0x99), {"id": 0x99, "name": "Bulbasaur", "dex": 1})
        self.assertEqual(g.species(0x54)["name"], "Pikachu")
        self.assertEqual(g.move(1), "Pound")
        self.assertEqual(g.item(0xC4), "HM01")
        self.assertEqual(g.trainer_const(0x2B), "RIVAL3")

    def test_gen2(self):
        g = games.GameData("crystal")
        self.assertEqual(g.species(155)["name"], "Cyndaquil")
        self.assertEqual(g.trainer_const(0x3F), "RED")
        self.assertEqual(g.badge_names[:2], ["Zephyr", "Hive"])
        self.assertTrue(g.map_name(1, 1).startswith("Olivine"))

    def test_detect(self):
        for title, gid in [(b"POKEMON YELLOW", "yellow"), (b"POKEMON RED", "red"), (b"POKEMON_GLD", "gold"),
                           (b"PM_CRYSTAL", "crystal"), (b"POKEMON_SLV", "silver"), (b"POKEMON BLUE", "blue")]:
            hdr = bytearray(0x150)
            hdr[0x134:0x134 + len(title)] = title
            self.assertEqual(games.detect(hdr), gid)
        self.assertIsNone(games.detect(bytearray(0x150)))


def starter(fg, species="Charmander", level=5, hp=20):
    move = fg.g.moves[9]  # Scratch in both gens
    return {"species": species, "level": level, "hp": hp, "maxhp": 20, "moves": [move, fg.g.moves[44]], "nickname": species}


class TestDecode(unittest.TestCase):
    def check_game(self, game):
        fg = FakeGame(game)
        fg.set_party([starter(fg), dict(starter(fg, "Pidgey", 4, 15), dvs=(0x11, 0x22), nickname="BIRD")])
        fg.set_badges(0b101)
        fg.set_map(5, 2 if fg.gen == 2 else None)
        fg.set_bag([(1, 3)])
        snap = decode.Decoder(fg.g, memory.WramImage(fg.image())).snapshot()
        self.assertEqual(snap["player"], {"name": "ASH", "id": 12345, "money": 3000})
        self.assertEqual(snap["playtime"], 3723)
        self.assertEqual(snap["badges"]["count"], 2)
        self.assertEqual(snap["badges"]["names"], [fg.g.badge_names[0], fg.g.badge_names[2]])
        p = snap["party"]
        self.assertEqual(len(p), 2)
        self.assertEqual(p[0]["species"]["name"], "Charmander")
        self.assertEqual(p[0]["species"]["dex"], 4)
        self.assertEqual((p[0]["level"], p[0]["hp"], p[0]["max_hp"]), (5, 20, 20))
        self.assertEqual([m["name"] for m in p[0]["moves"]], [fg.g.moves[9], fg.g.moves[44]])
        self.assertEqual(p[0]["moves"][0]["pp"], 20)
        self.assertEqual(p[1]["nickname"], "BIRD")
        self.assertEqual(p[1]["ot_id"], 12345)
        self.assertEqual(p[0]["dvs"], {"hp": 6, "atk": 10, "def": 5, "spe": 3, "spc": 12})
        self.assertEqual(snap["bag"][0]["name"], "Master Ball")
        self.assertEqual(snap["battle"], {"kind": "none"})
        return fg, snap

    def test_all_games(self):
        for game in games.GAMES:
            with self.subTest(game=game):
                self.check_game(game)

    def test_gen2_extras(self):
        fg = FakeGame("crystal")
        fg.set_party([dict(starter(fg), dvs=(0xAA, 0xAA), item=1)])
        snap = decode.Decoder(fg.g, memory.WramImage(fg.image())).snapshot()
        self.assertTrue(snap["party"][0]["shiny"])
        self.assertEqual(snap["party"][0]["held_item"], "Master Ball")

    def test_garbage_is_rejected(self):
        g = games.GameData("crystal")
        ram = bytearray(0x2000)
        ram[g.addr["wPartyCount"] - 0xC000] = 9
        self.assertIsNone(decode.Decoder(g, memory.WramImage(ram)).snapshot())
        ram[g.addr["wPartyCount"] - 0xC000] = 1   # one mon with level 0: title-screen junk
        self.assertIsNone(decode.Decoder(g, memory.WramImage(ram)).snapshot())

    def test_trainer_battle(self):
        for game, boss in [("yellow", "BROCK"), ("crystal", "FALKNER")]:
            fg = FakeGame(game)
            fg.set_party([starter(fg)])
            fg.start_battle("trainer", enemy=dict(species="Geodude", level=12, hp=30, maxhp=30, moves=[fg.g.moves[32]]),
                            trainer_const=boss, enemy_party=[dict(species="Geodude", level=12, maxhp=30, moves=[fg.g.moves[32]]),
                                                             dict(species="Onix", level=14, maxhp=40, moves=[fg.g.moves[32]])])
            b = decode.Decoder(fg.g, memory.WramImage(fg.image())).snapshot()["battle"]
            self.assertEqual(b["kind"], "trainer")
            self.assertEqual(b["trainer"]["const"], boss)
            self.assertEqual([e["species"]["name"] for e in b["enemy_party"]], ["Geodude", "Onix"])
            self.assertEqual(b["enemy_party"][1]["level"], 14)
            self.assertEqual(b["enemy_mon"]["species"]["name"], "Geodude")
            self.assertEqual(b["player_mon"]["species"]["name"], "Charmander")
            self.assertEqual(b["player_slot"], 1)


class TestTracker(unittest.TestCase):
    def make(self, game, ruleset="kaizo"):
        fg = FakeGame(game)
        mem = memory.CallableMemory(lambda a, n: fg.ram[a - 0xC000:a - 0xC000 + n])
        tr = Tracker(game, mem, ruleset, attempt=7, clock=Clock())
        return fg, tr

    def test_kaizo_run_to_death(self):
        for game in ("yellow", "crystal"):
            with self.subTest(game=game):
                fg, tr = self.make(game)
                self.assertEqual(types(tr.update()), [])           # empty party at the start
                fg.set_party([starter(fg)])
                self.assertEqual(types(tr.update()), ["starter"])
                p = starter(fg, level=6)
                fg.set_party([p])
                self.assertEqual(types(tr.update()), ["level_up"])
                fg.set_badges(1)
                ev = tr.update()
                self.assertEqual(types(ev), ["badge"])
                self.assertEqual(ev[0]["badge"], fg.g.badge_names[0])
                boss = "BROCK" if fg.gen == 1 else "FALKNER"
                fg.start_battle("trainer", enemy=dict(species="Geodude", level=12, hp=30, maxhp=30, moves=[fg.g.moves[32]]),
                                trainer_const=boss, enemy_party=[dict(species="Geodude", level=12, maxhp=30, moves=[fg.g.moves[32]])])
                ev = tr.update()
                self.assertEqual(types(ev), ["battle_start"])
                fg.set_enemy("Geodude", 12, 0, 30, [fg.g.moves[32]])
                tr.update()
                fg.end_battle()
                ev = tr.update()
                self.assertEqual(types(ev), ["battle_end", "boss_defeated"])
                self.assertEqual(ev[0]["outcome"], "won")
                # A wild battle where our Pokemon goes down
                fg.start_battle("wild", enemy=dict(species="Rattata", level=9, hp=20, maxhp=20, moves=[fg.g.moves[32]]))
                self.assertEqual(types(tr.update()), ["battle_start"])
                fg.set_battle_hp(0)                                  # party struct still says 20 HP
                self.assertEqual(types(tr.update()), [])             # first 0-HP read is not trusted yet
                ev = tr.update()
                self.assertEqual(types(ev), ["faint", "game_over"])
                self.assertEqual(ev[1]["result"], "lost")
                self.assertEqual(ev[0]["battle"]["enemy_mon"]["species"]["name"], "Rattata")
                s = tr.summary()
                self.assertEqual(s["deaths"][0]["opponent"], "wild Rattata Lv9")
                self.assertEqual(s["starter"]["species"], "Charmander")
                self.assertEqual(s["bosses"], [fg.g.trainer_class(fg.g.class_ids[boss])])
                self.assertEqual(s["attempt"], 7)
                self.assertEqual(types(tr.update()), [])             # nothing after game over

    def test_standard_needs_wipe(self):
        fg, tr = self.make("crystal", "standard")
        fg.set_party([starter(fg), dict(starter(fg, "Pidgey", 4, 15), dvs=(0x11, 0x22))])
        tr.update()
        fg.set_mon_hp(1, 0)
        tr.update()
        ev = tr.update()
        self.assertEqual(types(ev), ["faint"])
        fg.set_mon_hp(2, 0)
        tr.update()
        ev = tr.update()
        self.assertEqual(types(ev), ["faint", "game_over"])
        self.assertIn("Every party", ev[1]["reason"])

    def test_evolution_catch_moves_location(self):
        fg, tr = self.make("crystal")
        fg.set_party([starter(fg)])
        tr.update()
        fg.set_party([dict(starter(fg, "Charmeleon", 16, 40), maxhp=45)])
        self.assertEqual(types(tr.update()), ["evolved", "level_up"])
        p = dict(starter(fg, "Charmeleon", 16, 40), maxhp=45, moves=[fg.g.moves[9], fg.g.moves[51]])
        fg.set_party([p])
        ev = tr.update()
        self.assertEqual(types(ev), ["moves"])
        self.assertEqual(ev[0]["learned"], [fg.g.moves[51]])
        fg.set_party([p, dict(starter(fg, "Pidgey", 4, 15), dvs=(0x11, 0x22))])
        self.assertEqual(types(tr.update()), ["caught"])
        fg.set_map(3, 4)
        ev = tr.update()
        self.assertEqual(types(ev), ["location"])

    def test_gen2_win_vs_red(self):
        fg, tr = self.make("crystal")
        fg.set_party([starter(fg, level=80, hp=20)])
        tr.update()
        fg.start_battle("trainer", enemy=dict(species="Pikachu", level=81, hp=0, maxhp=200, moves=[fg.g.moves[84]]),
                        trainer_const="RED", enemy_party=[dict(species="Pikachu", level=81, maxhp=200, moves=[fg.g.moves[84]])])
        tr.update()
        fg.end_battle()
        ev = tr.update()
        self.assertEqual(types(ev), ["battle_end", "boss_defeated", "game_over"])
        self.assertEqual(ev[-1]["result"], "won")

    def test_gen1_win_hall_of_fame(self):
        fg, tr = self.make("yellow")
        fg.set_party([starter(fg, level=60, hp=20)])
        fg.set_map(0x78)  # Champion's Room
        tr.update()
        fg.start_battle("trainer", enemy=dict(species="Pidgeot", level=61, hp=0, maxhp=200, moves=[fg.g.moves[16]]),
                        trainer_const="RIVAL3", enemy_party=[dict(species="Pidgeot", level=61, maxhp=200, moves=[fg.g.moves[16]])])
        tr.update()
        fg.end_battle()
        ev = tr.update()
        self.assertEqual(types(ev), ["battle_end", "boss_defeated", "game_over"])
        self.assertEqual(ev[-1]["result"], "won")

    def test_gen1_blackout_flag(self):
        fg, tr = self.make("red", "standard")
        fg.set_party([starter(fg)])
        tr.update()
        fg.start_battle("wild", enemy=dict(species="Rattata", level=9, hp=20, maxhp=20, moves=[fg.g.moves[32]]))
        tr.update()
        fg.set_battle_hp(0)
        fg.end_battle(lost=True)
        ev = tr.update() + tr.update()
        self.assertEqual(types(ev), ["battle_end", "game_over"])
        self.assertEqual(ev[0]["outcome"], "lost")

    def test_original_ignores_faints_and_blackouts(self):
        fg, tr = self.make("red", "original")
        fg.set_party([starter(fg)])
        tr.update()
        fg.start_battle("wild", enemy=dict(species="Rattata", level=9, hp=20, maxhp=20, moves=[fg.g.moves[32]]))
        tr.update()
        fg.set_mon_hp(1, 0)
        fg.set_battle_hp(0)
        fg.end_battle(lost=True)
        ev = tr.update() + tr.update() + tr.update()
        self.assertIn("faint", types(ev))                       # still logged
        self.assertNotIn("game_over", types(ev))                # but no Ironmon death rules
        self.assertFalse(tr.over)

    def test_original_lost_to_final_boss(self):
        fg, tr = self.make("crystal", "original")
        fg.set_party([starter(fg, level=50, hp=20)])
        tr.update()
        fg.start_battle("trainer", enemy=dict(species="Pikachu", level=81, hp=200, maxhp=200, moves=[fg.g.moves[84]]),
                        trainer_const="RED", enemy_party=[dict(species="Pikachu", level=81, maxhp=200, moves=[fg.g.moves[84]])])
        tr.update()
        fg.set_battle_hp(0)          # our last Pokemon goes down against Red
        fg.end_battle(lost=True)
        ev = tr.update() + tr.update()
        self.assertEqual(ev[-1]["type"], "game_over")
        self.assertEqual(ev[-1]["result"], "lost")
        self.assertIn("Lost to", ev[-1]["reason"])

    def test_original_win_vs_red(self):
        fg, tr = self.make("crystal", "original")
        fg.set_party([starter(fg, level=80, hp=20)])
        tr.update()
        fg.start_battle("trainer", enemy=dict(species="Pikachu", level=81, hp=0, maxhp=200, moves=[fg.g.moves[84]]),
                        trainer_const="RED", enemy_party=[dict(species="Pikachu", level=81, maxhp=200, moves=[fg.g.moves[84]])])
        tr.update()
        fg.end_battle()
        ev = tr.update()
        self.assertEqual(ev[-1]["result"], "won")

    def test_new_game_detected(self):
        fg, tr = self.make("crystal")
        fg.set_party([starter(fg)])
        fg.set_time(2, 0, 0)
        tr.update()
        fg.set_time(0, 0, 5)
        fg.set_party([])
        ev = tr.update()
        self.assertEqual(types(ev), ["new_game", "session"])
        fg.set_party([starter(fg, "Totodile")])
        ev = tr.update()
        self.assertEqual(types(ev), ["starter"])


class TestFilesAndSession(unittest.TestCase):
    def test_dump_roundtrip_and_session(self):
        fg = FakeGame("crystal")
        fg.set_party([starter(fg)])
        with tempfile.TemporaryDirectory() as d:
            s = Session(d, ruleset="kaizo", attempt=3)
            self.assertEqual(s.poll(), [])                      # no dump yet
            with open(os.path.join(d, "wram.bin"), "wb") as f:
                f.write(memory.build_dump(1, "PM_CRYSTAL", fg.image()))
            ev = s.poll()
            self.assertEqual(types(ev), ["session"])
            self.assertEqual(s.poll(), [])                      # same file, nothing new
            st = json.load(open(os.path.join(d, "state.json"), encoding="utf-8"))
            self.assertEqual(st["snapshot"]["party"][0]["species"]["name"], "Charmander")
            self.assertEqual(st["summary"]["attempt"], 3)
            fg.set_party([starter(fg, level=7)])
            os.utime  # make sure mtime differs on fast filesystems
            with open(os.path.join(d, "wram.bin"), "wb") as f:
                f.write(memory.build_dump(2, "PM_CRYSTAL", fg.image()))
            os.utime(os.path.join(d, "wram.bin"), ns=(1, 2_000_000_000_000_000_000))
            self.assertEqual(types(s.poll()), ["level_up"])
            lines = open(os.path.join(d, "events.jsonl"), encoding="utf-8").read().splitlines()
            self.assertEqual([json.loads(x)["type"] for x in lines], ["session", "level_up"])
            with open(os.path.join(d, "requests.jsonl"), "a") as f:
                f.write('{"type":"roll","t":1}\n{"type":"ro')
            self.assertEqual(s.requests(), [{"type": "roll", "t": 1}])
            with open(os.path.join(d, "requests.jsonl"), "a") as f:
                f.write('ll","t":2}\n')
            self.assertEqual(s.requests(), [{"type": "roll", "t": 2}])
            s.set_overlay("Attempt 3")
            self.assertEqual(open(os.path.join(d, "overlay.txt")).read(), "Attempt 3")
            cfg = s.bridge_config(script_dir=d, roll_command='"C:/x y/python.exe" roll')
            self.assertIn("roll_command", open(cfg).read())


class TestSettingsAndRules(unittest.TestCase):
    def test_strings_are_valid(self):
        for k, s in settings.STRINGS.items():
            name = settings.check_string(s)
            self.assertIn(name, ("Pokemon Yellow (U)", "Pokemon Crystal (U 1.1)"))

    def test_rnqs_files(self):
        for k, s in settings.STRINGS.items():
            raw = open(settings.settings_path(k), "rb").read()
            version, n = struct.unpack(">ii", raw[:8])
            self.assertEqual(version, 321)
            self.assertEqual(raw[8:].decode("ascii"), s[3:])
            self.assertEqual(n, len(s) - 3)

    def test_strings_match_launcher_catalog(self):
        """The launcher's catalog reads Gen 1/2 recipes from this module; together they must use every string here."""
        launcher = os.path.abspath(os.path.join(ROOT, "..", "..", "Launcher"))
        if not os.path.exists(os.path.join(launcher, "app", "catalog.py")):
            self.skipTest("launcher not present")
        sys.path.insert(0, launcher)
        try:
            from app import catalog
        finally:
            sys.path.remove(launcher)
        used = set()
        for g in catalog.GAMES:
            if g["gen"] not in (1, 2):
                continue
            for rs in catalog.RULESET_INFO:
                try:
                    r = catalog.ruleset(g["id"], rs)
                except catalog.ManifestMissing as e:
                    self.fail(f"catalog can't read the gen12 manifest: {e}")
                if r:
                    used.update(r["steps"])
                    if r.get("prereq"):
                        used.add(r["prereq"])
        self.assertEqual(used, set(settings.STRINGS.values()))

    def test_recipes(self):
        r = settings.recipe("yellow", "kaizo")
        self.assertEqual(r["steps"], ["gen1_part1", "gen1_part2"])
        self.assertEqual(settings.recipe("yellow", "survival")["steps"][0], "gen1_part1_survival")
        self.assertEqual(settings.recipe("yellow", "kaizo", gen1_patched=True)["steps"], ["gen1_part1"])
        r = settings.recipe("crystal", "kaizo")
        self.assertEqual((r["source"], r["steps"], r["patches"]), ("gen2_prereq60", ["gen2_kaizo"], ["pseudo_fluct_crystal"]))
        self.assertIsNone(settings.recipe("crystal", "standard")["source"])
        self.assertFalse(settings.recipe("gold", "kaizo")["official"])
        self.assertIsNone(settings.recipe("yellow", "superkaizo"))
        for g in ("red", "blue", "yellow", "gold", "silver", "crystal"):
            r = settings.recipe(g, "original")
            self.assertEqual((r["patches"], r["source"], r["steps"]), ([], None, []), g)   # vanilla: no Crystal patch either
        with tempfile.TemporaryDirectory() as d:
            rom = os.path.join(d, "Crystal.gbc")
            open(rom, "wb").write(b"vanilla rom")
            out = settings.make_seed("crystal", "original", rom, os.path.join(d, "s", "o.gbc"), "java", "zx.jar", os.path.join(d, "w"))
            self.assertEqual(open(out, "rb").read(), b"vanilla rom")                    # a copy; nothing randomized
            self.assertEqual(open(rom, "rb").read(), b"vanilla rom")
        m = gen12.manifest()
        for g in m["games"].values():
            self.assertEqual(g["rulesets"]["original"]["steps"], [])
            self.assertEqual(g["rulesets"]["original"]["patches"], [])
        self.assertEqual(m["modes"]["original"]["run_ends"], "final_boss")
        ids = [r["id"] for r in rules.ruleset(1, "original", "yellow")["rules"]]
        self.assertEqual(ids, ["orig.vanilla", "orig.no_rules", "orig.result", "g1.win"])

    def test_decoded_settings_make_sense(self):
        """Decode with the Gen 3 rulesets module's ZX decoder, if present (read-only use)."""
        tools = os.path.join(ROOT, "..", "rulesets", "tools")
        if not os.path.exists(os.path.join(tools, "zxsettings.py")):
            self.skipTest("rulesets decoder not present")
        sys.path.insert(0, tools)
        import zxsettings as z
        d = {k: z.decode(s) for k, s in settings.STRINGS.items()}
        for k in ("gen1_part1", "gen1_part1_survival", "gen2_standard", "gen2_kaizo", "gen2_survival"):
            self.assertEqual(d[k]["trainersLevelModifier"], 50, k)
            self.assertEqual(d[k]["wildLevelModifier"], 50, k)
            self.assertEqual(d[k]["startersMod"], "COMPLETELY_RANDOM", k)
        self.assertEqual(d["gen1_part2"]["selectedEXPCurve"], "SLOW")       # Med-Slow -> Slow pass
        self.assertEqual(d["gen1_part2"]["movesetsMod"], "UNCHANGED")       # changes nothing else
        self.assertEqual(d["gen2_prereq60"]["trainersLevelModifier"], 6)    # 1.06 x 1.5 = ~1.6
        self.assertFalse(d["gen1_part1"]["evosForceChange"])               # gist: Force Change off in Gen 1
        self.assertTrue(d["gen2_kaizo"]["keepFieldMoveTMs"])                # gist: Keep Field Move TMs on
        self.assertEqual(d["gen1_part1_survival"]["tmsHmsCompatibilityMod"], "FULL")

    def test_make_seed_order(self):
        """make_seed runs the passes in the right order and caches the Gen 2 60% source ROM (randomizer mocked)."""
        calls = []

        def fake(java, jar, settings_file, rom_in, rom_out, log=True):
            calls.append((os.path.basename(settings_file), os.path.basename(rom_in), os.path.basename(rom_out)))
            open(rom_out, "wb").write(b"x")
            open(os.path.splitext(rom_out)[0] + ".log", "w").write("log")
            return rom_out

        real = settings.randomize
        settings.randomize = fake
        try:
            with tempfile.TemporaryDirectory() as d:
                rom = os.path.join(d, "Crystal.gbc")
                open(rom, "wb").write(b"rom")
                out = settings.make_seed("crystal", "kaizo", rom, os.path.join(d, "seed1.gbc"), "java", "zx.jar", os.path.join(d, "w"))
                settings.make_seed("crystal", "kaizo", rom, os.path.join(d, "seed2.gbc"), "java", "zx.jar", os.path.join(d, "w"))
                self.assertEqual([c[0] for c in calls], ["Gen2 60 Percent Prereq.rnqs", "Gen2 Kaizo.rnqs", "Gen2 Kaizo.rnqs"])
                self.assertTrue(calls[1][1].startswith("crystal 60 source"))
                self.assertTrue(out.endswith("seed1.gbc"))
                calls.clear()
                rom = os.path.join(d, "Yellow.gb")
                open(rom, "wb").write(b"rom")
                settings.make_seed("yellow", "survival", rom, os.path.join(d, "y.gbc"), "java", "zx.jar", os.path.join(d, "w"))
                self.assertEqual([c[0] for c in calls], ["Gen1 Part1 Survival.rnqs", "Gen1 Part2 Slow EXP.rnqs"])
                self.assertEqual(calls[1][1], calls[0][2])
                self.assertTrue(os.path.exists(os.path.join(d, "y.part1.log")))
        finally:
            settings.randomize = real

    def test_manifest(self):
        m = gen12.manifest()
        self.assertEqual(set(m["games"]), set(games.GAMES))
        for g in m["games"].values():
            for r in g["rulesets"].values():
                for p in r["steps"] + ([r["source_settings"]] if r["source_settings"] else []):
                    self.assertTrue(os.path.exists(os.path.join(ROOT, p)), p)

    def test_rules(self):
        k = rules.ruleset(1, "kaizo")
        ids = [r["id"] for r in k["rules"]]
        self.assertIn("std.wipe", ids)
        self.assertIn("kz.one_mon", ids)
        self.assertIn("g1.bst", ids)
        self.assertNotIn("g2.win", ids)
        self.assertEqual(k["run_ends"], "first_faint")
        self.assertEqual(rules.ruleset(2, "standard")["run_ends"], "party_wipe")
        s = [r["id"] for r in rules.ruleset(1, "survival")["rules"]]
        self.assertIn("g1.trapping_survival", s)
        self.assertNotIn("g1.trapping", s)

    def test_rules_generic_across_games(self):
        # base mode rules name no generation; those details live in game_rules
        for m in rules.RULES["modes"].values():
            for r in m["rules"]:
                self.assertNotRegex(r["text"], r"Gen [12]|lab fight|Crystal|Kanto", r["id"])
        sk = [r["id"] for r in rules.ruleset(1, "superkaizo", "yellow")["rules"]]
        self.assertIn("g1.skz_levels", sk); self.assertIn("g1.skz_bst", sk)
        s2 = [r["id"] for r in rules.ruleset(2, "survival", "crystal")["rules"]]
        for rid in ("g2.banned_items", "g2.more_banned_items", "g2.no_thief", "g2.growth", "g2.kanto_heals", "g2.stone_favors"):
            self.assertIn(rid, s2)
        self.assertNotIn("g2.growth", [r["id"] for r in rules.ruleset(2, "survival", "gold")["rules"]])
        self.assertIn("g2.growth", [r["id"] for r in rules.ruleset(2, "survival")["rules"]])   # no game: everything
        self.assertNotIn("g2.banned_items", [r["id"] for r in rules.ruleset(1, "standard", "red")["rules"]])


class TestLuaBridge(unittest.TestCase):
    """Runs lua/gen12_bridge.lua in BizHawk's own Lua 5.4 DLL with the BizHawk API mocked."""

    def test_bridge_writes_dump(self):
        import lua_harness
        lua = lua_harness.find_lua()
        if not lua:
            self.skipTest("lua54.dll not found")
        fg = FakeGame("yellow")
        fg.set_party([starter(fg)])
        with tempfile.TemporaryDirectory() as d:
            Session(d).load_rom(os.path.join(d, "seed 2.gbc"))
            result = lua_harness.run_bridge(lua, os.path.join(ROOT, "lua", "gen12_bridge.lua"), d, fg.image(), b"POKEMON YELLOW",
                                            frames=70, hold_combo=True)
            self.assertEqual(result, "done", result)
            raw = open(os.path.join(d, "wram.bin"), "rb").read()
            frame, title, img = memory.parse_dump(raw)
            self.assertEqual(title, "POKEMON YELLOW")
            self.assertEqual(img.data, fg.image())
            reqs = [json.loads(x)["type"] for x in open(os.path.join(d, "requests.jsonl")).read().splitlines()]
            self.assertEqual(reqs, ["bridge_started", "loading", "roll"])
            self.assertFalse(os.path.exists(os.path.join(d, "load_rom.txt")))
            # and the Python side reads it
            s = Session(d, ruleset="kaizo")
            s.poll()
            self.assertEqual(s.state()["snapshot"]["party"][0]["species"]["name"], "Charmander")


if __name__ == "__main__":
    unittest.main()
