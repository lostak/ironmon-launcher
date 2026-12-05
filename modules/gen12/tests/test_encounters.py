"""Encounter odds (gen12/encounters.py): counting wild Pokemon per map, the odds, and the panel line."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from gen12 import encounters, memory, panel, Tracker  # noqa: E402
from fake_game import FakeGame  # noqa: E402
from test_gen12 import Clock, starter  # noqa: E402
import test_panel as tp  # noqa: E402


class Odds(unittest.TestCase):
    def test_odds_and_new_species(self):
        t = {}
        for s in ["PIDGEY"] * 4 + ["RATTATA"] * 2 + ["SENTRET"]:
            encounters.record(t, "Route 29", s)
        o = encounters.odds(t["Route 29"])
        self.assertEqual(o["total"], 7)
        self.assertEqual([(r["species"], r["n"], r["pct"]) for r in o["rows"]],
                         [("PIDGEY", 4, 57), ("RATTATA", 2, 29), ("SENTRET", 1, 14)])
        self.assertEqual(o["newPct"], 14)
        self.assertEqual(encounters.odds({}), {"total": 0, "rows": [], "newPct": None})

    def test_panel_line(self):
        t = {"Route 29": {"PIDGEY": 4, "RATTATA": 2, "SENTRET": 1},
             "Route 46": {"GEODUDE": 3, "SPEAROW": 3, "RATTATA": 2, "PHANPY": 1, "JIGGLYPUFF": 1}}
        self.assertEqual(encounters.panel_line(t, "Route 29", width=50), "7 met: Pidgey 57% Rattata 29% Sentret 14%")
        line = encounters.panel_line(t, "Route 46")
        self.assertLessEqual(len(line), 34)
        self.assertTrue(line.startswith("10 met: Geodude 30% Spearow 30%"), line)
        self.assertRegex(line, r"\+\d$")
        self.assertIsNone(encounters.panel_line(t, "Route 30"))
        self.assertIsNone(encounters.panel_line(None, "Route 29"))


class Tracking(unittest.TestCase):
    def test_each_wild_battle_counts_once_and_trainers_never(self):
        for game in ("yellow", "crystal"):
            with self.subTest(game=game):
                fg = FakeGame(game)
                mem = memory.CallableMemory(lambda a, n: fg.ram[a - 0xC000:a - 0xC000 + n])
                tr = Tracker(game, mem, "kaizo", attempt=1, clock=Clock())
                fg.set_party([starter(fg)])
                tr.update()
                where = tr.last["location"]["name"]
                tackle = [fg.g.moves[32]]
                for species in ("Pidgey", "Pidgey", "Rattata"):
                    fg.start_battle("wild")                      # the enemy slot still holds the last one here
                    tr.update()
                    fg.set_enemy(species, 3, 10, 10, tackle)
                    tr.update()
                    tr.update()
                    fg.end_battle()
                    tr.update()
                fg.start_battle("trainer", enemy=dict(species="Geodude", level=12, hp=30, maxhp=30, moves=tackle),
                                trainer_const="BROCK" if fg.gen == 1 else "FALKNER",
                                enemy_party=[dict(species="Geodude", level=12, maxhp=30, moves=tackle)])
                tr.update()
                fg.end_battle()
                tr.update()
                tally = tr.summary()["encounters"]
                self.assertEqual(tally, {where: {"Pidgey": 2, "Rattata": 1}})
                tr.reset(2)
                self.assertEqual(tr.summary()["encounters"], {})


class PanelLine(unittest.TestCase):
    def test_shown_outside_trainer_battles_only(self):

        tally = {"Route 29": {"PIDGEY": 4, "RATTATA": 2}}
        s = dict(tp.snap(tp.cyndaquil()), location={"name": "Route 29"})
        texts = [it[4] for it in panel.build(s, None, None, tally) if it[0] == "T"]
        self.assertIn("6 met: Pidgey 67% Rattata 33%", texts)
        trainer = dict(tp.snap(tp.cyndaquil(), {"kind": "trainer"}), location={"name": "Route 29"})
        self.assertFalse(any(" met: " in t for t in
                             (it[4] for it in panel.build(trainer, None, None, tally) if it[0] == "T")))
        self.assertFalse(any(" met: " in t for t in
                             (it[4] for it in panel.build(s, None, None, {}) if it[0] == "T")))


class Widths(unittest.TestCase):
    def test_width_table_matches_the_font(self):
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
        try:
            from PIL import ImageFont
            import preview_panel
            font = ImageFont.truetype(preview_panel.FONT, 9)
        except (ImportError, OSError):
            self.skipTest("Pillow or Franklin Gothic Medium not available")
        for c in range(32, 127):
            self.assertEqual(panel.text_width(chr(c)), font.getlength(chr(c)), chr(c))
        self.assertEqual(panel.text_width("10 met: Geodude 30%"), font.getlength("10 met: Geodude 30%"))

    def test_panel_line_fits_in_pixels(self):
        t = {"R": {"JIGGLYPUFF": 3, "WIGGLYTUFF": 3, "MMMMMMMMMM": 2, "PHANPY": 1}}
        line = encounters.panel_line(t, "R", fits=lambda s: panel.text_width(s) <= panel.WIDTH - 8)
        self.assertLessEqual(panel.text_width(line), panel.WIDTH - 8)
        self.assertRegex(line, r"^9 met: Jigglypuff 33%.* \+\d$")


if __name__ == "__main__":
    unittest.main()
