"""The Pokedex tab (the owner, 2026-12-07): each Gen 3 game's own data, read from the player's own clean ROM.

Nothing is downloaded and nothing is scraped: species (types, base stats, abilities, growth, egg groups, held items),
evolutions, level-up and TM/HM moves, moves (type, power, accuracy, PP, priority, description), abilities and the
type chart all come from the clean ROM in ROM\\<Game>. Each species and move links out to Bulbapedia, Serebii and
PokemonDB for everything else (flavour text, locations, sprites).

Fair for Ironmon: only the clean ROM is read, never the randomized seed or its log, so the Dex shows the original
game. The page says so: in a randomized run, types, stats, abilities and movesets are different.

Finding the data: each table is found by a signature (Bulbasaur's stats, "BULBASAUR", Pound's move entry, the
start of the type chart...) rather than fixed offsets, so every revision works (Emerald, FireRed/LeafGreen 1.0 and
1.1, Ruby/Sapphire). Two tables with no good signature (TM/HM compatibility, move descriptions) come from Randomizer
ZX's own gen3_offsets.ini in its jar, by game code and revision. The result is checked against the Tracker-derived
species.json (every species' base stat total) and dexnames.json (every move's name) before it's used, then cached in
data\\cache\\dex-<game>-<rom>.json."""
import hashlib
import json
import os
import re
import struct
import threading
import zipfile

from . import catalog, core

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = 2   # bump when the extracted format changes (old caches are ignored)
_lock = threading.Lock()


class DexError(RuntimeError):
    pass


