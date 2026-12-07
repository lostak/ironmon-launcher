"""In-game saves (SaveRAM) across every game, ruleset and launch path. See SAVES.md for the audit.

Everything runs on the sandbox copy: a fake BizHawk folder is made under the sandbox root and removed after
each test. BizHawk itself is never started (subprocess.Popen is replaced), so these tests model what BizHawk
does with saves:
  * the save is <BizHawk>/<system>/SaveRAM/<ROM file name without extension>.SaveRAM
    (GBA: BizHawk/GBA/SaveRAM, Game Boy and Game Boy Color: BizHawk/Gameboy/SaveRAM)
  * it is written when the ROM closes or on client.saveram(); a hard kill loses what wasn't written.
Tests marked @known_issue fail until the launcher fix named in SAVES.md lands.
"""
import json
import os
import re
import shutil
import subprocess
import unittest
from unittest import mock

import sandbox
from sandbox import known_issue

box = sandbox.get()
core, catalog = box.core, box.catalog
ROOT = box.root
REAL = sandbox.REAL_ROOT


def save_dir(game_id):
    return os.path.join(core.BIZHAWK, "GBA" if catalog.GAME[game_id]["gen"] == 3 else "Gameboy", "SaveRAM")


def save_path(game_id, rs_id):
    rom = core.current_rom(game_id, rs_id)
    return os.path.join(save_dir(game_id), os.path.splitext(os.path.basename(rom))[0] + ".SaveRAM")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def all_saves(folder):
    """{file name: contents} of every save-like file in a folder."""
    if not os.path.isdir(folder):
        return {}
    return {f: read(os.path.join(folder, f)) for f in os.listdir(folder) if ".SaveRAM" in f}


def every_ruleset():
    for g in catalog.GAMES:
        for r in catalog.rulesets_for(g["id"]):
            yield g["id"], r["id"]


def pick(gen=None, ruleset=None):
    for g, r in every_ruleset():
        if (gen is None or catalog.GAME[g]["gen"] == gen) and (ruleset is None or r == ruleset):
            return g, r
    return None


