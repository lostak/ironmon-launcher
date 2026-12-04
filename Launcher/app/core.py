"""Paths, ROM detection, seed building and launching BizHawk."""
import glob
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
import zlib

from . import catalog
from .patcher import apply_patch, bps_source_crc, PatchError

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
GB_SESSION = os.path.join(DATA, "gb_session.lua")
GB_LUA = os.path.join(LAUNCHER, "lua", "gb_tracker.lua")
EXT_SRC = os.path.join(LAUNCHER, "lua", "LauncherBridge.lua")
TRACKER_EVENTS = os.path.join(EVENTS_DIR, "tracker.jsonl")
GB_EVENTS = os.path.join(EVENTS_DIR, "gb.jsonl")
LAUNCHER_SCRIPT = os.path.join(LAUNCHER, "ironmon_launcher.pyw")

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
SKIP_WORDS = ("source", "autorandomized", "previousattempt", "patched")

for d in (DATA, CACHE, SEEDS, SETTINGS_DIR, EVENTS_DIR, RUNS):
    os.makedirs(d, exist_ok=True)

_lock = threading.Lock()


class LaunchError(Exception):
    pass


# ---------------------------------------------------------------- small helpers
def load_json(path, default):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def state():
    return load_json(STATE_FILE, {"profiles": {}, "last": None})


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
    portable = os.path.join(ROOT, "Java", "bin", "java.exe")  # the portable Java setup installs, if any
    if os.path.exists(portable):
        return portable
    j = shutil.which("java")
    if j:
        return j
    for pattern in [r"C:\Program Files\Eclipse Adoptium\*\bin\java.exe", r"C:\Program Files\Java\*\bin\java.exe"]:
        hits = sorted(glob.glob(pattern))
        if hits:
            return hits[-1]
    return None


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
                             text=True, creationflags=NO_WINDOW).stdout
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


def ensure_rom_folders():
    for g in catalog.GAMES:
        folder = game_folder(g["id"])
        os.makedirs(folder, exist_ok=True)
        note = os.path.join(folder, "PUT_ROM_HERE.txt")
        if not os.path.exists(note) and not os.path.exists(os.path.join(folder, "PUT_EMERALD_ROM_HERE.txt")):
            with open(note, "w") as f:
                f.write(f"Put your own Pokemon {g['name']} (USA) ROM in this folder ({' or '.join(g['exts'])}).\n"
                        "Any file name works. Patches the launcher asks for go here too.\n")


def read_header(path):
    with open(path, "rb") as f:
        head = f.read(0x200)
    return {
        "code": head[0xAC:0xB0].decode("latin-1", "replace"),
        "gba_version": head[0xBC] if len(head) > 0xBC else 0,
        "title": head[0x134:0x144].replace(b"\0", b"").decode("latin-1", "replace"),
        "gb_version": head[0x14C] if len(head) > 0x14C else 0,
    }


def check_header(game_id, path):
    g = catalog.GAME[game_id]
    kind, want = g["header"]
    h = read_header(path)
    if kind == "code":
        return h["code"].startswith(want), h["gba_version"]
    return h["title"].startswith(want), h["gb_version"]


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


def find_rom(game_id):
    rt = romtools()
    if rt:
        try:
            hits = rt.find_roms(game_folder(game_id), game_id)
        except Exception:
            hits = None
        if hits is not None:
            if not hits:
                return None
            h = hits[0]
            return {"path": h["path"], "ok": bool(h.get("ok")), "version": h.get("version") or 0,
                    "name": os.path.basename(h["path"]), "status": h.get("status"), "problems": h.get("problems") or []}
    return _find_rom_by_header(game_id)


def _find_rom_by_header(game_id):
    """Returns dict(path, ok, version) for the user's ROM of this game, or None."""
    g = catalog.GAME[game_id]
    folder = game_folder(game_id)
    if not os.path.isdir(folder):
        return None
    candidates = []
    for name in sorted(os.listdir(folder)):
        low = name.lower()
        if os.path.splitext(low)[1] not in g["exts"] or any(w in low for w in SKIP_WORDS):
            continue
        path = os.path.join(folder, name)
        ok, version = check_header(game_id, path)
        candidates.append({"path": path, "ok": ok, "version": version, "name": name})
    candidates.sort(key=lambda c: not c["ok"])
    return candidates[0] if candidates else None


