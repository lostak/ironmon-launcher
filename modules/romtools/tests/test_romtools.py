"""Unit tests for romtools.  Run:  python -m unittest discover -s tests   (from modules\\romtools)

Uses synthetic ROMs and patches made in a temp folder; the one test that reads the owner's real
Emerald ROM is skipped when it isn't there. Nothing outside the temp folder is written.
"""
import hashlib, json, os, shutil, sys, tempfile, unittest, zipfile, zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import romtools
from romtools import roms, patching
from romtools import ready as readiness

REAL_ROOT = readiness.ROOT
REAL_EMERALD = os.path.join(REAL_ROOT, "ROM", "Emerald", "Emerald.gba")


# ---------------------------------------------------------------- synthetic ROM builders
def make_gba(code="BPEE", version=0, size=1 << 18, fill=0x5A):
    d = bytearray([fill]) * size
    d[0xA0:0xAC] = b"POKEMON TEST"
    d[0xAC:0xB0] = code.encode()
    d[0xB0:0xB2] = b"01"
    d[0xB2] = 0x96
    d[0xBC] = version
    d[0xBD] = (-(sum(d[0xA0:0xBD]) + 0x19)) & 0xFF
    return bytes(d)


def make_gb(title=b"PM_CRYSTAL", cgb=True, version=0, dest=1, size_code=0, actual=None):
    size = (32 * 1024) << size_code
    d = bytearray(size if actual is None else actual)
    for i in range(0x150, len(d)):
        d[i] = (i * 7) & 0xFF
    d[0x134:0x134 + len(title)] = title
    d[0x143] = 0x80 if cgb else 0
    d[0x148] = size_code
    d[0x14A] = dest
    d[0x14C] = version
    hc = 0
    for b in d[0x134:0x14D]:
        hc = (hc - b - 1) & 0xFF
    d[0x14D] = hc
    g = (sum(d) - d[0x14E] - d[0x14F]) & 0xFFFF
    d[0x14E:0x150] = g.to_bytes(2, "big")
    return bytes(d)


def register_clean(data, game, version, platform="gba"):
    """Pretend a synthetic ROM is a known clean dump (restored in tearDown)."""
    sha = hashlib.sha1(data).hexdigest()
    roms.BY_SHA1[sha] = {"game": game, "name": f"Test {game} v1.{version}", "platform": platform,
                         "region": "USA", "version": version, "label": f"1.{version}", "sha1": sha}
    return sha


# ---------------------------------------------------------------- patch builders
def ips(records, truncate=None):
    out = bytearray(b"PATCH")
    for off, data in records:
        if isinstance(data, tuple):           # RLE: (count, byte)
            out += off.to_bytes(3, "big") + b"\0\0" + data[0].to_bytes(2, "big") + bytes([data[1]])
        else:
            out += off.to_bytes(3, "big") + len(data).to_bytes(2, "big") + data
    out += b"EOF"
    if truncate is not None:
        out += truncate.to_bytes(3, "big")
    return bytes(out)


def _vlq(n):
    out = bytearray()
    while True:
        x = n & 0x7F
        n >>= 7
        if n == 0:
            out.append(0x80 | x)
            return bytes(out)
        out.append(x)
        n -= 1


def bps(source, target, actions, metadata=b""):
    """actions: list of ('sr', length) | ('tr', bytes) | ('sc', src_offset, length) | ('tc', tgt_offset, length)."""
    out = bytearray(b"BPS1") + _vlq(len(source)) + _vlq(len(target)) + _vlq(len(metadata)) + metadata
    src_rel = tgt_rel = 0
    for a in actions:
        if a[0] == "sr":
            out += _vlq(((a[1] - 1) << 2) | 0)
        elif a[0] == "tr":
            out += _vlq(((len(a[1]) - 1) << 2) | 1) + a[1]
        else:
            cmd = 2 if a[0] == "sc" else 3
            off, length = a[1], a[2]
            rel = src_rel if cmd == 2 else tgt_rel
            delta = off - rel
            out += _vlq(((length - 1) << 2) | cmd) + _vlq((abs(delta) << 1) | (1 if delta < 0 else 0))
            if cmd == 2:
                src_rel = off + length
            else:
                tgt_rel = off + length
    out += (zlib.crc32(source) & 0xFFFFFFFF).to_bytes(4, "little")
    out += (zlib.crc32(target) & 0xFFFFFFFF).to_bytes(4, "little")
    out += (zlib.crc32(out) & 0xFFFFFFFF).to_bytes(4, "little")
    return bytes(out)


