r"""The full (zero-dependency) build: puts every runtime the app needs inside the build, so the person receiving it
installs nothing. Called by build.py (default; --slim skips it). Everything comes from the archives pin.py pinned
in cache/, each checked against deps.json before use:

  Python\          python.org's full Windows package for 3.14.6 (has tkinter + Tcl/Tk 8.6), minus docs, tests,
                   IDLE, pip and headers. Checked: every standard-library module the app's code imports is there,
                   and Tk starts.
  Java\            a small Java runtime made with the JDK's jlink from the modules the randomizer uses
                   (java.base, java.desktop, java.logging, plus EC crypto, charsets, English locale data).
                   The JDK itself is a build tool and is never shipped.
  BizHawk\, Ironmon-Tracker\, Randomizer\   the pinned official releases, unpacked as first-run setup would.
  BizHawk\ (+ BizHawk\dll\)  msvcp140.dll, vcruntime140.dll, vcruntime140_1.dll: the Visual C++ runtime files
                   BizHawk's cores import, copied from the Temurin runtime (which ships them), so the
                   Microsoft installer is not needed.

Returns {relative path: sha256} of every file it wrote, so build.py can allow exactly these binaries and nothing else.
"""
import ast, hashlib, importlib.util, json, locale, os, shutil, subprocess, sys, tempfile, types

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0

JAVA_MODULES = ["java.base", "java.desktop", "java.logging", "jdk.crypto.ec", "jdk.charsets", "jdk.localedata"]
VC_RUNTIME = ["msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"]
BUNDLED_TOP = ("Python", "Java", "BizHawk", "Ironmon-Tracker", "Randomizer")

# what the app never needs from the Python package (paths relative to Python\, folder or file)
PY_DROP = ["Doc", "include", "libs", "Scripts", "__install__.json", "Lib/test", "Lib/idlelib", "Lib/turtledemo",
           "Lib/ensurepip", "Lib/venv", "Lib/pydoc_data", "Lib/__phello__", "Lib/site-packages",
           "tcl/nmake", "tcl/tcl86t.lib", "tcl/tk86t.lib", "tcl/tclstub86.lib", "tcl/tkstub86.lib",
           "tcl/tclConfig.sh", "tcl/tclooConfig.sh"]
PY_DROP_PREFIX = ("DLLs/_test", "DLLs/_ctypes_test", "DLLs/xxlimited")


class BundleError(Exception):
    pass


def _first_run():
    """The payload's setup module (shared unpack + hash-check code)."""
    path = os.path.join(HERE, "payload", "setup", "first_run.py")
    spec = importlib.util.spec_from_file_location("ironmon_first_run", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def archive(comp, cache=CACHE):
    """Path of a component's pinned archive in the cache, after the size + SHA-256 check."""
    p = os.path.join(cache, comp["file"])
    if not os.path.exists(p):
        raise BundleError(f"{comp['file']} isn't in {cache}. Run pin.py first (or build with --slim).")
    fr = _first_run()
    try:
        fr.verify(p, comp)
    except fr.SetupError as e:
        raise BundleError(str(e))
    return p


def _run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600, creationflags=NO_WINDOW, **kw)
    if r.returncode != 0:
        raise BundleError(f"{os.path.basename(cmd[0])} failed ({r.returncode}): {(r.stderr or r.stdout).strip()[:400]}")
    return r.stdout + r.stderr


# ---------------------------------------------------------------- Python
def prune_python(pydir):
    removed = 0
    for rel in PY_DROP:
        p = os.path.join(pydir, *rel.split("/"))
        if os.path.isdir(p):
            shutil.rmtree(p)
            removed += 1
        elif os.path.exists(p):
            os.remove(p)
            removed += 1
    dlls = os.path.join(pydir, "DLLs")
    for f in os.listdir(dlls):
        if ("DLLs/" + f).startswith(PY_DROP_PREFIX):
            os.remove(os.path.join(dlls, f))
            removed += 1
    os.makedirs(os.path.join(pydir, "Lib", "site-packages"))      # site.py expects it; stays empty
    return removed