def find_patch(game_id, kind, rom_bytes=None, version=0):
    """Finds the user's patch file for this game. Returns (path, error)."""
    info = catalog.PATCHES[kind]
    folder = game_folder(game_id)
    hits = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        low = name.lower()
        if os.path.splitext(low)[1] in (".ips", ".bps") and any(k in low for k in info["keywords"]):
            hits.append(os.path.join(folder, name))
    if not hits:
        return None, "missing"
    if rom_bytes is not None:
        crc = zlib.crc32(rom_bytes)
        bps = [h for h in hits if h.lower().endswith(".bps")]
        for h in bps:
            with open(h, "rb") as f:
                if bps_source_crc(f.read()) == crc:
                    return h, None
        if bps and len(bps) == len(hits):
            return None, "wrong_version"
    if len(hits) > 1:
        # IPS patches carry no checksum: pick the one named for this ROM revision (v1.0 / v1.1)
        tag = "1.1" if version == 1 else "1.0"
        named = [h for h in hits if tag in os.path.basename(h)]
        if named:
            return named[0], None
    return hits[0], None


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


def run_randomizer(settings_path, rom_in, rom_out, log=True):
    java = java_path()
    if not java:
        raise LaunchError("Java wasn't found. Restart your PC once after installing Java, then try again.")
    if os.path.exists(rom_out):
        os.remove(rom_out)
    cmd = [java, "-Xmx4608M", "-jar", JAR, "cli", "-s", settings_path, "-i", rom_in, "-o", rom_out]
    if log:
        cmd.append("-l")
    p = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW, cwd=os.path.dirname(JAR))
    out = (p.stdout or "") + (p.stderr or "")
    if "Randomized successfully" not in out or not os.path.exists(rom_out):
        tail = "\n".join(out.strip().splitlines()[-6:])
        raise LaunchError(f"The randomizer failed.\n{tail}")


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


def source_rom(game_id, rs_id, progress=lambda m: None):
    """Builds (once, cached) the ROM every seed for this game+ruleset is randomized from:
    vanilla ROM, plus any patches, plus the 60% level boost prerequisite step. Shared by every run of the pair."""
    rs_id = catalog.base_ruleset(rs_id)
    g = catalog.GAME[game_id]
    r = catalog.ruleset(game_id, rs_id)
    rom = find_rom(game_id)
    if not rom:
        raise LaunchError(f"No {g['name']} ROM found. Put yours in {game_folder(game_id)}")
    if not rom["ok"]:
        raise LaunchError(f"{rom['name']} doesn't look like Pokemon {g['name']}. Check the ROM in {game_folder(game_id)}")
    path = rom["path"]
    ext = os.path.splitext(path)[1].lower()
    if r.get("vanilla"):  # Original: the ROM exactly as it is (no ruleset patches, no ROM mods)
        return path
    mods = enabled_rom_mods(game_id)
    if not r["patches"] and not r["prereq"] and not mods:
        return path
    data = read_bytes(path)
    label = g["name"]
    rt = romtools()
    skip = set()
    if mods:
        if not rt:
            raise LaunchError("ROM mods need the romtools module (modules/romtools), which isn't installed. Turn the mods off on the Mods tab to play without them.")
        try:
            skip = set(mods_lib().check(game_id, rs_id).get("skip_ruleset_patches") or [])
        except Exception:
            skip = set()
    if rt and r["patches"]:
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
                raise LaunchError(f"Missing the {info['label']} for your {g['name']} ROM. {info['why']} Put it in {game_folder(game_id)}")
            out = os.path.join(CACHE, f"{label} {kind} {file_key(data, read_bytes(found[0]['path']))}{ext}")
            if not (os.path.exists(out) and rt.identify(out).get("status") == "patched"):
                progress(f"Applying {catalog.PATCHES[kind]['label']}")
                try:
                    rt.patch_rom(path, found[0]["path"], out)
                except rt.PatchError as e:
                    raise LaunchError(f"Couldn't apply {os.path.basename(found[0]['path'])}: {e}")
            path, data, label = out, read_bytes(out), f"{label} {kind}"
        patches_left = []
    else:
        patches_left = r["patches"]
    for kind in patches_left:
        patch_path, err = find_patch(game_id, kind, data, rom["version"])
        if not patch_path:
            info = catalog.PATCHES[kind]
            if err == "wrong_version":
                raise LaunchError(f"The {info['label']} in {game_folder(game_id)} is for a different revision of your ROM.")
            raise LaunchError(f"Missing the {info['label']}. {info['why']} Put it in {game_folder(game_id)}")
        pbytes = read_bytes(patch_path)
        key = file_key(data, pbytes)
        out = os.path.join(CACHE, f"{label} {kind} {key}{ext}")
        if not cache_ok(out):
            progress(f"Applying {catalog.PATCHES[kind]['label']}")
            try:
                patched = apply_patch(data, pbytes)
            except PatchError as e:
                raise LaunchError(f"Couldn't apply {os.path.basename(patch_path)}: {e}")
            write_atomic(out, patched)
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
            with open(attempts_file(game_id, rs_id)) as f:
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


