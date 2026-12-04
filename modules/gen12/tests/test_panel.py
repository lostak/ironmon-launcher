"""The Gen 1/2 info panel: ROM tables (romdata.py), the panel itself (panel.py), Session writing it, and the bridge
dumping ROM banks and drawing the panel. ROM banks are built here in pret's layouts; no real ROM is needed."""
import os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from gen12 import games, memory, panel, romdata  # noqa: E402
from gen12.session import Session  # noqa: E402
from test_gen12 import FakeGame, _read, starter  # noqa: E402

BANK = 0x4000


class Rom:
    """Writes table entries at their pret addresses into blank banks."""

    def __init__(self, game_id):
        self.sym = games.SYMBOLS[game_id]["rom"]
        self.banks = {b: bytearray(BANK) for b in romdata.ROM_BANKS[games.GAMES[game_id]["gen"]]}

    def put(self, label, data, index=0, size=0):
        bank, addr = self.sym[label]
        off = addr - BANK + index * size
        self.banks[bank][off:off + len(data)] = bytes(data)

    def put_at(self, bank, addr, data):
        self.banks[bank][addr - BANK:addr - BANK + len(data)] = bytes(data)

    def file(self):
        out = b"G12R" + bytes([1, len(self.banks)])
        for b, data in self.banks.items():
            out += bytes([b]) + bytes(data)
        return out


def crystal_rom():
    r = Rom("crystal")
    r.put("Moves", [33, 0, 35, 0, 242, 35, 0], 33 - 1, 7)          # Tackle: Normal, 35 power, 95%, 35 PP
    r.put("Moves", [52, 4, 40, 20, 255, 25, 10], 52 - 1, 7)         # Ember: Fire, 40, 100%, 25 PP
    r.put("Moves", [10, 0, 40, 0, 255, 35, 0], 10 - 1, 7)           # Scratch
    r.put("Moves", [45, 0, 0, 0, 255, 40, 0], 45 - 1, 7)            # Growl: no power
    base = bytearray(32); base[0] = 155; base[7] = base[8] = 20; base[22] = 3      # Cyndaquil: Fire, medium slow
    r.put("BaseData", base, 155 - 1, 32)
    base4 = bytearray(32); base4[7] = base4[8] = 20; base4[22] = 3                # Charmander (dex 4)
    r.put("BaseData", base4, 4 - 1, 32)
    r.put("EvosAttacksPointers", [0x00, 0x70], 155 - 1, 2)          # -> 10:7000
    r.put_at(0x10, 0x7000, [1, 14, 156, 0, 1, 33, 6, 108, 12, 52, 19, 98, 0])
    r.put("EvosAttacksPointers", [0x20, 0x70], 4 - 1, 2)            # -> 10:7020: happiness (night) evolution
    r.put_at(0x10, 0x7020, [4, 3, 5, 0, 1, 10, 9, 45, 0])
    r.put("TypeMatchups", [20, 22, 20, 20, 21, 5, 20, 20, 5, 0xFE, 0, 8, 0, 0xFF])
    return r


