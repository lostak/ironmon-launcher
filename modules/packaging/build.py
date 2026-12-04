"""Builds a clean, portable copy of the Ironmon app that can be shared.

  python build.py [--out DIR] [--zip] [--slim] [--scrub TEXT ...] [--verbose]

The result (default: modules/packaging/dist/Ironmon) holds the launcher and the modules' code, licenses and
third-party notices, and by default (the full build, see bundle.py) everything needed to run it: Python with
tkinter, a jlinked Java runtime, BizHawk, the Ironmon Tracker, the randomizer and app-local Visual C++ runtime
DLLs, all from the hash-checked archives in cache/ (run pin.py once). Nothing has to be installed. --slim leaves
those out; its first-run setup then fetches them from their official pages instead. It never contains:
  - anything under ROM\\, or any ROM, save, savestate, patch or log file (checked by extension AND by ROM header);
  - the launcher's data folder (attempt log, seeds, settings, events, theme, window profile, backups);
  - the live BizHawk, Ironmon-Tracker, Randomizer, Java, Settings (the full build unpacks fresh pinned copies);
  - module working folders (runtime, _src, sources, validation, cache) and progress notes.
Every text file is scrubbed of this PC's install path and home folder, and the build fails if the user name,
home folder or any personal-log file name is still found. Reads the live install only; writes only to --out.
"""
import bundle
import argparse, datetime as dt, fnmatch, getpass, hashlib, json, os, re, shutil, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))            # the install this module sits in (read only)
PAYLOAD = os.path.join(HERE, "payload")
MARKER = ".ironmon-build"                                 # marks a folder this script made (safe to replace)
PLACEHOLDER = "<install folder>"

# what to take from the live install
LAUNCHER_SKIP_DIRS = {"data", "__pycache__"}
LAUNCHER_SKIP_FILES = {"PROGRESS.md", "REQUESTS.md"}
MODULE_SKIP = {"packaging"}                               # this module ships only its payload
MODULE_SKIP_DIRS = {"runtime", "_src", "sources", "validation", "cache", "dist", "__pycache__", ".pytest_cache", "seedwork"}
MODULE_SKIP_FILES = {"PROGRESS.md", "gen12_bridge_config.lua"}
NEVER_TOP = {"ROM", "BizHawk", "Ironmon-Tracker", "Randomizer", "Settings", "Java"}

DENY_EXT = {".gba", ".gb", ".gbc", ".nds", ".sav", ".srm", ".sa1", ".state", ".bps", ".ips", ".ups", ".log",
            ".pyc", ".pyo", ".zip", ".7z", ".exe", ".dll", ".jar", ".tmp", ".bak", ".part"}
# BizHawk saves: X.SaveRAM, X.SaveRAM.bak, X.SaveRAM.previous[-date], X.AutoSaveRAM.SaveRAM, X.mGBA.QuickSave1.State
SAVE_RE = re.compile(r"\.(auto)?saveram(\.|$)|\.state(\.|$)|quicksave\d", re.I)
DENY_NAMES = {"attempts.json", "state.json", "ui_theme.json", "events.jsonl", "Settings.ini", "launcher.log",
              "gb_session.lua", "bizhawk_commands.txt", "desktop.ini", "Thumbs.db"}
TEXT_EXT = {".py", ".pyw", ".lua", ".json", ".md", ".txt", ".html", ".css", ".js", ".bat", ".cmd", ".rnqs", ".ini", ".csv"}


class BuildError(Exception):
    pass


def read_bytes(p):
    with open(p, "rb") as f:
        return f.read()


def write_text(p, text, newline=None):
    with open(p, "w", encoding="utf-8", newline=newline) as f:
        f.write(text)


def write_json(p, obj):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)


# ---------------------------------------------------------------- checks (also used by the tests)
def rom_header(data):
    """Name of the console if these bytes look like the start of a ROM, else None."""
    if len(data) >= 0x108 and data[0x104:0x108] == b"\xce\xed\x66\x66":
        return "Game Boy"
    if len(data) >= 0x08 and data[0x04:0x08] == b"\x24\xff\xae\x51":
        return "GBA"
    if len(data) >= 0x0C0 and data[0x0C0:0x0C4] == b"\x24\xff\xae\x51":
        return "NDS"
    return None


