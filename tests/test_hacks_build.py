"""ROM hacks, deeper (app/hacks.py): a UPS patch worked out byte by byte, every way a patch can be bad, and building +
launching a hack on a made-up clean ROM, so none of it needs the real Emerald ROM (test_hacks.py's build test does).

Nothing here is a real ROM or a real patch: the "ROMs" are a few made-up bytes."""
import json
import os
import shutil
import tempfile
import unittest
import zlib
from unittest import mock

import sandbox

box = sandbox.get()
core = box.core
from app import hacks   # noqa: E402  (the sandbox copy)
from test_hacks import make_ups   # noqa: E402


def crc(b):
    return (zlib.crc32(b) & 0xFFFFFFFF).to_bytes(4, "little")


def seal(head_and_body, src, tgt):
    p = head_and_body + crc(src) + crc(tgt)
    return p + crc(p)


class Vlq(unittest.TestCase):
    def test_numbers_by_hand(self):
        # UPS numbers: 7 bits a byte, low first, the last byte has the top bit set, each further byte adds one
        self.assertEqual(hacks._vlq(b"\x80", 0), (0, 1))
        self.assertEqual(hacks._vlq(b"\xff", 0), (127, 1))
        self.assertEqual(hacks._vlq(b"\x00\x80", 0), (128, 2))       # 0 + (0 + 1) * 128
        self.assertEqual(hacks._vlq(b"\x7f\x80", 0), (255, 2))       # 127 + 128
        self.assertEqual(hacks._vlq(b"\x00\x00\x80", 0), (16512, 3))  # 128 + 128 * 128
        self.assertEqual(hacks._vlq(b"xx\x85", 2), (5, 3))           # from an offset

    def test_cut_short(self):
        for b in (b"", b"\x00", b"\x7f\x7f"):
            with self.assertRaises(hacks.HackError):
                hacks._vlq(b, 0)


class Ups(unittest.TestCase):
    SRC = b"\x00\x00\x00\x00"
    TGT = b"\x00\x05\x00\x00\x07"

    def patch(self):
        # source 4 bytes (0x84), target 5 (0x85); skip 1, xor 05, end; skip 1 (we are at 3 after the end byte), xor 07, end
        return seal(b"UPS1\x84\x85" + b"\x81\x05\x00" + b"\x81\x07\x00", self.SRC, self.TGT)

    def test_a_patch_written_by_hand(self):
        p = self.patch()
        self.assertEqual(p, make_ups(self.SRC, self.TGT))   # the tests' own writer agrees
        info = hacks.ups_info(p)
        self.assertEqual((info["source_size"], info["target_size"], info["body_start"], info["patch_ok"]), (4, 5, 6, True))
        self.assertEqual(info["source_crc32"], zlib.crc32(self.SRC) & 0xFFFFFFFF)
        self.assertEqual(hacks.apply_ups(self.SRC, p), self.TGT)
        self.assertEqual(hacks.apply(self.SRC, p), self.TGT)
        self.assertEqual(hacks.source_crc(p), zlib.crc32(self.SRC) & 0xFFFFFFFF)

    def test_a_smaller_target(self):
        src, tgt = b"ABCDEFGH", b"ABcD"
        self.assertEqual(hacks.apply_ups(src, make_ups(src, tgt)), tgt)

    def test_every_bad_patch_says_why(self):
        def why(rom, patch):
            with self.assertRaises(hacks.HackError) as e:
                hacks.apply_ups(rom, patch)
            return str(e.exception)
        self.assertIn("UPS1 header", why(self.SRC, b"BPS1" + b"\0" * 20))
        self.assertIn("UPS1 header", why(self.SRC, b"UPS1\x84\x85"))                       # too short to be one
        self.assertIn("damaged", why(self.SRC, self.patch()[:-1] + b"\0"))                 # its own checksum
        self.assertIn("different ROM", why(b"\x00\x00\x00\x01", self.patch()))           # another ROM, same size
        self.assertIn("different ROM", why(self.SRC + b"\0", self.patch()))              # same bytes, another size
        # no end byte after the last xor run: cut short
        self.assertIn("cut short", why(self.SRC, seal(b"UPS1\x84\x85\x81\x05", self.SRC, self.TGT)))
        # a body that doesn't give the target it promises
        self.assertIn("target checksum", why(self.SRC, seal(b"UPS1\x84\x85\x81\x06\x00\x81\x07\x00", self.SRC, self.TGT)))

    def test_other_patch_kinds(self):
        bps = b"BPS1" + b"body" + (0x11223344).to_bytes(4, "little") + b"\0" * 8
        self.assertEqual(hacks.source_crc(bps), 0x11223344)
        self.assertIsNone(hacks.source_crc(b"PATCH" + b"EOF"))
        self.assertEqual(hacks.slug("Pokémon Unbound!"), "pokmonunbound")
        self.assertEqual(hacks.slug("!!!"), "hack")