class TestRomData(unittest.TestCase):
    def test_growth_curves(self):
        self.assertEqual([romdata.exp_for_level(3, n) for n in (1, 5, 6, 100)], [0, 135, 179, 1059860])
        self.assertEqual(romdata.exp_for_level(0, 10), 1000)
        self.assertEqual(romdata.exp_for_level(5, 100), 1250000)
        self.assertEqual(romdata.exp_for_level(4, 100), 800000)

    def test_crystal_tables(self):
        rd = romdata.RomData("crystal", romdata.parse_file(crystal_rom().file()))
        self.assertEqual(rd.move(52), {"type": "Fire", "power": 40, "accuracy": 100, "pp": 25, "effect": 4})
        self.assertEqual(rd.move(33)["accuracy"], 95)
        self.assertIsNone(rd.move(0))
        self.assertEqual(rd.types(155), ["Fire"])
        self.assertEqual(rd.exp_progress(155, 5, 150), {"to_next": 29, "next_level": 6, "percent": 34})
        self.assertEqual(rd.exp_progress(155, 100, 0)["to_next"], 0)
        evos, levels = rd.evos_and_moves(155)
        self.assertEqual(evos, [{"method": "level", "level": 14, "into": rd.game.species(156)["name"]}])
        self.assertEqual(levels, [1, 6, 12, 19])
        evos, levels = rd.evos_and_moves(4)
        self.assertEqual((evos[0]["method"], evos[0]["when"], levels), ("happiness", "night", [1, 9]))
        self.assertEqual(panel.evolution_text(evos, 5), "Evo: happy (night)")
        chart = rd.type_chart()
        self.assertEqual((chart[("Fire", "Grass")], chart[("Fire", "Water")], chart[("Normal", "Ghost")]), (2.0, 0.5, 0.0))
        self.assertEqual(rd.effectiveness("Fire", ["Grass", "Grass"], chart), 2.0)      # a repeated type counts once
        self.assertEqual(rd.effectiveness("Fire", ["Water", "Fire"], chart), 0.25)

    def test_gen1_internal_index_and_mew(self):
        r = Rom("red")
        g = games.GameData("red")
        char = next(i for i, s in g._species.items() if s["name"] == "Charmander")
        mew = next(i for i, s in g._species.items() if s["dex"] == 151)
        b = bytearray(28); b[0] = 4; b[6] = b[7] = 20; b[19] = 3
        r.put("BaseStats", b, 4 - 1, 28)
        m = bytearray(28); m[0] = 151; m[6] = m[7] = 24; m[19] = 3
        r.put("MewBaseStats", m)
        r.put("Moves", [52, 4, 40, 20, 255, 25], 52 - 1, 6)
        r.put("EvosMovesPointerTable", [0x00, 0x7f], char - 1, 2)
        r.put_at(0x0E, 0x7F00, [1, 16, 0xB2, 0, 9, 52, 15, 43, 0])
        r.put("TypeEffects", [21, 20, 20, 0xFF])
        rd = romdata.RomData("red", romdata.parse_file(r.file()))
        self.assertEqual((rd.types(char), rd.types(mew)), (["Fire"], ["Psychic"]))
        self.assertEqual(rd.growth_rate(char), 3)
        self.assertEqual(rd.move(52)["pp"], 25)
        evos, levels = rd.evos_and_moves(char)
        self.assertEqual((evos[0]["level"], levels), (16, [9, 15]))
        self.assertEqual(rd.type_chart(), {("Water", "Fire"): 2.0})

    def test_bad_files(self):
        for data in (b"", b"G12W\x01\x00", b"G12R\x02\x00", b"G12R\x01\x01\x0e" + b"\x00" * 10):
            self.assertIsNone(romdata.parse_file(data))
        rd = romdata.RomData("crystal", {})
        self.assertEqual((rd.move(1), rd.types(1), rd.exp_progress(1, 5, 0), rd.evos_and_moves(1), rd.type_chart()),
                         (None, None, None, ([], []), {}))


def snap(mon, battle=None, gen=2):
    return {"gen": gen, "party": [mon], "battle": battle or {"kind": "none"}}


def cyndaquil(**kw):
    m = {"slot": 1, "species": {"id": 155, "name": "Cyndaquil", "dex": 155}, "nickname": "CYNDAQUIL", "level": 5,
         "hp": 18, "max_hp": 20, "status": None, "exp": 150, "held_item": "Leftovers",
         "stats": {"atk": 11, "def": 10, "spe": 13, "spa": 12, "spd": 11},
         "moves": [{"id": 33, "name": "Tackle", "pp": 30, "pp_ups": 1}, {"id": 52, "name": "Ember", "pp": 0, "pp_ups": 0},
                   {"id": 45, "name": "Growl", "pp": 40, "pp_ups": 0}]}
    m.update(kw)
    return m


def texts(items):
    return [i[4] for i in items if i[0] == "T"]