class SavesBase(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(core.BIZHAWK, ignore_errors=True)
        os.makedirs(core.BIZHAWK)
        write(core.EMUHAWK, "not really BizHawk")

    def tearDown(self):
        shutil.rmtree(core.BIZHAWK, ignore_errors=True)

    def launch(self, game_id, rs_id, new_seed):
        """core.launch with BizHawk and the slow helpers replaced. Returns the Popen command line."""
        rom = core.current_rom(game_id, rs_id)

        def fake_roll(g, r, progress=lambda m: None):
            write(rom, "a new seed")
            return rom, core.attempts_count(g, r) + 1
        from app import gen12_link
        with mock.patch.object(core, "bizhawk_running", return_value=False), \
                mock.patch.object(core, "source_rom", return_value=rom), \
                mock.patch.object(core, "roll", side_effect=fake_roll), \
                mock.patch.object(core, "configure_tracker"), mock.patch.object(core, "ensure_tracker_theme"), \
                mock.patch.object(core, "tracker_check"), \
                mock.patch.object(core, "sync_mods"), mock.patch.object(core, "mods_lib", return_value=None), \
                mock.patch.object(core, "ensure_controls"), mock.patch.object(core, "_raise_when_open"), \
                mock.patch.object(gen12_link, "start", return_value="bridge.lua"), \
                mock.patch.object(subprocess, "Popen") as popen:
            core.launch(game_id, rs_id, new_seed=new_seed)
        return popen.call_args[0][0]


class SaveNames(SavesBase):
    def test_every_game_and_ruleset_has_its_own_save_file(self):
        seen = {}
        for g, r in every_ruleset():
            p = os.path.normcase(save_path(g, r))
            self.assertNotIn(p, seen, f"{g}-{r} shares a save with {seen.get(p)}")
            seen[p] = f"{g}-{r}"
        self.assertGreater(len(seen), 20)

    def test_the_rom_bizhawk_opens_is_the_one_the_save_is_named_after(self):
        g, r = pick(gen=3)
        write(core.current_rom(g, r), "seed")
        cmd = self.launch(g, r, new_seed=False)
        self.assertEqual(os.path.normcase(cmd[-1]), os.path.normcase(core.current_rom(g, r)))


class NewSeedAndContinue(SavesBase):
    def check_new_seed(self, g, r):
        save = save_path(g, r)
        write(core.current_rom(g, r), "old seed")
        write(save, "attempt 1 save")
        self.launch(g, r, new_seed=True)
        self.assertFalse(os.path.exists(save), f"{g}-{r}: the new seed would open with the old save")
        self.assertIn("attempt 1 save", all_saves(os.path.dirname(save)).values())

    def test_new_seed_starts_blank_and_keeps_the_old_save_gen3(self):
        self.check_new_seed(*pick(gen=3))

    def test_new_seed_starts_blank_and_keeps_the_old_save_gen12(self):
        self.check_new_seed(*pick(gen=1) or pick(gen=2))

    def test_continue_keeps_the_save(self):
        for gen in (3, 1, 2):
            g, r = pick(gen=gen) or (None, None)
            if not g:
                continue
            with self.subTest(g):
                save = save_path(g, r)
                write(core.current_rom(g, r), "seed")
                write(save, "mid-run save")
                self.launch(g, r, new_seed=False)
                self.assertEqual(read(save), "mid-run save")

    def test_two_new_seeds_keep_both_old_saves(self):
        g, r = pick(gen=3)
        save = save_path(g, r)
        for n in (1, 2):
            write(core.current_rom(g, r), f"seed {n}")
            write(save, f"attempt {n} save")
            self.launch(g, r, new_seed=True)
        kept = list(all_saves(os.path.dirname(save)).values())
        self.assertIn("attempt 1 save", kept)
        self.assertIn("attempt 2 save", kept)

    def test_original_never_loses_a_save(self):
        hit = pick(gen=3, ruleset="original")
        if not hit:
            self.skipTest("no Original ruleset offered")
        g, r = hit
        save = save_path(g, r)
        for n in (1, 2, 3):
            write(core.current_rom(g, r), "clean ROM")
            write(save, f"playthrough {n}")
            self.launch(g, r, new_seed=True)
        kept = list(all_saves(os.path.dirname(save)).values())
        for n in (1, 2, 3):
            self.assertIn(f"playthrough {n}", kept)

    def test_new_seed_moves_savestates_aside(self):
        g, r = pick(gen=3)
        stem = os.path.splitext(os.path.basename(core.current_rom(g, r)))[0]
        state = os.path.join(core.BIZHAWK, "GBA", "State", f"{stem}.mGBA.QuickSave1.State")
        write(state, "old seed state")
        write(core.current_rom(g, r), "old seed")
        self.launch(g, r, new_seed=True)
        self.assertFalse(os.path.exists(state))


class InGameNewSeed(SavesBase):
    """J+K+Enter while BizHawk is open: the next seed reuses the ROM file name."""

    def test_gen12_roll_asks_the_bridge_for_a_blank_save(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "modules", "gen12"))
        from gen12 import Session
        d = os.path.join(ROOT, "gen12-runtime-test")
        os.makedirs(d, exist_ok=True)
        try:
            Session(d).load_rom(os.path.join(d, "seed.gbc"))
            lines = read(os.path.join(d, "load_rom.txt")).splitlines()
            self.assertEqual(len(lines), 1, "a load request opens the ROM with a blank save unless it says keep")
        finally:
            shutil.rmtree(d, ignore_errors=True)
        src = read(os.path.join(ROOT, "Launcher", "app", "gen12_link.py"))
        self.assertNotIn("keep_save=True", src)
        bridge = read(os.path.join(ROOT, "modules", "gen12", "lua", "gen12_bridge.lua"))
        load = bridge[bridge.index("local function checkLoad"):]
        self.assertTrue(re.search(r"closerom[\s\S]*moveSaveAside, path[\s\S]*client\.openrom\(path\)", load),
                        "the bridge must close the old ROM, move its save aside, then open the new seed")

    def test_gen3_roll_never_deletes_a_save(self):
        bridge = read(os.path.join(ROOT, "Launcher", "lua", "LauncherBridge.lua"))
        body = bridge[bridge.index("local function moveSaveAside"):]
        body = body[:body.index("\n\tend\n")]
        self.assertNotRegex(body, r"os\.remove\(")


