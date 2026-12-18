"""Add a ROM (2026-12-15): a ROM picked or dropped from anywhere is checked and put in its game's folder.

core.add_rom (POST /api/roms/add {file: data URL, name}) checks the file by hash with romtools: a clean ROM is copied
into ROM\\<Game> (never over a file, never twice), a zip is opened first, and anything else is refused with a sentence
that says what it is and which versions work. No real ROMs here: made-up GBA files with real headers, and a made-up
"clean" hash added to romtools' table for the test.
"""
import base64
import hashlib
import http.client
import io
import json
import os
import unittest
import zipfile
from unittest import mock

import sandbox

box = sandbox.get()
core = box.core
rt = box.romtools
UI = os.path.join(os.path.dirname(core.__file__), "..", "ui", "index.html")


def gba(code="BPEE", version=0, size=1 << 12, fill=b"\x11", good_checksum=True):
    """A small file with a real GBA header for `code`: romtools reads the game, region and version from it."""
    data = bytearray(fill * size)
    data[0xA0:0xAC] = b"POKEMON EMER"
    data[0xAC:0xB0] = code.encode()
    data[0xB0:0xB2] = b"01"
    data[0xB2] = 0x96
    data[0xBC] = version
    chk = (-(sum(data[0xA0:0xBD]) + 0x19)) & 0xFF
    data[0xBD] = chk if good_checksum else (chk + 1) & 0xFF
    return bytes(data)


CLEAN = gba(fill=b"\x22")
CLEAN_FR = gba(code="BPRE", fill=b"\x33")


