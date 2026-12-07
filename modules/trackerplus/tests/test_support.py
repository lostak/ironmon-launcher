"""support.py: which ROMs a tracker can read. Made-up headers only; no ROM files."""
import io, os, sys, tempfile, unittest, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import support  # noqa: E402

VERSIONS = {(0x41585645, 0x01400000): "Pokémon Ruby v1.1", (0x42504545, 0x00720000): "Pokémon Emerald"}


def gba(code, ver, checksum):
    b = bytearray(0x200)
    b[0xAC:0xB0] = code.encode()
    b[0xBC], b[0xBD] = ver, checksum
    return bytes(b)


def gb(title, dest=1):
    b = bytearray(0x8000)
    b[0x104:0x108] = bytes.fromhex("CEED6666")
    b[0x134:0x134 + len(title)] = title.encode()
    b[0x14A] = dest
    return bytes(b)


class Gen3(unittest.TestCase):
    def test_known_and_unknown_versions(self):
        ok = support.check(gba("AXVE", 1, 0x40), VERSIONS)
        self.assertEqual((ok["tracker"], ok["game"], ok["version"], ok["supported"]),
                         ("ironmon-tracker", "ruby", "Pokémon Ruby v1.1", True))
        de = support.check(gba("BPED", 0, 0x70), VERSIONS)
        self.assertFalse(de["supported"])
        self.assertIsNone(de["tracker"])
        self.assertIn("German", de["reason"])
        self.assertIn("Not a Gen 3", support.check(gba("ZZZE", 0, 0), VERSIONS)["reason"])

    def test_zip_and_real_tracker_list(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.zip")
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("Ruby.gba", gba("AXVE", 1, 0x40))
            self.assertTrue(support.check(p, VERSIONS)["supported"])
        v = support.tracker_versions()
        if not v:
            self.skipTest("Ironmon Tracker not installed")
        for code in ("AXVE", "AXPE", "BPEE", "BPRE", "BPGE"):     # every English game the launcher offers
            self.assertTrue(any(c == int.from_bytes(code.encode(), "big") for c, _ in v), code)
        self.assertEqual(len(v), 16)


class Gen12(unittest.TestCase):
    def test_gb_checks(self):
        r = support.check(gb("POKEMON YELLOW"))
        self.assertEqual((r["tracker"], r["game"], r["supported"], r["verified"]), ("gen12", "yellow", True, False))
        jp = support.check(gb("POKEMON RED", dest=0))
        self.assertEqual((jp["supported"], jp["tracker"]), (False, None))
        self.assertFalse(support.check(gb("TETRIS"))["supported"])


if __name__ == "__main__":
    unittest.main()
