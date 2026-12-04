"""Turns raw WRAM into a plain-dict snapshot of the game state.

Struct layouts follow pret's macros (pokered `party_struct`/`battle_struct`, pokecrystal the same names).
All multi-byte numbers on the Game Boy side are big-endian.
"""

# ---------------------------------------------------------------- struct layouts
# Gen 1 party_struct, 44 bytes
G1_PARTY = dict(size=44, species=0, hp=1, status=4, type1=5, type2=6, moves=8, otid=12, exp=14, dvs=27, pp=29,
                level=33, maxhp=34, stats=36, nstats=4)
# Gen 1 battle_struct (wBattleMon / wEnemyMon)
G1_BATTLE = dict(species=0, hp=1, partypos=3, status=4, type1=5, type2=6, moves=8, dvs=12, level=14, maxhp=15,
                 stats=17, nstats=4, pp=25)
# Gen 2 party_struct, 48 bytes
G2_PARTY = dict(size=48, species=0, item=1, moves=2, otid=6, exp=8, dvs=21, pp=23, happiness=27, pokerus=28,
                level=31, status=32, hp=34, maxhp=36, stats=38, nstats=5)
# Gen 2 battle_struct
G2_BATTLE = dict(species=0, item=1, moves=2, dvs=6, pp=8, happiness=12, level=13, status=14, hp=16, maxhp=18,
                 stats=20, nstats=5, type1=30, type2=31)

STAT_NAMES = {4: ["atk", "def", "spe", "spc"], 5: ["atk", "def", "spe", "spa", "spd"]}
NAME_LEN = 11  # nickname / OT name buffers, terminated by 0x50


def be(b):
    v = 0
    for x in b:
        v = (v << 8) | x
    return v


def bcd(b):
    v = 0
    for x in b:
        v = v * 100 + (x >> 4) * 10 + (x & 0xF)
    return v


def decode_text(raw, charmap):
    out = []
    for c in raw:
        if c == 0x50:  # string terminator
            break
        out.append(charmap.get(c, "?"))
    return "".join(out).strip()


def status_text(s):
    if s & 0x07:
        return "SLP"
    for bit, name in ((3, "PSN"), (4, "BRN"), (5, "FRZ"), (6, "PAR")):
        if s & (1 << bit):
            return name
    return None


def dvs(b):
    atk, dfn, spe, spc = b[0] >> 4, b[0] & 0xF, b[1] >> 4, b[1] & 0xF
    hp = ((atk & 1) << 3) | ((dfn & 1) << 2) | ((spe & 1) << 1) | (spc & 1)
    return {"hp": hp, "atk": atk, "def": dfn, "spe": spe, "spc": spc}


def is_shiny(d):
    return d["def"] == 10 and d["spe"] == 10 and d["spc"] == 10 and d["atk"] in (2, 3, 6, 7, 10, 11, 14, 15)


