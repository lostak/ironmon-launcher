"""Tests for ironmods.  Run:  python -m unittest discover -s tests   (from modules\\mods)

Synthetic ROMs, patches and a fake tracker folder in a temp dir; nothing outside it is written.
BizHawk detection is stubbed. One test uses the owner's real Emerald ROM and skips if it's absent.
"""
import hashlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import ironmods  # noqa: E402
from ironmods import formats, library, tracker  # noqa: E402
from ironmods._paths import BUNDLED, MODULE, ROOT, romtools  # noqa: E402

roms = romtools.roms
REAL_EMERALD = os.path.join(ROOT, "ROM", "Emerald", "Emerald.gba")


# ---------------------------------------------------------------- builders
def make_gba(code="BPEE", version=0, size=1 << 16, seed=1):
    d = bytearray((i * 31 + seed) & 0xFF for i in range(size))
    d[0xA0:0xAC] = b"POKEMON TEST"
    d[0xAC:0xB0] = code.encode()
    d[0xB0:0xB2] = b"01"
    d[0xB2] = 0x96
    d[0xBC] = version
    d[0xBD] = (-(sum(d[0xA0:0xBD]) + 0x19)) & 0xFF
    return bytes(d)


def register_clean(data, game, version):
    sha = hashlib.sha1(data).hexdigest()
    roms.BY_SHA1[sha] = {"game": game, "name": f"Test {game} v1.{version}", "platform": "gba",
                         "region": "USA", "version": version, "label": f"1.{version}", "sha1": sha}
    return sha


def vlq(n):
    out = bytearray()
    while True:
        x = n & 0x7F
        n >>= 7
        if n == 0:
            out.append(0x80 | x)
            return bytes(out)
        out.append(x)
        n -= 1


def ips(records):
    out = bytearray(b"PATCH")
    for off, data in records:
        out += off.to_bytes(3, "big") + len(data).to_bytes(2, "big") + data
    return bytes(out + b"EOF")


def bps(src, tgt):
    out = bytearray(b"BPS1" + vlq(len(src)) + vlq(len(tgt)) + vlq(0))
    i = 0
    while i < len(tgt):
        same = i < len(src) and src[i] == tgt[i]
        j = i
        while j < len(tgt) and (j < len(src) and src[j] == tgt[j]) == same:
            j += 1
        out += vlq(((j - i - 1) << 2) | (0 if same else 1))
        if not same:
            out += tgt[i:j]
        i = j
    out += struct.pack("<II", zlib.crc32(src) & 0xFFFFFFFF, zlib.crc32(tgt) & 0xFFFFFFFF)
    return bytes(out + struct.pack("<I", zlib.crc32(out) & 0xFFFFFFFF))


def ups(src, tgt):
    out = bytearray(b"UPS1" + vlq(len(src)) + vlq(len(tgt)))
    n = max(len(src), len(tgt))
    a = src + b"\0" * (n - len(src))
    b = tgt + b"\0" * (n - len(tgt))
    last = 0
    i = 0
    while i < n:
        if a[i] == b[i]:
            i += 1
            continue
        out += vlq(i - last)
        while i < n and a[i] != b[i]:
            out.append(a[i] ^ b[i])
            i += 1
        out.append(0)
        i += 1
        last = i
    out += struct.pack("<II", zlib.crc32(src) & 0xFFFFFFFF, zlib.crc32(tgt) & 0xFFFFFFFF)
    return bytes(out + struct.pack("<I", zlib.crc32(out) & 0xFFFFFFFF))


def changed(rom, edits):
    b = bytearray(rom)
    for off, data in edits:
        b[off:off + len(data)] = data
    return bytes(b)


INI = ("[config]\r\nEnable_custom_extensions=true\r\n\r\n[extensions]\r\nLauncherBridge=true\r\n\r\n"
       "[theme]\r\nX=1\r\n\r\n[extconfig]\r\nLauncherBridge_EventsFile=C:\\x.jsonl\r\n")


# ---------------------------------------------------------------- formats
class FormatTests(unittest.TestCase):
    def setUp(self):
        self.src = make_gba()
        self.tgt = changed(self.src, [(0x1000, b"\xEE\xEF\xF0"), (0x8000, b"ABCD")])

    def test_ups_roundtrip_and_checks(self):
        p = ups(self.src, self.tgt)
        self.assertEqual(formats.apply_ups(self.src, p), self.tgt)
        info = formats.header_info(p)
        self.assertEqual(info["format"], "ups")
        self.assertTrue(info["patch_crc_ok"])
        with self.assertRaises(formats.PatchError):
            formats.apply_ups(self.tgt, p)                      # wrong source
        bad = bytearray(p)
        bad[8] ^= 0xFF
        with self.assertRaises(formats.PatchError):
            formats.apply_ups(self.src, bytes(bad))             # damaged patch

    def test_ups_grows_rom(self):
        big = self.tgt + b"\x11" * 64
        self.assertEqual(formats.apply_ups(self.src, ups(self.src, big)), big)

    def test_bps_through_romtools(self):
        self.assertEqual(formats.apply_any(self.src, bps(self.src, self.tgt)), self.tgt)

    def test_diff_and_effect(self):
        self.assertEqual(formats.diff_ranges(self.src, self.tgt), [(0x1000, 0x1003), (0x8000, 0x8004)])
        e = formats.effect(self.src, ups(self.src, self.tgt))
        self.assertEqual(e.changed_bytes, 7)
        self.assertEqual(bytes(e.apply_to(bytearray(self.src))), self.tgt)

    def test_ips_effect_counts_writes_equal_to_clean(self):
        # An IPS record that rewrites bytes with their clean value still "touches" them.
        p = ips([(0x10, self.src[0x10:0x14])])
        self.assertEqual(formats.effect(self.src, p).ranges, [(0x10, 0x14)])

    def test_overlaps(self):
        a = formats.effect(self.src, ips([(0x100, b"\x01\x02")]))
        b = formats.effect(self.src, ips([(0x101, b"\x02\x09")]))
        c = formats.effect(self.src, ips([(0x100, b"\x01\x02")]))
        self.assertEqual(formats.overlaps(a, b), [(0x101, 0x102, True)])
        b2 = formats.effect(self.src, ips([(0x101, b"\x07")]))
        self.assertEqual(formats.overlaps(a, b2), [(0x101, 0x102, False)])
        self.assertTrue(all(s for *_, s in formats.overlaps(a, c)))


