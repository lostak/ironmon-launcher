"""Rules panel search: every rule in both module rules files carries hidden search keywords, and each one finds it.

Keywords live in rules.json ("keywords": [...]) and are searched by app/rulebook.matches but never shown.
The Gen 3 file (modules/rulesets) is filled in by its own owner, so its test fails until that lands.
"""
import json
import os
import unittest

import sandbox

box = sandbox.get()
from app import rulebook  # noqa: E402  (the sandbox copy)

GEN12 = os.path.join(sandbox.REAL_ROOT, "modules", "gen12", "rules", "rules.json")
GEN3 = os.path.join(sandbox.REAL_ROOT, "modules", "rulesets", "rules", "rules.json")


def every_rule(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    for mode in (d.get("modes") or {}).values():
        yield from mode.get("rules", [])
    for lst in (d.get("game_rules") or {}).values():
        yield from lst


class RuleKeywords(unittest.TestCase):
    def check(self, path):
        rules = list(every_rule(path))
        self.assertGreater(len(rules), 10)
        for raw in rules:
            with self.subTest(raw["id"]):
                kw = raw.get("keywords")
                self.assertTrue(isinstance(kw, list) and kw, "no keywords")
                rule = rulebook._rule(raw, "test")
                for k in kw:
                    self.assertTrue(rulebook.matches(rule, k), k)

    def test_gen12_rules_have_keywords(self):
        self.check(GEN12)

    def test_gen3_rules_have_keywords(self):
        self.check(GEN3)

    def test_keywords_are_never_shown(self):
        raw = next(r for r in every_rule(GEN12) if r["id"] == "kz.no_flutes")
        rule = rulebook._rule(raw, "kaizo")
        self.assertTrue(rulebook.matches(rule, "sleep"))
        self.assertNotIn("sleep", rule["title"].lower() + rule["text"].lower())   # found through a keyword only


if __name__ == "__main__":
    unittest.main()
