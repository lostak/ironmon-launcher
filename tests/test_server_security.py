"""The launcher's local web server: who may call it and what /api/open may open (REVIEW #1, #2, #5).

Runs the real server (sandbox copy) on a free port. os.startfile and core.launch are replaced by
recorders, so nothing is opened or launched.
"""
import http.client
import json
import os
import shutil
import time
import unittest
from unittest import mock

import sandbox


class ServerSecurity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = sandbox.get()
        cls.port = cls.box.start_server()
        cls.origin = f"http://127.0.0.1:{cls.port}"

    def setUp(self):
        self.launched = []
        self.opened = []
        core, server = self.box.core, self.box.server

        def fake_launch(game, rs, new_seed=False, progress=lambda m: None):
            self.launched.append((game, rs, new_seed))
            return {"ok": True}
        p1 = mock.patch.object(core, "launch", fake_launch)
        p2 = mock.patch.object(server.os, "startfile", lambda p, *a: self.opened.append(p), create=True)
        self.popen = []   # "show in Explorer" calls; never really started
        p3 = mock.patch("subprocess.Popen", lambda args, *a, **k: self.popen.append(args))
        for p in (p1, p2, p3):
            p.start()
            self.addCleanup(p.stop)
        self.box.reset_log()

    # ------------------------------------------------------------ helpers
    def request(self, method, path, body=None, ctype="application/json", origin="same", host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {}
        if body is not None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            headers["Content-Type"] = ctype
            headers["Content-Length"] = str(len(data))
        else:
            data = None
        if origin == "same":
            headers["Origin"] = self.origin
        elif origin:
            headers["Origin"] = origin
        c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        c.putheader("Host", host or f"127.0.0.1:{self.port}")
        for k, v in headers.items():
            c.putheader(k, v)
        c.endheaders(data)
        r = c.getresponse()
        out = r.status, r.read()
        c.close()
        return out

    def wait_job(self):
        for _ in range(100):
            if not self.box.server.job["running"]:
                return
            time.sleep(0.05)

    def make_record(self):
        a = self.box.attempts
        rec = a.add_manual({"game": "emerald", "ruleset": "kaizo", "notes": "keep me"})
        return rec["id"]

    # ------------------------------------------------------------ the UI's own requests keep working
    def test_ui_launch_request_works(self):
        status, _ = self.request("POST", "/api/launch", {"game": "emerald", "ruleset": "kaizo"})
        self.wait_job()
        self.assertEqual(status, 200)
        self.assertEqual(self.launched, [("emerald", "kaizo", False)])

    def test_ui_request_without_origin_works(self):
        # Edge's --app window sends no Origin on same-origin GETs; local tools send none at all.
        status, body = self.request("GET", "/api/ping", origin=None)
        self.assertEqual((status, json.loads(body)["ok"]), (200, True))

    def test_open_folder_inside_root(self):
        folder = os.path.join(self.box.root, "ROM", "Emerald")
        status, _ = self.request("POST", "/api/open", {"path": folder})
        self.assertEqual(status, 200)
        # realpath: Windows may hand back the short 8.3 form of TEMP (C:\Users\BRADLE~1) on one side only
        same = lambda p: os.path.normcase(os.path.realpath(p))
        self.assertEqual([same(p) for p in self.opened], [same(folder)])

    # ------------------------------------------------------------ cross-site requests (REVIEW #1)
    def test_text_plain_post_is_refused(self):
        status, _ = self.request("POST", "/api/launch", json.dumps({"game": "emerald", "ruleset": "kaizo"}).encode(),
                                 ctype="text/plain", origin="https://evil.example")
        self.wait_job()
        self.assertEqual(self.launched, [], "a cross-site text/plain POST started a launch")
        self.assertIn(status, (403, 415))

    def test_cross_site_delete_is_refused(self):
        rec_id = self.make_record()
        self.request("POST", f"/api/attempt/{rec_id}", b'{"delete": true}',
                     ctype="application/x-www-form-urlencoded", origin="https://evil.example")
        self.assertIn(rec_id, self.box.attempts.load()["attempts"], "the attempt was deleted by a cross-site request")

    def test_foreign_origin_is_refused(self):
        status, _ = self.request("POST", "/api/launch", {"game": "emerald", "ruleset": "kaizo"}, origin="https://evil.example")
        self.wait_job()
        self.assertEqual(self.launched, [])
        self.assertEqual(status, 403)

    def test_foreign_host_is_refused(self):
        status, _ = self.request("GET", "/api/log", origin=None, host="evil.example")
        self.assertEqual(status, 403)

    # ------------------------------------------------------------ /api/open (REVIEW #1, #2)
    def test_open_outside_root_is_refused(self):
        status, _ = self.request("POST", "/api/open", {"path": os.environ.get("SystemRoot", r"C:\Windows")})
        self.assertEqual(status, 400)
        self.assertEqual(self.opened, [])

    def test_open_sibling_folder_is_refused(self):
        sibling = self.box.root + "X"
        os.makedirs(sibling, exist_ok=True)
        self.addCleanup(shutil.rmtree, sibling, True)
        target = os.path.join(sibling, "evil.bat")
        with open(target, "w", encoding="utf-8") as f:
            f.write("@echo off\n")
        status, _ = self.request("POST", "/api/open", {"path": target})
        self.assertEqual(self.opened, [], "a file outside the Ironmon folder was opened")
        self.assertEqual(status, 400)

    def test_open_never_runs_files(self):
        target = os.path.join(self.box.root, "Launcher", "ironmon_launcher.pyw")
        self.request("POST", "/api/open", {"path": target})
        self.assertEqual(self.opened, [], "/api/open ran a file with os.startfile")
        for args in self.popen:   # showing it selected in Explorer is fine
            self.assertEqual([str(a).lower() for a in args[:2]], ["explorer", "/select,"], args)

    # ------------------------------------------------------------ static file routes
    def test_runs_route_has_no_path_traversal(self):
        for path in ("/runs/..%5C..%5Capp%5Ccore.py", "/runs/../app/core.py", "/runs/%2e%2e%2f%2e%2e%2fapp%2fcore.py"):
            status, body = self.request("GET", path, origin=None)
            self.assertNotIn(b"def roll", body, path)

    def test_assets_route_has_no_path_traversal(self):
        for path in ("/assets/..%5Capp%5Ccore.py", "/assets/%2e%2e%2fapp%2fcore.py"):
            status, body = self.request("GET", path, origin=None)
            self.assertNotIn(b"def roll", body, path)

    # ------------------------------------------------------------ robustness (REVIEW #5)
    def test_log_survives_unknown_record(self):
        a = self.box.attempts
        self.make_record()
        db = a.load()
        bad = dict(next(iter(db["attempts"].values())), id="pokemonx-kaizo#1", profile="pokemonx-kaizo", game="pokemonx")
        db["attempts"][bad["id"]] = bad
        a.save(db)
        status, body = self.request("GET", "/api/log", origin=None)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(json.loads(body)["rows"]), 1)


    # ------------------------------------------------------------ bad game / ruleset (QA round 16, A1 + A2)
    def test_launch_checks_game_and_ruleset_first(self):
        for body, word in (({"game": "zzz", "ruleset": "kaizo"}, "no game called 'zzz'"),
                           ({"game": "emerald", "ruleset": "zzz"}, "no ruleset called 'zzz'"),
                           ({"ruleset": "kaizo"}, "no game"),
                           ({"game": "emerald"}, "no ruleset")):
            status, out = self.request("POST", "/api/launch", body)
            self.assertEqual(status, 400, body)
            self.assertIn(word, json.loads(out)["error"], body)
        self.wait_job()
        self.assertEqual(self.launched, [])   # nothing was started

    def test_clear_messages_for_runs_and_attempts(self):
        status, out = self.request("POST", "/api/runs/new", {"game": "emerald"})
        self.assertEqual(status, 400)
        self.assertIn("no ruleset", json.loads(out)["error"])
        status, out = self.request("POST", "/api/attempt", {})
        self.assertEqual(status, 400)
        self.assertNotIn("None", json.loads(out)["error"])
        self.assertIn("Pick a game", json.loads(out)["error"])


    def test_csv_export_takes_the_log_filters(self):
        self.box.attempts.add_manual({"game": "emerald", "ruleset": "kaizo"})
        self.box.attempts.add_manual({"game": "firered", "ruleset": "standard"})
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", "/api/export.csv?profile=emerald-kaizo")
        r = c.getresponse()
        body = r.read().decode("utf-8-sig")
        c.close()
        self.assertEqual(r.status, 200)
        self.assertIn('filename="ironmon-attempts-emerald-kaizo.csv"', r.getheader("Content-Disposition"))
        self.assertEqual(len(body.strip().splitlines()), 2)   # header + the one Emerald Kaizo attempt
        status, out = self.request("GET", "/api/export.csv?gen=x")
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(out))

    def test_log_search_and_result_filters(self):
        self.box.attempts.add_manual({"game": "emerald", "ruleset": "kaizo", "status": "Won", "starter": "Mudkip"})
        self.box.attempts.add_manual({"game": "emerald", "ruleset": "kaizo", "status": "Died", "starter": "Treecko"})
        status, out = self.request("GET", "/api/log?status=Died&q=treecko")
        self.assertEqual(status, 200)
        d = json.loads(out)
        self.assertEqual(([r["starter"] for r in d["rows"]], d["total"]), (["Treecko"], 2))
        for bad in ("/api/log?status=Fainted", "/api/export.csv?status=nope", "/api/log?q=" + "x" * 101):
            status, out = self.request("GET", bad)
            self.assertEqual(status, 400, bad)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", "/api/export.csv?q=mudkip&status=Won")
        r = c.getresponse()
        body = r.read().decode("utf-8-sig")
        c.close()
        self.assertEqual(len(body.strip().splitlines()), 2)   # header + the Mudkip win
        self.assertIn('filename="ironmon-attempts-won-mudkip.csv"', r.getheader("Content-Disposition"))


if __name__ == "__main__":
    unittest.main()