# ---------------------------------------------------------------- catalog and bundle
class CatalogTests(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(MODULE, "data", "catalog.json"), encoding="utf-8") as fh:
            self.cat = json.load(fh)

    def test_catalog_is_consistent(self):
        ids = [m["id"] for m in self.cat["mods"]]
        self.assertEqual(len(ids), len(set(ids)))
        for m in self.cat["mods"]:
            self.assertIn(m["kind"], ("rom_patch", "tracker_extension", "bizhawk_script"))
            self.assertIn(m["ironmon"]["category"], self.cat["categories"], m["id"])
            if not m.get("original"):  # our own mods live in this repo and have no public page
                self.assertTrue(m["homepage"].startswith("https://"), m["id"])
            for g in m.get("games", []):
                self.assertIn(g, library.ALL_GAMES)
            for other in m.get("conflicts_with", []) + m.get("includes", []) + m.get("apply_before", []):
                self.assertIn(other, ids, f"{m['id']} -> {other}")
            if m["kind"] == "rom_patch":
                self.assertTrue(m["files"] or m.get("exclusive"), m["id"])
                for f in m["files"]:
                    self.assertRegex(f["sha1"], r"^[0-9a-f]{40}$")
                    self.assertEqual(formats.EXTS["." + f["format"]], f["format"])
            else:
                self.assertTrue(m["extension"]["key"])
            if m["ironmon"]["rulesets"] != "all":
                for r in m["ironmon"]["rulesets"]:
                    self.assertIn(r, ("standard", "ultimate", "kaizo", "survival", "superkaizo", "doubles"))

    def test_every_mod_has_a_more_info_link(self):
        for m in self.cat["mods"]:
            url = m.get("info_url", "")
            if url.startswith("https://"):
                continue
            self.assertTrue(m.get("original") and url, m["id"])  # only our own mods link to a local doc
            self.assertTrue(os.path.isfile(os.path.normpath(os.path.join(MODULE, *url.split("/")))), url)
        v = library.Library(root=tempfile.mkdtemp()).get("lead_follower")
        self.assertTrue(os.path.isabs(v["info_url"]) and os.path.isfile(v["info_url"]))
        self.assertTrue(library.Library(root=tempfile.mkdtemp()).get("hp_ruler")["info_url"].startswith("https://github.com/"))

    def test_list_every_mod_has_info_url(self):
        mods = library.Library(root=tempfile.mkdtemp()).list()
        self.assertEqual(len(mods), len(self.cat["mods"]))
        for m in mods:
            self.assertTrue(m["info_url"], m["id"])
            self.assertTrue(m["info_url"].startswith("https://") or os.path.isfile(m["info_url"]), m["id"])

    def test_every_mod_has_details_and_features(self):
        import re
        for m in self.cat["mods"]:
            sentences = [x for x in re.split(r"(?<=[.!?])\s+", m["details"].strip()) if x]
            self.assertTrue(2 <= len(sentences) <= 4 or (len(sentences) == 1 and len(m["details"]) > 60),
                            f"{m['id']}: {len(sentences)} sentences")
            self.assertTrue(m["features"] and all(isinstance(f, str) and f for f in m["features"]), m["id"])
            self.assertIn("screenshot", m, m["id"])
            if m["screenshot"]:
                self.assertTrue(os.path.isfile(os.path.join(MODULE, m["screenshot"])), m["id"])
            url = m.get("screenshot_url")
            self.assertIn("screenshot_url", m, m["id"])
            if url:
                self.assertTrue(url.startswith("https://"), m["id"])
                self.assertNotRegex(url, r"shields\.io|badge|youtube\.com", m["id"])

    def test_list_has_about_block(self):
        mods = {m["id"]: m for m in library.Library(root=tempfile.mkdtemp()).list()}
        ff = mods["faster_firered"]
        self.assertEqual(ff["about"]["games"], "FireRed (v1.1)")
        self.assertEqual(ff["about"]["rulesets"], "Standard, Ultimate, Kaizo, Survival")
        self.assertIn("Faster FireRed Super Kaizo", " ".join(ff["about"]["conflicts"]))
        self.assertIn("isn't included", ff["about"]["license"])
        self.assertTrue(ff["features"] and ff["details"])
        self.assertIsNone(ff["screenshot"])
        self.assertIsNone(ff["screenshot_url"])
        self.assertTrue(mods["calc_atk"]["screenshot_url"].startswith("https://github.com/"))
        hp = mods["hp_ruler"]["about"]
        self.assertEqual(hp["license"], "MIT (included with the app)")
        self.assertTrue(hp["legality"].startswith("Allowed in all rulesets"))
        self.assertIn("Emerald", hp["games"])
        self.assertNotIn("Verified by the Tracker team", mods["tp_coverage"]["about"]["legality_why"])
        ed = mods["encounter_details"]["about"]["legality_why"]
        self.assertNotIn("Verified by the Tracker team", ed)
        self.assertIn("official add-on list", ed)
        self.assertIn("Verified by the Tracker team", mods["calc_atk"]["about"]["legality_why"])
        for m in mods.values():
            for k in ("games", "rulesets", "legality", "legality_why", "conflicts", "author", "license"):
                self.assertIn(k, m["about"], m["id"])

    def test_github_mods_have_exact_release_assets(self):
        import re
        for m in self.cat["mods"]:
            gh = (m.get("download") or "").startswith("https://github.com/")
            if not gh or m.get("bundled") or m.get("original") or m["id"] == "polished_crystal":
                self.assertTrue(m["id"] != "polished_crystal" or "download_assets" not in m, "full ROMs: link only")
                continue
            d = m.get("download_assets")
            self.assertTrue(d and d["assets"], m["id"])
            names = {f["name"]: f for f in m.get("files", [])}
            covered = set()
            for a in d["assets"]:
                self.assertTrue(a["url"].startswith("https://"), m["id"])
                self.assertRegex(a["sha256"] or "", r"^[0-9a-f]{64}$", m["id"])
                self.assertFalse(a["name"].lower().endswith((".gb", ".gbc", ".gba")), "never a ROM")
                self.assertGreater(a["size"], 0)
                for n in a.get("contains", []):
                    covered.add(n)
                    if a["name"] == n:
                        self.assertEqual(a["sha1"], names[n]["sha1"], m["id"])
            self.assertEqual(covered, set(names), m["id"] + ": every catalog file comes from a listed asset")

    def test_get_it_command_and_verify(self):
        lib = library.Library(root=tempfile.mkdtemp())
        g = lib.get("faster_firered")["get_it"]
        a = g["assets"][0]
        self.assertTrue(a["dest"].startswith(lib.p["mods"]))
        self.assertIn("curl.exe -L --fail --create-dirs -o '" + a["dest"] + "'", g["command"])
        self.assertIn(a["sha256"].upper(), g["command"])
        self.assertIsNone(lib.get("hp_ruler")["get_it"], "bundled mods need no download")
        self.assertEqual(g["terminal"][:4], ["powershell.exe", "-NoExit", "-NoProfile", "-EncodedCommand"])
        import base64
        self.assertIn(g["command"], base64.b64decode(g["terminal"][4]).decode("utf-16-le"))
        k = lib.get("kaizo_for_busy_people")["get_it"]["assets"][0]
        self.assertIn("'" + os.path.join(lib.p["mods"], "Kaizo Ironmon.ips") + "'", k["command"])
        os.makedirs(lib.p["mods"], exist_ok=True)
        bad = os.path.join(lib.p["mods"], a["name"])
        with open(bad, "wb") as fh:
            fh.write(b"not the patch")
        r = lib.verify_download("faster_firered", bad)
        self.assertFalse(r["ok"])
        self.assertEqual(r["asset"], a["name"])
        self.assertFalse(lib.verify_download("faster_firered", bad + ".missing")["ok"])
        self.assertFalse(lib.verify_download("hp_ruler", bad)["ok"])

    def test_broken_state_file_is_kept_and_recovered(self):
        root = tempfile.mkdtemp()
        lib = library.Library(root=root)
        os.makedirs(lib.p["mods"], exist_ok=True)
        with open(lib.p["state"], "w", encoding="utf-8") as fh:
            fh.write('{"enabled": {"hp_ruler": tr')  # cut off mid-write
        self.assertEqual(len(lib.list()), len(self.cat["mods"]))
        lib.list()
        kept = [n for n in os.listdir(lib.p["mods"]) if n.startswith("mods.json.broken-")]
        self.assertEqual(len(kept), 1, "copied once, then a clean state file is written")
        with open(lib.p["state"], encoding="utf-8") as fh:
            self.assertIsInstance(json.load(fh), dict)
        # wrong types inside an otherwise valid file don't crash list()
        with open(lib.p["state"], "w", encoding="utf-8") as fh:
            json.dump({"enabled": [], "order": {"x": 1}, "user": {"a": 5, "b": {"no": "kind"}}, "installed": {"c": 1}}, fh)
        self.assertEqual(len(lib.list()), len(self.cat["mods"]))
        with open(lib.p["state"], "w", encoding="utf-8") as fh:
            json.dump([1, 2], fh)
        self.assertEqual(len(lib.list()), len(self.cat["mods"]))

    def test_game_parity_doc(self):
        """Every catalog mod limited to some Gen 3 games is explained in docs/GAME_PARITY.md."""
        gen3 = {"ruby", "sapphire", "emerald", "firered", "leafgreen"}
        with open(os.path.join(MODULE, "docs", "GAME_PARITY.md"), encoding="utf-8") as fh:
            doc = fh.read()
        for m in self.cat["mods"]:
            games = set(m.get("games") or [])
            if games & gen3 and not gen3 <= games:
                self.assertIn("`%s`" % m["id"], doc, m["id"])
        # our own Tracker add-ons run on every Gen 3 game
        for m in self.cat["mods"]:
            if m.get("original") and m["kind"] == "tracker_extension" and m.get("games"):
                self.assertTrue(gen3 <= set(m["games"]), m["id"])

    def test_check_links_offline(self):
        sys.path.insert(0, os.path.join(MODULE, "tools"))
        import urllib.error
        from unittest import mock
        import check_links as cl
        items = dict(cl.links(self.cat["mods"]))
        calc = [u for u, used in items.items() if ("calc_atk", "screenshot_url") in used]
        self.assertEqual(len(calc), 1)
        self.assertTrue(all(u.startswith("http") for u in items))

        def fake(codes):
            calls = iter(codes)

            def urlopen(req, timeout=None):
                code = next(calls)
                if code == 200:
                    r = mock.MagicMock(status=200)
                    r.__enter__.return_value = r
                    return r
                raise urllib.error.HTTPError(req.full_url, code, "x", {}, None)
            return urlopen
        for codes, want in (([200], (True, 200)), ([404], (False, 404)), ([405, 200], (True, 200)),
                            ([403, 403], (True, 403)), ([500, 500], (False, 500))):
            with mock.patch.object(cl.urllib.request, "urlopen", fake(codes)):
                self.assertEqual(cl.probe("https://example.invalid/x"), want, codes)

    def test_check_updates_compare(self):
        sys.path.insert(0, os.path.join(MODULE, "tools"))
        import check_updates as cu
        by = {m["id"]: m for m in self.cat["mods"]}
        ff = by["faster_firered"]
        self.assertEqual(cu.repo_of(ff), "DrMaple/Faster-FireRed")
        self.assertEqual(cu.compare(ff, ff["download_assets"]["tag"]), "current")
        self.assertEqual(cu.compare(ff, "v9.9.9"), "newer")
        self.assertEqual(cu.compare(ff, None), "unknown")
        self.assertEqual(cu.compare(by["faster_emerald_121"], "1.3.2"), "pinned")
        k = by["kaizo_for_busy_people"]
        commit = cu.pinned_commit(k)
        self.assertRegex(commit, r"^[0-9a-f]{40}$")
        self.assertEqual(cu.compare(k, commit), "current")
        self.assertEqual(cu.compare(k, "f" * 40), "newer")
        rows = cu.check(fetch=lambda repo: None)
        self.assertNotIn("lead_follower", [r["id"] for r in rows], "our own mods are skipped")
        self.assertIn("hp_ruler", [r["id"] for r in rows], "bundled GitHub mods are checked too")

    def test_bundled_versions_match_their_lua(self):
        import re
        for m in self.cat["mods"]:
            if not (m.get("bundled") and m["kind"] == "tracker_extension"):
                continue
            f = os.path.join(MODULE, *m["bundle_dir"].split("/"), "files", m["extension"]["key"] + ".lua")
            with open(f, encoding="utf-8", errors="replace") as fh:
                found = re.search(r'self\.version\s*=\s*"([^"]+)"', fh.read())
            if found:
                self.assertEqual(str(m["version"]), found.group(1), m["id"] + ": re-run the export or update the catalog")

    def test_conflicts_are_symmetric(self):
        by = {m["id"]: m for m in self.cat["mods"]}
        for m in self.cat["mods"]:
            for other in m.get("conflicts_with", []):
                self.assertIn(other, by, m["id"])
                self.assertIn(m["id"], by[other].get("conflicts_with", []), f"{other} should list {m['id']}")

    def test_only_permissive_licenses_are_bundled(self):
        for m in self.cat["mods"]:
            if m.get("bundled"):
                self.assertEqual(m["license"], "MIT", m["id"])
                d = os.path.join(MODULE, *m["bundle_dir"].split("/"))
                with open(os.path.join(d, "LICENSE"), encoding="utf-8") as fh:
                    self.assertIn("Permission is hereby granted, free of charge", fh.read())
                self.assertTrue(os.path.isfile(os.path.join(d, "files", m["extension"]["key"] + ".lua")), m["id"])

    def test_bundle_index_is_current(self):
        sys.path.insert(0, os.path.join(MODULE, "tools"))
        import index_bundled
        with open(os.path.join(BUNDLED, "index.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), index_bundled.build())

    def test_third_party_notices_cover_bundle(self):
        with open(os.path.join(MODULE, "THIRD_PARTY.md"), encoding="utf-8") as fh:
            text = fh.read()
        for m in self.cat["mods"]:
            if m.get("bundled"):
                self.assertIn(m["homepage"], text)


# ---------------------------------------------------------------- library
class LibCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ironmods_test_")
        self._known = dict(roms.BY_SHA1)
        self._running = tracker.bizhawk_running
        self.running = False
        tracker.bizhawk_running = lambda: self.running
        os.makedirs(os.path.join(self.tmp, "ROM", "Emerald"))
        os.makedirs(os.path.join(self.tmp, "ROM", "FireRed"))
        os.makedirs(os.path.join(self.tmp, "Ironmon-Tracker", "extensions"))
        with open(os.path.join(self.tmp, "Ironmon-Tracker", "Settings.ini"), "w", newline="", encoding="utf-8") as fh:
            fh.write(INI)
        self.clean = make_gba("BPEE", 0)
        register_clean(self.clean, "emerald", 0)
        self.rom = os.path.join(self.tmp, "ROM", "Emerald", "Emerald.gba")
        with open(self.rom, "wb") as fh:
            fh.write(self.clean)
        self.lib = ironmods.Library(root=self.tmp)

    def tearDown(self):
        tracker.bizhawk_running = self._running
        roms.BY_SHA1.clear()
        roms.BY_SHA1.update(self._known)
        roms._CACHE.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, data):
        p = os.path.join(self.tmp, name)
        with open(p, "wb") as fh:
            fh.write(data)
        return p

    def add(self, name, data):
        return self.lib.add_file(self.write(name, data))["added"][0]

    def ini(self):
        with open(os.path.join(self.tmp, "Ironmon-Tracker", "Settings.ini"), "rb") as fh:
            return fh.read().decode()


class AddTests(LibCase):
    def test_release_zip_adds_only_catalog_variants(self):
        from ironmods import catalog
        official = ips([(0x10, b"")])
        other = ips([(0x10, b"")])
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("game_official_v1.ips", official)
            z.writestr("game_jp_v1.ips", other)
            z.writestr("game_green_v1.ips", ips([(0x10, b"")]))
        real = catalog.match_patch
        fake = {"id": "faster_emerald", "files": []}
        catalog.match_patch = lambda name, sha1, size, *a: (
            (fake, {}, "sha1") if sha1 == hashlib.sha1(official).hexdigest() else real(name, sha1, size, *a))
        try:
            added = self.lib.add_bytes("release.zip", buf.getvalue())["added"]
        finally:
            catalog.match_patch = real
        self.assertEqual(sum(1 for a in added if a.get("skipped")), 2)
        self.assertEqual([a["id"] for a in added if not a.get("skipped")], ["faster_emerald"])

    def test_bps_target_from_checksum_of_clean_rom(self):
        m = self.add("mystery.bps", bps(self.clean, changed(self.clean, [(0x2000, b"Z")])))
        self.assertEqual(m["id"], "user:mystery")
        self.assertEqual(m["target"], {"game": "emerald", "version": 0})
        self.assertEqual(m["target_how"], "checksum")
        self.assertTrue(m["available"])

    def test_ips_target_from_name_or_user(self):
        m = self.add("cool emerald fix.ips", ips([(0x10, b"\x01")]))
        self.assertEqual(m["target"]["game"], "emerald")
        m = self.add("mystery.ips", ips([(0x10, b"\x02")]))
        self.assertIsNone(m["target"])
        self.assertTrue(any("Unknown target" in p for p in m["problems"]))
        m = self.lib.set_target(m["id"], "firered", 1)
        self.assertEqual(m["target"], {"game": "firered", "version": 1})

    def test_catalog_name_match_without_hash(self):
        m = self.add("Faster.Emerald.v1.3.2.-.The.Friendship.and.Xs.Update.ups",
                     ups(self.clean, changed(self.clean, [(0x3000, b"F")])))
        self.assertEqual(m["id"], "faster_emerald")
        self.assertEqual(m["match"], "name_only")
        self.assertTrue(any("isn't the release" in p for p in m["problems"]))

    def test_patch_file_changed_after_adding(self):
        m = self.add("cool emerald fix.ips", ips([(0x10, b"")]))
        self.lib.set_enabled(m["id"], True)
        self.assertFalse([i for i in self.lib.check("emerald")["issues"] if "changed after" in i["text"]])
        with open(m["file"], "wb") as fh:
            fh.write(ips([(0x10, b"")]))
        hits = [i for i in self.lib.check("emerald")["issues"] if "changed after" in i["text"]]
        self.assertEqual([(i["level"], i["mods"]) for i in hits], [("warn", [m["id"]])])

    def test_rejections(self):
        with self.assertRaises(ironmods.ModsError):
            self.add("game.gba", self.clean)
        with self.assertRaises(ironmods.ModsError):
            self.add("game.bin", self.clean)                         # a ROM by content
        with self.assertRaises(ironmods.ModsError):
            self.add("broken.ips", b"PATCH\x00\x00\x10\x00")         # truncated
        with self.assertRaises(ironmods.ModsError):
            self.add("notes.txt", b"hello")
        bad = bytearray(ups(self.clean, changed(self.clean, [(9, b"Q")])))
        bad[6] ^= 1
        with self.assertRaises(ironmods.ModsError):
            self.add("damaged.ups", bytes(bad))
        with self.assertRaises(ironmods.ModsError):
            self.add("LauncherBridge.lua", b"return {}")

    def test_zip_safety(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("../evil.lua", "return {}")
        with self.assertRaises(ironmods.ModsError):
            self.add("evil.zip", buf.getvalue())
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("Thing.lua", "return {}")
            z.writestr("rom/Emerald.gba", b"x")
        with self.assertRaises(ironmods.ModsError):
            self.add("withrom.zip", buf.getvalue())

    def test_extension_zip_nested_folder_and_patch(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("README.txt", "read me")
            z.writestr("Cool_Extension/CoolExt.lua", 'local function X() local self = {}\n self.name = "Cool"\n'
                                                     ' self.author = "Me"\n self.version = "2.0"\n return self end\nreturn X')
            z.writestr("Cool_Extension/CoolData.txt", "data")
            z.writestr("Cool_Extension/sub/img.png", b"png")
            z.writestr("Cool_Extension/LICENSE", "MIT")
            z.writestr("FRLG_Invisible.ips", ips([(0x20, b"\x01")]))
        added = self.lib.add_file(self.write("cool.zip", buf.getvalue()))["added"]
        ext = next(a for a in added if a["kind"] == "tracker_extension")
        self.assertEqual(ext["keys"], ["CoolExt"])
        self.assertEqual((ext["name"], ext["author"], ext["version"]), ("Cool", "Me", "2.0"))
        self.assertEqual(tracker.package_files(ext["package"]), ["CoolData.txt", "CoolExt.lua", "sub/img.png"])
        patch = next(a for a in added if a["kind"] == "rom_patch")
        self.assertEqual(patch["target"]["game"], "firered")

    def test_drop_zone_scan(self):
        self.lib.ensure_folders()
        with open(os.path.join(self.tmp, "Mods", "drop emerald.ips"), "wb") as fh:
            fh.write(ips([(0x40, b"\x05")]))
        with open(os.path.join(self.tmp, "Mods", "junk.doc"), "wb") as fh:
            fh.write(b"nope")
        self.assertEqual(self.lib.scan()["added"], [], "just written: may still be downloading")
        res = self.lib.scan(settle=0)
        self.assertEqual([a["id"] for a in res["added"]], ["user:drop_emerald"])
        self.assertEqual([e["file"] for e in res["errors"]], ["junk.doc"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "Mods", "drop emerald.ips")))

    def test_drop_zone_skips_partial_and_backup_files(self):
        self.lib.ensure_folders()
        for n in ("x emerald.ips.part", "y.crdownload", "mods.json.broken-20261204-010101", "desktop.ini", "~lock.ips"):
            with open(os.path.join(self.tmp, "Mods", n), "wb") as fh:
                fh.write(b"PATCH")
        res = self.lib.scan(settle=0)
        self.assertEqual((res["added"], res["errors"]), ([], []))

    def test_drop_zone_folder_is_one_extension(self):
        # e.g. Archipelago Emerald: a .lua and a .json released as loose files
        g = self.lib.get("emerald_archipelago")["get_it"]
        self.assertEqual({os.path.dirname(a["dest"]) for a in g["assets"]},
                         {os.path.join(self.tmp, "Mods", "emerald_archipelago")})
        folder = os.path.join(self.tmp, "Mods", "emerald_archipelago")
        os.makedirs(folder)
        with open(os.path.join(folder, "ArchipelagoEmeraldExtension.lua"), "w", encoding="utf-8") as fh:
            fh.write("local function E() return {} end\nreturn E\n")
        with open(os.path.join(folder, "ArchipelagoEmerald.json"), "w", encoding="utf-8") as fh:
            fh.write("{}")
        res = self.lib.scan(settle=0)
        self.assertEqual([a["id"] for a in res["added"]], ["emerald_archipelago"], res["errors"])
        self.assertFalse(os.path.exists(folder), "moved to Mods\removed")
        v = self.lib.get("emerald_archipelago")
        self.assertTrue(v["available"])
        self.assertIsNone(v["get_it"])
        pkg = os.path.join(self.tmp, "Mods", "extensions", "emerald_archipelago")
        self.assertTrue(os.path.isfile(os.path.join(pkg, "ArchipelagoEmerald.json")))
        # reserved folders are never treated as drops
        self.assertEqual(self.lib.scan(settle=0)["added"], [])

    def test_readd_replaces_and_remove_retires(self):
        a = self.add("x emerald.ips", ips([(0x40, b"\x05")]))
        b = self.add("x emerald.ips", ips([(0x40, b"\x06")]))
        self.assertEqual(a["id"], b["id"])
        self.assertTrue(os.listdir(os.path.join(self.tmp, "Mods", "removed")))
        self.lib.remove(a["id"])
        self.assertNotIn(a["id"], [m["id"] for m in self.lib.list()])
        with self.assertRaises(ironmods.ModsError):
            self.lib.remove("calc_atk")


class EnableOrderCheckTests(LibCase):
    def test_enable_needs_file(self):
        with self.assertRaises(ironmods.ModsError):
            self.lib.set_enabled("faster_firered", True)

    def test_order_and_move(self):
        a = self.add("a emerald.ips", ips([(0x40, b"\x01")]))["id"]
        b = self.add("b emerald.ips", ips([(0x50, b"\x01")]))["id"]
        c = self.add("c emerald.ips", ips([(0x60, b"\x01")]))["id"]
        self.lib.set_enabled_many({a: True, b: True, c: True})
        self.assertEqual([m["id"] for m in self.lib.list("rom_patch") if m["enabled"]], [a, b, c])
        self.lib.move(c, 0)
        self.assertEqual([m["id"] for m in self.lib.list("rom_patch") if m["enabled"]], [c, a, b])
        self.lib.set_order([b, c, a])
        views = [m for m in self.lib.list("rom_patch") if m["enabled"]]
        self.assertEqual([(m["id"], m["order"]) for m in views], [(b, 1), (c, 2), (a, 3)])

    def test_check_skips_other_games_and_version_mismatch(self):
        fr = self.add("thing firered.ips", ips([(0x40, b"\x01")]))["id"]
        em = self.add("thing emerald.ips", ips([(0x44, b"\x01")]))["id"]
        self.lib.set_target(em, "emerald", 1)
        self.lib.set_enabled_many({fr: True, em: True})
        r = self.lib.check("emerald", "kaizo", rom=self.rom)
        st = {p["id"]: p["status"] for p in r["patches"]}
        self.assertEqual(st[fr], "skip")
        self.assertEqual(st[em], "error")
        self.assertFalse(r["ok"])

    def test_declared_conflict_and_ruleset_fit(self):
        a = self.add("Faster.Emerald.v1.3.2.ups", ups(self.clean, changed(self.clean, [(0x3000, b"F")])))
        b = self.add("Faster.Emerald.v1.2.1.ips", ips([(0x4000, b"G")]))
        self.assertEqual((a["id"], b["id"]), ("faster_emerald", "faster_emerald_121"))
        self.lib.set_enabled_many({"faster_emerald": True, "faster_emerald_121": True})
        r = self.lib.check("emerald", "kaizo")
        texts = " ".join(i["text"] for i in r["issues"])
        self.assertFalse(r["ok"])
        self.assertIn("can't be used with", texts)

    def test_prereq_rule(self):
        self.assertTrue(library.ruleset_uses_prereq("emerald", "kaizo"))        # real rulesets manifest
        self.assertTrue(library.ruleset_uses_prereq("emerald", "superkaizo"))
        self.assertFalse(library.ruleset_uses_prereq("emerald", "standard"))
        self.assertFalse(library.ruleset_uses_prereq("firered", "kaizo"))
        self.assertTrue(library.ruleset_uses_prereq("crystal", "survival", root=self.tmp))   # fallback rule
        self.assertIsNone(library.ruleset_uses_prereq("red", "kaizo", root=self.tmp))

    def test_faster_emerald_6pct_replaces_prereq(self):
        self.add("Faster.Emerald.v1.3.2.ups", ups(self.clean, changed(self.clean, [(0x3000, b"F")])))
        self.lib.set_enabled("faster_emerald", True)
        r = self.lib.check("emerald", "kaizo", rom=self.rom)
        self.assertTrue(r["ok"], r["issues"])
        self.assertTrue(r["skip_prereq"])
        self.assertTrue(any("about 12%" in i["text"] for i in r["issues"]))
        res = ironmods.build_rom(self.lib, "emerald", "survival", self.rom)
        self.assertTrue(res["skip_prereq"])
        r = self.lib.check("emerald", "standard")
        self.assertFalse(r["skip_prereq"])
        warns = [i["text"] for i in r["issues"] if i["level"] == "warn"]
        self.assertEqual(len(warns), 1)
        self.assertIn("Use Faster Emerald 1.2.1", warns[0])
        # Without a prereq-containing patch nothing is skipped.
        self.lib.set_enabled("faster_emerald", False)
        self.assertFalse(self.lib.check("emerald", "kaizo")["skip_prereq"])

    def test_two_prereq_patches_conflict(self):
        self.add("Faster.Emerald.v1.3.2.ups", ups(self.clean, changed(self.clean, [(0x3000, b"F")])))
        self.add("Faster.Emerald.v1.2.1.-.The.Bike.Update.with.6.Percent.Increase.ips", ips([(0x3000, b"F")]))
        self.lib.set_enabled_many({"faster_emerald": True, "faster_emerald_121_6pct": True})
        r = self.lib.check("emerald", "kaizo")
        self.assertFalse(r["ok"])
        self.assertTrue(any("both contain the 60% prereq" in i["text"] for i in r["issues"]))

    def test_byte_conflicts(self):
        a = self.add("a emerald.ips", ips([(0x400, b"\xAA\xBB")]))["id"]
        b = self.add("b emerald.bps", bps(self.clean, changed(self.clean, [(0x401, b"\x09")])))["id"]
        c = self.add("c emerald.ups", ups(self.clean, changed(self.clean, [(0x400, b"\xAA")])))["id"]
        self.lib.set_enabled_many({a: True, c: True})
        r = self.lib.check("emerald", "standard", rom=self.rom)
        self.assertTrue(r["ok"], r["issues"])
        self.assertTrue(any("identical changes" in i["text"] for i in r["issues"]))
        self.lib.set_enabled(b, True)
        r = self.lib.check("emerald", "standard", rom=self.rom)
        self.assertFalse(r["ok"])
        self.assertTrue(any("same part of the ROM" in i["text"] for i in r["issues"]))

    def test_replaces_ruleset_patch(self):
        fr = make_gba("BPRE", 1, seed=7)
        register_clean(fr, "firered", 1)
        self.add("Faster.FireRed.Super.Kaizo.1.0.2.ips", ips([(0x80, b"\x01")]))
        self.lib.set_enabled("faster_firered_super_kaizo", True)
        self.assertEqual(self.lib.check("firered", "superkaizo")["skip_ruleset_patches"], ["smart_ai_frlg"])
        self.assertEqual(self.lib.check("firered", "kaizo")["skip_ruleset_patches"], [])


class FollowerTests(LibCase):
    def test_follower_hacks_are_cataloged_and_blocked(self):
        followers = [m for m in self.lib.list("rom_patch") if "followers" in m["tags"]]
        self.assertGreaterEqual(len(followers), 3)
        for m in followers:
            self.assertEqual(m["category"], "rom_hack")
            self.assertFalse(m["bundled"])
            self.assertFalse(m["randomizer"]["works"])
        m = self.add("gunks-emerald-v1.1.bps", bps(self.clean, changed(self.clean, [(0x500, b"G")])))
        self.assertEqual(m["id"], "gunks_emerald")
        other = self.add("small emerald.ips", ips([(0x900, b"")]))["id"]
        self.lib.set_enabled_many({"gunks_emerald": True, other: True})
        r = self.lib.check("emerald", "kaizo", rom=self.rom)
        texts = " ".join(i["text"] for i in r["issues"] if i["level"] == "error")
        self.assertIn("can't read", texts)
        self.assertIn("no other ROM patch", texts)
        with self.assertRaises(ironmods.ModsError):
            ironmods.build_rom(self.lib, "emerald", "kaizo", self.rom)


class BuildTests(LibCase):
    def test_build_stacks_ips_bps_ups(self):
        a = self.add("a emerald.ips", ips([(0x400, b"\x01\x02")]))["id"]
        b = self.add("b emerald.bps", bps(self.clean, changed(self.clean, [(0x900, b"BB")])))["id"]
        c = self.add("c emerald.ups", ups(self.clean, changed(self.clean, [(0xA00, b"CC")])))["id"]
        self.lib.set_enabled_many({a: True, b: True, c: True})
        res = ironmods.build_rom(self.lib, "emerald", "kaizo", self.rom)
        self.assertTrue(res["changed"])
        with open(res["rom"], "rb") as fh:
            out = fh.read()
        self.assertEqual(out, changed(self.clean, [(0x400, b"\x01\x02"), (0x900, b"BB"), (0xA00, b"CC")]))
        info = romtools.identify(res["rom"])
        self.assertEqual(info["status"], "patched")
        self.assertIn("mods:", info["name"])
        again = ironmods.build_rom(self.lib, "emerald", "kaizo", self.rom)
        self.assertTrue(again["cached"])
        self.assertEqual(again["rom"], res["rom"])

    def test_nothing_enabled_returns_input(self):
        res = ironmods.build_rom(self.lib, "emerald", "kaizo", self.rom)
        self.assertEqual((res["rom"], res["changed"]), (self.rom, False))

    def test_build_on_ruleset_patched_rom(self):
        smart = romtools.patch_rom(self.rom, self.write("ruleset.bps", bps(self.clean, changed(self.clean, [(0x100, b"S")]))),
                                   os.path.join(self.tmp, "ROM", "Emerald", "Emerald Smart AI.gba"))["out"]
        m = self.add("late emerald.bps", bps(self.clean, changed(self.clean, [(0x200, b"M")])))["id"]
        self.lib.set_enabled(m, True)
        res = ironmods.build_rom(self.lib, "emerald", "superkaizo", smart)
        with open(res["rom"], "rb") as fh:
            self.assertEqual(fh.read(), changed(self.clean, [(0x100, b"S"), (0x200, b"M")]))
        self.assertEqual(romtools.identify(res["rom"])["status"], "patched")
        # A mod that changes the same bytes as the ruleset patch is a conflict.
        m2 = self.add("clash emerald.ips", ips([(0x100, b"X")]))["id"]
        self.lib.set_enabled(m2, True)
        with self.assertRaises(ironmods.ModsError):
            ironmods.build_rom(self.lib, "emerald", "superkaizo", smart)

    def test_refuses_modified_rom(self):
        p = self.write("ROM/Emerald/hacked.gba", changed(self.clean, [(0x5000, b"H")]))
        m = self.add("x emerald.ips", ips([(0x40, b"\x01")]))["id"]
        self.lib.set_enabled(m, True)
        with self.assertRaises(ironmods.ModsError):
            ironmods.build_rom(self.lib, "emerald", "kaizo", p)

    @unittest.skipUnless(os.path.exists(REAL_EMERALD), "real Emerald ROM not present")
    def test_real_emerald_ups(self):
        clean = roms.read_rom_bytes(REAL_EMERALD)
        tgt = changed(clean, [(0x700000, b"IRONMODS"), (0xF00000, b"\x00\x01")])
        out = formats.apply_ups(clean, ups(clean, tgt))
        self.assertEqual(out, tgt)
        self.assertEqual(formats.diff_ranges(clean, out), [(0x700000, 0x700008), (0xF00000, 0xF00002)])


class TrackerTests(LibCase):
    def ext_dir(self, *p):
        return os.path.join(self.tmp, "Ironmon-Tracker", "extensions", *p)

    def test_enable_installs_bundled_and_keeps_ini(self):
        r = self.lib.set_enabled("calc_atk", True)
        self.assertTrue(r["tracker"]["ok"], r)
        self.assertTrue(os.path.exists(self.ext_dir("CalcAtk.lua")))
        ini = self.ini()
        self.assertIn("CalcAtk=true\r\n", ini)
        self.assertIn("LauncherBridge=true\r\n", ini)
        self.assertIn("LauncherBridge_EventsFile=C:\\x.jsonl\r\n", ini)
        self.assertNotIn("\n\n", ini.replace("\r\n", "\n").replace("\n\n[", "|["))
        v = self.lib.get("calc_atk")
        self.assertTrue(v["tracker"]["installed"] and v["tracker"]["enabled"])
        self.lib.set_enabled("calc_atk", False)
        self.assertIn("CalcAtk=false", self.ini())
        self.assertTrue(os.path.exists(self.ext_dir("CalcAtk.lua")))
        self.lib.uninstall_extension("calc_atk")
        self.assertFalse(os.path.exists(self.ext_dir("CalcAtk.lua")))
        self.assertNotIn("CalcAtk", self.ini())
        self.assertIn("LauncherBridge=true", self.ini())

    def test_presets_resolve_per_game_and_ruleset(self):
        by = lambda g, m: {p["id"]: [x["id"] for x in p["mods"]] for p in self.lib.presets(g, m)}
        self.assertEqual(by("emerald", "kaizo")["fast_start"], ["faster_emerald"])
        self.assertEqual(by("emerald", "standard")["fast_start"], ["faster_emerald_121"])
        self.assertEqual(by("firered", "superkaizo")["fast_start"], ["faster_firered_super_kaizo"])
        self.assertEqual(by("firered", "kaizo")["fast_start"], ["faster_firered"], "one Faster patch, never both")
        self.assertIn("overworld_items", by("firered", "kaizo")["battle_math"])
        self.assertNotIn("overworld_items", by("emerald", "kaizo")["battle_math"], "FRLG only")
        self.assertEqual(by("crystal", None), {"recommended": ["lead_follower_gb"], "just_for_fun": ["lead_follower_gb"]})
        with open(os.path.join(MODULE, "data", "presets.json"), encoding="utf-8") as fh:
            presets = json.load(fh)["presets"]
        cat_by = ironmods.catalog.by_id()
        cats = ironmods.catalog.categories()
        for p in presets:
            for mod_id in p["mods"]:
                self.assertIn(mod_id, cat_by, p["id"])
                self.assertEqual(cats[cat_by[mod_id]["ironmon"]["category"]]["legal"], "yes", mod_id)

    def test_apply_preset_turns_on_available_and_lists_missing(self):
        r = self.lib.apply_preset("battle_math", "emerald", "kaizo")
        self.assertEqual(r["missing"], [])
        for mod_id in ("calc_atk", "hp_ruler", "encounter_details"):
            self.assertTrue(self.lib.get(mod_id)["enabled"], mod_id)
        self.assertIn("EncounterDetails=true", self.ini())
        p = next(x for x in self.lib.presets("emerald", "kaizo") if x["id"] == "battle_math")
        self.assertTrue(p["on"])
        r = self.lib.apply_preset("streaming", "emerald", "kaizo")
        self.assertTrue(r["missing"] and all(m["get_it"] for m in r["missing"]))
        self.assertTrue(self.lib.get("favorites_as_sources")["enabled"])
        self.assertFalse(self.lib.get("ironmon_connect")["enabled"], "not downloaded: left off")
        self.lib.apply_preset("battle_math", "emerald", "kaizo", on=False)
        self.assertFalse(self.lib.get("calc_atk")["enabled"])
        with self.assertRaises(ironmods.ModsError):
            self.lib.apply_preset("fast_start", "crystal")

    def test_check_warns_when_custom_code_is_off(self):
        self.lib.set_enabled("calc_atk", True)
        texts = lambda: " ".join(i["text"] for i in self.lib.check("emerald", "kaizo")["issues"])
        self.assertNotIn("Allow custom code", texts())
        ini = self.ini().replace("Enable_custom_extensions=true", "Enable_custom_extensions=false")
        with open(os.path.join(self.tmp, "Ironmon-Tracker", "Settings.ini"), "w", newline="", encoding="utf-8") as fh:
            fh.write(ini)
        self.assertIn("Allow custom code", texts())
        self.lib.sync_tracker()
        self.assertNotIn("Allow custom code", texts(), "a sync turns it back on")

    def test_check_names_outside_requirements(self):
        self.lib.set_enabled("favorites_as_sources", True)
        issues = self.lib.check("emerald", "kaizo")["issues"]
        self.assertTrue(any("needs OBS" in i["text"] for i in issues), issues)
        self.assertIn("OBS", self.lib.get("favorites_as_sources")["about"]["requires"])

    def test_check_offers_updates_for_hand_installed_extensions(self):
        # an old Auto-Pedometer put in the Tracker folder by hand
        with open(self.ext_dir("AutoPedometer.lua"), "w", encoding="utf-8") as fh:
            fh.write('local function E()\n local self = {}\n self.version = "1.0"\n return self end\nreturn E\n')
        ini = self.ini().replace("[extensions]\r\n", "[extensions]\r\nAutoPedometer=true\r\n")
        with open(os.path.join(self.tmp, "Ironmon-Tracker", "Settings.ini"), "w", newline="", encoding="utf-8") as fh:
            fh.write(ini)
        self.assertIn("AutoPedometer=true", self.ini())
        texts = " ".join(i["text"] for i in self.lib.check("firered", "kaizo")["issues"])
        self.assertIn("Auto-Pedometer 1.0 is installed; 1.1 is out", texts)
        self.assertEqual(library._version_tuple("v1.2.10"), (1, 2, 10))
        self.assertLess(library._version_tuple("1.9"), library._version_tuple("1.10"))

    def test_recommended_preset(self):
        rec = {p["id"]: [m["id"] for m in p["mods"]] for p in self.lib.presets("emerald", "kaizo")}["recommended"]
        self.assertEqual(rec, ["faster_emerald", "tp_lead_details", "tp_coverage", "tp_boss_check"])
        rec = {p["id"]: [m["id"] for m in p["mods"]] for p in self.lib.presets("firered", "standard")}["recommended"]
        self.assertEqual(rec[0], "faster_firered")
        self.assertEqual({p["id"]: [m["id"] for m in p["mods"]] for p in self.lib.presets("red")}["recommended"],
                         ["lead_follower_gb"])

    def test_cli_summary_and_presets(self):
        import contextlib
        import io
        from unittest import mock
        from ironmods import __main__ as cli
        out = io.StringIO()
        with mock.patch.object(cli, "Library", lambda: self.lib), contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["preset", "fast_start", "emerald", "kaizo"]), 0)
            self.assertEqual(cli.main(["preset", "know_your_lead", "emerald", "kaizo"]), 0)
            self.assertEqual(cli.main(["presets", "emerald", "kaizo"]), 0)
            self.assertEqual(cli.main(["summary", "emerald", "kaizo"]), 0)
            self.assertEqual(cli.main(["preset", "fast_start", "emerald", "kaizo", "off"]), 0)
        text = out.getvalue()
        self.assertIn("download first: Faster Emerald", text)
        self.assertRegex(text, r"(?m)^ON  know_your_lead .*Run Timeline")
        self.assertRegex(text, r"(?m)^    fast_start .*\(download\)")
        self.assertRegex(text, r"(?m)^\d+ mods on: |^Mods on: ")
        self.assertTrue(self.lib.get("tp_timeline")["enabled"])

    def test_summary_line(self):
        s = self.lib.summary("emerald", "kaizo")
        defaults = [m["name"] for m in self.lib.list() if m["enabled"]]
        self.assertEqual(s["count"], len(defaults))
        self.lib.set_enabled_many({"calc_atk": True, "hp_ruler": True, "death_quotes": True})
        s = self.lib.summary("emerald", "kaizo")
        self.assertEqual(s["count"], len(defaults) + 3)
        self.assertRegex(s["text"], r"^\d+ mods on: .+ and \d+ more\.$")
        self.assertEqual((s["errors"], s["warnings"], s["first_problem"]), (0, 0, ""))
        self.assertEqual(self.lib.summary("crystal")["text"], "No mods on.")
        # a casual mod on: counted, and its warning surfaces
        self.lib.add_file(self.write("Kaizo Ironmon.ips", b"PATCH" + b"EOF"))
        s = self.lib.summary("firered", "kaizo")
        self.assertIsInstance(s["first_problem"], str)

    def test_folder_package_installs_subfolders(self):
        self.lib.set_enabled("smacker_tracker", True)
        self.assertTrue(os.path.exists(self.ext_dir("SmackerTracker", "dist", "js", "script.min.js")))
        self.lib.uninstall_extension("smacker_tracker")
        self.assertFalse(os.path.exists(self.ext_dir("SmackerTracker")))

    def test_pending_while_bizhawk_open(self):
        self.running = True
        r = self.lib.set_enabled("death_quotes", True)
        self.assertTrue(r["tracker"]["pending"])
        self.assertFalse(os.path.exists(self.ext_dir("DeathQuotes.lua")))
        self.assertTrue(self.lib.get("death_quotes")["tracker"]["pending"])
        with self.assertRaises(ironmods.ModsError):
            self.lib.uninstall_extension("death_quotes")
        self.running = False
        r = ironmods.prepare_launch("emerald", "kaizo", self.rom, lib=self.lib)
        # default-on mods (Coverage, Lead Details) go in with the first sync too
        defaults = sorted(m["id"] for m in ironmods.catalog.entries() if m.get("default_on"))
        self.assertEqual(sorted(r["tracker"]["enabled"]), sorted(["death_quotes"] + defaults))
        self.assertIn("DeathQuotes=true", self.ini())
        self.assertEqual(r["rom"], self.rom)

    def test_coverage_is_on_by_default_until_turned_off(self):
        self.assertTrue(self.lib.get("tp_coverage")["enabled"])
        self.assertTrue(self.lib.get("tp_coverage")["default_on"])
        self.lib.sync_tracker()
        self.assertTrue(os.path.exists(self.ext_dir("TPCoverage.lua")))
        self.assertIn("TPCoverage=true", self.ini())
        self.lib.set_enabled("tp_coverage", False)
        self.assertFalse(self.lib.get("tp_coverage")["enabled"])
        self.assertIn("TPCoverage=false", self.ini())
        self.assertFalse(self.lib.get("death_quotes")["enabled"], "other mods stay off by default")

    def test_clash_with_hand_installed_file(self):
        with open(self.ext_dir("DeathQuotes.lua"), "w", encoding="utf-8") as fh:
            fh.write("return {} -- someone else's")
        r = self.lib.set_enabled("death_quotes", True)
        self.assertFalse(r["tracker"]["ok"])
        self.assertIn("already in the tracker", r["tracker"]["errors"][0])

    def test_user_edits_survive_uninstall(self):
        self.lib.set_enabled("im_attached", True)
        with open(self.ext_dir("ImAttachedExtension.lua"), "a", encoding="utf-8") as fh:
            fh.write("\n-- my tweak")
        out = self.lib.uninstall_extension("im_attached")
        self.assertEqual(out["kept"], ["ImAttachedExtension.lua"])
        self.assertTrue(os.path.exists(self.ext_dir("ImAttachedExtension.lua")))

    def test_unmanaged_and_protected(self):
        with open(self.ext_dir("HandMade.lua"), "w", encoding="utf-8") as fh:
            fh.write('return { name = "Hand Made" }')
        with open(self.ext_dir("LauncherBridge.lua"), "w", encoding="utf-8") as fh:
            fh.write("return {}")
        ids = [m["id"] for m in self.lib.list("tracker_extension")]
        self.assertIn("tracker:HandMade", ids)
        self.assertNotIn("tracker:LauncherBridge", ids)
        self.lib.set_enabled("tracker:HandMade", True)
        self.assertIn("HandMade=true", self.ini())

    def test_tampered_bundle_not_installed(self):
        orig = self.lib._verify_bundle
        self.lib._verify_bundle = lambda v: False
        r = self.lib.set_enabled("pixel_font", True)
        self.lib._verify_bundle = orig
        self.assertFalse(r["tracker"]["ok"])
        self.assertFalse(os.path.exists(self.ext_dir("PixelFont.lua")))

    def test_bundles_verify(self):
        for m in self.lib.list("tracker_extension"):
            if m["source"] == "bundled":
                self.assertTrue(self.lib._verify_bundle(m), m["id"])

    def test_ini_update_new_section_lf_file(self):
        p = self.write("t.ini", b"[a]\nx=1\n")
        tracker.ini_update(p, "extensions", {"K": "true"})
        tracker.ini_update(p, "a", {"x": None, "y": "2"})
        with open(p, "rb") as fh:
            self.assertEqual(fh.read(), b"[a]\ny=2\n\n[extensions]\nK=true\n")

    def test_lua_meta(self):
        p = self.write("m.lua", b'local function E()\n local self = {}\n self.version = "1.2"\n self.name = "N"\n'
                                b' self.author = "A"\n return self\nend\nreturn E\n')
        self.assertEqual(tracker.lua_meta(p), {"name": "N", "author": "A", "version": "1.2"})


