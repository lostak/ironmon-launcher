"""The attempt log: turning tracker events into records, and surviving odd input (REVIEW #5, #17, #21).

Writes event files and attempts.json in the sandbox only.
"""
import csv
import io
import json
import os
import unittest

import sandbox
from sandbox import known_issue

box = sandbox.get()
A, core = box.attempts, box.core


def line(ev):
    return (json.dumps(ev) if not isinstance(ev, str) else ev) + "\n"


class AttemptLog(unittest.TestCase):
    def setUp(self):
        box.reset_log()

    def write_events(self, events, path=None, newline=True):
        path = path or core.TRACKER_EVENTS
        with open(path, "a", encoding="utf-8") as f:
            text = "".join(line(e) for e in events)
            f.write(text if newline else text.rstrip("\n"))

    def ev(self, typ, **kw):
        base = {"type": typ, "t": 1_700_000_000, "profile": "Emerald Standard", "attempt": 3}
        base.update(kw)
        return base

    def rec(self, rid="emerald-standard#3"):
        return A.ingest()["attempts"].get(rid)

    # ------------------------------------------------------------ normal Gen 3 events
    def test_events_build_a_record(self):
        self.write_events([
            self.ev("status", lead={"species": "Treecko", "level": 12}, badges=1, location="Route 104"),
            self.ev("battle_end", outcome="won", battle={"trainer": "LEADER Roxanne", "group": "Gym"}),
            self.ev("game_over", result="lost", battle={"trainer": "LEADER Brawly", "enemy": {"species": "Makuhita", "level": 19}}),
        ])
        r = self.rec()
        self.assertIsNotNone(r)
        self.assertEqual((r["starter"], r["level"], r["badges"], r["status"]), ("Treecko", 12, 1, "Died"))
        self.assertEqual(r["furthest"], "Leader Roxanne")
        self.assertEqual((r["killerTrainer"], r["killerMon"]), ("Leader Brawly", "Makuhita (Lv 19)"))

    def test_legacy_profile_name_maps_to_emerald_kaizo(self):
        self.write_events([self.ev("status", profile="RSE Kaizo", attempt=7)])
        self.assertIsNotNone(self.rec("emerald-kaizo#7"))

    def test_new_attempt_marks_older_running_one_reset(self):
        self.write_events([self.ev("status", attempt=1), self.ev("status", attempt=2)])
        db = A.ingest()["attempts"]
        self.assertEqual((db["emerald-standard#1"]["status"], db["emerald-standard#2"]["status"]), ("Reset", "Running"))

    # ------------------------------------------------------------ bad or unknown events are skipped
    def test_unknown_profiles_and_bad_attempt_numbers_are_ignored(self):
        self.write_events([
            self.ev("status", profile="Pokemon Uranium Kaizo"),
            self.ev("status", profile="pokemonx-kaizo"),
            self.ev("status", attempt="3"),
            self.ev("status", attempt=0),
            self.ev("status", attempt=None),
        ])
        self.assertEqual(A.ingest()["attempts"], {})

    def test_broken_json_lines_are_skipped(self):
        self.write_events(["{not json", "", "\x00\xff", self.ev("status", badges=2)])
        self.assertEqual(self.rec()["badges"], 2)

    def test_non_object_json_lines_are_skipped(self):
        self.write_events(["[1, 2]", '"text"', "42", "null", "true", self.ev("status", badges=2)])
        try:
            r = self.rec()
        except AttributeError as e:
            self.fail(f"ingest() crashed: {e!r}")
        self.assertEqual(r["badges"], 2)

    def test_wrong_typed_fields_are_skipped(self):
        self.write_events([
            self.ev("game_over", battle="Brawly"),
            self.ev("status", lead="Treecko"),
            self.ev("status", badges=4),
        ])
        try:
            r = self.rec()
        except AttributeError as e:
            self.fail(f"ingest() crashed: {e!r}")
        self.assertEqual(r["badges"], 4)

    def test_one_bad_line_does_not_block_later_events(self):
        # Whatever the bad line is, the next ingest must still make progress (offsets move on).
        self.write_events(["{bad", self.ev("status", badges=1)])
        A.ingest()
        self.write_events([self.ev("status", badges=5)])
        self.assertEqual(self.rec()["badges"], 5)

    # ------------------------------------------------------------ partial writes
    def test_half_written_line_is_read_once_complete(self):
        text = line(self.ev("status", badges=3))
        with open(core.TRACKER_EVENTS, "w", encoding="utf-8") as f:
            f.write(text[:20])                       # the tracker is mid-write
        self.assertIsNone(self.rec())
        with open(core.TRACKER_EVENTS, "a", encoding="utf-8") as f:
            f.write(text[20:])
        self.assertEqual(self.rec()["badges"], 3)

    def test_event_file_that_shrinks_is_read_from_the_start(self):
        self.write_events([self.ev("status", badges=1), self.ev("status", badges=1)])
        A.ingest()
        os.remove(core.TRACKER_EVENTS)               # e.g. the Tracker was reinstalled
        self.write_events([self.ev("status", attempt=4, badges=6)])
        self.assertEqual(self.rec("emerald-standard#4")["badges"], 6)

    # ------------------------------------------------------------ Gen 1/2 events (raw ids)
    def test_gen2_event_with_unknown_ids(self):
        self.write_events([{"type": "battle_end", "t": 1_700_000_000, "profile": "crystal-kaizo", "attempt": 1, "gen": 2,
                            "variant": "c", "lead": {"speciesId": 255, "level": 9, "hp": 3, "maxhp": 30},
                            "mapGroup": 99, "mapId": 99, "outcome": "won",
                            "battle": {"classId": 250, "enemyId": 254, "enemyLevel": 9}}], path=core.GB_EVENTS)
        r = self.rec("crystal-kaizo#1")
        self.assertIsNotNone(r)
        self.assertEqual(r["level"], 9)
        self.assertEqual(r["trainers"], 1)

    # ------------------------------------------------------------ records the UI can't show (REVIEW #5)
    def add_raw(self, **fields):
        rec = A.add_manual({"game": "emerald", "ruleset": "kaizo"})
        db = A.load()
        raw = dict(db["attempts"][rec["id"]], **fields)
        raw["id"] = f"{raw['profile']}#{raw.get('n', 99)}"
        db["attempts"][raw["id"]] = raw
        A.save(db)
        return rec["id"]

    def test_summary_survives_unknown_game(self):
        good = self.add_raw(game="pokemonx", profile="pokemonx-kaizo")
        rows = A.summary()["rows"]
        self.assertIn(good, [r["id"] for r in rows], "the good record vanished")

    def test_summary_survives_unknown_ruleset(self):
        good = self.add_raw(ruleset="nuzlocke", profile="emerald-nuzlocke")
        self.assertIn(good, [r["id"] for r in A.summary()["rows"]])

    def test_summary_survives_record_missing_fields(self):
        good = self.add_raw(profile="emerald-survival", ruleset="survival")
        db = A.load()
        bad = db["attempts"]["emerald-survival#1"]
        for k in ("n", "edits", "gen"):
            bad.pop(k, None)
        A.save(db)
        self.assertIn(good, [r["id"] for r in A.summary()["rows"]])
        A.export_csv()

    # ------------------------------------------------------------ manual entries and export (REVIEW #17)
    def test_manual_attempt_with_unknown_game_leaves_log_untouched(self):
        A.add_manual({"game": "emerald", "ruleset": "kaizo"})
        before = A.load()
        try:
            A.add_manual({"game": "pokemonx", "ruleset": "kaizo"})
        except Exception:
            pass
        self.assertEqual(A.load()["attempts"], before["attempts"])

    def test_manual_attempt_rejects_bad_numbers(self):
        try:
            rec = A.add_manual({"game": "emerald", "ruleset": "kaizo", "n": "-5"})
        except (ValueError, KeyError):
            return
        self.assertGreaterEqual(rec["n"], 1, "attempt number -5 was stored")

    def test_csv_export_neutralises_formulas(self):
        rec = A.add_manual({"game": "emerald", "ruleset": "kaizo", "notes": '=HYPERLINK("http://x","click")'})
        rows = list(csv.DictReader(io.StringIO(A.export_csv())))
        notes = [r["notes"] for r in rows if r["notes"]]
        self.assertTrue(notes)
        for n in notes:
            self.assertFalse(n.startswith(("=", "+", "-", "@")), f"formula left as is: {n!r}")


    def test_csv_export_follows_the_log_filters(self):
        A.add_manual({"game": "emerald", "ruleset": "kaizo", "badges": 2})
        A.add_manual({"game": "emerald", "ruleset": "kaizo", "badges": 3})
        A.add_manual({"game": "firered", "ruleset": "standard"})
        A.add_manual({"game": "crystal", "ruleset": "kaizo"})
        every = list(csv.DictReader(io.StringIO(A.export_csv())))
        self.assertEqual(len(every), 4)
        mine = list(csv.DictReader(io.StringIO(A.export_csv(profile="emerald-kaizo"))))
        self.assertEqual([(r["gameName"], r["badges"]) for r in mine], [("Emerald", "2"), ("Emerald", "3")])
        self.assertEqual(len(list(csv.DictReader(io.StringIO(A.export_csv(gen="3"))))), 3)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(A.export_csv(game="crystal"))))), 1)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(A.export_csv(archived=True))))), 0)
        with self.assertRaises(ValueError):
            A.export_csv(gen="three")

    def test_csv_export_keeps_old_columns_first_and_adds_new_ones(self):
        rec = A.add_manual({"game": "emerald", "ruleset": "kaizo"})
        db = A.load()
        raw = db["attempts"][rec["id"]]
        raw["playtime"] = 3725
        raw["milestones"] = [{"name": "Leader Roxanne", "group": "Gym"}, {"name": "Rival May"}, "junk"]
        A.save(db)
        reader = csv.DictReader(io.StringIO(A.export_csv()))
        self.assertEqual(reader.fieldnames[:19], ["gameName", "rulesetName", "n", "status", "started", "ended", "playtime",
                                                  "starter", "lead", "level", "badges", "furthest", "location",
                                                  "killerTrainer", "killerMon", "cause", "trainers", "seed", "notes"])
        row = next(reader)
        self.assertEqual((row["runName"], row["milestones"], row["playtimeText"], row["id"]),
                         ("Main run", "Leader Roxanne; Rival May", "1:02:05", rec["id"]))

    def test_csv_file_name_says_whats_in_it(self):
        self.assertEqual(A.export_name(), "ironmon-attempts.csv")
        self.assertEqual(A.export_name(profile="emerald-kaizo@R4K2Q"), "ironmon-attempts-emerald-kaizo-r4k2q.csv")
        self.assertEqual(A.export_name(gen="3", archived=True), "ironmon-attempts-gen3-archived.csv")
        self.assertEqual(A.export_name(game='x"; evil'), "ironmon-attempts-x-evil.csv")

    # ------------------------------------------------------------ the Log tab's search row
    def _three(self):
        """Three Emerald Kaizo attempts: Brawly's Makuhita, a win, and Flannery after beating Brawly."""
        a = A.add_manual({"game": "emerald", "ruleset": "kaizo", "status": "Died", "starter": "Mudkip", "badges": 1,
                          "killerTrainer": "Leader Brawly", "killerMon": "Makuhita (Lv 19)", "cause": "Crit",
                          "location": "Dewford Gym", "notes": "Pokémon center skipped"})
        b = A.add_manual({"game": "emerald", "ruleset": "kaizo", "status": "Won", "starter": "Torchic", "badges": 8})
        c = A.add_manual({"game": "emerald", "ruleset": "kaizo", "status": "Died", "starter": "Treecko", "badges": 4,
                          "killerTrainer": "Leader Flannery", "killerMon": "Torkoal (Lv 29)", "cause": "Misplay"})
        db = A.load()
        db["attempts"][c["id"]]["milestones"] = [{"name": "Leader Brawly", "group": "Gym"}]
        db["attempts"][c["id"]]["seed"] = "12345678"
        A.save(db)
        return a, b, c

    def ids(self, **f):
        return sorted(r["id"] for r in A.summary(**f)["rows"])

    def test_search_finds_attempts_by_any_word(self):
        a, b, c = self._three()
        self.assertEqual(self.ids(q="makuhita"), [a["id"]])
        self.assertEqual(self.ids(q="DEWFORD crit"), [a["id"]])           # every word, any field, any case
        self.assertEqual(self.ids(q="dewford misplay"), [])
        self.assertEqual(self.ids(q="pokemon"), [a["id"]])                # accents don't matter
        self.assertEqual(self.ids(q="brawly"), sorted([a["id"], c["id"]]))  # who ended it, or beaten on the way
        self.assertEqual(self.ids(q="1234"), [c["id"]])                   # the seed
        self.assertEqual(self.ids(q="#%d" % b["n"]), [b["id"]])           # #N is the attempt number
        self.assertEqual(self.ids(q='"center skipped"'), [a["id"]])
        self.assertEqual(self.ids(q='"skipped center"'), [])
        self.assertEqual(len(self.ids(q="   ")), 3)

    def test_result_and_ended_by_filters(self):
        a, b, c = self._three()
        self.assertEqual(self.ids(status="won"), [b["id"]])
        self.assertEqual(self.ids(status="Died"), sorted([a["id"], c["id"]]))
        self.assertEqual(self.ids(ended="Leader Brawly"), [a["id"]])     # not the run that beat him
        self.assertEqual(self.ids(ended="makuhita"), [a["id"]])          # the Pokemon, any level
        self.assertEqual(self.ids(ended="Misplay"), [c["id"]])           # the cause
        self.assertEqual(self.ids(ended="Brawly"), [])                   # exact names, as the bars show them
        with self.assertRaises(ValueError):
            A.summary(status="Fainted")
        with self.assertRaises(ValueError):
            A.summary(q="x" * 101)

    def test_narrowed_log_counts_and_summary(self):
        self._three()
        s = A.summary(profile="emerald-kaizo", status="Died")
        self.assertEqual((len(s["rows"]), s["total"]), (2, 3))
        self.assertEqual((s["stats"]["attempts"], s["stats"]["wins"]), (2, 0))  # the KPIs follow what's shown
        self.assertEqual(sum(c["count"] for c in s["combos"]), 3)            # the chips' counts don't

    def test_csv_export_follows_the_search(self):
        a, b, c = self._three()
        rows = list(csv.DictReader(io.StringIO(A.export_csv(status="Died", q="treecko"))))
        self.assertEqual([r["id"] for r in rows], [c["id"]])
        self.assertEqual(A.export_name(profile="emerald-kaizo", status="Died", ended="Leader Brawly", q="Pokémon!"),
                         "ironmon-attempts-emerald-kaizo-died-leader-brawly-pokemon.csv")


if __name__ == "__main__":
    unittest.main()