def roll(game_id, rs_id, progress=lambda m: None):
    """Makes a brand new seed for this game+ruleset and counts it as a new attempt. Returns (rom, attempt)."""
    with _lock:
        g = catalog.GAME[game_id]
        src = source_rom(game_id, rs_id, progress)
        steps = settings_files(game_id, rs_id)
        out = current_rom(game_id, rs_id)
        if os.path.exists(out):  # keep the last seed around, like the tracker does
            prev = out.replace("AutoRandomized", "PreviousAttempt")
            shutil.copyfile(out, prev)
            if os.path.exists(out + ".log"):
                shutil.copyfile(out + ".log", prev + ".log")
        if not steps:  # Original: a fresh copy of the clean ROM (its own file, so its save is its own too)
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
        if g["gen"] != 3:
            write_gb_session(game_id, rs_id)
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


def configure_tracker(game_id, rs_id, src):
    """Points the Ironmon Tracker's New Run (J+K+Enter) at this game+ruleset and enables the log bridge."""
    name = catalog.file_stem(game_id, rs_id)
    files = settings_files(game_id, rs_id)
    os.makedirs(TRACKER_EXT_DIR, exist_ok=True)
    shutil.copyfile(EXT_SRC, os.path.join(TRACKER_EXT_DIR, "LauncherBridge.lua"))
    bridge = {"extensions": {"LauncherBridge": "true"},
              "extconfig": {"LauncherBridge_EventsFile": TRACKER_EVENTS, "LauncherBridge_RunsDir": RUNS,
                            "LauncherBridge_SaveRamDir": os.path.join(BIZHAWK, "GBA", "SaveRAM"),
                            "LauncherBridge_CommandsFile": COMMANDS_FILE}}
    if not files:  # Original: no seeds to generate. New attempt comes from the launcher (fresh copy, blank save);
        # the run only ends when the whole party faints, not the lead.
        ini_set(TRACKER_SETTINGS, {"tracker": {"Active_Profile": "", "Generate_ROM_each_time": "false", "Use_premade_ROMs": "false",
                                               "Game_Over_condition": "EntirePartyFaints"}, **bridge})
        return
    settings = files[0]
    profiles = load_json(TRACKER_PROFILES, {})
    guid = f"launcher-{catalog.profile_id(game_id, rs_id)}"
    for g, p in profiles.items():  # reuse a profile the tracker already has for these settings
        if os.path.splitext(os.path.basename((p.get("Paths") or {}).get("Settings", "")))[0] == name:
            guid = g
            break
    prof = profiles.get(guid, {})
    prof.update({
        "GUID": guid, "Name": name, "Mode": "Generate",
        "GameVersion": prof.get("GameVersion", ""), "GameOverCondition": "LeadPokemonFaints",
        "AttemptsCount": attempts_count(game_id, rs_id), "LastUsedDate": int(time.time()),
    })
    paths = prof.setdefault("Paths", {})
    paths.update({"Settings": settings, "Jar": JAR, "Rom": src,
                  "Tdat": os.path.join(TRACKER, "tracker_notes", f"{name}.tdat")})
    profiles[guid] = prof
    write_text_atomic(TRACKER_PROFILES, json.dumps(profiles, separators=(",", ":")))

    os.makedirs(TRACKER_EXT_DIR, exist_ok=True)
    shutil.copyfile(EXT_SRC, os.path.join(TRACKER_EXT_DIR, "LauncherBridge.lua"))
    ini_set(TRACKER_SETTINGS, {
        "config": {"Randomizer_JAR": JAR, "Source_ROM": src, "Settings_File": settings},
        "tracker": {"Active_Profile": guid, "Generate_ROM_each_time": "true", "Use_premade_ROMs": "false",
                    "Game_Over_condition": "LeadPokemonFaints"},
        "extensions": {"LauncherBridge": "true"},
        "extconfig": {"LauncherBridge_EventsFile": TRACKER_EVENTS, "LauncherBridge_RunsDir": RUNS,
                      "LauncherBridge_SaveRamDir": os.path.join(BIZHAWK, "GBA", "SaveRAM"),
                      "LauncherBridge_CommandsFile": COMMANDS_FILE},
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


def write_gb_session(game_id, rs_id):
    g = catalog.GAME[game_id]
    pid = catalog.profile_id(game_id, rs_id)
    variant = {"red": "rb", "blue": "rb", "yellow": "y", "gold": "gs", "silver": "gs", "crystal": "c"}[game_id]
    fields = {
        "profile": pid, "name": catalog.file_stem(game_id, rs_id), "gen": g["gen"], "variant": variant,
        "attempt": attempts_count(game_id, rs_id), "rom": current_rom(game_id, rs_id),
        "events": GB_EVENTS, "runs": RUNS, "python": console_python(), "launcher": LAUNCHER_SCRIPT,
    }
    body = ",\n".join(f"  {k} = {v if isinstance(v, int) else lua_str(v)}" for k, v in fields.items())
    write_text_atomic(GB_SESSION, "return {\n" + body + "\n}\n")


# ---------------------------------------------------------------- BizHawk controls
GB_KEYS = {"Up": "W", "Down": "S", "Left": "A", "Right": "D", "Start": "Enter", "Select": "Space", "B": "J", "A": "K"}


COMMANDS_FILE = os.path.join(DATA, "bizhawk_commands.txt")


def send_bizhawk_command(cmd, arg=""):
    """Asks the script inside BizHawk to do something, e.g. "speed 200" or "screenshot". Read by LauncherBridge.lua
    (Gen 3) and gen12_launcher.lua (Gen 1/2), which both run each new id once."""
    # written in place on purpose: BizHawk's Lua may have it open (a rename over an open file fails on Windows);
    # the reader runs each new id once, so a torn write is just skipped
    with open(COMMANDS_FILE, "w", encoding="utf-8") as f:
        f.write(f"{time.time():.3f} {cmd} {arg}".strip() + chr(10))


BIZHAWK_LOOK = {"DispChromeMenuWindowed": False, "DispChromeStatusBarWindowed": False, "AcceptBackgroundInput": False,
                "SpeedPercent": 100}  # it had been left at 25%, which makes the game crawl

# Tracker colours that match the launcher (applied once; change it in the tracker's settings any time)
TRACKER_THEME = {
    "Default_text": "E9E9EC", "Lower_box_text": "E9E9EC", "Header_text": "FF8A3D",
    "Positive_text": "7ED36F", "Negative_text": "EF5B55", "Intermediate_text": "E0B84A",
    "Upper_box_border": "2E333D", "Lower_box_border": "2E333D",
    "Upper_box_background": "1C1F26", "Lower_box_background": "1C1F26", "Main_background": "14161B",
}


UI_THEME_FILE = os.path.join(DATA, "ui_theme.json")


def ui_theme():
    try:
        with open(UI_THEME_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def ui_theme_css(skin):
    """CSS variables for the launcher page from a Game tab look (see skins.PALETTES)."""
    from .skins import shade
    shell = skin.get("shell") or shade(skin["bg"], -0.35)
    return {
        "--bg": skin["bg"], "--panel": skin["panel"], "--ink": skin["ink"], "--mute": skin["mute"],
        "--line": shade(skin["panel"], 0.12), "--soft": shade(skin["panel"], 0.06),
        "--em": skin["accent"], "--em2": shade(skin["accent"], 0.2), "--bar": shade(skin["bg"], -0.35),
        "--well": skin["well"], "--shell": shell, "--shellink": skin.get("shellink") or skin["ink"],
        "--hot": skin.get("hot") or "#e8372c", "--blue": skin.get("blue") or "#4d86f0",
    }


def save_ui_theme(skin, only_if_changed=False):
    """Called when the user picks a look on the Game tab: the launcher page and the tracker follow it.
    only_if_changed: at startup, rewrite only when the look changed (e.g. a new default palette)."""
    from .skins import shade
    css = ui_theme_css(skin)
    if only_if_changed and (ui_theme() or {}).get("css") == css:
        return
    hexes = lambda c: c.lstrip("#").upper()
    tracker = {
        "Default_text": hexes(skin["ink"]), "Lower_box_text": hexes(skin["ink"]), "Header_text": hexes(skin["accent"]),
        "Positive_text": "7ED36F", "Negative_text": "EF5B55", "Intermediate_text": "E0B84A",
        "Upper_box_border": hexes(shade(skin["panel"], 0.12)), "Lower_box_border": hexes(shade(skin["panel"], 0.12)),
        "Upper_box_background": hexes(skin["panel"]), "Lower_box_background": hexes(skin["panel"]),
        "Main_background": hexes(skin["well"]),
    }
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


def ensure_controls():
    """Keyboard only: WASD, K=A, J=B, Enter=Start, Space=Select (GBA also U/O = L/R, already set)."""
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
    for ctrl in ("Gameboy Controller", "Gameboy Controller H"):
        binds = cfg.get("AllTrollers", {}).get(ctrl)
        if binds is None:
            continue
        for btn, key in GB_KEYS.items():
            for name in (btn, f"P1 {btn}"):
                if name not in binds:
                    continue
                parts = [p.strip() for p in binds[name].split(",")]
                pads = [p for p in parts if p.startswith(("J1", "X1"))]
                new = ", ".join([key] + pads)
                if binds[name] != new:
                    binds[name] = new
                    changed = True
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
    src = source_rom(game_id, rs_id, progress)
    rom = current_rom(game_id, rs_id)
    attempt = attempts_count(game_id, rs_id)
    if new_seed or not os.path.exists(rom):
        rom, attempt = roll(game_id, rs_id, progress)
        clear_save(rom)
    if g["gen"] == 3:
        configure_tracker(game_id, rs_id, src)
        ensure_tracker_theme()
        sync_mods()
        lua = TRACKER_LUA
    else:
        from . import gen12_link
        if gen12_link.available():
            lua = gen12_link.start(game_id, rs_id)
        else:  # older built-in Gen 1/2 tracker
            write_gb_session(game_id, rs_id)
            lua = GB_LUA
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
    # The tracker calls bare "java" for J+K+Enter, so make sure BizHawk can find it even before a reboot
    env = dict(os.environ)
    java = java_path()
    if java:
        env["PATH"] = os.path.dirname(java) + os.pathsep + env.get("PATH", "")
    proc = subprocess.Popen([EMUHAWK, f"--lua={lua}", rom], cwd=BIZHAWK, env=env)
    threading.Thread(target=_raise_when_open, args=(proc.pid,), daemon=True).start()
    return {"rom": rom, "attempt": attempt}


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


def game_status():
    """Everything the UI needs to draw the pickers."""
    out = []
    for g in catalog.GAMES:
        rom = find_rom(g["id"])
        rulesets = []
        rt = romtools()
        for r in catalog.rulesets_for(g["id"]):
            needs = []
            data = None
            ready = None
            if rt:
                try:
                    ready = rt.readiness(g["id"], r["id"])
                except Exception:
                    ready = None
            if ready is not None:
                for it in ready.get("items") or []:
                    if it.get("state") in ("missing", "error") and it.get("id") != "rom":
                        needs.append({"kind": it.get("id"), "label": it.get("label"), "why": it.get("detail") or "",
                                      "fix": it.get("fix") or "", "error": it.get("state")})
            for kind in ([] if ready is not None else r["patches"]):
                if rom and rom["ok"] and data is None:
                    data = read_bytes(rom["path"])
                p, err = find_patch(g["id"], kind, data, rom["version"] if rom else 0)
                if not p:
                    info = catalog.PATCHES[kind]
                    needs.append({"kind": kind, "label": info["label"], "why": info["why"],
                                  "link": info["links"].get(g["id"]), "error": err})
            rulesets.append({
                "id": r["id"], "name": r["name"], "desc": r["desc"], "needs": needs,
                "prereq": bool(r["prereq"]), "twoStep": len(r["steps"]) > 1,
                "attempts": attempts_count(g["id"], r["id"]),
                "hasSeed": os.path.exists(current_rom(g["id"], r["id"])),
                "status": r.get("status"), "notes": r.get("notes") or [],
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
    db = load_json(RUNS_FILE, {"version": 1, "runs": {}})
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
    raise LaunchError(f"No run called {run_id}.")


def run_label(game_id, rs_id):
    run = catalog.run_of(rs_id)
    if not run:
        return "Main run"
    rec = _runs_db()["runs"].get(run) or {}
    return rec.get("name") or f"Run {run[1:].upper()}"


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
