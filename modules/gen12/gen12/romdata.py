"""Static game data read from the running seed's own ROM: move stats, base stats and growth rates, evolutions and
learn levels, and the type chart. The randomizer rewrites these tables in place, so reading them from the ROM
(instead of a vanilla copy) shows the seed's real values.

The bridge (lua/gen12_bridge.lua) writes the ROM banks that hold them to <runtime>/romdata.bin once per loaded ROM:
    "G12R", u8 format (1), u8 bank count, then per bank: u8 bank number, 0x4000 bytes
Addresses come from the pret symbol files (gen12/data/symbols.json "rom": label -> [bank, address]).

Ironmon-fair: the panel uses this only for your own Pokemon (its moves, exp curve, evolution and learn levels),
the same things the Gen 3 Tracker shows. Nothing here reads the enemy's party or a trainer's team.
"""
import os

from . import games

BANK = 0x4000
FORMAT = 1
# The banks the bridge dumps for each generation (keep in step with ROM_BANKS in lua/gen12_bridge.lua)
ROM_BANKS = {1: [0x01, 0x0E, 0x0F], 2: [0x0D, 0x10, 0x14]}

# Experience for level n, by growth rate (the games' own formulas; rates 1 and 2 are unused in Gen 1)
GROWTH = {
    0: lambda n: n ** 3,                                          # medium fast
    1: lambda n: 3 * n ** 3 // 4 + 10 * n ** 2 - 30,              # slightly fast
    2: lambda n: 3 * n ** 3 // 4 + 20 * n ** 2 - 70,              # slightly slow
    3: lambda n: 6 * n ** 3 // 5 - 15 * n ** 2 + 100 * n - 140,   # medium slow
    4: lambda n: 4 * n ** 3 // 5,                                 # fast
    5: lambda n: 5 * n ** 3 // 4,                                 # slow
}


def exp_for_level(rate, level):
    if level <= 1:
        return 0
    return max(0, GROWTH.get(rate, GROWTH[0])(level))


def parse_file(data):
    """{bank: bytes} from romdata.bin contents, or None when it isn't one."""
    if len(data) < 6 or data[:4] != b"G12R" or data[4] != FORMAT:
        return None
    out, pos = {}, 6
    for _ in range(data[5]):
        if pos + 1 + BANK > len(data):
            return None
        out[data[pos]] = data[pos + 1:pos + 1 + BANK]
        pos += 1 + BANK
    return out


