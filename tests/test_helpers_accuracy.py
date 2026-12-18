"""Small helpers that the screens lean on, checked against values worked out by hand: the Pokedex's gender ratios,
evolution methods, names and links (app/dex.py, no ROM needed), the Game tab look's colour maths and frame fitting
(app/skins.py), and how the stats module's answers are labelled and filtered on the way out (app/statslink.py)."""
import hashlib
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
core = box.core
from app import dex, skins, statslink  # noqa: E402  (the sandbox copies)


class DexGender(unittest.TestCase):
    def test_ratios(self):
        # the byte is the female share in 256ths; the Dex shows eighths
        self.assertEqual(dex._gender(0), "Always male")
        self.assertEqual(dex._gender(254), "Always female")
        self.assertEqual(dex._gender(255), "Genderless")
        self.assertEqual(dex._gender(31), "87.5% male, 12.5% female")    # starters
        self.assertEqual(dex._gender(63), "75% male, 25% female")
        self.assertEqual(dex._gender(127), "50% male, 50% female")
        self.assertEqual(dex._gender(191), "25% male, 75% female")
        self.assertEqual(dex._gender(223), "12.5% male, 87.5% female")   # 223/256*8 = 6.97 -> 7 eighths


class DexEvolutions(unittest.TestCase):
    def test_every_method(self):
        items = {0x5E: "Fire Stone", 0xC7: "Metal Coat"}
        e = dex._evo_text
        self.assertEqual(e(1, 0, items), "Friendship")
        self.assertEqual(e(2, 0, items), "Friendship (day)")
        self.assertEqual(e(3, 0, items), "Friendship (night)")
        self.assertEqual(e(4, 16, items), "Level 16")
        self.assertEqual(e(5, 0, items), "Trade")
        self.assertEqual(e(6, 0xC7, items), "Trade holding Metal Coat")
        self.assertEqual(e(6, 0x01, items), "Trade holding an item")
        self.assertEqual(e(7, 0x5E, items), "Fire Stone")
        self.assertEqual(e(7, 0x01, items), "An item")
        self.assertEqual(e(8, 20, items), "Level 20, Attack > Defense")
        self.assertEqual(e(9, 20, items), "Level 20, Attack = Defense")
        self.assertEqual(e(10, 20, items), "Level 20, Attack < Defense")
        self.assertEqual(e(11, 7, items), "Level 7 (depends on personality)")
        self.assertEqual(e(12, 7, items), "Level 7 (depends on personality)")
        self.assertEqual(e(13, 20, items), "Level 20")
        self.assertEqual(e(14, 20, items), "Level 20, with an empty party slot and a Poke Ball")
        self.assertEqual(e(15, 0, items), "Level up with high Beauty")
        self.assertEqual(e(0, 0, items), "Special")
        self.assertEqual(e(99, 0, items), "Special")


class DexNames(unittest.TestCase):
    def test_title_case_items(self):
        t = dex._title
        self.assertEqual(t("KING'S ROCK"), "King's Rock")
        self.assertEqual(t("HP UP"), "HP Up")
        self.assertEqual(t("PP MAX"), "PP Max")
        self.assertEqual(t("TM01"), "TM01")
        self.assertEqual(t("HM08"), "HM08")
        self.assertEqual(t(dex.dec(dex.enc("POKé BALL") + b"\xff")), "Poké Ball")

    def test_matching_keys(self):
        n = dex._norm
        self.assertEqual(n("Nidoran♀"), "NIDORANF")
        self.assertEqual(n("Nidoran♂"), "NIDORANM")
        self.assertEqual(n("Mr. Mime"), "MRMIME")
        self.assertEqual(n("Farfetch'd"), "FARFETCHD")
        self.assertEqual(n("Ho-Oh"), "HOOH")

    def test_text_round_trip(self):
        s = "BULBASAUR! It's 1/2 & ok?"
        self.assertEqual(dex.dec(dex.enc(s) + b"\xff"), s)
        self.assertEqual(dex._dec(b"\xbb\xbc\xff\xbd"), "AB")          # stops at the end byte
        self.assertEqual(dex._dec(b"\xbb\x99\xbc"), "AB")              # an unknown byte is dropped
        self.assertEqual(dex._dec(b"\x34\xa6"), "Lv5")

    def test_links(self):
        l = dex.links("Mr. Mime", 122)
        self.assertEqual(l, {"Bulbapedia": "https://bulbapedia.bulbagarden.net/wiki/Mr._Mime_(Pok%C3%A9mon)",
                             "Serebii": "https://www.serebii.net/pokedex-rs/122.shtml",
                             "PokemonDB": "https://pokemondb.net/pokedex/mr-mime"})
        self.assertEqual(dex.links("Nidoran♀", 29)["PokemonDB"], "https://pokemondb.net/pokedex/nidoran-f")
        self.assertEqual(dex.links("Nidoran♂", 32)["Serebii"], "https://www.serebii.net/pokedex-rs/032.shtml")
        self.assertEqual(dex.links("Farfetch'd", 83)["PokemonDB"], "https://pokemondb.net/pokedex/farfetchd")
        self.assertEqual(dex.links("Ho-Oh", 250)["PokemonDB"], "https://pokemondb.net/pokedex/ho-oh")
        m = dex.links("Double-Edge", 38, kind="move")
        self.assertEqual(m, {"Bulbapedia": "https://bulbapedia.bulbagarden.net/wiki/Double-Edge_(move)",
                             "Serebii": "https://www.serebii.net/attackdex/doubleedge.shtml",
                             "PokemonDB": "https://pokemondb.net/move/double-edge"})
        self.assertEqual(dex.links("Will-O-Wisp", 261, kind="move")["PokemonDB"], "https://pokemondb.net/move/will-o-wisp")