def personal_terms(extra=()):
    """Strings that must not appear in the build: this PC's user name and home folder (both slash styles)."""
    terms = set(t for t in extra if t)
    user = os.environ.get("USERNAME") or getpass.getuser()
    home = os.path.expanduser("~")
    if user and len(user) >= 3:
        terms.add(user)
    for p in {home, LIVE}:
        terms |= {p, p.replace("\\", "/"), p.replace("\\", "\\\\")}
    return sorted(terms, key=len, reverse=True)


def scrub_text(text, home=None, root=None):
    """Replaces the install path, then the home folder, in any slash style (case-insensitive)."""
    for path, repl in ((root or LIVE, PLACEHOLDER), (home or os.path.expanduser("~"), "%USERPROFILE%")):
        for form in {path, path.replace("\\", "/"), path.replace("\\", "\\\\")}:
            text = re.sub(re.escape(form), lambda m: repl, text, flags=re.I)
    return text


def excluded(rel):
    """Why a relative path must never ship, or None."""
    parts = rel.replace("\\", "/").split("/")
    name = parts[-1]
    if parts[0] in NEVER_TOP:
        return f"{parts[0]}\\ is never shipped"
    if os.path.splitext(name)[1].lower() in DENY_EXT:
        return "ROM/save/patch/log/binary extension"
    if SAVE_RE.search(name):
        return "emulator save (SaveRAM, a moved-aside .previous copy, or a savestate)"
    if name in DENY_NAMES:
        return "personal data file"
    if parts[0] == "Launcher" and len(parts) > 1 and parts[1] == "data":
        return "launcher data folder"
    return None


def scan(dist, terms, allowed=None):
    """Problems in a finished build: forbidden files, ROM headers, personal strings. [] when clean.
    allowed: {relative path: sha256} of the bundled runtime files; those may be binaries, if unchanged."""
    allowed = allowed or {}
    problems = []
    lowered = [t.lower() for t in terms]
    for dirpath, _, files in os.walk(dist):
        for f in files:
            p = os.path.join(dirpath, f)
            rel = os.path.relpath(p, dist).replace("\\", "/")
            if rel == "ROM/README.txt":
                pass
            data = read_bytes(p)
            if rel in allowed:
                if hashlib.sha256(data).hexdigest() != allowed[rel]:
                    problems.append(f"{rel}: changed after it was bundled")
            elif excluded(rel) and rel != "ROM/README.txt" and not rel.startswith(("setup/", "LICENSES/")):
                problems.append(f"{rel}: {excluded(rel)}")
            kind = rom_header(data)
            if kind:
                problems.append(f"{rel}: looks like a {kind} ROM")
            low = data.lower()
            for t, tl in zip(terms, lowered):
                if tl.encode("utf-8") in low or tl.encode("utf-16-le") in low:
                    problems.append(f"{rel}: contains a personal string ({'path' if os.sep in t or '/' in t else 'user name'})")
                    break
    return problems


# ---------------------------------------------------------------- build
def copy_tree(src, dst, rel_base, skip_dirs, skip_files, log):
    for dirpath, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in skip_dirs and not d.startswith("."))
        for f in sorted(files):
            s = os.path.join(dirpath, f)
            rel = os.path.join(rel_base, os.path.relpath(s, src)).replace("\\", "/")
            why = excluded(rel) or ("dev notes" if f in skip_files else None)
            if why:
                log["skipped"].append(f"{rel}  ({why})")
                continue
            d = os.path.join(dst, *rel.split("/"))
            os.makedirs(os.path.dirname(d), exist_ok=True)
            if os.path.splitext(f)[1].lower() in TEXT_EXT:
                raw = read_bytes(s)
                try:
                    text = raw.decode("utf-8")
                except UnicodeDecodeError:
                    shutil.copy2(s, d)
                else:
                    new = scrub_text(text)
                    if new != text:
                        log["scrubbed"].append(rel)
                    with open(d, "wb") as out:
                        out.write(new.encode("utf-8"))
                    shutil.copystat(s, d)
            else:
                shutil.copy2(s, d)
            log["copied"] += 1