class CrashSafety(SavesBase):
    """BizHawk writes SaveRAM only when the ROM closes. A crash, a hard kill or a power cut loses
    every in-game save since the game opened, unless something flushes it."""

    def test_gen12_bridge_flushes_in_game_saves(self):
        bridge = read(os.path.join(ROOT, "modules", "gen12", "lua", "gen12_bridge.lua"))
        self.assertIn("client.saveram()", bridge)

    def test_gen3_saves_are_flushed_while_playing(self):
        bridge = read(os.path.join(ROOT, "Launcher", "lua", "LauncherBridge.lua"))
        cfg_path = os.path.join(core.BIZHAWK, "config.ini")
        write(cfg_path, json.dumps({"AutosaveSaveRAM": False, "FlushSaveRamFrames": 0, "BackupSaveram": True}))
        core.ensure_controls()
        cfg = json.loads(read(cfg_path).lstrip("﻿"))
        flushed = "client.saveram()" in bridge or (cfg.get("AutosaveSaveRAM") and cfg.get("FlushSaveRamFrames", 0) > 0)
        self.assertTrue(flushed)


class ResetsAndBackups(SavesBase):
    def test_resetting_attempts_leaves_saves_alone(self):
        g, r = pick(gen=3)
        save = save_path(g, r)
        write(save, "a save")
        with mock.patch.object(core, "bizhawk_running", return_value=False):
            core.reset_attempts(g, r)
        self.assertEqual(read(save), "a save")

    def test_launch_refuses_a_second_bizhawk(self):
        g, r = pick(gen=3)
        with mock.patch.object(core, "bizhawk_running", return_value=True):
            with self.assertRaises(core.LaunchError):
                core.launch(g, r)

    def test_backup_includes_saves(self):
        g, r = pick(gen=3)
        write(save_path(g, r), "a save")
        box.backup.run()
        found = [f for _, _, fs in os.walk(box.backup.DEST) for f in fs if ".SaveRAM" in f]
        self.assertTrue(found)

    def test_git_never_tracks_saves(self):
        git = shutil.which("git")
        if not git or not os.path.isdir(os.path.join(REAL, ".git")):
            self.skipTest("no git checkout")
        for rel in ("BizHawk/GBA/SaveRAM/Emerald Kaizo AutoRandomized.SaveRAM",
                    "BizHawk/Gameboy/SaveRAM/Red Kaizo AutoRandomized.SaveRAM.previous",
                    "Launcher/data/runs/abc/Red Kaizo.SaveRAM"):
            with self.subTest(rel):
                out = subprocess.run([git, "-C", REAL, "check-ignore", "-q", rel])
                self.assertEqual(out.returncode, 0, f"{rel} isn't ignored")