def sized_ips(size, base=0x8000):
    """A valid IPS patch of exactly `size` bytes (to match a release's known size)."""
    recs = []
    while len(ips(recs)) + 5 + 200 < size:
        recs.append((base + len(recs) * 256, b"" * 200))
    rest = size - len(ips(recs)) - 5
    recs.append((base + len(recs) * 256, b"" * rest))
    out = ips(recs)
    assert len(out) == size
    return out


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="romtools-test-")
        self._known = dict(roms.BY_SHA1)
        roms._CACHE.clear()

    def tearDown(self):
        roms.BY_SHA1.clear()
        roms.BY_SHA1.update(self._known)
        roms._CACHE.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, data):
        p = os.path.join(self.tmp, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(data)
        return p


# ---------------------------------------------------------------- identification
class IdentifyTests(TempDirCase):
    def test_known_hash_is_clean(self):
        d = make_gba()
        register_clean(d, "emerald", 0)
        r = romtools.identify(self.write("e.gba", d))
        self.assertEqual((r["status"], r["game"], r["version"], r["ok"]), ("clean", "emerald", 0, True))

    def test_unknown_hash_with_good_header_is_modified(self):
        r = romtools.identify(self.write("e.gba", make_gba()))
        self.assertEqual(r["status"], "modified")
        self.assertEqual(r["game"], "emerald")
        self.assertFalse(r["ok"])

    def test_bad_header_checksum_is_bad_dump(self):
        d = bytearray(make_gba()); d[0xBD] ^= 0xFF
        r = romtools.identify(self.write("e.gba", bytes(d)))
        self.assertEqual(r["status"], "bad_dump")
        self.assertTrue(any("checksum" in p for p in r["problems"]))

    def test_trimmed_gba_is_bad_dump(self):
        r = romtools.identify(self.write("e.gba", make_gba()[:200000]))
        self.assertEqual(r["status"], "bad_dump")

    def test_other_region_unsupported(self):
        r = romtools.identify(self.write("e.gba", make_gba(code="BPEJ")))
        self.assertEqual((r["status"], r["region"]), ("unsupported", "Japan"))

    def test_all_gen3_codes(self):
        for code, game in (("AXVE", "ruby"), ("AXPE", "sapphire"), ("BPRE", "firered"), ("BPGE", "leafgreen")):
            r = romtools.identify(self.write(f"{game}.gba", make_gba(code=code, version=1)))
            self.assertEqual(r["game"], game)

    def test_unknown_version_byte_flagged(self):
        r = romtools.identify(self.write("e.gba", make_gba(version=7)))
        self.assertTrue(any("Version byte" in p for p in r["problems"]))

    def test_gb_titles_and_checks(self):
        for title, game in ((b"PM_CRYSTAL", "crystal"), (b"POKEMON_GLD", "gold"), (b"POKEMON_SLV", "silver")):
            r = romtools.identify(self.write(f"{game}.gbc", make_gb(title=title)))
            self.assertEqual((r["game"], r["status"]), (game, "modified"))
        r = romtools.identify(self.write("y.gb", make_gb(title=b"POKEMON YELLOW", cgb=False)))
        self.assertEqual(r["game"], "yellow")

    def test_gb_overdump_and_corruption(self):
        r = romtools.identify(self.write("c.gbc", make_gb(actual=64 * 1024)))
        self.assertEqual(r["status"], "bad_dump")
        self.assertTrue(any("overdumped" in p for p in r["problems"]))
        d = bytearray(make_gb()); d[0x3000] ^= 1
        r = romtools.identify(self.write("c2.gbc", bytes(d)))
        self.assertTrue(any("whole-ROM checksum" in p for p in r["problems"]))

    def test_japanese_gb_unsupported(self):
        r = romtools.identify(self.write("c.gbc", make_gb(dest=0)))
        self.assertEqual(r["status"], "unsupported")

    def test_not_a_rom_and_empty(self):
        self.assertEqual(romtools.identify(self.write("x.gba", b"hello" * 100))["status"], "unknown")
        self.assertEqual(romtools.identify(self.write("y.gba", b""))["status"], "unreadable")
        self.assertEqual(romtools.identify(os.path.join(self.tmp, "nope.gba"))["status"], "unreadable")

    def test_zip(self):
        d = make_gba(); register_clean(d, "emerald", 0)
        p = os.path.join(self.tmp, "e.zip")
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("Emerald.gba", d)
        self.assertEqual(romtools.identify(p)["status"], "clean")
        with zipfile.ZipFile(os.path.join(self.tmp, "two.zip"), "w") as z:
            z.writestr("a.gba", d); z.writestr("b.gba", d)
        self.assertEqual(romtools.identify(os.path.join(self.tmp, "two.zip"))["status"], "unreadable")

    def test_find_roms_orders_clean_first(self):
        d = make_gba(); register_clean(d, "emerald", 0)
        self.write("b_modified.gba", make_gba(fill=1))
        self.write("z_clean.gba", d)
        found = romtools.find_roms(self.tmp, "emerald")
        self.assertEqual(found[0]["status"], "clean")

    def test_known_table_is_well_formed(self):
        for r in roms.KNOWN["roms"]:
            self.assertRegex(r["sha1"], r"^[0-9a-f]{40}$")
        self.assertEqual(len({r["sha1"] for r in roms.KNOWN["roms"]}), len(roms.KNOWN["roms"]))

    @unittest.skipUnless(os.path.exists(REAL_EMERALD), "the owner's Emerald ROM not present")
    def test_real_emerald(self):
        r = romtools.identify(REAL_EMERALD)
        self.assertEqual((r["status"], r["game"], r["version"]), ("clean", "emerald", 0))
        self.assertTrue(r["header"]["checksum_ok"] if "header" in r else True)


# ---------------------------------------------------------------- patch formats
class IpsTests(unittest.TestCase):
    def test_records_rle_extend_truncate(self):
        rom = bytes(range(16))
        out = patching.apply_ips(rom, ips([(2, b"\xAA\xBB"), (5, (3, 0x11)), (18, b"\x01")]))
        self.assertEqual(out[2:4], b"\xAA\xBB")
        self.assertEqual(out[5:8], b"\x11\x11\x11")
        self.assertEqual(len(out), 19)                       # extended
        self.assertEqual(out[16:18], b"\0\0")
        self.assertEqual(patching.apply_ips(rom, ips([], truncate=8)), rom[:8])

    def test_damaged_ips(self):
        for bad in (b"NOPE", b"PATCH\x00\x00\x01\x00\x05ab", b"PATCH", ips([(0, b"a")]) + b"junkjunk"):
            with self.assertRaises(patching.PatchError):
                patching.apply_ips(b"\0" * 8, bad)


class BpsTests(unittest.TestCase):
    def setUp(self):
        self.src = bytes((i * 31) & 0xFF for i in range(4096))
        tgt = bytearray(self.src)
        tgt[100:104] = b"WXYZ"
        tgt[2000:2100] = self.src[3000:3100]
        tgt += b"ABAB" * 8
        self.tgt = bytes(tgt)
        self.actions = [("sr", 100), ("tr", b"WXYZ"), ("sr", 1896), ("sc", 3000, 100), ("sr", 1996),
                        ("tr", b"AB"), ("tc", 4096, 30)]

    def test_all_four_commands(self):
        p = bps(self.src, self.tgt, self.actions, metadata=b"<test/>")
        self.assertEqual(patching.apply_bps(self.src, p), self.tgt)
        self.assertEqual(patching.bps_info(p)["metadata"], "<test/>")

    def test_wrong_source_rejected(self):
        p = bps(self.src, self.tgt, self.actions)
        with self.assertRaisesRegex(patching.PatchError, "different ROM"):
            patching.apply_bps(self.src[:-1] + b"\0", p)

    def test_damaged_patch_rejected(self):
        p = bytearray(bps(self.src, self.tgt, self.actions)); p[20] ^= 0xFF
        with self.assertRaisesRegex(patching.PatchError, "damaged"):
            patching.apply_bps(self.src, bytes(p))

    def test_wrong_target_crc_rejected(self):
        p = bytearray(bps(self.src, self.tgt, self.actions))
        p[-8] ^= 1
        p[-4:] = (zlib.crc32(bytes(p[:-4])) & 0xFFFFFFFF).to_bytes(4, "little")
        with self.assertRaisesRegex(patching.PatchError, "target checksum"):
            patching.apply_bps(self.src, bytes(p))

    def test_dispatch(self):
        self.assertEqual(patching.apply_patch(self.src, bps(self.src, self.tgt, self.actions)), self.tgt)
        with self.assertRaises(patching.PatchError):
            patching.apply_patch(self.src, b"UPS1....")


# ---------------------------------------------------------------- patch files and patch_rom
class PatchFileTests(TempDirCase):
    def smart_ai_emerald(self, name="Emerald.US.All.Trainers.Have.Smart.AI.ips"):
        body = ips([(0x1000, b"\x07" * 16)])
        body = body[:-3] + b"\0" * (4100 - len(body)) if False else body
        # pad with harmless records to reach the real release size
        recs = [(0x1000, b"\x07" * 16)]
        cur = len(ips(recs))
        while cur < 4100:
            n = min(4100 - cur - 5, 200)
            if n <= 0:
                break
            recs.append((0x2000 + len(recs) * 256, b"\x01" * n))
            cur = len(ips(recs))
        data = ips(recs)
        self.assertEqual(len(data), 4100)
        return self.write(name, data)

    def test_classify_by_name_and_size(self):
        c = patching.classify_patch(self.smart_ai_emerald())
        self.assertEqual((c["patch_id"], c["ok"]), ("smart_ai_emerald", True))
        wrong = self.write("Emerald smart ai.ips", ips([(0, b"a")]))
        c = patching.classify_patch(wrong)
        self.assertIsNone(c["patch_id"])
        self.assertTrue(any("size" in p for p in c["problems"]))

    def test_frlg_version_from_name(self):
        data = sized_ips(11969)
        p = self.write("Fire.Red.US.v1.1.All.Trainers.Have.Smart.AI.ips", data)
        c = patching.classify_patch(p)
        self.assertEqual(c["targets"], [{"game": "firered", "version": 1}])
        p = self.write("Leaf.Green.US.v1.0.All.Trainers.Have.Smart.AI.ips", data)
        self.assertEqual(patching.classify_patch(p)["targets"], [{"game": "leafgreen", "version": 0}])

    def test_crystal_bps_classified(self):
        src = make_gb(); tgt = bytearray(src); tgt[0x4000] ^= 0xFF
        p = self.write("pokecrystal11_pseudofluctuating.bps", bps(src, bytes(tgt), [("sr", 0x4000), ("tr", bytes([tgt[0x4000]])), ("sr", len(src) - 0x4001)]))
        c = patching.classify_patch(p)
        self.assertEqual(c["patch_id"], "pseudo_fluct_crystal")
        self.assertEqual(c["source_crc32"], f"{zlib.crc32(src) & 0xFFFFFFFF:08x}")

    def test_patch_rom_end_to_end_and_sidecar(self):
        rom = make_gba(size=1 << 16); register_clean(rom, "emerald", 0)
        rp = self.write("Emerald.gba", rom)
        out = os.path.join(self.tmp, "built", "Emerald Smart AI.gba")
        res = patching.patch_rom(rp, self.smart_ai_emerald(), out)
        self.assertTrue(res["ok"])
        r = romtools.identify(out)
        self.assertEqual((r["status"], r["game"], r["ok"]), ("patched", "emerald", True))
        # tamper with the output: it must no longer verify
        with open(out, "r+b") as fh:
            fh.seek(0x1000); fh.write(b"\x99")
        roms._CACHE.clear()
        self.assertEqual(romtools.identify(out)["status"], "modified")

    def test_patch_rom_refuses_dirty_or_wrong_version(self):
        rp = self.write("Emerald.gba", make_gba(size=1 << 16))       # not registered: modified
        with self.assertRaisesRegex(patching.PatchError, "clean dump"):
            patching.patch_rom(rp, self.smart_ai_emerald(), os.path.join(self.tmp, "o.gba"))
        fr = make_gba(code="BPRE", version=0, size=1 << 16); register_clean(fr, "firered", 0)
        frp = self.write("FireRed.gba", fr)
        pp = self.write("Fire.Red.US.v1.1.All.Trainers.Have.Smart.AI.ips", sized_ips(11969))
        with self.assertRaisesRegex(patching.PatchError, "This patch is for firered v1.1"):
            patching.patch_rom(frp, pp, os.path.join(self.tmp, "o2.gba"))

    def test_patch_rom_bps_wrong_rom(self):
        a = make_gb(); register_clean(a, "crystal", 1, "gbc")
        b = make_gb(version=0, title=b"PM_CRYSTAL") ; b = b[:-1] + b"\x01"
        p = self.write("pokecrystal11_pseudofluctuating.bps", bps(b, b + b"", [("sr", len(b))]))
        with self.assertRaisesRegex(patching.PatchError, "different ROM"):
            patching.patch_rom(self.write("Crystal.gbc", a), p, os.path.join(self.tmp, "o.gbc"))


# ---------------------------------------------------------------- readiness
class ReadinessTests(TempDirCase):
    def make_root(self, with_tools=True):
        root = os.path.join(self.tmp, "root")
        mods = os.path.join(root, "modules", "rulesets")
        shutil.copytree(os.path.join(REAL_ROOT, "modules", "rulesets", "settings"), os.path.join(mods, "settings"))
        shutil.copy(os.path.join(REAL_ROOT, "modules", "rulesets", "manifest.json"), mods)
        os.makedirs(os.path.join(root, "ROM", "Emerald"))
        if with_tools:
            for rel in (("Randomizer", "PokeRandoZX.jar"), ("BizHawk", "EmuHawk.exe"), ("Ironmon-Tracker", "Ironmon-Tracker.lua")):
                self.write(os.path.join("root", *rel), b"x")
        return root

    def test_emerald_kaizo_ready_and_missing(self):
        root = self.make_root()
        r = romtools.readiness("emerald", "kaizo", root)
        self.assertFalse(r["ready"])
        self.assertIn("Emerald ROM", r["summary"])
        rom = make_gba(size=1 << 16); register_clean(rom, "emerald", 0)
        self.write(os.path.join("root", "ROM", "Emerald", "Emerald.gba"), rom)
        r = romtools.readiness("emerald", "kaizo", root)
        if any(i["id"] == "java" and i["state"] == "missing" for i in r["items"]):
            self.skipTest("no Java on this machine")
        self.assertTrue(r["ready"], r)
        self.assertIn("auto", [i["state"] for i in r["items"]])

    def test_superkaizo_needs_patch_then_ready(self):
        root = self.make_root()
        rom = make_gba(size=1 << 16); register_clean(rom, "emerald", 0)
        self.write(os.path.join("root", "ROM", "Emerald", "Emerald.gba"), rom)
        r = romtools.readiness("emerald", "superkaizo", root)
        self.assertEqual(next(i for i in r["items"] if i["id"] == "patch:smart_ai_emerald")["state"], "missing")
        src = PatchFileTests.smart_ai_emerald(self, os.path.join("root", "ROM", "Emerald", "Emerald.US.All.Trainers.Have.Smart.AI.ips"))
        r = romtools.readiness("emerald", "superkaizo", root)
        self.assertEqual(next(i for i in r["items"] if i["id"] == "patch:smart_ai_emerald")["state"], "ok")

    def test_modified_rom_explains(self):
        root = self.make_root()
        self.write(os.path.join("root", "ROM", "Emerald", "Emerald.gba"), make_gba(size=1 << 16))
        r = romtools.readiness("emerald", "kaizo", root)
        item = next(i for i in r["items"] if i["id"] == "rom")
        self.assertEqual(item["state"], "missing")
        self.assertIn("patched, randomized", item["detail"])

    def test_unsupported_and_unknown(self):
        root = self.make_root()
        self.assertFalse(romtools.readiness("ruby", "superkaizo", root)["ready"])
        self.assertEqual(romtools.readiness("ruby", "superkaizo", root)["items"][0]["state"], "error")
        self.assertFalse(romtools.readiness("pinball", "kaizo", root)["ready"])
        self.assertFalse(romtools.readiness("crystal", "doubles", root)["ready"])

    def test_tampered_settings_file(self):
        root = self.make_root()
        with open(os.path.join(root, "modules", "rulesets", "settings", "RSE Kaizo.rnqs"), "ab") as fh:
            fh.write(b"!")
        r = romtools.readiness("emerald", "kaizo", root)
        self.assertEqual(next(i for i in r["items"] if i["id"] == "settings:RSE Kaizo.rnqs")["state"], "missing")

    def test_crystal_patch_must_fit_rom(self):
        root = self.make_root()
        os.makedirs(os.path.join(root, "ROM", "Crystal"))
        a = make_gb(version=1); register_clean(a, "crystal", 1, "gbc")
        self.write(os.path.join("root", "ROM", "Crystal", "Crystal.gbc"), a)
        other = make_gb(version=0, title=b"PM_CRYSTAL")[:-1] + b"\x02"
        self.write(os.path.join("root", "ROM", "Crystal", "pokecrystal_pseudofluctuating.bps"), bps(other, other, [("sr", len(other))]))
        r = romtools.readiness("crystal", "standard", root)
        it = next(i for i in r["items"] if i["id"] == "patch:pseudo_fluct_crystal")
        self.assertEqual(it["state"], "missing")
        self.assertIn("none fits", it["detail"])
        self.write(os.path.join("root", "ROM", "Crystal", "pokecrystal11_pseudofluctuating.bps"), bps(a, a + b"\0", [("sr", len(a)), ("tr", b"\0")]))
        r = romtools.readiness("crystal", "standard", root)
        self.assertEqual(next(i for i in r["items"] if i["id"] == "patch:pseudo_fluct_crystal")["state"], "ok")

    def test_real_install_all_readiness_runs(self):
        out = romtools.all_readiness()
        self.assertGreaterEqual(len(out), 30 + 24)
        self.assertTrue(all("summary" in r for r in out))


if __name__ == "__main__":
    unittest.main()