SOURCE = {   # where the source code of each shipped binary is (GPL needs this for the randomizer and Java)
    "bizhawk": "https://github.com/TASEmulators/BizHawk/tree/2.10",
    "tracker": "https://github.com/besteon/Ironmon-Tracker/tree/v9.4.0",
    "randomizer": "https://github.com/Ajarmar/universal-pokemon-randomizer-zx/tree/v4.6.1",
    "java": "https://github.com/adoptium/jdk21u/tree/jdk-21.0.13.1+2",
    "python": "https://github.com/python/cpython/tree/v3.14.6",
}


def notices(deps, app_copyright="Copyright (c) 2026 lostak", full=False):
    lines = ["# Licenses and third-party software", "",
             "## This app", "",
             f"The launcher and its modules are under the MIT License, {app_copyright}. The full text is in LICENSE",
             "next to this file. That license covers this app's own code only; the tools and data below keep their own",
             "licenses.", "",
             "# Third-party software and data", "",
             "This app is a launcher and tracker around other people's work."]
    if full:
        lines += ["This download includes each tool below, unpacked from its official release archive after a",
                  "SHA-256 check against setup/deps.json (Java is a smaller runtime made from the official JDK with its",
                  "jlink tool). Their licenses are in LICENSES/ and inside each tool's folder.", ""]
    else:
        lines += ["Nothing listed here is bundled in the download: setup/first_run.py fetches each tool from its",
                  "official release page and checks its SHA-256 against setup/deps.json before unpacking it. Their",
                  "licenses are in LICENSES/ and travel with them.", ""]
    lic = {"bizhawk": "LICENSES/BizHawk-LICENSE.txt", "tracker": "LICENSES/Ironmon-Tracker-LICENSE.txt",
           "randomizer": "LICENSES/Randomizer-ZX-LICENSE.txt", "java": "Java/legal/ (shipped inside the Temurin archive)",
           "python": "Python/LICENSE.txt"}
    for c in deps:
        if c.get("build_tool") or (c.get("bundle_only") and not full):
            continue
        lines += [f"## {c['name']} {c['version']}", "",
                  f"- Home: {c['homepage']}",
                  f"- License: {c['license']} (text: {lic.get(c['id'], 'see home page')})",
                  f"- {'Unpacked from' if full else 'Fetched from'}: {c['url']}",
                  f"- SHA-256: `{c['sha256']}` ({c['hash_source']})",
                  f"- Installed to: `{c['dest']}\\`" + ("" if full else
                      " (only if Java 17+ isn't installed already)" if c.get("optional") else ""),
                  f"- Source code: {SOURCE.get(c['id'], c['homepage'])}",
                  f"- Why: {c['why']}", ""]
    if full:
        jdk = next((c for c in deps if c["id"] == "jdk"), None)
        lines += ["## Java runtime details", "",
                  "`Java\\` is not the Temurin JRE archive itself: it is made at build time with `jlink` from "
                  + (f"Eclipse Temurin JDK {jdk['version']} (SHA-256 `{jdk['sha256']}`)" if jdk else "the Temurin JDK")
                  + f", keeping only the modules the randomizer needs ({', '.join(bundle.JAVA_MODULES)}). "
                  "Its license and notices are in `Java\\legal\\`.", "",
                  "## Microsoft Visual C++ runtime", "",
                  "`BizHawk\\` and `BizHawk\\dll\\` hold " + ", ".join(bundle.VC_RUNTIME) + ", copied from the Temurin",
                  "runtime (which ships them under Microsoft's redistribution terms for the Visual C++ runtime), so BizHawk",
                  "runs without installing the Visual C++ Redistributable. Copyright Microsoft Corporation.", ""]
    lines += ["## Game data and research", "",
              "- Gen 1/2 memory addresses and structure layouts come from the pret disassemblies (pokered, pokeyellow,",
              "  pokegold, pokecrystal; https://github.com/pret). Only addresses and names were extracted.",
              "- Ironmon rules and randomizer settings strings follow the community's published Ironmon rulesets",
              "  (https://gist.github.com/valiant-code and the Ironmon community gists, including UTDZac's).",
              "- The Ironmon challenge was created by iateyourpie.", "",
              "## Not included, ever", "",
              "No game ROMs, BIOS files, saves or patched ROMs are included or downloaded. You supply your own ROMs.",
              "Pokemon is a trademark of Nintendo, Creatures Inc. and GAME FREAK inc.; this project is unofficial and",
              "not affiliated with them.", ""]
    return "\n".join(lines)


