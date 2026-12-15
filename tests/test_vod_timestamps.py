"""VOD timestamps (2026-12-15): YouTube chapters for a stream, worked out from the attempt log (app/vod.py).

The Day recap's VOD timestamps… button opens /api/vod: one chapter per attempt titled with how it went, one per big
fight won (a set time before the win), one per death, counted from when you went live (stream mode coming on, or the
first attempt, or the time you set), kept to YouTube's rules: first at 0:00, at least 3, ascending, 10 s apart, under
5000 characters. ◀ ▶ go between streams (no break over 2 hours). All attempts here are made up.
"""
import json
import os
import re
import sys
import time
import unittest
from unittest import mock
import urllib.error
import urllib.request

import sandbox

box = sandbox.get()
A = box.attempts
from app import stream, vod  # noqa: E402

sys.path.insert(0, os.path.join(box.root, "modules", "stats"))
from ironstats import compute  # noqa: E402


def at(day, hour, minute=0, sec=0):
    return time.mktime((2026, 12, day, hour, minute, sec, 0, 0, -1))


NOW = at(15, 12)
LIVE = at(12, 19)          # went live at 19:00 on Dec 12


def make(pid, n, t, length, status="Died", starter="Mudkip", badges=0, fights=(), **kw):
    """An attempt started at t that lasted `length` seconds; fights: [(name, group, seconds in, badge or None)]."""
    r = A._new(pid, n, t)
    r.update(status=status, starter=starter, badges=badges, level=10 + 5 * badges,
             ended=None if status == "Running" else t + length, lastSeen=t + length, playtime=length,
             milestones=[{"name": name, "group": g, "t": t + sec} for name, g, sec, _ in fights],
             splits={str(b): {"pt": sec, "t": t + sec} for _, _, sec, b in fights if b}, **kw)
    return r


def sample():
    """Dec 9, an older stream. Dec 12 from 19:05: a long run (2 badges, dies to Wattson), a quick reset, a run that
    dies to a wild Geodude, and one still going with a rival win."""
    return [
        make("emerald-kaizo", 1, at(9, 20), 1500, badges=1, fights=[("Leader Roxanne", "Gym", 1200, 1)],
             killerTrainer="Leader Brawly"),
        make("emerald-kaizo", 2, at(12, 19, 5), 2400, badges=2, killerTrainer="Leader Wattson",
             fights=[("Leader Roxanne", "Gym", 900, 1), ("Leader Brawly", "Gym", 1800, 2)]),
        make("emerald-kaizo", 3, at(12, 19, 46), 40, status="Reset", starter="Treecko"),
        make("emerald-kaizo", 4, at(12, 19, 50), 700, starter="Torchic", killerTrainer="Wild Pokemon",
             killerMon="Geodude (Lv 9)"),
        make("emerald-kaizo", 5, at(12, 20, 5), 1500, status="Running", fights=[("Rival May", "Rival", 1200, None)]),
    ]


def views(recs):
    return [A.view(r) for r in recs]


def lines(o):
    return o["text"].split("\n")


