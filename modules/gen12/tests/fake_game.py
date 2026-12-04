"""Builds synthetic WRAM images laid out exactly as the pret disassemblies document, for tests.

Nothing here comes from a ROM: values are written at the symbol addresses in gen12/data/symbols.json
using the struct layouts in pret's party_struct / battle_struct macros.
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gen12 import games, decode  # noqa: E402


class FakeGame:
    def __init__(self, game_id):
        self.g = games.GameData(game_id)
        self.a = self.g.addr
        self.gen = self.g.gen
        self.ram = bytearray(0x2000)
        self.rev = {}
        for code, ch in self.g.charmap.items():
            if len(ch) == 1 and ch not in self.rev:
                self.rev[ch] = code
        self.PL = decode.G1_PARTY if self.gen == 1 else decode.G2_PARTY
        self.BL = decode.G1_BATTLE if self.gen == 1 else decode.G2_BATTLE
        # sane defaults
        self.set_player("ASH", 12345, 3000)
        self.set_time(1, 2, 3)

    # -- raw writes ---------------------------------------------------------
    def w8(self, addr, v):
        self.ram[addr - 0xC000] = v & 0xFF

    def wbe(self, addr, v, n):
        for i in range(n):
            self.w8(addr + i, (v >> (8 * (n - 1 - i))) & 0xFF)

    def wtext(self, addr, s, n=11):
        codes = [self.rev[c] for c in s.upper()] + [0x50]
        for i in range(n):
            self.w8(addr + i, codes[i] if i < len(codes) else 0x50)

    def sym(self, name):
        return self.a[name]

    # -- species ids ----------------------------------------------------------
    def sid(self, name):
        for k, v in self.g._species.items():
            if v["name"].lower() == name.lower():
                return k
        raise KeyError(name)

    def mid(self, move):
        return self.g.moves.index(move) + 1

    # -- world ----------------------------------------------------------------
    def set_player(self, name, pid, money):
        self.wtext(self.sym("wPlayerName"), name, 8)
        self.wbe(self.sym("wPlayerID"), pid, 2)
        if self.gen == 1:
            digits = f"{money:06d}"
            for i in range(3):
                self.w8(self.sym("wPlayerMoney") + i, (int(digits[2 * i]) << 4) | int(digits[2 * i + 1]))
        else:
            self.wbe(self.sym("wMoney"), money, 3)

    def set_time(self, h, m, s):
        if self.gen == 1:
            self.w8(self.sym("wPlayTimeHours"), h)
            self.w8(self.sym("wPlayTimeMinutes"), m)
            self.w8(self.sym("wPlayTimeSeconds"), s)
        else:
            self.wbe(self.sym("wGameTimeHours"), h, 2)
            self.w8(self.sym("wGameTimeMinutes"), m)
            self.w8(self.sym("wGameTimeSeconds"), s)

    def set_badges(self, bits):
        if self.gen == 1:
            self.w8(self.sym("wObtainedBadges"), bits)
        else:
            self.w8(self.sym("wJohtoBadges"), bits & 0xFF)
            self.w8(self.sym("wKantoBadges"), bits >> 8)

    def set_map(self, map_id, group=None):
        if self.gen == 1:
            self.w8(self.sym("wCurMap"), map_id)
        else:
            self.w8(self.sym("wMapGroup"), group)
            self.w8(self.sym("wMapNumber"), map_id)

    def set_bag(self, items):
        cnt, lst = ("wNumBagItems", "wBagItems") if self.gen == 1 else ("wNumItems", "wItems")
        self.w8(self.sym(cnt), len(items))
        for i, (iid, q) in enumerate(items):
            self.w8(self.sym(lst) + 2 * i, iid)
            self.w8(self.sym(lst) + 2 * i + 1, q)
        self.w8(self.sym(lst) + 2 * len(items), 0xFF)

    # -- mons -------------------------------------------------------------------
    def _struct(self, base, L, species, level, hp, maxhp, moves, dvs=(0xA5, 0x3C), otid=12345, item=0, exp=1000, status=0, pp=None):
        self.w8(base + L["species"], self.sid(species))
        self.wbe(base + L["hp"], hp, 2)
        self.wbe(base + L["maxhp"], maxhp, 2)
        self.w8(base + L["level"], level)
        self.w8(base + L["status"], status)
        for i in range(4):
            self.w8(base + L["moves"] + i, self.mid(moves[i]) if i < len(moves) else 0)
            self.w8(base + L["pp"] + i, (pp[i] if pp else 20) if i < len(moves) else 0)
        self.w8(base + L["dvs"], dvs[0])
        self.w8(base + L["dvs"] + 1, dvs[1])
        for i in range(L["nstats"]):
            self.wbe(base + L["stats"] + 2 * i, 50 + i, 2)
        if "otid" in L:
            self.wbe(base + L["otid"], otid, 2)
        if "exp" in L:
            self.wbe(base + L["exp"], exp, 3)
        if "item" in L:
            self.w8(base + L["item"], item)
        if "type1" in L:
            self.w8(base + L["type1"], 0x14)  # Fire
            self.w8(base + L["type2"], 0x14)

    def set_party(self, mons):
        """mons: list of dicts with species, level, hp, maxhp, moves, nickname, optional dvs/otid/exp."""
        self.w8(self.sym("wPartyCount"), len(mons))
        L = self.PL
        nick = self.sym("wPartyMonNicks" if self.gen == 1 else "wPartyMonNicknames")
        for i, m in enumerate(mons):
            self.w8(self.sym("wPartySpecies") + i, self.sid(m["species"]))
            base = self.sym("wPartyMon1") + i * L["size"]
            self._struct(base, L, m["species"], m["level"], m["hp"], m["maxhp"], m["moves"],
                         m.get("dvs", (0xA5, 0x3C)), m.get("otid", 12345), m.get("item", 0), m.get("exp", 1000), m.get("status", 0))
            self.wtext(nick + 11 * i, m.get("nickname", m["species"]))
        self.w8(self.sym("wPartySpecies") + len(mons), 0xFF)

    def set_mon_hp(self, slot, hp):
        self.wbe(self.sym("wPartyMon1") + (slot - 1) * self.PL["size"] + self.PL["hp"], hp, 2)

    def start_battle(self, kind, player_slot=1, enemy=None, trainer_const=None, trainer_id=1, enemy_party=None):
        mode = {"wild": 1, "trainer": 2}[kind]
        g1 = self.gen == 1
        self.w8(self.sym("wIsInBattle" if g1 else "wBattleMode"), mode)
        self.w8(self.sym("wPlayerMonNumber" if g1 else "wCurBattleMon"), player_slot - 1)
        self.w8(self.sym("wEnemyMonPartyPos" if g1 else "wCurOTMon"), 0)
        # copy the party mon into the battle struct
        pb = self.sym("wPartyMon1") + (player_slot - 1) * self.PL["size"]
        p = self.ram[pb - 0xC000:pb - 0xC000 + self.PL["size"]]
        L = self.PL
        sp = p[L["species"]]
        name = self.g._species[sp]["name"]
        mv = [self.g.moves[x - 1] for x in p[L["moves"]:L["moves"] + 4] if x]
        self._struct(self.sym("wBattleMon"), self.BL, name, p[L["level"]], decode.be(p[L["hp"]:L["hp"] + 2]),
                     decode.be(p[L["maxhp"]:L["maxhp"] + 2]), mv, (p[L["dvs"]], p[L["dvs"] + 1]))
        if enemy:
            self.set_enemy(**enemy)
        if kind == "trainer":
            cid = self.g.class_ids[trainer_const]
            if g1:
                self.w8(self.sym("wTrainerClass"), cid)
                self.w8(self.sym("wTrainerNo"), trainer_id)
                self.w8(self.sym("wCurOpponent"), 200 + cid)
            else:
                self.w8(self.sym("wOtherTrainerClass"), cid)
                self.w8(self.sym("wOtherTrainerID"), trainer_id)
            ep = enemy_party or []
            cnt = "wEnemyPartyCount" if g1 else "wOTPartyCount"
            spc = "wEnemyPartySpecies" if g1 else "wOTPartySpecies"
            m1 = "wEnemyMon1" if g1 else "wOTPartyMon1"
            self.w8(self.sym(cnt), len(ep))
            for i, e in enumerate(ep):
                self.w8(self.sym(spc) + i, self.sid(e["species"]))
                self._struct(self.sym(m1) + i * L["size"], L, e["species"], e["level"], e["maxhp"], e["maxhp"], e["moves"], otid=0)

    def set_enemy(self, species, level, hp, maxhp, moves):
        self._struct(self.sym("wEnemyMon"), self.BL, species, level, hp, maxhp, moves)

    def set_battle_hp(self, hp):
        self.wbe(self.sym("wBattleMon") + self.BL["hp"], hp, 2)

    def end_battle(self, lost=False, copy_hp=True):
        g1 = self.gen == 1
        if copy_hp:
            slot = self.ram[self.sym("wPlayerMonNumber" if g1 else "wCurBattleMon") - 0xC000] + 1
            hp = decode.be(self.ram[self.sym("wBattleMon") + self.BL["hp"] - 0xC000:][:2])
            self.set_mon_hp(slot, hp)
        self.w8(self.sym("wIsInBattle" if g1 else "wBattleMode"), 0xFF if (lost and g1) else 0)

    def image(self):
        return bytes(self.ram)
