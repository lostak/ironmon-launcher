"""The test run is the same on every PC, online or not, on any console (pc-setup#25).

On Dec 16 2026 the release builder's run of   python tests\\run_tests.py --fast   failed on a dropped connection in
one test and on a "·" in a text check, so no IronMON build went out. These tests keep both from coming back:

- nothing reaches the internet: a socket to anywhere but this PC is refused at once (hermetic.offline), the update
  check and the GitHub CLI are off on the test server, and the launcher handles the network going away like an
  unplugged cable (an error in its status, never a crash or a hang);
- a refused POST is answered after its body is read, so Windows never resets the connection before the answer
  arrives (the "dropped connection": ConnectionResetError / WinError 10053-10054 on the PC, not the network);
- every text file and every child process's output in the code and the tests is read and written as a named
  encoding (Windows' default is cp1252, where node's UTF-8 "·" reads back as "Â·");
- a run whose console is cp1252 (the builder's pipe) prints every "·", "→" and "✓" without stopping, and the tests
  with the most "·" in their checks pass with Python's default-encoding warning turned into an error.
"""
import ast
import http.client
import io
import json
import os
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

import hermetic
import sandbox

box = sandbox.get()
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = sandbox.REAL_ROOT
from app import updater  # noqa: E402


class Offline(unittest.TestCase):
    def test_the_internet_is_refused_at_once(self):
        for host in ("api.github.com", "93.184.215.14", "2606:2800:21f:cb07:6820:80da:af6b:8b2c"):
            with self.subTest(host):
                t = time.time()
                with self.assertRaises(hermetic.OfflineError) as e:
                    socket.create_connection((host, 443), timeout=5)
                self.assertLess(time.time() - t, 1, "refused at once, not after a wait")
                self.assertIn("tests run offline", str(e.exception))
        with self.assertRaises(hermetic.OfflineError):
            socket.getaddrinfo("github.com", 443)
        with socket.socket() as s, self.assertRaises(hermetic.OfflineError):
            s.connect(("8.8.8.8", 53))
        with socket.socket() as s, self.assertRaises(hermetic.OfflineError):
            s.connect_ex(("1.1.1.1", 443))

    def test_urllib_sees_an_unplugged_cable(self):
        # what the launcher's own code catches: an OSError inside urllib's URLError
        with self.assertRaises(urllib.error.URLError) as e:
            urllib.request.urlopen(urllib.request.Request("https://api.github.com/", headers={"User-Agent": "t"}),
                                   timeout=5)
        self.assertIsInstance(e.exception.reason, hermetic.OfflineError)

    def test_the_message_does_not_look_like_a_network_hiccup(self):
        # the builder retries a run whose output says "timed out", "connection reset" and the like; a test that goes
        # online is a bug to fix, so its message must not read as one of those
        import re
        transient = re.compile(r"(?i)HTTP (408|429|5\d\d)|timed? ?out|timeout|connection (reset|refused|closed)|"
                               r"unexpected EOF|TLS handshake|i/o timeout|no such host|Connection(Aborted|Reset)Error|"
                               r"WinError 1005[34]|Temporary failure in name resolution|getaddrinfo|ECONNRESET|"
                               r"ETIMEDOUT|EAI_AGAIN")
        msg = str(hermetic.OfflineError(hermetic.WHY.format("api.github.com:443")))
        self.assertIsNone(transient.search(msg), msg)
        self.assertIsNone(transient.search(type(hermetic.OfflineError()).__name__))

    def test_this_computer_still_works(self):
        for host in ("127.0.0.1", "localhost", "::1", "127.5.6.7", "::ffff:127.0.0.1", "", None, b"127.0.0.1"):
            self.assertTrue(hermetic.is_local(host), host)
        for host in ("10.0.0.1", "192.168.1.2", "github.com", "localhost.example.com", "::ffff:8.8.8.8"):
            self.assertFalse(hermetic.is_local(host), host)
        port = box.start_server()
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=10) as r:
            self.assertTrue(json.load(r)["ok"])
        with socket.socket() as srv:   # a listening socket of the test's own, on loopback
            srv.bind(("127.0.0.1", 0))
            srv.listen(1)
            socket.create_connection(srv.getsockname(), timeout=5).close()

    def test_on_and_off(self):
        self.addCleanup(hermetic.offline)
        hermetic.online()
        self.assertIs(socket.create_connection, hermetic._real.get("create_connection", socket.create_connection))
        hermetic.offline()
        hermetic.offline()   # twice is once
        with self.assertRaises(hermetic.OfflineError):
            socket.getaddrinfo("example.com", 80)

    def test_the_test_server_does_no_background_chores(self):
        self.assertEqual(os.environ.get("IRONMON_NO_UPDATE_CHECK"), "1")
        self.assertEqual(os.environ.get("IRONMON_NO_NIGHTLY"), "1")
        self.assertIsNone(updater.gh_path(), "the GitHub CLI must never run in tests")
        box.start_server()
        names = {t.name for t in threading.enumerate()}
        self.assertNotIn("update-check", names)
        self.assertNotIn("nightly-backup", names)

    def test_the_stats_module_runs_offline_too(self):
        src = open(os.path.join(HERE, "run_tests.py"), encoding="utf-8").read()
        self.assertIn('os.path.join(HERE, "hermetic.py"), "-m", "unittest", "discover"', src)
        out = subprocess.run([sys.executable, os.path.join(HERE, "hermetic.py"), "-m", "json.tool", "--help"],
                             capture_output=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        probe = ("import socket,sys\n"
                 "try:\n socket.create_connection(('example.com', 80), timeout=5)\nexcept OSError as e:\n"
                 " print(type(e).__name__, '·', e)\n")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "probe.py")
            with open(p, "w", encoding="utf-8") as f:
                f.write(probe)
            out = subprocess.run([sys.executable, os.path.join(HERE, "hermetic.py"), p], capture_output=True,
                                 encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(out.stdout.strip(), "OfflineError · " + hermetic.WHY.format("example.com:80"), out.stderr)


class NetworkFailure(unittest.TestCase):
    """The update check with the network gone: an error in the status, no crash, no wait, and GitHub never asked."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="ironmon-net-")
        self.addCleanup(__import__("shutil").rmtree, self.root, True)
        with open(os.path.join(self.root, "BUILD_INFO.json"), "w", encoding="utf-8") as f:
            json.dump({"version": "2026.12.3.1", "repo": "lostak/ironmon-launcher", "channel": "slim"}, f)
        for p in (mock.patch.object(updater, "INFO", os.path.join(self.root, "BUILD_INFO.json")),
                  mock.patch.object(updater, "STATE", os.path.join(self.root, "update.json")),
                  mock.patch.object(updater, "ROOT", self.root)):
            p.start()
            self.addCleanup(p.stop)

    def test_check_with_no_network(self):
        # the real http_get, behind the socket guard: exactly what a PC with the cable out sees
        t = time.time()
        st = updater.check(force=True)
        self.assertLess(time.time() - t, 5)
        self.assertFalse(st["available"])
        self.assertTrue(st["error"].startswith("Couldn't reach GitHub ("), st["error"])
        self.assertIn("tests run offline", st["error"])
        self.assertIn("GitHub CLI", st["error"])   # the gh fallback was tried and isn't there (never run in tests)
        self.assertTrue(st["checked"])

    def test_a_connection_dropped_mid_download(self):
        class Dropping(io.BytesIO):
            headers = {"Content-Length": "1000000"}

            def read(self, n=-1):
                if self.tell() >= 4096:
                    raise ConnectionResetError(10054, "An existing connection was forcibly closed by the remote host")
                return super().read(min(n, 4096) if n and n > 0 else 4096)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        seen = []
        dest = os.path.join(self.root, "slim.zip")
        with mock.patch("urllib.request.urlopen", lambda req, timeout=None: Dropping(b"x" * 1000000)):
            with self.assertRaises(updater.UpdateError) as e:
                updater.http_get("https://github.com/x", dest=dest, progress=lambda d, t: seen.append((d, t)))
        self.assertIn("Couldn't reach GitHub", str(e.exception))
        self.assertEqual(seen, [(4096, 1000000)])   # it got that far, then said so instead of crashing

    def test_a_dropped_connection_on_the_api(self):
        def drop(req, timeout=None):
            raise urllib.error.URLError(ConnectionAbortedError(10053, "An established connection was aborted"))
        with mock.patch("urllib.request.urlopen", drop):
            st = updater.check(force=True)
        self.assertIn("Couldn't reach GitHub", st["error"])
        self.assertFalse(st["available"])


class RefusedPostsAreAnswered(unittest.TestCase):
    """A refused POST with a body gets its answer, not a reset: the server reads the body first (Windows resets a
    connection closed over unread data, which a client sees as ConnectionResetError or WinError 10053/10054)."""

    BODY = b'{"x": "' + b"y" * (1000 * 1024) + b'"}'   # bigger than a socket buffer: unread, the client would stall

    def post(self, port, path, ctype="application/json", host=None, origin=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        c.putrequest("POST", path, skip_host=True, skip_accept_encoding=True)
        c.putheader("Host", host or f"127.0.0.1:{port}")
        c.putheader("Content-Type", ctype)
        c.putheader("Content-Length", str(len(self.BODY)))
        if origin:
            c.putheader("Origin", origin)
        c.endheaders(self.BODY)
        r = c.getresponse()
        out = r.status, r.read()
        c.close()
        return out

    def test_launcher_server(self):
        port = box.start_server()
        for kw, want in (({"host": "evil.example"}, 403), ({"ctype": "text/plain"}, 415),
                         ({"origin": "https://evil.example"}, 403)):
            with self.subTest(kw):
                for _ in range(5):   # a reset is a race: a few tries each
                    status, body = self.post(port, "/api/launch", **kw)
                    self.assertEqual((status, json.loads(body)), (want, {"error": "forbidden"}))

    def test_stats_overlay_server(self):
        sys.path.insert(0, os.path.join(box.root, "modules", "stats"))
        self.addCleanup(sys.path.remove, os.path.join(box.root, "modules", "stats"))
        import ironstats
        d = tempfile.mkdtemp(prefix="ironmon-ov-")
        self.addCleanup(__import__("shutil").rmtree, d, True)
        st = ironstats.Stats(os.path.join(d, "a.json"), os.path.join(d, "s.json"), os.path.join(d, "t.json"))
        srv = ironstats.OverlayServer(st, port=0)
        url = srv.start()
        self.addCleanup(srv.stop)
        port = int(url.rstrip("/").rsplit(":", 1)[1])
        self.BODY = b"{" + b" " * (60 * 1024) + b"}"   # under the overlay's 64 KB limit
        for path, ctype, want in (("/api/live", "text/plain", 415), ("/api/nope", "application/json", 404)):
            with self.subTest(path):
                for _ in range(5):
                    self.assertEqual(self.post(port, path, ctype)[0], want)


# ---------------------------------------------------------------- text: named encodings everywhere
SCAN = ("Launcher", "modules", "release", "tests", "qa")
SKIP_DIRS = {"_src", "__pycache__", "node_modules", ".git", "bundled", "_rejected", "cache"}


def default_encoding_calls(root=ROOT):
    """Every open() in text mode, Path.read_text/write_text, TextIOWrapper and subprocess call with text=True that
    leaves the encoding to the system (cp1252 on Windows), as "path:line: what"."""
    found = []
    for top in SCAN:
        for dp, dn, fn in os.walk(os.path.join(root, top)):
            dn[:] = [d for d in dn if d not in SKIP_DIRS]
            for f in fn:
                if f.endswith((".py", ".pyw")):
                    found += _scan_file(os.path.join(dp, f), root)
    return found


def _scan_file(path, root):
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), path)
    out = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        kws = {k.arg for k in n.keywords}
        if "encoding" in kws or None in kws:   # **kw: the caller passes it on
            continue
        name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
        base = getattr(n.func.value, "id", None) if isinstance(n.func, ast.Attribute) else None
        what = None
        if name == "open" and base not in ("os", "tarfile", "zipfile", "gzip", "wave", "webbrowser", "Image", "z", "zf"):
            pos = 1 if isinstance(n.func, ast.Name) or base in ("io", "codecs") else 0
            mode = n.args[pos] if len(n.args) > pos else next((k.value for k in n.keywords if k.arg == "mode"), None)
            if mode is None or (isinstance(mode, ast.Constant) and "b" not in str(mode.value)):
                what = "open() without an encoding"
            elif not isinstance(mode, ast.Constant):
                what = "open() with a worked-out mode and no encoding"
        elif name in ("read_text", "write_text") and isinstance(n.func, ast.Attribute):
            what = f"{name}() without an encoding"
        elif name == "TextIOWrapper":
            what = "TextIOWrapper without an encoding"
        elif name in ("run", "Popen", "check_output", "call", "check_call"):
            if any(k.arg in ("text", "universal_newlines") and not (isinstance(k.value, ast.Constant) and not k.value.value)
                   for k in n.keywords):
                what = f"subprocess {name}(text=True) without an encoding"
        if what:
            out.append(f"{os.path.relpath(path, root)}:{n.lineno}: {what}")
    return out


class NamedEncodings(unittest.TestCase):
    def test_no_text_is_left_to_the_system_encoding(self):
        found = default_encoding_calls()
        self.assertEqual(found, [], "name the encoding (utf-8 for our files and node; core.TOOL_TEXT for Windows "
                                    "tools' output):\n" + "\n".join(found))

    def test_the_scan_finds_each_kind(self):
        src = ("import subprocess, io, pathlib\n"
               "open('a')\nopen('a', 'w')\nopen('a', mode='r')\nopen('a', 'rb')\nopen('a', 'w', encoding='utf-8')\n"
               "subprocess.run(['x'], text=True)\nsubprocess.run(['x'], capture_output=True)\n"
               "subprocess.run(['x'], text=True, encoding='utf-8')\npathlib.Path('a').read_text()\n"
               "io.TextIOWrapper(b)\nopen('a', m)\nopen('a', **kw)\nos.open('a', 1)\n")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.py")
            with open(p, "w", encoding="utf-8") as f:
                f.write(src)
            lines = [int(x.split(":")[1]) for x in _scan_file(p, d)]
        self.assertEqual(lines, [2, 3, 4, 7, 10, 11, 12])

    def test_tool_output_is_read_without_ever_failing(self):
        self.assertEqual(box.core.TOOL_TEXT["errors"], "replace")
        b"\x81\x8d\x8f\x90\x9d".decode(box.core.TOOL_TEXT["encoding"], box.core.TOOL_TEXT["errors"])   # cp1252's holes

    def test_node_output_reads_back_the_same(self):
        import shutil
        if not shutil.which("node"):
            self.skipTest("needs node")
        out = subprocess.run(["node", "-e", "console.log('3 badges · Lv 25 → ✓ Pokémon')"], capture_output=True,
                             encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(out.stdout.strip(), "3 badges · Lv 25 → ✓ Pokémon")
        # what text=True alone gave on a cp1252 PC: the check broke on "·"
        self.assertEqual("3 badges · Lv".encode("utf-8").decode("cp1252"), "3 badges Â· Lv")


# the test modules re-run in a cp1252 child: every one with at least DOT_HEAVY "·" in it (CP1252_MODS_COVER_DOTS)
CP1252_MODS = ["test_vod_timestamps", "test_day_recap", "test_discord", "test_board", "test_stream_recap",
               "test_overlay_pb", "test_live_session", "test_helpers_accuracy", "test_period_recap", "test_quality_pass"]
DOT_HEAVY = 5


def dot_heavy_modules(folder=HERE, at_least=DOT_HEAVY):
    """The tests/test_*.py modules (by name) with at least `at_least` "·" in their text, sorted."""
    out = []
    for f in sorted(os.listdir(folder)):
        if f.startswith("test_") and f.endswith(".py"):
            with open(os.path.join(folder, f), encoding="utf-8") as fh:
                if fh.read().count("·") >= at_least:
                    out.append(f[:-3])
    return out


class Cp1252Console(unittest.TestCase):
    def test_safe_console_prints_what_cp1252_cannot_hold(self):
        plain = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="strict")
        with self.assertRaises(UnicodeEncodeError):   # what a plain print did
            print("→", file=plain)
            plain.flush()
        raw = io.BytesIO()
        out = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
        hermetic.safe_console(out)
        print("Mudkip · 3 badges → ✓ 🎮", file=out)
        out.flush()
        self.assertEqual(raw.getvalue().splitlines()[-1], b"Mudkip \xb7 3 badges \\u2192 \\u2713 \\U0001f3ae")

    def test_a_run_on_a_cp1252_console_with_strict_encodings(self):
        """The tests with the most "·" in their checks, in a child Python whose stdout is cp1252 (the builder's pipe)
        and which treats every open() or child-process read without an encoding as an error."""
        if sys.version_info < (3, 10):
            self.skipTest("needs Python 3.10's EncodingWarning")
        mods = CP1252_MODS + ["test_hermetic.Cp1252Console.test_safe_console_prints_what_cp1252_cannot_hold"]
        env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0", IRONMON_FAST="1")
        env.pop("IRONMON_KEEP_SANDBOX", None)
        p = subprocess.run([sys.executable, "-X", "warn_default_encoding", "-W", "error::EncodingWarning",
                            os.path.join(HERE, "hermetic.py"), "-m", "unittest", *mods], cwd=HERE, env=env,
                           capture_output=True, timeout=600)
        err = p.stderr.decode("cp1252", "replace")
        self.assertEqual(p.returncode, 0, err[-3000:])
        self.assertRegex(err, r"\nOK( \(skipped=\d+\))?\s*$")
        self.assertNotIn("EncodingWarning", err)

    def test_cp1252_mods_cover_every_dot_heavy_module(self):
        """A new test module full of "·" checks (like the overlay Session card's) joins the cp1252 child run."""
        missing = [m for m in dot_heavy_modules() if m not in CP1252_MODS and m != "test_hermetic"]
        self.assertEqual(missing, [], "add these to CP1252_MODS in tests/test_hermetic.py")
        self.assertEqual([m for m in CP1252_MODS if not os.path.isfile(os.path.join(HERE, m + ".py"))], [])

    def test_dot_heavy_counts_the_middle_dot_only(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("test_a.py", "x = '1 · 2 · 3 · 4 · 5 · 6'\n"), ("test_b.py", "x = '· · · ·'\n"),
                               ("test_c.py", "x = '&middot; . . . . . • • • • •'\n"),
                               ("helper_d.py", "x = '· · · · · ·'\n"), ("test_e.txt", "· · · · · ·")):
                with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                    f.write(text)
            self.assertEqual(dot_heavy_modules(d), ["test_a"])
            self.assertEqual(dot_heavy_modules(d, at_least=4), ["test_a", "test_b"])


if __name__ == "__main__":
    unittest.main()
