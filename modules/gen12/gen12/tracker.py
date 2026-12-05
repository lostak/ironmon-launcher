"""Stateful Ironmon tracking on top of decode.Decoder: turns successive snapshots into events.

Events (each a dict with "type", "t" (unix time), "game", "ruleset" and "attempt" when set):
  session      tracking started
  new_game     a fresh save was detected (trainer ID changed or play time went backwards)
  starter      first Pokemon received                         {mon}
  caught       a new Pokemon joined the party                 {mon}
  level_up     {slot, species, from, to}
  evolved      {slot, from, to}
  moves        a party Pokemon's moveset changed              {slot, species, moves, learned, forgot}
  badge        {badge, count}
  location     {location}
  battle_start {battle}
  battle_end   {battle, outcome: won|lost|fled|caught|defeated}
  boss_defeated a gym leader / Elite Four / rival / champion was beaten {trainer}
  faint        a party Pokemon fainted                        {slot, species, level, battle}
  game_over    the run ended                                  {result: lost|won, reason, summary}
"""
import time

from . import decode, encounters, games, rules

# Trainer classes that count as bosses (pret constant names)
BOSSES_G1 = {"BROCK", "MISTY", "LT_SURGE", "ERIKA", "KOGA", "SABRINA", "BLAINE", "GIOVANNI",
             "LORELEI", "BRUNO", "AGATHA", "LANCE", "RIVAL1", "RIVAL2", "RIVAL3"}
BOSSES_G2 = {"FALKNER", "BUGSY", "WHITNEY", "MORTY", "CHUCK", "JASMINE", "PRYCE", "CLAIR",
             "WILL", "KOGA", "BRUNO", "KAREN", "CHAMPION", "RIVAL1", "RIVAL2",
             "BROCK", "MISTY", "LT_SURGE", "ERIKA", "JANINE", "SABRINA", "BLAINE", "BLUE", "RED"}
# Who you beat to win (see rules.py for the source of each win condition)
FINAL_BOSS = {1: "RIVAL3", 2: "RED"}
HALL_OF_FAME_G1 = 0x76


def _key(mon):
    """Identity of a party Pokemon across frames: DVs + OT id are fixed for its whole life."""
    d = mon["dvs"]
    return (mon.get("ot_id"), d["atk"], d["def"], d["spe"], d["spc"])