class Chapters(unittest.TestCase):
    def vod(self, rows=None, **kw):
        kw.setdefault("now", NOW)
        return vod.chapters(views(sample()) if rows is None else rows, **kw)

    def test_streams_split_on_a_two_hour_break(self):
        s = vod.streams(views(sample()), now=NOW)
        self.assertEqual([x["attempts"] for x in s], [4, 1])                 # newest first
        self.assertEqual(s[0]["id"], int(at(12, 19, 5)))
        self.assertTrue(s[0]["label"].startswith("Sat, Dec 12 · 19:05 to "), s[0]["label"])
        self.assertEqual(vod.STREAM_GAP, compute.STREAM_GAP)                 # the Stream recap's rule

    def test_chapters_from_the_first_attempt(self):
        o = self.vod(compute=compute)
        self.assertEqual((o["liveFrom"], o["live"], o["lead"]), ("first", int(at(12, 19, 5)), 60))
        self.assertTrue(o["ok"])
        self.assertEqual((o["chapters"][0]["at"], o["count"]), (0, 9))

    def test_exact_list(self):
        o = self.vod(compute=compute)
        self.assertEqual(lines(o), [
            "0:00:00 #2 Mudkip · 2 badges · died to Leader Wattson",
            "0:14:00 #2 Badge 1: Leader Roxanne",
            "0:29:00 #2 Badge 2: Leader Brawly (first time ever!)",
            "0:39:00 #2 dies to Leader Wattson",
            "0:41:00 #3 Treecko · reset",
            "0:45:00 #4 Torchic · died to a wild Geodude (Lv 9)",
            "0:55:40 #4 dies to a wild Geodude (Lv 9)",
            "1:00:00 #5 Mudkip · still going",
            "1:19:00 #5 beats Rival May (first time ever!)",
        ])
        self.assertEqual([c["stamp"] for c in o["chapters"]][:2], ["0:00:00", "0:14:00"])

    def test_youtube_rules_hold(self):
        o = self.vod()
        ats = [c["at"] for c in o["chapters"]]
        self.assertEqual(ats[0], 0)
        self.assertGreaterEqual(len(ats), vod.MIN_CHAPTERS)
        self.assertTrue(all(b - a >= vod.MIN_GAP for a, b in zip(ats, ats[1:])), ats)
        for line in lines(o):
            self.assertRegex(line, r"^\d+:\d\d(:\d\d)? \S")

    def test_went_live_earlier_adds_a_stream_start(self):
        o = self.vod(live=LIVE)
        self.assertEqual((o["liveFrom"], lines(o)[0], lines(o)[1][:8]), ("you", "0:00:00 Stream start", "0:05:00 "))

    def test_stream_mode_coming_on_is_when_you_went_live(self):
        o = self.vod(stream_on=[at(9, 18), at(12, 18, 58), at(12, 21)])      # the latest before the first attempt
        self.assertEqual((o["liveFrom"], o["live"]), ("stream", int(at(12, 18, 58))))
        self.assertEqual(lines(o)[1][:8], "0:07:00 ")
        o = self.vod(stream_on=[at(12, 14)])                                  # hours before: not this stream
        self.assertEqual(o["liveFrom"], "first")

    def test_went_live_mid_run_keeps_the_run_going_then(self):
        o = self.vod(live=at(12, 19, 20))
        self.assertEqual(lines(o)[0], "0:00:00 #2 Mudkip · 2 badges · died to Leader Wattson")
        self.assertNotIn("Leader Roxanne", o["text"])                         # won before going live
        self.assertIn("0:14:00 #2 Badge 2: Leader Brawly", o["text"])

    def test_fight_lead(self):
        self.assertIn("0:15:00 #2 Badge 1: Leader Roxanne", self.vod(lead=0)["text"])
        self.assertIn("0:12:00 #2 Badge 1: Leader Roxanne", self.vod(lead=180)["text"])
        for bad in (45, "x", None, -60):
            with self.assertRaises(ValueError):
                self.vod(lead=bad)

    def test_quick_resets_and_close_events(self):
        t = at(12, 19)
        rows = views([make("emerald-kaizo", 10, t, 5, status="Reset"),
                      make("emerald-kaizo", 11, t + 6, 4, status="Reset", starter="Treecko"),
                      make("emerald-kaizo", 12, t + 12, 900, badges=1, fights=[("Leader Roxanne", "Gym", 600, 1)],
                           killerTrainer="Leader Roxanne"),
                      make("emerald-kaizo", 13, t + 920, 1200, killerTrainer="Youngster Calvin")])
        o = self.vod(rows=rows, lead=0)
        self.assertEqual(lines(o)[0], "0:00 #11 Treecko · reset")   # #10 lasted 5 s: the later start takes its place
        self.assertEqual(lines(o)[1], "0:12 #12 Mudkip · 1 badge · died to Leader Roxanne")
        ats = [c["at"] for c in o["chapters"]]
        self.assertTrue(all(b - a >= vod.MIN_GAP for a, b in zip(ats, ats[1:])), ats)
        # #12 died 300 s after the win and #13 started 8 s after that: the death and the start are joined
        self.assertIn("#12 dies to Leader Roxanne", o["text"])

    def test_a_quick_death_has_no_chapter_of_its_own(self):
        rows = views([make("emerald-kaizo", 1, at(12, 19), 90, killerTrainer="Youngster Calvin"),
                      make("emerald-kaizo", 2, at(12, 19, 2), 600, killerTrainer="Bug Catcher Rick")])
        self.assertEqual(lines(self.vod(rows=rows)), ["0:00 #1 Mudkip · died to Youngster Calvin",
                                                      "2:00 #2 Mudkip · died to Bug Catcher Rick",
                                                      "11:00 #2 dies to Bug Catcher Rick"])

    def test_several_games_name_the_game(self):
        rows = views(sample()[1:3] + [make("firered-standard", 1, at(12, 20), 900, starter="Squirtle")])
        self.assertIn("FireRed Standard #1 Squirtle · died", self.vod(rows=rows)["text"])
        self.assertIn("Emerald Kaizo #2 Mudkip", self.vod(rows=rows)["text"])

    def test_a_long_stream_fits_youtube(self):
        rows, t = [], at(12, 12)
        for n in range(1, 301):                                                # 300 early deaths and a few runs
            good = n % 25 == 0
            rows.append(make("emerald-kaizo", n, t, 1500 if good else 120, badges=1 if good else 0,
                             fights=[("Leader Roxanne", "Gym", 1200, 1)] if good else (),
                             killerTrainer="Youngster Calvin with a very long name for padding"))
            t += 1600 if good else 130
        o = self.vod(rows=views(rows))
        self.assertLessEqual(len(o["text"]), vod.BUDGET)
        self.assertTrue(o["ok"])
        self.assertTrue(any("ended before a badge" in n for n in o["notes"]), o["notes"])
        self.assertIn("#25 Mudkip · 1 badge", o["text"])
        self.assertIn("#25 Badge 1: Leader Roxanne", o["text"])

    def test_too_few_chapters_says_so(self):
        o = self.vod(rows=views([make("emerald-kaizo", 1, at(12, 19), 300, status="Reset")]))
        self.assertFalse(o["ok"])
        self.assertIn("at least 3 chapters", o["notes"][-1])

    def test_pick_a_stream_and_move_between_them(self):
        o = self.vod()
        self.assertEqual((o["prev"], o["next"], len(o["streams"])), (int(at(9, 20)), None, 2))
        old = self.vod(stream=o["prev"])
        self.assertEqual((old["stream"]["attempts"], old["prev"], old["next"]), (1, None, o["stream"]["id"]))
        self.assertIn("#1 Mudkip · 1 badge · died to Leader Brawly", old["text"])
        for bad in ("nope", 123):
            with self.assertRaises(ValueError):
                self.vod(stream=bad)

    def test_live_time_is_checked(self):
        for bad in (at(13, 2), at(12, 6), "soon", float("nan")):
            with self.assertRaises(ValueError):
                self.vod(live=bad)

    def test_no_attempts(self):
        o = self.vod(rows=[])
        self.assertEqual((o["stream"], o["text"], o["ok"]), (None, "", False))

    def test_names_typed_by_hand_stay_text(self):
        rows = views([make("emerald-kaizo", 1, at(12, 19), 900, starter="<b>Mud</b>", killerTrainer="Joey\nnew")])
        o = self.vod(rows=rows)
        self.assertIn("<b>Mud</b>", o["text"])           # plain text: the page escapes it when it shows it
        self.assertEqual(lines(o), ["0:00 #1 <b>Mud</b> · died to Joey new", "14:00 #1 dies to Joey new"])  # one line each


