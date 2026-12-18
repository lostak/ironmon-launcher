"""Ironmon first-run setup: downloads BizHawk, the Ironmon Tracker, the randomizer and (if needed) Java from
their official release pages, checks every download against the SHA-256 pinned in deps.json, and unpacks
them next to the Launcher folder. Run it through Setup.bat, or:

  python setup/first_run.py [--yes] [--from DIR] [--only bizhawk,tracker,...] [--repair]
                            [--no-path] [--skip-java] [--skip-vcredist] [--keep-downloads] [--root DIR]

  --yes            don't ask questions (accept the defaults)
  --from DIR       use archives already in DIR instead of downloading (still hash-checked)
  --repair         reinstall components even if they look installed
  --no-path        don't add the downloaded Java to your user PATH
  --skip-vcredist  don't check for the Microsoft Visual C++ runtime BizHawk needs
  --no-shortcut    don't add the Start menu shortcut (setup/shortcuts.py makes it later, --desktop for one there too)

Nothing outside this folder is changed, except: your user PATH gets the Java folder (only if Java had to be
downloaded, and only if you agree), and the Visual C++ runtime installer runs (only if it is missing and you agree).
"""
import argparse, glob, hashlib, json, locale, os, re, shutil, subprocess, sys, tempfile, time, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
DEPS = os.path.join(HERE, "deps.json")
UA = {"User-Agent": "ironmon-setup"}
VCREDIST_URL = "https://aka.ms/vs/17/release/vc_redist.x64.exe"   # Microsoft's permanent link
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class SetupError(Exception):
    pass


# ---------------------------------------------------------------- small helpers
def say(msg=""):
    print(msg, flush=True)


def ask(question, default=True, yes=False):
    if yes:
        return default
    hint = "[Y/n]" if default else "[y/N]"
    try:
        a = input(f"{question} {hint} ").strip().lower()
    except EOFError:
        return default
    return default if not a else a.startswith("y")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, dest, size=None):
    tmp = dest + ".part"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r, open(tmp, "wb") as f:
        total = size or int(r.headers.get("Content-Length") or 0)
        done, last = 0, 0
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
            done += len(b)
            if total and (done - last > total / 20 or done == total):
                last = done
                print(f"\r  {done / 1e6:6.1f} / {total / 1e6:.1f} MB", end="", flush=True)
    print()
    os.replace(tmp, dest)


def verify(path, comp):
    if os.path.getsize(path) != comp["size"]:
        raise SetupError(f"{comp['file']} is {os.path.getsize(path)} bytes, expected {comp['size']}")
    got = sha256_file(path)
    if got != comp["sha256"]:
        raise SetupError(f"{comp['file']} failed the hash check (got {got}, expected {comp['sha256']}). "
                         "The download was damaged or is not the official file; it has not been used.")


def safe_extract(zpath, dest, strip_top=None):
    """Unzips into dest. Refuses absolute paths and '..' so an archive can't write outside dest."""
    root = os.path.abspath(dest)
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            name = info.filename.replace("\\", "/")
            if strip_top:
                if not name.startswith(strip_top + "/"):
                    continue
                name = name[len(strip_top) + 1:]
            if not name or name.endswith("/"):
                continue
            if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in name.split("/"):
                raise SetupError(f"unsafe path in archive: {info.filename}")
            target = os.path.abspath(os.path.join(root, *name.split("/")))
            if not target.startswith(root + os.sep):
                raise SetupError(f"unsafe path in archive: {info.filename}")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)


# ---------------------------------------------------------------- Java
def java_major(exe):
    try:
        out = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW,
                             encoding=getattr(locale, "getencoding", locale.getpreferredencoding)() or "utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r'version "(\d+)(?:\.(\d+))?', out.stderr + out.stdout)
    if not m:
        return None
    major = int(m.group(1))
    return int(m.group(2)) if major == 1 and m.group(2) else major


