"""Favorites (3) and nemesis (1): app/picks.py, /api/picks, and the line in the Rules panel (autopilot 2026-12-04)."""
import json
import os
import unittest
import urllib.error
import urllib.request

import sandbox

box = sandbox.get()
from app import picks  # noqa: E402


class Picks(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: os.path.exists(picks.STORE) and os.remove(picks.STORE))

    def test_species_list_is_gen_1_to_3(self):
        sp = picks.species()
        self.assertEqual(len(sp), 386)
        self.assertEqual(picks.find(" ho-oh ")["name"], "Ho-Oh")
        self.assertEqual(picks.find("mudkip")["bst"], 310)
        self.assertTrue(picks.find("Latias")["legendary"])
        self.assertFalse(picks.find("Salamence").get("legendary"))   # pseudo-legendaries are fine
        self.assertEqual(sum(1 for s in sp if s.get("legendary")), 21)

    def test_rules(self):
        favs, nem, probs = picks.check(["mudkip", "", "Ralts", "Gible"], "zubat")
        self.assertEqual((favs, nem), (["Mudkip", "Ralts"], "Zubat"))
        self.assertIn("Gible isn't a Gen 1-3 Pokemon: choose a name from the list.", probs)
        self.assertIn("one favorite may be a legendary", picks.check(["Raikou", "Entei"], "")[2][0])
        self.assertIn("under 600 BST: Mew has 600", " ".join(picks.check(["Mew"], "")[2]))
        self.assertEqual(picks.check(["Raikou", "Mudkip"], "")[2], [])       # one legendary under 600: fine
        self.assertIn("favorite and your nemesis", picks.check(["Zubat"], "zubat")[2][0])
        self.assertIn("Only 3", " ".join(picks.check(["Mudkip", "Ralts", "Abra", "Eevee"], "")[2]))
        self.assertIn("twice", picks.check(["Mudkip", "mudkip"], "")[2][0])

    def test_every_refusal_says_what_to_do(self):
        for favs, nem in ((["Gible"], ""), (["Mudkip", "mudkip"], ""), (["Mudkip", "Ralts", "Abra", "Eevee"], ""),
                          (["Raikou", "Entei"], ""), (["Mew"], ""), ([], "Gible"), (["Zubat"], "zubat")):
            for said in picks.check(favs, nem)[2]:
                self.assertRegex(said, r"(?i)\b(choose|change|empty|keep)\b", said)

    def test_save_load_and_summary(self):
        self.assertEqual(picks.summary(), "")
        with self.assertRaises(ValueError):
            picks.save(["Mew"], "")
        self.assertFalse(os.path.exists(picks.STORE))                         # a refused save writes nothing
        picks.save(["mudkip", "Ralts", "Raikou"], "zubat")
        self.assertEqual(picks.load()["favorites"], ["Mudkip", "Ralts", "Raikou"])
        self.assertEqual(picks.summary(), "Favorites: Mudkip, Ralts, Raikou · Nemesis: Zubat")
        st = picks.status()
        self.assertEqual(st["favorites"][2]["bst"], 580)
        self.assertEqual(st["nemesis"]["name"], "Zubat")
        self.assertIn("Treecko", st["species"])

    def test_api(self):
        box.start_server()
        url = f"http://127.0.0.1:{box.port}/api/picks"

        def post(body):
            req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.load(r)
            except urllib.error.HTTPError as e:
                return e.code, json.load(e)
        st, d = post({"favorites": ["Rayquaza"], "nemesis": ""})
        self.assertEqual(st, 400)
        self.assertIn("600 BST", d["error"])
        st, d = post({"favorites": ["Torchic"], "nemesis": "Geodude"})
        self.assertEqual((st, d["favorites"][0]["name"], d["nemesis"]["name"]), (200, "Torchic", "Geodude"))
        with urllib.request.urlopen(url) as r:
            self.assertEqual(json.load(r)["favorites"][0]["name"], "Torchic")


if __name__ == "__main__":
    unittest.main()
