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
import bundle  # noqa: E402
import first_run  # noqa: E402
import shortcuts  # noqa: E402

TMP = None
DIST = None
FULL = None          # the full (zero-dependency) build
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
    sm = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs")
    paths += [os.path.join(sm, "Ironmon Launcher.lnk"), os.path.join(os.path.expanduser("~"), "Desktop", "Ironmon Launcher.lnk"),
              os.path.join(onedrive, "Desktop", "Ironmon Launcher.lnk")]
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
    global TMP, DIST, FULL, SNAP
    if not os.path.isdir(CACHE):
        raise unittest.SkipTest("cache/ missing: run pin.py first")
    SNAP = live_snapshot()
    TMP = tempfile.mkdtemp(prefix="ironmon-pkg-test-")
    DIST = os.path.join(TMP, "Ironmon")
    build.build(DIST, make_zip=True, quiet=True, full=False)
    for dp, _, fs in os.walk(DIST):                  # what the build itself produced, before setup adds the tools
        BUILT.update(os.path.relpath(os.path.join(dp, f), DIST).replace("\\", "/") for f in fs)
    # first-run setup from the cached official archives (hash-checked like downloads). --repair also installs the
    # portable Java when this PC already has one, to test that path; --no-path keeps the user PATH as it is.
    r = subprocess.run([sys.executable, "-I", os.path.join(DIST, "setup", "first_run.py"), "--root", DIST, "--from", CACHE,
                        "--yes", "--no-path", "--no-shortcut", "--skip-vcredist", "--repair"],
                       capture_output=True, text=True, env=sandbox_env(), timeout=900)
    SETUP.update(rc=r.returncode, log=r.stdout + r.stderr)
    FULL = os.path.join(TMP, "full", "Ironmon")
    build.build(FULL, quiet=True, full=True)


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
                    "modules/stats/state.json", "Launcher/launcher.log", "Settings/RSE Kaizo.rnqs", "Java/bin/java.exe",
                    "saves/Red Kaizo AutoRandomized.SaveRAM", "x/Red Kaizo AutoRandomized.SaveRAM.previous",
                    "x/Red Kaizo AutoRandomized.SaveRAM.previous-20261204-091500", "x/Emerald.SaveRAM.bak",
                    "x/Emerald.AutoSaveRAM.SaveRAM", "x/Emerald.mGBA.QuickSave1.State", "x/run.state.bak"]:
            self.assertTrue(build.excluded(rel), rel)
        for rel in ["Launcher/app/core.py", "modules/gen12/settings/Gen2 Kaizo.rnqs", "modules/stats/docs/overlay-card.png",
                    "modules/gen12/docs/saving.md", "Launcher/app/statslink.py"]:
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
        build.build(d, quiet=True, full=False)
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
                     "MANIFEST.sha256", "BUILD_INFO.json", "docs/index.json", "docs/pages/getting-started.md",
                     "modules/mods/data/catalog.json", "modules/trackerplus/extensions/TPCoverage.lua"]:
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
        self.assertEqual({c["id"] for c in deps}, {"bizhawk", "tracker", "randomizer", "java", "python", "jdk"})
        self.assertEqual({c["id"] for c in deps if c.get("bundle_only") or c.get("build_tool")}, {"python", "jdk"})
        for c in deps:
            self.assertTrue(c["url"].startswith(("https://github.com/", "https://api.adoptium.net/", "https://github-releases",
                                                 "https://www.python.org/")), c["url"])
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
                            "--from", CACHE, "--yes", "--no-path", "--no-shortcut", "--skip-vcredist", "--skip-java"],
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
            first_run.main(["--root", root, "--from", bad_dir, "--only", "randomizer", "--yes", "--no-shortcut", "--skip-vcredist"])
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
for route in ["/", "/api/ping", "/api/theme", "/api/games", "/api/log", "/api/help", "/api/help/page/getting-started",
              "/api/rules?game=crystal&mode=kaizo"]:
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
        for route in ["/", "/api/ping", "/api/theme", "/api/games", "/api/log", "/api/help", "/api/help/page/getting-started",
                      "/api/rules?game=crystal&mode=kaizo"]:
            self.assertEqual(out[route][0], 200, route)
        for route in ["/api/help", "/api/help/page/getting-started", "/api/rules?game=crystal&mode=kaizo"]:
            self.assertGreater(out[route][1], 500, route)                      # the Help tab and Rules panel have content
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


def minimal_env(port=None):
    """sandbox_env with PATH cut down to Windows itself: no system Python or Java can be picked up."""
    env = sandbox_env(port)
    win = os.environ.get("SystemRoot", r"C:\Windows")
    env["PATH"] = os.pathsep.join([os.path.join(win, "System32"), win, os.path.join(win, "System32", "Wbem")])
    for k in ("JAVA_HOME", "PYTHONHOME", "TCL_LIBRARY", "TK_LIBRARY"):
        env.pop(k, None)
    return env


