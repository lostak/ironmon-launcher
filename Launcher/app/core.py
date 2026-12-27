"""Paths, ROM detection, seed building and launching BizHawk."""
import hashlib
import json
import locale
import os
import shutil
import struct
import subprocess
import sys
import threading
import time

from . import catalog, skins

APP_DIR = os.path.dirname(os.path.abspath(__file__))
LAUNCHER = os.path.dirname(APP_DIR)
ROOT = os.path.dirname(LAUNCHER)                      # C:\Users\<you>\Ironmon
BIZHAWK = os.path.join(ROOT, "BizHawk")
EMUHAWK = os.path.join(BIZHAWK, "EmuHawk.exe")
TRACKER = os.path.join(ROOT, "Ironmon-Tracker")
TRACKER_LUA = os.path.join(TRACKER, "Ironmon-Tracker.lua")
TRACKER_SETTINGS = os.path.join(TRACKER, "Settings.ini")
TRACKER_PROFILES = os.path.join(TRACKER, "ironmon_tracker", "NewRunProfiles.json")
TRACKER_EXT_DIR = os.path.join(TRACKER, "extensions")
JAR = os.path.join(ROOT, "Randomizer", "PokeRandoZX.jar")
ROMS = os.path.join(ROOT, "ROM")
DATA = os.path.join(LAUNCHER, "data")
CACHE = os.path.join(DATA, "cache")
SEEDS = os.path.join(DATA, "seeds")
SETTINGS_DIR = os.path.join(DATA, "settings")
EVENTS_DIR = os.path.join(DATA, "events")
STATE_FILE = os.path.join(DATA, "state.json")
RUNS = os.path.join(DATA, "runs")  # per-attempt seed logs and death screenshots
EXT_SRC = os.path.join(LAUNCHER, "lua", "LauncherBridge.lua")
TRACKER_EVENTS = os.path.join(EVENTS_DIR, "tracker.jsonl")
GB_EVENTS = os.path.join(EVENTS_DIR, "gb.jsonl")
LAUNCHER_SCRIPT = os.path.join(LAUNCHER, "ironmon_launcher.pyw")

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
# How the launcher reads what Java, tasklist and the like print: the system's code page (cp1252 on most Windows PCs),
# and a byte that isn't in it becomes U+FFFD instead of a UnicodeDecodeError that loses the whole output (#25).
TOOL_TEXT = {"encoding": getattr(locale, "getencoding", locale.getpreferredencoding)() or "utf-8", "errors": "replace"}

for d in (DATA, CACHE, SEEDS, SETTINGS_DIR, EVENTS_DIR, RUNS):
    os.makedirs(d, exist_ok=True)

_lock = threading.Lock()


class LaunchError(Exception):
    pass


# ---------------------------------------------------------------- small helpers
def load_json(path, default, valid=None, recover=None):
    """The JSON in `path`, or `default` when the file is missing or can't be read.

    A launcher data file that exists but is damaged (not JSON, or failing `valid`) is never silently overwritten by
    the next save: it is renamed to "<name>.broken-<time>.json" next to it and noted in data/launcher.log. Then
    `recover()` is asked for a replacement (e.g. the attempt log's latest backup); its result is used if not None."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        if valid is None or valid(data):
            return data
        reason = "it has the wrong shape"
    except OSError:
        return default
    except ValueError as e:  # not JSON, or not UTF-8
        reason = f"it isn't valid JSON ({str(e)[:80]})"
    kept = keep_broken(path)
    _log(f"{os.path.basename(path)} couldn't be read: {reason}. "
         + (f"Kept it as {os.path.basename(kept)}." if kept else "Left it in place."))
    if recover is not None:
        try:
            got = recover()
        except Exception:
            note_error(f"load_json recover {os.path.basename(path)}")
            got = None
        if got is not None:
            return got
    return default


def keep_broken(path):
    """Renames a damaged data file to "<name>.broken-YYYYMMDD-HHMMSS<ext>" so nothing overwrites it. Only the
    launcher's own data files are moved (not caches, which are rebuilt, nor the Tracker's or a module's files).
    Returns the new path, or None when the file was left where it is."""
    full, data, cache = os.path.abspath(path), os.path.abspath(DATA), os.path.abspath(CACHE)
    try:
        if os.path.commonpath([full, data]) != data or os.path.commonpath([full, cache]) == cache:
            return None
    except ValueError:  # another drive (Windows)
        return None
    stem, ext = os.path.splitext(full)
    dest = f"{stem}.broken-{time.strftime('%Y%m%d-%H%M%S')}{ext}"
    n = 1
    while os.path.exists(dest):
        n += 1
        dest = f"{stem}.broken-{time.strftime('%Y%m%d-%H%M%S')}-{n}{ext}"
    try:
        os.replace(full, dest)
        return dest
    except OSError:  # another thread set it aside first, or it's locked: the next load tries again
        return None


def save_json(path, data):
    """Writes the whole file to a temp copy, flushed to disk, then swaps it in: a crash or power cut mid-save leaves
    the old file or the new one, never an empty or half-written one."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    for i in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:   # Windows: antivirus or a reader has the old file open for a moment
            if i == 4:
                raise
            time.sleep(0.1)


def load_store(path, default, valid=lambda d: isinstance(d, dict)):
    """load_json for the small files the player fills in (picks, controls, custom setups, friends...). A damaged one is
    kept aside, and what it held at the last good nightly snapshot is put back in its place."""
    def from_nightly():
        from . import backup
        got, when = backup.nightly_json(os.path.basename(path), valid)
        if got is not None:
            save_json(path, got)
            _log(f"{os.path.basename(path)} was put back from the snapshot of {when}.")
        return got
    return load_json(path, default, valid=valid, recover=from_nightly)


def state():
    return load_store(STATE_FILE, {"profiles": {}, "last": None},
                     valid=lambda d: isinstance(d, dict) and isinstance(d.get("profiles", {}), dict))


def save_state(s):
    save_json(STATE_FILE, s)


def note_rolls(rolls):
    """Keeps state.json in step with seeds the tracker made itself (J+K+Enter in game): {profile: (attempt, seed)}.
    Only moves forward, so it never undoes a launcher roll or a reset."""
    s = state()
    changed = False
    for pid, (n, seed) in rolls.items():
        p = s["profiles"].get(pid)
        if p is None or n < (p.get("attempt") or 0):
            continue
        if p.get("attempt") != n or (seed and p.get("seed") != seed):
            p["attempt"] = n
            if seed:
                p["seed"] = str(seed)
            changed = True
    if changed:
        save_state(s)


def java_path():
    """The portable Java setup installs (Ironmon\\Java), else romtools' search (PATH, then the usual install folders)."""
    portable = os.path.join(ROOT, "Java", "bin", "java.exe")
    if os.path.exists(portable):
        return portable
    rt = romtools()
    return rt.ready.find_java() if rt else shutil.which("java")


def console_python():
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        alt = exe[:-len("pythonw.exe")] + "python.exe"
        if os.path.exists(alt):
            return alt
    return exe


def bizhawk_running():
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq EmuHawk.exe", "/NH"], capture_output=True,
                             **TOOL_TEXT, creationflags=NO_WINDOW).stdout
        return "EmuHawk.exe" in out
    except OSError:
        return False


def close_bizhawk():
    """Asks BizHawk to close normally (like clicking X), so the game's save RAM is flushed."""
    # A BizHawk that's still loading a ROM or the tracker can ignore the first close request, so ask again every 2 s
    # for up to 20 s (QA round 12). Never forced: a hard kill would lose the in-game save.
    for i in range(80):
        if i % 8 == 0:
            subprocess.run(["taskkill", "/IM", "EmuHawk.exe"], capture_output=True, creationflags=NO_WINDOW)
        if not bizhawk_running():
            return True
        time.sleep(0.25)
    return False


# ---------------------------------------------------------------- ROMs
def game_folder(game_id):
    return os.path.join(ROMS, catalog.GAME[game_id]["name"])


README_MARK = "(Written by the Ironmon launcher; it rewrites this file, so notes of your own go in another file.)"
# the notes older launchers left in each folder: replaced by README.txt (only while they're still the launcher's text)
OLD_NOTES = {"PUT_ROM_HERE.txt": "Put your own Pokemon ", "PUT_EMERALD_ROM_HERE.txt": "Put your own dumped Pokemon Emerald"}


def known_roms(game_id):
    """The clean dumps modules/romtools accepts for a game: [(name, version label, sha1)] (empty without romtools)."""
    try:
        with open(os.path.join(ROOT, "modules", "romtools", "romtools", "data", "known_roms.json"), encoding="utf-8") as f:
            roms = json.load(f).get("roms") or []
    except (OSError, ValueError, AttributeError):
        return []
    return [(r["name"], r.get("label", ""), r.get("sha1", "")) for r in roms if r.get("game") == game_id]


# The patch files each game's modes ask for (QA round 18 D1); a game not listed needs none. They go next to the ROM
# (or in the drop folder, which copies them over too). File names are the releases' own (modules/rulesets manifest).
ROM_PATCHES = {
    "emerald": ["Super Kaizo: the Emerald Smart AI patch, Emerald.US.All.Trainers.Have.Smart.AI.ips"],
    "firered": ["Super Kaizo: the Smart AI patch for your ROM's version, v1.0 or v1.1 (the Play tab says which):",
                "  Fire.Red.US.v1.0.All.Trainers.Have.Smart.AI.ips or Fire.Red.US.v1.1.All.Trainers.Have.Smart.AI.ips",
                "  (from the Smart AI release, or the Faster FireRed Super Kaizo v1.1 release)"],
    "leafgreen": ["Super Kaizo: the Smart AI patch for your ROM's version, v1.0 or v1.1 (the Play tab says which):",
                  "  Leaf.Green.US.v1.0.All.Trainers.Have.Smart.AI.ips or Leaf.Green.US.v1.1.All.Trainers.Have.Smart.AI.ips",
                  "  (from the Smart AI release, or the Faster FireRed Super Kaizo v1.1 release)"],
    "crystal": ["Every mode: the Pseudo-Fluctuating growth patch (.bps), so Pokemon can't evolve into legendaries"],
}


def rom_readme(game_id, drop=False):
    """README.txt for a game's ROM folder (drop=True: the OneDrive drop folder the launcher copies from)."""
    g = catalog.GAME[game_id]
    exts = " or ".join(g["exts"])
    lines = [f"Pokemon {g['name']}: put your own clean, unmodified ROM here.", ""]
    if drop:
        lines += [f"Drop the ROM ({exts}, or a .zip holding one) in this folder. When the launcher starts it checks",
                  f"it and copies a clean one into the launcher's own Ironmon\\ROM\\{g['name']} folder. The file here",
                  "is never moved, changed or deleted. Patch files (.ips, .bps) dropped here are copied too.", ""]
    else:
        lines += [f"Any file name works ({exts}). The launcher never changes this file: every seed is built from",
                  "a copy.", ""]
    if ROM_PATCHES.get(game_id):
        lines.append("Patches (put the file in this folder too; any file name works):")
        lines += ["  - " + ROM_PATCHES[game_id][0]] + ["    " + x.strip() for x in ROM_PATCHES[game_id][1:]]
        lines.append("")
    else:
        lines += ["No patches needed for this game.", ""]
    known = known_roms(game_id)
    if known:
        lines.append("The versions that work (a good dump, checked by its SHA-1):")
        lines += [f"  - {name}  (v{label})  SHA-1 {sha1}" for name, label, sha1 in known]
        lines.append("")
    lines += ["Not these: ROM hacks, translations, other regions, or a ROM that's already been patched or",
              "randomized. The Play tab says if a mode needs one particular version.", "", README_MARK, ""]
    return "\n".join(lines)


