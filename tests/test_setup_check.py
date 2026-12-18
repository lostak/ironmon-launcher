"""Setup check (2026-12-14): every tool, every game's ROM and your data, any time, with a fix for each problem.

core.setup_report (GET /api/setup/check) lists BizHawk, the Tracker, the randomizer and Java on their own lines, a line
per game (a clean ROM, a ROM that isn't clean, or none yet), ROMs sitting in the wrong folder, the attempt log and the
backups. One-click fixes where they're safe: move a misplaced clean ROM into its game's folder (core.sort_roms, never
over a file, never deleting), open Setup.bat when the copy has one (core.run_setup), open a folder, get Java.
No real ROMs here: romtools' identify is replaced by a table of made-up files.
"""
import http.client
import json
import os
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
core = box.core
rt = box.romtools
UI = os.path.join(os.path.dirname(core.__file__), "..", "ui", "index.html")


class FakeRoms:
    """Files named here identify as {game, status}; anything else as an unknown file."""

    def __init__(self, table):
        self.table = table
        self.real = rt.roms.identify

    def __call__(self, path):
        name = os.path.basename(path)
        if name in self.table:
            game, status = self.table[name]
            return {"path": path, "status": status, "ok": status == "clean", "game": game, "version": 0,
                    "label": "1.0", "name": f"Pokemon {game.title()} (USA)", "problems":
                    [] if status == "clean" else ["It has been changed (a hack or a patch)."]}
        return {"path": path, "status": "unknown", "ok": False, "game": None, "problems": ["Not a known ROM."]}