class RomData:
    """Tables for one game from its dumped banks. Missing banks leave the matching lookups empty."""

    def __init__(self, game_id, banks):
        self.game = games.GameData(game_id)
        self.gen = self.game.gen
        self.banks = banks
        self.sym = games.SYMBOLS[game_id].get("rom", {})

    # -- raw access -------------------------------------------------------
    def _at(self, label, length, index=0, size=0):
        if label not in self.sym:
            return None
        bank, addr = self.sym[label]
        data = self.banks.get(bank)
        if data is None:
            return None
        off = (addr - (0 if bank == 0 else BANK)) + index * size
        if off < 0 or off + length > len(data):
            return None
        return data[off:off + length]

    def _bank_ptr(self, bank, ptr, length=64):
        data = self.banks.get(bank)
        off = ptr - BANK
        if data is None or not 0 <= off < len(data):
            return b""
        return data[off:off + length]

    # -- moves ---------------------------------------------------------------
    def move(self, move_id):
        """{type, power, accuracy (%), pp} for a move id, or None."""
        if not move_id:
            return None
        size = 6 if self.gen == 1 else 7
        raw = self._at("Moves", size, move_id - 1, size)
        if raw is None:
            return None
        return {"type": self.game.type(raw[3]), "power": raw[2], "accuracy": round(raw[4] * 100 / 255), "pp": raw[5],
                "effect": raw[1]}

    # -- base stats ------------------------------------------------------------
    def _base(self, species_id):
        """Raw base-stats entry for a species id as stored in memory (Gen 1: internal index)."""
        if self.gen == 1:
            dex = self.game.species(species_id).get("dex")
            if not dex:
                return None
            if dex == 151 and "MewBaseStats" in self.sym:
                return self._at("MewBaseStats", 28)
            return self._at("BaseStats", 28, dex - 1, 28)
        return self._at("BaseData", 32, species_id - 1, 32)

    def types(self, species_id):
        """The species' types (Gen 2's party struct has none), or None."""
        raw = self._base(species_id)
        if raw is None:
            return None
        t1, t2 = (raw[6], raw[7]) if self.gen == 1 else (raw[7], raw[8])
        return [self.game.type(t1)] if t1 == t2 else [self.game.type(t1), self.game.type(t2)]

    def growth_rate(self, species_id):
        raw = self._base(species_id)
        if raw is None:
            return None
        return raw[19] if self.gen == 1 else raw[22]

    def exp_progress(self, species_id, level, exp):
        """{"to_next", "next_level", "percent"} from the species' growth rate, or None (level 100: to_next 0)."""
        rate = self.growth_rate(species_id)
        if rate is None or not level:
            return None
        if level >= 100:
            return {"to_next": 0, "next_level": None, "percent": 100}
        lo, hi = exp_for_level(rate, level), exp_for_level(rate, level + 1)
        span = max(1, hi - lo)
        return {"to_next": max(0, hi - (exp or 0)), "next_level": level + 1,
                "percent": max(0, min(100, (100 * ((exp or 0) - lo)) // span))}

    # -- evolutions and learn levels ----------------------------------------------
    def evos_and_moves(self, species_id):
        """(evolutions, learn levels) for a species. Each evolution is {"method", "level"|"item"|..., "into"}."""
        label = "EvosMovesPointerTable" if self.gen == 1 else "EvosAttacksPointers"
        if label not in self.sym:
            return [], []
        ptr_raw = self._at(label, 2, species_id - 1, 2)
        if ptr_raw is None:
            return [], []
        ptr = ptr_raw[0] | ptr_raw[1] << 8
        data = self._bank_ptr(self.sym[label][0], ptr, 128)
        evos, i = [], 0
        while i < len(data) and data[i] != 0:
            kind = data[i]
            if self.gen == 1:
                if kind == 1 and i + 2 < len(data):
                    evos.append({"method": "level", "level": data[i + 1], "into": self.game.species(data[i + 2])["name"]}); i += 3
                elif kind == 2 and i + 3 < len(data):
                    evos.append({"method": "item", "item": self.game.item(data[i + 1]), "level": data[i + 2],
                                 "into": self.game.species(data[i + 3])["name"]}); i += 4
                elif kind == 3 and i + 2 < len(data):
                    evos.append({"method": "trade", "into": self.game.species(data[i + 2])["name"]}); i += 3
                else:
                    return evos, []
            else:
                if kind == 1 and i + 2 < len(data):
                    evos.append({"method": "level", "level": data[i + 1], "into": self.game.species(data[i + 2])["name"]}); i += 3
                elif kind == 2 and i + 2 < len(data):
                    evos.append({"method": "item", "item": self.game.item(data[i + 1]), "into": self.game.species(data[i + 2])["name"]}); i += 3
                elif kind == 3 and i + 2 < len(data):
                    evos.append({"method": "trade", "into": self.game.species(data[i + 2])["name"]}); i += 3
                elif kind == 4 and i + 2 < len(data):
                    when = {1: "", 2: " (day)", 3: " (night)"}.get(data[i + 1], "")
                    evos.append({"method": "happiness", "when": when.strip(" ()") or None,
                                 "into": self.game.species(data[i + 2])["name"]}); i += 3
                elif kind == 5 and i + 3 < len(data):
                    evos.append({"method": "stats", "level": data[i + 1], "into": self.game.species(data[i + 3])["name"]}); i += 4
                else:
                    return evos, []
        i += 1
        levels = []
        while i + 1 < len(data) and data[i] != 0:
            levels.append(data[i])
            i += 2
        return evos, levels

    # -- type chart ------------------------------------------------------------------
    def type_chart(self):
        """{(attacking type name, defending type name): multiplier} for every non-neutral pair."""
        label = "TypeEffects" if self.gen == 1 else "TypeMatchups"
        raw = self._at(label, 3 * 130)
        out = {}
        if raw is None:
            return out
        i = 0
        while i + 2 < len(raw):
            a = raw[i]
            if a == 0xFF:
                break
            if a == 0xFE:            # Gen 2: the Foresight separator, ghost immunities follow
                i += 1
                continue
            out[(self.game.type(a), self.game.type(raw[i + 1]))] = raw[i + 2] / 10
            i += 3
        return out

    def effectiveness(self, move_type, defender_types, chart=None):
        chart = self.type_chart() if chart is None else chart
        m = 1.0
        for t in dict.fromkeys(defender_types or []):
            m *= chart.get((move_type, t), 1.0)
        return m


class RomFile:
    """Re-reads <runtime>/romdata.bin when it changes; .data(game) gives a RomData or None."""

    def __init__(self, path):
        self.path = path
        self._mtime = None
        self._banks = None
        self._cache = {}

    def data(self, game_id):
        try:
            mtime = os.stat(self.path).st_mtime_ns
        except OSError:
            return None
        if mtime != self._mtime:
            with open(self.path, "rb") as f:
                self._banks = parse_file(f.read())
            self._mtime, self._cache = mtime, {}
        if not self._banks:
            return None
        if game_id not in self._cache:
            self._cache[game_id] = RomData(game_id, self._banks)
        return self._cache[game_id]