class BuildAndLaunch(unittest.TestCase):
    """A hack built on a made-up clean ROM: base_roms() is stubbed, the rest is the real code."""
    SRC = bytes(range(256)) * 4
    TGT = bytes(SRC[:100]) + b"HACK" + bytes(SRC[104:]) + b"more"

    def setUp(self):
        hacks.ensure_folders()
        self.addCleanup(lambda: shutil.rmtree(hacks.BUILT, ignore_errors=True))
        if os.path.exists(hacks.STORE):
            os.remove(hacks.STORE)
        self.addCleanup(lambda: os.path.exists(hacks.STORE) and os.remove(hacks.STORE))
        self.folder = os.path.join(hacks.HACKS_DIR, "Emerald Rogue")
        self.patch_path = os.path.join(self.folder, "rogue.ups")
        with open(self.patch_path, "wb") as f:
            f.write(make_ups(self.SRC, self.TGT))
        self.addCleanup(os.remove, self.patch_path)
        self.base = [("emerald", "/made/up/Emerald.gba", self.SRC, zlib.crc32(self.SRC) & 0xFFFFFFFF)]
        p = mock.patch.object(hacks, "base_roms", side_effect=lambda: list(self.base))
        p.start()
        self.addCleanup(p.stop)

    def hack(self):
        return next(x for x in hacks.scan() if x["id"] == "emeraldrogue")

    def test_scan_finds_the_base_by_checksum(self):
        h = self.hack()
        self.assertEqual((h["state"], h["source"], h["base"], h["baseName"], h["built"]), ("ready", "patch", "emerald", "Emerald", False))
        self.base = []
        h = self.hack()
        self.assertEqual(h["state"], "needs_base")
        self.assertIn(hacks.EM, h["message"])

    def test_build_patches_a_copy_once(self):
        h = self.hack()
        out = hacks.build(h)
        self.assertEqual(out, hacks.built_path("Emerald Rogue"))
        with open(out, "rb") as f:
            self.assertEqual(f.read(), self.TGT)
        self.assertEqual(self.base[0][2], self.SRC, "the clean ROM is never changed")
        self.assertTrue(self.hack()["built"])
        with mock.patch.object(hacks, "apply") as again:
            self.assertEqual(hacks.build(h), out)        # same patch: the built copy as it is
        again.assert_not_called()
        # a new version of the patch (another size) builds again
        tgt2 = self.TGT[:-4] + b"v2.0!"
        with open(self.patch_path, "wb") as f:
            f.write(make_ups(self.SRC, tgt2))
        with open(hacks.build(self.hack()), "rb") as f:
            self.assertEqual(f.read(), tgt2)

    def test_a_patched_gba_needs_no_build(self):
        gba = os.path.join(self.folder, "Rogue patched.gba")
        with open(gba, "wb") as f:
            f.write(self.TGT)
        self.addCleanup(os.remove, gba)
        h = self.hack()
        self.assertEqual((h["source"], h["file"], h["state"]), ("gba", gba, "ready"))   # the .gba wins over the patch
        self.assertEqual(hacks.build(h), gba)
        with self.assertRaises(hacks.HackError):
            hacks.build(dict(h, source=None, message="Put the patch here."))

    def test_ips_on_its_known_base(self):
        d = os.path.join(hacks.HACKS_DIR, "Unbound")
        ips = os.path.join(d, "unbound.ips")
        with open(ips, "wb") as f:
            f.write(b"PATCH" + b"EOF")
        self.addCleanup(os.remove, ips)
        self.base = [("firered", "/made/up/FireRed.gba", b"FR" * 8, 1)]
        h = next(x for x in hacks.scan() if x["id"] == "unbound")
        self.assertEqual(h["state"], "ready")
        self.base = [("emerald", "/made/up/Emerald.gba", b"EM" * 8, 2)]
        h = next(x for x in hacks.scan() if x["id"] == "unbound")
        self.assertEqual(h["state"], "needs_base")
        self.assertIn("Put a clean FireRed ROM in ROM\\FireRed.", h["message"])

    def test_launch_counts_attempts(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        emuhawk = os.path.join(tmp, "EmuHawk.exe")
        open(emuhawk, "wb").close()
        with mock.patch.object(core, "EMUHAWK", emuhawk), \
                mock.patch.object(core, "bizhawk_running", return_value=False), \
                mock.patch.object(core, "ensure_controls"), \
                mock.patch.object(core, "open_bizhawk") as opened, \
                mock.patch.object(core, "clear_save") as cleared, \
                mock.patch.object(hacks.time, "time", return_value=1_700_000_000):
            first = hacks.launch("emeraldrogue")
            again = hacks.launch("emeraldrogue")                    # Continue: same attempt, save kept
            fresh = hacks.launch("emeraldrogue", new_attempt=True)  # New attempt: old save set aside
        self.assertEqual([first["attempt"], again["attempt"], fresh["attempt"]], [1, 1, 2])
        self.assertEqual(first["rom"], hacks.built_path("Emerald Rogue"))
        self.assertEqual(opened.call_count, 3)
        cleared.assert_called_once_with(first["rom"])
        with open(hacks.STORE, encoding="utf-8") as f:
            rec = json.load(f)["hacks"]["emeraldrogue"]
        self.assertEqual(rec, {"attempt": 2, "started": [1_700_000_000, 1_700_000_000], "name": "Emerald Rogue",
                               "last": 1_700_000_000})
        self.assertEqual(self.hack()["attempt"], 2)

    def test_launch_refuses(self):
        with mock.patch.object(core, "bizhawk_running", return_value=True):
            with self.assertRaises(core.LaunchError) as e:
                hacks.launch("emeraldrogue")
        self.assertEqual(str(e.exception), "BIZHAWK_RUNNING")
        with mock.patch.object(core, "bizhawk_running", return_value=False), \
                mock.patch.object(core, "EMUHAWK", os.path.join(tempfile.gettempdir(), "no-such", "EmuHawk.exe")):
            with self.assertRaises(core.LaunchError):
                hacks.launch("emeraldrogue")
        with self.assertRaises(hacks.HackError):
            hacks.find("nosuchhack")

    def test_a_broken_store_starts_over(self):
        os.makedirs(core.DATA, exist_ok=True)
        for text in ("not json", "[]", '{"hacks": []}'):
            with open(hacks.STORE, "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(hacks._load(), {"version": 1, "hacks": {}}, text)


if __name__ == "__main__":
    unittest.main()