class TestPanel(unittest.TestCase):
    def setUp(self):
        self.rd = romdata.RomData("crystal", romdata.parse_file(crystal_rom().file()))
        self.c = panel.DEFAULT_THEME

    def test_lead_outside_battle(self):
        items = panel.build(snap(cyndaquil()), self.rd, self.c)
        t = texts(items)
        for want in ("CYNDAQUIL", "Lv 5", "FIR", "HP 18/20", "Item: Leftovers", "Exp 29 to Lv 6",
                     "Evolves Lv 14, move Lv 6", "ATK 11", "SDF 11", "Tackle", "NOR", "30/42", "35", "95", "0/25", "-"):
            self.assertIn(want, t)
        ember_pp = next(i for i in items if i[0] == "T" and i[4] == "0/25")
        self.assertEqual(ember_pp[3], self.c["Negative_text"])               # out of PP shows red
        self.assertFalse(any(s.startswith("Atk+") for s in t))                # no stages outside battle

    def test_everything_fits_in_the_panel(self):
        long = cyndaquil(nickname="VERYLONGNAMEX", status="PAR", held_item="Mystery Berry Long",
                         stats={"atk": 999, "def": 999, "spe": 999, "spa": 999, "spd": 999}, level=99, exp=0)
        battle = {"kind": "trainer", "player_slot": 1, "player_stages": {"atk": 6, "def": -6, "spe": 2, "spa": -1, "acc": -2},
                  "enemy_mon": {"types": ["Grass"]}}
        for s in (snap(long), snap(long, battle), snap(cyndaquil(), battle)):
            items = panel.build(s, self.rd, self.c)
            for it in items:
                if it[0] == "T":
                    self.assertLessEqual(it[1] + 4.6 * len(it[4]), panel.WIDTH, it[4])
                    self.assertLessEqual(it[2] + panel.LINE, panel.HEIGHT, it[4])
                else:
                    self.assertLessEqual(it[1] + it[3], panel.WIDTH)
                    self.assertLessEqual(it[2] + it[4], panel.HEIGHT)

    def test_battle_stages_and_effectiveness(self):
        battle = {"kind": "wild", "player_slot": 1, "player_stages": {"atk": 1, "def": 0, "spe": -2},
                  "player_mon": {"moves": [{"id": 52, "pp": 7}]}, "enemy_mon": {"types": ["Grass"]}}
        items = panel.build(snap(cyndaquil(), battle), self.rd, self.c)
        t = texts(items)
        self.assertIn("Atk+1", t)
        self.assertIn("Spe-2", t)
        self.assertNotIn("Def+0", t)
        self.assertIn("7/25", t)                                              # live PP from the battle struct
        ember_power = [i for i in items if i[0] == "T" and i[4] == "40"]
        self.assertEqual(ember_power[0][3], self.c["Positive_text"])          # Fire into Grass
        water = dict(battle, enemy_mon={"types": ["Water"]})
        ember_power = [i for i in panel.build(snap(cyndaquil(), water), self.rd, self.c) if i[0] == "T" and i[4] == "40"]
        self.assertEqual(ember_power[0][3], self.c["Negative_text"])

    def test_the_pokemon_out_in_battle(self):
        second = cyndaquil(slot=2, nickname="SECOND")
        s = {"gen": 2, "party": [cyndaquil(), second], "battle": {"kind": "trainer", "player_slot": 2}}
        self.assertIn("SECOND", texts(panel.build(s, self.rd, self.c)))
        self.assertIn("CYNDAQUIL", texts(panel.build(dict(s, battle={"kind": "none"}), self.rd, self.c)))

    def test_without_rom_data_or_party(self):
        t = texts(panel.build(snap(cyndaquil()), None, self.c))
        self.assertIn("Tackle", t)
        self.assertFalse(any(x.startswith("Exp") for x in t))
        self.assertEqual(texts(panel.build({"party": []}, None, self.c))[1], "No Pokemon in your party yet")

    def test_render_and_theme(self):
        txt = panel.render([("T", 4, 3, "FFCC1A", "A|B"), ("R", 1, 2, 3, 4, "000000")], self.c)
        self.assertEqual(txt.splitlines(), ["G12P|1|150|144|16212B|323C44", "T|4|3|FFCC1A|A/B", "R|1|2|3|4|000000"])
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Settings.ini")
            with open(p, "w", encoding="utf-8") as f:
                f.write("[tracker]\nX=1\n[theme]\nDefault_text=abcdef\nHeader_text=#112233\nPositive_text=nothex\n")
            t = panel.theme(p)
            self.assertEqual((t["Default_text"], t["Header_text"], t["Positive_text"]), ("ABCDEF", "112233", "7ED36F"))
            self.assertEqual(panel.theme(os.path.join(d, "missing.ini")), panel.DEFAULT_THEME)

    def test_session_writes_the_panel(self):
        fg = FakeGame("crystal")
        fg.set_party([starter(fg)])
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "romdata.bin"), "wb") as f:
                f.write(crystal_rom().file())
            with open(os.path.join(d, "wram.bin"), "wb") as f:
                f.write(memory.build_dump(1, "PM_CRYSTAL", fg.image()))
            s = Session(d, tracker_settings=os.path.join(d, "none.ini"))
            s.poll()
            txt = _read(os.path.join(d, "panel.txt"))
            self.assertTrue(txt.startswith("G12P|1|150|144|"))
            self.assertIn("|CHARMANDER", txt)
            self.assertIn("Evo: happy (night), move Lv 9", txt)
            off = Session(os.path.join(d, "off"), show_panel=False)
            with open(os.path.join(d, "off", "wram.bin"), "wb") as f:
                f.write(memory.build_dump(1, "PM_CRYSTAL", fg.image()))
            off.poll()
            self.assertFalse(os.path.exists(os.path.join(d, "off", "panel.txt")))