def imported_stdlib(code_roots):
    """Top-level standard-library module names imported anywhere under code_roots (.py / .pyw)."""
    std = set(sys.stdlib_module_names)
    names = set()
    for root in code_roots:
        for dirpath, _, files in os.walk(root):
            for f in files:
                if not f.endswith((".py", ".pyw")):
                    continue
                with open(os.path.join(dirpath, f), "rb") as fh:
                    try:
                        tree = ast.parse(fh.read())
                    except SyntaxError:
                        continue
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        names |= {a.name.split(".")[0] for a in node.names}
                    elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                        names.add(node.module.split(".")[0])
    return sorted(n for n in names if n in std)


def check_python(pydir, code_roots):
    """Every stdlib module the app imports is importable by the bundled Python, and Tk really starts."""
    names = imported_stdlib(code_roots)
    probe = ("import importlib, json, sys\n"
             f"names = {names!r}\n"
             "bad = []\n"
             "for n in names:\n"
             "    try:\n"
             "        importlib.import_module(n)\n"
             "    except Exception as e:\n"
             "        bad.append(f'{n}: {e}')\n"
             "import tkinter\n"
             "tcl = tkinter.Tcl().eval('info patchlevel')\n"
             "print(json.dumps({'bad': bad, 'tcl': tcl, 'version': sys.version.split()[0], 'prefix': sys.prefix}))\n")
    exe = os.path.join(pydir, "python.exe")
    out = _run([exe, "-I", "-B", "-c", probe], env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    res = json.loads(out.strip().splitlines()[-1])
    if res["bad"]:
        raise BundleError("the bundled Python is missing modules the app imports: " + "; ".join(res["bad"]))
    if os.path.normcase(os.path.realpath(res["prefix"])) != os.path.normcase(os.path.realpath(pydir)):
        raise BundleError(f"the bundled Python ran from {res['prefix']}, not its own folder")
    res["checked"] = len(names)
    return res


def bundle_python(out, comp, cache=CACHE, code_roots=()):
    dest = os.path.join(out, comp["dest"])
    _first_run().safe_extract(archive(comp, cache), dest, comp.get("strip_top"))
    for f in ("python.exe", "pythonw.exe", "DLLs/_tkinter.pyd", "DLLs/tk86t.dll", "tcl/tk8.6/tk.tcl"):
        if not os.path.exists(os.path.join(dest, *f.split("/"))):
            raise BundleError(f"the Python package has no {f}")
    removed = prune_python(dest)
    info = check_python(dest, code_roots or [os.path.join(out, "Launcher"), os.path.join(out, "modules")])
    for dirpath, dirs, _ in os.walk(dest):       # no bytecode from this PC (it would hold build paths)
        for d in [d for d in dirs if d == "__pycache__"]:
            shutil.rmtree(os.path.join(dirpath, d))
            dirs.remove(d)
    info["pruned"] = removed
    return info


# ---------------------------------------------------------------- Java (jlink)
def bundle_java(out, jdk_comp, java_comp, cache=CACHE, jar=None):
    dest = os.path.join(out, java_comp["dest"])
    tmp = tempfile.mkdtemp(prefix="ironmon-jdk-")
    try:
        _first_run().safe_extract(archive(jdk_comp, cache), tmp, jdk_comp.get("strip_top"))
        jlink = os.path.join(tmp, "bin", "jlink.exe" if os.name == "nt" else "jlink")
        if jar:     # make sure the module list still covers the randomizer (jdeps ships with the JDK)
            need = _run([os.path.join(tmp, "bin", "jdeps"), "--multi-release", "21", "--ignore-missing-deps",
                         "--print-module-deps", jar]).strip().splitlines()[-1].split(",")
            missing = [m for m in need if m and m not in JAVA_MODULES]
            if missing:
                raise BundleError(f"the randomizer needs Java modules not in JAVA_MODULES: {missing}")
        _run([jlink, "--add-modules", ",".join(JAVA_MODULES), "--include-locales=en", "--strip-debug",
              "--no-header-files", "--no-man-pages", "--compress=zip-6", "--output", dest])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ver = _run([os.path.join(dest, "bin", "java.exe" if os.name == "nt" else "java"), "-version"])
    if java_comp["version"].split("+")[0] not in ver:
        raise BundleError(f"the jlinked Java reports an unexpected version: {ver.strip()[:200]}")
    return {"modules": JAVA_MODULES, "version": ver.strip().splitlines()[0]}


def check_randomizer(java_exe, jar):
    """The randomizer starts on the bundled Java (its CLI prints its usage when given no arguments)."""
    r = subprocess.run([java_exe, "-jar", jar, "cli"], capture_output=True, text=True, timeout=120, creationflags=NO_WINDOW,
                       encoding=getattr(locale, "getencoding", locale.getpreferredencoding)() or "utf-8", errors="replace")
    text = r.stdout + r.stderr
    if "Usage:" not in text or "PokeRandoZX.jar cli" not in text:
        raise BundleError("the randomizer didn't start on the bundled Java: " + text.strip()[:300])


# ---------------------------------------------------------------- all of it
def bundle_all(out, deps, cache=CACHE, log=print):
    by_id = {c["id"]: c for c in deps}
    for need in ("python", "jdk", "java", "bizhawk", "tracker", "randomizer"):
        if need not in by_id:
            raise BundleError(f"deps.json has no '{need}' entry; run pin.py")
    fr = _first_run()
    args = types.SimpleNamespace(from_dir=cache, repair=False)
    report = {"t": 0, "bundled": True, "components": {}}
    for cid in ("bizhawk", "tracker", "randomizer"):
        comp = by_id[cid]
        archive(comp, cache)              # verified first; install_component checks again
        work = tempfile.mkdtemp(prefix="ironmon-dl-")
        try:
            fr.say = lambda *a: None
            fr.install_component(comp, out, args, work)
        except fr.SetupError as e:
            raise BundleError(str(e))
        finally:
            shutil.rmtree(work, ignore_errors=True)
        report["components"][cid] = {"status": "bundled", "version": comp["version"], "sha256": comp["sha256"]}
        log(f"  {comp['name']} {comp['version']}: unpacked")

    jar = os.path.join(out, by_id["randomizer"]["dest"], by_id["randomizer"]["marker"])
    jinfo = bundle_java(out, by_id["jdk"], by_id["java"], cache, jar)
    java_exe = os.path.join(out, by_id["java"]["dest"], "bin", "java.exe")
    check_randomizer(java_exe, jar)
    report["components"]["java"] = {"status": "bundled (jlink)", "version": by_id["java"]["version"],
                                    "modules": jinfo["modules"]}
    log(f"  Java {by_id['java']['version']}: jlinked ({', '.join(jinfo['modules'])}); randomizer starts on it")

    pinfo = bundle_python(out, by_id["python"], cache)
    report["components"]["python"] = {"status": "bundled", "version": pinfo["version"], "tcl": pinfo["tcl"]}
    log(f"  Python {pinfo['version']}: unpacked, {pinfo['pruned']} unneeded parts removed; "
        f"{pinfo['checked']} stdlib modules the app imports all load; Tcl/Tk {pinfo['tcl']}")

    jbin = os.path.join(out, by_id["java"]["dest"], "bin")
    for sub in ("", "dll"):
        target = os.path.join(out, by_id["bizhawk"]["dest"], sub)
        for f in VC_RUNTIME:
            src = os.path.join(jbin, f)
            if not os.path.exists(src):
                raise BundleError(f"the Java runtime has no {f} to give BizHawk")
            if os.path.exists(os.path.join(target, f)):
                raise BundleError(f"BizHawk already has {sub}\\{f}; not overwriting it")
            shutil.copy2(src, os.path.join(target, f))
    report["components"]["vc_runtime"] = {"status": "app-local", "files": VC_RUNTIME, "from": "Java\\bin"}
    log("  Visual C++ runtime: app-local copy next to BizHawk")

    with open(os.path.join(out, "setup", "installed.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)

    written = {}
    for top in BUNDLED_TOP:
        for dirpath, _, files in os.walk(os.path.join(out, top)):
            for f in files:
                p = os.path.join(dirpath, f)
                written[os.path.relpath(p, out).replace("\\", "/")] = sha256_file(p)
    return {"files": written, "report": report}