class DexData(unittest.TestCase):
    def test_errors(self):
        self.assertEqual(dex.data("nosuchgame"), {"error": "Pick a game."})
        self.assertIn("Gen 2", dex.data("crystal")["error"])
        with mock.patch.object(core, "find_rom", return_value=None):
            res = dex.data("firered")
        self.assertTrue(res["needsRom"])
        self.assertIn("ROM\\FireRed", res["error"])

    def test_sibling_rom(self):
        def find(g):
            if g == "ruby":
                raise OSError("unreadable folder")
            return {"ok": g == "sapphire", "path": f"/roms/{g}.gba"}
        with mock.patch.object(core, "find_rom", side_effect=find):
            self.assertEqual(dex._rom_for("ruby"), ("sapphire", "/roms/sapphire.gba"))
            self.assertEqual(dex._rom_for("emerald"), ("sapphire", "/roms/sapphire.gba"))   # Ruby is tried first
            self.assertEqual(dex._rom_for("firered"), (None, None))   # no FireRed or LeafGreen: never a Hoenn ROM

    def test_cached_data_and_the_sibling_note(self):
        """A cached extract for this exact ROM file (path, size, time, format) is used as it is; the ROM isn't read."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        rom = os.path.join(tmp, "LeafGreen.gba")
        with open(rom, "wb") as f:
            f.write(b"\0" * 64)
        st = os.stat(rom)
        key = hashlib.sha1(f"{rom}|{st.st_size}|{int(st.st_mtime)}|{dex.VERSION}".encode()).hexdigest()[:12]
        cache = os.path.join(core.CACHE, f"dex-leafgreen-{key}.json")
        os.makedirs(core.CACHE, exist_ok=True)
        with open(cache, "w", encoding="utf-8") as f:
            json.dump({"version": dex.VERSION, "species": [{"name": "Bulbasaur"}], "moves": []}, f)
        self.addCleanup(os.remove, cache)
        hit = lambda g: {"ok": True, "path": rom} if g == "leafgreen" else None
        with mock.patch.object(core, "find_rom", side_effect=hit), \
                mock.patch.object(core, "require_romtools", side_effect=AssertionError("read the ROM")):
            d = dex.data("firered")
        self.assertEqual((d["game"], d["gameId"], d["source"]), ("FireRed", "firered", "LeafGreen"))
        self.assertEqual(d["species"], [{"name": "Bulbasaur"}])
        self.assertIn("From your LeafGreen ROM", d["note"])
        # an older format in the cache: the ROM is read again and the cache rewritten
        with open(cache, "w", encoding="utf-8") as f:
            json.dump({"version": dex.VERSION - 1}, f)
        fresh = {"version": dex.VERSION, "species": [{"name": "Ivysaur"}], "moves": []}
        reader = mock.Mock()
        reader.roms.read_rom_bytes.return_value = b"rom bytes"
        with mock.patch.object(core, "find_rom", side_effect=hit), \
                mock.patch.object(core, "require_romtools", return_value=reader), \
                mock.patch.object(dex, "extract", return_value=fresh) as ex:
            d = dex.data("leafgreen")
        ex.assert_called_once_with(b"rom bytes")
        self.assertEqual((d["species"], d["source"]), ([{"name": "Ivysaur"}], "LeafGreen"))
        self.assertNotIn("note", d)                  # its own ROM
        with open(cache, encoding="utf-8") as f:
            self.assertEqual(json.load(f), fresh)
        # a ROM that can't be read says so
        reader.roms.read_rom_bytes.side_effect = OSError("locked")
        os.remove(cache)
        with mock.patch.object(core, "find_rom", side_effect=hit), \
                mock.patch.object(core, "require_romtools", return_value=reader):
            self.assertEqual(dex.data("leafgreen"), {"error": "Couldn't read LeafGreen.gba: locked"})
        open(cache, "wb").close()   # for the cleanup


class SkinMaths(unittest.TestCase):
    def test_shade(self):
        self.assertEqual(skins.shade("#000000", 0.5), "#808080")   # 127.5 rounds to 128
        self.assertEqual(skins.shade("#ffffff", -0.5), "#808080")
        self.assertEqual(skins.shade("#336699", 0.1), "#4775a3")   # 51+20.4, 102+15.3, 153+10.2
        self.assertEqual(skins.shade("#336699", -0.1), "#2e5c8a")  # 45.9, 91.8, 137.7
        self.assertEqual(skins.shade("#ff0000", -1), "#000000")
        self.assertEqual(skins.shade("#123456", 0), "#123456")
        self.assertEqual(skins.shade("123456", 1), "#ffffff")      # with or without the #

    def test_mix_and_contrast(self):
        self.assertEqual(skins.mix("#000000", "#ffffff", 0.25), "#404040")
        self.assertEqual(skins.mix("#ff0000", "#0000ff", 0.5), "#800080")
        self.assertEqual(skins.mix("#123456", "#abcdef", 0), "#123456")
        self.assertAlmostEqual(skins.luminance("#ffffff"), 1.0)
        self.assertEqual(skins.luminance("#000000"), 0.0)
        self.assertAlmostEqual(skins.contrast("#000000", "#ffffff"), 21.0)
        self.assertAlmostEqual(skins.contrast("#ffffff", "#000000"), 21.0)   # either order
        self.assertAlmostEqual(skins.contrast("#777777", "#ffffff"), 4.48, places=2)   # the classic just-fails grey
        self.assertEqual(skins.readable("#ffffff", ["#000000"]), "#ffffff")
        c = skins.readable("#777777", ["#ffffff"])   # nudged toward black just far enough
        self.assertGreaterEqual(skins.contrast(c, "#ffffff"), skins.TEXT_CONTRAST)
        self.assertLess(skins.contrast(skins.mix("#777777", "#000000", 0.0), "#ffffff"), skins.TEXT_CONTRAST)

    def test_fit(self):
        self.assertEqual(skins.fit(800, 600, None), (800, 600))
        self.assertEqual(skins.fit(800, 600, 1.5), (800, 533))          # GBA 3:2, width-bound
        self.assertEqual(skins.fit(1000, 400, 10 / 9), (444, 400))      # Game Boy 10:9, height-bound
        self.assertEqual(skins.fit(300, 200, 1.5), (300, 200))          # exact

    def test_marquee(self):
        self.assertEqual(skins.marquee_text("Emerald  ·  Kaizo  ·  Attempt 3"), ("EMERALD · KAIZO", "ATTEMPT 3"))
        self.assertEqual(skins.marquee_text("Red · Standard"), ("RED · STANDARD", ""))
        self.assertEqual(skins.marquee_text("Attempt 3"), ("ATTEMPT 3", ""))    # alone it is the title
        self.assertEqual(skins.marquee_text(""), ("IRONMON", ""))
        self.assertEqual(skins.marquee_text(None), ("IRONMON", ""))
        self.assertEqual(skins.marquee_text(" · · "), ("IRONMON", ""))

    def test_merged(self):
        m = skins.merged({"style": "arcade", "palette": "neon", "custom": {"accent": "#123456", "bg": "#abc", "shell": "#000000"}})
        self.assertEqual((m["style"], m["palette"]), ("arcade", "neon"))
        self.assertEqual(m["accent"], "#123456")                      # a whole #rrggbb overrides
        self.assertEqual(m["bg"], skins.PALETTES["neon"]["bg"])       # "#abc" doesn't
        self.assertNotIn("shell", m["custom"])                        # only the six colour keys are custom
        self.assertNotIn("name", m)
        d = skins.merged({"style": "nope", "palette": "nope"})
        self.assertEqual((d["style"], d["palette"], d["accent"]), ("dex", "dex", "#ffcc1a"))
        self.assertEqual(skins.merged(None)["shell"], "#c8261d")

    def test_tracker_theme(self):
        t = skins.tracker_theme(skins.merged({"palette": "dex"}))
        self.assertEqual(t["Default_text"], "EEF5F8")
        self.assertEqual(t["Header_text"], "FFCC1A")
        self.assertEqual(t["Upper_box_border"], "323C44")          # #16212b lightened 12%: 49.96, 59.64, 68.44
        self.assertEqual(t["Main_background"], "070A0D")
        self.assertEqual(t["Positive_text"], "7ED36F")
        self.assertTrue(all(len(v) == 6 and v == v.upper() for v in t.values()))


class FakeStats:
    def __init__(self):
        self.calls = []

    def dashboard(self, **kw):
        self.calls.append(("dashboard", kw))
        return {"profile": "emerald-kaizo@r4k2q", "rulesetName": "Kaizo"}

    def chart_svg(self, name, **kw):
        self.calls.append((name, kw))
        return "<svg/>"

    def recap(self, rec_id):
        raise KeyError(rec_id)


class StatsLink(unittest.TestCase):
    def setUp(self):
        self.s = FakeStats()
        p = mock.patch.object(statslink, "_stats", self.s)
        p.start()
        self.addCleanup(p.stop)
        labels = {("emerald", "kaizo@r4k2q"): "Run 4K2Q", ("emerald", "custom"): "Main · Everything random",
                  ("firered", "custom"): "Main run", ("emerald", "custom@r9"): "Speedy"}
        p = mock.patch.object(core, "run_label", side_effect=lambda g, r: labels[(g, r)])
        p.start()
        self.addCleanup(p.stop)

    def test_run_names(self):
        n = statslink._name_runs
        self.assertEqual(n({"profile": "emerald-kaizo@r4k2q", "rulesetName": "Kaizo"})["rulesetName"], "Kaizo · Run 4K2Q")
        self.assertEqual(n({"profile": "emerald-kaizo", "rulesetName": "Kaizo"})["rulesetName"], "Kaizo")   # the main run
        self.assertEqual(n({"profile": "emerald-custom", "rulesetName": "Custom"})["rulesetName"], "Custom · Everything random")
        self.assertEqual(n({"profile": "firered-custom", "rulesetName": "Custom"})["rulesetName"], "Custom")
        self.assertEqual(n({"profile": "emerald-custom@r9", "rulesetName": "Custom"})["rulesetName"], "Custom · Speedy")
        once = n({"profile": "emerald-kaizo@r4k2q", "rulesetName": "Kaizo"})
        self.assertEqual(n(once)["rulesetName"], "Kaizo · Run 4K2Q")   # never twice
        deep = n({"best": [{"profile": "emerald-kaizo@r4k2q", "rulesetName": "Kaizo"}], "x": {"y": [{"profile": 3}]}})
        self.assertEqual(deep["best"][0]["rulesetName"], "Kaizo · Run 4K2Q")
        self.assertEqual(n([1, "a", None]), [1, "a", None])

    def test_a_label_that_fails_is_noted_not_raised(self):
        with mock.patch.object(core, "note_error") as noted:
            out = statslink._name_runs({"profile": "emerald-kaizo@gone", "rulesetName": "Kaizo"})
        self.assertEqual(out["rulesetName"], "Kaizo")
        noted.assert_called_once_with("statslink._name_runs")

    def test_filters(self):
        statslink.dashboard({"game": "emerald", "ruleset": "", "gen": "3", "since": None, "evil": "x"})
        self.assertEqual(self.s.calls[-1], ("dashboard", {"game": "emerald", "gen": 3}))
        self.assertEqual(statslink.chart_svg("ends", {"w": "320", "title": "0", "profile": "emerald-kaizo"}), "<svg/>")
        self.assertEqual(self.s.calls[-1], ("ends", {"profile": "emerald-kaizo", "width": 320, "titled": False}))
        for w in ("259", "1201", "abc", "-300", ""):
            statslink.chart_svg("ends", {"w": w, "title": "1"})
            self.assertEqual(self.s.calls[-1], ("ends", {}), w)
        for w in ("260", "1200"):
            statslink.chart_svg("ends", {"w": w})
            self.assertEqual(self.s.calls[-1], ("ends", {"width": int(w)}), w)

    def test_missing_answers(self):
        self.assertIsNone(statslink.recap("emerald-kaizo#999"))
        self.assertIsNone(statslink.achievements())   # this stats object has none
        self.assertIsNone(statslink.replay("x"))
        with mock.patch.object(statslink, "_stats", False):
            self.assertIsNone(statslink.dashboard({}))
            self.assertIsNone(statslink.current())
            self.assertIsNone(statslink.compute())
            self.assertEqual(statslink.overlay_status()["available"], False)


if __name__ == "__main__":
    unittest.main()