class PortTests(LibCase):
    """Faster Sapphire -> Ruby port (ironmods/ports.py, data/ports/faster_sapphire_to_ruby.json)."""

    def test_moves_bytes_and_pointers(self):
        import hashlib
        from ironmods import ports
        rom = bytearray(range(256)) * 4
        # a Ruby script at 0x120: goto 0x08000210 (a Ruby address) followed by two bytes
        rom[0x120:0x127] = b"\x05" + (0x08000210).to_bytes(4, "little") + b"\xAA\xBB"
        rom = bytes(rom)
        # the Sapphire patch (Sapphire is 0x10 earlier here): change the goto's low byte and the last byte
        sap_ips = ips([(0x111, b"\x08"), (0x116, b"\xCC")])
        r = {"input_ips_sha1": hashlib.sha1(sap_ips).hexdigest(), "rom_sha1": hashlib.sha1(rom).hexdigest(),
             "result_rom_sha1": "", "clusters": [{"src": 0x10C, "dst": 0x11C, "length": 16,
                                                  "unrelocate": [[5, -0x10]], "relocate": [[5, 0x10]]}]}
        want = bytearray(rom)
        want[0x121:0x125] = (0x08000218).to_bytes(4, "little")  # Sapphire 0x08000200 -> low byte 08 -> +0x10
        want[0x126] = 0xCC
        with self.assertRaisesRegex(ports.PortError, "doesn't match the checked result"):
            ports.port(sap_ips, rom, r)
        r["result_rom_sha1"] = hashlib.sha1(bytes(want)).hexdigest()
        out_ips, out = ports.port(sap_ips, rom, r)
        self.assertEqual(out, bytes(want))
        self.assertEqual(formats.apply_any(rom, out_ips), bytes(want))
        with self.assertRaisesRegex(ports.PortError, "isn't Faster Sapphire"):
            ports.port(sap_ips + b"x", rom, r)
        with self.assertRaisesRegex(ports.PortError, "Ruby v1.1"):
            ports.port(sap_ips, rom[:-1] + b"\x00", r)

    def test_write_ips_round_trip(self):
        import random
        from ironmods import ports
        rnd = random.Random(7)
        old = bytes(rnd.randrange(256) for _ in range(0x460000))
        new = bytearray(old)
        for _ in range(300):
            at = rnd.randrange(len(old) - 40)
            for i in range(rnd.randrange(1, 30)):
                new[at + i] = rnd.randrange(256)
        new[0x454F46] ^= 0xFF  # a change right at the "EOF" offset
        patch = ports.write_ips(old, bytes(new))
        self.assertEqual(formats.apply_any(old, patch), bytes(new))

    def cat_mods(self):
        with open(os.path.join(MODULE, "data", "catalog.json"), encoding="utf-8") as fh:
            return json.load(fh)["mods"]

    def check_map(self, r, allowed=None):
        last = -1
        for c in r["clusters"]:
            self.assertGreater(c["dst"], last)
            last = c["dst"] + c["length"] - 1
            for k, d in c["unrelocate"] + c["relocate"] + c.get("unbl", []) + c.get("bl", []):
                self.assertTrue(0 <= k <= c["length"] - 4)
                if allowed is not None:
                    self.assertIn(abs(d), allowed, d)

    def test_shipped_map_is_sane(self):
        from ironmods import ports
        with open(ports.RECIPE, encoding="utf-8") as fh:
            r = json.load(fh)
        mods = {m["id"]: m for m in self.cat_mods()}
        self.assertEqual(r["input_ips_sha1"], mods["faster_sapphire"]["files"][0]["sha1"])
        self.assertEqual(r["rom_sha1"], "610b96a9c9a7d03d2bafb655e7560ccff1a6d894")  # Pokemon Ruby (U) v1.1
        self.check_map(r, {4, 92, 96, 108, 112})
        self.assertEqual(mods["faster_ruby_port"]["files"][0]["name"], ports.OUT_NAME)
        self.assertEqual(mods["faster_ruby_port"]["files"][0]["version"], 1)

    def test_make_needs_faster_sapphire_and_shows_how(self):
        v = self.lib.get("faster_ruby_port")
        self.assertFalse(v["available"])
        self.assertEqual(v["make"]["from_mod"], "faster_sapphire")
        self.assertFalse(v["make"]["have_source"])
        self.assertIn("First add Faster Sapphire", v["make"]["text"])
        self.assertIsNone(v["get_it"])
        with self.assertRaisesRegex(ironmods.ModsError, "Add Faster Sapphire 1.0"):
            self.lib.make_faster_ruby(self.write("Ruby.gba", b"x"))
        with self.assertRaisesRegex(ironmods.ModsError, "isn't Faster Sapphire"):
            self.lib.make_faster_ruby(self.write("Ruby.gba", b"x"), self.write("fs.ips", ips([(1, b"a")])))

    def test_leafgreen_map_is_sane(self):
        from ironmods import ports
        r = ports.load_map("faster_leafgreen_port")
        mods = {m["id"]: m for m in self.cat_mods()}
        self.assertEqual(r["input_ips_sha1"], mods["faster_firered"]["files"][0]["sha1"])
        self.assertEqual(r["rom_sha1"], "7862c67bdecbe21d1d69ce082ce34327e1c6ed5e")  # Pokemon LeafGreen (U) v1.1
        self.check_map(r)
        lg = mods["faster_leafgreen_port"]
        self.assertEqual(lg["files"][0]["name"], ports.PORTS["faster_leafgreen_port"]["out_name"])
        self.assertEqual(lg["games"], ["leafgreen"])
        self.assertTrue(lg.get("original"))

    def test_make_leafgreen_needs_faster_firered(self):
        v = self.lib.get("faster_leafgreen_port")
        self.assertFalse(v["available"])
        self.assertEqual(v["make"]["from_mod"], "faster_firered")
        self.assertIn("First add Faster FireRed", v["make"]["text"])
        with self.assertRaisesRegex(ironmods.ModsError, "Add Faster FireRed 1.3.2"):
            self.lib.make_port("faster_leafgreen_port", self.write("LeafGreen.gba", b"x"))
        with self.assertRaisesRegex(ironmods.ModsError, "isn't Faster FireRed"):
            self.lib.make_port("faster_leafgreen_port", self.write("LeafGreen.gba", b"x"),
                               self.write("ffr.ips", ips([(1, b"a")])))

    @unittest.skipUnless(os.environ.get("IRONMODS_FASTER_FIRERED") and os.environ.get("IRONMODS_LEAFGREEN_ROM"),
                         "set IRONMODS_FASTER_FIRERED and IRONMODS_LEAFGREEN_ROM to run the real port")
    def test_real_leafgreen_port(self):
        m = self.lib.make_port("faster_leafgreen_port", os.environ["IRONMODS_LEAFGREEN_ROM"],
                               os.environ["IRONMODS_FASTER_FIRERED"])["added"][0]
        self.assertEqual(m["id"], "faster_leafgreen_port")
        self.assertEqual(m["match"], "sha1")
        self.assertIsNone(m["make"])

    @unittest.skipUnless(os.environ.get("IRONMODS_FASTER_SAPPHIRE") and os.environ.get("IRONMODS_RUBY_ROM"),
                         "set IRONMODS_FASTER_SAPPHIRE and IRONMODS_RUBY_ROM to run the real port")
    def test_real_port(self):
        m = self.lib.make_faster_ruby(os.environ["IRONMODS_RUBY_ROM"], os.environ["IRONMODS_FASTER_SAPPHIRE"])["added"][0]
        self.assertEqual(m["id"], "faster_ruby_port")
        self.assertEqual(m["match"], "sha1")
        self.assertEqual(m["target"], {"game": "ruby", "version": 1})
        self.assertIsNone(m["make"])


