"""Gen 1/2 tracking (app/gen12_link.py): the gen12 module's events turned into the launcher's own event shape, and the
polling thread that writes them to the Gen 1/2 events file that the attempt log reads.

Runs everywhere: a fake gen12 Session stands in for BizHawk, so no emulator or ROM is needed. The boss lists and
trainer class names come from the real modules/gen12 data, so a change there that would drop a gym leader from the
log's milestones fails here."""
import json
import os
import types
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
core, A = box.core, box.attempts
from app import gen12_link as L  # noqa: E402  (the sandbox copy)

T0 = 1_700_000_000


def snap(species="Pikachu", level=12, hp=30, max_hp=35, badges=2, location="Route 3", party=None, battle=None):
    party = party if party is not None else [
        {"species": {"name": species}, "level": level, "hp": hp, "max_hp": max_hp},
        {"species": {"name": "Pidgey"}, "level": 9, "hp": 20, "max_hp": 20},
        {"species": {}, "level": 1},   # an empty slot: no species name, left out of the team
    ]
    return {"party": party, "badges": {"count": badges}, "location": {"name": location}, "playtime": 3725,
            "battle": battle}


class Groups(unittest.TestCase):
    def test_gen2_classes(self):
        g = L._group
        self.assertEqual(g("Leader"), "Gym")
        self.assertEqual(g("Elite Four"), "Elite 4")
        self.assertEqual(g("Champion"), "Boss")
        self.assertEqual(g("PKMN Trainer"), "Boss")     # Red on Mt. Silver
        self.assertEqual(g("Rival"), "Rival")
        self.assertEqual(g("Youngster"), "Other")
        self.assertEqual(g(None), "Other")
        self.assertEqual(g(""), "Other")

    def test_gen1_leaders_are_gyms(self):
        # Red/Blue/Yellow name a gym leader's trainer class after the leader ("Brock", "Lt.Surge"): they are gyms,
        # Koga included (he is a gym leader in Gen 1; in Gen 2 his class is "Elite Four")
        for name in ("Brock", "Misty", "Lt.Surge", "Erika", "Koga", "Sabrina", "Blaine", "Giovanni"):
            self.assertEqual(L._group(name), "Gym", name)
        for name in ("Lorelei", "Bruno", "Agatha", "Lance"):
            self.assertEqual(L._group(name), "Elite 4", name)

    def test_every_boss_in_every_game_is_a_milestone(self):
        """Each boss gen12 emits boss_defeated for lands in one of the attempt log's milestone groups."""
        gen12 = L._import()
        from gen12 import games
        from gen12.tracker import BOSSES_G1, BOSSES_G2
        for gid, bosses in (("red", BOSSES_G1), ("blue", BOSSES_G1), ("yellow", BOSSES_G1),
                            ("gold", BOSSES_G2), ("silver", BOSSES_G2), ("crystal", BOSSES_G2)):
            classes = {v["const"]: v["name"] for v in games.GameData(gid).classes.values()}
            for const in sorted(bosses):
                self.assertIn(const, classes, f"{gid}: {const}")
                ev = L.translate({"type": "boss_defeated", "t": T0, "trainer": {"class": classes[const], "const": const}},
                                 None, f"{gid}-kaizo", 1)
                self.assertIn(ev["battle"]["group"], A.MILESTONE_GROUPS, f"{gid}: {const} ({classes[const]})")
        self.assertTrue(gen12)