class Decoder:
    def __init__(self, game_data, memory):
        self.g = game_data
        self.m = memory
        self.a = game_data.addr
        self.gen = game_data.gen
        self.party_layout = G1_PARTY if self.gen == 1 else G2_PARTY
        self.battle_layout = G1_BATTLE if self.gen == 1 else G2_BATTLE

    # -- primitives ---------------------------------------------------------
    def u8(self, sym, off=0):
        return self.m.read(self.a[sym] + off, 1)[0]

    def blk(self, sym, length, off=0):
        return self.m.read(self.a[sym] + off, length)

    def text(self, sym, off=0, length=NAME_LEN):
        return decode_text(self.blk(sym, length, off), self.g.charmap)

    # -- mons ---------------------------------------------------------------
    def _moves(self, raw, L):
        out = []
        for i in range(4):
            mid = raw[L["moves"] + i]
            if mid == 0:
                continue
            pp = raw[L["pp"] + i]
            out.append({"id": mid, "name": self.g.move(mid), "pp": pp & 0x3F, "pp_ups": pp >> 6})
        return out

    def _stats(self, raw, L):
        names = STAT_NAMES[L["nstats"]]
        return {n: be(raw[L["stats"] + 2 * i:L["stats"] + 2 * i + 2]) for i, n in enumerate(names)}

    def _mon(self, raw, L, nickname=None, party=True):
        sp = raw[L["species"]]
        d = dvs(raw[L["dvs"]:L["dvs"] + 2])
        mon = {
            "species": self.g.species(sp),
            "nickname": nickname,
            "level": raw[L["level"]],
            "hp": be(raw[L["hp"]:L["hp"] + 2]),
            "max_hp": be(raw[L["maxhp"]:L["maxhp"] + 2]),
            "status": status_text(raw[L["status"]]),
            "stats": self._stats(raw, L),
            "moves": self._moves(raw, L),
            "dvs": d,
        }
        if "type1" in L:
            t1, t2 = raw[L["type1"]], raw[L["type2"]]
            mon["types"] = [self.g.type(t1)] if t1 == t2 else [self.g.type(t1), self.g.type(t2)]
        if self.gen == 2:
            mon["held_item"] = self.g.item(raw[L["item"]])
            mon["happiness"] = raw[L["happiness"]]
            mon["shiny"] = is_shiny(d)
        if party:
            mon["exp"] = be(raw[L["exp"]:L["exp"] + 3])
            mon["ot_id"] = be(raw[L["otid"]:L["otid"] + 2])
        return mon

    def _valid(self, mon):
        return mon["species"]["id"] != 0 and 1 <= mon["level"] <= 100 and 0 < mon["max_hp"] < 1000 \
            and mon["hp"] <= mon["max_hp"]

    def party(self):
        a = self.a
        count = self.u8("wPartyCount")
        if count > 6:
            return None
        L = self.party_layout
        nick_sym = "wPartyMonNicks" if self.gen == 1 else "wPartyMonNicknames"
        out = []
        for i in range(count):
            raw = self.m.read(a["wPartyMon1"] + i * L["size"], L["size"])
            mon = self._mon(raw, L, self.text(nick_sym, i * NAME_LEN))
            if not self._valid(mon):
                return None  # struct mid-update or garbage (title screen); skip this frame
            mon["slot"] = i + 1
            out.append(mon)
        return out

    def enemy_party(self):
        g1 = self.gen == 1
        count = self.u8("wEnemyPartyCount" if g1 else "wOTPartyCount")
        if count > 6:
            return []
        L = self.party_layout
        base = self.a["wEnemyMon1" if g1 else "wOTPartyMon1"]
        out = []
        for i in range(count):
            raw = self.m.read(base + i * L["size"], L["size"])
            sp = raw[L["species"]]
            if sp == 0:
                continue
            out.append({
                "slot": i + 1,
                "species": self.g.species(sp),
                "level": raw[L["level"]],
                "hp": be(raw[L["hp"]:L["hp"] + 2]),
                "max_hp": be(raw[L["maxhp"]:L["maxhp"] + 2]),
                "moves": [m["name"] for m in self._moves(raw, L)],
                "held_item": self.g.item(raw[L["item"]]) if not g1 else None,
            })
        return out

    def battle_mon(self, which):
        L = self.battle_layout
        sym = "wBattleMon" if which == "player" else "wEnemyMon"
        raw = self.m.read(self.a[sym], 32)
        if self.gen == 1:
            nick = self.text("wBattleMonNick" if which == "player" else "wEnemyMonNick")
        else:
            nick = self.text("wBattleMonNickname" if which == "player" else "wEnemyMonNickname")
        mon = self._mon(raw, L, nick, party=False)
        return mon if mon["species"]["id"] else None

    # -- world --------------------------------------------------------------
    def badges(self):
        if self.gen == 1:
            bits = self.u8("wObtainedBadges")
        else:
            bits = self.u8("wJohtoBadges") | (self.u8("wKantoBadges") << 8)
        names = [n for i, n in enumerate(self.g.badge_names) if bits & (1 << i)]
        return {"count": len(names), "names": names, "bits": bits}

    def location(self):
        if self.gen == 1:
            mid = self.u8("wCurMap")
            return {"group": None, "id": mid, "name": self.g.map_name(mid)}
        grp, mid = self.u8("wMapGroup"), self.u8("wMapNumber")
        return {"group": grp, "id": mid, "name": self.g.map_name(mid, grp)}

    def playtime(self):
        if self.gen == 1:
            h = self.u8("wPlayTimeHours")
            m, s = self.u8("wPlayTimeMinutes"), self.u8("wPlayTimeSeconds")
        else:
            h = be(self.blk("wGameTimeHours", 2))
            m, s = self.u8("wGameTimeMinutes"), self.u8("wGameTimeSeconds")
        return h * 3600 + m * 60 + s

    def player(self):
        if self.gen == 1:
            money = bcd(self.blk("wPlayerMoney", 3))
        else:
            money = be(self.blk("wMoney", 3))
        return {"name": self.text("wPlayerName", length=8), "id": be(self.blk("wPlayerID", 2)), "money": money}

    def bag(self):
        pockets = [("wNumBagItems", "wBagItems", 20)] if self.gen == 1 else [("wNumItems", "wItems", 20), ("wNumBalls", "wBalls", 12)]
        out = []
        for count_sym, list_sym, cap in pockets:
            n = self.u8(count_sym)
            if n > cap:
                continue
            raw = self.blk(list_sym, n * 2)
            for i in range(n):
                iid, qty = raw[2 * i], raw[2 * i + 1]
                if iid in (0, 0xFF):
                    break
                out.append({"id": iid, "name": self.g.item(iid), "qty": qty})
        return out

    def battle(self):
        if self.gen == 1:
            mode = self.u8("wIsInBattle")
            lost = mode == 0xFF
            kind = {1: "wild", 2: "trainer"}.get(mode, "lost" if lost else "none")
        else:
            mode = self.u8("wBattleMode")
            kind = {1: "wild", 2: "trainer"}.get(mode, "none")
        if kind in ("none", "lost"):
            return {"kind": kind}
        b = {"kind": kind}
        if self.gen == 1:
            b["player_slot"] = self.u8("wPlayerMonNumber") + 1
            b["enemy_slot"] = self.u8("wEnemyMonPartyPos") + 1
        else:
            b["player_slot"] = self.u8("wCurBattleMon") + 1
            b["enemy_slot"] = self.u8("wCurOTMon") + 1
        b["player_mon"] = self.battle_mon("player")
        # stat stages, 7 = unchanged: Gen 1 atk def spe spc acc eva, Gen 2 atk def spe spa spd acc eva
        names = ["atk", "def", "spe", "spc", "acc", "eva"] if self.gen == 1 else ["atk", "def", "spe", "spa", "spd", "acc", "eva"]
        sym = "wPlayerMonStatMods" if self.gen == 1 else "wPlayerStatLevels"
        if sym in self.a:
            raw = self.blk(sym, len(names))
            b["player_stages"] = {n: raw[i] - 7 for i, n in enumerate(names) if 1 <= raw[i] <= 13}
        b["enemy_mon"] = self.battle_mon("enemy")
        if kind == "trainer":
            if self.gen == 1:
                cid, tid = self.u8("wTrainerClass"), self.u8("wTrainerNo")
            else:
                cid, tid = self.u8("wOtherTrainerClass"), self.u8("wOtherTrainerID")
            b["trainer"] = {"class_id": cid, "class": self.g.trainer_class(cid), "const": self.g.trainer_const(cid), "id": tid}
            b["enemy_party"] = self.enemy_party()
        return b

    def snapshot(self):
        party = self.party()
        if party is None:
            return None
        return {
            "game": self.g.id,
            "gen": self.gen,
            "player": self.player(),
            "playtime": self.playtime(),
            "badges": self.badges(),
            "location": self.location(),
            "party": party,
            "battle": self.battle(),
            "bag": self.bag(),
        }
