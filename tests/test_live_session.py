"""Stream sessions (2026-12-18): Start session on the Play tab, a break reminder, Take a break / I'm back, End session
and its recap, VOD chapters timed from the session's start, session.txt and the overlay's Session card.

- app/livesession.py: the stored session (title, reminder, breaks), the reminder's maths, End keeping a recap (not with
  no attempts), the recap's text and the sessions before and after, session.txt's line;
- the launcher's /api/livesession (GET, POST actions, /recap) and /api/vod?session= on the real server, from tracker
  events, with every chapter worked out by hand;
- stream mode's session.txt, the OBS scene's Session card, backups keeping data/livesession.json;
- the page's Session panel, break bar and recap, and the overlay's Session card, rendered in node on what the server
  sends; with IRONMON_BROWSER=1 tests/live_sweep.js drives it all in headless Chromium at 1280, 412 and 390 px.
The numbers themselves are compute.live_session's (modules/stats/tests/test_live_session.py).
"""
import json
import os
import shutil
import subprocess
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

import sandbox

box = sandbox.get()
A, core = box.attempts, box.core
from app import backup, livesession as L, obs, statslink, stream, vod  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def page():
    with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
        return f.read()


def overlay_page():
    with open(os.path.join(box.root, "modules", "stats", "ironstats", "overlay.html"), encoding="utf-8") as f:
        return f.read()


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def line(text, start):
    i = text.index(start)
    return text[i:text.index("\n", i)]


def node(js):
    out = subprocess.run([shutil.which("node"), "-"], input=js, capture_output=True, text=True, timeout=60,
                         encoding="utf-8", errors="replace")
    if out.returncode:
        raise AssertionError(out.stderr[-2000:])
    return json.loads(out.stdout.strip().splitlines()[-1])


def compute():
    return statslink.compute()


def clean():
    for p in (L.STORE,):
        if os.path.exists(p):
            os.remove(p)
    box.reset_log()


# ---------------------------------------------------------------- the made-up stream: tracker events, S0 = session start
S0 = int(time.time()) - 6000
_real_time = time.time


def setUpModule():
    """These tests start 6000 s after S0, whenever the suite gets to them. S0 is read when the files are loaded: on a busy
    PC this file came 11 minutes later and the session read 1h 51m (Dec 26 2026)."""
    late = _real_time() - (S0 + 6000)
    time.time = lambda: _real_time() - late


def tearDownModule():
    time.time = _real_time


def ev(n, t, typ="status", **kw):
    return {"profile": "emerald-kaizo", "attempt": n, "t": S0 + t, "type": typ, **kw}


def beat(n, t, who):
    return ev(n, t, "battle_end", outcome="won", battle={"trainer": who, "group": "Gym"})


EVENTS = [
    ev(1, 600, badges=0, playtime=20, lead={"species": "Mudkip", "level": 5}, location="Route 101"),
    beat(1, 1200, "LEADER ROXANNE"), ev(1, 1201, badges=1, playtime=900, lead={"species": "Mudkip", "level": 16}),
    ev(1, 1800, "game_over", result="lost", playtime=1500, location="Dewford Gym",
       battle={"trainer": "LEADER BRAWLY", "group": "Gym", "enemy": {"species": "Makuhita", "level": 18}}),
    ev(2, 2400, badges=0, playtime=20, lead={"species": "Mudkip", "level": 5}),
    beat(2, 3000, "LEADER ROXANNE"), ev(2, 3001, badges=1, playtime=800, lead={"species": "Mudkip", "level": 15}),
    ev(3, 4500, badges=0, playtime=20, lead={"species": "Treecko", "level": 5}),       # after End: not the session's
]
BREAK = (S0 + 2000, S0 + 2300)
END = S0 + 4000


def build_log():
    clean()
    db = A._blank()
    for e in EVENTS:
        A.apply_event(db, e)
    A.save(db)
    st = core.state()
    st["last"] = {"game": "emerald", "ruleset": "kaizo"}
    core.save_state(st)


def store_session(ended=True):
    """The session as Start, a 5-minute break and End would have stored it, at S0's times."""
    L.start("Road to 4 badges", 60, now=S0)
    L.take_break(now=BREAK[0])
    L.back(now=BREAK[1])
    if ended:
        L.end(rows(), compute(), now=END)


def rows():
    return statslink.stats().fresh_rows()