class TestFullBuild(unittest.TestCase):
    """The default build: Python, Java, BizHawk, tracker, randomizer and VC++ runtime inside, nothing to install."""

    def test_contents(self):
        for p in ["Python/pythonw.exe", "Python/python.exe", "Python/DLLs/_tkinter.pyd", "Python/tcl/tk8.6/tk.tcl",
                  "Python/LICENSE.txt", "Java/bin/java.exe", "Java/legal", "BizHawk/EmuHawk.exe", "BizHawk/dll/lua54.dll",
                  "Ironmon-Tracker/Ironmon-Tracker.lua", "Randomizer/PokeRandoZX.jar", "setup/installed.json"]:
            self.assertTrue(os.path.exists(os.path.join(FULL, *p.split("/"))), p)
        for p in ["Python/Doc", "Python/Lib/test", "Python/Lib/idlelib", "Python/Lib/ensurepip", "Python/include",
                  "Launcher/data", "setup/shortcuts.json"]:
            self.assertFalse(os.path.exists(os.path.join(FULL, *p.split("/"))), p)
        for dp, dirs, _ in os.walk(os.path.join(FULL, "Python")):
            self.assertNotIn("__pycache__", dirs, dp)
        rep = json.load(open(os.path.join(FULL, "setup", "installed.json")))
        self.assertTrue(rep["bundled"])
        self.assertEqual(set(rep["components"]), {"bizhawk", "tracker", "randomizer", "java", "python", "vc_runtime"})
        info = json.load(open(os.path.join(FULL, "BUILD_INFO.json")))
        self.assertTrue(info["full"])
        self.assertNotIn("jdk", info["components"])

    def test_java_is_small_and_jlinked(self):
        size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(os.path.join(FULL, "Java")) for f in fs)
        self.assertLess(size, 90e6)                          # the full JRE is ~152 MB
        rel = open(os.path.join(FULL, "Java", "release"), encoding="utf-8").read()
        for m in bundle.JAVA_MODULES:
            self.assertIn(m, rel)
        self.assertNotIn("jdk.jlink", rel)
        self.assertFalse(os.path.exists(os.path.join(FULL, "Java", "bin", "jlink.exe")))

    def test_vc_runtime_app_local(self):
        for sub in ("BizHawk", "BizHawk/dll"):
            for f in bundle.VC_RUNTIME:
                p = os.path.join(FULL, *sub.split("/"), f)
                self.assertEqual(file_hash(p), file_hash(os.path.join(FULL, "Java", "bin", f)), p)
        r = subprocess.run([sys.executable, "-I", os.path.join(FULL, "setup", "first_run.py"), "--root", FULL, "--from", CACHE,
                            "--yes", "--no-path", "--no-shortcut", "--skip-java"],
                           capture_output=True, text=True, env=sandbox_env(), timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("already installed"), 3, r.stdout)       # setup on a full build changes nothing
        self.assertNotIn("downloading", r.stdout)
        self.assertTrue("Visual C++ runtime: present" in r.stdout or "its own copy next to BizHawk" in r.stdout, r.stdout)

    def test_manifest_and_scan(self):
        lines = open(os.path.join(FULL, "MANIFEST.sha256"), encoding="utf-8").read().splitlines()
        listed = {ln.split(" *", 1)[1]: ln.split(" *", 1)[0] for ln in lines}
        for rel in ("Python/python314.dll", "Java/lib/modules", "BizHawk/EmuHawk.exe", "Randomizer/PokeRandoZX.jar"):
            self.assertEqual(file_hash(os.path.join(FULL, *rel.split("/"))), listed[rel], rel)
        allowed = {rel: h for rel, h in listed.items() if rel.startswith(bundle.BUNDLED_TOP)}
        self.assertEqual(build.scan(FULL, build.personal_terms(), allowed), [])
        bad = dict(allowed)
        bad["Python/python.exe"] = "0" * 64                  # a bundled file that no longer matches
        self.assertIn("Python/python.exe: changed after it was bundled",
                      build.scan(FULL, build.personal_terms(), bad))
        self.assertTrue(any("binary extension" in p for p in build.scan(FULL, build.personal_terms(), {})))

    def test_notices(self):
        n = open(os.path.join(FULL, "THIRD_PARTY_NOTICES.md"), encoding="utf-8").read()
        for word in ["This download includes", "## Python 3.14.6", "Python/LICENSE.txt", "jlink", "Temurin JDK",
                     "Microsoft Visual C++ runtime", "vcruntime140.dll",
                     "github.com/Ajarmar/universal-pokemon-randomizer-zx/tree/v4.6.1", "github.com/adoptium/jdk21u"]:
            self.assertIn(word, n)
        self.assertNotIn("only if Java 17+", n)
        slim = open(os.path.join(DIST, "THIRD_PARTY_NOTICES.md"), encoding="utf-8").read()
        self.assertNotIn("## Python", slim)
        self.assertIn("Nothing listed here is bundled", slim)

    def test_launcher_runs_on_bundled_python_only(self):
        port = free_port()
        script = r"""
import json, os, sys, urllib.request
dist = sys.argv[1]
assert os.path.samefile(sys.prefix, os.path.join(dist, "Python")), sys.prefix
sys.path.insert(0, os.path.join(dist, "Launcher"))
import tkinter
tk = tkinter.Tcl().eval("info patchlevel")
from app import core, server
assert os.path.samefile(core.java_path(), os.path.join(dist, "Java", "bin", "java.exe")), core.java_path()
httpd = server.serve()
out = {"tk": tk}
for route in ["/", "/api/ping", "/api/games"]:
    with urllib.request.urlopen(f"http://127.0.0.1:{server.PORT}" + route, timeout=30) as r:
        out[route] = r.status
httpd.shutdown()
print(json.dumps(out))
"""
        py = os.path.join(FULL, "Python", "python.exe")
        r = subprocess.run([py, "-I", "-B", "-c", script, FULL], capture_output=True, text=True, env=minimal_env(port),
                           timeout=120, cwd=TMP)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertTrue(out["tk"].startswith("8.6"), out)
        for route in ["/", "/api/ping", "/api/games"]:
            self.assertEqual(out[route], 200, route)

    def test_randomizer_on_bundled_java(self):
        java = os.path.join(FULL, "Java", "bin", "java.exe")
        jar = os.path.join(FULL, "Randomizer", "PokeRandoZX.jar")
        rom = os.path.join(LIVE, "ROM", "Emerald 60 Source.gba")
        rnqs = os.path.join(LIVE, "modules", "rulesets", "settings", "RSE Kaizo.rnqs")
        if not os.path.exists(rnqs):
            rnqs = os.path.join(LIVE, "Settings", "RSE Kaizo.rnqs")
        if not (os.path.exists(rom) and os.path.exists(rnqs)):
            bundle.check_randomizer(java, jar)              # no ROM here: at least the CLI starts
            self.skipTest("no local Emerald ROM to make a real seed with")
        out = os.path.join(TMP, "seed", "out.gba")             # the user's own ROM is only read; the seed stays in temp
        os.makedirs(os.path.dirname(out), exist_ok=True)
        r = subprocess.run([java, "-Xmx4608M", "-jar", jar, "cli", "-s", rnqs, "-i", rom, "-o", out],
                           capture_output=True, text=True, env=minimal_env(), timeout=600, cwd=os.path.dirname(out))
        self.assertIn("Randomized successfully", r.stdout + r.stderr, r.stdout + r.stderr)
        self.assertEqual(os.path.getsize(out), os.path.getsize(rom))

    def test_start_scripts_prefer_bundled_python(self):
        bat = open(os.path.join(FULL, "Start Ironmon.bat"), encoding="utf-8").read()
        self.assertLess(bat.index(r"Python\pythonw.exe"), bat.index("py -3"))
        self.assertIn(r"setup\shortcuts.py", bat)
        setup = open(os.path.join(FULL, "Setup.bat"), encoding="utf-8").read()
        self.assertIn(r"Python\python.exe", setup)