def prepare_out(out):
    real_out, real_live = os.path.realpath(out), os.path.realpath(LIVE)
    allowed = os.path.realpath(os.path.join(HERE, "dist"))
    if real_out == real_live or (real_out.startswith(real_live + os.sep) and not real_out.startswith(allowed + os.sep)):
        raise BuildError("--out must be outside the live install (or under modules/packaging/dist).")
    if os.path.exists(out):
        if not os.path.exists(os.path.join(out, MARKER)):
            raise BuildError(f"{out} exists and wasn't made by this script; not touching it.")
        shutil.rmtree(out)
    os.makedirs(out)
    write_text(os.path.join(out, MARKER), "made by modules/packaging/build.py; safe to delete\n")


def build(out, extra_scrub=(), make_zip=False, quiet=False, full=True):
    out = os.path.abspath(out)
    prepare_out(out)
    log = {"copied": 0, "skipped": [], "scrubbed": []}

    copy_tree(os.path.join(LIVE, "Launcher"), out, "Launcher", LAUNCHER_SKIP_DIRS, LAUNCHER_SKIP_FILES, log)
    mods = os.path.join(LIVE, "modules")
    for m in sorted(os.listdir(mods)):
        if m in MODULE_SKIP or not os.path.isdir(os.path.join(mods, m)):
            continue
        copy_tree(os.path.join(mods, m), out, f"modules/{m}", MODULE_SKIP_DIRS, MODULE_SKIP_FILES, log)
    # the Help tab reads docs/index.json and docs/pages/*.md from the install root (Launcher/app/server.py DOCS_DIR)
    docs = os.path.join(LIVE, "docs")
    if not os.path.exists(os.path.join(docs, "index.json")):
        raise BuildError("docs/index.json is missing; run python docs/build_docs.py so the Help tab has its pages.")
    copy_tree(docs, out, "docs", MODULE_SKIP_DIRS, MODULE_SKIP_FILES, log)

    # payload: setup, licenses, launch scripts, readme
    for dirpath, _, files in os.walk(PAYLOAD):
        for f in files:
            if f.endswith((".pyc",)) or "__pycache__" in dirpath or f in ("installed.json", "shortcuts.json") or "downloads" in dirpath:
                continue
            s = os.path.join(dirpath, f)
            d = os.path.join(out, os.path.relpath(s, PAYLOAD))
            os.makedirs(os.path.dirname(d), exist_ok=True)
            if f.lower().endswith((".bat", ".txt")):          # Notepad and cmd want CRLF
                text = read_bytes(s).decode("utf-8").replace("\r\n", "\n").replace("\n", "\r\n")
                write_text(d, text, newline="")
            else:
                shutil.copy2(s, d)
            log["copied"] += 1
    # the app's own license (repo root LICENSE) goes in as-is, and its copyright line is quoted in the notices
    lic_src = os.path.join(LIVE, "LICENSE")
    if not os.path.exists(lic_src):
        raise BuildError("LICENSE is missing at the install root; the app's own license must ship with the build.")
    lic_text = read_bytes(lic_src).decode("utf-8")
    write_text(os.path.join(out, "LICENSE"), lic_text.replace("\r\n", "\n"), newline="\r\n")
    app_copyright = next((ln.strip() for ln in lic_text.splitlines() if ln.strip().lower().startswith("copyright")),
                         "see LICENSE")
    deps = json.loads(read_bytes(os.path.join(HERE, "deps.json")))
    for c in deps["components"]:                       # the cross-check results are about this PC; not shipped
        c.pop("crosscheck", None)
    write_json(os.path.join(out, "setup", "deps.json"), deps)
    write_text(os.path.join(out, "THIRD_PARTY_NOTICES.md"), notices(deps["components"], app_copyright, full))
    os.makedirs(os.path.join(out, "ROM"))
    write_text(os.path.join(out, "ROM", "README.txt"),
        "Put your own ROMs here. The launcher creates a folder per game and shows which file goes where.\n"
        "No ROMs are included with this app or downloaded by it.\n")

    allowed = {}
    if full:
        if not quiet:
            print("Bundling runtimes (full build):")
        try:
            b = bundle.bundle_all(out, deps["components"], log=(lambda *a: None) if quiet else print)
        except bundle.BundleError as e:
            raise BuildError(f"bundling failed: {e}")
        allowed = b["files"]

    terms = personal_terms(extra_scrub)
    problems = scan(out, terms, allowed)
    if problems:
        raise BuildError("the build isn't clean:\n  " + "\n  ".join(problems[:40]))

    files = []
    for dirpath, _, fs in os.walk(out):
        for f in fs:
            p = os.path.join(dirpath, f)
            rel = os.path.relpath(p, out).replace("\\", "/")
            if rel in (MARKER, "MANIFEST.sha256"):
                continue
            files.append((rel, hashlib.sha256(read_bytes(p)).hexdigest(), os.path.getsize(p)))
    files.sort()
    with open(os.path.join(out, "MANIFEST.sha256"), "w", encoding="utf-8", newline="\n") as f:
        f.writelines(f"{h} *{rel}\n" for rel, h, _ in files)
    info = {"built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "files": len(files) + 1,
            "bytes": sum(s for _, _, s in files),
            "components": {c["id"]: c["version"] for c in deps["components"] if not c.get("build_tool")},
            "full": full,
            "modules": sorted(m for m in os.listdir(os.path.join(out, "modules")))}
    write_json(os.path.join(out, "BUILD_INFO.json"), info)

    zpath = None
    if make_zip:
        zpath = out.rstrip("\\/") + ".zip"
        if os.path.exists(zpath):
            os.remove(zpath)
        top = os.path.basename(out.rstrip("\\/"))
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for dirpath, _, fs in os.walk(out):
                for f in sorted(fs):
                    p = os.path.join(dirpath, f)
                    rel = os.path.relpath(p, out).replace("\\", "/")
                    if rel != MARKER:
                        z.write(p, f"{top}/{rel}")
            z.writestr(f"{top}/ROM/", "")
    if not quiet:
        print(f"Built {out}: {len(files) + 1} files, {info['bytes'] / 1e6:.2f} MB; "
              f"{len(log['skipped'])} skipped, {len(log['scrubbed'])} scrubbed of local paths. Scan: clean.")
        if zpath:
            print(f"Zip: {zpath} ({os.path.getsize(zpath) / 1e6:.2f} MB)")
    return {"out": out, "zip": zpath, "log": log, "info": info}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join(HERE, "dist", "Ironmon"))
    ap.add_argument("--zip", action="store_true", help="also write <out>.zip")
    ap.add_argument("--slim", action="store_true", help="leave the runtimes out (first-run setup downloads them)")
    ap.add_argument("--scrub", action="append", default=[], help="another string that must not appear (e.g. your real name)")
    ap.add_argument("--verbose", action="store_true", help="list skipped and scrubbed files")
    a = ap.parse_args(argv)
    try:
        r = build(a.out, a.scrub, a.zip, full=not a.slim)
    except BuildError as e:
        sys.exit(f"Build failed: {e}")
    if a.verbose:
        print("\nSkipped:\n  " + "\n  ".join(r["log"]["skipped"]))
        print("\nScrubbed:\n  " + "\n  ".join(r["log"]["scrubbed"]))


if __name__ == "__main__":
    main()