class Tracker:
    """Feed it memory, call update() a few times per second, get events back.

    game:     "red" | "blue" | "yellow" | "gold" | "silver" | "crystal"
    memory:   anything with read(addr, length) -> bytes (see memory.py)
    ruleset:  "standard" | "ultimate" | "kaizo" | "survival" | "original" (decides when the run is over;
              "original" ends only on beating the final boss, or losing to them)
    sink:     optional callable(event) for each event, e.g. an append-to-JSONL writer
    """

    def __init__(self, game, memory, ruleset="kaizo", attempt=None, sink=None, clock=time.time):
        self.game = games.GameData(game)
        self.memory = memory
        self.dec = decode.Decoder(self.game, memory)
        self.ruleset = ruleset
        self.rules = rules.ruleset(self.game.gen, ruleset, self.game.id)
        self.attempt = attempt
        self.sink = sink
        self.clock = clock
        self.last = None          # last good snapshot
        self.battle = None        # last seen in-battle info (memory is reused once the battle ends)
        self.zero_hp = {}         # slot key -> consecutive polls at 0 HP
        self.fainted = set()      # keys already reported as fainted this run
        self.over = None          # game_over event once the run has ended
        self.run = self._new_run()
        self._emit("session", {})

    # ------------------------------------------------------------------ public
    def update(self):
        """Reads memory once. Returns the list of new events (possibly empty)."""
        self._out = []
        try:
            snap = self.dec.snapshot()
        except Exception as e:  # unreadable memory (emulator closing, partial dump)
            self._err = str(e)
            return []
        if snap is None:
            return []
        self._merge_battle_hp(snap)
        prev = self.last
        if prev is None:
            self._first(snap)
        else:
            self._diff(prev, snap)
        self.last = snap
        return self._out

    def state(self):
        """Everything a UI needs right now: the latest snapshot plus run summary."""
        return {"snapshot": self.last, "summary": self.summary(), "over": self.over}

    def summary(self):
        r = dict(self.run)
        r["game"], r["ruleset"], r["attempt"] = self.game.id, self.ruleset, self.attempt
        if self.last:
            r["badges"] = self.last["badges"]["count"]
            r["playtime"] = self.last["playtime"]
            r["location"] = self.last["location"]["name"]
            r["party"] = [{"species": m["species"]["name"], "level": m["level"], "hp": m["hp"], "max_hp": m["max_hp"]}
                          for m in self.last["party"]]
        return r

    def reset(self, attempt=None):
        """Call when a new seed is loaded into the same emulator session. Returns the events it made."""
        self._out = []
        self._reset(attempt)
        return self._out

    def _reset(self, attempt=None):
        self.attempt = attempt if attempt is not None else self.attempt
        self.last, self.battle, self.over = None, None, None
        self.zero_hp, self.fainted = {}, set()
        self.run = self._new_run()
        self._emit("session", {})

    # ------------------------------------------------------------------ internals
    def _new_run(self):
        return {"started": self.clock(), "starter": None, "max_level": 0, "deaths": [], "bosses": [],
                "trainers_beaten": 0, "result": None,
                "encounters": {}}       # {map name: {species: wild encounters}} (encounters.py)

    def _emit(self, etype, data):
        ev = {"type": etype, "t": self.clock(), "game": self.game.id, "gen": self.game.gen,
              "ruleset": self.ruleset, "attempt": self.attempt}
        ev.update(data)
        if not hasattr(self, "_out"):
            self._out = []
        self._out.append(ev)
        if self.sink:
            try:
                self.sink(ev)
            except Exception:
                pass
        return ev

    def _merge_battle_hp(self, snap):
        """In battle the live HP/status of the active Pokemon is in the battle struct, not the party."""
        b = snap["battle"]
        pm = b.get("player_mon")
        if not pm:
            return
        slot = b.get("player_slot", 0)
        if 1 <= slot <= len(snap["party"]):
            m = snap["party"][slot - 1]
            if m["species"]["id"] == pm["species"]["id"] and pm["max_hp"] == m["max_hp"]:
                m["hp"], m["status"] = pm["hp"], pm["status"]

    def _first(self, snap):
        if snap["party"]:
            self.run["starter"] = self.run["starter"] or self._mon_brief(snap["party"][0])
        self._track_level(snap)

    def _mon_brief(self, m):
        return {"species": m["species"]["name"], "dex": m["species"]["dex"], "level": m["level"],
                "nickname": m.get("nickname"), "moves": [x["name"] for x in m["moves"]]}

    def _track_level(self, snap):
        for m in snap["party"]:
            self.run["max_level"] = max(self.run["max_level"], m["level"])

    def _diff(self, prev, snap):
        # New save / new seed in the same emulator
        if (snap["player"]["id"] != prev["player"]["id"] and prev["party"]) or snap["playtime"] + 60 < prev["playtime"]:
            self._emit("new_game", {"player": snap["player"]})
            self._reset()
            self._first(snap)
            return
        if self.over:
            return

        # Party changes
        before = {_key(m): m for m in prev["party"]}
        for m in snap["party"]:
            k = _key(m)
            old = before.get(k)
            if old is None:
                # Same slot, different species but same DVs is handled above; this is a new Pokemon
                if not prev["party"]:
                    self.run["starter"] = self._mon_brief(m)
                    self._emit("starter", {"mon": m})
                else:
                    self._emit("caught", {"mon": m})
                continue
            if m["species"]["id"] != old["species"]["id"]:
                self._emit("evolved", {"slot": m["slot"], "from": old["species"], "to": m["species"]})
            if m["level"] > old["level"]:
                self._emit("level_up", {"slot": m["slot"], "species": m["species"], "from": old["level"], "to": m["level"]})
            om, nm = [x["name"] for x in old["moves"]], [x["name"] for x in m["moves"]]
            if om != nm and set(om) != set(nm):
                self._emit("moves", {"slot": m["slot"], "species": m["species"], "moves": nm,
                                     "learned": [x for x in nm if x not in om], "forgot": [x for x in om if x not in nm]})
        self._track_level(snap)

        # Badges and location
        newbits = snap["badges"]["bits"] & ~prev["badges"]["bits"]
        for i, name in enumerate(self.game.badge_names):
            if newbits & (1 << i):
                self._emit("badge", {"badge": name, "count": snap["badges"]["count"]})
        if snap["location"] != prev["location"]:
            self._emit("location", {"location": snap["location"]})

        # Battles
        self._battles(prev, snap)

        # Faints and game over
        self._faints(snap)

        # Gen 1: entering the Hall of Fame is the win
        if self.game.gen == 1 and snap["location"]["id"] == HALL_OF_FAME_G1 and not self.over:
            self._game_over("won", "Entered the Hall of Fame")

    def _battles(self, prev, snap):
        b, pb = snap["battle"], prev["battle"]
        if b["kind"] in ("wild", "trainer"):
            if pb["kind"] not in ("wild", "trainer"):
                self.battle = dict(b)
                self._emit("battle_start", {"battle": b})
            else:
                # keep the freshest view of the fight
                self.battle = dict(b)
            return
        if pb["kind"] in ("wild", "trainer") and self.battle:
            info = self.battle
            # a wild Pokemon counts when its battle ends: at the start the enemy slot can still hold the last one
            em = info.get("enemy_mon")
            if info["kind"] == "wild" and em:
                encounters.record(self.run["encounters"], prev["location"]["name"], em["species"]["name"])
            party_alive = any(m["hp"] > 0 for m in snap["party"])
            if b["kind"] == "lost" or not party_alive:
                outcome = "lost"
            elif info["kind"] == "trainer":
                outcome = "won"  # trainer battles can't be fled; ending with a Pokemon standing is a win
            else:
                caught = len(snap["party"]) > len(prev["party"])
                em = info.get("enemy_mon")
                outcome = "caught" if caught else ("defeated" if em and em["hp"] == 0 else "fled")
            self._emit("battle_end", {"battle": info, "outcome": outcome})
            if (outcome == "lost" and info["kind"] == "trainer" and self.rules["run_ends"] == "final_boss"
                    and info["trainer"]["const"] == FINAL_BOSS[self.game.gen]
                    and (self.game.gen == 2 or snap["location"]["id"] in (0x78, HALL_OF_FAME_G1))):
                self._game_over("lost", f"Lost to {info['trainer']['class']}")
            if info["kind"] == "trainer" and outcome == "won":
                self.run["trainers_beaten"] += 1
                const = info["trainer"]["const"]
                bosses = BOSSES_G1 if self.game.gen == 1 else BOSSES_G2
                if const in bosses:
                    self.run["bosses"].append(info["trainer"]["class"])
                    self._emit("boss_defeated", {"trainer": info["trainer"]})
                if const == FINAL_BOSS[self.game.gen] and (self.game.gen == 2 or snap["location"]["id"] in (0x78, HALL_OF_FAME_G1)):
                    self._game_over("won", f"Defeated {info['trainer']['class']}")
            self.battle = None

    def _faints(self, snap):
        if self.over:
            return
        for m in snap["party"]:
            k = _key(m)
            if m["hp"] == 0:
                self.zero_hp[k] = self.zero_hp.get(k, 0) + 1
            else:
                self.zero_hp[k] = 0
                self.fainted.discard(k)  # revived (Revive / Pokemon Center)
            if self.zero_hp[k] == 2 and k not in self.fainted:  # two polls in a row rules out mid-update reads
                self.fainted.add(k)
                death = {"slot": m["slot"], "species": m["species"], "level": m["level"],
                         "location": snap["location"]["name"], "playtime": snap["playtime"],
                         "battle": self.battle}
                self.run["deaths"].append({"species": m["species"]["name"], "level": m["level"],
                                           "location": snap["location"]["name"],
                                           "opponent": self._opponent_text(self.battle)})
                self._emit("faint", death)
                if self.rules["run_ends"] == "first_faint":
                    self._game_over("lost", f"{m['species']['name']} fainted")
                    return
        if snap["party"] and all(m["hp"] == 0 for m in snap["party"]) and self.rules["run_ends"] == "party_wipe":
            if all(self.zero_hp.get(_key(m), 0) >= 2 for m in snap["party"]):
                self._game_over("lost", "Every party Pokemon fainted")
        if snap["battle"]["kind"] == "lost" and not self.over and self.rules["run_ends"] != "final_boss":
            self._game_over("lost", "Blacked out")

    def _opponent_text(self, b):
        if not b:
            return None
        em = b.get("enemy_mon")
        mon = f"{em['species']['name']} Lv{em['level']}" if em else None
        if b["kind"] == "trainer":
            return f"{b['trainer']['class']}'s {mon}" if mon else b["trainer"]["class"]
        return f"wild {mon}" if mon else "wild Pokemon"

    def _game_over(self, result, reason):
        self.run["result"] = result
        self.run["ended"] = self.clock()
        self.over = self._emit("game_over", {"result": result, "reason": reason, "summary": self.summary()})
