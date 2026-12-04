"""Run from modules/packaging:  python -m unittest discover -s tests -v

Builds the distributable into a temp folder, runs its first-run setup offline (from cache/, still hash-checked),
starts its launcher with HOME/USERPROFILE/OneDrive pointed at the temp folder, runs the modules' own tests inside
it, and checks at the end that the live install wasn't touched. Needs cache/ (run pin.py once).
"""
import hashlib, io, json, os, shutil, socket, subprocess, sys, tempfile, time, unittest, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
LIVE = os.path.dirname(os.path.dirname(PKG))
CACHE = os.path.join(PKG, "cache")
sys.path.insert(0, PKG)
sys.path.insert(0, os.path.join(PKG, "payload", "setup"))

import build  # noqa: E402
import first_run  # noqa: E402

TMP = None
DIST = None
SNAP = None
SETUP = {}
BUILT = set()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def sandbox_env(port=None):
    """Environment for child processes: home folders and OneDrive in the temp folder, so the launcher's
    backup (OneDrive\\Desktop\\Ironmon\\Attempt log backup) and anything under ~ land there."""
    home = os.path.join(TMP, "home")
    os.makedirs(home, exist_ok=True)
    env = dict(os.environ, USERPROFILE=home, HOME=home, OneDrive=os.path.join(home, "OneDrive"),
               APPDATA=os.path.join(home, "AppData", "Roaming"), LOCALAPPDATA=os.path.join(home, "AppData", "Local"),
               PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    if port:
        env["IRONMON_PORT"] = str(port)
    return env


def file_hash(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def live_snapshot():
    """Size and mtime of everything a test run could plausibly touch in the live install and the user's profile."""
    paths = [os.path.join(LIVE, p) for p in ("Launcher/data/attempts.json", "Launcher/data/state.json",
                                             "Launcher/data/settings", "Launcher/data/seeds", "Launcher/data/events",
                                             "BizHawk/config.ini", "Ironmon-Tracker/Settings.ini", "ROM")]
    onedrive = os.environ.get("OneDrive") or os.path.join(os.path.expanduser("~"), "OneDrive")
    paths.append(os.path.join(onedrive, "Desktop", "Ironmon", "Attempt log backup"))
    # (other work may add folders to the install meanwhile, so only things setup/build could create are checked)
    snap = {"live Java folder": os.path.exists(os.path.join(LIVE, "Java")), "packaging": sorted(os.listdir(PKG)),
            "live ROM files": sorted(os.listdir(os.path.join(LIVE, "ROM"))) if os.path.isdir(os.path.join(LIVE, "ROM")) else None}
    for p in paths:
        if os.path.isdir(p):
            for dp, _, fs in os.walk(p):
                for f in fs:
                    snap[os.path.join(dp, f)] = file_hash(os.path.join(dp, f))
        elif os.path.exists(p):
            snap[p] = file_hash(p)
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            snap["user PATH"] = winreg.QueryValueEx(k, "Path")[0]
    except OSError:
        pass
    return snap


def setUpModule():
    global TMP, DIST, SNAP
    if not os.path.isdir(CACHE):
        raise unittest.SkipTest("cache/ missing: run pin.py first")
    SNAP = live_snapshot()
    TMP = tempfile.mkdtemp(prefix="ironmon-pkg-test-")
    DIST = os.path.join(TMP, "Ironmon")
    build.build(DIST, make_zip=True, quiet=True)
    for dp, _, fs in os.walk(DIST):                  # what the build itself produced, before setup adds the tools
        BUILT.update(os.path.relpath(os.path.join(dp, f), DIST).replace("\\", "/") for f in fs)
    # first-run setup from the cached official archives (hash-checked like downloads). --repair also installs the
    # portable Java when this PC already has one, to test that path; --no-path keeps the user PATH as it is.
    r = subprocess.run([sys.executable, "-I", os.path.join(DIST, "setup", "first_run.py"), "--root", DIST, "--from", CACHE,
                        "--yes", "--no-path", "--skip-vcredist", "--repair"],
                       capture_output=True, text=True, env=sandbox_env(), timeout=900)
    SETUP.update(rc=r.returncode, log=r.stdout + r.stderr)


def tearDownModule():
    if TMP:
        for _ in range(5):          # BizHawk's files can stay locked for a moment on Windows
            shutil.rmtree(TMP, ignore_errors=True)
            if not os.path.exists(TMP):
                break
            time.sleep(1)


class TestChecks(unittest.TestCase):
    def test_rom_header(self):
        gb = bytearray(0x150); gb[0x104:0x108] = b"\xce\xed\x66\x66"
        gba = bytearray(0xC0); gba[0x04:0x08] = b"\x24\xff\xae\x51"
        self.assertEqual(build.rom_header(bytes(gb)), "Game Boy")
        self.assertEqual(build.rom_header(bytes(gba)), "GBA")
        self.assertIsNone(build.rom_header(b"\x00" * 0x200))
        self.assertIsNone(build.rom_header(b"PK\x03\x04"))

    def test_excluded(self):
        for rel in ["ROM/Emerald/emerald.gba", "ROM/README.txt", "BizHawk/config.ini", "Launcher/data/attempts.json",
                    "Launcher/data/ui_theme.json", "modules/gen12/x.sav", "Launcher/foo.bps", "Ironmon-Tracker/Settings.ini",
                    "modules/stats/state.json", "Launcher/launcher.log", "Settings/RSE Kaizo.rnqs", "Java/bin/java.exe"]:
            self.assertTrue(build.excluded(rel), rel)
        for rel in ["Launcher/app/core.py", "modules/gen12/settings/Gen2 Kaizo.rnqs", "modules/stats/docs/overlay-card.png"]:
            self.assertIsNone(build.excluded(rel), rel)

    def test_scrub(self):
        root, home = r"C:\Users\someone\Ironmon", r"C:\Users\someone"
        t = r'ROOT = r"C:\users\SOMEONE\Ironmon\BizHawk"; p = "C:/Users/someone/Ironmon/x"; h = "C:\\Users\\someone\\Desktop"'
        out = build.scrub_text(t, home=home, root=root)
        self.assertNotIn("someone", out.lower())
        self.assertIn(r"<install folder>\BizHawk", out)
        self.assertIn("<install folder>/x", out)
        self.assertIn(r"%USERPROFILE%\\Desktop", out)

    def test_scan_catches_planted_files(self):
        d = os.path.join(TMP, "planted")
        build.build(d, quiet=True)
        try:
            self.assertEqual(build.scan(d, build.personal_terms()), [])
            gba = bytearray(0x200); gba[0x04:0x08] = b"\x24\xff\xae\x51"
            open(os.path.join(d, "ROM", "innocent.bin"), "wb").write(gba)                     # ROM by header, odd name
            open(os.path.join(d, "Launcher", "notes.txt"), "w").write("made by " + os.path.expanduser("~"))
            open(os.path.join(d, "modules", "gen12", "x.sav"), "wb").write(b"\0" * 10)
            os.makedirs(os.path.join(d, "Launcher", "data"))
            open(os.path.join(d, "Launcher", "data", "attempts.json"), "w").write("{}")
            probs = "\n".join(build.scan(d, build.personal_terms(["Secret Name"])))
            for needle in ["innocent.bin: looks like a GBA ROM", "notes.txt: contains a personal string", "x.sav",
                           "Launcher/data/attempts.json"]:
                self.assertIn(needle, probs)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_refuses_foreign_or_live_out(self):
        foreign = os.path.join(TMP, "foreign")
        os.makedirs(foreign)
        open(os.path.join(foreign, "keep.txt"), "w").write("mine")
        with self.assertRaises(build.BuildError):
            build.build(foreign, quiet=True)
        self.assertTrue(os.path.exists(os.path.join(foreign, "keep.txt")))
        for bad in (LIVE, os.path.join(LIVE, "Launcher", "out"), os.path.join(LIVE, "modules", "x")):
            with self.assertRaises(build.BuildError):
                build.prepare_out(bad)

    def test_zip_slip_refused(self):
        z = os.path.join(TMP, "evil.zip")
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("top/ok.txt", "ok")
            zf.writestr("top/../../escape.txt", "bad")
        with self.assertRaises(first_run.SetupError):
            first_run.safe_extract(z, os.path.join(TMP, "slip"), "top")
        self.assertFalse(os.path.exists(os.path.join(TMP, "escape.txt")))

    def test_path_value(self):
        self.assertEqual(first_run.add_to_path_value(r"C:\a;C:\b", r"C:\j\bin"), r"C:\a;C:\b;C:\j\bin")
        self.assertEqual(first_run.add_to_path_value(r"C:\a;c:\J\bin\;", r"C:\j\bin"), r"C:\a;c:\J\bin\;")
        self.assertEqual(first_run.add_to_path_value("", r"C:\j\bin"), r"C:\j\bin")


class TestBuild(unittest.TestCase):
    def test_contents(self):
        rel = BUILT
        for must in ["Launcher/ironmon_launcher.pyw", "Launcher/app/core.py", "Launcher/ui/index.html",
                     "modules/gen12/gen12/session.py", "modules/stats/ironstats/server.py", "modules/rulesets/manifest.json",
                     "modules/romtools/romtools/patching.py", "setup/first_run.py", "setup/deps.json", "Setup.bat",
                     "Start Ironmon.bat", "README.txt", "THIRD_PARTY_NOTICES.md", "LICENSE", "LICENSES/BizHawk-LICENSE.txt",
                     "LICENSES/Ironmon-Tracker-LICENSE.txt", "LICENSES/Randomizer-ZX-LICENSE.txt", "ROM/README.txt",
                     "MANIFEST.sha256", "BUILD_INFO.json"]:
            self.assertIn(must, rel)
        self.assertEqual([r for r in rel if r.startswith("ROM/")], ["ROM/README.txt"])
        for r in rel:
            self.assertFalse(r.startswith(("Launcher/data/", "BizHawk/", "Ironmon-Tracker/", "Randomizer/", "Settings/",
                                           "modules/packaging/")), r)
            self.assertNotIn("/_src/", r); self.assertNotIn("/sources/", r); self.assertNotIn("/validation/", r)
            self.assertNotIn("__pycache__", r); self.assertFalse(r.endswith("PROGRESS.md"), r)
            self.assertNotIn(r.rsplit("/", 1)[-1], ("REQUESTS.md", "attempts.json", "state.json", "ui_theme.json"))

    def test_app_license(self):
        with open(os.path.join(LIVE, "LICENSE"), encoding="utf-8") as f:
            live = f.read()
        with open(os.path.join(DIST, "LICENSE"), encoding="utf-8") as f:
            shipped = f.read()
        self.assertEqual(shipped.split(), live.split())                 # same text (line endings may differ)
        self.assertIn("MIT License", shipped)
        copyright_line = next(ln.strip() for ln in live.splitlines() if ln.strip().startswith("Copyright"))
        with open(os.path.join(DIST, "THIRD_PARTY_NOTICES.md"), encoding="utf-8") as f:
            notes = f.read()
        self.assertIn("MIT License, " + copyright_line, notes)
        self.assertIn("keep their own", notes)
        with zipfile.ZipFile(DIST + ".zip") as z:
            self.assertEqual(z.read("Ironmon/LICENSE").decode("utf-8").split(), live.split())
        self.assertIn("LICENSE", [ln.split(" *", 1)[1] for ln in open(os.path.join(DIST, "MANIFEST.sha256"), encoding="utf-8")
                                  .read().splitlines()])

    def test_manifest_and_zip(self):
        lines = open(os.path.join(DIST, "MANIFEST.sha256"), encoding="utf-8").read().splitlines()
        self.assertGreater(len(lines), 50)
        for ln in lines:
            h, rel = ln.split(" *", 1)
            self.assertEqual(hashlib.sha256(open(os.path.join(DIST, rel), "rb").read()).hexdigest(), h, rel)
        with zipfile.ZipFile(DIST + ".zip") as z:
            names = z.namelist()
            self.assertTrue(all(n.startswith("Ironmon/") for n in names))
            self.assertIn("Ironmon/Start Ironmon.bat", names)
            self.assertNotIn("Ironmon/" + build.MARKER, names)
            for n in names:
                if not n.endswith("/"):
                    self.assertIsNone(build.rom_header(z.read(n)[:0x200]), n)

    def test_notices_and_deps(self):
        deps = json.load(open(os.path.join(DIST, "setup", "deps.json")))["components"]
        self.assertEqual({c["id"] for c in deps}, {"bizhawk", "tracker", "randomizer", "java"})
        for c in deps:
            self.assertTrue(c["url"].startswith(("https://github.com/", "https://api.adoptium.net/", "https://github-releases")), c["url"])
            self.assertEqual(len(c["sha256"]), 64)
            self.assertNotIn("crosscheck", c)
        n = open(os.path.join(DIST, "THIRD_PARTY_NOTICES.md"), encoding="utf-8").read()
        for word in ["BizHawk", "Ironmon Tracker", "Randomizer ZX", "Temurin", "pret", "No game ROMs"]:
            self.assertIn(word, n)
        self.assertIn(b"\r\n", open(os.path.join(DIST, "Setup.bat"), "rb").read())
        self.assertIn("<install folder>", open(os.path.join(DIST, "Launcher", "app", "core.py"), encoding="utf-8").read())


class TestSetup(unittest.TestCase):
    """first_run.py against the cached official archives, into the temp build."""

    def test_installs_everything(self):
        self.assertEqual(SETUP["rc"], 0, SETUP["log"])
        for p in ["BizHawk/EmuHawk.exe", "BizHawk/dll/lua54.dll", "Ironmon-Tracker/Ironmon-Tracker.lua",
                  "Randomizer/PokeRandoZX.jar", "Java/bin/java.exe", "Java/legal", "setup/installed.json"]:
            self.assertTrue(os.path.exists(os.path.join(DIST, *p.split("/"))), p)
        self.assertFalse(os.path.exists(os.path.join(DIST, "setup", "downloads")))
        self.assertGreaterEqual(first_run.java_major(os.path.join(DIST, "Java", "bin", "java.exe")), 21)
        self.assertEqual(SETUP["log"].count("hash OK"), 4, SETUP["log"])

    def test_second_run_skips(self):
        r = subprocess.run([sys.executable, "-I", os.path.join(DIST, "setup", "first_run.py"), "--root", DIST,
                            "--from", CACHE, "--yes", "--no-path", "--skip-vcredist", "--skip-java"],
                           capture_output=True, text=True, env=sandbox_env(), timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("already installed"), 3, r.stdout)

    def test_corrupt_download_refused(self):
        bad_dir = os.path.join(TMP, "badcache")
        os.makedirs(bad_dir, exist_ok=True)
        src = os.path.join(CACHE, "PokeRandoZX-v4_6_1.zip")
        with open(src, "rb") as f:
            data = bytearray(f.read())
        data[len(data) // 2] ^= 0xFF                        # same size, one byte changed
        with open(os.path.join(bad_dir, "PokeRandoZX-v4_6_1.zip"), "wb") as f:
            f.write(data)
        first_run.DEPS = os.path.join(DIST, "setup", "deps.json")
        root = os.path.join(TMP, "corrupt-root")
        os.makedirs(root, exist_ok=True)
        with self.assertRaises(first_run.SetupError) as e:
            first_run.main(["--root", root, "--from", bad_dir, "--only", "randomizer", "--yes", "--skip-vcredist"])
        self.assertIn("hash check", str(e.exception))
        self.assertFalse(os.path.exists(os.path.join(root, "Randomizer")))


class TestRunsFromBuild(unittest.TestCase):
    """The built app, after setup, starts and answers from the temp folder."""

    def test_launcher_server(self):
        self.assertEqual(SETUP["rc"], 0, SETUP["log"])
        port = free_port()
        script = r"""
import json, os, sys, time, urllib.request
dist = sys.argv[1]
sys.path.insert(0, os.path.join(dist, "Launcher"))
from app import core, server, backup
assert os.path.samefile(core.ROOT, dist), core.ROOT
assert os.path.exists(core.EMUHAWK) and os.path.exists(core.JAR)
assert backup.DEST.startswith((os.environ["USERPROFILE"], dist)), backup.DEST  # sandbox OneDrive or the build's own data
httpd = server.serve()
base = f"http://127.0.0.1:{server.PORT}"
out = {}
for route in ["/", "/api/ping", "/api/theme", "/api/games", "/api/log"]:
    with urllib.request.urlopen(base + route, timeout=30) as r:
        body = r.read()
        out[route] = [r.status, len(body)]
        if route == "/api/games":
            out["games"] = json.loads(body)
httpd.shutdown()
print(json.dumps(out))
"""
        r = subprocess.run([sys.executable, "-c", script, DIST], capture_output=True, text=True,
                           env=sandbox_env(port), timeout=120, cwd=TMP)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        for route in ["/", "/api/ping", "/api/theme", "/api/games", "/api/log"]:
            self.assertEqual(out[route][0], 200, route)
        self.assertGreater(out["/"][1], 1000)
        games = json.dumps(out["games"])
        self.assertNotIn(LIVE.replace("\\", "\\\\"), games)                  # paths point into the build, not the live install
        self.assertIn(DIST.replace("\\", "\\\\"), games)
        self.assertTrue(os.path.isdir(os.path.join(DIST, "Launcher", "data")))   # created fresh, in the build

    def test_module_tests_pass_in_build(self):
        for mod in ["gen12", "stats", "romtools"]:
            r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=os.path.join(DIST, "modules", mod),
                               capture_output=True, text=True, env=sandbox_env(free_port()), timeout=600)
            self.assertEqual(r.returncode, 0, f"{mod}:\n{r.stderr[-3000:]}")
            self.assertIn("OK", r.stderr.strip().splitlines()[-1])


class TestZLiveUntouched(unittest.TestCase):
    """Runs last (unittest sorts classes by name)."""

    def test_live_install_unchanged(self):
        now = live_snapshot()
        changed = sorted(k for k in set(SNAP) | set(now) if SNAP.get(k) != now.get(k))
        self.assertEqual(changed, [], "the live install or profile changed during the tests")


if __name__ == "__main__":
    unittest.main()