@unittest.skipUnless(os.name == "nt", "Windows shortcuts")
class TestShortcut(unittest.TestCase):
    """Shortcuts must carry the launcher's AppUserModelID and icon, so a pinned shortcut and the running window
    group as ONE taskbar icon."""

    def test_app_id_and_icon(self):
        host = open(os.path.join(LIVE, "Launcher", "app", "host.py"), encoding="utf-8").read()
        self.assertIn(f'set_app_id("{shortcuts.APP_ID}")', host)            # the same ID the window sets
        self.assertEqual(shortcuts.APP_ID, "Ironmon.Launcher")
        lnk = os.path.join(TMP, "shortcuts", "Ironmon Launcher.lnk")
        shortcuts.launcher_shortcut(lnk, FULL)
        got = shortcuts.read(lnk)
        self.assertEqual(got["app_id"], "Ironmon.Launcher")
        self.assertTrue(os.path.samefile(got["icon"], os.path.join(FULL, "Launcher", "assets", "icon.ico")), got)
        self.assertEqual(got["icon_index"], 0)
        self.assertTrue(os.path.samefile(got["target"], os.path.join(FULL, "Python", "pythonw.exe")), got)
        self.assertIn("ironmon_launcher.pyw", got["args"])
        # Windows' own shell reads the same ID back
        ps = ("(New-Object -ComObject Shell.Application).Namespace($env:D).ParseName($env:F)"
              ".ExtendedProperty('System.AppUserModel.ID')")
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True,
                           env=dict(os.environ, D=os.path.dirname(lnk), F=os.path.basename(lnk)), timeout=60)
        self.assertEqual(r.stdout.strip(), "Ironmon.Launcher", r.stderr)


class TestZLiveUntouched(unittest.TestCase):
    """Runs last (unittest sorts classes by name)."""

    def test_live_install_unchanged(self):
        now = live_snapshot()
        changed = sorted(k for k in set(SNAP) | set(now) if SNAP.get(k) != now.get(k))
        self.assertEqual(changed, [], "the live install or profile changed during the tests")


if __name__ == "__main__":
    unittest.main()
