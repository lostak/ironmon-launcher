"""Can a tracker read this ROM? A check for the launcher to run before it starts a game, so a game the tracker can't
read starts cleanly without it instead of the Ironmon Tracker's "This game is unsupported" popup.

    import sys; sys.path.insert(0, r"C:\\Users\\<you>\\Ironmon\\modules\\trackerplus")
    import support
    support.check(r"...\\Ruby.gba")     # also takes a .zip holding one ROM, or the ROM's bytes
    -> {"tracker": "ironmon-tracker" | "gen12" | None, "supported": bool, "verified": bool,
        "game": "ruby", "version": "Pokémon Ruby v1.1", "reason": None or why not}

Gen 3: the installed Ironmon Tracker's own list (GameSettings.RomVersions in ironmon_tracker/GameSettings.lua) is read
each time, so a Tracker update that adds a version is picked up. The Tracker identifies a game by the header's game
code (0xAC) and the 32-bit word at 0xBC (version byte, then the header checksum), and so does this. Randomizing a ROM
leaves both alone, so a seed checks the same as its base ROM.
Gen 1/2: modules/gen12 (gen12/support.py).
"""
import os, re, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
IRONMON = os.path.dirname(os.path.dirname(HERE))
TRACKER_SETTINGS = os.path.join(IRONMON, "Ironmon-Tracker", "ironmon_tracker", "GameSettings.lua")
GEN12 = os.path.join(IRONMON, "modules", "gen12")

GAME_CODES = {"AXV": "ruby", "AXP": "sapphire", "BPE": "emerald", "BPR": "firered", "BPG": "leafgreen"}
_ROW = re.compile(r'(\w+)\s*=\s*\{\s*name\s*=\s*"([^"]*)"\s*,\s*softwareVersion\s*=\s*(0x[0-9A-Fa-f]+)\s*,'
                  r'\s*gameCode\s*=\s*(0x[0-9A-Fa-f]+)')


def tracker_versions(path=TRACKER_SETTINGS):
    """{(gameCode, softwareVersion): name} from the Tracker's GameSettings.RomVersions."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            src = f.read()
    except OSError:
        return {}
    m = re.search(r"GameSettings\.RomVersions\s*=\s*\{(.*?)\n\}", src, re.S)
    return {(int(code, 16), int(ver, 16)): name for _, name, ver, code in _ROW.findall(m.group(1) if m else "")}


def read_rom(src):
    """The ROM's bytes from a path (.gba/.gb/.gbc, or a .zip holding one), or bytes as given."""
    if isinstance(src, (bytes, bytearray)):
        return bytes(src)
    if zipfile.is_zipfile(src):
        with zipfile.ZipFile(src) as z:
            roms = [n for n in z.namelist() if n.lower().endswith((".gba", ".gb", ".gbc"))]
            if len(roms) != 1:
                raise ValueError(f"{os.path.basename(src)} holds {len(roms)} ROMs; expected one")
            return z.read(roms[0])
    with open(src, "rb") as f:
        return f.read()


def check_gba(data, versions=None):
    versions = tracker_versions() if versions is None else versions
    if len(data) < 0xC0:
        return {"tracker": None, "supported": False, "verified": False, "game": None, "version": None,
                "reason": "Too short to be a GBA ROM"}
    code_bytes = data[0xAC:0xB0]
    game = GAME_CODES.get(code_bytes[:3].decode("latin-1"))
    code = int.from_bytes(code_bytes, "big")
    word = int.from_bytes(data[0xBC:0xC0], "big")
    name = versions.get((code, word))
    out = {"tracker": "ironmon-tracker", "game": game, "version": name, "verified": bool(name),
           "supported": bool(name), "reason": None}
    if not name:
        out["tracker"] = None
        lang = {"E": "English", "J": "Japanese", "D": "German", "F": "French", "I": "Italian", "S": "Spanish"}.get(
            chr(code_bytes[3]), "this")
        out["reason"] = (f"The Ironmon Tracker doesn't support the {lang} release of this game"
                         + (f" (version byte {data[0xBC]})" if lang == "English" else "")
                         if game else "Not a Gen 3 Pokemon ROM the Ironmon Tracker knows")
    return out


def check(src, versions=None):
    data = read_rom(src)
    if len(data) >= 0x150 and data[0x104:0x108] == bytes.fromhex("CEED6666"):     # Game Boy logo: Gen 1/2
        if GEN12 not in sys.path:
            sys.path.insert(0, GEN12)
        from gen12 import support as gb
        out = gb.check(data)
        out["tracker"] = "gen12" if out["supported"] else None
        return out
    return check_gba(data, versions)


if __name__ == "__main__":
    import json
    for p in sys.argv[1:]:
        print(p, json.dumps(check(p), ensure_ascii=False))
