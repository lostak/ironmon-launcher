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


class MergedRules(unittest.TestCase):
    """QA Q17: once a game + mode's rules are merged (inherited modes, game rules, "replaces"), the Rules panel
    shows one version of each rule."""

    def test_no_game_and_mode_shows_a_rule_twice(self):
        from app import catalog
        dupes = {}
        for g in catalog.GAMES:
            for r in catalog.rulesets_for(g["id"]):
                got = rulebook.rules(g["id"], r["id"]).get("rules") or []
                titles = [x["title"].strip().lower() for x in got]
                twice = sorted({t for t in titles if titles.count(t) > 1})
                if twice:
                    dupes[f"{g['id']}-{r['id']}"] = twice
        self.assertEqual(dupes, {})

    def test_replaced_rules_are_hidden(self):
        got = {x["id"] for x in rulebook.rules("yellow", "kaizo")["rules"]}
        self.assertNotIn("std.banned_items", got)
        self.assertNotIn("std.accidental_kills", got)
        self.assertIn("kz.accidental_kill", got)



class BossNames(unittest.TestCase):
    """Searching a gym leader, Elite Four member or champion by name finds the Gen 1/2 rules about them."""

    def found(self, game, mode, word):
        return [x["id"] for x in rulebook.rules(game, mode)["rules"] if rulebook.matches(x, word)]

    def test_crystal_kaizo(self):
        for word in ("whitney", "lance", "falkner", "karen", "red", "clair"):
            self.assertTrue(self.found("crystal", "kaizo", word), word)

    def test_yellow_and_red(self):
        for game in ("yellow", "red"):
            for word in ("brock", "giovanni", "lorelei", "lance"):
                self.assertTrue(self.found(game, "standard", word), f"{game} {word}")


if __name__ == "__main__":
    unittest.main()
