"""Restart now (2026-12-15): after an update (or going back), one click hands off to the version on disk, with the
new version still on trial (app/restart.py, app/bootguard.py). Also What's new in ... on the "Version X is out" note
(updater.release_notes). Everything runs in throwaway folders; GitHub is never called and no browser is opened."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

import sandbox

box = sandbox.get()
from app import bootguard, restart, updater  # noqa: E402

OLD, NEW = "2026.12.3.1", "2026.12.4.1"


def write(root, rel, data):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(data)
    return p


class Rules(unittest.TestCase):
    def test_only_between_runs(self):
        self.assertIn("Close the game first", restart.why_not(game_open=True, job_running=False))
        self.assertIn("still running", restart.why_not(game_open=False, job_running=True))
        self.assertIsNone(restart.why_not(game_open=False, job_running=False))

    def test_request_and_cancel(self):
        self.addCleanup(restart.cancel)
        self.assertFalse(restart.requested())
        restart.request()
        self.assertTrue(restart.requested())
        restart.cancel()
        self.assertFalse(restart.requested())

    def test_the_new_copy_keeps_its_arguments_and_is_marked_once(self):
        args = restart.child_args("/x/Launcher/ironmon_launcher.pyw", ["--separate", restart.RESTARTED], exe="py")
        self.assertEqual(args[0], "py")
        self.assertEqual(args[2:], ["--separate", restart.RESTARTED])
        self.assertTrue(restart.is_restart(args))
        self.assertFalse(restart.is_restart(["--separate"]))


class HandOff(unittest.TestCase):
    def test_the_port_is_freed_before_the_new_copy_starts(self):
        events = []

        class Httpd:
            def shutdown(self):
                events.append("shutdown")

            def server_close(self):
                events.append("close")

        def popen(args, **kw):
            events.append(("start", args[-1], kw.get("cwd")))
        self.assertTrue(restart.hand_off("/i/Launcher/ironmon_launcher.pyw", [], Httpd(), popen=popen))
        self.assertEqual(events[:2], ["shutdown", "close"])
        self.assertEqual(events[2][:2], ("start", restart.RESTARTED))
        self.assertEqual(os.path.normpath(events[2][2]), os.path.normpath(os.path.abspath("/i")))

    def test_a_start_windows_refuses_says_so(self):
        def popen(args, **kw):
            raise OSError("nope")
        self.assertFalse(restart.hand_off("/i/Launcher/ironmon_launcher.pyw", [], None, popen=popen))

    def test_the_new_copy_waits_for_the_port(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        self.assertFalse(restart.wait_port_free(port, timeout=0.3, step=0.05))   # still held: gives up in time
        threading.Timer(0.3, s.close).start()
        t0 = time.time()
        self.assertTrue(restart.wait_port_free(port, timeout=10, step=0.05))
        self.assertLess(time.time() - t0, 5)

    def test_restart_uses_the_standard_library_only(self):
        import re
        with open(restart.__file__, encoding="utf-8") as f:
            code = f.read()
        imports = set(re.findall(r"^\s*(?:import|from)\s+([\w.]+)", code, re.M))
        self.assertLessEqual(imports, {"os", "socket", "subprocess", "sys", "time"})


class Served(unittest.TestCase):
    """POST /api/update/restart, and /api/ping confirming only for a page of the build being served."""

    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def setUp(self):
        self.addCleanup(restart.cancel)

    def post(self, path):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as r:
            return json.load(r)

    def test_restart_is_refused_while_a_game_is_open(self):
        with mock.patch.object(box.core, "bizhawk_running", lambda: True):
            code, body = self.post("/api/update/restart")
        self.assertEqual(code, 409)
        self.assertIn("Close the game first", body["error"])
        self.assertFalse(restart.requested())

    def test_restart_is_refused_while_a_job_runs(self):
        with mock.patch.object(box.core, "bizhawk_running", lambda: False), \
                mock.patch.dict(box.server.job, {"running": True}):
            code, body = self.post("/api/update/restart")
        self.assertEqual(code, 409)
        self.assertFalse(restart.requested())

    def test_restart_between_runs_is_asked_for(self):
        with mock.patch.object(box.core, "bizhawk_running", lambda: False):
            code, body = self.post("/api/update/restart")
        self.assertEqual(code, 200)
        self.assertTrue(body["restarting"])
        self.assertTrue(restart.requested())

    def test_only_a_page_of_this_build_passes_the_trial(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        state, info = os.path.join(root, "update.json"), os.path.join(root, "BUILD_INFO.json")
        write(root, "BUILD_INFO.json", json.dumps({"version": NEW}))
        bootguard.write_state({"trial": {"version": NEW, "from": OLD, "backup": root, "starts": 0}}, state)
        self.addCleanup(bootguard._started.__setitem__, 0, None)
        with mock.patch.object(bootguard, "STATE", state), mock.patch.object(bootguard, "INFO", info):
            bootguard.begin(root=root)
            self.assertEqual(bootguard._started[0], NEW)
            self.get("/api/ping")                    # the old page after Restart now: no build
            self.get("/api/ping?build=0ld0ld0ld0")   # or the old build
            self.assertEqual(bootguard.read_state(state)["trial"]["version"], NEW, "an old page passed the trial")
            self.get(f"/api/ping?build={box.server.BUILD}")   # the new page loaded
        self.assertIsNone(bootguard.read_state(state)["trial"])


class RealHandOff(unittest.TestCase):
    """ironmon_launcher.pyw itself, in a folder with stand-in app modules: the old copy closes, frees the port and
    starts the new one, which waits for the port, binds it and is counted as the first start of the version on
    trial. Nothing opens a window or a browser (the stand-in Host only asks for the restart and returns)."""

    def test_old_copy_hands_off_and_the_trial_counts_the_new_start(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        src = os.path.join(box.root, "Launcher")
        os.makedirs(os.path.join(root, "Launcher", "app"))
        shutil.copy(os.path.join(src, "ironmon_launcher.pyw"), os.path.join(root, "Launcher"))
        for f in ("bootguard.py", "restart.py"):
            shutil.copy(os.path.join(src, "app", f), os.path.join(root, "Launcher", "app"))
        events = os.path.join(root, "events.jsonl")
        write(root, "BUILD_INFO.json", json.dumps({"version": OLD}))
        write(root, "Launcher/app/__init__.py", "")
        write(root, "Launcher/app/catalog.py", "")
        write(root, "Launcher/app/attempts.py", "def ingest():\n    return None\n")
        log = (f"import json, os, sys\n"
               f"def log(what, **k):\n"
               f"    with open({events!r}, 'a', encoding='utf-8') as f:\n"
               f"        f.write(json.dumps(dict(k, what=what, pid=os.getpid(), argv=sys.argv[1:])) + '\\n')\n")
        write(root, "Launcher/app/core.py", log + (
            "ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))\n"
            "DATA = os.path.join(ROOT, 'Launcher', 'data')\n"
            "def ensure_rom_folders():\n    pass\n"
            "def note_error(where):\n    log('error', where=where)\n"))
        write(root, "Launcher/app/backup.py", "from .core import log\ndef run():\n    log('backup')\n")
        write(root, "Launcher/app/server.py", (
            "import os, threading, time\n"
            "from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler\n"
            "from .core import log\n"
            "PORT = int(os.environ['IRONMON_PORT'])\n"
            "HTTPD = [None]\n"
            "last_ping = [time.time()]\n"
            "def serve():\n"
            "    httpd = ThreadingHTTPServer(('127.0.0.1', PORT), BaseHTTPRequestHandler)\n"
            "    HTTPD[0] = httpd\n"
            "    threading.Thread(target=httpd.serve_forever, daemon=True).start()\n"
            "    log('serve')\n"
            "    return httpd\n"))
        # the old copy: Update now puts NEW on trial, then the page asks for a restart and the window closes.
        # the new copy: reports what bootguard counted, then closes as a normal close would.
        write(root, "Launcher/app/host.py", (
            "import json, os\n"
            "from . import bootguard, restart\n"
            "from .core import log, ROOT\n"
            "class Host:\n"
            "    def __init__(self, title, open_page, tick=None):\n"
            "        pass\n"
            "    def run(self):\n"
            "        if restart.is_restart():\n"
            "            st = bootguard.read_state()\n"
            "            log('new', trial=st.get('trial'), started=bootguard._started[0])\n"
            "            return\n"
            "        with open(os.path.join(ROOT, 'BUILD_INFO.json'), 'w') as f:\n"
            f"            json.dump({{'version': {NEW!r}}}, f)\n"
            f"        bootguard.write_state({{'trial': {{'version': {NEW!r}, 'from': {OLD!r}, 'backup': ROOT,"
            f" 'starts': 0}}}})\n"
            "        log('old', trial=bootguard.read_state().get('trial'))\n"
            "        restart.request()\n"))
        port = sandbox.free_port()
        env = dict(os.environ, IRONMON_PORT=str(port))
        p = subprocess.run([sys.executable, os.path.join(root, "Launcher", "ironmon_launcher.pyw")],
                           capture_output=True, text=True, timeout=60, cwd=root, env=env, encoding="utf-8", errors="replace")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

        def read():
            try:
                with open(events, encoding="utf-8") as f:
                    return [json.loads(line) for line in f if line.strip()]
            except OSError:
                return []
        for _ in range(200):   # the new copy runs in its own process
            ev = read()
            if any(e["what"] == "new" for e in ev) and ev[-1]["what"] == "backup" and ev[-1]["pid"] != ev[0]["pid"]:
                break
            time.sleep(0.1)
        ev = read()
        old_pid = ev[0]["pid"]
        old = [e["what"] for e in ev if e["pid"] == old_pid]
        new = [e for e in ev if e["pid"] != old_pid]
        # each copy backs up at start and at exit (backup.run); the old one's exit backup comes before the hand-off
        self.assertEqual(old, ["backup", "serve", "old", "backup"], ev)
        self.assertEqual([e["what"] for e in new], ["backup", "serve", "new", "backup"], ev)
        self.assertEqual(new[0]["argv"], [restart.RESTARTED])
        self.assertEqual(new[2]["trial"]["starts"], 1, "the new copy wasn't counted as a start on trial")
        self.assertEqual(new[2]["started"], NEW)
        self.assertFalse(any(e["what"] == "error" for e in ev), ev)


class Notes(unittest.TestCase):
    BODY = ("Automatic release from main@abc1234\r\n\r\nChanges:\r\n"
            "- Restart now after an update; What's new in the update note (#30)\r\n"
            "- Safe updates: **download progress** (#29)\r\n\r\n"
            "`Ironmon-2026.12.4.1-full.zip`: everything included.\r\n- not a change\r\n")

    def test_the_change_list_is_read_from_the_release_notes(self):
        n = updater.release_notes(self.BODY)
        self.assertEqual(n["items"], ["Restart now after an update; What's new in the update note",
                                      "Safe updates: download progress"])
        self.assertEqual(n["more"], 0)

    def test_long_lists_are_cut_and_counted(self):
        n = updater.release_notes("Changes:\n" + "".join(f"- change {i}\n" for i in range(20)), limit=5)
        self.assertEqual(len(n["items"]), 5)
        self.assertEqual(n["more"], 15)

    def test_notes_without_a_change_list(self):
        self.assertIsNone(updater.release_notes("Just a release"))
        self.assertIsNone(updater.release_notes(None))

    def test_only_this_repos_release_page_is_kept(self):
        info = {"repo": "x/y"}
        self.assertEqual(updater.release_page(info, {"html_url": "https://github.com/x/y/releases/tag/v1"}),
                         "https://github.com/x/y/releases/tag/v1")
        self.assertIsNone(updater.release_page(info, {"html_url": "https://evil.example/x/y/releases/tag/v1"}))
        self.assertIsNone(updater.release_page(info, {"html_url": 'https://github.com/x/y/releases/"><b>'}))

    def test_check_keeps_the_notes_for_the_page(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        info, state = os.path.join(root, "BUILD_INFO.json"), os.path.join(root, "update.json")
        write(root, "BUILD_INFO.json", json.dumps({"version": OLD, "repo": "x/y"}))
        rel = {"tag_name": "v" + NEW, "body": self.BODY, "html_url": f"https://github.com/x/y/releases/tag/v{NEW}",
               "assets": [{"name": "release.json",
                           "browser_download_url": f"https://github.com/x/y/releases/download/v{NEW}/release.json"}]}
        manifest = {"version": NEW, "tag": "v" + NEW, "assets": {}}

        def http_get(url, **kw):
            return json.dumps(rel if "api.github.com" in url else manifest).encode()
        with mock.patch.object(updater, "INFO", info), mock.patch.object(updater, "STATE", state), \
                mock.patch.object(updater, "http_get", http_get):
            st = updater.check(force=True)
        self.assertTrue(st["available"])
        self.assertEqual(st["latest"]["notes"]["items"][1], "Safe updates: download progress")
        self.assertEqual(st["latest"]["page"], f"https://github.com/x/y/releases/tag/v{NEW}")


class Page(unittest.TestCase):
    def test_the_page_offers_restart_now_and_the_notes(self):
        with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
            ui = f.read()
        self.assertIn('api("/api/ping?build="+encodeURIComponent(PAGE_BUILD))', ui)   # confirms the trial
        self.assertIn('"/api/update/restart"', ui)
        self.assertGreaterEqual(ui.count('onclick="restartNow(this)"'), 2)   # after Update now and after going back
        self.assertIn("restartBtn()", ui)   # "An update is ready" note
        self.assertIn("updNotesHtml(UPD.latest", ui)


if __name__ == "__main__":
    unittest.main()
