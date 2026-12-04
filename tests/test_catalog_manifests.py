"""The launcher's ruleset catalog agrees with the verified module manifests (REVIEW #11, #4).

modules\\rulesets\\manifest.json (Gen 3) and modules\\gen12\\manifest.json (Gen 1/2) hold the
checked settings strings and seed steps. The launcher must use exactly those.
"""
import json
import os
import re
import struct
import sys
import unittest
from unittest import mock

import sandbox
from sandbox import known_issue

box = sandbox.get()
catalog, core = box.catalog, box.core
MODULES = os.path.join(box.root, "modules")
sys.path.insert(0, os.path.join(MODULES, "rulesets", "tools"))
import zxsettings  # noqa: E402


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_rnqs(path):
    with open(path, "rb") as f:
        raw = f.read()
    version, n = struct.unpack(">ii", raw[:8])
    return f"{version}{raw[8:8 + n].decode('ascii')}"


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


GEN3 = load(os.path.join(MODULES, "rulesets", "manifest.json"))
GEN12 = load(os.path.join(MODULES, "gen12", "manifest.json"))
GEN12_PATCH = {"pseudo_fluct_crystal": "pseudo_fluct"}   # gen12 patch id -> catalog.PATCHES key


def randomized(rulesets):
    """Manifest entries that build a seed (the Original ruleset plays the clean ROM and has no steps)."""
    return [r for r in rulesets if not r.get("vanilla")]


def gen3_expected(r):
    """(steps, prereq, has_smart_ai) for one rulesets-manifest entry."""
    files = {v["file"]: v["string"] for v in GEN3["settings_files"].values()}
    final = [s for s in r["steps"] if s.get("output") == "attempt_rom"]
    pre = [s for s in r["steps"] if s.get("kind") == "randomize" and s.get("output") == "source_rom"]
    return ([files[final[0]["settings"]]], files[pre[0]["settings"]] if pre else None,
            any(s.get("kind") == "patch" for s in r["steps"]))


def gen12_rulesets(include_original=False):
    """(game, mode, entry) for each Gen 1/2 ruleset. The Original ruleset (no steps) is left out unless asked."""
    for game, g in GEN12["games"].items():
        for rs, r in g["rulesets"].items():
            if include_original or r.get("steps"):
                yield game, rs, r


def gen12_file(rel):
    return os.path.join(MODULES, "gen12", rel)


class Gen3Catalog(unittest.TestCase):
    def test_manifest_is_loaded(self):
        self.assertEqual(len(catalog.MANIFEST), len(GEN3["rulesets"]))

    def test_every_gen3_ruleset_matches_the_manifest(self):
        for r in randomized(GEN3["rulesets"]):
            with self.subTest(r["id"]):
                got = catalog.ruleset(r["game"], r["mode"])
                if r.get("status") == "unsupported":
                    self.assertIsNone(got, "an unsupported ruleset is offered")
                    continue
                steps, prereq, smart = gen3_expected(r)
                self.assertIsNotNone(got)
                self.assertEqual(got["steps"], steps)
                self.assertEqual(got["prereq"], prereq)
                self.assertEqual("smart_ai" in got["patches"], smart)

    def test_written_settings_files_match_the_module_files(self):
        for r in randomized(GEN3["rulesets"]):
            if r.get("status") == "unsupported":
                continue
            with self.subTest(r["id"]):
                final = [s for s in r["steps"] if s.get("output") == "attempt_rom"][0]["settings"]
                written = core.settings_files(r["game"], r["mode"])
                self.assertEqual(len(written), 1)
                self.assertEqual(read_bytes(written[0]), read_bytes(os.path.join(MODULES, "rulesets", final)))

    def test_missing_manifest_is_not_silently_replaced(self):
        normal = {(r["game"], r["mode"]): catalog.ruleset(r["game"], r["mode"]) for r in randomized(GEN3["rulesets"])}
        with mock.patch.object(catalog, "MANIFEST", {}):
            for key, want in normal.items():
                with self.subTest(key):
                    try:
                        got = catalog.ruleset(*key)
                    except Exception:
                        continue          # failing loudly is fine
                    if want is None or got is None:
                        self.assertEqual(got, want)
                    else:
                        self.assertEqual((got["steps"], got["prereq"], got["patches"]),
                                         (want["steps"], want["prereq"], want["patches"]))