class ParallelRuns(SavesBase):
    """Several runs at once: same game and ruleset, same game other rulesets, other games.
    Each run needs its own seed ROM, save, attempt counter and tracker notes (SAVES.md, part 2)."""

    def test_different_games_and_rulesets_never_share_a_save(self):
        g3 = [(g, r) for g, r in every_ruleset() if catalog.GAME[g]["gen"] == 3][:6]
        saves = {os.path.normcase(save_path(g, r)) for g, r in g3}
        roms = {os.path.normcase(core.current_rom(g, r)) for g, r in g3}
        self.assertEqual((len(saves), len(roms)), (len(g3), len(g3)))

    def setUp(self):
        super().setUp()
        self.clean_runs()

    def tearDown(self):
        self.clean_runs()
        super().tearDown()

    @staticmethod
    def clean_runs():
        """No run from another test: no registry, seeds, attempt counters or "last played" (list_runs and the
        "Last played" fallback look at every run in progress)."""
        if os.path.exists(core.RUNS_FILE):
            os.remove(core.RUNS_FILE)
        for folder in (core.TRACKER, core.SEEDS):
            if os.path.isdir(folder):
                for f in os.listdir(folder):
                    if "AutoRandomized" in f or "PreviousAttempt" in f or f.endswith(" Attempts.txt"):
                        os.remove(os.path.join(folder, f))
        st = core.state()
        st["profiles"], st["last"] = {}, None
        core.save_state(st)

    def run_save(self, run_id):
        rom = core.run_rom(run_id)
        g = core.run_info(run_id)["game"]
        return os.path.normcase(os.path.join(save_dir(g), os.path.splitext(os.path.basename(rom))[0] + ".SaveRAM"))

    def assert_independent(self, runs):
        """Every run has its own seed ROM, save file and attempt counter."""
        ids = [x["id"] for x in runs]
        self.assertEqual(len(set(ids)), len(ids))
        for what, f in (("ROM", lambda i: os.path.normcase(core.run_rom(i))), ("save", self.run_save),
                        ("attempt counter", core.run_attempts_file)):
            got = [f(i) for i in ids]
            self.assertEqual(len(set(got)), len(got), f"two runs share a {what}: {got}")

    def test_two_runs_of_the_same_game_and_ruleset_are_independent(self):
        if not box.has_emerald:
            self.skipTest("no Emerald ROM in the sandbox")
        g, r = "emerald", "original"          # Original: no randomizer, so a seed is a quick copy
        main = catalog.profile_id(g, r)
        a = core.new_run(g, r)
        b = core.new_run(g, r)
        self.assert_independent([a, b, {"id": main}])
        before = core.run_attempts(main)
        core.roll_run(a["id"])
        self.assertEqual((core.run_attempts(a["id"]), core.run_attempts(b["id"]), core.run_attempts(main)), (1, 0, before))
        self.assertTrue(os.path.exists(core.run_rom(a["id"])))
        self.assertFalse(os.path.exists(core.run_rom(b["id"])))
        # a new seed in run a sets aside only run a's save
        write(self.run_save(b["id"]), "run b save")
        write(self.run_save(main), "main save")
        write(self.run_save(a["id"]), "run a save")
        with mock.patch.object(core, "bizhawk_running", return_value=False),                 mock.patch.object(core, "configure_tracker"), mock.patch.object(core, "ensure_tracker_theme"),                 mock.patch.object(core, "sync_mods"), mock.patch.object(core, "ensure_controls"),                 mock.patch.object(core, "_raise_when_open"), mock.patch.object(subprocess, "Popen") as popen:
            core.launch_run(a["id"], new_seed=True)
        self.assertEqual(os.path.normcase(popen.call_args[0][0][-1]), os.path.normcase(core.run_rom(a["id"])))
        self.assertFalse(os.path.exists(self.run_save(a["id"])))
        self.assertEqual((read(self.run_save(b["id"])), read(self.run_save(main))), ("run b save", "main save"))
        self.assertEqual(core.run_attempts(a["id"]), 2)

    def test_parallel_runs_across_rulesets_and_games(self):
        picks = [("emerald", "kaizo"), ("emerald", "original"), ("firered", "standard")]
        picks += [p for p in (pick(gen=1), pick(gen=2)) if p]
        runs = []
        for g, r in picks:
            if not catalog.ruleset(g, r):
                continue
            runs += [core.new_run(g, r), core.new_run(g, r), {"id": catalog.profile_id(g, r)}]
        self.assertGreaterEqual(len(runs), 9)
        self.assert_independent(runs)
        listed = {x["id"] for x in core.list_runs()}
        self.assertTrue({x["id"] for x in runs if "game" in x} <= listed)
        g1 = pick(gen=1)
        if g1:
            only = {x["id"] for x in core.list_runs(game_id=g1[0])}
            self.assertTrue(only and all(core.run_info(i)["game"] == g1[0] for i in only))

    def test_continue_picks_the_run(self):
        g, r = "emerald", "kaizo"
        a = core.new_run(g, r)
        b = core.new_run(g, r)
        self.assertTrue({x["id"] for x in core.list_runs(g, r)} >= {a["id"], b["id"]})
        for run in (a, b):
            write(core.run_rom(run["id"]), "seed")
            write(self.run_save(run["id"]), f"save of {run['id']}")
            cmd = self.launch(g, catalog.with_run(r, run["id"]), new_seed=False)
            self.assertEqual(os.path.normcase(cmd[-1]), os.path.normcase(core.run_rom(run["id"])))
            self.assertEqual(read(self.run_save(run["id"])), f"save of {run['id']}")

    def test_archive_keeps_everything_and_hides_the_run(self):
        g, r = "emerald", "kaizo"
        a = core.new_run(g, r)
        write(core.run_rom(a["id"]), "seed")
        write(self.run_save(a["id"]), "kept")
        with mock.patch.object(core, "bizhawk_running", return_value=False):
            core.archive_run(a["id"])
        self.assertNotIn(a["id"], {x["id"] for x in core.list_runs()})
        self.assertIn(a["id"], {x["id"] for x in core.list_runs(include_archived=True)})
        self.assertEqual(read(self.run_save(a["id"])), "kept")
        self.assertTrue(os.path.exists(core.run_rom(a["id"])))
        with self.assertRaises(core.LaunchError):
            core.archive_run(catalog.profile_id(g, r))          # the main run can't be archived

    def test_archive_refuses_the_run_open_in_bizhawk(self):
        a = core.new_run("emerald", "kaizo")
        s = core.state()
        s["last"] = {"game": "emerald", "ruleset": "kaizo", "run": a["id"]}
        core.save_state(s)
        try:
            with mock.patch.object(core, "bizhawk_running", return_value=True):
                with self.assertRaises(core.LaunchError):
                    core.archive_run(a["id"])
        finally:
            s["last"] = None
            core.save_state(s)

    def test_rename_run(self):
        a = core.new_run("emerald", "kaizo")
        self.assertEqual(core.rename_run(a["id"], "  Stream run  ")["name"], "Stream run")
        self.assertEqual(len(core.rename_run(a["id"], "x" * 80)["name"]), 40)
        self.assertEqual(core.run_info(a["id"])["name"], "x" * 40)
        with self.assertRaises(core.LaunchError):
            core.rename_run(catalog.profile_id("emerald", "kaizo"), "nope")

    def test_archiving_a_run_hides_it_and_resets_last_played(self):
        # QA Q14: an archived run must leave the Runs row and "Last played" must fall back to the main run
        a = core.new_run("emerald", "kaizo")
        st = core.state()
        st["last"] = {"game": "emerald", "ruleset": "kaizo", "run": a["id"], "t": 1}
        core.save_state(st)
        with mock.patch.object(core, "bizhawk_running", return_value=False):
            core.archive_run(a["id"])
        self.assertNotIn(a["id"], {x["id"] for x in core.list_runs("emerald", "kaizo")})
        self.assertIn(a["id"], {x["id"] for x in core.list_runs("emerald", "kaizo", include_archived=True)})
        self.assertIsNone(core.state()["last"].get("run"))
        self.assertEqual(core.state()["last"]["ruleset"], "kaizo")


if __name__ == "__main__":
    unittest.main()