class Translate(unittest.TestCase):
    def test_status_carries_the_snapshot(self):
        ev = L.translate({"type": "level_up", "t": T0}, snap(), "red-kaizo", 4)
        self.assertEqual(ev, {
            "t": T0, "profile": "red-kaizo", "attempt": 4, "gen": None, "src": "gen12", "type": "status",
            "lead": {"species": "Pikachu", "level": 12, "hp": 30, "maxhp": 35},
            "team": [{"name": "Pikachu", "level": 12}, {"name": "Pidgey", "level": 9}],
            "badges": 2, "location": "Route 3", "playtime": 3725})

    def test_status_kinds(self):
        for typ in ("starter", "caught", "level_up", "evolved", "badge", "location", "moves"):
            self.assertEqual(L.translate({"type": typ, "t": T0}, None, "red-kaizo", 1)["type"], "status", typ)
        for typ in ("session", "new_game"):
            self.assertEqual(L.translate({"type": typ, "t": T0}, None, "red-kaizo", 1)["type"], "session", typ)
        for typ in ("battle_start", "faint", "", None):
            self.assertIsNone(L.translate({"type": typ, "t": T0}, None, "red-kaizo", 1), typ)

    def test_no_snapshot_no_team_fields(self):
        ev = L.translate({"type": "badge", "t": T0}, None, "red-kaizo", 1)
        for k in ("lead", "team", "badges", "location", "playtime"):
            self.assertNotIn(k, ev)
        self.assertIsNone(L._lead({"party": []}))
        self.assertIsNone(L._lead(None))

    def test_missing_time_is_now(self):
        with mock.patch.object(L.time, "time", return_value=T0 + 0.9):
            self.assertEqual(L.translate({"type": "badge"}, None, "red-kaizo", 1)["t"], T0)

    def test_boss_names(self):
        def name(cls, const):
            ev = L.translate({"type": "boss_defeated", "t": T0, "trainer": {"class": cls, "const": const}}, None, "x-y", 1)
            self.assertEqual((ev["type"], ev["outcome"], ev["battle"]["wild"]), ("battle_end", "won", False))
            return ev["battle"]["trainer"], ev["battle"]["group"]
        self.assertEqual(name("Leader", "FALKNER"), ("Leader Falkner", "Gym"))
        self.assertEqual(name("Elite Four", "KAREN"), ("Elite Four Karen", "Elite 4"))
        self.assertEqual(name("Champion", "CHAMPION"), ("Champion", "Boss"))      # the const is the class: once
        self.assertEqual(name("PKMN Trainer", "RED"), ("PKMN Trainer Red", "Boss"))
        self.assertEqual(name("Leader", "LT_SURGE"), ("Leader Lt Surge", "Gym"))
        self.assertEqual(name("Brock", "BROCK"), ("Brock", "Gym"))
        self.assertEqual(name("Lt.Surge", "LT_SURGE"), ("Lt.Surge", "Gym"))      # not "Lt.Surge Lt Surge"
        self.assertEqual(name(None, None), ("Trainer", "Other"))

    def test_trainer_wins(self):
        def won(battle):
            return L.translate({"type": "battle_end", "outcome": "won", "t": T0, "battle": battle}, None, "x-y", 1)
        ev = won({"kind": "trainer", "trainer": {"class": "Youngster", "name": "Joey"},
                  "enemy_mon": {"species": {"name": "Rattata"}, "level": 4}})
        self.assertEqual(ev["battle"], {"wild": False, "trainer": "Youngster Joey", "group": "Other",
                                        "enemy": {"species": "Rattata", "level": 4}})
        # a boss's own battle_end is skipped: it comes again as boss_defeated (no double count)
        self.assertIsNone(won({"kind": "trainer", "trainer": {"class": "Leader"}}))
        self.assertIsNone(won({"kind": "trainer", "trainer": {"class": "Brock"}}))
        self.assertIsNone(won({"kind": "wild", "enemy_mon": {"species": {"name": "Pidgey"}, "level": 3}}))
        self.assertIsNone(won(None))
        lost = L.translate({"type": "battle_end", "outcome": "lost", "t": T0,
                            "battle": {"kind": "trainer", "trainer": {"class": "Youngster"}}}, None, "x-y", 1)
        self.assertIsNone(lost)

    def test_game_over(self):
        b = {"kind": "trainer", "trainer": {"class": "Rival", "name": "Blue"}, "enemy_mon": {"species": {"name": "Pidgeotto"}, "level": 18}}
        ev = L.translate({"type": "game_over", "t": T0, "reason": "Lead fainted"}, snap(battle=b), "red-kaizo", 2)
        self.assertEqual((ev["type"], ev["result"], ev["reason"]), ("game_over", "lost", "Lead fainted"))
        self.assertEqual(ev["battle"], {"wild": False, "trainer": "Rival Blue", "group": "Rival",
                                        "enemy": {"species": "Pidgeotto", "level": 18}})
        ev = L.translate({"type": "game_over", "t": T0, "result": "won"}, snap(), "red-kaizo", 2)
        self.assertEqual((ev["result"], ev["battle"]), ("won", None))
        wild = L.translate({"type": "game_over", "t": T0}, snap(battle={"kind": "wild", "enemy_mon": {}}), "red-kaizo", 2)
        self.assertEqual(wild["battle"], {"wild": True})


class FakeSession:
    """gen12.Session as gen12_link uses it: one batch of events, then the bridge stops."""
    made = []

    def __init__(self, runtime, ruleset=None, attempt=None, game=None):
        self.ruleset, self.attempt, self.game = ruleset, attempt, game
        self.overlays, self.loaded, self.batches = [], [], []
        self.snapshot = None
        FakeSession.made.append(self)

    def bridge_config(self):
        pass

    def set_overlay(self, text):
        self.overlays.append(text)

    def poll(self):
        return self.batches.pop(0) if self.batches else []

    def state(self):
        return {"snapshot": self.snapshot}

    def requests(self):
        return self.reqs.pop(0) if getattr(self, "reqs", None) else []

    def new_attempt(self, attempt):
        self.attempt = attempt

    def load_rom(self, rom):
        self.loaded.append(rom)


