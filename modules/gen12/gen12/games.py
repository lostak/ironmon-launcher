"""Game identification and per-game static data for Red, Blue, Yellow, Gold, Silver and Crystal."""
import json, os

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def _load(name):
    with open(os.path.join(_DATA, name), encoding="utf-8") as f:
        return json.load(f)


SYMBOLS = _load("symbols.json")
_NAMES = _load("names.json")

# Cartridge header title at 0x134 (the randomizer leaves the header alone). Longest prefixes first.
TITLES = [
    ("POKEMON YELLOW", "yellow"), ("POKEMON RED", "red"), ("POKEMON BLUE", "blue"),
    ("POKEMON_GLD", "gold"), ("POKEMON_SLV", "silver"), ("PM_CRYSTAL", "crystal"),
]

GAMES = {
    "red": {"name": "Red", "gen": 1},
    "blue": {"name": "Blue", "gen": 1},
    "yellow": {"name": "Yellow", "gen": 1},
    "gold": {"name": "Gold", "gen": 2},
    "silver": {"name": "Silver", "gen": 2},
    "crystal": {"name": "Crystal", "gen": 2},
}


def detect(rom_header):
    """Game id from the first 0x150+ bytes of a ROM (or the whole file), or None."""
    title = bytes(rom_header[0x134:0x144]).split(b"\x00")[0].decode("ascii", "replace")
    for prefix, gid in TITLES:
        if title.startswith(prefix):
            return gid
    return None


def detect_file(path):
    with open(path, "rb") as f:
        return detect(f.read(0x150))


class GameData:
    """Addresses and name tables for one game."""

    def __init__(self, game_id):
        if game_id not in GAMES:
            raise ValueError(f"unknown Gen 1/2 game {game_id!r}; expected one of {', '.join(GAMES)}")
        self.id = game_id
        self.name = GAMES[game_id]["name"]
        self.gen = GAMES[game_id]["gen"]
        self.addr = SYMBOLS[game_id]["addr"]
        n = _NAMES["gen1" if self.gen == 1 else "gen2"]
        self.moves = n["moves"]
        self.types = {int(k): v for k, v in n["types"].items()}
        self.badge_names = n["badges"]
        self.charmap = {int(k): v for k, v in n["charmap"].items()}
        if self.gen == 1:
            self._species = {int(k): v for k, v in n["species"].items()}
            self.items = n["items"]
            self.tmhm = {int(k): v for k, v in n["tmhm"].items()}
            self.maps = {int(k): v for k, v in n["maps_yellow" if game_id == "yellow" else "maps_red"].items()}
            self.classes = {int(k): v for k, v in n["classes"].items()}
        else:
            self._species = {int(k): {"name": v, "dex": int(k)} for k, v in n["species"].items()}
            self.items = n["items_crystal" if game_id == "crystal" else "items_gold"]
            self.tmhm = {}
            self.maps = n["maps_crystal" if game_id == "crystal" else "maps_gold"]
            self.classes = {int(k): v for k, v in n["classes_crystal" if game_id == "crystal" else "classes_gold"].items()}
        self.class_ids = {v["const"]: k for k, v in self.classes.items()}

    # -- lookups -----------------------------------------------------------
    def species(self, sid):
        """{'id', 'name', 'dex'} for a species id as stored in memory (Gen 1: internal index)."""
        s = self._species.get(sid)
        if not s:
            return {"id": sid, "name": f"#{sid}", "dex": None}
        return {"id": sid, "name": s["name"], "dex": s["dex"]}

    def move(self, mid):
        if mid == 0:
            return None
        return self.moves[mid - 1] if 0 < mid <= len(self.moves) else f"Move {mid}"

    def item(self, iid):
        if iid == 0:
            return None
        if iid in self.tmhm:
            return self.tmhm[iid]
        return self.items[iid - 1] if 0 < iid <= len(self.items) else f"Item {iid}"

    def type(self, tid):
        return self.types.get(tid, f"Type {tid}")

    def map_name(self, map_id, group=None):
        if self.gen == 1:
            return self.maps.get(map_id, f"Map {map_id}")
        return self.maps.get(f"{group}:{map_id}", f"Map {group}:{map_id}")

    def trainer_class(self, cid):
        c = self.classes.get(cid)
        return c["name"] if c else f"Class {cid}"

    def trainer_const(self, cid):
        c = self.classes.get(cid)
        return c["const"] if c else None