def _write_readme(folder, text):
    path = os.path.join(folder, "README.txt")
    try:
        with open(path, encoding="utf-8") as f:
            old = f.read()
        if old == text or README_MARK not in old:
            return   # current already, or the player's own file: leave it
    except OSError:
        pass
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:   # Notepad-friendly
        f.write(text)


def ensure_rom_folders():
    """An empty folder for every game the launcher supports, each with a README.txt saying which ROM goes there:
    under ROM\\, and in the OneDrive drop folder (DROP_ROMS) when there is one. Never touches a ROM."""
    drops = (os.path.isdir(os.path.dirname(DROP_ROMS))
             and os.path.normcase(os.path.abspath(DROP_ROMS)) != os.path.normcase(os.path.abspath(ROMS)))
    for g in catalog.GAMES:
        targets = [(game_folder(g["id"]), False)] + ([(os.path.join(DROP_ROMS, g["name"]), True)] if drops else [])
        for folder, drop in targets:
            try:
                os.makedirs(folder, exist_ok=True)
                _write_readme(folder, rom_readme(g["id"], drop))
                for name, start in OLD_NOTES.items():
                    old = os.path.join(folder, name)
                    if os.path.exists(old):
                        with open(old, encoding="utf-8", errors="replace") as f:
                            ours = f.read().startswith(start)
                        if ours:
                            os.remove(old)
            except OSError:
                note_error("core.ensure_rom_folders")
    try:  # ROM\Hacks and a folder per known hack (hacks.py)
        from . import hacks
        hacks.ensure_folders()
    except Exception:
        note_error("core.ensure_rom_folders hacks")


_romtools = None


_mods = None


def mods_lib():
    """modules/mods (ironmods): the user's ROM patch mods and tracker extensions, or None. One Library per
    process (it caches patch analysis)."""
    global _mods
    if _mods is None:
        try:
            path = os.path.join(ROOT, "modules", "mods")
            if path not in sys.path:
                sys.path.insert(0, path)
            import ironmods
            _mods = ironmods.Library()
        except Exception:
            _mods = False
    return _mods or None


def enabled_rom_mods(game_id):
    """ROM patch mods switched on for this game ([] when there are none or the module isn't there)."""
    lib = mods_lib()
    if not lib:
        return []
    try:
        return [m for m in lib.list(kind="rom_patch", game=game_id) if m.get("enabled")]
    except Exception:
        return []


LOG_FILE = os.path.join(DATA, "launcher.log")
LOG_MAX = 1_000_000  # bytes: then launcher.log becomes launcher.log.1 (one old copy kept)
_noted = {}


def _log(msg):
    try:
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > LOG_MAX:
            os.replace(LOG_FILE, LOG_FILE + ".1")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def note_error(where):
    """Call inside an `except`: writes the traceback to data/launcher.log, at most once a minute per place, so a loop
    that keeps going (the window's timers) still leaves a trace instead of failing silently (REVIEW #14)."""
    import traceback
    now = time.time()
    if now - _noted.get(where, 0) < 60:
        return
    _noted[where] = now
    _log(f"{where}: " + traceback.format_exc().rstrip())


def sync_mods():
    """Installs/enables the tracker extensions switched on in the Mods tab (BizHawk is closed here)."""
    lib = mods_lib()
    if not lib:
        return None
    try:
        return lib.sync_tracker()
    except Exception as e:
        _log(f"mods sync: {e!r}")
        return None


def romtools():
    """modules/romtools (ROM hashes, safe patching, readiness), or None if it isn't there."""
    global _romtools
    if _romtools is None:
        try:
            path = os.path.join(ROOT, "modules", "romtools")
            if path not in sys.path:
                sys.path.insert(0, path)
            import romtools as rt
            _romtools = rt
        except Exception:
            _romtools = False
    return _romtools or None


ROMTOOLS_MISSING = ("The ROM tools module (modules\\romtools) is missing, so ROMs and patches can't be checked. "
                    "Reinstall the Ironmon folder or copy that module back.")


def require_romtools():
    """romtools does every ROM and patch check (clean-ROM hashes, revisions, safe patching): REVIEW #8."""
    rt = romtools()
    if not rt:
        raise LaunchError(ROMTOOLS_MISSING)
    return rt


def find_rom(game_id):
    """The user's ROM of this game (clean ROMs first, zips too), or None. romtools caches it by path, size and mtime."""
    hits = require_romtools().find_roms(game_folder(game_id), game_id)
    if not hits:
        return None
    # the best status first (clean, then patched...), and within it a plain ROM before a zip of the same game
    h = min(enumerate(hits), key=lambda ih: (hits[0].get("status") != ih[1].get("status"),
                                            ih[1]["path"].lower().endswith(".zip"), ih[0]))[1]
    return {"path": h["path"], "ok": bool(h.get("ok")), "version": h.get("version") or 0,
            "name": os.path.basename(h["path"]), "status": h.get("status"), "problems": h.get("problems") or []}


# ---------------------------------------------------------------- randomizer
def write_rnqs(path, settings_string):
    version = int(settings_string[:3])
    body = settings_string[3:].encode("ascii")
    data = struct.pack(">ii", version, len(body)) + body
    if not os.path.exists(path) or read_bytes(path) != data:
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    return path


RANDOMIZER_HEAPS = ("4608M", "2048M", "1024M")   # Java's memory for the randomizer: less, when a PC can't spare it
RANDOMIZER_TIMEOUT = 600                          # seconds: a seed takes under a minute; a hung Java is stopped

# (words in the randomizer's output, what went wrong, what to do), first match wins. Plain words for the errors players
# actually hit (2026-12-14: the bare last lines of a Java error told nobody what to do).
RANDOMIZER_PROBLEMS = (
    (("could not reserve enough space", "invalid maximum heap size", "too small initial heap",
      "error occurred during initialization of vm"),
     "Java couldn't set aside enough memory for it.",
     "Close other big programs (a browser with many tabs, OBS) and try again. If it keeps happening, your Java may be "
     "the 32-bit kind: install 64-bit Java 21 (Check setup\u2026 on the Play tab, then Get Java)."),
    (("outofmemoryerror", "java heap space"),
     "It ran out of memory.",
     "Close other big programs (a browser with many tabs, OBS) and try again."),
    (("unsupportedclassversionerror", "compiled by a more recent version"),
     "Your Java is too old for it.",
     "Install Java 21 (Check setup\u2026 on the Play tab, then Get Java), then try again."),
    (("unable to access jarfile", "invalid or corrupt jarfile", "no main manifest attribute", "zipexception",
      "classnotfoundexception", "noclassdeffounderror"),
     "Its file (Randomizer\\PokeRandoZX.jar) is missing or damaged.",
     "Run the Setup check (Check setup\u2026 on the Play tab) to get it back."),
    (("not enough space on the disk", "no space left on device", "disk full", "there is not enough space"),
     "The disk is full, so the new seed couldn't be written.",
     "Free some space on the drive the Ironmon folder is on, then try again."),
    (("being used by another process", "accessdeniedexception", "access is denied", "permission denied"),
     "Windows wouldn't let it write the new ROM.",
     "Another program has the file open, often OneDrive syncing or an antivirus scan. Wait a moment and try again; "
     "if it keeps happening, pause OneDrive or let your antivirus trust the Ironmon folder."),
    (("a fatal error has been detected by the java runtime", "hs_err_pid"),
     "Java crashed while making the seed.",
     "Try again. If it crashes every time, reinstall Java 21 (Check setup\u2026 on the Play tab, then Get Java)."),
    (("invalid settings", "settings file is not", "unsupported settings", "settings string is from"),
     "It didn't accept this ruleset's settings.",
     "Make sure the launcher is up to date (Updates on the Play tab), as its settings and its randomizer go together."),
    (("could not load rom", "unsupported rom", "invalid rom", "not a valid rom", "rom could not be", "unreadable rom",
      "error loading rom"),
     "It couldn't read the ROM.",
     "Run the Setup check (Check setup\u2026 on the Play tab): it says whether the ROM in this game's folder is a clean "
     "copy."),
)


def explain_randomizer(out):
    """(what went wrong, what to do) for the randomizer's output, or None for a failure without a known cause."""
    low = (out or "").lower()
    for words, what, fix in RANDOMIZER_PROBLEMS:
        if any(w in low for w in words):
            return what, fix
    return None


def _heap_problem(out):
    return explain_randomizer(out) == explain_randomizer("could not reserve enough space")


def randomizer_error(out, what=None, fix=None):
    """The LaunchError for a randomizer run that failed: what went wrong and what to do on the first line, then
    "Details:" and the output's last lines (the page shows those folded away)."""
    known = (what, fix) if what else explain_randomizer(out)
    tail = "\n".join((out or "").strip().splitlines()[-6:])
    head = f"The randomizer failed. {known[0]} {known[1]}" if known else \
        "The randomizer failed, and it didn't say why. Try again; if it happens every time, Copy report in the " \
        "Setup check (Check setup\u2026 on the Play tab) and ask for help with it and the details below."
    return LaunchError(head + (f"\nDetails:\n{tail}" if tail else ""))


def run_randomizer(settings_path, rom_in, rom_out, log=True):
    java = java_path()
    if not java:
        raise LaunchError("Java wasn't found. Restart your PC once after installing Java, then try again.")
    if os.path.exists(rom_out):
        try:
            os.remove(rom_out)
        except OSError as e:
            p = RANDOMIZER_PROBLEMS[5]
            raise randomizer_error(f"{os.path.basename(rom_out)}: {e}", p[1], p[2])
    out = ""
    for heap in RANDOMIZER_HEAPS:
        cmd = [java, f"-Xmx{heap}", "-jar", JAR, "cli", "-s", settings_path, "-i", rom_in, "-o", rom_out]
        if log:
            cmd.append("-l")
        try:
            p = subprocess.run(cmd, capture_output=True, **TOOL_TEXT, creationflags=NO_WINDOW, cwd=os.path.dirname(JAR),
                               timeout=RANDOMIZER_TIMEOUT)
        except subprocess.TimeoutExpired as e:
            raise randomizer_error(str(e.output or ""), f"It didn't finish in {RANDOMIZER_TIMEOUT // 60} minutes, so it "
                                   "was stopped.", "A seed usually takes under a minute: close other big programs and "
                                   "try again.")
        except OSError as e:
            raise randomizer_error(str(e), "Java couldn't be started.",
                                   "Reinstall Java 21 (Check setup\u2026 on the Play tab, then Get Java), then try again.")
        out = (p.stdout or "") + (p.stderr or "")
        if "Randomized successfully" in out and os.path.exists(rom_out):
            if heap != RANDOMIZER_HEAPS[0]:
                _log(f"Randomizer: ran with -Xmx{heap}; Java couldn't reserve more memory on this PC.")
            return
        if not _heap_problem(out):
            break
        _log(f"Randomizer: Java couldn't reserve -Xmx{heap}; trying with less memory.")
    raise randomizer_error(out)