# ---------------------------------------------------------------- text
CH = {0: " "}
CH.update({0xBB + i: c for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")})
CH.update({0xD5 + i: c for i, c in enumerate("abcdefghijklmnopqrstuvwxyz")})
CH.update({0xA1 + i: c for i, c in enumerate("0123456789")})
CH.update({0xAB: "!", 0xAC: "?", 0xAD: ".", 0xAE: "-", 0xB0: "…", 0xB1: "“", 0xB2: "”", 0xB3: "‘",
           0xB4: "'", 0xB5: "♂", 0xB6: "♀", 0xB8: ",", 0xBA: "/", 0x1B: "é", 0xFE: "\n", 0x5C: "(",
           0x5D: ")", 0xF0: ":", 0x2D: "&", 0x34: "Lv", 0x35: "=", 0x36: ";", 0xB7: "$", 0xB9: "×"})
ENC = {v: k for k, v in CH.items() if len(v) == 1}


def enc(s):
    return bytes(ENC[c] for c in s)


def dec(b):
    return _dec(b).replace("POKéMON", "Pokémon").replace("POKé", "Poké")


_TYPE_WORD = re.compile(r"\b(NORMAL|FIGHTING|FLYING|POISON|GROUND|ROCK|BUG|GHOST|STEEL|FIRE|WATER|GRASS|ELECTRIC|PSYCHIC|ICE|DRAGON|DARK)\b")


def desc_text(b):
    """A description as the game writes it, one line, with its capitalised type names ("Ups GRASS moves") in Title case."""
    return _TYPE_WORD.sub(lambda m: m.group(1).title(), dec(b).replace("\n", " "))


def _dec(b):
    out = []
    for x in b:
        if x == 0xFF:
            break
        out.append(CH.get(x, ""))
    return "".join(out)


def _find(d, pat):
    i, res = 0, []
    while True:
        i = d.find(pat, i)
        if i < 0:
            return res
        res.append(i)
        i += 1


def _one(hits, what):
    if not hits:
        raise DexError(f"Couldn't find {what} in this ROM.")
    return hits[0]


# ---------------------------------------------------------------- constants (Gen 3)
TYPES = ["Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug", "Ghost", "Steel", "???", "Fire", "Water",
         "Grass", "Electric", "Psychic", "Ice", "Dragon", "Dark"]
PHYSICAL = {"Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug", "Ghost", "Steel"}
GROWTH = ["Medium Fast", "Erratic", "Fluctuating", "Medium Slow", "Fast", "Slow"]
EGG = ["", "Monster", "Water 1", "Bug", "Flying", "Field", "Fairy", "Grass", "Human-Like", "Water 3", "Mineral",
       "Amorphous", "Water 2", "Ditto", "Dragon", "Undiscovered"]
STATS = ["HP", "Attack", "Defense", "Sp. Atk", "Sp. Def", "Speed"]


def _gender(g):
    if g == 255:
        return "Genderless"
    if g == 0:
        return "Always male"
    if g == 254:
        return "Always female"
    f = round(g / 256 * 8) * 12.5   # the ratios are eighths (31 = 12.5% female)
    return f"{100 - f:g}% male, {f:g}% female"


def _evo_text(method, param, items):
    if method in (1, 2, 3):
        return "Friendship" + {2: " (day)", 3: " (night)"}.get(method, "")
    if method == 4:
        return f"Level {param}"
    if method == 5:
        return "Trade"
    if method == 6:
        return f"Trade holding {items.get(param, 'an item')}"
    if method == 7:
        return items.get(param, "An item")
    if method in (8, 9, 10):
        return f"Level {param}, " + {8: "Attack > Defense", 9: "Attack = Defense", 10: "Attack < Defense"}[method]
    if method in (11, 12):
        return f"Level {param} (depends on personality)"
    if method == 13:
        return f"Level {param}"
    if method == 14:
        return f"Level {param}, with an empty party slot and a Poke Ball"
    if method == 15:
        return f"Level up with high Beauty"
    return "Special"


# ---------------------------------------------------------------- randomizer's offsets (two tables only)
def _zx_ini(code, version):
    """{key: value} of Randomizer ZX's gen3_offsets.ini section for this game code + revision, or {}."""
    try:
        with zipfile.ZipFile(core.JAR) as z:
            text = z.read("com/dabomstew/pkrandom/config/gen3_offsets.ini").decode("utf-8", "replace")
    except (OSError, KeyError, zipfile.BadZipFile):
        return {}
    for sec in re.split(r"\n(?=\[)", text):
        kv = dict(re.findall(r"^(\w+)=([^\r\n]*)", sec, re.M))
        if kv.get("Game") == code and str(kv.get("Version")) == str(version):
            return kv
    return {}


# ---------------------------------------------------------------- extraction
def extract(d):
    """All of the Dex's data from one clean Gen 3 ROM's bytes. Raises DexError if a table isn't where it should be."""
    u8 = lambda o: d[o]
    u16 = lambda o: struct.unpack_from("<H", d, o)[0]
    u32 = lambda o: struct.unpack_from("<I", d, o)[0]
    ptr = lambda o: u32(o) - 0x08000000
    code, version = d[0xAC:0xB0].decode("ascii", "replace"), d[0xBC]

    names = _one([h - 11 for h in _find(d, enc("BULBASAUR") + b"\xff") if dec(d[h + 11:h + 22]) == "IVYSAUR"],
                 "the species names")
    stats = _one([h - 28 for h in _find(d, bytes([45, 49, 49, 45, 65, 65, 12, 3]))], "the base stats")
    moves = _one([h - 12 for h in _find(d, bytes([0, 40, 0, 100, 35])) if d[h - 12:h] == bytes(12)], "the move data")
    mnames = _one([h - 13 for h in _find(d, enc("POUND") + b"\xff") if dec(d[h + 13:h + 26]) == "KARATE CHOP"],
                  "the move names")
    anames = _one([h - 13 for h in _find(d, enc("STENCH") + b"\xff") if dec(d[h + 13:h + 26]) == "DRIZZLE"],
                  "the ability names")
    adesc0 = _one(_find(d, enc("No special ability.") + b"\xff"), "the ability descriptions")
    adesc = _one(_find(d, struct.pack("<I", 0x08000000 + adesc0)), "the ability description table")
    items = _one([h - 44 for h in _find(d, enc("MASTER BALL") + b"\xff")], "the items")
    evos = _one([h - 40 for h in _find(d, bytes([4, 0, 16, 0, 2, 0, 0, 0]) + bytes(32) + bytes([4, 0, 32, 0, 3, 0, 0, 0]))],
                "the evolutions")
    tms = _one(_find(d, bytes([0x08, 0x01, 0x51, 0x01, 0x60, 0x01])), "the TM list")
    natdex = _one(_find(d, b"".join(struct.pack("<H", i) for i in range(1, 252))), "the National Dex order")
    chart = _one(_find(d, bytes([0, 5, 5, 0, 8, 5, 10, 10, 5])), "the type chart")
    # level-up learnsets: a pointer table; Bulbasaur's list starts Tackle Lv1, Growl Lv4
    cands = []
    for h in _find(d, bytes([0x21, 0x02, 0x2D, 0x08])):
        cands += [q - 4 for q in _find(d, struct.pack("<I", 0x08000000 + h))]
    ini = _zx_ini(code, version)

    def learnset(table, i):
        o, out = ptr(table + 4 * i), []
        if not 0 <= o < len(d):
            return None
        for _ in range(64):
            v = u16(o)
            if v == 0xFFFF:
                return out
            out.append((v >> 9, v & 0x1FF))
            o += 2
        return None

    nat_of = {i: u16(natdex + 2 * (i - 1)) for i in range(1, 412)}
    by_name = {_norm(x["name"]): x for x in _species_json()}   # species.json is in the Tracker's order, not the Dex's
    # the learnset table whose lists match the Tracker's level lists best (the pointer also appears elsewhere)
    learn = next((t for t in cands if (learnset(t, 4) or [None])[0] == (1, 10)  # Charmander: Scratch Lv1
                  and (learnset(t, 7) or [None])[0] == (1, 33)), None)               # Squirtle: Tackle Lv1
    if learn is None:
        raise DexError("Couldn't find the level-up moves in this ROM.")
    tmmoves = [u16(tms + 2 * k) for k in range(58)]
    tmcompat = int(ini["PokemonTMHMCompat"], 16) if ini.get("PokemonTMHMCompat") else None
    mdesc = int(ini["MoveDescriptions"], 16) if ini.get("MoveDescriptions") else None

    def item_name(i):
        return _title(dec(d[items + 44 * i:items + 44 * i + 14]))
    item_names = {i: item_name(i) for i in range(1, 377) if items + 44 * i + 14 <= len(d)}
    abil_names = _names()["abilities"]
    abilities = [{"id": a, "name": abil_names[a - 1] if a <= len(abil_names) else _title(dec(d[anames + 13 * a:anames + 13 * a + 13])),
                  "desc": desc_text(d[ptr(adesc + 4 * a):ptr(adesc + 4 * a) + 120])} for a in range(1, 78)]
    move_names = _names()["moves"]
    mv = []
    for m in range(1, 355):
        o = moves + 12 * m
        t = TYPES[u8(o + 2)] if u8(o + 2) < len(TYPES) else "???"
        rom_name = dec(d[mnames + 13 * m:mnames + 13 * m + 13])
        name = move_names[m - 1]
        if re.sub(r"[^A-Z]", "", name.upper()) != re.sub(r"[^A-Z]", "", rom_name.upper()):
            raise DexError(f"Move {m} reads as {rom_name!r}, not {name}: this ROM doesn't look like a clean one.")
        desc = ""
        if mdesc is not None:
            p = ptr(mdesc + 4 * (m - 1))
            if 0 <= p < len(d):
                desc = desc_text(d[p:p + 200])
        mv.append({"id": m, "name": name, "type": t, "power": u8(o + 1), "acc": u8(o + 3), "pp": u8(o + 4),
                   "chance": u8(o + 5), "prio": struct.unpack_from("<b", d, o + 7)[0],
                   "cat": "Status" if not u8(o + 1) else ("Physical" if t in PHYSICAL else "Special"),
                   "contact": bool(u8(o + 8) & 1), "desc": desc})
    sp = []
    by_internal = {}
    for i in range(1, 412):
        n = nat_of[i]
        if not 1 <= n <= 386:
            continue
        o = stats + 28 * i
        st = list(d[o:o + 6])
        st = [st[0], st[1], st[2], st[4], st[5], st[3]]   # HP Atk Def SpA SpD Spe
        bst = sum(st)
        want = by_name.get(_norm(dec(d[names + 11 * i:names + 11 * i + 11])))
        if not want:
            raise DexError(f"Species {i} reads as {dec(d[names + 11 * i:names + 11 * i + 11])!r}: this ROM doesn't look clean.")
        if bst != want["bst"]:
            raise DexError(f"{want['name']}'s stats don't add up to {want['bst']} in this ROM: it doesn't look clean.")
        t1, t2 = TYPES[d[o + 6]], TYPES[d[o + 7]]
        held = [item_names.get(u16(o + 12)), item_names.get(u16(o + 14))]
        rec = {"n": n, "i": i, "name": want["name"].replace("Nidoran F", "Nidoran♀").replace("Nidoran M", "Nidoran♂"), "types": [t1] if t1 == t2 else [t1, t2], "stats": st, "bst": bst,
               "abilities": [abilities[a - 1]["name"] for a in (d[o + 22], d[o + 23]) if a],
               "catch": d[o + 8], "exp": d[o + 9], "gender": _gender(d[o + 16]), "eggSteps": d[o + 17] * 256,
               "friendship": d[o + 18], "growth": GROWTH[d[o + 19]] if d[o + 19] < len(GROWTH) else "?",
               "egg": [g for g in dict.fromkeys([EGG[x] for x in (d[o + 20], d[o + 21]) if x < len(EGG)]) if g],
               "held": [h for h in held if h], "evYield": [(u16(o + 10) >> (2 * k)) & 3 for k in (0, 1, 2, 4, 5, 3)],
               "legendary": bool(want.get("legendary")),
               "learn": [[lv, m] for lv, m in (learnset(learn, i) or [])],
               "evos": [], "from": None, "tm": []}
        if tmcompat is not None:
            bits = int.from_bytes(d[tmcompat + 8 * i:tmcompat + 8 * i + 8], "little")
            rec["tm"] = [k for k in range(58) if bits >> k & 1]
        by_internal[i] = rec
        sp.append(rec)
    for i, rec in by_internal.items():
        for k in range(5):
            o = evos + 40 * i + 8 * k
            method, param, target = u16(o), u16(o + 2), u16(o + 4)
            if not method or target not in by_internal:
                continue
            rec["evos"].append({"to": by_internal[target]["n"], "how": _evo_text(method, param, item_names)})
            by_internal[target]["from"] = rec["n"]
    sp.sort(key=lambda r: r["n"])
    eff = []
    o = chart
    while d[o] != 0xFF and len(eff) < 200:
        if d[o] == 0xFE:   # Foresight's marker: the rows after it are the ones Foresight removes
            o += 3
            continue
        eff.append([TYPES[d[o]], TYPES[d[o + 1]], d[o + 2] / 10])
        o += 3
    return {"version": VERSION, "code": code, "revision": version, "species": sp, "moves": mv, "abilities": abilities,
            "tms": [{"tm": (f"TM{k + 1:02d}" if k < 50 else f"HM{k - 49:02d}"), "move": m} for k, m in enumerate(tmmoves)],
            "chart": eff, "types": [t for t in TYPES if t != "???"],
            "hasTmCompat": tmcompat is not None, "hasMoveText": mdesc is not None}


def _norm(s):
    return re.sub(r"[^A-Z0-9]", "", s.upper().replace("♀", "F").replace("♂", "M"))


def _title(s):
    words = s.title().replace("Pp", "PP").replace("Hp", "HP").replace("Tm", "TM").replace("Hm", "HM")
    return words.replace("Poké", "Poké").replace("'S", "'s")


_cache = {}


def _species_json():
    if "species" not in _cache:
        with open(os.path.join(HERE, "species.json"), encoding="utf-8") as f:
            _cache["species"] = json.load(f)["species"]
    return _cache["species"]


def _names():
    if "names" not in _cache:
        with open(os.path.join(HERE, "dexnames.json"), encoding="utf-8") as f:
            _cache["names"] = json.load(f)
    return _cache["names"]


# ---------------------------------------------------------------- per game
SIBLINGS = {"firered": ["leafgreen"], "leafgreen": ["firered"], "emerald": ["ruby", "sapphire"],
            "ruby": ["sapphire", "emerald"], "sapphire": ["ruby", "emerald"]}


def _rom_for(game_id):
    """(game the data comes from, its clean ROM path) for this game, or a sibling's, or (None, None)."""
    for g in [game_id] + SIBLINGS.get(game_id, []):
        try:
            hit = core.find_rom(g)
        except Exception:
            hit = None
        if hit and hit.get("ok"):
            return g, hit["path"]
    return None, None


def data(game_id):
    """{game, from, note?, species, moves, abilities, tms, chart, types, links} or {error}. Cached on disk per ROM."""
    g = catalog.GAME.get(game_id)
    if not g:
        return {"error": "Pick a game."}
    if g["gen"] != 3:
        return {"error": f"The Pokedex reads Gen 3 games for now (Ruby, Sapphire, Emerald, FireRed, LeafGreen). "
                         f"{g['name']} is Gen {g['gen']}."}
    src, path = _rom_for(game_id)
    if not path:
        return {"error": f"The Pokedex reads a game's data from your own clean ROM, and there's no {g['name']} ROM "
                         f"yet. Add one, or put it in ROM\\{g['name']} (the launcher never downloads ROMs).",
                "needsRom": True}
    st = os.stat(path)
    key = hashlib.sha1(f"{path}|{st.st_size}|{int(st.st_mtime)}|{VERSION}".encode()).hexdigest()[:12]
    cache = os.path.join(core.CACHE, f"dex-{src}-{key}.json")
    with _lock:
        out = core.load_json(cache, None) if os.path.exists(cache) else None
        if not out or out.get("version") != VERSION:
            try:
                rom = core.require_romtools().roms.read_rom_bytes(path)
            except Exception as e:
                return {"error": f"Couldn't read {os.path.basename(path)}: {e}"}
            try:
                out = extract(rom)
            except DexError as e:
                return {"error": str(e)}
            core.save_json(cache, out)
    out = dict(out, game=g["name"], gameId=game_id, source=catalog.GAME[src]["name"])
    if src != game_id:
        out["note"] = (f"From your {catalog.GAME[src]['name']} ROM: you have no {g['name']} ROM, and its data is the "
                       "same apart from a few moves and version exclusives.")
    return out


def links(name, n, kind="species"):
    """Where to read more: Bulbapedia, Serebii, PokemonDB."""
    from urllib.parse import quote
    if kind == "move":
        return {"Bulbapedia": f"https://bulbapedia.bulbagarden.net/wiki/{quote(name.replace(' ', '_'))}_(move)",
                "Serebii": f"https://www.serebii.net/attackdex/{re.sub(r'[^a-z]', '', name.lower())}.shtml",
                "PokemonDB": f"https://pokemondb.net/move/{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}"}
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower().replace("♀", "-f").replace("♂", "-m")
                  .replace("'", "").replace(".", "")).strip("-")
    return {"Bulbapedia": f"https://bulbapedia.bulbagarden.net/wiki/{quote(name.replace(' ', '_'))}_(Pok%C3%A9mon)",
            "Serebii": f"https://www.serebii.net/pokedex-rs/{n:03d}.shtml",
            "PokemonDB": f"https://pokemondb.net/pokedex/{slug}"}


def current_game():
    """The game the Dex opens on: the one being played or last played, else the first Gen 3 game with a ROM."""
    last = (core.state().get("last") or {}).get("game")
    if last in catalog.GAME:
        return last
    for g in catalog.GAMES:
        if g["gen"] == 3 and _rom_for(g["id"])[1]:
            return g["id"]
    return "emerald"