class TestLayout(unittest.TestCase):
    """Measured with the bridge's real font (9 px Franklin Gothic Medium, whose widths match a live BizHawk
    screenshot): nothing runs into its neighbour or past the panel, for ordinary and worst-case Pokemon."""

    def setUp(self):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import preview_panel
        self.pp = preview_panel

    def test_sample_panels_have_no_overlaps(self):
        try:
            from PIL import ImageFont
            ImageFont.truetype(self.pp.FONT, 9)
        except (ImportError, OSError):
            self.skipTest("Pillow or Franklin Gothic Medium not available")
        found = []
        for label, text in self.pp.samples():
            found += [f"{label}: {p}" for p in self.pp.problems(text)]
        self.assertEqual(found, [])

    def test_problems_finds_collisions(self):
        text = panel.render([("T", 4, 3, "FFFFFF", "abcdefghij"), ("T", 10, 3, "FFFFFF", "x"), ("T", 140, 13, "FFFFFF", "wide")])
        found = self.pp.problems(text, measure=lambda s: 5 * len(s))
        self.assertEqual(len(found), 2)
        self.assertIn("runs into 'x'", found[0])
        self.assertIn("past the panel", found[1])

    def test_no_effect_colour_reads_on_the_background(self):
        self.assertEqual(panel._mix("EEF5F8", "16212B"), "828B91")
        self.assertEqual(panel._mix("zz", "16212B"), "zz")


class TestBridgePanel(unittest.TestCase):
    def test_bridge_dumps_rom_banks_and_draws_the_panel(self):
        import lua_harness
        lua = lua_harness.find_lua()
        if not lua:
            self.skipTest("lua54.dll not found")
        fg = FakeGame("yellow")
        fg.set_party([starter(fg)])
        with tempfile.TemporaryDirectory() as d:
            drawn = os.path.join(d, "panel.drawn").replace(chr(92), "/")
            with open(os.path.join(d, "panel.txt"), "w", encoding="utf-8") as f:
                f.write(panel.render([("T", 4, 3, "FFCC1A", "CHARMANDER"), ("R", 80, 12, 64, 2, "7ED36F")]))
            result = lua_harness.run_bridge(lua, os.path.join(ROOT, "lua", "gen12_bridge.lua"), d, fg.image(),
                                            b"POKEMON YELLOW", frames=25,
                                            extra_lua="local o = emu.frameadvance; emu.frameadvance = function() "
                                                      "if DRAWN then local f = io.open('" + drawn + "', 'w') "
                                                      "f:write(table.concat(DRAWN, ',') .. '|' .. tostring(PADDING)) f:close() end o() end")
            self.assertEqual(result, "done", result)
            banks = romdata.parse_file(_read(os.path.join(d, "romdata.bin"), "rb"))
            self.assertEqual(sorted(banks), [0x01, 0x0E, 0x0F])
            a = 0x0E * BANK + 5
            self.assertEqual(banks[0x0E][5], (a * 7 + a // BANK) % 256)
            drawn_text, padding = _read(os.path.join(d, "panel.drawn")).split("|")
            self.assertEqual(set(drawn_text.split(",")), {"CHARMANDER"})          # redrawn every 10 frames
            self.assertEqual(padding, "150")


if __name__ == "__main__":
    unittest.main()
