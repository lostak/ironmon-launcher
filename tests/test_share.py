"""Seed sharing (idea #3, 2026-12-04): settings codes and exact-seed files (an IPS patch from the clean ROM)."""
import base64
import os
import random
import unittest
import zlib
from unittest import mock

import sandbox

box = sandbox.get()
core, catalog = box.core, box.catalog
from app import share, customrules  # noqa: E402


def fake_rom(size=1 << 20, seed=1):
    r = random.Random(seed)
    return bytes(r.getrandbits(8) for _ in range(size))


class Ips(unittest.TestCase):
    def test_round_trip(self):
        old = fake_rom()
        new = bytearray(old)
        r = random.Random(2)
        for _ in range(3000):
            i = r.randrange(len(new))
            new[i] = (new[i] + 1) % 256
        new[0x10:0x20000] = bytes(0x1FFF0)   # one long change: split into 64 KB records
        new = bytes(new)
        self.assertEqual(share.ips_apply(old, share.ips_make(old, new)), new)

    def test_eof_offset_and_size_changes(self):
        old = bytes(0x500000)
        new = bytearray(old)
        new[0x454F46] = 1   # a record at the offset that spells "EOF"
        new = bytes(new) + b"grown"
        self.assertEqual(share.ips_apply(old, share.ips_make(old, new)), new)
        shorter = old[:1000]
        self.assertEqual(share.ips_apply(old, share.ips_make(old, shorter)), shorter)


class Codes(unittest.TestCase):
    def test_code_round_trip_and_junk(self):
        code = share.make_code("emerald", "kaizo")
        self.assertTrue(code.startswith("IRON1-"))
        self.assertLess(len(code), 400)
        d = share.inspect(code=code)
        self.assertEqual((d["game"], d["ruleset"], d["exact"]), ("emerald", "kaizo", False))
        self.assertNotIn("note", d)
        for bad in ("", "hello", "IRON1-!!!!", "IRON1-" + base64.urlsafe_b64encode(zlib.compress(b'{"g":"zelda"}')).decode()):
            with self.assertRaises(share.ShareError, msg=bad):
                share.inspect(code=bad)

    def test_custom_picks_travel(self):
        p = customrules.default_picks("emerald")
        p["typesMod"] = "UNCHANGED"
        customrules.save_picks("emerald", "custom", p)
        code = share.make_code("emerald", "custom")
        with mock.patch.object(core, "new_run", wraps=core.new_run) as nr:
            out = share.import_share(code=code)
        self.assertFalse(out["exact"])
        self.assertEqual(nr.call_args[0][:2], ("emerald", "custom"))
        rs = catalog.with_run("custom", out["run"])
        self.assertEqual(customrules.picks_for("emerald", rs)["typesMod"], "UNCHANGED")
        os.path.exists(customrules.STORE) and os.remove(customrules.STORE)


class SeedFiles(unittest.TestCase):
    def test_exact_seed_travels(self):
        clean = fake_rom()
        seeded = bytearray(clean)
        seeded[100:200] = b"\x07" * 100
        seeded = bytes(seeded)
        rom = core.current_rom("emerald", "kaizo")
        os.makedirs(os.path.dirname(rom), exist_ok=True)
        with open(rom, "wb") as f:
            f.write(seeded)
        with open(rom + ".log", "w") as f:
            f.write("Random Seed: 424242\n")
        with mock.patch.object(share, "_vanilla_bytes", lambda g: clean):
            out = share.export_seed("emerald", "kaizo")
            self.assertTrue(out["name"].endswith("seed 424242.ironseed"))
            data = open(out["path"], "rb").read()
            d = share.inspect(data=data)
            self.assertEqual((d["seed"], d["exact"]), ("424242", True))
            got = share.import_share(data=data)
        self.assertEqual(got["attempt"], 1)
        new_rom = core.current_rom("emerald", catalog.with_run("kaizo", got["run"]))
        self.assertEqual(open(new_rom, "rb").read(), seeded)
        self.assertIn("424242", open(new_rom + ".log").read())
        # a friend whose ROM differs is told so, and nothing is made
        with mock.patch.object(share, "_vanilla_bytes", lambda g: fake_rom(seed=9)):
            with self.assertRaises(share.ShareError) as e:
                share.import_share(data=data)
        self.assertIn("isn't the same version", str(e.exception))
        with self.assertRaises(share.ShareError):
            share.inspect(data=b"not a zip")


if __name__ == "__main__":
    unittest.main()
