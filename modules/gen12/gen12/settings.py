"""Randomizer settings for Gen 1/2 Ironmon and how to turn a ROM into a seed.

Strings are copied verbatim from the official settings gist:
https://gist.github.com/UTDZac/a147c497424dfbd537d8c4b0c22b5621 (checked 2026-12-04).
A string is "<3-digit settings version><base64 body>"; the .rnqs files in settings/ hold the same data
(int32 BE version, int32 BE length, base64 text), the format Randomizer ZX saves and loads.
"""
import base64, locale, os, struct, subprocess, zlib

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS_DIR = os.path.join(_ROOT, "settings")

STRINGS = {
    # Gen 1, made on Yellow (U); the gist uses the same strings for Red and Blue
    "gen1_part1": "321WRIEAQIZAIUAAACRAAKeBgMECQEAFAABCQAOAgAAAAAAAAho5ATkAQAICTIGBQMyAAIYElBva2Vtb24gWWVsbG93IChVKVXr5SHjwziK",
    "gen1_part1_survival": "321WRIEAQIZAIUAAACRAAKeBgMEiAEAFAABCQAOAgAAAAAAAAho5ATkAQAICTIGBQMyAAIYElBva2Vtb24gWWVsbG93IChVKbSA48XjwziK",
    "gen1_part2": "321ABgEAQQZAIUAAAAEAAEeRAABFAAAFABABAABAAAAAAAAAABAMgQyBAAICTIGAgUyAAIAElBva2Vtb24gWWVsbG93IChVKV5J6e7jwziK",
    # Gen 2, made on Crystal (U 1.1)
    "gen2_prereq60": "321AAgEAQSbAJ4AmAAEAAEeRAABFAAAFABABAABAAAAAAAAAAAAuAS4AQAICTIGAwAyAAIAF1Bva2Vtb24gQ3J5c3RhbCAoVSAxLjEpGiDUV+PDOIo=",
    "gen2_standard": "321WRIEATIZAIUAAACRAAKeBhsESQEACQAKCQAuAgAAAAAAABgI5ATkAQAICTIGBQMyAAIYF1Bva2Vtb24gQ3J5c3RhbCAoVSAxLjEpW+h5e+PDOIo=",
    "gen2_kaizo": "321WRIEATIZAIUAAACRAAKeBhsESQEAFAAKCQAuAgAAAAAAABgI5ATkAQAICTIGBQMyAAIYF1Bva2Vtb24gQ3J5c3RhbCAoVSAxLjEpS6ygxePDOIo=",
    "gen2_survival": "321WRIEATIZAIUAAACRAAKeBhsEyAEAFAAKCQAuAgAAAAAAABgI5ATkAQAICTIGBQMyAAIYF1Bva2Vtb24gQ3J5c3RhbCAoVSAxLjEpsHR4auPDOIo=",
}

FILES = {  # string key -> file name in settings/
    "gen1_part1": "Gen1 Part1 Standard-Ultimate-Kaizo.rnqs",
    "gen1_part1_survival": "Gen1 Part1 Survival.rnqs",
    "gen1_part2": "Gen1 Part2 Slow EXP.rnqs",
    "gen2_prereq60": "Gen2 60 Percent Prereq.rnqs",
    "gen2_standard": "Gen2 Standard-Ultimate.rnqs",
    "gen2_kaizo": "Gen2 Kaizo.rnqs",
    "gen2_survival": "Gen2 Survival.rnqs",
}

PATCHES = {
    "pseudo_fluct_crystal": {
        "name": "Pseudo-fluctuating growth patch for Crystal (.bps)",
        "why": "Needed before randomizing Crystal so Pokemon can't evolve into legendaries.",
        "links": {
            "1.0": "https://www.stealmylyrics.com/kaizo/patch/download/pokecrystal_pseudofluctuating.bps",
            "1.1": "https://www.stealmylyrics.com/kaizo/patch/download/pokecrystal11_pseudofluctuating.bps",
        },
        "required": True,
    },
    "pseudo_fluct_gen1": {
        "name": "Pseudo-fluctuating growth patch for Red/Blue/Yellow (optional)",
        "why": "With this patch a Gen 1 seed needs only PART 1. Without it, PART 1 then PART 2 (the default here).",
        "links": {"page": "https://www.stealmylyrics.com/kaizo/patch/"},
        "required": False,
    },
}

GEN1_GAMES = ("red", "blue", "yellow")
GEN2_GAMES = ("gold", "silver", "crystal")