class LeadFollowerTests(unittest.TestCase):
    """Our own follower extension, run in BizHawk's Lua 5.4 against a fake overworld (tests/lua/lead_follower_spec.lua)."""
    EXT = os.path.join(BUNDLED, "tracker", "lead_follower", "files", "LeadFollower.lua")
    SPEC = os.path.join(HERE, "lua", "lead_follower_spec.lua")

    def test_lua_spec(self):
        import lua_runner
        if lua_runner.lua() is None:
            self.skipTest("BizHawk lua54.dll not found")
        ok, names = lua_runner.run(self.SPEC, self.EXT, "list")
        self.assertTrue(ok, names)
        self.assertGreaterEqual(len(names.split(",")), 15)
        for name in names.split(","):
            with self.subTest(name):
                self.assertEqual(lua_runner.run(self.SPEC, self.EXT, name), (True, "ok"))

    def test_never_writes_memory(self):
        with open(self.EXT, encoding="utf-8") as fh:
            src = fh.read()
        for bad in ("memory.write", "Memory.write", "writebyte", "writeword", "writedword", "write_u", "write_s",
                    "io.open", "os.execute", "os.remove"):
            self.assertNotIn(bad, src)

    def test_catalog_entry(self):
        from ironmods import catalog
        e = catalog.by_id()["lead_follower"]
        self.assertTrue(e["original"])
        self.assertEqual(e["kind"], "tracker_extension")
        self.assertTrue(e["bundled"])
        self.assertEqual(e["license"], "MIT")
        self.assertEqual(e["ironmon"]["category"], "display")
        self.assertEqual(e["ironmon"]["rulesets"], "all")
        self.assertEqual(e["extension"]["key"], "LeadFollower")
        self.assertEqual(tracker.lua_meta(self.EXT)["name"], "Lead Follower")
        self.assertIn("LeadFollower.lua", os.listdir(os.path.dirname(self.EXT)))