class Link(unittest.TestCase):
    def setUp(self):
        box.reset_log()
        FakeSession.made.clear()
        p = mock.patch.object(L, "_import", return_value=types.SimpleNamespace(Session=FakeSession))
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(L, "write_wrapper_config")
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(L.stop)

    def test_ruleset_the_module_plays(self):
        cases = [("kaizo", {}, "kaizo"), ("standard", {}, "standard"), ("survival@r4k2q", {}, "survival"),
                 ("ultimate", {}, "ultimate"), ("original", {}, "original"), ("something-new", {}, "kaizo"),
                 ("custom", {"gameOver": "LeadPokemonFaints"}, "standard"), ("custom@r1", {}, "original")]
        for rs, recipe, want in cases:
            with mock.patch.object(core, "attempts_count", return_value=1), \
                    mock.patch.object(L.catalog, "ruleset", return_value=recipe), \
                    mock.patch.object(FakeSession, "requests", lambda s: [{"type": "bridge_stopped"}]):
                self.assertEqual(L.start("red", rs), L.WRAPPER)
                L.stop()
            self.assertEqual(FakeSession.made[-1].ruleset, want, rs)
            self.assertEqual(FakeSession.made[-1].game, "red")

    def test_events_reach_the_attempt_log(self):
        """Smoke: gen12 events -> gen12_link's thread -> gb.jsonl -> attempts.ingest() -> a record with its milestones."""
        brock = {"kind": "trainer", "trainer": {"class": "Brock", "const": "BROCK"}}
        with mock.patch.object(core, "attempts_count", return_value=3), \
                mock.patch.object(L.catalog, "ruleset", return_value={}):
            orig_init = FakeSession.__init__

            def init(s, *a, **kw):
                orig_init(s, *a, **kw)
                s.snapshot = snap(species="Charmander", level=14, badges=0, location="Pewter Gym")
                s.batches = [
                    [{"type": "new_game", "t": T0}, {"type": "starter", "t": T0 + 5}],
                    [{"type": "battle_end", "t": T0 + 60, "outcome": "won", "battle": brock},
                     {"type": "boss_defeated", "t": T0 + 60, "trainer": brock["trainer"]}],
                    [{"type": "game_over", "t": T0 + 120, "reason": "Lead fainted"}],
                ]
                s.reqs = [[{"type": "bridge_started"}], [], [], [{"type": "bridge_stopped"}]]
            with mock.patch.object(FakeSession, "__init__", init):
                L.start("red", "kaizo")
                L._thread.join(5)
        self.assertFalse(L._thread.is_alive(), "the thread stops when the bridge does")
        s = FakeSession.made[-1]
        self.assertEqual(s.overlays, ["Red Kaizo  -  attempt 3"])
        with open(core.GB_EVENTS, encoding="utf-8") as f:
            written = [json.loads(x) for x in f]
        self.assertEqual([e["type"] for e in written], ["session", "status", "battle_end", "game_over"])
        self.assertTrue(all(e["profile"] == "red-kaizo" and e["attempt"] == 3 and e["src"] == "gen12" for e in written))
        r = A.ingest()["attempts"].get("red-kaizo#3")
        self.assertIsNotNone(r, "no record for red-kaizo#3")
        self.assertEqual((r["starter"], r["level"], r["status"]), ("Charmander", 14, "Died"))
        self.assertEqual([(m["name"], m["group"]) for m in r["milestones"]], [("Brock", "Gym")])
        self.assertEqual(r["furthest"], "Brock")
        self.assertEqual(r["trainers"], 1)

    def test_roll_request_makes_the_next_attempt(self):
        with mock.patch.object(core, "attempts_count", return_value=7), \
                mock.patch.object(L.catalog, "ruleset", return_value={}), \
                mock.patch.object(core, "roll", return_value=("/roms/Red Kaizo.gb", 8)) as roll:
            orig_init = FakeSession.__init__

            def init(s, *a, **kw):
                orig_init(s, *a, **kw)
                s.snapshot = snap()
                s.batches = [[], [{"type": "badge", "t": T0}]]
                s.reqs = [[{"type": "roll"}], [], [{"type": "bridge_stopped"}]]
            with mock.patch.object(FakeSession, "__init__", init):
                L.start("red", "kaizo")
                L._thread.join(5)
        roll.assert_called_once_with("red", "kaizo")
        s = FakeSession.made[-1]
        self.assertEqual((s.attempt, s.loaded), (8, ["/roms/Red Kaizo.gb"]))
        self.assertEqual(s.overlays, ["Red Kaizo  -  attempt 7", "Red Kaizo  -  attempt 8"])
        with open(core.GB_EVENTS, encoding="utf-8") as f:
            self.assertEqual([json.loads(x)["attempt"] for x in f], [8])   # events after the roll are the new attempt's

    def test_a_bad_snapshot_is_noted_and_tracking_goes_on(self):
        log = os.path.join(core.DATA, "launcher.log")
        before = open(log, encoding="utf-8").read() if os.path.exists(log) else ""
        with mock.patch.object(core, "attempts_count", return_value=1), \
                mock.patch.object(L.catalog, "ruleset", return_value={}):
            orig_init = FakeSession.__init__

            def init(s, *a, **kw):
                orig_init(s, *a, **kw)
                s.snapshot = {"party": "not a list"}   # _lead() trips over it
                s.batches = [[{"type": "badge", "t": T0}]]
                s.reqs = [[], [{"type": "bridge_stopped"}]]
            with mock.patch.object(FakeSession, "__init__", init):
                L.start("red", "kaizo")
                L._thread.join(5)
        self.assertFalse(L._thread.is_alive())
        with open(log, encoding="utf-8") as f:
            self.assertIn("gen12 link:", f.read()[len(before):])


if __name__ == "__main__":
    unittest.main()