class Store(unittest.TestCase):
    """app/livesession.py on its own: what Start, a break, Snooze and End store, with a fixed clock."""

    def setUp(self):
        clean()
        self.addCleanup(clean)

    def test_start(self):
        s = L.start("  Road\tto\n4 badges ", 45, now=1000.5)
        self.assertEqual(s, {"id": 1000, "start": 1000.5, "title": "Road to 4 badges", "breakEvery": 45, "breaks": [],
                             "snooze": None})
        self.assertEqual(L.load()["current"], s)
        with self.assertRaisesRegex(ValueError, "already going"):
            L.start("again", 60, now=2000)
        L.discard()
        self.assertIsNone(L.current())
        self.assertEqual(L.start("x" * 80, 0, now=1)["title"], "x" * 60)
        L.discard()
        for bad in (50, "abc", None, -30, 240):
            with self.assertRaises(ValueError, msg=bad):
                L.start("", bad, now=1)
        self.assertIsNone(L.current())

    def test_nothing_going(self):
        for fn in (L.take_break, L.back, L.discard, lambda: L.snooze(10), lambda: L.update("t"),
                   lambda: L.end([], None)):
            with self.assertRaisesRegex(ValueError, "no session going"):
                fn()

    def test_breaks_and_the_reminder(self):
        T = 10_000
        L.start("", 60, now=T)
        r = L.reminder(L.current(), now=T + 3599)
        self.assertEqual((r["every"], r["since"], r["at"], r["due"]), (60, T, T + 3600, False))
        self.assertTrue(L.reminder(L.current(), now=T + 3600)["due"])
        with self.assertRaisesRegex(ValueError, "not on a break"):
            L.back(now=T + 3650)
        L.take_break(now=T + 3700)
        with self.assertRaisesRegex(ValueError, "already on a break"):
            L.take_break(now=T + 3710)
        self.assertTrue(L.on_break(L.current()))
        r = L.reminder(L.current(), now=T + 9999)
        self.assertEqual((r["at"], r["due"]), (None, False))                      # no reminder while away
        L.back(now=T + 4000)
        self.assertEqual(L.current()["breaks"], [{"start": T + 3700, "end": T + 4000}])
        self.assertEqual(L.reminder(L.current(), now=T + 4001)["at"], T + 4000 + 3600)   # counted from the break's end
        L.snooze(10, now=T + 7700)
        r = L.reminder(L.current(), now=T + 7700)
        self.assertEqual((r["at"], r["due"], r["snoozed"]), (T + 8300, False, True))
        self.assertTrue(L.reminder(L.current(), now=T + 8300)["due"])
        with self.assertRaisesRegex(ValueError, "Snooze for"):
            L.snooze(7, now=T + 7700)
        L.update(break_every=0)
        r = L.reminder(L.current(), now=T + 99999)
        self.assertEqual((r["every"], r["at"], r["due"]), (0, None, False))
        L.update(title="  New\ttitle ")
        self.assertEqual(L.current()["title"], "New title")
        with self.assertRaises(ValueError):
            L.update(break_every=7)

    def test_a_snooze_from_before_the_last_break_is_forgotten(self):
        L.start("", 30, now=0)
        L.snooze(30, now=1700)              # reminder at 3500
        L.take_break(now=1800)
        L.back(now=1900)                    # a new reminder at 1900 + 1800 = 3700, later than the snooze
        r = L.reminder(L.current(), now=1901)
        self.assertEqual((r["at"], r["snoozed"]), (3700, False))

    def test_a_broken_file_is_no_session(self):
        os.makedirs(os.path.dirname(L.STORE), exist_ok=True)
        for text in ("not json", "[1, 2]", '{"current": {"start": "x"}, "history": [{"start": 1}]}'):
            with open(L.STORE, "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(L.load(), {"current": None, "history": []}, text)
        L.start("", 60, now=5)                                                    # and Start still works
        self.assertEqual(L.current()["start"], 5)

    def test_obs_line(self):
        s = {"live": True, "elapsed": 5000, "attempts": 12, "deaths": 9, "wins": 0, "best": {"badges": 3, "status": "Died"},
             "onBreak": False}
        self.assertEqual(L.obs_line(s), "Session 1h 23m - 12 attempts, 9 deaths - Best: 3 badges")
        self.assertEqual(L.obs_line(dict(s, onBreak=True, attempts=1, deaths=1, wins=1, best={"status": "Won"})),
                         "On a break - Session 1h 23m - 1 attempt, 1 death, 1 win - Best: Won!")
        self.assertEqual(L.obs_line(dict(s, elapsed=59, attempts=0, deaths=0, best=None)),
                         "Session 0m - 0 attempts, 0 deaths")
        self.assertEqual(L.obs_line(dict(s, live=False)), "")
        self.assertEqual(L.obs_line(None), "")


class FromTheTracker(unittest.TestCase):
    """Tracker events -> the log -> a session's recap, history and VOD chapters, through the real server."""

    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def setUp(self):
        build_log()
        self.addCleanup(clean)

    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as r:
            return json.loads(r.read())

    def post(self, body, origin=None, ctype="application/json"):
        h = {"Content-Type": ctype}
        if origin:
            h["Origin"] = origin
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/livesession", data=json.dumps(body).encode(),
                                     headers=h, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def bad(self, path):
        with self.assertRaises(urllib.error.HTTPError) as c:
            self.get(path)
        return c.exception.code, json.loads(c.exception.read())

    def test_the_recap(self):
        store_session()
        h = L.load()["history"]
        self.assertEqual(len(h), 1)
        self.assertEqual({k: h[0][k] for k in ("id", "start", "end", "title", "attempts", "deaths", "wins")},
                         {"id": S0, "start": S0, "end": END, "title": "Road to 4 badges", "attempts": 2, "deaths": 1,
                          "wins": 0})
        self.assertEqual(h[0]["best"]["n"], 1)
        self.assertEqual(h[0]["breaks"], [{"start": BREAK[0], "end": BREAK[1]}])
        d = self.get(f"/api/livesession/recap?id={S0}")
        self.assertEqual((d["attempts"], d["deaths"], d["bossWins"], d["breaks"], d["breakTime"], d["playTime"]),
                         (2, 1, 2, 1, 300, 3700))
        self.assertEqual([x["n"] for x in d["strip"]], [1, 2])                 # #3 started after End
        self.assertEqual(d["strip"][1]["status"], "Reset")          # #3's start (after End) closed it as reset
        self.assertEqual(d["deathsBy"], [{"id": "boss", "label": "Big fights", "count": 1}])
        self.assertEqual(d["killers"], [{"name": "Leader Brawly", "count": 1}])
        self.assertEqual([(f["name"], f["n"]) for f in d["firsts"]], [("Leader Roxanne", 1)])
        self.assertEqual((d["prev"], d["next"], d["live"]), (None, None, False))
        lines = d["text"].split("\n")
        self.assertTrue(lines[0].startswith("Ironmon session · "))
        self.assertTrue(lines[0].endswith(" (1h 06m, 1h 01m played, 1 break)"), lines[0])
        self.assertEqual(lines[1:], [
            "Road to 4 badges",
            "2 attempts (Emerald Kaizo) · 1 death · 0 wins · 1 reset · 2 big fights won",
            "Best: Emerald Kaizo #1 · Mudkip · 1 badge · Leader Roxanne · Lv 16",
            "First time beating: Leader Roxanne",
            "Deaths: Big fights 1",
            "Ended by: Leader Brawly (1)",
        ])
        self.assertEqual(self.get("/api/livesession/recap")["id"], S0)            # no id: the latest kept
        self.assertEqual(self.bad("/api/livesession/recap?id=12345")[0], 400)
        self.assertEqual(self.bad("/api/livesession/recap?id=abc")[0], 400)

    def test_vod_chapters_from_the_sessions_start(self):
        store_session()
        d = self.get(f"/api/vod?session={S0}&lead=0")
        self.assertEqual((d["liveFrom"], d["live"], d["session"]["id"], d["ok"]), ("session", S0, S0, True))
        self.assertEqual(d["text"].split("\n"), [
            "0:00 Stream start",
            "10:00 #1 Mudkip · 1 badge · died to Leader Brawly",
            "20:00 #1 Badge 1: Leader Roxanne (first time ever!)",
            "30:00 #1 dies to Leader Brawly",
            "33:20 Break (5 min)",
            "38:20 Back from the break",
            "40:00 #2 Mudkip · 1 badge · reset",
            "50:00 #2 Badge 1: Leader Roxanne",
        ])
        # a fight chapter a minute before the win (the default)
        d = self.get(f"/api/vod?session={S0}")
        self.assertIn("19:00 #1 Badge 1: Leader Roxanne (first time ever!)", d["text"])
        self.assertEqual(self.bad(f"/api/vod?session={S0}&lead=7")[0], 400)
        self.assertEqual(self.bad("/api/vod?session=99")[0], 400)

    def test_vod_chapters_with_no_attempts_yet(self):
        L.start("", 60, now=S0 + 5000)
        d = self.get(f"/api/vod?session={S0 + 5000}")
        self.assertEqual((d["stream"], d["count"], d["ok"], d["liveFrom"]), (None, 0, False, "session"))
        self.assertIn("No attempts in this session yet", d["notes"][0])

    def test_the_panel_api(self):
        st, d = self.post({"action": "start", "title": "Seed of the week", "every": 30})
        self.assertEqual(st, 200)
        c = d["current"]
        self.assertEqual((c["title"], c["breakEvery"], c["live"], c["attempts"], c["reminder"]["every"]),
                         ("Seed of the week", 30, True, 0, 30))
        self.assertEqual(d["choices"], {"breakEvery": [0, 30, 45, 60, 90, 120], "snooze": [5, 10, 15, 30], "default": 60})
        self.assertEqual(self.post({"action": "start"})[0], 400)                   # one at a time
        st, d = self.post({"action": "break"})
        self.assertTrue(d["current"]["onBreak"])
        self.assertEqual(self.post({"action": "break"})[0], 400)
        st, d = self.post({"action": "back"})
        self.assertEqual((d["current"]["onBreak"], d["current"]["breaks"]), (False, 1))
        at = d["current"]["reminder"]["at"]                                         # 30 min after I'm back
        st, d = self.post({"action": "snooze", "minutes": 15})                     # 15 min from now: sooner, no change
        self.assertEqual((st, d["current"]["reminder"]["at"], d["current"]["reminder"]["snoozed"]), (200, at, False))
        self.assertEqual(self.post({"action": "snooze", "minutes": 7})[0], 400)
        st, d = self.post({"action": "update", "every": 0})
        self.assertEqual((d["current"]["breakEvery"], d["current"]["reminder"]["at"]), (0, None))
        self.assertEqual(self.post({"action": "update", "every": 33})[0], 400)
        self.assertEqual(self.post({"action": "explode"})[0], 400)
        self.assertEqual(self.post({"action": "end"}, origin="http://evil.example")[0], 403)
        self.assertEqual(self.post({"action": "end"}, ctype="text/plain")[0], 415)
        self.assertIsNotNone(L.current())                                           # neither ended it
        st, d = self.post({"action": "end"})                                        # nothing played since Start
        self.assertEqual((st, d["ended"]["kept"], d["current"], d["history"]), (200, False, None, []))
        self.assertEqual(self.post({"action": "end"})[0], 400)

    def test_the_session_going_now_and_history(self):
        store_session()                                                             # the first, kept
        L.start("", 60, now=END + 100)
        d = self.get("/api/livesession")
        c = d["current"]
        self.assertEqual((c["id"], c["live"], c["prev"], c["next"]), (END + 100, True, S0, None))
        self.assertEqual(c["attempts"], 1)              # #3 started at S0 + 4500; #2 was last seen before this session
        self.assertEqual([h["id"] for h in d["history"]], [S0])
        self.assertEqual(d["history"][0]["attempts"], 2)
        # a reminder every 60 minutes, counted from the start 1900 s ago: not due yet
        self.assertFalse(c["reminder"]["due"])
        self.assertEqual(c["reminder"]["at"], END + 100 + 3600)
        r = self.get(f"/api/livesession/recap?id={S0}")
        self.assertEqual((r["prev"], r["next"]), (None, None))       # the one going now isn't in the history yet
        L.end(rows(), compute(), now=time.time())
        r = self.get(f"/api/livesession/recap?id={S0}")
        self.assertEqual(r["next"], END + 100)
        self.assertEqual(self.get(f"/api/livesession/recap?id={END + 100}")["prev"], S0)


class StreamAndObs(unittest.TestCase):
    def setUp(self):
        build_log()
        self.addCleanup(clean)
        p = mock.patch.object(statslink, "set_overlay", lambda on: None)   # no overlay server in a test
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(lambda: os.path.exists(stream.STORE) and os.remove(stream.STORE))
        stream._last.clear()

    def test_session_txt(self):
        self.assertIn("session", stream.FILES)
        st = stream.set_on(True)
        self.addCleanup(stream.set_on, False)
        with open(st["files"]["session"], encoding="utf-8") as f:
            self.assertEqual(f.read(), "")                                     # no session going
        clock = mock.patch.object(time, "time", lambda: S0 + 6000.0)     # to the minute, however slow the PC
        clock.start()
        self.addCleanup(clock.stop)
        store_session(ended=False)
        stream.tick()
        with open(st["files"]["session"], encoding="utf-8") as f:
            got = f.read()
        # started 6000 s ago (1h 40m): #1 died, #2 and #3 are going; #1's badge is the best
        self.assertEqual(got, "Session 1h 40m - 3 attempts, 1 death - Best: 1 badge")
        L.take_break()
        stream.tick()
        with open(st["files"]["session"], encoding="utf-8") as f:
            self.assertTrue(f.read().startswith("On a break - Session 1h 40m"))

    def test_the_obs_scene(self):
        self.assertEqual(obs.session_url("http://127.0.0.1:47920/?bg=transparent&scale=1.5&next=0"),
                         "http://127.0.0.1:47920/?bg=transparent&scale=1.5&show=live")
        d = obs.collection("http://127.0.0.1:47920/?bg=transparent&scale=1.5", {"session": "x.txt"})
        by = {s["name"]: s for s in d["sources"]}
        src = by["Ironmon session"]["settings"]
        self.assertEqual((src["url"], src["width"], src["height"]),
                         ("http://127.0.0.1:47920/?bg=transparent&scale=1.5&show=live", 840, 660))
        items = {i["name"]: i for i in by["Ironmon"]["settings"]["items"]}
        self.assertFalse(items["Ironmon session"]["visible"])
        self.assertEqual(items["Ironmon session"]["pos"], {"x": 1920.0 - 840 - 24, "y": 24.0})   # the top right
        self.assertFalse(items["Ironmon session (text)"]["visible"])
        self.assertEqual(len({i["id"] for i in items.values()}), len(items))
        out = obs.write_scene()
        with open(out["path"], encoding="utf-8") as f:
            names = [s["name"] for s in json.load(f)["sources"]]
        self.assertIn("Ironmon session (text)", names)

    def test_backups_keep_the_sessions(self):
        self.assertIn("livesession.json", backup.NIGHTLY_DATA)
        self.assertEqual(backup.SETTING_NAMES["livesession.json"], "stream sessions")


# ---------------------------------------------------------------- the page and the overlay card, in node
def summary(live=True, on_break=False):
    """A session summary as /api/livesession sends it (compute.live_session + recap_of)."""
    return {
        "id": 1700000000, "title": "Road to 4 badges", "start": 1700000000, "end": None if live else 1700006000,
        "live": live, "elapsed": 6000, "breakTime": 300, "playTime": 5700, "breaks": 1, "onBreak": on_break,
        "breakStart": 1700005880 if on_break else None, "attempts": 6, "deaths": 4, "wins": 0, "resets": 1,
        "carried": 1, "running": None, "bossWins": 4, "avgDeathLevel": 17.0, "perHour": 3.8,
        "best": {"id": "emerald-kaizo#4", "n": 4, "status": "Died", "badges": 3, "level": 28, "furthest": "Leader Wattson",
                 "starter": "Mudkip", "gameName": "Emerald", "rulesetName": "Kaizo", "killerTrainer": "Leader Flannery"},
        "deathsBy": [{"id": "boss", "label": "Big fights", "count": 2}, {"id": "trainer", "label": "Trainers", "count": 1},
                     {"id": "wild", "label": "Wild Pokemon", "count": 1}],
        "killers": [{"name": "Leader <Flannery>", "count": 2}, {"name": "Wild Geodude", "count": 1},
                    {"name": "Bug Catcher Rick", "count": 1}],
        "games": [{"name": "Emerald Kaizo", "count": 6}],
        "pbs": [{"gameName": "Emerald", "rulesetName": "Kaizo", "records": [
            {"id": "furthest", "label": "Furthest run", "text": "3 badges · Leader Wattson · Lv 28",
             "previousText": "2 badges · Leader Brawly · Lv 20", "attempt": {"id": "emerald-kaizo#4", "n": 4}},
            {"id": "badges", "label": "Most badges", "text": "3", "previousText": "2", "attempt": {"n": 4}}]}],
        "firsts": [{"name": "Leader Wattson", "gameName": "Emerald", "rulesetName": "Kaizo", "n": 4}],
        "strip": [{"id": "a", "n": 3, "status": "Died", "badges": 1, "best": False},
                  {"id": "b", "n": 4, "status": "Died", "badges": 3, "best": True},
                  {"id": "c", "n": 5, "status": "Reset", "badges": 0, "best": False},
                  {"id": "d", "n": 8, "status": "Running", "badges": 1, "best": False}],
        "generated": 1700006000, "label": "Fri, Dec 18 · since 19:02", "text": "the text", "prev": None, "next": None,
    }


def panel_js(d, now_ms, store=None, after=""):
    """The Session panel's code from the page, run in node on `d` (/api/livesession) with Date.now() = now_ms."""
    html = page()
    return "\n".join([
        f"const store = {json.dumps(store or {})}; const localStorage = {{getItem: k => store[k] ?? null, setItem: (k, v) => {{ store[k] = String(v) }}}};",
        "const els = {}; const $ = id => els[id] || (els[id] = {id, innerHTML: '', textContent: '', hidden: true, "
        "classList: {on: new Set(), toggle(c, v) { v ? this.on.add(c) : this.on.delete(c) }}});",
        f"Date.now = () => {now_ms};",
        "const helpQ = () => '<a class=\"q\">?</a>';",
        line(html, "const esc=s=>"),
        line(html, "function fmtDur(s)"),
        between(html, "let LIVE=null,liveAt=0", "\nasync function loadLive()"),
        between(html, "function renderLive(){", "\nasync function liveAct("),
        # fetched when the server made it (or now, with no session going): the clocks count on from there
        f"LIVE = {json.dumps(d)}; liveAt = {(d.get('current') or {}).get('generated') or now_ms / 1000};",
        "renderLive();",
        after,
        "console.log(JSON.stringify({html: els.live.innerHTML, brk: [...els.live.classList.on], "
        "bar: els.breakBanner.innerHTML, barHidden: els.breakBanner.hidden, extra: typeof extra === 'undefined' ? null : extra}));"])


def status(cur, history=()):
    return {"current": cur, "history": list(history),
            "choices": {"breakEvery": [0, 30, 45, 60, 90, 120], "snooze": [5, 10, 15, 30], "default": 60}}


@unittest.skipUnless(shutil.which("node"), "needs node")
class Panel(unittest.TestCase):
    def test_not_started(self):
        o = node(panel_js(status(None), 1700006000000))
        h = o["html"]
        self.assertIn('<button type="button" class="pri" id="lvStart">Start session</button>', h)
        self.assertIn('data-enter="lvStart"', h)
        self.assertIn('<option value="60" selected>every 60 min</option>', h)       # the default
        self.assertIn('<option value="0">off</option>', h)
        self.assertNotIn("lvPast", h)                                                 # no sessions yet
        self.assertTrue(o["barHidden"])
        # the reminder last picked is remembered; past sessions open the recap
        o = node(panel_js(status(None, [{"id": 1}]), 1700006000000, {"ironmon.liveEvery": "45"}))
        self.assertIn('<option value="45" selected>every 45 min</option>', o["html"])
        self.assertIn('id="lvPast"', o["html"])
        o = node(panel_js(status(None), 1700006000000, {"ironmon.liveEvery": "7"}))  # not a choice: the default
        self.assertIn('<option value="60" selected>', o["html"])

    def test_going(self):
        cur = dict(summary(), breakEvery=60, reminder={"every": 60, "since": 1700003300, "at": 1700006900, "due": False,
                                                       "snoozed": False})
        # 10 s after the fetch: the clock and the time played count on
        o = node(panel_js(status(cur), 1700006010000))
        h = o["html"]
        self.assertIn('<span class="lstate">LIVE</span><span class="lclock" id="lvClock" title="Time since you pressed Start session">1:40:10</span>', h)
        self.assertIn("<small title=\"Road to 4 badges · Fri, Dec 18 · since 19:02\">", h)
        self.assertIn('<div class=""><b>6</b><span>Attempts</span></div><div class="d"><b>4</b><span>Deaths</span></div>'
                      '<div class="g"><b>4</b><span>Boss wins</span></div><div class=""><b>1:35</b><span>Played</span></div>', h)
        self.assertIn('<span class="t" title="#4 · 3 badges · Leader Wattson · Lv 28 · Mudkip">', h)
        self.assertIn(">furthest run 3 badges · Leader Wattson · Lv 28</span>", h)
        # what ended runs: 2 of 4 big fights (50%), a trainer and a wild Pokemon (25% each), in the Stats tab's colours
        self.assertIn('<i class="ek-boss" style="width:50.00%"></i><i class="ek-trainer" style="width:25.00%"></i>'
                      '<i class="ek-wild" style="width:25.00%"></i>', h)
        self.assertIn("Big fights <b>2</b>", h)
        self.assertIn("Leader &lt;Flannery&gt; ×2 · Wild Geodude ×1 · Bug Catcher Rick ×1", h)   # escaped
        # the strip: height by badges against the session's most (3): 15 + 85 * b / 3
        self.assertIn('<i class="Died" title="#3: died, 1 badge" style="height:43.3%"></i>', h)
        self.assertIn('<i class="Died best" title="#4: died, 3 badges, the session&#39;s best" style="height:100.0%"></i>', h)   # escaped
        self.assertIn('<i class="Reset" title="#5: reset, 0 badges" style="height:15.0%"></i>', h)
        self.assertIn('<i class="Running" title="#8: going, 1 badge" style="height:43.3%"></i>', h)
        self.assertIn('<option value="60" selected>Remind every 60 min</option>', h)
        self.assertIn('id="lvBreak"', h)
        self.assertNotIn('id="lvBack"', h)
        self.assertIn('<p class="note" id="lvNext">Break reminder in 14m.</p>', h)      # 890 s left
        self.assertEqual(o["brk"], [])
        self.assertTrue(o["barHidden"])

    def test_an_answer_older_than_a_press_is_dropped(self):
        # the 15-second refresh asked before Start was pressed and answers after it: the panel keeps Start's answer
        going = status(dict(summary(), breakEvery=60, reminder={"every": 60, "at": None, "due": False}))
        js = panel_js(status(None), 1700006000000).rsplit("console.log", 1)[0].replace(
            between(page(), "let LIVE=null,liveAt=0", "\nasync function loadLive()"),
            between(page(), "let LIVE=null,liveAt=0", "\nasync function liveClick("))
        js += "\n".join([
            "let release; const slow = new Promise(r => { release = r });",
            f"const api = async (url, body) => body ? {json.dumps(going)} : (await slow, {json.dumps(status(None))});",
            "const showJob = () => {};",
            "(async () => { const old = loadLive(); await liveAct({action: 'start'}); release(); await old;",
            "  console.log(JSON.stringify({html: els.live.innerHTML})) })();"])
        h = node(js)["html"]
        self.assertIn('id="lvClock"', h)
        self.assertNotIn('id="lvStart"', h)

    def test_a_win_shows_wins(self):
        cur = dict(summary(), wins=1, breakEvery=0, reminder={"every": 0, "at": None, "due": False})
        h = node(panel_js(status(cur), 1700006000000))["html"]
        self.assertIn('<div class="g"><b>1</b><span>Wins</span></div>', h)
        self.assertNotIn("lvNext", h)                                                  # no reminder: no countdown

    def test_the_reminder_falls_due(self):
        cur = dict(summary(), breakEvery=60, reminder={"every": 60, "since": 1700002400, "at": 1700006000, "due": True,
                                                       "snoozed": False})
        o = node(panel_js(status(cur), 1700006000000))
        self.assertFalse(o["barHidden"])
        self.assertIn("<b>Time for a break.</b> 1h 0m of play since your last break.", o["bar"])
        self.assertIn('<button type="button" class="pri" id="bbBreak">Take a break</button>'
                      '<button type="button" id="bbSnooze">Snooze 10 min</button>', o["bar"])
        self.assertNotIn("lvNext", o["html"])
        # one second before it's due (by the page's clock), nothing shows
        o = node(panel_js(status(dict(cur, generated=1700005990)), 1700006000000 - 1000))
        self.assertTrue(o["barHidden"])

    def test_on_a_break(self):
        cur = dict(summary(on_break=True), breakEvery=60, reminder={"every": 60, "at": None, "due": False})
        o = node(panel_js(status(cur), 1700006005000))
        h = o["html"]
        self.assertEqual(o["brk"], ["brk"])
        self.assertIn("<h3>On a break<small", h)
        self.assertIn('<span class="lstate">BRB</span>', h)
        self.assertIn('On a break for <b id="lvBrk">0:02:05</b>.', h)                   # since 1700005880, 5 s on
        self.assertIn('<button type="button" class="pri" id="lvBack">I\'m back</button>', h)
        self.assertNotIn('id="lvBreak"', h)
        self.assertIn("<b>1:35</b><span>Played</span>", h)                              # a break isn't play
        self.assertTrue(o["barHidden"])

    def test_no_attempts_yet(self):
        cur = dict(summary(), attempts=0, deaths=0, bossWins=0, best=None, deathsBy=[], killers=[], pbs=[], strip=[],
                   breakEvery=60, reminder={"every": 60, "at": 1700009000, "due": False})
        h = node(panel_js(status(cur), 1700006000000))["html"]
        self.assertIn("No attempts yet this session", h)
        self.assertNotIn("lstrip", h)
        self.assertNotIn("ldby", h)

    def test_the_recap(self):
        html = page()
        d = dict(summary(live=False), prev=1600000000, next=None, label="Fri, Dec 18 · 19:02 to 20:42")
        hist = [{"id": 1700000000, "title": "Road to 4 badges", "label": "Fri, Dec 18 · 19:02 to 20:42", "attempts": 6,
                 "best": d["best"]},
                {"id": 1600000000, "title": "", "label": "Thu, Dec 17 · 18:00 to 19:00", "attempts": 1, "best": None}]
        js = "\n".join([
            "const els = {}; const $ = id => els[id] || (els[id] = {id, innerHTML: '', textContent: '', disabled: false});",
            line(html, "const esc=s=>"), line(html, "function fmtDur(s)"),
            between(html, "function liveRun(b)", "\nasync function loadLive()"),
            "let bars_ = {}; function bars(el, list) { bars_[el.id] = list }",
            between(html, "function renderLs(){", "\n$(\"lsPrev\").onclick"),
            f"let LIVE = {json.dumps(status(None, hist))}, LS = {json.dumps(d)};",
            "els.lsEnders = {id: 'lsEnders'}; els.lsWho = {id: 'lsWho'};",
            "renderLs();",
            "console.log(JSON.stringify({title: els.lsTitle.innerHTML, body: els.lsBody.innerHTML, prev: els.lsPrev.disabled,"
            " next: els.lsNext.disabled, vod: els.lsVod.disabled, bars: bars_}))"])
        o = node(js)
        self.assertEqual(o["title"], "Session recap<small>Fri, Dec 18 · 19:02 to 20:42</small>")
        self.assertEqual((o["prev"], o["next"], o["vod"]), (False, True, False))
        b = o["body"]
        self.assertIn('<div><span class="k">Attempts</span>6</div><div><span class="k">Deaths</span>4</div>'
                      '<div><span class="k">Wins</span>0</div><div><span class="k">Played</span>1h 35m</div>'
                      '<div><span class="k">1 break</span>5m</div>', b)
        self.assertIn("<b>Road to 4 badges</b> · Emerald Kaizo · 1 reset · 4 big fights won · 3.8 attempts an hour · "
                      "1 carried in from before the start", b)
        self.assertIn("<b>Emerald Kaizo #4</b> · Mudkip · 3 badges · Leader Wattson · Lv 28", b)
        self.assertIn("furthest run <b>3 badges · Leader Wattson · Lv 28</b>", b)
        self.assertIn('<span class="first">Leader Wattson</span>', b)
        self.assertEqual(o["bars"], {"lsEnders": [["Big fights", 2], ["Trainers", 1], ["Wild Pokemon", 1]],
                                     "lsWho": [["Leader <Flannery>", 2], ["Wild Geodude", 1], ["Bug Catcher Rick", 1]]})
        rows = b.split('<li><button type="button" data-ls=')[1:]
        self.assertEqual(len(rows), 2)
        self.assertIn('class="on" aria-current="true"', rows[0])                        # the one shown
        self.assertIn("<small>6 attempts · best 3 badges · Leader Wattson · Lv 28</small>", rows[0])
        self.assertIn("<span>Thu, Dec 17 · 18:00 to 19:00</span><small>1 attempt</small>", rows[1])

    def test_builder_address(self):
        html = page()
        js = "\n".join([between(html, "const OV_DEF=", "let ovOpts="),
                        between(html, "function ovLiveUrl", "// The Splits card"),
                        "const B = 'http://127.0.0.1:47920/';",
                        "console.log(JSON.stringify([ovLiveUrl(B, {}), ovLiveUrl(B, {scale: '1.5'}), ovLiveUrl(B, {bg: false}),"
                        " ovLiveUrl('http://127.0.0.1:47920/?x=1', {})]))"])
        self.assertEqual(node(js), ["http://127.0.0.1:47920/?bg=transparent&show=live",
                                    "http://127.0.0.1:47920/?bg=transparent&scale=1.5&show=live",
                                    "http://127.0.0.1:47920/?show=live", "http://127.0.0.1:47920/?bg=transparent&show=live"])

    def test_wiring(self):
        html = page()
        self.assertIn('<section class="panel live" id="live" aria-label="Stream session"></section>', html)
        self.assertLess(html.index('id="live"'), html.index('id="today"'))             # above Today
        self.assertIn("loadLive();setInterval(keepFocus(loadLive),15000);", html)
        self.assertIn("jobs.push(loadGames(),loadToday(),loadLive(),", html)          # F5 on the Play tab
        self.assertIn("lsDlg:()=>LS?openLiveRecap(LS.id):null", html)                   # F5 with the recap open
        self.assertIn('if(!armed("End the session?', html)                              # End asks twice
        self.assertIn("const d=VOD,s=d.stream,ses=d.session;", html)


@unittest.skipUnless(shutil.which("node"), "needs node")
class OverlayCard(unittest.TestCase):
    def card(self, d, now_ms=1700006000000, after=""):
        h = overlay_page()
        js = "\n".join([
            f"Date.now = () => {now_ms};",
            "const q = new URLSearchParams('show=live');",
            line(h, "const esc = s =>"),
            between(h, "function statusTag(r, isBest) {", "\n}") + "\n}",
            between(h, "const clockT = s =>", "function paceHtml"),
            between(h, "const hm = t =>", "\nfunction streamHtml(s) {"),
            between(h, "// The Session card (?show=live)", "function renderLive("),
            f"const out = liveHtml({json.dumps(d)});",
            after,
            "console.log(JSON.stringify(out));"])
        return node(js)

    def test_live(self):
        h = self.card({"state": "live", "session": summary()})
        self.assertIn('<span class="title">This session</span><span class="setup">Road to 4 badges &middot; Emerald Kaizo &middot; Since ', h)
        self.assertIn('<small>LIVE</small><span class="lc">1:40:00</span>', h)
        self.assertIn('<div class=""><span class="num">6</span><small>Attempts</small></div>'
                      '<div class="d"><span class="num">4</span><small>Deaths</small></div>'
                      '<div class="g"><span class="num">4</span><small>Boss wins</small></div>'
                      '<div class="g"><span class="num">3</span><small>Best badges</small></div>', h)
        self.assertIn("<b>3</b> badges &middot; Leader Wattson &middot; Lv 28", h)
        self.assertIn('<i class="dk-boss" style="width:50.00%"></i><i class="dk-trainer" style="width:25.00%"></i>', h)
        self.assertIn('<span><i class="dk-wild"></i>Wild <b>1</b></span>', h)
        self.assertIn("Leader &lt;Flannery&gt; <span class=\"m\">&times;2</span> &middot; Wild Geodude", h)
        self.assertNotIn("Bug Catcher Rick", h)                                          # two killers on the card
        self.assertIn('<div class="pbs">New PB! <span>Furthest run 3 badges · Leader Wattson · Lv 28 (was 2 badges', h)
        self.assertIn('<div class="pbs ach lfirst">First time beating <span>Leader Wattson</span></div>', h)
        self.assertEqual(h.count("<i class=\"Died"), 2)
        self.assertIn('<i class="Died best" style="height:100.0%"></i>', h)
        self.assertIn('Played <span class="num">1h 35m</span>', h)
        self.assertIn('Breaks <span class="num">1</span>', h)
        self.assertIn('Per hour <span class="num">3.8</span>', h)
        self.assertNotIn("Be right back", h)

    def test_be_right_back(self):
        h = self.card({"state": "live", "session": summary(on_break=True)})
        self.assertIn('<span class="title">On a break</span>', h)
        self.assertIn('<div class="big">Be right back</div><div class="who">On a break for <span class="num lb">2:00</span>', h)

    def test_over_and_none(self):
        h = self.card({"state": "over", "session": summary(live=False)})
        self.assertIn('<span class="title">Last session</span>', h)
        self.assertIn('<small>TOTAL</small><span class="lc">1:40:00</span>', h)
        h = self.card({"state": "live", "session": dict(summary(), attempts=0, deaths=0, bossWins=0, best=None,
                                                       deathsBy=[], killers=[], pbs=[], firsts=[], strip=[], breaks=0,
                                                       perHour=None)})
        self.assertIn("No attempts yet this session", h)
        self.assertNotIn("lfoot", h)

    def test_the_clock_counts_on(self):
        # liveTick between fetches: 65 s after the fetch the card's clock says 1:41:05
        h = overlay_page()
        js = "\n".join([
            "let now = 1700006000000; Date.now = () => now;",
            "const els = {'.lc': {textContent: ''}, '.lb': {textContent: ''}};",
            "const document = {querySelector: s => els[s] || null};",
            between(h, "const clockT = s =>", "function paceHtml"),
            between(h, "let liveClock = null;", "\nfunction liveHtml(d)"),
            between(h, "function liveTick() {", "\nfunction renderLive("),
            "liveClock = {elapsed: 6000, live: true, at: now / 1000, brk: 120};",
            "now += 65000; liveTick();",
            "const a = [els['.lc'].textContent, els['.lb'].textContent];",
            "liveClock = {elapsed: 6000, live: false, at: now / 1000, brk: 0}; now += 65000; liveTick();",
            "console.log(JSON.stringify(a.concat([els['.lc'].textContent])));"])
        self.assertEqual(node(js), ["1:41:05", "3:05", "1:40:00"])                   # an ended session stays put

    def test_wiring(self):
        h = overlay_page()
        self.assertIn('if (SHOW_LIVE) return renderLive(await (await fetch("/api/livesession", {cache: "no-store"})).json());', h)
        self.assertIn('[".lfirst", "fit-lfirst"], [".lkill", "fit-lkill"], [".dleg", "fit-dleg"]', h)


@unittest.skipUnless(os.environ.get("IRONMON_BROWSER") or os.environ.get("IRONMON_AXE"),
                     "browser sweep: set IRONMON_BROWSER=1 (needs node and playwright)")
class LiveSweep(unittest.TestCase):
    """tests/live_sweep.js: the Session panel, the break bar, the recap and VOD chapters, and the overlay card, in
    headless Chromium at 1280, 412 and 390 px."""

    def test_sweep(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("needs node")
        build_log()
        self.addCleanup(clean)
        # two sessions kept already: the made-up stream's, then a short one with #3 and a long title
        store_session()
        L.start("Road to the Elite Four with a title long enough to run past any phone", 60, now=S0 + 4400)
        L.end(rows(), compute(), now=S0 + 4700)
        os.makedirs(os.path.dirname(core.TRACKER_EVENTS), exist_ok=True)
        open(core.TRACKER_EVENTS, "w", encoding="utf-8").close()
        port = box.start_server()
        import ironstats
        srv = ironstats.OverlayServer(statslink.stats(), port=0)
        ov = srv.start()
        self.addCleanup(srv.stop)
        script = os.path.join(HERE, "live_sweep.js")
        out = subprocess.run([node_bin, script, f"http://127.0.0.1:{port}/", ov, str(S0), core.TRACKER_EVENTS],
                             capture_output=True, text=True, timeout=900, encoding="utf-8", errors="replace")
        if out.returncode == 2 and "Cannot find module 'playwright'" in out.stderr:
            self.skipTest("needs playwright for node")
        self.assertEqual(out.returncode, 0, out.stderr[-3000:])
        problems = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
