"""The seed pipeline end to end on the real Emerald ROM, in the sandbox (REVIEW #3, #7).

Runs the real randomizer (Java + PokeRandoZX.jar) through core.source_rom / core.roll, then checks
the ROMs, the attempt counter, state.json, the attempt log and the run files. Takes about a minute.
Skipped when the Emerald ROM, Java or the randomizer jar is missing, or with IRONMON_FAST=1.
"""
import os
import shutil
import unittest

import sandbox

box = sandbox.get()
WHY_SKIP = None
if os.environ.get("IRONMON_FAST"):
    WHY_SKIP = "IRONMON_FAST is set"
elif not box.has_emerald:
    WHY_SKIP = f"no Emerald ROM at {sandbox.REAL_EMERALD}"
elif not box.core.java_path():
    WHY_SKIP = "Java not found"
elif not os.path.exists(box.core.JAR):
    WHY_SKIP = "Randomizer\\PokeRandoZX.jar not found"


def read(path):
    with open(path, "rb") as f:
        return f.read()


def header_code(path):
    with open(path, "rb") as f:
        f.seek(0xAC)
        return f.read(4)


@unittest.skipIf(WHY_SKIP, WHY_SKIP)
class SeedPipeline(unittest.TestCase):
    core = box.core

    def setUp(self):
        box.reset_log()

    def assert_emerald_seed(self, path, source):
        self.assertTrue(os.path.exists(path), path)
        self.assertEqual(header_code(path), b"BPEE")
        self.assertEqual(os.path.getsize(path), 16 * 1024 * 1024)
        self.assertNotEqual(read(path), read(source), "the seed is identical to its source ROM")
        info = box.romtools.identify(path)
        self.assertEqual((info["game"], info["status"]), ("emerald", "modified"), info["problems"])

    # ------------------------------------------------------------ plain ruleset: clean ROM -> seed
    def test_standard_roll_twice(self):
        core, attempts = self.core, box.attempts
        src = core.source_rom("emerald", "standard")
        self.assertEqual(box.romtools.identify(src)["status"], "clean", "Standard should randomize the clean ROM directly")

        out, n = core.roll("emerald", "standard")
        self.assertEqual(n, 1)
        self.assertEqual(out, core.current_rom("emerald", "standard"))
        self.assert_emerald_seed(out, src)
        self.assertTrue(os.path.exists(out + ".log"), "no randomizer log next to the seed")
        with open(core.attempts_file("emerald", "standard"), encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), "1")
        prof = core.state()["profiles"]["emerald-standard"]
        self.assertEqual((prof["attempt"], prof["rom"]), (1, out))
        self.assertTrue(prof["seed"], "the seed number wasn't read from the log")
        rec = attempts.load()["attempts"].get("emerald-standard#1")
        self.assertIsNotNone(rec, "roll() didn't add the attempt to the log")
        self.assertEqual(rec["seed"], prof["seed"])
        self.assertTrue(os.path.exists(core.run_file("Emerald Standard", 1, "seed.log")))

        first = read(out)
        out2, n2 = core.roll("emerald", "standard")
        self.assertEqual((out2, n2), (out, 2))
        prev = out.replace("AutoRandomized", "PreviousAttempt")
        self.assertEqual(read(prev), first, "the previous seed wasn't kept")
        self.assertNotEqual(read(out2), first, "the second roll made the same ROM")
        db = attempts.load()["attempts"]
        self.assertEqual(db["emerald-standard#1"]["status"], "Reset")
        self.assertEqual(db["emerald-standard#2"]["status"], "Running")

    # ------------------------------------------------------------ 60% prereq: cached Source ROM
    def test_kaizo_source_rom_is_built_once(self):
        core = self.core
        src = core.source_rom("emerald", "kaizo")
        self.assertTrue(src.startswith(core.CACHE), "Kaizo should randomize from the cached 60% Source ROM")
        self.assertEqual(header_code(src), b"BPEE")
        before = os.path.getmtime(src)
        self.assertEqual(core.source_rom("emerald", "kaizo"), src)
        self.assertEqual(os.path.getmtime(src), before, "the 60% Source ROM was rebuilt instead of reused")

        out, n = core.roll("emerald", "kaizo")
        self.assertEqual(n, 1)
        self.assertTrue(out.endswith("RSE Kaizo AutoRandomized.gba"), "Emerald Kaizo must keep its legacy file name")
        self.assert_emerald_seed(out, src)

    def test_damaged_cached_source_rom_is_rebuilt(self):
        core = self.core
        src = core.source_rom("emerald", "survival")
        good = os.path.getsize(src)
        with open(src, "r+b") as f:          # what a power cut mid-write leaves behind
            f.truncate(good // 3)
        again = core.source_rom("emerald", "survival")
        self.assertEqual(os.path.getsize(again), good, "the damaged cached ROM was used as the Source ROM")
        self.assertEqual(header_code(again), b"BPEE")

    # ------------------------------------------------------------ patches
    def test_superkaizo_without_patch_says_what_is_missing(self):
        with self.assertRaises(self.core.LaunchError) as cm:
            self.core.source_rom("emerald", "superkaizo")
        self.assertIn("Smart AI", str(cm.exception))

    def test_wrong_smart_ai_patch_is_refused(self):
        folder = self.core.game_folder("emerald")
        fake = os.path.join(folder, "Emerald Smart AI.ips")
        # A well-formed IPS that changes one byte: not the real Smart AI patch (that one is ~10 KB)
        with open(fake, "wb") as f:
            f.write(b"PATCH" + (0x100).to_bytes(3, "big") + (1).to_bytes(2, "big") + b"\x42" + b"EOF")
        self.addCleanup(os.remove, fake)
        cache = self.core.CACHE
        before = set(os.listdir(cache))
        try:
            with self.assertRaises(self.core.LaunchError):
                self.core.source_rom("emerald", "superkaizo")
        finally:
            for f in set(os.listdir(cache)) - before:   # don't leave a bogus Source ROM for later tests
                p = os.path.join(cache, f)
                os.remove(p) if os.path.isfile(p) else shutil.rmtree(p, True)


if __name__ == "__main__":
    unittest.main()