def read_seed(log_path):
    try:
        with open(log_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("Random Seed:"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return None


def file_key(*parts):
    h = hashlib.sha1()
    for p in parts:
        h.update(p if isinstance(p, bytes) else str(p).encode())
    return h.hexdigest()[:8]


def _romtools_patch_id(game_id, kind):
    """Launcher patch kind -> romtools patch id prefix."""
    if kind == "smart_ai":
        return ("smart_ai_emerald",) if game_id == "emerald" else ("smart_ai_frlg", "faster_firered_super_kaizo")
    if kind == "pseudo_fluct":
        return ("pseudo_fluct_crystal",) if game_id == "crystal" else ("pseudo_fluct_gen1",)
    return (kind,)


def write_atomic(path, data):
    """Writes a cached file so a power cut can never leave a half-written one behind."""
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    mark_cache(path)


def read_bytes(path):
    """A file's bytes, with the handle closed straight away (an open handle blocks renames on Windows)."""
    with open(path, "rb") as f:
        return f.read()


def write_text_atomic(path, text, newline=None):
    """A small text file written through a temp file, so a crash never leaves it half written (SAVES.md #7)."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline=newline) as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def mark_cache(path):
    """Records a finished cache file's size; cache_ok() trusts only files that match."""
    with open(path + ".ok", "w", encoding="utf-8") as f:
        f.write(str(os.path.getsize(path)))


def cache_ok(path):
    try:
        with open(path + ".ok", encoding="utf-8") as f:
            return os.path.getsize(path) == int(f.read().strip())
    except (OSError, ValueError):
        return False


def raw_rom(path, label):
    """A ROM that's still zipped (ROM\\Ruby\\*.zip) as a plain file the emulator, randomizer and Tracker can read:
    the ROM inside, unpacked once into the cache. A plain ROM comes back unchanged. Before 2026-12-07 an Original
    run copied the .zip itself, so the Tracker saw an unknown game ("This game is unsupported")."""
    if not path.lower().endswith(".zip"):
        return path
    import zipfile
    with zipfile.ZipFile(path) as z:
        inner = [n for n in z.namelist() if n.lower().endswith((".gba", ".gb", ".gbc"))]
        if len(inner) != 1:
            raise LaunchError(f"{os.path.basename(path)} should hold exactly one ROM. Unzip it into the folder instead.")
        data = z.read(inner[0])
    out = os.path.join(CACHE, f"{label} unzipped {file_key(data)}{os.path.splitext(inner[0])[1].lower()}")
    if not cache_ok(out):
        os.makedirs(CACHE, exist_ok=True)
        write_atomic(out, data)
        mark_cache(out)
    return out


def source_rom(game_id, rs_id, progress=lambda m: None):
    """Builds (once, cached) the ROM every seed for this game+ruleset is randomized from:
    vanilla ROM, plus any patches, plus the 60% level boost prerequisite step. Shared by every run of the pair."""
    rs_id = catalog.base_ruleset(rs_id)
    g = catalog.GAME[game_id]
    r = catalog.ruleset(game_id, rs_id)
    rom = find_rom(game_id)
    if not rom:
        raise LaunchError(f"No {g['name']} ROM found. Put yours in {game_folder(game_id)} (any file name works).")
    if not rom["ok"]:
        raise LaunchError(f"{rom['name']} doesn't look like Pokemon {g['name']}. Check the ROM in {game_folder(game_id)}.")
    path = raw_rom(rom["path"], g["name"])
    ext = os.path.splitext(path)[1].lower()
    if r.get("vanilla"):  # Original: the ROM exactly as it is (no ruleset patches, no ROM mods)
        return path
    mods = enabled_rom_mods(game_id)
    if not r["patches"] and not r["prereq"] and not mods:
        return path
    data = read_bytes(path)
    label = g["name"]
    rt = require_romtools()
    skip = set()
    if mods:
        try:
            skip = set(mods_lib().check(game_id, rs_id).get("skip_ruleset_patches") or [])
        except Exception:
            skip = set()
    if r["patches"]:
        # romtools checks the patch fits this exact ROM revision, verifies checksums and writes atomically
        for kind in r["patches"]:
            want = _romtools_patch_id(game_id, kind)
            if any(str(sk).startswith(want) for sk in skip):
                progress(f"Skipping the {catalog.PATCHES[kind]['label']}: an enabled mod already includes it")
                continue
            found = [c for c in rt.find_patches(game_folder(game_id), game_id) if c.get("ok") and
                     (c.get("patch_id") or "").startswith(want) and
                     any(t["game"] == game_id and t["version"] == rom["version"] for t in c.get("targets") or [])]
            if not found:
                info = catalog.PATCHES[kind]
                raise LaunchError(f"Missing the {info['label']} for your {g['name']} ROM. {info['why']} Put it in {game_folder(game_id)}.")
            out = os.path.join(CACHE, f"{label} {kind} {file_key(data, read_bytes(found[0]['path']))}{ext}")
            if not (os.path.exists(out) and rt.identify(out).get("status") == "patched"):
                progress(f"Applying {catalog.PATCHES[kind]['label']}")
                try:
                    rt.patch_rom(path, found[0]["path"], out)
                except rt.PatchError as e:
                    raise LaunchError(f"Couldn't apply {os.path.basename(found[0]['path'])}: {e}")
            path, data, label = out, read_bytes(out), f"{label} {kind}"
    if mods:
        # after the ruleset's patches, before the 60% prereq (modules/mods INTEGRATION.md)
        import ironmods
        progress("Applying mods")
        try:
            res = ironmods.build_rom(mods_lib(), game_id, rs_id, path, out_dir=os.path.join(CACHE, "mods"))
        except ironmods.ModsError as e:
            raise LaunchError(str(e))
        if res.get("changed"):
            progress("Applied mods: " + ", ".join(m["name"] for m in res.get("applied") or []))
            path = res["rom"]
            data, label = read_bytes(path), f"{label} mods"
        if r["prereq"] and res.get("skip_prereq"):
            return path  # the mod already holds the 60% prereq output: running it again doubles the boost
    if r["prereq"]:
        key = file_key(data, r["prereq"])
        out = os.path.join(CACHE, f"{label} 60 Source {key}{ext}")
        if not cache_ok(out):
            progress("Building the 60% level boost Source ROM (one time only)")
            rnqs = write_rnqs(os.path.join(SETTINGS_DIR, f"{g['name']} 60 Prereq.rnqs"), r["prereq"])
            stem, ext2 = os.path.splitext(out)
            partial = stem + " partial" + ext2
            run_randomizer(rnqs, path, partial, log=False)
            os.replace(partial, out)
            mark_cache(out)
        path = out
    return path


def settings_files(game_id, rs_id):
    r = catalog.ruleset(game_id, rs_id)
    name = catalog.file_stem(game_id, rs_id)
    if not r["steps"]:  # Original: nothing to randomize
        return []
    if len(r["steps"]) == 1:
        return [write_rnqs(os.path.join(SETTINGS_DIR, f"{name}.rnqs"), r["steps"][0])]
    return [write_rnqs(os.path.join(SETTINGS_DIR, f"{name} part {i + 1}.rnqs"), s) for i, s in enumerate(r["steps"])]


def current_rom(game_id, rs_id):
    g = catalog.GAME[game_id]
    name = catalog.file_stem(game_id, rs_id)
    if g["gen"] == 3:
        return os.path.join(TRACKER, f"{name} AutoRandomized.gba")
    ext = ".gbc" if g["family"] == "gsc" or game_id == "yellow" else ".gb"
    return os.path.join(SEEDS, f"{name} AutoRandomized{ext}")


def attempts_count(game_id, rs_id):
    g = catalog.GAME[game_id]
    pid = catalog.profile_id(game_id, rs_id)
    if g["gen"] == 3:
        try:
            with open(attempts_file(game_id, rs_id), encoding="utf-8", errors="replace") as f:
                return int(f.read().strip() or 0)
        except (OSError, ValueError):
            return 0
    return state()["profiles"].get(pid, {}).get("attempt", 0)


def reset_attempts(game_id, rs_id):
    """Starts the attempt count for one game + ruleset over at 0. Past attempts are archived, not deleted."""
    from . import attempts
    if bizhawk_running():
        raise LaunchError("Close BizHawk first: the tracker keeps its own copy of the attempt count while it's open.")
    old = attempts_count(game_id, rs_id)
    archived = attempts.archive_profile(catalog.profile_id(game_id, rs_id))
    g = catalog.GAME[game_id]
    if g["gen"] == 3:
        path = attempts_file(game_id, rs_id)
        if os.path.exists(path):
            shutil.copyfile(path, path + f".before-reset-{time.strftime('%Y%m%d-%H%M%S')}")
        write_text_atomic(path, "0")
    else:
        s = state()
        s["profiles"].setdefault(catalog.profile_id(game_id, rs_id), {})["attempt"] = 0
        save_state(s)
    s = state()
    s.setdefault("resets", []).append({"profile": catalog.profile_id(game_id, rs_id), "t": int(time.time()), "count": old})
    save_state(s)
    return {"previous": old, "archived": archived}


def run_file(stem, n, suffix):
    return os.path.join(RUNS, f"{stem} #{n} {suffix}")


def attempts_file(game_id, rs_id):
    return os.path.join(TRACKER, f"{catalog.file_stem(game_id, rs_id)} Attempts.txt")


def roll(game_id, rs_id, progress=lambda m: None, prebuilt=None):
    """Makes a brand new seed for this game+ruleset and counts it as a new attempt. Returns (rom, attempt).
    prebuilt = (rom bytes, seed log text): a seed someone shared (share.py), used as it is instead of randomizing."""
    with _lock:
        g = catalog.GAME[game_id]
        src = source_rom(game_id, rs_id, progress) if prebuilt is None else None
        steps = settings_files(game_id, rs_id) if prebuilt is None else []
        out = current_rom(game_id, rs_id)
        if os.path.exists(out):  # keep the last seed around, like the tracker does
            prev = out.replace("AutoRandomized", "PreviousAttempt")
            shutil.copyfile(out, prev)
            if os.path.exists(out + ".log"):
                shutil.copyfile(out + ".log", prev + ".log")
        if prebuilt is not None:  # a shared seed: exactly the ROM the friend played
            progress("Installing the shared seed")
            for stale in (out + ".log", out + ".part1.log"):
                if os.path.exists(stale):
                    os.replace(stale, stale + ".previous")
            write_atomic(out, prebuilt[0])
            if prebuilt[1]:
                write_text_atomic(out + ".log", prebuilt[1])
        elif not steps:  # Original: a fresh copy of the clean ROM (its own file, so its save is its own too)
            progress("Copying the original game")
            for stale in (out + ".log", out + ".part1.log"):
                if os.path.exists(stale):
                    os.replace(stale, stale + ".previous")
            write_atomic(out, read_bytes(src))
        else:
            progress("Randomizing a new seed")
        cur = src
        for i, rnqs in enumerate(steps):
            last = i == len(steps) - 1
            target = out if last else os.path.join(CACHE, f"step{i + 1}{os.path.splitext(out)[1]}")
            run_randomizer(rnqs, cur, target, log=True)
            if not last and os.path.exists(target + ".log"):
                shutil.move(target + ".log", out + f".part{i + 1}.log")
            cur = target
        n = attempts_count(game_id, rs_id) + 1
        pid = catalog.profile_id(game_id, rs_id)
        stem = catalog.file_stem(game_id, rs_id)
        for src_log, suffix in ((out + ".log", "seed.log"), (out + ".part1.log", "seed part1.log")):
            if os.path.exists(src_log):
                shutil.copyfile(src_log, run_file(stem, n, suffix))
        if g["gen"] == 3:
            write_text_atomic(attempts_file(game_id, rs_id), str(n))
        s = state()
        p = s["profiles"].setdefault(pid, {})
        p.update({"attempt": n, "rom": out, "seed": read_seed(out + ".log") or read_seed(out + ".part1.log")})
        save_state(s)
        from . import attempts  # local import to avoid a cycle
        attempts.record_roll(pid, n, p["seed"])
        return out, n


# ---------------------------------------------------------------- tracker (Gen 3) wiring
def ini_set(path, updates):
    """Sets keys in an ini file, keeping every other line as it was. updates = {section: {key: value}}"""
    lines = read_bytes(path).decode("utf-8-sig").splitlines() if os.path.exists(path) else []
    pending = {s: dict(kv) for s, kv in updates.items()}
    out, section = [], None

    def flush(sec):
        for k, v in pending.get(sec, {}).items():
            out.append(f"{k}={v}")
        pending.pop(sec, None)

    for line in lines:
        st = line.strip()
        if st.startswith("[") and st.endswith("]"):
            # drop trailing blank lines of the section before adding keys
            blanks = []
            while out and not out[-1].strip():
                blanks.append(out.pop())
            flush(section)
            out.extend(blanks)
            section = st[1:-1]
            out.append(line)
            continue
        if section in pending and "=" in line:
            k = line.split("=", 1)[0].strip()
            if k in pending[section]:
                out.append(f"{k}={pending[section].pop(k)}")
                continue
        out.append(line)
    blanks = []
    while out and not out[-1].strip():
        blanks.append(out.pop())
    flush(section)
    for sec in list(pending):
        out.append("")
        out.append(f"[{sec}]")
        flush(sec)
    out.extend(blanks)
    write_text_atomic(path, "\n".join(out) + "\n", newline="\r\n")


# The tracker's "Refocus emulator after load" runs `AppActivate(<rom>)` through os.execute: that's not a command, so
# Windows opens a console window with an error in it for ~0.5 s at every game start (live check 2026-12-04). The
# launcher gives the game the keyboard itself (Host.check_ready).
TRACKER_QUIET = {"Refocus_emulator_after_load": "false"}


def configure_tracker(game_id, rs_id, src, attempt=0):
    """Points the Ironmon Tracker's New Run (J+K+Enter) at this game+ruleset and enables the log bridge."""
    name = catalog.file_stem(game_id, rs_id)
    files = settings_files(game_id, rs_id)
    os.makedirs(TRACKER_EXT_DIR, exist_ok=True)
    shutil.copyfile(EXT_SRC, os.path.join(TRACKER_EXT_DIR, "LauncherBridge.lua"))
    bridge = {"extensions": {"LauncherBridge": "true"},
              "extconfig": {"LauncherBridge_EventsFile": TRACKER_EVENTS, "LauncherBridge_RunsDir": RUNS,
                            "LauncherBridge_SaveRamDir": os.path.join(BIZHAWK, "GBA", "SaveRAM"),
                            "LauncherBridge_CommandsFile": COMMANDS_FILE,
                            # an Original run tells the bridge who it is (below); a seeded one must not inherit it
                            "LauncherBridge_Profile": "", "LauncherBridge_Attempt": ""}}
    if not files:  # Original: no seeds to generate. New attempt comes from the launcher (fresh copy, blank save);
        # the run only ends when the whole party faints, not the lead.
        # The bridge can't work out an Original run itself: BizHawk names a clean ROM after its database entry
        # ("Pokemon - Emerald Version (USA, Europe)", not "... AutoRandomized"), and the tracker's settings file is
        # whatever seeded mode ran last, so it logged nothing at all (no lead, place or timeline). Tell it.
        bridge["extconfig"].update({"LauncherBridge_Profile": name, "LauncherBridge_Attempt": str(max(1, attempt))})
        ini_set(TRACKER_SETTINGS, {"tracker": {"Active_Profile": "", "Generate_ROM_each_time": "false", "Use_premade_ROMs": "false",
                                               "Game_Over_condition": "EntirePartyFaints", **TRACKER_QUIET},
                                   **bridge})
        return
    settings = files[0]
    profiles = load_json(TRACKER_PROFILES, {})
    guid = f"launcher-{catalog.profile_id(game_id, rs_id)}"
    for g, p in profiles.items():  # reuse a profile the tracker already has for these settings
        if os.path.splitext(os.path.basename((p.get("Paths") or {}).get("Settings", "")))[0] == name:
            guid = g
            break
    prof = profiles.get(guid, {})
    over = catalog.ruleset(game_id, rs_id).get("gameOver") or "LeadPokemonFaints"  # Custom picks its own
    prof.update({
        "GUID": guid, "Name": name, "Mode": "Generate",
        "GameVersion": prof.get("GameVersion", ""), "GameOverCondition": over,
        "AttemptsCount": attempts_count(game_id, rs_id), "LastUsedDate": int(time.time()),
    })
    paths = prof.setdefault("Paths", {})
    paths.update({"Settings": settings, "Jar": JAR, "Rom": src,
                  "Tdat": os.path.join(TRACKER, "tracker_notes", f"{name}.tdat")})
    profiles[guid] = prof
    write_text_atomic(TRACKER_PROFILES, json.dumps(profiles, separators=(",", ":")))

    os.makedirs(TRACKER_EXT_DIR, exist_ok=True)
    shutil.copyfile(EXT_SRC, os.path.join(TRACKER_EXT_DIR, "LauncherBridge.lua"))
    from . import bindings
    ini_set(TRACKER_SETTINGS, {
        "controls": {"Load_next_seed": bindings.tracker_combo(bindings.load())},  # the player's new-seed buttons
        "config": {"Randomizer_JAR": JAR, "Source_ROM": src, "Settings_File": settings},
        "tracker": {"Active_Profile": guid, "Generate_ROM_each_time": "true", "Use_premade_ROMs": "false",
                    "Game_Over_condition": over, **TRACKER_QUIET},
        "extensions": {"LauncherBridge": "true"},
        "extconfig": bridge["extconfig"],
    })


# ---------------------------------------------------------------- Gen 1/2 tracker wiring
def lua_str(s):
    """A Lua string literal for any text: backslash, quote, newlines and every other control character escaped."""
    out = []
    for ch in str(s):
        if ch in "\\\"":
            out.append("\\" + ch)
        elif ord(ch) < 32 or ord(ch) == 127:
            out.append("\\%03d" % ord(ch))
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


# ---------------------------------------------------------------- BizHawk controls
# The game buttons and speed keys are the player's (bindings.py, the Controls panel); defaults: WASD, K=A, J=B,
# U/O=L/R, Enter=Start, Space=Select.


COMMANDS_FILE = os.path.join(DATA, "bizhawk_commands.txt")
SPEED_FILE = os.path.join(DATA, "bizhawk_speed.txt")  # BizHawk's real speed, written by the Lua (next to the above)


def bizhawk_speed():
    """BizHawk's current speed in percent as its Lua last reported it (- and =, the menu, the buttons), or None."""
    try:
        with open(SPEED_FILE, encoding="utf-8") as f:
            pct = int(float(f.read().strip() or 0))
    except (OSError, ValueError):
        return None
    return pct if 1 <= pct <= 6400 else None


def send_bizhawk_command(cmd, arg=""):
    """Asks the script inside BizHawk to do something, e.g. "speed 200" or "screenshot". Read by LauncherBridge.lua
    (Gen 3) and gen12_launcher.lua (Gen 1/2), which both run each new id once."""
    # written in place on purpose: BizHawk's Lua may have it open (a rename over an open file fails on Windows);
    # the reader runs each new id once, so a torn write is just skipped
    with open(COMMANDS_FILE, "w", encoding="utf-8") as f:
        f.write(f"{time.time():.3f} {cmd} {arg}".strip() + chr(10))


BIZHAWK_LOOK = {"DispChromeMenuWindowed": False, "DispChromeStatusBarWindowed": False, "AcceptBackgroundInput": False,
                "SpeedPercent": 100,  # it had been left at 25%, which makes the game crawl
                # BizHawk's on-screen messages ("Rewind started" over the first frames of every game, "Speed 200%"):
                # the launcher shows the speed itself and nothing else should pop up over the game (QA W1, 2026-12-04)
                "DisplayMessages": False,
                # the menu bar is hidden, so an Alt press (Alt+Tab, a slip) can only "open" an invisible menu, and
                # with this on that pauses the game until Esc: another way a run looks frozen (2026-12-04)
                "PauseWhenMenuActivated": False}

# Tracker colours that match the launcher's default look (applied once; change it in the tracker's settings any time).
# Every colour comes from skins.py (REVIEW #13).
TRACKER_THEME = skins.tracker_theme(skins.merged(None))


UI_THEME_FILE = os.path.join(DATA, "ui_theme.json")


def ui_theme():
    try:
        with open(UI_THEME_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def ui_theme_css(skin):
    """CSS variables for the launcher page from a Game tab look (skins.page_css)."""
    return skins.page_css(skin)


def save_ui_theme(skin, only_if_changed=False):
    """Called when the user picks a look on the Game tab: the launcher page and the tracker follow it.
    only_if_changed: at startup, rewrite only when the look changed (e.g. a new default palette)."""
    css = ui_theme_css(skin)
    if only_if_changed and (ui_theme() or {}).get("css") == css:
        return
    tracker = skins.tracker_theme(skin)
    write_text_atomic(UI_THEME_FILE, json.dumps({"css": css, "tracker": tracker, "t": time.time()}, indent=1))
    s = state()
    s["trackerThemePending"] = True
    save_state(s)


def ensure_tracker_theme():
    """Gives the tracker the app's colours: once at first launch, and again after the look is changed."""
    s = state()
    if not os.path.exists(TRACKER_SETTINGS):
        return
    if s.get("trackerThemeApplied") and not s.get("trackerThemePending"):
        return
    theme = (ui_theme() or {}).get("tracker") or TRACKER_THEME
    ini_set(TRACKER_SETTINGS, {"theme": theme})
    s["trackerThemeApplied"] = True
    s["trackerThemePending"] = False
    save_state(s)


LUA_CONSOLE_TOOL = "BizHawk.Client.EmuHawk.LuaConsole"


def hide_lua_console(cfg):
    """BizHawk opens its Lua Console (it runs the tracker) as a window of its own, and the launcher only hides it a
    moment later: a flash every time a game starts (the owner, 2026-12-04). BizHawk puts a tool window where it was
    last saved if that corner is on a screen, so the console is saved at the bottom-right pixel of the screen: it
    opens all but one pixel off screen, under the taskbar, and the launcher's window hook hides it on its first
    frame. Showing BizHawk's own console from the Console tab moves it back into view."""
    from . import winutil
    tools = cfg.setdefault("CommonToolSettings", {})
    lua = tools.setdefault(LUA_CONSOLE_TOOL, {"Width": 1229, "Height": 634, "TopMost": False,
                                              "FloatingWindow": True, "AutoLoad": False})
    try:
        x, y = winutil.hidden_corner(int(lua.get("Width") or 1229), int(lua.get("Height") or 634))
    except Exception:
        note_error("core.hide_lua_console")
        return False
    want = {"_wndx": x, "_wndy": y, "SaveWindowPosition": True}
    if all(lua.get(k) == v for k, v in want.items()):
        return False
    lua.update(want)
    return True


GAME_SPOT = None   # (x, y) on screen where the launcher window docks the game: kept current by host.py


def park_main_window(cfg):
    """With the launcher window running, BizHawk's own window opens right where the Game tab will dock it, not
    wherever it was last: in the live check (2026-12-04) it showed for ~0.3-1 s at its old spot before snapping in,
    and BizHawk won't stay off screen (it pulls a window it resizes back onto the screen). The launcher's window
    hook then tucks it away until the frame places it. BizHawk saves the docked spot when it closes, so a BizHawk
    opened by hand still opens on screen. Returns True if the config changed."""
    if not GAME_SPOT:
        return False
    try:
        x, y = (int(v) for v in GAME_SPOT)
    except (TypeError, ValueError):
        return False
    want = {"MainWindowPosition": f"{x}, {y}", "SaveWindowPosition": True}
    if all(cfg.get(k) == v for k, v in want.items()):
        return False
    cfg.update(want)
    return True


def ensure_controls():
    """Writes the player's bindings (bindings.py) into BizHawk's config before it opens: the GBA and Game Boy
    controllers, and the speed hotkeys. Also the launcher's look settings for BizHawk (no menu or status bar)."""
    from . import bindings
    cfg_path = os.path.join(BIZHAWK, "config.ini")
    if not os.path.exists(cfg_path):
        return
    raw = read_bytes(cfg_path)
    bom = raw.startswith(b"\xef\xbb\xbf")
    cfg = json.loads(raw.decode("utf-8-sig"))
    changed = False
    # Inside the launcher window BizHawk shows just the game and the tracker: no menu bar or status bar
    # (right-click the game for BizHawk's menu). It keeps normal focus, so no background input is needed.
    for key, val in BIZHAWK_LOOK.items():
        if key in cfg and cfg[key] != val:
            cfg[key] = val
            changed = True
    if bindings.apply_to_bizhawk(cfg, bindings.load()):
        changed = True
    if hide_lua_console(cfg):
        changed = True
    if park_main_window(cfg):
        changed = True
    for ctrl in ("Gameboy Controller", "Gameboy Controller H"):
        auto = cfg.get("AllTrollersAutoFire", {}).get(ctrl)
        if auto:
            for btn in ("A", "B"):
                if auto.get(btn):
                    auto[btn] = ""
                    changed = True
    if changed:
        shutil.copyfile(cfg_path, cfg_path + ".launcher-backup")
        text = json.dumps(cfg, indent=2)
        with open(cfg_path, "wb") as f:
            f.write((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))


def set_aside(path):
    """Moves a file to <path>.previous. An older .previous is kept under a date stamp first: nothing is ever
    deleted (SAVES.md #2). Returns the new path, or None if there was nothing to move."""
    if not os.path.exists(path):
        return None
    prev = path + ".previous"
    if os.path.exists(prev):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        old, n = f"{prev}-{stamp}", 1
        while os.path.exists(old):
            n += 1
            old = f"{prev}-{stamp}-{n}"
        os.replace(prev, old)
    os.replace(path, prev)
    return prev


def clear_save(rom):
    """A new attempt starts from a blank save, so there's no need for Up+B+Select on the title screen.
    The old save is kept next to it as .previous (older ones date-stamped), never deleted. Savestates of the old
    seed are set aside the same way, so they can't be loaded on the new one (SAVES.md #5)."""
    stem = os.path.splitext(os.path.basename(rom))[0]
    for folder in ("GBA", "Gameboy", "GB", "GBC"):
        set_aside(os.path.join(BIZHAWK, folder, "SaveRAM", stem + ".SaveRAM"))
        states = os.path.join(BIZHAWK, folder, "State")
        if os.path.isdir(states):
            for f in os.listdir(states):
                if f.startswith(stem + ".") and f.endswith(".State"):
                    set_aside(os.path.join(states, f))


# ---------------------------------------------------------------- launch
def launch(game_id, rs_id, new_seed=False, progress=lambda m: None):
    g = catalog.GAME[game_id]
    if not catalog.ruleset(game_id, rs_id):
        raise LaunchError("That ruleset isn't available for this game.")
    if bizhawk_running():
        raise LaunchError("BIZHAWK_RUNNING")
    if not os.path.exists(EMUHAWK):
        raise LaunchError(f"BizHawk wasn't found at {EMUHAWK}")
    if catalog.base_ruleset(rs_id) == "custom":  # the run keeps the setup it starts with (customrules.lock)
        from . import attempts, customrules
        setup = customrules.lock(game_id, rs_id)
        try:  # attempts played before setups existed belong to this run's setup too
            attempts.stamp_setup(catalog.profile_id(game_id, rs_id), setup)
        except Exception:
            note_error("core.launch stamp_setup")
    try:  # a run keeps the variant it starts with (Kaizo Ironmon+ Touring / Minus): variants.lock
        from . import variants
        variants.lock(game_id, rs_id)
    except Exception:
        note_error("core.launch variants.lock")
    src = source_rom(game_id, rs_id, progress)
    rom = current_rom(game_id, rs_id)
    attempt = attempts_count(game_id, rs_id)
    if new_seed or not os.path.exists(rom):
        rom, attempt = roll(game_id, rs_id, progress)
        clear_save(rom)
    elif _is_zip(rom) and not _is_zip(src) and catalog.ruleset(game_id, catalog.base_ruleset(rs_id)).get("vanilla"):
        # an Original run made before 2026-12-07 holds the zipped ROM: swap in the real one, same attempt, same save
        progress("Unpacking the original game")
        write_atomic(rom, read_bytes(src))
    if g["gen"] == 3:
        tracker_check(rom)
        configure_tracker(game_id, rs_id, src, attempt)
        ensure_tracker_theme()
        sync_mods()
        lua = TRACKER_LUA
    else:
        from . import gen12_link
        if not gen12_link.available():
            raise LaunchError("Gen 1 and 2 tracking (modules\\gen12) is missing. Reinstall the Ironmon folder or copy "
                              "that module back.")
        lua = gen12_link.start(game_id, rs_id)
        lib = mods_lib()
        if lib:  # Gen 1/2 BizHawk add-ons (e.g. Lead Follower): a wrapper script that loads them, then the bridge
            try:
                lua = lib.launch_lua(game_id, lua)
            except Exception as e:
                _log(f"Gen 1/2 add-ons skipped: {e}")
    ensure_controls()
    s = state()
    s["last"] = {"game": game_id, "ruleset": catalog.base_ruleset(rs_id), "run": catalog.run_of(rs_id),
                 "t": int(time.time())}
    s.setdefault("played", {})[catalog.profile_id(game_id, rs_id)] = int(time.time())  # Continue doesn't touch the ROM
    save_state(s)
    progress("Opening BizHawk")
    open_bizhawk(rom, lua)
    return {"rom": rom, "attempt": attempt}


def _is_zip(path):
    try:
        with open(path, "rb") as f:
            return f.read(4) == b"PK\x03\x04"
    except OSError:
        return False


TRACKER_CODES = ("AXV", "AXP", "BPE", "BPR", "BPG")  # Ruby, Sapphire, Emerald, FireRed, LeafGreen (any language)


def tracker_check(rom):
    """The Ironmon Tracker shows a popup ("This game is unsupported") for a ROM it doesn't know. Say it here
    instead, before BizHawk opens, so that dialog never appears."""
    try:
        with open(rom, "rb") as f:
            head = f.read(0xC0)
    except OSError:
        head = b""
    name = os.path.basename(rom)
    if head[:4] == b"PK":
        raise LaunchError(f"{name} is still zipped, so the Tracker can't read it. Start a new seed for this run.")
    support = trackerplus_support()
    if support:  # the installed Tracker's own version list (modules/trackerplus/support.py)
        try:
            res = support.check(head)
        except Exception:
            res = None
        if res and not res.get("supported"):
            raise LaunchError(f"{name}: {res.get('reason') or 'the Tracker does not support it'}. "
                              "Check the ROM in its folder.")
        if res:
            return
    code = head[0xAC:0xB0].decode("ascii", "replace") if len(head) >= 0xC0 else ""
    if len(head) < 0xC0 or head[0xB2] != 0x96 or code[:3] not in TRACKER_CODES:
        raise LaunchError(f"{name} isn't a Gen 3 game the Tracker knows. Check the ROM in its folder.")


_support = None


def trackerplus_support():
    """modules/trackerplus/support.py: can the installed Tracker read this ROM? None if the module isn't there."""
    global _support
    if _support is None:
        try:
            import importlib.util
            path = os.path.join(ROOT, "modules", "trackerplus", "support.py")
            spec = importlib.util.spec_from_file_location("trackerplus_support", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _support = mod
        except Exception:
            _support = False
    return _support or None


def open_bizhawk(rom, lua=None):
    """Starts BizHawk on this ROM (with a Lua script, or none: ROM hacks, hacks.py), hidden until it's docked."""
    try:  # the new BizHawk reports its own speed; an old report mustn't light a button meanwhile
        os.remove(SPEED_FILE)
    except OSError:
        pass
    # The tracker calls bare "java" for J+K+Enter, so make sure BizHawk can find it even before a reboot
    env = dict(os.environ)
    java = java_path()
    if java:
        env["PATH"] = os.path.dirname(java) + os.pathsep + env.get("PATH", "")
    # out of any job object the launcher runs in, so the launcher going down (a crash, End task, or whatever
    # started it closing its job) never takes the run with it
    # With the launcher window running, BizHawk starts hidden (its first ShowWindow takes SW_HIDE from STARTUPINFO)
    # and the Game tab shows it once it's docked: no window ever pops up first (the owner: nothing may pop up).
    si = None
    if GAME_SPOT:
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0   # SW_HIDE
    args = [EMUHAWK] + ([f"--lua={lua}"] if lua else []) + [rom]
    try:
        proc = subprocess.Popen(args, cwd=BIZHAWK, env=env, startupinfo=si,
                                creationflags=0x01000000)  # CREATE_BREAKAWAY_FROM_JOB
    except OSError:  # the job doesn't allow breaking away
        proc = subprocess.Popen(args, cwd=BIZHAWK, env=env, startupinfo=si)
    threading.Thread(target=_raise_when_open, args=(proc.pid,), daemon=True).start()
    return proc


def _raise_when_open(pid, timeout=60):
    """BizHawk tends to open behind the launcher: bring it to the front once its window exists.
    (Inside the all-in-one window it gets docked instead; this only matters when it opens on its own.)"""
    try:
        from . import winutil
    except Exception:
        return
    end = time.time() + timeout
    while time.time() < end:
        hwnd = winutil.find_window(exe_name="EmuHawk.exe", title_contains="BizHawk")
        if hwnd:
            if not winutil.user32.GetParent(hwnd):
                winutil.bring_to_front(hwnd)
            return
        time.sleep(0.5)


# Where the owner drops ROMs: the "Ironmon" folder on his OneDrive desktop (the shortcuts live there too). A clean ROM
# dropped there (or in a subfolder, or zipped) is copied into the launcher's own ROM folder when that game has none.
DROP_ROMS = os.path.join(os.environ.get("OneDrive") or os.path.join(os.path.expanduser("~"), "OneDrive"),
                         "Desktop", "Ironmon", "ROM")
ROM_EXTS = (".gba", ".gb", ".gbc", ".zip")


def adopt_dropped_roms(rt=None):
    """Copies clean ROMs from DROP_ROMS into ROM/<Game> for games that have no ROM yet. Never moves or deletes the
    user's file, never overwrites, and only takes files romtools identifies as clean. Returns the game ids adopted."""
    rt = rt or romtools()
    if not rt or not os.path.isdir(DROP_ROMS) or os.path.normcase(os.path.abspath(DROP_ROMS)) == os.path.normcase(ROMS):
        return []
    adopted = []
    for base, _dirs, files in os.walk(DROP_ROMS):
        for name in sorted(files, key=lambda n: (n.lower().endswith(".zip"), n.lower())):  # a .gba before a .zip
            if os.path.splitext(name)[1].lower() not in ROM_EXTS:
                continue
            src = os.path.join(base, name)
            try:
                info = rt.identify(src)
            except Exception:
                continue
            gid = info.get("game")
            if info.get("status") != "clean" or gid not in catalog.GAME or gid in adopted:
                continue
            if rt.find_roms(game_folder(gid), gid):
                continue  # that game already has a ROM: leave it alone
            dst = os.path.join(game_folder(gid), name)
            zipped = name.lower().endswith(".zip")
            if zipped:  # store the ROM itself, not the zip (2026-12-07: a copied .zip reached the Tracker unread)
                try:
                    data = rt.roms.read_rom_bytes(src)
                except Exception:
                    continue
                dst = os.path.splitext(dst)[0] + catalog.GAME[gid]["exts"][0]
            if os.path.exists(dst):
                continue
            os.makedirs(game_folder(gid), exist_ok=True)
            if zipped:
                write_atomic(dst, data)
            else:
                shutil.copy2(src, dst + ".part")
                os.replace(dst + ".part", dst)
            _log(f"Added the {catalog.GAME[gid]['name']} ROM from {src}")
            adopted.append(gid)
    adopt_dropped_patches()
    return adopted


PATCH_EXTS = (".ips", ".bps", ".ups")


def adopt_dropped_patches():
    """Copies patch files (.ips/.bps/.ups) from each game's drop folder (DROP_ROMS\\<Game>) into ROM\\<Game>, the
    folder the launcher looks for them in (QA round 18 D2). Never overwrites, moves or deletes. Returns the copies."""
    copied = []
    for g in catalog.GAMES:
        src_dir = os.path.join(DROP_ROMS, g["name"])
        if not os.path.isdir(src_dir):
            continue
        for name in sorted(os.listdir(src_dir)):
            src = os.path.join(src_dir, name)
            if os.path.splitext(name)[1].lower() not in PATCH_EXTS or not os.path.isfile(src):
                continue
            dst = os.path.join(game_folder(g["id"]), name)
            if os.path.exists(dst):
                continue
            try:
                os.makedirs(game_folder(g["id"]), exist_ok=True)
                shutil.copy2(src, dst + ".part")
                os.replace(dst + ".part", dst)
            except OSError:
                note_error("core.adopt_dropped_patches")
                continue
            _log(f"Added the {g['name']} patch {name} from {src_dir}")
            copied.append(dst)
    return copied


def setup_checks():
    """The Play tab's "Getting started" card for a first-time player: each thing a first run needs, done or not, with
    what to do about it. {steps: [{id, title, done, fix, folder?}], done: bool}. Cheap: file checks only."""
    from . import attempts
    roms = [g for g in catalog.GAMES if find_rom(g["id"])]
    try:
        played = bool(attempts.load()["attempts"])
    except Exception:
        played = False
    java = java_path()
    steps = [
        {"id": "bizhawk", "title": "BizHawk, the emulator", "done": os.path.exists(EMUHAWK),
         "fix": "It's missing from the BizHawk folder. Run Setup.bat (slim build) or rebuild the full copy."},
        {"id": "tracker", "title": "The Ironmon Tracker", "done": os.path.exists(os.path.join(TRACKER, "Ironmon-Tracker.lua")),
         "fix": "It's missing from the Ironmon-Tracker folder. Run Setup.bat (slim build) or rebuild the full copy."},
        {"id": "randomizer", "title": "The randomizer and Java", "done": os.path.exists(JAR) and bool(java),
         "fix": ("Java wasn't found. " if not java else "The randomizer is missing from the Randomizer folder. ")
                + "Run Setup.bat (slim build) or rebuild the full copy. Original runs work without it."},
        {"id": "rom", "title": "A ROM of your own", "done": bool(roms), "folder": ROMS,
         "fix": "Put a clean ROM you own in its game's folder (ROM\\Emerald, ROM\\FireRed...). Any file name works; "
                "each folder's README says which versions work. The launcher never downloads ROMs."},
        {"id": "play", "title": "Your first attempt", "done": played,
         "fix": "Pick a game and a ruleset above, then Start. Kaizo on Emerald or FireRed is the classic; Standard is "
                "gentler. Keys: WASD move, K = A, J = B, Enter = Start (all changeable)."},
    ]
    return {"steps": steps, "done": all(s["done"] for s in steps), "roms": [g["name"] for g in roms]}


# ---------------------------------------------------------------- Setup check (2026-12-14): everything, any time
SETUP_BAT = os.path.join(ROOT, "Setup.bat")   # the slim build's setup (modules/packaging/payload); not in a git clone
JAVA_URL = "https://adoptium.net/temurin/releases/?os=windows&package=jre&version=21"


def _rom_files(folder):
    """ROM-like files directly in a folder (not its subfolders), by name."""
    try:
        names = sorted(os.listdir(folder), key=str.lower)
    except OSError:
        return []
    return [os.path.join(folder, n) for n in names
            if os.path.splitext(n)[1].lower() in ROM_EXTS and os.path.isfile(os.path.join(folder, n))]


def misplaced_roms(rt=None):
    """ROMs sitting in the wrong folder: straight in ROM\\, or in another game's folder (an Emerald in ROM\\FireRed).
    The launcher only looks in a game's own folder, so these are never found. [{path, game, name, status, to}]:
    `to` is the folder it belongs in. ROM\\Hacks and any other folder are left alone."""
    rt = rt or romtools()
    if not rt:
        return []
    out = []
    folders = [ROMS] + [game_folder(g["id"]) for g in catalog.GAMES]
    for folder in folders:
        for path in _rom_files(folder):
            try:
                info = rt.identify(path)
            except Exception:
                continue
            gid = info.get("game")
            if gid not in catalog.GAME:
                continue
            to = game_folder(gid)
            if os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.abspath(to)):
                continue
            out.append({"path": path, "game": gid, "name": catalog.GAME[gid]["name"], "status": info.get("status"),
                        "to": to})
    return out


def sort_roms():
    """The Setup check's "Put them in the right folders": moves each clean ROM found by misplaced_roms into its game's
    folder. Only clean ROMs, only inside ROM\\, never over a file of the same name, never deleting anything.
    {moved: [{file, game, to}], skipped: [{file, why}]}."""
    moved, skipped = [], []
    for m in misplaced_roms():
        name = os.path.basename(m["path"])
        if m["status"] != "clean":
            skipped.append({"file": name, "why": f"it isn't a clean {m['name']} ROM, so it was left where it is"})
            continue
        dst = os.path.join(m["to"], name)
        if os.path.exists(dst):
            skipped.append({"file": name, "why": f"ROM\\{m['name']} already has a file called {name}"})
            continue
        try:
            os.makedirs(m["to"], exist_ok=True)
            shutil.move(m["path"], dst)
        except OSError as e:
            skipped.append({"file": name, "why": f"it couldn't be moved ({e.strerror or e})"})
            continue
        moved.append({"file": name, "game": m["name"], "to": m["to"]})
        _log(f"Setup check: moved {name} into ROM\\{m['name']}.")
    return {"moved": moved, "skipped": skipped}


# ---------------------------------------------------------------- Add a ROM (2026-12-15): pick or drop a file anywhere
ADD_ROM_MAX = 96 << 20   # a zip holding a 32 MB GBA ROM is well under this
ARCHIVE_EXTS = (".7z", ".rar", ".gz", ".tar", ".tgz")
NOT_A_ROM = {".ips": "patch", ".bps": "patch", ".ups": "patch", ".sav": "save", ".srm": "save", ".ss": "savestate",
             ".state": "savestate", ".lua": "script"}


def _rom_file_name(name, gid):
    """A safe file name for ROM\\<Game>: the file's own name (no folders), with the game's extension."""
    base = os.path.splitext(os.path.basename(str(name or "").replace("\\", "/")))[0]
    base = "".join(c for c in base if c not in '<>:"/\\|?*' and ord(c) >= 32).strip(" .")[:80]
    return (base or catalog.GAME[gid]["name"]) + catalog.GAME[gid]["exts"][0]


def _rom_verdict(info, name):
    """Why a file that isn't a clean ROM can't be added, in a sentence the player can act on."""
    gid = info.get("game")
    game = catalog.GAME[gid]["name"] if gid in catalog.GAME else None
    status = info.get("status")
    problems = " ".join(info.get("problems") or [])
    works = [n for n, _label, _sha in known_roms(gid)] if game else []
    if status == "unsupported":
        msg = f"{name} is Pokemon {game}, but not a release the launcher can use. {problems}".strip()
    elif status == "modified":
        msg = (f"{name} is Pokemon {game}, but it has been changed: patched, randomized, a ROM hack or a bad dump. "
               "The launcher needs the untouched game; it makes the randomized seeds itself. ROM hacks (Radical Red, "
               "Unbound...) go in ROM\\Hacks instead.")
    elif status == "bad_dump":
        msg = f"{name} is Pokemon {game}, but it's damaged. {problems} Dump the cartridge again or use another copy."
    elif status == "unreadable":
        msg = f"{name} couldn't be read. {problems}".strip()
    else:
        msg = (f"{name} isn't a Pokemon ROM the launcher knows. It plays Red, Blue, Yellow, Gold, Silver, Crystal, "
               "Ruby, Sapphire, Emerald, FireRed and LeafGreen (.gb, .gbc, .gba, or a .zip holding one).")
    if works:
        msg += " The versions that work: " + "; ".join(works) + "."
    return msg


def add_rom(data, name):
    """Add a ROM: the Play tab's, Getting started card's and Setup check's "Add a ROM..." (a file picked or dropped
    from anywhere, Downloads usually). Checks it by hash and copies a clean one into its game's folder, ROM\\<Game>;
    a .zip is unzipped first. Never writes over a file, never takes a ROM that isn't clean.

    {added: [{game, name, file, folder, version}], already: [{game, name, file}], refused: [{file, why}], message}."""
    import io
    import zipfile
    rt = require_romtools()
    name = os.path.basename(str(name or "file").replace("\\", "/")) or "file"
    ext = os.path.splitext(name)[1].lower()
    added, already, refused = [], [], []
    if not data:
        refused.append({"file": name, "why": f"{name} is empty."})
    elif len(data) > ADD_ROM_MAX:
        refused.append({"file": name, "why": f"{name} is {len(data) >> 20} MB, far bigger than any Game Boy or GBA ROM."})
    elif ext in ARCHIVE_EXTS:
        refused.append({"file": name, "why": f"{name} is a {ext} archive the launcher can't open. Extract the ROM from "
                                             "it first (7-Zip opens these), then add the .gba, .gb or .gbc file."})
    elif ext in NOT_A_ROM:
        kind = NOT_A_ROM[ext]
        refused.append({"file": name, "why": {
            "patch": f"{name} is a patch, not a ROM. Mod patches go in the Mods tab (Add mod...); a patch a ruleset "
                     "asks for goes in its game's ROM folder.",
            "save": f"{name} is a save file, not a ROM. Saves are kept per run; Backups can restore them.",
            "savestate": f"{name} is a savestate, not a ROM.",
            "script": f"{name} is a Lua script, not a ROM. Tracker extensions go in the Mods tab (Add mod...)."}[kind]})
    else:
        files = []
        if data[:4] == b"PK\x03\x04" or ext == ".zip":
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    inner = [i for i in z.infolist() if not i.is_dir()
                             and os.path.splitext(i.filename)[1].lower() in rt.roms.ROM_EXTS]
                    if not inner:
                        refused.append({"file": name, "why": f"{name} has no ROM in it (.gba, .gb or .gbc)."})
                    for i in inner[:12]:
                        if i.file_size > rt.roms.MAX_ROM:
                            refused.append({"file": i.filename, "why": f"{os.path.basename(i.filename)} is too big to be a ROM."})
                            continue
                        files.append((os.path.basename(i.filename), z.read(i)))
            except (zipfile.BadZipFile, OSError, ValueError, RuntimeError, NotImplementedError) as e:
                refused.append({"file": name, "why": f"{name} is a damaged or locked zip ({e}). Download it again, or "
                                                     "extract the ROM yourself and add that."})
        else:
            files.append((name, data))
        for fname, rom in files:
            info = rt.roms.identify_bytes(rom)
            gid = info.get("game")
            if info.get("status") != "clean" or gid not in catalog.GAME:
                refused.append({"file": fname, "why": _rom_verdict(info, fname)})
                continue
            g = catalog.GAME[gid]
            folder = game_folder(gid)
            same = None
            for h in rt.find_roms(folder, gid) if os.path.isdir(folder) else []:
                if h.get("sha1") == info.get("sha1"):
                    same = h
                    break
            if same:
                already.append({"game": gid, "name": g["name"], "file": os.path.basename(same["path"])})
                continue
            dst = os.path.join(folder, _rom_file_name(fname, gid))
            stem, dext = os.path.splitext(dst)
            n = 2
            while os.path.exists(dst):
                dst = f"{stem} ({n}){dext}"
                n += 1
            try:
                os.makedirs(folder, exist_ok=True)
                with open(dst + ".part", "wb") as f:
                    f.write(rom)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(dst + ".part", dst)
            except OSError as e:
                try:
                    os.remove(dst + ".part")
                except OSError:
                    pass
                refused.append({"file": fname, "why": f"It couldn't be saved in ROM\\{g['name']} ({e.strerror or e}). "
                                                      "Is the disk full, or the folder read-only?"})
                continue
            _log(f"Add a ROM: {fname} ({info.get('name')}) saved as {dst}")
            added.append({"game": gid, "name": g["name"], "file": os.path.basename(dst), "folder": folder,
                          "version": info.get("label") or "", "title": info.get("name") or g["name"]})
    bits = []
    if added:
        bits.append("Added " + _join([f"{a['name']} ({a['file']} in ROM\\{a['name']})" for a in added])
                    + f". Ready to play: pick {'it' if len(added) == 1 else 'one'} under Game.")
    if already:
        bits.append(_join([f"ROM\\{a['name']}" for a in already]) + " already "
                    + ("has" if len(already) == 1 else "have") + " this exact ROM ("
                    + _join([a["file"] for a in already]) + "), so nothing changed.")
    bits += [r["why"] for r in refused]
    return {"added": added, "already": already, "refused": refused, "message": " ".join(bits)}


def _short(path):
    """A path for a report someone else may read: the home folder as %USERPROFILE%."""
    home = os.path.expanduser("~")
    if path and home and len(home) > 3 and os.path.normcase(path).startswith(os.path.normcase(home)):
        return "%USERPROFILE%" + path[len(home):]
    return path


def setup_report():
    """Setup check: every tool, every game's ROM and the player's data, each with what's wrong and a fix (a one-click
    fix where it's safe). Unlike the Getting started card it's there any time (a game that stopped starting after an
    update, a new ROM that isn't found). File checks and ROM identification (cached) only; never downloads anything.

    {ready, canPlay: [game names], summary, problems, groups: [{id, title, items: [{id, label, state, detail, fix,
    action?}]}], text}. state: ok | missing (blocks every run) | warn (worth fixing) | none (nothing there, fine).
    action: {kind: open, path} | {kind: setup} | {kind: sortroms} | {kind: url, url} | {kind: backup}."""
    from . import attempts, backup
    rt = romtools()
    setup = {"kind": "setup"} if os.path.exists(SETUP_BAT) else None
    rebuild = "Run Setup.bat to fetch it again." if setup else "Rebuild the ready-to-run copy (modules\\packaging\\build.py)."
    java = java_path()
    tools = [
        {"id": "bizhawk", "label": "BizHawk (the emulator)", "state": "ok" if os.path.exists(EMUHAWK) else "missing",
         "detail": EMUHAWK if os.path.exists(EMUHAWK) else "EmuHawk.exe isn't in the BizHawk folder.",
         "fix": "" if os.path.exists(EMUHAWK) else "Every game needs it. " + rebuild},
        {"id": "tracker", "label": "Ironmon Tracker", "state": "ok" if os.path.exists(TRACKER_LUA) else "missing",
         "detail": TRACKER_LUA if os.path.exists(TRACKER_LUA) else "Ironmon-Tracker.lua isn't in the Ironmon-Tracker folder.",
         "fix": "" if os.path.exists(TRACKER_LUA) else "Runs are logged through it. " + rebuild},
        {"id": "randomizer", "label": "Randomizer ZX", "state": "ok" if os.path.exists(JAR) else "missing",
         "detail": JAR if os.path.exists(JAR) else "PokeRandoZX.jar isn't in the Randomizer folder.",
         "fix": "" if os.path.exists(JAR) else "Every ruleset but Original makes its seed with it. " + rebuild},
        {"id": "java", "label": "Java (runs the randomizer)", "state": "ok" if java else "missing",
         "detail": java or "No Java found (the Java folder, PATH, or C:\\Program Files).",
         "fix": "" if java else ("Every ruleset but Original needs it. "
                                 + ("Run Setup.bat (it offers a portable Java in this folder), or install "
                                    if setup else "Install ") + "a 64-bit Java 17 or newer (Temurin JRE 21)."),
         "action": None if java else (setup or {"kind": "url", "url": JAVA_URL, "label": "Get Java"})},
    ]
    for t in tools:
        if t["state"] == "missing" and t["id"] != "java" and setup:
            t["action"] = setup

    roms, can_play = [], []
    for g in catalog.GAMES:
        folder = game_folder(g["id"])
        try:
            hits = rt.find_roms(folder, g["id"]) if rt else []
        except Exception:
            hits = []
        rel = f"ROM\\{g['name']}"
        if hits and hits[0].get("status") == "clean":
            can_play.append(g["name"])
            h = hits[0]
            roms.append({"id": "rom:" + g["id"], "label": g["name"], "state": "ok",
                         "detail": f"{os.path.basename(h['path'])}: {h.get('name') or g['name']} (checked clean)",
                         "fix": "", "action": {"kind": "open", "path": folder}})
        elif hits:
            h = hits[0]
            why = " ".join(h.get("problems") or []) or {"patched": "It's already patched."}.get(h.get("status"), "")
            roms.append({"id": "rom:" + g["id"], "label": g["name"], "state": "warn",
                         "detail": f"{os.path.basename(h['path'])}: {why or 'not a clean copy'}",
                         "fix": f"Put an unmodified English {g['name']} ROM in {rel}.",
                         "action": {"kind": "open", "path": folder}})
        else:
            roms.append({"id": "rom:" + g["id"], "label": g["name"], "state": "none", "detail": "No ROM yet.",
                         "fix": f"To play {g['name']}, put a ROM you own in {rel} (any file name).",
                         "action": {"kind": "open", "path": folder}})
    for m in misplaced_roms(rt):
        where = "ROM" if os.path.normcase(os.path.dirname(m["path"])) == os.path.normcase(ROMS) \
            else "ROM\\" + os.path.basename(os.path.dirname(m["path"]))
        clean = m["status"] == "clean"
        roms.append({"id": "misplaced:" + os.path.basename(m["path"]), "label": f"{m['name']} ROM in the wrong folder",
                     "state": "warn",
                     "detail": f"{os.path.basename(m['path'])} is in {where}; the launcher only looks in ROM\\{m['name']}.",
                     "fix": "" if clean else "It isn't a clean copy either, so move it yourself if you want it.",
                     "action": {"kind": "sortroms"} if clean else {"kind": "open", "path": os.path.dirname(m["path"])}})

    try:
        n = len(attempts.load()["attempts"])
        log = {"id": "log", "label": "Attempt log", "state": "ok",
               "detail": f"{n} attempt{'s' if n != 1 else ''} logged." if n else "Empty: your first attempt starts it.",
               "fix": "" if n else "New PC or a fresh copy? Restore from a backup zip brings your log, settings and "
                                   "saves back.", **({} if n else {"action": {"kind": "restorezip"}})}
    except Exception:
        note_error("core.setup_report log")
        log = {"id": "log", "label": "Attempt log", "state": "warn", "detail": "It couldn't be read.",
               "fix": "Details are in Launcher\\data\\launcher.log."}
    bs = backup.status()
    last = time.strftime("%b %d, %H:%M", time.localtime(bs["last"])) if bs.get("last") else None
    if bs.get("onedrive"):
        bk = {"id": "backup", "label": "Backups", "state": "ok",
              "detail": f"To OneDrive, last {last}." if last else "To OneDrive (nothing backed up yet).",
              "fix": "", "action": {"kind": "backup"}}
    else:
        bk = {"id": "backup", "label": "Backups", "state": "warn",
              "detail": "On this PC only: OneDrive isn't set up, so a disk failure would take your log with it.",
              "fix": "Set up OneDrive (with its Desktop folder) and backups go there. Until then, use Download a "
                     "backup now and then and keep the zip on another drive.", "action": {"kind": "backup"}}
    data = [log, bk]

    groups = [{"id": "tools", "title": "Tools", "items": tools},
              {"id": "roms", "title": "Your ROMs", "items": roms},
              {"id": "data", "title": "Your data", "items": data}]
    problems = [i for g in groups for i in g["items"] if i["state"] in ("missing", "warn")]
    short = {"bizhawk": "BizHawk", "tracker": "the Ironmon Tracker", "randomizer": "the randomizer", "java": "Java"}
    gone = [short[t["id"]] for t in tools if t["state"] != "ok"]
    gone_play = [n for n in gone if n in ("BizHawk", "the Ironmon Tracker")]
    gone_seed = [n for n in gone if n not in gone_play]

    def are(names):
        return f"{_join(names)} {'is' if len(names) == 1 else 'are'} missing"
    if not gone and can_play:
        summary = f"Ready to play {_join(can_play)}."
    elif gone_play:
        summary = f"{are(gone_play)[0].upper()}{are(gone_play)[1:]}, so no game can start yet."
    elif not can_play:
        moved = any((i.get("action") or {}).get("kind") == "sortroms" for i in roms)
        summary = ("A ROM is in the wrong folder: Move it below." if moved else "Add a ROM of your own to play.") \
            + (f" Also, {are(gone_seed)}." if gone_seed else "")
    else:
        summary = f"Only Original runs can start ({_join(can_play)}): {are(gone_seed)}."
    lines = [f"Ironmon setup check ({time.strftime('%Y-%m-%d %H:%M')})", summary]
    marks = {"ok": "[ok]", "missing": "[MISSING]", "warn": "[check]", "none": "[-]"}
    for g in groups:
        lines.append("")
        lines.append(g["title"])
        for i in g["items"]:
            lines.append(f"  {marks[i['state']]} {i['label']}: {_short(i['detail'])}")
    return {"ready": bool(not gone and can_play), "canPlay": can_play, "summary": summary, "problems": len(problems),
            "romsFolder": ROMS,
            "groups": groups, "text": "\n".join(lines)}


def _join(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def run_setup():
    """Opens the slim build's Setup.bat in its own console window: it asks before each download, from each tool's
    official page, hash-checked. False when there's no Setup.bat (a git clone or the full build)."""
    if not os.path.exists(SETUP_BAT):
        return False
    os.startfile(SETUP_BAT)
    return True


def game_status():
    """Everything the UI needs to draw the pickers."""
    out = []
    rt = romtools()
    try:
        adopt_dropped_roms(rt)
    except Exception:
        note_error("core.adopt_dropped_roms")
    for g in catalog.GAMES:
        rom = find_rom(g["id"]) if rt else None
        rulesets = []
        for r in catalog.rulesets_for(g["id"]):
            needs = []
            ready = None
            if not rt:
                needs.append({"kind": "module", "label": "ROM tools", "why": ROMTOOLS_MISSING, "fix": "", "error": "missing"})
            else:
                try:
                    if r.get("custom"):  # romtools doesn't know Custom: only what any seed needs (Java, randomizer...)
                        ready = rt.readiness(g["id"], "standard")
                        ready = dict(ready, items=[it for it in ready.get("items") or []
                                                   if it.get("id") in ("java", "randomizer", "emulator", "tracker")])
                    else:
                        ready = rt.readiness(g["id"], r["id"])
                except Exception:
                    note_error("core.game_status")
            if ready is not None:
                for it in ready.get("items") or []:
                    if it.get("state") in ("missing", "error") and it.get("id") != "rom":
                        needs.append({"kind": it.get("id"), "label": it.get("label"), "why": it.get("detail") or "",
                                      "fix": it.get("fix") or "", "error": it.get("state")})
            rulesets.append({
                "id": r["id"], "name": r["name"], "desc": r["desc"], "needs": needs,
                "prereq": bool(r["prereq"]), "twoStep": len(r["steps"]) > 1,
                "attempts": attempts_count(g["id"], r["id"]),
                "hasSeed": os.path.exists(current_rom(g["id"], r["id"])),
                "status": r.get("status"), "notes": r.get("notes") or [],
                "variants": [{"id": v["id"], "name": v.get("name") or v["id"]}
                             for v in (catalog.MANIFEST.get(f"{g['id']}-{r['id']}", ({},))[0].get("variants") or [])
                             if isinstance(v, dict) and v.get("id")] if g["gen"] == 3 else [],
            })
        out.append({
            "id": g["id"], "name": g["name"], "gen": g["gen"], "note": catalog.game_note(g["id"]),
            "folder": game_folder(g["id"]),
            "rom": {"name": rom["name"], "ok": rom["ok"], "status": rom.get("status"), "problems": rom.get("problems") or []} if rom else None,
            "rulesets": rulesets,
        })
    return out


# ---------------------------------------------------------------- parallel runs (SAVES.md part 2)
# Any number of runs can be in progress at once: different games, different rulesets, or the same game + ruleset
# several times. Each run has its own seed ROM, so its own save, attempt counter and tracker notes. The default run of
# a game + ruleset is the ruleset id itself (everything it always had, untouched); extra runs are registered here and
# use the run-qualified ruleset id "<ruleset>@<run id>" everywhere (see catalog.base_ruleset). One BizHawk at a time:
# switching runs = Continue on another run.
RUNS_FILE = os.path.join(DATA, "runs.json")
_runs_lock = threading.RLock()


def _runs_db():
    db = load_store(RUNS_FILE, {"version": 1, "runs": {}},
                   valid=lambda d: isinstance(d, dict) and isinstance(d.get("runs", {}), dict))
    db.setdefault("runs", {})
    return db


def _new_run_id(taken):
    import secrets
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    while True:
        rid = "r" + "".join(secrets.choice(alphabet) for _ in range(4))
        if rid not in taken:
            return rid


def _split_run_id(run_id):
    """A run id is either a registered extra run ('r4k2q') or a default run ('emerald-kaizo')."""
    rec = _runs_db()["runs"].get(run_id)
    if rec:
        return rec["game"], catalog.with_run(rec["ruleset"], run_id), rec
    if "-" in str(run_id):
        g, r = catalog.split_profile(run_id)
        if g in catalog.GAME and catalog.ruleset(g, r):
            return g, catalog.base_ruleset(r), None
    raise LaunchError(f"There's no run called {run_id} any more: it may have been removed. Pick another on the Play tab.")


def run_label(game_id, rs_id):
    run = catalog.run_of(rs_id)
    setup = None
    if catalog.base_ruleset(rs_id) == "custom":  # Custom runs go by their setup ("Everything random")
        from . import customrules
        setup = customrules.setup_for(game_id, rs_id)
    if not run:
        return f"Main · {setup['label']}" if setup else "Main run"
    rec = _runs_db()["runs"].get(run) or {}
    return rec.get("name") or (setup["label"] if setup else f"Run {run[1:].upper()}")


def new_run(game_id, rs_id, name=None):
    """Registers a new, empty run of this game + ruleset. Nothing is built until it's played."""
    if game_id not in catalog.GAME or not catalog.ruleset(game_id, rs_id):
        raise LaunchError("That ruleset isn't available for this game.")
    with _runs_lock:
        db = _runs_db()
        rid = _new_run_id(set(db["runs"]))
        rec = {"id": rid, "game": game_id, "ruleset": catalog.base_ruleset(rs_id), "created": int(time.time()),
               "status": "active", "name": (str(name).strip()[:40] if name else "")}
        db["runs"][rid] = rec
        save_json(RUNS_FILE, db)
    return run_info(rid)


def run_info(run_id):
    g, r, rec = _split_run_id(run_id)
    rom = current_rom(g, r)
    st = state()
    last = st.get("last") or {}
    played = max(int(os.path.getmtime(rom)) if os.path.exists(rom) else 0,
                 int((st.get("played") or {}).get(catalog.profile_id(g, r)) or 0)) or None
    return {
        "id": run_id, "game": g, "ruleset": catalog.base_ruleset(r), "qualified": r, "default": rec is None,
        "name": run_label(g, r), "gameName": catalog.GAME[g]["name"], "rulesetName": catalog.ruleset_name(r),
        "attempt": attempts_count(g, r), "hasSeed": os.path.exists(rom),
        "created": (rec or {}).get("created"), "status": (rec or {}).get("status", "active"),
        "lastPlayed": played,
        "current": last.get("game") == g and last.get("ruleset") == catalog.base_ruleset(r)
                   and (last.get("run") or None) == catalog.run_of(r),
    }


def list_runs(game_id=None, rs_id=None, include_archived=False):
    """Every run in progress: default runs that have been played (a seed exists or attempts were counted) and every
    registered run. Filter by game and/or ruleset. Newest played first."""
    out = []
    for g in catalog.GAMES:
        if game_id and g["id"] != game_id:
            continue
        for r in catalog.rulesets_for(g["id"]):
            if rs_id and r["id"] != catalog.base_ruleset(rs_id):
                continue
            if os.path.exists(current_rom(g["id"], r["id"])) or attempts_count(g["id"], r["id"]):
                out.append(run_info(catalog.profile_id(g["id"], r["id"])))
    for rid, rec in _runs_db()["runs"].items():
        if (game_id and rec["game"] != game_id) or (rs_id and rec["ruleset"] != catalog.base_ruleset(rs_id)):
            continue
        if rec.get("status") == "archived" and not include_archived:
            continue
        try:
            out.append(run_info(rid))
        except LaunchError:
            continue
    out.sort(key=lambda x: (x["lastPlayed"] or x["created"] or 0), reverse=True)
    return out


def run_profile(run_id):
    """The run's profile id (its attempts in the log): "emerald-kaizo" or "emerald-kaizo@r4k2q"."""
    g, r, _ = _split_run_id(run_id)
    return catalog.profile_id(g, r)


def archived_run_profiles():
    return [run_profile(rid) for rid, rec in _runs_db()["runs"].items() if rec.get("status") == "archived"]


def run_rom(run_id):
    g, r, _ = _split_run_id(run_id)
    return current_rom(g, r)


def run_attempts_file(run_id):
    g, r, _ = _split_run_id(run_id)
    if catalog.GAME[g]["gen"] == 3:
        return attempts_file(g, r)
    return f"{STATE_FILE}#profiles/{catalog.profile_id(g, r)}"  # Gen 1/2 count lives in state.json, per profile


def run_attempts(run_id):
    g, r, _ = _split_run_id(run_id)
    return attempts_count(g, r)


def roll_run(run_id, progress=lambda m: None):
    g, r, _ = _split_run_id(run_id)
    return roll(g, r, progress)


def launch_run(run_id, new_seed=False, progress=lambda m: None):
    g, r, _ = _split_run_id(run_id)
    return launch(g, r, new_seed=new_seed, progress=progress)


def archive_run(run_id):
    """Takes an extra run off the list. Its ROM, saves and attempts all stay on disk (nothing is deleted); the
    default run of a pair can't be archived (use Reset attempts)."""
    with _runs_lock:
        db = _runs_db()
        rec = db["runs"].get(run_id)
        if not rec:
            raise LaunchError("Only extra runs can be archived. The main run stays; use Reset attempts instead.")
        last = state().get("last") or {}
        if last.get("run") == run_id and bizhawk_running():
            raise LaunchError("That run is open in BizHawk. Close the game first.")
        rec["status"], rec["archived"] = "archived", int(time.time())
        save_json(RUNS_FILE, db)
        if last.get("run") == run_id:  # "Last played" falls back to the run played most recently (QA Q14, Q19)
            st = state()
            st["last"] = _fallback_last(last)
            save_state(st)
    return {"ok": True}


def _fallback_last(last):
    """Where "Last played" goes when its run is archived or was never played: the run in progress played most
    recently (any game or mode), else the main run of the same game and mode."""
    for x in list_runs():
        if x["id"] != last.get("run") and (x["hasSeed"] or x["attempt"]):
            return {"game": x["game"], "ruleset": x["ruleset"], "run": None if x["default"] else x["id"]}
    return {"game": last.get("game"), "ruleset": last.get("ruleset"), "run": None}


def restore_run(run_id):
    """Puts an archived extra run back on the list, as it was (its seed, save and attempts never left the disk)."""
    with _runs_lock:
        db = _runs_db()
        rec = db["runs"].get(run_id)
        if not rec:
            raise LaunchError("That run isn't on record.")
        rec["status"] = "active"
        rec.pop("archived", None)
        save_json(RUNS_FILE, db)
    return {"ok": True}


def fix_last_run():
    """If "Last played" points at a run that's archived or gone, or at a main run that was never played (an older
    launcher sent an archived run's mode there: QA Q19), move it to the run played most recently."""
    st = state()
    last = st.get("last") or {}
    run, game, rs = last.get("run"), last.get("game"), last.get("ruleset")
    if run:
        bad = (_runs_db()["runs"].get(run) or {}).get("status", "archived") == "archived"
    else:
        bad = bool(game and rs and game in catalog.GAME) and not (
            os.path.exists(current_rom(game, rs)) or attempts_count(game, rs))
    if bad:
        new = _fallback_last(last)
        if new != last:
            st["last"] = new
            save_state(st)


def rename_run(run_id, name):
    with _runs_lock:
        db = _runs_db()
        rec = db["runs"].get(run_id)
        if not rec:
            raise LaunchError("Only extra runs can be renamed.")
        rec["name"] = str(name or "").strip()[:40]
        save_json(RUNS_FILE, db)
    return run_info(run_id)