def find_java(root):
    """An installed Java 17+ the launcher will find (it looks on PATH, then in Program Files)."""
    cands = [shutil.which("java")]
    for pattern in [r"C:\Program Files\Eclipse Adoptium\*\bin\java.exe", r"C:\Program Files\Java\*\bin\java.exe"]:
        cands += sorted(glob.glob(pattern), reverse=True)
    for c in cands:
        if c and (java_major(c) or 0) >= 17:
            return c
    return None


def add_to_path_value(current, folder):
    """New value for a PATH string with folder added (unchanged if it is already there)."""
    parts = [p for p in (current or "").split(";") if p]
    if any(os.path.normcase(os.path.normpath(p)) == os.path.normcase(os.path.normpath(folder)) for p in parts):
        return current
    return ";".join(parts + [folder])


def add_user_path(folder):
    import winreg, ctypes
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
        try:
            cur, kind = winreg.QueryValueEx(k, "Path")
        except FileNotFoundError:
            cur, kind = "", winreg.REG_EXPAND_SZ
        new = add_to_path_value(cur, folder)
        if new != cur:
            winreg.SetValueEx(k, "Path", 0, kind, new)
    # tell running programs (Explorer) that the environment changed
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, 5000, ctypes.byref(ctypes.c_ulong()))
    os.environ["PATH"] = add_to_path_value(os.environ.get("PATH", ""), folder)


# ---------------------------------------------------------------- Visual C++ runtime (BizHawk prerequisite)
def vcredist_installed():
    try:
        import winreg
    except ImportError:
        return True
    for key in (r"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\X64", r"SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\X64"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
                if winreg.QueryValueEx(k, "Installed")[0] == 1:
                    return True
        except OSError:
            continue
    return False


def microsoft_signed(path):
    """True if Windows says the file carries a valid Authenticode signature from Microsoft Corporation."""
    ps = ("$s = Get-AuthenticodeSignature -LiteralPath $env:IRONMON_CHECK; "
          "if ($s.Status -eq 'Valid' -and $s.SignerCertificate.Subject -match 'O=Microsoft Corporation') { 'OK' } else { $s.Status }")
    env = dict(os.environ, IRONMON_CHECK=path)
    out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True,
                         encoding=getattr(locale, "getencoding", locale.getpreferredencoding)() or "utf-8", errors="replace",
                         env=env, timeout=60, creationflags=NO_WINDOW)
    return out.stdout.strip() == "OK"


