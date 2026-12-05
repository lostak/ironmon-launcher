"""ROM hacks (app/hacks.py): folders + READMEs, UPS patching onto the player's own clean ROM, and what each needs."""
import json
import os
import shutil
import unittest
import urllib.request
import zlib

import sandbox

box = sandbox.get()
core = box.core
from app import hacks   # noqa: E402  (the sandbox copy)


def enc(n):
    out = b""
    while True:
        x = n & 0x7F
        n >>= 7
        if n == 0:
            return out + bytes([0x80 | x])
        out += bytes([x])
        n -= 1


def make_ups(src, tgt):
    body, pos, i, n = b"", 0, 0, max(len(src), len(tgt))
    at = lambda b, k: b[k] if k < len(b) else 0
    while i < n:
        if at(src, i) == at(tgt, i):
            i += 1
            continue
        body += enc(i - pos)
        while i < n and at(src, i) ^ at(tgt, i):
            body += bytes([at(src, i) ^ at(tgt, i)])
            i += 1
        body += b"\0"
        i += 1
        pos = i
    p = b"UPS1" + enc(len(src)) + enc(len(tgt)) + body
    p += (zlib.crc32(src) & 0xFFFFFFFF).to_bytes(4, "little") + (zlib.crc32(tgt) & 0xFFFFFFFF).to_bytes(4, "little")
    return p + (zlib.crc32(p) & 0xFFFFFFFF).to_bytes(4, "little")


class Hacks(unittest.TestCase):
    def setUp(self):
        hacks.ensure_folders()
        self.addCleanup(lambda: shutil.rmtree(hacks.BUILT, ignore_errors=True))

    def test_ups_round_trip(self):
        src = bytes(range(256)) * 8
        tgt = bytearray(src) + b"extra bytes"
        tgt[5], tgt[300], tgt[301] = 0, 7, 9
        out = hacks.apply_ups(src, make_ups(src, bytes(tgt)))
        self.assertEqual(out, bytes(tgt))
        with self.assertRaises(hacks.HackError):
            hacks.apply_ups(src[:-1] + b"x", make_ups(src, bytes(tgt)))     # another ROM
        bad = bytearray(make_ups(src, bytes(tgt)))
        bad[8] ^= 1
        with self.assertRaises(hacks.HackError):
            hacks.apply_ups(src, bytes(bad))                                 # a damaged patch

    def test_folders_and_readmes(self):
        for h in hacks.KNOWN:
            with open(os.path.join(hacks.HACKS_DIR, h["name"], "README.txt"), encoding="utf-8") as f:
                txt = f.read()
            self.assertIn("never downloads", txt)
            self.assertIn("Built on:", txt)
        with open(os.path.join(hacks.HACKS_DIR, "Unbound", "README.txt"), encoding="utf-8") as f:
            self.assertIn("FireRed (USA) 1.0", f.read())
        st = {h["id"]: h for h in hacks.scan()}
        self.assertEqual(st["unbound"]["state"], "needs_file")
        self.assertFalse(st["unbound"]["canRandomize"] or st["unbound"]["canTrack"])

    def test_unknown_ips_needs_a_base(self):
        d = os.path.join(hacks.HACKS_DIR, "My Hack")
        os.makedirs(d, exist_ok=True)
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "my hack.ips"), "wb") as f:
            f.write(b"PATCH" + b"EOF")
        h = next(x for x in hacks.scan() if x["name"] == "My Hack")
        self.assertEqual((h["id"], h["state"], h["known"]), ("myhack", "needs_base", False))
        self.assertIn("doesn't say which ROM", h["message"])

    @unittest.skipUnless(box.has_emerald, "needs the Emerald ROM")
    def test_patch_on_the_players_own_rom(self):
        d = os.path.join(hacks.HACKS_DIR, "Emerald Rogue")
        src = hacks._read_rom(core.find_rom("emerald")["path"])
        tgt = bytearray(src)
        tgt[0x1000:0x1004] = b"ROGU"
        with open(os.path.join(d, "Emerald Rogue.ups"), "wb") as f:
            f.write(make_ups(src, bytes(tgt)))
        self.addCleanup(os.remove, os.path.join(d, "Emerald Rogue.ups"))
        h = next(x for x in hacks.scan() if x["id"] == "emeraldrogue")
        self.assertEqual((h["state"], h["base"]), ("ready", "emerald"))
        out = hacks.build(h)
        with open(out, "rb") as f:
            self.assertEqual(f.read(), bytes(tgt))
        self.assertEqual(hacks.build(h), out)   # cached until the patch changes
        with self.assertRaises(core.LaunchError):  # the sandbox has no BizHawk
            hacks.launch("emeraldrogue")
        port = box.start_server()
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/hacks") as r:
            d = json.load(r)
        self.assertIn("Emerald Rogue", [x["name"] for x in d["hacks"]])

    def test_patch_for_a_rom_the_player_lacks(self):
        d = os.path.join(hacks.HACKS_DIR, "Unbound")
        with open(os.path.join(d, "Unbound.ups"), "wb") as f:
            f.write(make_ups(b"not the player's rom" * 10, b"something else" * 10))
        self.addCleanup(os.remove, os.path.join(d, "Unbound.ups"))
        h = next(x for x in hacks.scan() if x["id"] == "unbound")
        self.assertEqual(h["state"], "needs_base")
        self.assertIn("FireRed (USA) 1.0", h["message"])


if __name__ == "__main__":
    unittest.main()