class SetupCheck(unittest.TestCase):
    def setUp(self):
        box.reset_log()
        self.made = []
        fake = FakeRoms({"emerald.gba": ("emerald", "clean"), "fr.gba": ("firered", "clean"),
                         "hack.gba": ("emerald", "patched"), "red.gb": ("red", "clean")})
        for target in (mock.patch.object(rt.roms, "identify", fake), mock.patch.object(rt, "identify", fake)):
            target.start()
            self.addCleanup(target.stop)
        self.addCleanup(self.cleanup)
        self.emerald = os.path.join(core.ROMS, "Emerald", "Emerald.gba")   # the real ROM the sandbox may copy
        if os.path.exists(self.emerald):
            os.rename(self.emerald, self.emerald + ".kept")
            self.addCleanup(os.rename, self.emerald + ".kept", self.emerald)

    def put(self, *parts):
        path = os.path.join(core.ROMS, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"\0" * 64)
        self.made.append(path)
        return path

    def tools(self, *which):
        for w in which:
            path = {"bizhawk": core.EMUHAWK, "tracker": core.TRACKER_LUA, "jar": core.JAR}[w]
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "wb").close()
            self.made.append(path)

    def cleanup(self):
        for path in self.made:
            if os.path.exists(path):
                os.remove(path)
        for g in box.catalog.GAMES:   # files moved by sort_roms
            folder = core.game_folder(g["id"])
            for n in ("emerald.gba", "fr.gba", "hack.gba", "red.gb"):
                if os.path.exists(os.path.join(folder, n)):
                    os.remove(os.path.join(folder, n))

    def items(self, rep=None):
        rep = rep or core.setup_report()
        return {i["id"]: i for g in rep["groups"] for i in g["items"]}

    # ------------------------------------------------------------ the report
    def test_every_tool_game_and_data_item(self):
        rep = core.setup_report()
        self.assertEqual([g["id"] for g in rep["groups"]], ["tools", "roms", "data"])
        it = self.items(rep)
        for k in ("bizhawk", "tracker", "randomizer", "java", "log", "backup"):
            self.assertIn(k, it)
        self.assertEqual([i for i in it if i.startswith("rom:")], ["rom:" + g["id"] for g in box.catalog.GAMES])
        for i in it.values():
            self.assertIn(i["state"], ("ok", "missing", "warn", "none"), i)
            self.assertIsInstance(i["detail"], str)
            if i["state"] in ("missing", "warn"):
                self.assertTrue(i["fix"], f"{i['id']} is {i['state']} with nothing to do about it")
        self.assertEqual(rep["romsFolder"], core.ROMS)
        self.assertFalse(rep["ready"])
        self.assertEqual(it["rom:emerald"]["state"], "none")
        self.assertEqual(it["rom:emerald"]["action"], {"kind": "open", "path": core.game_folder("emerald")})

    def test_java_and_randomizer_are_separate_lines(self):
        with mock.patch.object(core, "java_path", lambda: None):
            it = self.items()
        self.assertEqual(it["java"]["state"], "missing")
        self.assertIn("Java 17", it["java"]["fix"])
        self.assertEqual(it["java"]["action"]["kind"], "url")           # no Setup.bat in this copy: the Java page
        self.assertTrue(it["java"]["action"]["url"].startswith("https://adoptium.net/"))
        self.assertEqual(it["randomizer"]["state"], "missing")
        self.assertNotIn("Java", it["randomizer"]["detail"])
        with mock.patch.object(core, "java_path", lambda: "C:\\Java\\bin\\java.exe"):
            self.assertEqual(self.items()["java"]["state"], "ok")

    def test_summary_names_what_is_missing(self):
        with mock.patch.object(core, "java_path", lambda: "java"):
            self.assertEqual(core.setup_report()["summary"],
                             "BizHawk and the Ironmon Tracker are missing, so no game can start yet.")
            self.tools("bizhawk")
            self.assertEqual(core.setup_report()["summary"], "The Ironmon Tracker is missing, so no game can start yet.")
            self.tools("tracker")
            self.assertEqual(core.setup_report()["summary"],
                             "Add a ROM of your own to play. Also, the randomizer is missing.")
            self.put("Emerald", "emerald.gba")
            rep = core.setup_report()
            self.assertEqual(rep["summary"], "Only Original runs can start (Emerald): the randomizer is missing.")
            self.assertFalse(rep["ready"])
            self.tools("jar")
            rep = core.setup_report()
            self.assertEqual(rep["summary"], "Ready to play Emerald.")
            self.assertTrue(rep["ready"])
            self.assertEqual(rep["canPlay"], ["Emerald"])
            self.put("FireRed", "fr.gba")
            self.assertEqual(core.setup_report()["summary"], "Ready to play Emerald and FireRed.")

    def test_rom_states(self):
        self.put("Emerald", "hack.gba")
        it = self.items()
        self.assertEqual(it["rom:emerald"]["state"], "warn")
        self.assertIn("hack.gba", it["rom:emerald"]["detail"])
        self.assertIn("unmodified English Emerald ROM", it["rom:emerald"]["fix"])
        self.put("Emerald", "emerald.gba")
        it = self.items()
        self.assertEqual(it["rom:emerald"]["state"], "ok")
        self.assertIn("emerald.gba", it["rom:emerald"]["detail"])

    def test_tools_offer_setup_only_when_the_copy_has_it(self):
        it = self.items()
        self.assertNotIn("action", {k: v for k, v in it["bizhawk"].items() if v})
        self.assertIn("build.py", it["bizhawk"]["fix"])
        open(core.SETUP_BAT, "w", encoding="utf-8").close()
        self.made.append(core.SETUP_BAT)
        with mock.patch.object(core, "java_path", lambda: None):
            it = self.items()
        for k in ("bizhawk", "tracker", "randomizer", "java"):
            self.assertEqual(it[k]["action"], {"kind": "setup"}, k)
        self.assertIn("Setup.bat", it["bizhawk"]["fix"])

    # ------------------------------------------------------------ ROMs in the wrong folder
    def test_misplaced_roms_are_found(self):
        self.put("FireRed", "emerald.gba")        # an Emerald in the FireRed folder
        self.put("red.gb")                         # straight in ROM\
        self.put("FireRed", "hack.gba")            # a patched Emerald: found, but never moved
        self.put("Hacks", "Unbound", "fr.gba")     # ROM\Hacks is the hacks' business: left alone
        found = {os.path.basename(m["path"]): m for m in core.misplaced_roms()}
        self.assertEqual(set(found), {"emerald.gba", "red.gb", "hack.gba"})
        self.assertEqual(found["emerald.gba"]["to"], core.game_folder("emerald"))
        self.assertEqual(found["red.gb"]["to"], core.game_folder("red"))
        it = self.items()
        self.assertEqual(it["misplaced:emerald.gba"]["action"], {"kind": "sortroms"})
        self.assertIn("ROM\\FireRed", it["misplaced:emerald.gba"]["detail"])
        self.assertEqual(it["misplaced:red.gb"]["detail"], "red.gb is in ROM; the launcher only looks in ROM\\Red.")
        self.assertEqual(it["misplaced:hack.gba"]["action"]["kind"], "open")
        self.assertEqual(it["rom:emerald"]["state"], "none")       # not found where the launcher looks
        self.tools("bizhawk", "tracker")
        self.assertEqual(core.setup_report()["summary"].split(" Also")[0], "A ROM is in the wrong folder: Move it below.")

    def test_sort_roms_moves_clean_roms_only_and_never_overwrites(self):
        src = self.put("FireRed", "emerald.gba")
        self.put("red.gb")
        self.put("FireRed", "hack.gba")
        self.put("Red", "x.txt")
        clash = self.put("LeafGreen", "fr.gba")    # a FireRed in LeafGreen, and FireRed already has a fr.gba
        self.put("FireRed", "fr.gba")
        res = core.sort_roms()
        self.assertEqual(sorted((m["file"], m["game"]) for m in res["moved"]), [("emerald.gba", "Emerald"),
                                                                                ("red.gb", "Red")])
        self.assertFalse(os.path.exists(src))
        self.assertTrue(os.path.exists(os.path.join(core.game_folder("emerald"), "emerald.gba")))
        self.assertTrue(os.path.exists(os.path.join(core.game_folder("red"), "red.gb")))
        why = {s["file"]: s["why"] for s in res["skipped"]}
        self.assertIn("isn't a clean Emerald ROM", why["hack.gba"])
        self.assertIn("already has a file called fr.gba", why["fr.gba"])
        self.assertTrue(os.path.exists(clash))
        self.assertTrue(os.path.exists(os.path.join(core.game_folder("firered"), "hack.gba")))
        it = self.items()
        self.assertEqual(it["rom:emerald"]["state"], "ok")
        self.assertEqual(it["rom:red"]["state"], "ok")
        self.assertEqual(core.sort_roms()["moved"], [])           # nothing left to move

    # ------------------------------------------------------------ the text to copy
    def test_text_report_hides_the_home_folder(self):
        home = os.path.dirname(core.ROOT)
        with mock.patch.object(core.os.path, "expanduser", lambda p: home if p == "~" else p):
            self.tools("bizhawk")
            text = core.setup_report()["text"]
        self.assertIn("[ok] BizHawk (the emulator): %USERPROFILE%", text)
        self.assertNotIn(home + os.sep, text)
        self.assertIn("[MISSING] Ironmon Tracker", text)
        self.assertIn("Your ROMs", text)
        self.assertEqual(core._short("/elsewhere/x"), "/elsewhere/x")


class SetupCheckServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def setUp(self):
        self.opened = []
        p = mock.patch.object(box.server.os, "startfile", lambda p, *a: self.opened.append(p), create=True)
        p.start()
        self.addCleanup(p.stop)

    def call(self, method, path, body=None, origin=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        h = {"Host": f"127.0.0.1:{self.port}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h.update({"Content-Type": "application/json", "Origin": origin or f"http://127.0.0.1:{self.port}"})
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        out = r.status, json.loads(r.read() or b"null")
        c.close()
        return out

    def test_check_endpoint(self):
        code, d = self.call("GET", "/api/setup/check")
        self.assertEqual(code, 200)
        self.assertEqual([g["id"] for g in d["groups"]], ["tools", "roms", "data"])
        self.assertIn("summary", d)
        self.assertIn("text", d)

    def test_run_setup_opens_setup_bat_only_when_there(self):
        code, d = self.call("POST", "/api/setup/run", {})
        self.assertEqual(code, 404)
        self.assertEqual(self.opened, [])
        open(core.SETUP_BAT, "w", encoding="utf-8").close()
        self.addCleanup(os.remove, core.SETUP_BAT)
        code, d = self.call("POST", "/api/setup/run", {})
        self.assertEqual((code, d), (200, {"ok": True}))
        self.assertEqual(self.opened, [core.SETUP_BAT])
        code, _ = self.call("POST", "/api/setup/run", {}, origin="http://evil.example")
        self.assertEqual(code, 403)
        self.assertEqual(len(self.opened), 1)

    def test_sort_roms_endpoint(self):
        code, d = self.call("POST", "/api/setup/sort-roms", {})
        self.assertEqual(code, 200)
        self.assertEqual(set(d), {"moved", "skipped"})
        code, _ = self.call("POST", "/api/setup/sort-roms", {}, origin="http://evil.example")
        self.assertEqual(code, 403)


class SetupCheckPage(unittest.TestCase):
    def test_page(self):
        with open(UI, encoding="utf-8") as f:
            html = f.read()
        for bit in ('id="chkDlg"', 'id="chkBtn"', 'id="chkCopy"', 'id="chkAgain"', '"/api/setup/check"',
                    '"/api/setup/sort-roms"', '"/api/setup/run"', 'data-chk="open"', "Run the Setup check",
                    "maskText(i.detail)", 'aria-labelledby="chkTitle"'):
            self.assertIn(bit, html)
        # Run Setup asks first (click again), like every other step that starts something
        self.assertIn('if(!armed("Run Setup?', html)
        # the Getting started card keeps a way in after it's hidden
        self.assertIn("Check everything", html)


if __name__ == "__main__":
    unittest.main()