# ---------------------------------------------------------------- main
def install_component(comp, root, args, work):
    dest = os.path.join(root, comp["dest"])
    marker = os.path.join(dest, *comp["marker"].split("/"))
    if os.path.exists(marker) and not args.repair:
        say(f"  {comp['name']}: already installed")
        return "present"
    archive = None
    if args.from_dir:
        cand = os.path.join(args.from_dir, comp["file"])
        if os.path.exists(cand):
            archive = cand
    if not archive:
        archive = os.path.join(work, comp["file"])
        say(f"  {comp['name']} {comp['version']}: downloading from {comp['url']}")
        download(comp["url"], archive, comp["size"])
    verify(archive, comp)
    say(f"  {comp['name']}: hash OK ({comp['sha256'][:16]}...)")
    tmp = tempfile.mkdtemp(prefix=f".{comp['id']}-", dir=root)
    try:
        safe_extract(archive, tmp, comp.get("strip_top"))
        if not os.path.exists(os.path.join(tmp, *comp["marker"].split("/"))):
            raise SetupError(f"{comp['file']} doesn't contain {comp['marker']}")
        os.makedirs(dest, exist_ok=True)
        for name in os.listdir(tmp):          # merge, so files the app adds later (settings, saves) survive a repair
            s, d = os.path.join(tmp, name), os.path.join(dest, name)
            if os.path.isdir(s):
                shutil.copytree(s, d, dirs_exist_ok=True)
            else:
                shutil.copy2(s, d)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    say(f"  {comp['name']}: installed in {comp['dest']}\\")
    return "installed"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ironmon first-run setup")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--from", dest="from_dir")
    ap.add_argument("--only")
    ap.add_argument("--repair", action="store_true")
    ap.add_argument("--no-path", action="store_true")
    ap.add_argument("--skip-java", action="store_true")
    ap.add_argument("--skip-vcredist", action="store_true")
    ap.add_argument("--keep-downloads", action="store_true")
    ap.add_argument("--no-shortcut", action="store_true")
    ap.add_argument("--root", default=os.path.dirname(HERE))
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    with open(DEPS, encoding="utf-8") as f:
        # bundle_only / build_tool entries are for the full build (already inside it); setup never fetches them
        deps = [c for c in json.load(f)["components"] if not c.get("bundle_only") and not c.get("build_tool")]
    only = set(args.only.split(",")) if args.only else None

    say("Ironmon setup")
    say(f"Folder: {root}")
    if sys.version_info < (3, 11):
        raise SetupError("Python 3.11 or newer is needed.")
    try:
        import tkinter  # noqa: F401  (the launcher's window uses it)
    except ImportError:
        say("Warning: this Python has no tkinter. Reinstall Python from python.org with 'tcl/tk' ticked.")

    work = os.path.join(HERE, "downloads")
    os.makedirs(work, exist_ok=True)
    report = {"t": int(time.time()), "components": {}}

    for comp in deps:
        if only and comp["id"] not in only:
            continue
        if comp["id"] == "java":
            if args.skip_java:
                continue
            existing = find_java(root)
            if existing and not args.repair:
                say(f"  Java: using the one already installed ({existing})")
                report["components"]["java"] = {"status": "system", "path": existing}
                continue
            if not ask("Java 17+ isn't installed. Download Eclipse Temurin (about 50 MB) into this folder?", True, args.yes):
                say("  Java: skipped. The randomizer won't run until Java is installed.")
                continue
        status = install_component(comp, root, args, work)
        report["components"][comp["id"]] = {"status": status, "version": comp["version"], "sha256": comp["sha256"]}
        if comp["id"] == "java":
            jbin = os.path.join(root, comp["dest"], "bin")
            if args.no_path:
                say(f"  Java: not added to PATH. Add {jbin} to PATH yourself so the launcher can find it.")
            elif ask(f"Add {jbin} to your user PATH so the launcher finds Java?", True, args.yes):
                add_user_path(jbin)
                say("  Java: added to your user PATH")
                report["components"]["java"]["path_added"] = jbin

    if not args.skip_vcredist and (not only or "bizhawk" in only):
        if vcredist_installed():
            say("  Visual C++ runtime: present")
        elif os.path.exists(os.path.join(root, "BizHawk", "vcruntime140.dll")):
            say("  Visual C++ runtime: this app carries its own copy next to BizHawk")
        elif ask("BizHawk needs the Microsoft Visual C++ runtime, which is missing. Download and install it from Microsoft?",
                 True, args.yes):
            exe = os.path.join(work, "vc_redist.x64.exe")
            download(VCREDIST_URL, exe)
            if not microsoft_signed(exe):
                raise SetupError("vc_redist.x64.exe isn't validly signed by Microsoft; not running it.")
            say("  Visual C++ runtime: signature OK, installing (Windows may ask for permission)")
            subprocess.run([exe, "/install", "/passive", "/norestart"])
        else:
            say("  Visual C++ runtime: skipped. BizHawk may not start without it.")

    if not args.no_shortcut and os.name == "nt" and ask("Add an 'Ironmon Launcher' shortcut to the Start menu?", True, args.yes):
        try:
            sys.path.insert(0, HERE)
            import shortcuts
            shortcuts.main(["--root", root])
        except Exception as e:      # a shortcut is a convenience; never fail setup over it
            say(f"  Shortcut: not made ({e})")

    os.makedirs(os.path.join(root, "ROM"), exist_ok=True)
    with open(os.path.join(HERE, "installed.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    if not args.keep_downloads:
        shutil.rmtree(work, ignore_errors=True)
    say()
    say("Setup finished. Next:")
    say("  1. Put your own ROMs in the ROM folder (the launcher shows which game goes where).")
    say("  2. Double-click 'Start Ironmon.bat'.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SetupError as e:
        say(f"\nSetup stopped: {e}")
        sys.exit(1)