FAKE_SPRITEDATA = """SpriteData = { Types = { Idle = "idle", Walk = "walk" } }
SpriteData.WalkingPals = {}
for _, id in ipairs({ 4, 155, 158 }) do
  SpriteData.WalkingPals[id] = { [SpriteData.Types.Walk] = { w = 32, h = 40, x = 0, y = 0, durations = { 8, 10, 8, 10 } },
    [SpriteData.Types.Idle] = { w = 40, h = 56, x = 0, y = 0, durations = { 40, 2, 3, 3, 3, 2 } } }
end
function SpriteData.initialize() Options.getIconSet() end
"""


class LeadFollowerGBTests(LibCase):
    """The Game Boy follower (bizhawk_script) and the launch script that loads it before the Gen 1/2 tracker."""
    SCRIPT = os.path.join(BUNDLED, "bizhawk", "lead_follower_gb", "files", "LeadFollowerGB.lua")
    SPEC = os.path.join(HERE, "lua", "lead_follower_gb_spec.lua")

    def fake_tracker(self):
        d = os.path.join(self.tmp, "Ironmon-Tracker", "ironmon_tracker", "data")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "SpriteData.lua"), "w", encoding="utf-8") as fh:
            fh.write(FAKE_SPRITEDATA)
        return os.path.join(self.tmp, "Ironmon-Tracker").replace(os.sep, "/") + "/"

    def lua(self):
        import lua_runner
        if lua_runner.lua() is None:
            self.skipTest("BizHawk lua54.dll not found")
        return lua_runner

    def test_lua_spec(self):
        lr = self.lua()
        td = self.fake_tracker()
        ok, names = lr.run(self.SPEC, self.SCRIPT, "list", td)
        self.assertTrue(ok, names)
        self.assertGreaterEqual(len(names.split(",")), 10)
        for name in names.split(","):
            with self.subTest(name):
                self.assertEqual(lr.run(self.SPEC, self.SCRIPT, name, td), (True, "ok"))

    def test_never_writes_memory(self):
        with open(self.SCRIPT, encoding="utf-8") as fh:
            src = fh.read()
        for bad in ("memory.write", "write_u8", "write_u16", "writebyte", "io.open", "os.execute", "os.remove"):
            self.assertNotIn(bad, src)

    def test_feet_table_matches_gen3(self):
        import re
        pat = re.compile(r'FEET_DATA = "([^"]*)"')
        with open(self.SCRIPT, encoding="utf-8") as fh:
            gb = pat.search(fh.read()).group(1)
        with open(LeadFollowerTests.EXT, encoding="utf-8") as fh:
            gba = pat.search(fh.read()).group(1)
        self.assertEqual(gb, gba)

    def test_listed_for_gen12_only(self):
        m = self.lib.get("lead_follower_gb")
        self.assertEqual(m["kind"], "bizhawk_script")
        self.assertTrue(m["available"] and os.path.isfile(m["script"]))
        self.assertIn("lead_follower_gb", [x["id"] for x in self.lib.list(game="crystal")])
        self.assertNotIn("lead_follower_gb", [x["id"] for x in self.lib.list(game="yellow")])
        self.assertNotIn("lead_follower_gb", [x["id"] for x in self.lib.list(game="emerald")])
        self.assertNotIn("lead_follower", [x["id"] for x in self.lib.list(game="crystal")])

    def test_launch_lua(self):
        bridge = os.path.join(self.tmp, "bridge.lua")
        with open(bridge, "w", encoding="utf-8") as fh:
            fh.write('BRIDGE_RAN = true\nreturn "bridge"\n')
        self.assertEqual(self.lib.launch_lua("crystal", bridge), bridge)  # nothing enabled
        self.lib.set_enabled("lead_follower_gb")
        self.assertEqual(self.lib.launch_lua("yellow", bridge), bridge)  # not for Yellow
        path = self.lib.launch_lua("crystal", bridge)
        self.assertNotEqual(path, bridge)
        self.assertTrue(path.startswith(os.path.join(self.tmp, "Mods", "built")))
        report = self.lib.check("crystal", "kaizo")
        self.assertFalse([i for i in report["issues"] if "lead_follower_gb" in i["mods"] and i["level"] == "error"])
        # run the launch script in BizHawk's Lua: the follower registers a frame callback, then the bridge runs
        lr = self.lua()
        self.fake_tracker()
        probe = os.path.join(self.tmp, "probe.lua")
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("""local launch = ...
local frames = 0
memory = { getmemorydomainlist = function() return { "WRAM" } end, getmemorydomainsize = function() return 0x8000 end,
  read_u8 = function() return 0 end }
event = { onframeend = function(fn) frames = frames + 1 end, onexit = function() end }
gui = { clearGraphics = function() end, drawImageRegion = function() end }
console = { log = function(s) error(s) end }
dofile(launch)
assert(BRIDGE_RAN, "bridge didn't run")
assert(frames == 1, "follower didn't register")
assert(IRONMODS_CONFIG.game == "crystal")
return "ok"
""")
        self.assertEqual(lr.run(probe, path.replace(os.sep, "/")), (True, "ok"))


if __name__ == "__main__":
    unittest.main()