def recipe(game, mode, gen1_patched=False):
    """How to make a seed for game + mode. None if this module can't build that mode.

    Returns {
      'patches':  [patch ids the ROM needs before anything else],
      'source':   string key to run ONCE on the (patched) ROM to make a reusable source ROM, or None,
      'steps':    [string keys run in order for every seed, starting from the source ROM],
      'official': bool (the gist made these strings for this game),
      'notes':    [text],
    }
    """
    notes = []
    if mode == "original":       # the vanilla game: no randomizer, no patches (not even Crystal's growth patch)
        if game not in GEN1_GAMES and game not in GEN2_GAMES:
            raise ValueError(f"unknown game {game!r}")
        return {"patches": [], "source": None, "steps": [], "official": False,
                "notes": ["Original: your ROM as it is, with no randomizer and no patches."]}
    if game in GEN1_GAMES:
        if mode not in ("standard", "ultimate", "kaizo", "survival"):
            return None
        part1 = "gen1_part1_survival" if mode == "survival" else "gen1_part1"
        steps = [part1] if gen1_patched else [part1, "gen1_part2"]
        if game != "yellow":
            notes.append("The gist recommends Yellow; Red/Blue use the same strings.")
        return {"patches": ["pseudo_fluct_gen1"] if gen1_patched else [], "source": None, "steps": steps,
                "official": True, "notes": notes}
    if game in GEN2_GAMES:
        if mode not in ("standard", "ultimate", "kaizo", "survival"):
            return None
        key = {"standard": "gen2_standard", "ultimate": "gen2_standard", "kaizo": "gen2_kaizo", "survival": "gen2_survival"}[mode]
        source = "gen2_prereq60" if mode in ("kaizo", "survival") else None
        if game == "crystal":
            return {"patches": ["pseudo_fluct_crystal"], "source": source, "steps": [key], "official": True, "notes": notes}
        notes.append("Unofficial: no growth patch exists for Gold/Silver, so the gist warns these strings may not work completely.")
        return {"patches": [], "source": source, "steps": [key], "official": False, "notes": notes}
    raise ValueError(f"unknown game {game!r}")


# ---------------------------------------------------------------- string and file helpers
def check_string(s):
    """Raises ValueError unless ZX would accept the string. Returns the ROM name stored in it."""
    version, body = int(s[:3]), base64.b64decode(s[3:], validate=True)
    if version > 322:
        raise ValueError("settings version newer than Randomizer ZX 4.6.1")
    crc = struct.unpack(">I", body[-8:-4])[0]
    if zlib.crc32(body[:-8]) != crc:
        raise ValueError("CRC mismatch")
    return _rom_name(body)


def _rom_name(body):
    # ZX layout: 51 settings bytes, 1 length byte, ROM name, 8 bytes of CRCs
    name_len = body[51]
    if 51 + 1 + name_len + 8 != len(body):
        raise ValueError("ROM-name length doesn't match")
    return body[52:52 + name_len].decode("ascii")


def rnqs_bytes(s):
    raw = s[3:].encode("ascii")
    return struct.pack(">ii", int(s[:3]), len(raw)) + raw


def settings_path(key):
    return os.path.join(SETTINGS_DIR, FILES[key])


def write_all(folder=SETTINGS_DIR):
    os.makedirs(folder, exist_ok=True)
    out = {}
    for key, s in STRINGS.items():
        check_string(s)
        p = os.path.join(folder, FILES[key])
        data = rnqs_bytes(s)
        old = None
        if os.path.exists(p):
            with open(p, "rb") as f:
                old = f.read()
        if old != data:
            with open(p, "wb") as f:
                f.write(data)
        out[key] = p
    return out


# ---------------------------------------------------------------- running the randomizer (optional helper)
def randomize(java, jar, settings_file, rom_in, rom_out, log=True):
    """One Randomizer ZX CLI pass. Returns the output path. ZX appends the extension it wants
    (.gbc for Gen 1/2) when rom_out has none, so pass a path ending in .gbc."""
    if os.path.exists(rom_out):
        os.remove(rom_out)
    cmd = [java, "-Xmx4608M", "-jar", jar, "cli", "-s", settings_file, "-i", rom_in, "-o", rom_out]
    if log:
        cmd.append("-l")
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", cwd=os.path.dirname(jar),
                       encoding=getattr(locale, "getencoding", locale.getpreferredencoding)() or "utf-8",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = (p.stdout or "") + (p.stderr or "")
    for cand in (rom_out, rom_out + ".gbc", rom_out + ".gb"):
        if "Randomized successfully" in out and os.path.exists(cand):
            return cand
    raise RuntimeError("Randomizer failed:\n" + "\n".join(out.strip().splitlines()[-6:]))


def make_seed(game, mode, rom, out_rom, java, jar, work_dir, gen1_patched=False):
    """Builds one seed. `rom` must already have any required patch applied (see recipe()['patches']).
    The 60% source ROM for Gen 2 Kaizo/Survival is cached in work_dir and reused.
    Intermediate passes are written to work_dir; the final ROM (and its .log) to out_rom."""
    r = recipe(game, mode, gen1_patched)
    if r is None:
        raise ValueError(f"no seed recipe for {game} {mode}")
    if not r["steps"]:                  # Original: the seed is a plain copy of the ROM (the ROM itself is never touched)
        import shutil
        os.makedirs(os.path.dirname(os.path.abspath(out_rom)), exist_ok=True)
        shutil.copyfile(rom, out_rom)
        return out_rom
    write_all()
    os.makedirs(work_dir, exist_ok=True)
    cur, first_log = rom, ""
    if r["source"]:
        st = os.stat(rom)
        src = os.path.join(work_dir, f"{game} 60 source {st.st_size:x}-{int(st.st_mtime):x}.gbc")
        if not os.path.exists(src):
            randomize(java, jar, settings_path(r["source"]), rom, src, log=False)
        cur = src
    for i, key in enumerate(r["steps"]):
        last = i == len(r["steps"]) - 1
        target = out_rom if last else os.path.join(work_dir, f"{game} {mode} pass{i + 1}.gbc")
        cur = randomize(java, jar, settings_path(key), cur, target, log=True)
        if not last and i == 0:
            first_log = os.path.splitext(cur)[0] + ".log"
    # Gen 1: the PART 1 log is the one with the randomized species/moves; keep it beside the seed
    if len(r["steps"]) > 1 and os.path.exists(first_log):
        import shutil
        shutil.copyfile(first_log, os.path.splitext(cur)[0] + ".part1.log")
    return cur
