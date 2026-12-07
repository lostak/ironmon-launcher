"""The Pokedex tab's data (app/dex.py): read from the player's own Gen 3 ROM, cached in data/cache.

Extraction runs on the real Emerald ROM when it's there (skipped otherwise); the rest runs everywhere.
"""
import os
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
core = box.core
from app import dex  # noqa: E402  (the sandbox's copy)


class DexText(unittest.TestCase):
    def test_type_names_in_descriptions_are_title_case(self):
        raw = dex.enc("Ups GRASS moves in a pinch.") + b"\xff"
        self.assertEqual(dex.desc_text(raw), "Ups Grass moves in a pinch.")

    def test_pokemon_word(self):
        self.assertEqual(dex.dec(dex.enc("POKéMON") + b"\xff"), "Pokémon")

    def test_gen12_says_why(self):
        res = dex.data("red")
        self.assertIn("error", res)


@unittest.skipUnless(box.has_emerald, f"no Emerald ROM at {sandbox.REAL_EMERALD}")
class DexEmerald(unittest.TestCase):
    def test_emerald(self):
        d = dex.data("emerald")
        self.assertNotIn("error", d)
        by = {s["name"]: s for s in d["species"]}
        b = by["Bulbasaur"]
        self.assertEqual(sum(b["stats"]), 318)
        self.assertEqual(b["types"], ["Grass", "Poison"])
        self.assertIn("Nidoran♀", by)
        self.assertEqual(len(d["moves"]), 354)
        self.assertTrue(all(m["desc"] for m in d["moves"]))
        self.assertTrue(any("Grass" in a["desc"] for a in d["abilities"]))

    def test_sapphire_without_its_rom_uses_ruby_or_emerald(self):
        real = core.find_rom
        with mock.patch.object(core, "find_rom", lambda g: real(g) if g == "emerald" else None):
            d = dex.data("sapphire")
        self.assertNotIn("error", d)
        self.assertIn("Sapphire", d.get("note") or "")


if __name__ == "__main__":
    unittest.main()
