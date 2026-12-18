"""Ruleset variants: Kaizo Ironmon+ Touring and Minus, picked per run inside the ruleset's card (app/variants.py)."""
import json
import os
import unittest
import urllib.error
import urllib.request

import sandbox

box = sandbox.get()
core, catalog = box.core, box.catalog
from app import variants, rulebook   # noqa: E402  (the sandbox copies)

BASE = catalog.MANIFEST["emerald-kaizoplus"][0]["settings_string"]
MINUS = next(v for v in catalog.MANIFEST["emerald-kaizoplus"][0]["variants"] if v["id"] == "minus")["settings_string"]


class Variants(unittest.TestCase):
    def setUp(self):
        if os.path.exists(variants.STORE):
            os.remove(variants.STORE)

    def test_listed_for_every_kaizoplus_game(self):
        for g in ("emerald", "firered", "leafgreen"):
            self.assertEqual([v["id"] for v in variants.listed(g, "kaizoplus")], ["touring", "minus"], g)
        self.assertEqual(variants.listed("emerald", "kaizo"), [])
        st = {r["id"]: r for g in core.game_status() if g["id"] == "emerald" for r in g["rulesets"]}
        self.assertEqual([v["id"] for v in st["kaizoplus"]["variants"]], ["touring", "minus"])
        self.assertEqual(st["kaizo"]["variants"], [])

    def test_recipe_and_rules_follow_the_run(self):
        self.assertEqual(catalog.ruleset("emerald", "kaizoplus")["steps"], [BASE])
        self.assertEqual(rulebook.rules("emerald", "kaizoplus")["mode"], "kaizoplus")
        variants.choose("emerald", "kaizoplus@r1", "minus")
        r = catalog.ruleset("emerald", "kaizoplus@r1")
        self.assertEqual((r["steps"], r["variant"]["id"]), ([MINUS], "minus"))
        self.assertEqual(catalog.ruleset("emerald", "kaizoplus")["steps"], [BASE])   # the main run is its own
        self.assertEqual(rulebook.rules("emerald", "kaizoplus@r1")["mode"], "kaizoplus_minus")
        variants.choose("emerald", "kaizoplus", "touring")
        self.assertEqual(catalog.ruleset("emerald", "kaizoplus")["steps"], [BASE])  # Touring: same seed
        rb = rulebook.rules("emerald", "kaizoplus")
        self.assertEqual(rb["mode"], "kaizoplus_touring")
        self.assertGreater(len(rb["rules"]), len(rulebook.rules("emerald", "kaizoplus", exact=True)["rules"]))
        self.assertEqual(rulebook.rules("emerald", "kaizo@r9")["mode"], "kaizo")   # an extra run has its rules too
        with self.assertRaises(ValueError):
            variants.choose("emerald", "kaizoplus", "nope")

    def test_lock_after_first_launch(self):
        variants.choose("emerald", "kaizoplus@r2", "minus")
        variants.lock("emerald", "kaizoplus@r2")
        variants.choose("emerald", "kaizoplus@r2", "minus")   # the same one is fine
        with self.assertRaises(variants.VariantLocked):
            variants.choose("emerald", "kaizoplus@r2", "")
        variants.lock("emerald", "kaizo")   # no variants: nothing stored
        with open(variants.STORE, encoding="utf-8") as f:
            self.assertNotIn("emerald-kaizo", json.load(f)["runs"])

    def test_attempt_records_its_variant(self):
        box.reset_log()
        variants.choose("emerald", "kaizoplus", "touring")
        db = box.attempts.load()
        box.attempts.apply_event(db, {"profile": "emerald-kaizoplus", "attempt": 1, "t": 100, "type": "status"})
        self.assertEqual(db["attempts"]["emerald-kaizoplus#1"]["variant"], {"id": "touring", "name": "Ironmon+ Touring"})

    def test_routes(self):
        port = box.start_server()
        base = f"http://127.0.0.1:{port}"

        def post(path, body):
            req = urllib.request.Request(base + path, json.dumps(body).encode(),
                                         {"Content-Type": "application/json", "Origin": base})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.load(r)
            except urllib.error.HTTPError as e:
                return e.code, json.load(e)
        with urllib.request.urlopen(base + "/api/variants?game=emerald&ruleset=kaizoplus") as r:
            d = json.load(r)
        self.assertEqual([o["id"] for o in d["options"]], ["", "touring", "minus"])
        self.assertTrue(d["options"][1]["sameSeed"])
        self.assertFalse(d["options"][2]["sameSeed"])
        st, d = post("/api/variants", {"game": "emerald", "ruleset": "kaizoplus", "run": "r3", "id": "minus"})
        self.assertEqual((st, d["chosen"]), (200, "minus"))
        self.assertEqual(post("/api/selection", {"game": "emerald", "ruleset": "kaizoplus", "run": "r3"})[0], 200)
        with urllib.request.urlopen(base + "/api/rules") as r:
            self.assertEqual(json.load(r)["mode"], "kaizoplus_minus")
        self.assertEqual(post("/api/variants", {"game": "emerald", "ruleset": "kaizoplus", "id": "x"})[0], 400)


if __name__ == "__main__":
    unittest.main()
