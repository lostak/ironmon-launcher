"""An empty ROM folder for every supported game, each with a README.txt saying which ROM goes there, under ROM\\ and
in the OneDrive drop folder the launcher copies from (the owner, 2026-12-04). ROMs and the player's own files are
never touched."""
import os
import shutil
import tempfile
import unittest

import sandbox

box = sandbox.get()
core, catalog = box.core, box.catalog


class RomFolders(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for name in ("ROMS", "DROP_ROMS"):
            self.addCleanup(setattr, core, name, getattr(core, name))
        core.ROMS = os.path.join(self.tmp, "Ironmon", "ROM")
        os.makedirs(os.path.join(self.tmp, "OneDrive", "Desktop", "Ironmon"))
        core.DROP_ROMS = os.path.join(self.tmp, "OneDrive", "Desktop", "Ironmon", "ROM")

    def test_every_game_gets_both_folders_and_a_readme(self):
        os.makedirs(core.game_folder("emerald"))
        rom = os.path.join(core.game_folder("emerald"), "Emerald.gba")
        with open(rom, "wb") as f:
            f.write(b"rom")
        old = os.path.join(core.game_folder("emerald"), "PUT_EMERALD_ROM_HERE.txt")
        with open(old, "w", encoding="utf-8") as f:
            f.write("Put your own dumped Pokemon Emerald (USA/English) ROM in this folder")
        core.ensure_rom_folders()
        self.assertEqual(len(catalog.GAMES), 11)
        for g in catalog.GAMES:
            for base in (core.ROMS, core.DROP_ROMS):
                readme = os.path.join(base, g["name"], "README.txt")
                with open(readme, encoding="utf-8") as f:
                    text = f.read()
                self.assertIn(f"Pokemon {g['name']}", text)
                self.assertIn("clean, unmodified", text)
        with open(os.path.join(core.DROP_ROMS, "FireRed", "README.txt"), encoding="utf-8") as f:
            self.assertIn("copies a clean one", f.read())
        with open(rom, "rb") as f:
            self.assertEqual(f.read(), b"rom")              # the ROM is untouched
        self.assertFalse(os.path.exists(old))                 # the old launcher note gave way to README.txt

    def test_the_players_own_readme_is_kept(self):
        folder = os.path.join(core.ROMS, "Ruby")
        os.makedirs(folder)
        with open(os.path.join(folder, "README.txt"), "w", encoding="utf-8") as f:
            f.write("my notes")
        core.ensure_rom_folders()
        with open(os.path.join(folder, "README.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "my notes")

    def test_readmes_name_each_games_patches(self):
        # QA round 18 D1: the real patch for each game, not a generic line
        self.assertIn("Emerald.US.All.Trainers.Have.Smart.AI.ips", core.rom_readme("emerald"))
        fr = core.rom_readme("firered")
        self.assertIn("Fire.Red.US.v1.0.All.Trainers.Have.Smart.AI.ips", fr)
        self.assertIn("Fire.Red.US.v1.1.All.Trainers.Have.Smart.AI.ips", fr)
        self.assertIn("Faster FireRed Super Kaizo v1.1", fr)
        self.assertIn("Leaf.Green.US.v1.1", core.rom_readme("leafgreen"))
        self.assertIn("Pseudo-Fluctuating", core.rom_readme("crystal"))
        for gid in ("ruby", "sapphire", "red", "blue", "yellow"):
            self.assertIn("No patches needed", core.rom_readme(gid), gid)

    def test_dropped_patches_are_copied_over(self):
        # QA round 18 D2: a patch dropped in the OneDrive folder reaches ROM\<Game>; nothing is overwritten
        core.ensure_rom_folders()
        drop = os.path.join(core.DROP_ROMS, "Crystal")
        for name, data in (("pseudo.bps", b"new"), ("notes.txt", b"x"), ("keep.ips", b"new")):
            with open(os.path.join(drop, name), "wb") as f:
                f.write(data)
        with open(os.path.join(core.game_folder("crystal"), "keep.ips"), "wb") as f:
            f.write(b"mine")
        copied = core.adopt_dropped_patches()
        self.assertEqual([os.path.basename(p) for p in copied], ["pseudo.bps"])
        with open(os.path.join(core.game_folder("crystal"), "keep.ips"), "rb") as f:
            self.assertEqual(f.read(), b"mine")
        self.assertFalse(os.path.exists(os.path.join(core.game_folder("crystal"), "notes.txt")))
        self.assertTrue(os.path.exists(os.path.join(drop, "pseudo.bps")))      # the dropped file stays
        self.assertEqual(core.adopt_dropped_patches(), [])                      # second pass: nothing new

    def test_no_drop_folder_without_the_onedrive_ironmon_folder(self):
        shutil.rmtree(os.path.join(self.tmp, "OneDrive"))
        core.ensure_rom_folders()
        self.assertFalse(os.path.exists(core.DROP_ROMS))
        self.assertTrue(os.path.isdir(core.game_folder("crystal")))


if __name__ == "__main__":
    unittest.main()