def zipped(*files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files:
            z.writestr(name, data)
    return buf.getvalue()


class AddRom(unittest.TestCase):
    def setUp(self):
        table = dict(rt.roms.BY_SHA1)
        for data, game, name in ((CLEAN, "emerald", "Pokemon Emerald (USA, Europe)"),
                                 (CLEAN_FR, "firered", "Pokemon FireRed (USA)")):
            table[hashlib.sha1(data).hexdigest()] = {"game": game, "name": name, "platform": "gba", "region": "USA",
                                                     "version": 0, "label": "1.0", "sha1": hashlib.sha1(data).hexdigest()}
        p = mock.patch.object(rt.roms, "BY_SHA1", table)
        p.start()
        self.addCleanup(p.stop)
        self.folders = {g: core.game_folder(g) for g in ("emerald", "firered")}
        self.before = {g: set(os.listdir(f)) if os.path.isdir(f) else set() for g, f in self.folders.items()}
        self.addCleanup(self.cleanup)

    def cleanup(self):
        for g, f in self.folders.items():
            if os.path.isdir(f):
                for n in set(os.listdir(f)) - self.before[g]:
                    os.remove(os.path.join(f, n))

    def new_files(self, game):
        return sorted(set(os.listdir(self.folders[game])) - self.before[game])

    # ------------------------------------------------------------ clean ROMs
    def test_a_clean_rom_goes_in_its_games_folder(self):
        r = core.add_rom(CLEAN, "C:\\Users\\me\\Downloads\\my emerald.gba")
        self.assertEqual([a["game"] for a in r["added"]], ["emerald"])
        self.assertEqual(r["refused"], [])
        self.assertEqual(self.new_files("emerald"), ["my emerald.gba"])
        with open(os.path.join(self.folders["emerald"], "my emerald.gba"), "rb") as f:
            self.assertEqual(f.read(), CLEAN)
        self.assertIn("Added Emerald", r["message"])
        self.assertFalse(any(n.endswith(".part") for n in os.listdir(self.folders["emerald"])))

    def test_the_same_rom_twice_is_not_added_again(self):
        core.add_rom(CLEAN, "emerald.gba")
        r = core.add_rom(CLEAN, "another name.gba")
        self.assertEqual(r["added"], [])
        self.assertEqual([a["file"] for a in r["already"]], ["emerald.gba"])
        self.assertEqual(self.new_files("emerald"), ["emerald.gba"])
        self.assertIn("already has this exact ROM", r["message"])

    def test_never_writes_over_a_file(self):
        os.makedirs(self.folders["emerald"], exist_ok=True)
        mine = os.path.join(self.folders["emerald"], "emerald.gba")
        with open(mine, "wb") as f:
            f.write(b"my own notes, not a ROM")
        r = core.add_rom(CLEAN, "emerald.gba")
        self.assertEqual(r["added"][0]["file"], "emerald (2).gba")
        with open(mine, "rb") as f:
            self.assertEqual(f.read(), b"my own notes, not a ROM")

    def test_the_file_name_is_made_safe(self):
        r = core.add_rom(CLEAN, '../../evil<>:"|?*name.bin')
        self.assertEqual(r["added"][0]["file"], "evilname.gba")   # no folders, no characters Windows refuses, .gba
        r2 = core.add_rom(CLEAN_FR, "...")
        self.assertEqual(r2["added"][0]["file"], "FireRed.gba")
        self.assertEqual(core._rom_file_name("a/b\\c.gba", "emerald"), "c.gba")

    def test_a_zip_is_opened_and_every_rom_in_it_checked(self):
        data = zipped(("roms/Emerald.gba", CLEAN), ("FireRed.gba", CLEAN_FR), ("readme.txt", b"hi"))
        r = core.add_rom(data, "both.zip")
        self.assertEqual(sorted(a["game"] for a in r["added"]), ["emerald", "firered"])
        self.assertEqual(self.new_files("emerald"), ["Emerald.gba"])
        self.assertEqual(self.new_files("firered"), ["FireRed.gba"])

    def test_zips_that_cant_be_used_say_why(self):
        r = core.add_rom(zipped(("readme.txt", b"hi")), "nothing.zip")
        self.assertIn("has no ROM in it", r["refused"][0]["why"])
        r = core.add_rom(b"PK\x03\x04 broken", "broken.zip")
        self.assertIn("damaged or locked zip", r["refused"][0]["why"])
        r = core.add_rom(b"7z\xbc\xaf", "emerald.7z")
        self.assertIn("Extract the ROM", r["refused"][0]["why"])
        self.assertEqual(self.new_files("emerald"), [])

    # ------------------------------------------------------------ files that aren't a clean ROM
    def test_another_region_is_refused_with_the_versions_that_work(self):
        r = core.add_rom(gba(code="BPEJ"), "emerald jp.gba")
        self.assertEqual(r["added"], [])
        why = r["refused"][0]["why"]
        self.assertIn("emerald jp.gba is Pokemon Emerald, but not a release the launcher can use", why)
        self.assertIn("English (USA)", why)
        self.assertIn("The versions that work: Pokemon Emerald (USA, Europe)", why)
        self.assertEqual(self.new_files("emerald"), [])

    def test_a_patched_or_randomized_rom_is_refused(self):
        r = core.add_rom(gba(fill=b"\x44"), "AutoRandomized.gba")
        why = r["refused"][0]["why"]
        self.assertIn("has been changed: patched, randomized, a ROM hack or a bad dump", why)
        self.assertIn("ROM\\Hacks", why)
        self.assertEqual(self.new_files("emerald"), [])

    def test_a_damaged_rom_is_refused(self):
        r = core.add_rom(gba(good_checksum=False, fill=b"\x55"), "bad.gba")
        why = r["refused"][0]["why"]
        self.assertIn("it's damaged", why)
        self.assertIn("header checksum", why)

    def test_not_a_rom_at_all(self):
        r = core.add_rom(b"just some text", "notes.txt")
        self.assertIn("isn't a Pokemon ROM the launcher knows", r["refused"][0]["why"])
        self.assertIn("LeafGreen", r["message"])
        self.assertEqual(core.add_rom(b"", "empty.gba")["refused"][0]["why"], "empty.gba is empty.")

    def test_patches_saves_and_scripts_say_where_they_go(self):
        self.assertIn("Mods tab", core.add_rom(b"PATCH", "Smart AI.ips")["refused"][0]["why"])
        self.assertIn("save file", core.add_rom(b"\0" * 64, "Emerald.sav")["refused"][0]["why"])
        self.assertIn("savestate", core.add_rom(b"\0" * 64, "slot1.State")["refused"][0]["why"])
        self.assertIn("Lua script", core.add_rom(b"-- lua", "ext.lua")["refused"][0]["why"])

    def test_too_big(self):
        with mock.patch.object(core, "ADD_ROM_MAX", 100):
            self.assertIn("far bigger than any", core.add_rom(b"\0" * 200, "huge.gba")["refused"][0]["why"])

    def test_a_write_that_fails_leaves_nothing_behind(self):
        real = os.replace

        def boom(a, b):
            if a.endswith(".part"):
                raise OSError(28, "No space left on device")
            return real(a, b)
        with mock.patch.object(core.os, "replace", boom):
            r = core.add_rom(CLEAN, "emerald.gba")
        self.assertEqual(r["added"], [])
        self.assertIn("couldn't be saved in ROM\\Emerald", r["refused"][0]["why"])
        self.assertEqual(self.new_files("emerald"), [])

    def test_the_game_is_ready_after(self):
        emerald = os.path.join(self.folders["emerald"], "Emerald.gba")
        kept = None
        if os.path.exists(emerald):   # the sandbox may hold the real ROM
            kept = emerald + ".kept"
            os.rename(emerald, kept)
            self.before["emerald"].discard("Emerald.gba")
            self.addCleanup(os.rename, kept, emerald)
        core.add_rom(CLEAN, "x.gba")
        found = core.find_rom("emerald")
        self.assertTrue(found and found["ok"])
        self.assertEqual(found["name"], "x.gba")


class AddRomServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def call(self, body, origin=None, ctype="application/json"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        h = {"Host": f"127.0.0.1:{self.port}", "Content-Type": ctype,
             "Origin": origin or f"http://127.0.0.1:{self.port}"}
        c.request("POST", "/api/roms/add", body=json.dumps(body).encode(), headers=h)
        r = c.getresponse()
        out = r.status, json.loads(r.read() or b"null")
        c.close()
        return out

    def test_endpoint(self):
        file = "data:application/octet-stream;base64," + base64.b64encode(b"not a rom").decode()
        code, d = self.call({"file": file, "name": "x.gba"})
        self.assertEqual(code, 200)
        self.assertEqual(set(d), {"added", "already", "refused", "message"})
        self.assertIn("isn't a Pokemon ROM", d["refused"][0]["why"])
        code, d = self.call({"file": "%%%not base64", "name": "x.gba"})
        self.assertEqual(code, 400)
        code, _ = self.call({"file": file, "name": "x.gba"}, origin="http://evil.example")
        self.assertEqual(code, 403)
        code, _ = self.call({"file": file, "name": "x.gba"}, ctype="text/plain")
        self.assertEqual(code, 415)


class AddRomPage(unittest.TestCase):
    def test_page(self):
        with open(UI, encoding="utf-8") as f:
            html = f.read()
        for bit in ('id="romFile"', 'id="romAdd"', 'id="chkAdd"', 'id="romDrop"', '"/api/roms/add"', "data-romadd",
                    "Add a ROM…", 'window.addEventListener("drop"', "async function addRoms", "function romAddShow"):
            self.assertIn(bit, html)
        # the Play tab's line for a game with no ROM, the Getting started card and the Setup check all offer it
        self.assertGreaterEqual(html.count("data-romadd"), 4)
        # the Mods tab keeps its own drop zone
        self.assertIn('closest("#mDrop")', html)
        self.assertIn('curTab==="mods"', html)
        # a closed dialog never shows (the Run over card has class "card", whose display:flex beat the browser's own
        # display:none, so a first-time player saw an empty Run over card at the bottom of the Play tab)
        self.assertIn("dialog:not([open]){display:none!important}", html)

    def test_page_scripts_parse(self):
        """Every inline script in the page is valid JavaScript (a stray quote once stopped the whole page loading)."""
        import re
        import shutil
        import subprocess
        import tempfile
        node = shutil.which("node")
        if not node:
            self.skipTest("needs node")
        with open(UI, encoding="utf-8") as f:
            html = f.read()
        scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
        self.assertGreaterEqual(len(scripts), 2)
        for i, js in enumerate(scripts):
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as t:
                t.write(js)
            self.addCleanup(os.remove, t.name)
            r = subprocess.run([node, "--check", t.name], capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, f"script {i + 1}: {r.stderr[-600:]}")


if __name__ == "__main__":
    unittest.main()
