"""A zipped ROM (ROM\\Ruby\\Pokemon - Ruby Version (U) (V1.1).zip) used as it is (2026-12-07 bug).

An Original run copied the .zip itself to "Ruby Original AutoRandomized.gba", so the Tracker said "This game is
unsupported" in a popup and both panes stayed white. Now the ROM inside is unpacked once into the cache, an old
zipped run file is swapped for the real ROM, and a ROM the Tracker can't read is refused before BizHawk opens.
"""
import os
import tempfile
import unittest
import zipfile
from unittest import mock

import sandbox

box = sandbox.get()
core = box.core


def fake_gba(code=b"AXVE"):
    d = bytearray(0x200)
    d[0xA0:0xAC] = b"POKEMON RUBY"
    d[0xAC:0xB0] = code
    d[0xB2] = 0x96
    return bytes(d)


class ZippedRom(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cache = os.path.join(self.tmp, "cache")
        self.p = mock.patch.object(core, "CACHE", self.cache)
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def zip_of(self, data, name="Pokemon - Ruby Version (U) (V1.1).gba"):
        z = os.path.join(self.tmp, "ruby.zip")
        with zipfile.ZipFile(z, "w") as f:
            f.writestr(name, data)
        return z

    def test_zip_is_unpacked_once(self):
        rom = fake_gba()
        out = core.raw_rom(self.zip_of(rom), "Ruby")
        self.assertTrue(out.endswith(".gba"))
        with open(out, "rb") as f:
            self.assertEqual(f.read(), rom)
        mtime = os.path.getmtime(out)
        self.assertEqual(core.raw_rom(self.zip_of(rom), "Ruby"), out)
        self.assertEqual(os.path.getmtime(out), mtime)

    def test_plain_rom_unchanged(self):
        p = os.path.join(self.tmp, "Ruby.gba")
        with open(p, "wb") as f:
            f.write(fake_gba())
        self.assertEqual(core.raw_rom(p, "Ruby"), p)

    @mock.patch.object(core, "trackerplus_support", lambda: None)
    def test_tracker_check_without_trackerplus(self):
        good = os.path.join(self.tmp, "good.gba")
        with open(good, "wb") as f:
            f.write(fake_gba())
        core.tracker_check(good)  # no error
        for code in (b"BPEE", b"BPRE", b"BPGE", b"AXPE", b"AXVF"):
            with open(good, "wb") as f:
                f.write(fake_gba(code))
            core.tracker_check(good)
        with self.assertRaises(core.LaunchError) as e:
            core.tracker_check(self.zip_of(fake_gba()))
        self.assertIn("zipped", str(e.exception))
        bad = os.path.join(self.tmp, "bad.gba")
        with open(bad, "wb") as f:
            f.write(fake_gba(b"BPRX")[:0x100].replace(b"BPRX", b"ZZZZ"))
        with self.assertRaises(core.LaunchError):
            core.tracker_check(bad)


    def test_tracker_check_uses_trackerplus(self):
        class Support:
            @staticmethod
            def check(head):
                return {"supported": head[0xAC:0xB0] == b"AXVE", "reason": "The Ironmon Tracker doesn't support the Japanese release of this game"}
        p = os.path.join(self.tmp, "r.gba")
        with open(p, "wb") as f:
            f.write(fake_gba(b"AXVJ"))
        with mock.patch.object(core, "trackerplus_support", lambda: Support):
            with self.assertRaises(core.LaunchError) as e:
                core.tracker_check(p)
            self.assertIn("Japanese", str(e.exception))
            with open(p, "wb") as f:
                f.write(fake_gba())
            core.tracker_check(p)


if __name__ == "__main__":
    unittest.main()
