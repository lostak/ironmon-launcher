"""Friend leaderboard (app/board.py): personal-best codes, no server."""
import base64
import json
import os
import unittest
import zlib
from unittest import mock

import sandbox

box = sandbox.get()
from app import board, statslink  # noqa: E402

RECORDS = [{"game": "emerald", "ruleset": "kaizo", "attempts": 10,
            "records": {"furthest": {"value": [0, 1, 3, 18, 16], "text": "1 badge · Lv 18"},
                        "level": {"value": 18}}},
           {"game": "leafgreen", "ruleset": "custom:sd1", "attempts": 4,
            "records": {"furthest": {"value": [0, 2, 0, 20, 0], "text": "2 badges"}}}]


def code_for(name, boards, t=1796400000):
    raw = zlib.compress(json.dumps({"v": 1, "name": name, "t": t, "b": boards}).encode())
    return board.PREFIX + base64.urlsafe_b64encode(raw).decode().rstrip("=")


class Board(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: os.path.exists(board.STORE) and os.remove(board.STORE))
        p = mock.patch.object(statslink, "records", return_value=RECORDS)
        p.start()
        self.addCleanup(p.stop)

    def test_code_round_trip_and_no_custom_setups(self):
        with self.assertRaises(board.BoardError):
            board.make_code("  ")
        code = board.make_code("the owner")
        self.assertTrue(code.startswith("IRONPB1-"))
        d = board.decode(code)
        self.assertEqual(d["name"], "the owner")
        self.assertEqual([(b["game"], b["ruleset"]) for b in d["boards"]], [("emerald", "kaizo")])
        self.assertNotIn("Users", json.dumps(d))                # numbers only, no paths

    def test_friends_ranked_per_game_and_ruleset(self):
        board.make_code("the owner")
        b = board.add_friend(code_for("Ash", [["emerald", "kaizo", 30, [0, 3, 0, 25, 0], "3 badges · Lv 25", 25],
                                              ["ruby", "kaizo", 2, [0, 0, 0, 5, 0], "Lv 5", 5]]))
        self.assertEqual(b["friends"], ["Ash"])
        em = next(g for g in b["boards"] if g["game"] == "emerald")
        self.assertEqual([(r["place"], r["name"], r["me"]) for r in em["rows"]], [(1, "Ash", False), (2, "the owner", True)])
        self.assertTrue(any(g["game"] == "ruby" for g in b["boards"]))   # only the friend: still shown
        with self.assertRaises(board.BoardError):                      # an older code doesn't replace a newer one
            board.add_friend(code_for("ash", [], t=1))
        board.add_friend(code_for("ASH", [], t=1796500000))             # a newer one does
        self.assertEqual(board.board()["boards"], [])
        self.assertEqual(board.remove_friend("Ash")["friends"], [])

    def test_bad_codes(self):
        for bad in ("", "IRON1-abc", "IRONPB1-!!!!", board.PREFIX + "A" * 30000):
            with self.assertRaises(board.BoardError):
                board.add_friend(bad)
        board.make_code("the owner")
        with self.assertRaises(board.BoardError):
            board.add_friend(code_for("the owner", []))                   # your own
        junk = board.decode(code_for("<b>Eve</b>", [["nope", "kaizo", 1, [1], "x", 1], ["emerald", 5, 1, [1], "", 1],
                                                     ["emerald", "kaizo", 1, ["x"], "", 1], "garbage"]))
        self.assertEqual((junk["name"], junk["boards"]), ("bEve/b", []))


if __name__ == "__main__":
    unittest.main()