class OriginalRuleset(unittest.TestCase):
    """the owner's 'Original' option: the unmodified game, for every game (modules\rulesets manifest, status vanilla)."""

    def test_manifest_has_original_for_every_gen3_game(self):
        orig = {r["game"]: r for r in GEN3["rulesets"] if r["mode"] == "original"}
        self.assertEqual(set(orig), set(GEN3["games"]))
        g12 = {game: r for game, rs, r in gen12_rulesets(True) if rs == "original"}
        self.assertEqual(set(g12), set(GEN12["games"]))
        for g, r in g12.items():
            with self.subTest(g):
                self.assertEqual((r["steps"], r["patches"], r["source_settings"]), ([], [], None))
        for g, r in orig.items():
            with self.subTest(g):
                self.assertEqual((r["status"], r["steps"], r["needs_from_user"]), ("vanilla", [], []))
                self.assertTrue(r["vanilla"])

    @known_issue("Original", "the launcher doesn't offer the Original ruleset yet")
    def test_launcher_offers_original_with_no_steps(self):
        for r in [r for r in GEN3["rulesets"] if r.get("vanilla")]:
            with self.subTest(r["id"]):
                got = catalog.ruleset(r["game"], r["mode"])
                self.assertIsNotNone(got)
                self.assertEqual((got["steps"], got["prereq"], got["patches"]), ([], None, []))


class Gen12Catalog(unittest.TestCase):
    def test_every_gen12_ruleset_matches_the_gen12_manifest(self):
        for game, rs, r in gen12_rulesets():
            with self.subTest(f"{game}-{rs}"):
                got = catalog.ruleset(game, rs)
                self.assertIsNotNone(got)
                self.assertEqual(got["steps"], [read_rnqs(gen12_file(p)) for p in r["steps"]])
                want_pre = read_rnqs(gen12_file(r["source_settings"])) if r.get("source_settings") else None
                self.assertEqual(got["prereq"], want_pre)
                self.assertEqual(sorted(got["patches"]), sorted(GEN12_PATCH.get(p, p) for p in r["patches"]))

    def test_written_settings_files_match_the_module_files(self):
        for game, rs, r in gen12_rulesets():
            with self.subTest(f"{game}-{rs}"):
                written = core.settings_files(game, rs)
                self.assertEqual([read_bytes(p) for p in written], [read_bytes(gen12_file(p)) for p in r["steps"]])


class AllRulesets(unittest.TestCase):
    def catalog_ids(self):
        return {f"{g['id']}-{r['id']}" for g in catalog.GAMES for r in catalog.rulesets_for(g["id"])}

    def test_every_offered_ruleset_is_in_a_manifest(self):
        known = {r["id"] for r in GEN3["rulesets"]} | {f"{g}-{rs}" for g, rs, _ in gen12_rulesets()}
        self.assertEqual(self.catalog_ids() - known, set())

    def test_every_settings_string_passes_the_randomizer_crc(self):
        for g in catalog.GAMES:
            for r in catalog.rulesets_for(g["id"]):
                for s in r["steps"] + ([r["prereq"]] if r["prereq"] else []):
                    with self.subTest(f"{g['id']}-{r['id']}"):
                        version, b64 = zxsettings.split(s)
                        self.assertEqual(version, 321)
                        zxsettings.check(zxsettings.body_bytes(b64))

    def test_readiness_covers_every_offered_ruleset(self):
        ready = {r["id"]: r for r in box.romtools.all_readiness(root=box.root)}
        self.assertEqual(self.catalog_ids() - set(ready), set())
        for rid in set(ready) - self.catalog_ids():
            if rid.endswith("-original") and "original" not in catalog.RULESET_INFO:
                continue          # covered by OriginalRuleset's known issue until the launcher adds it
            states = {i["state"] for i in ready[rid]["items"]}
            self.assertIn("error", states, f"romtools treats {rid} as playable but the launcher doesn't offer it")

    def test_catalog_has_no_hard_coded_settings_strings(self):
        with open(catalog.__file__, encoding="utf-8") as f:
            src = f.read()
        hard = re.findall(r"[\"']321[A-Za-z0-9+/=]{40,}[\"']", src)
        self.assertEqual(hard, [], f"{len(hard)} settings strings are hard-coded in catalog.py")


class Gen12Tracker(unittest.TestCase):
    def test_gen12_bizhawk_script_reads_launcher_commands(self):
        # The Gen 1/2 script the launcher starts must read the command file.
        try:
            from app import gen12_link
        except ImportError:
            gen12_link = None
        if gen12_link and gen12_link.available():
            # gen12_launcher.lua wraps the module's bridge; its config names the command file
            gen12_link.write_wrapper_config()
            script, needle = gen12_link.WRAPPER, "cfg.commands"
            with open(gen12_link.WRAPPER_CONFIG, encoding="utf-8") as f:
                self.assertIn(os.path.basename(core.COMMANDS_FILE), f.read())
        else:
            script, needle = core.GB_LUA, os.path.basename(core.COMMANDS_FILE)
        with open(script, encoding="utf-8") as f:
            self.assertIn(needle, f.read(), os.path.basename(script))


if __name__ == "__main__":
    unittest.main()