class StreamModeTimes(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(stream.statslink, "set_overlay", lambda on: None),
                  mock.patch.object(stream.statslink, "current", lambda: None)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: os.path.exists(stream.STORE) and os.remove(stream.STORE))

    def test_turning_stream_mode_on_is_remembered(self):
        stream.set_on(True, now=1000)
        stream.set_on(False)
        stream.set_on(True, now=2000)
        self.assertEqual(stream.on_times(), [1000, 2000])
        self.assertTrue(stream.is_on())
        stream.restore()                                   # the launcher starting with stream mode left on counts too
        self.assertEqual(len(stream.on_times()), 3)
        stream.set_on(False)
        stream.restore()                                   # ...but not with it off
        self.assertEqual(len(stream.on_times()), 3)
        self.assertFalse(stream.is_on())
        for i in range(60):
            stream.set_on(True, now=3000 + i)
        self.assertEqual(len(stream.on_times()), stream.ON_TIMES_KEPT)


class VodServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as resp:
            return json.loads(resp.read())

    def test_endpoint(self):
        box.reset_log()
        db = A._blank()
        for r in sample():
            db["attempts"][r["id"]] = r
        A.save(db)
        o = self.get("/api/vod")
        self.assertEqual((o["stream"]["attempts"], o["count"] >= 3, o["lead"]), (4, True, 60))
        o = self.get(f"/api/vod?stream={o['prev']}&lead=0&live={int(at(9, 19, 55))}")
        self.assertEqual((o["stream"]["attempts"], o["liveFrom"]), (1, "you"))
        self.assertEqual(o["text"].split("\n")[:2], ["0:00 Stream start", "5:00 #1 Mudkip · 1 badge · died to Leader Brawly"])
        for bad in ("?lead=7", "?stream=12", "?live=abc"):
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.get("/api/vod" + bad)
            self.assertEqual(e.exception.code, 400)
            self.assertIn("error", json.loads(e.exception.read()))


class VodPage(unittest.TestCase):
    def page(self):
        with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_button_dialog_and_copy(self):
        html = self.page()
        day = html[html.index('<dialog id="dayDlg"'):html.index("</dialog>", html.index('<dialog id="dayDlg"'))]
        self.assertIn('id="dayVod"', day)
        self.assertIn('<dialog id="vodDlg" class="dayrecap vod" aria-labelledby="vodTitle">', html)
        for el in ("vodPrev", "vodNext", "vodLive", "vodLead", "vodList", "vodNotes", "vodCopy", "vodClose"):
            self.assertIn(f'id="{el}"', html)
        self.assertIn('$("dayVod").onclick=()=>openVod();', html)
        self.assertIn("navigator.clipboard.writeText(VOD.text)", html)
        block = html[html.index("function renderVod(){"):html.index('$("dayVod").onclick')]
        for name in ("c.stamp", "c.text", "s.label", "n"):
            self.assertIn(f"esc({name})", block)                    # chapter titles hold names typed by hand
        leads = re.findall(r'<option value="(\d+)">', html[html.index('id="vodLead"'):html.index("</select>",
                                                                                                html.index('id="vodLead"'))])
        self.assertEqual(tuple(map(int, leads)), vod.LEADS)


if __name__ == "__main__":
    unittest.main()
