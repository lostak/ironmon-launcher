"""Boss record on the Stats tab and "Up next" on the Play tab (2026-12-12).

The Stats tab's Boss record lists every big fight (gym leaders, rivals, the Elite Four, the champion) in the order you
meet them, with your wins and losses against each; a boss that ended runs opens them in the Attempt log (Died + Ended
by), so its "lost" count must be what the log finds. The Play tab's scoreboard says what the run in progress fights
next and your record against it. A death now records the killer's group (killerGroup), so a boss no run has beaten
yet still counts. All attempts here are made up.
"""
import json
import os
import re
import unittest
import urllib.parse
import urllib.request

import sandbox

box = sandbox.get()
A = box.attempts

T0 = 1765000000


def page():
    with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
        return f.read()


def block(html, start):
    i = html.index(start)
    return html[i:html.index("\n}\n", i)]


def add(db, n, status="Died", beaten=(), killer=None, profile="emerald-kaizo", **extra):
    r = A._new(profile, n, T0 + len(db["attempts"]) * 3600)
    r.update(status=status, badges=sum(1 for b in beaten if b.startswith("Leader")), level=12, killerTrainer=killer,
             ended=None if status == "Running" else r["started"] + 1800, **extra)
    r["milestones"] = [{"name": b, "group": "Rival" if b.startswith("Rival") else "Gym", "t": r["started"]} for b in beaten]
    db["attempts"][r["id"]] = r
    return r


def ev(n, typ, **kw):
    return {"profile": "emerald-kaizo", "attempt": n, "t": T0 + n * 100, "type": typ, **kw}


class KillerGroup(unittest.TestCase):
    def setUp(self):
        box.reset_log()

    def test_a_death_to_a_big_fight_records_its_group(self):
        db = A._blank()
        A.apply_event(db, ev(1, "game_over", result="lost", battle={"trainer": "PKMN TRAINER Wally", "group": "Rival"}))
        A.apply_event(db, ev(2, "game_over", result="lost", battle={"trainer": "YOUNGSTER Calvin", "group": "Other"}))
        A.apply_event(db, ev(3, "game_over", result="lost", battle={"wild": True}))
        recs = db["attempts"]
        self.assertEqual(recs["emerald-kaizo#1"].get("killerGroup"), "Rival")
        self.assertEqual(recs["emerald-kaizo#1"]["killerTrainer"], "Pkmn Trainer Wally")
        self.assertNotIn("killerGroup", recs["emerald-kaizo#2"])
        self.assertNotIn("killerGroup", recs["emerald-kaizo#3"])

    def test_a_later_death_replaces_it(self):
        # Continue on the game-over screen, then a death to someone else: the group goes with the new killer
        db = A._blank()
        A.apply_event(db, ev(1, "game_over", result="lost", battle={"trainer": "LEADER Brawly", "group": "Gym"}))
        A.apply_event(db, ev(1, "continued", playtime=100))
        A.apply_event(db, ev(1, "game_over", result="lost", battle={"trainer": "HIKER Mike", "group": "Other"}))
        self.assertNotIn("killerGroup", db["attempts"]["emerald-kaizo#1"])


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def setUp(self):
        box.reset_log()

    def get(self, path, **q):
        q = {k: v for k, v in q.items() if v}
        url = f"http://127.0.0.1:{self.port}{path}" + ("?" + urllib.parse.urlencode(q) if q else "")
        with urllib.request.urlopen(url, timeout=10) as resp:
            return json.loads(resp.read())

    def sample(self):
        db = A._blank()
        add(db, 1, killer="Leader Roxanne")
        add(db, 2, beaten=["Rival May", "Leader Roxanne"], killer="LEADER BRAWLY")
        add(db, 3, beaten=["Rival May", "Leader Roxanne"], killer="Leader Brawly")
        add(db, 4, beaten=["Rival May", "Leader Roxanne"], killer="Pkmn Trainer Wally", killerGroup="Rival")
        add(db, 5, "Running", beaten=["Rival May", "Leader Roxanne"])
        add(db, 1, "Died", beaten=["Leader Falkner"], profile="crystal-kaizo")
        A.save(db)

    def test_stats_and_the_log_agree_on_each_loss(self):
        self.sample()
        for profile in ("emerald-kaizo", None):
            stats = self.get("/api/stats", profile=profile)
            per = {p["profile"]: p for p in stats["byProfile"]}
            bosses = per["emerald-kaizo"]["bosses"]
            self.assertEqual([(b["name"], b["won"], b["lost"]) for b in bosses],
                             [("Rival May", 4, 0), ("Leader Roxanne", 4, 1), ("Leader Brawly", 0, 2),
                              ("Pkmn Trainer Wally", 0, 1)])
            for b in bosses:
                rows = self.get("/api/log", profile="emerald-kaizo", status="Died", ended=b["name"])["rows"]
                self.assertEqual(len(rows), b["lost"], b["name"])
        self.assertEqual(self.get("/api/stats")["overall"]["bosses"], [])     # two games: one at a time

    def test_now_says_what_the_live_run_fights_next(self):
        self.sample()
        n = self.get("/api/now")["nextBoss"]
        self.assertEqual((n["label"], n["name"], n["won"], n["lost"]), ("Badge 2", "Leader Brawly", 0, 2))


class Page(unittest.TestCase):
    def test_panel_is_on_the_stats_tab(self):
        html = page()
        stats = html[html.index('<section id="stats"'):html.index("</section>", html.index('<section id="stats"'))]
        self.assertIn('<div class="bars" id="sBosses"></div>', stats)
        self.assertIn("renderBosses(d);", block(html, "function renderStats(d){"))

    def test_reads_the_fields_the_api_sends_and_escapes_names(self):
        html = page()
        row = block(html, "function bossRow(b){")
        for field in ("b.name", "b.group", "b.won", "b.lost", "b.fights", "b.runs", "b.winRate", "b.toughest"):
            self.assertIn(field, row)
        self.assertIn("esc(b.name)", row)
        self.assertIn('data-boss="${esc(b.name)}"', row)
        self.assertIn("p.bosses", block(html, "function renderBosses(d){"))   # the most played game, like the funnel

    def test_a_click_opens_the_deaths_it_counted(self):
        html = page()
        i = html.index('$("sBosses").onclick')
        click = html[i:html.index("\n", html.index("tab(\"log\")", i))]
        self.assertIn('status:"Died"', click)
        self.assertIn("ended:b.dataset.boss", click)
        self.assertIn("profile:bossProfile", click)

    def test_win_rate_is_coloured_like_an_hp_bar(self):
        html = page()
        self.assertIn('function hpClass(r){return r>=.5?"hpg":r>=.25?"hpy":"hpr"}', html)
        for c in ("hpg", "hpy", "hpr"):
            self.assertIn(f".bar.boss .fill.{c}{{background:var(--{c})}}", html)

    def test_no_new_media_query(self):
        # the narrow-window layout is checked query by query (test_narrow_log_stats); the panel uses CSS columns
        html = page()
        css = html[html.index(".bosscols"):html.index("/* Play tab, the run in progress")]
        self.assertNotIn("@media", css)
        self.assertIn("columns:2 340px", css)

    def test_up_next_only_for_the_run_picked_here(self):
        html = page()
        fn = block(html, "function renderNextBoss(){")
        self.assertIn('NOW.run.status==="Running"', fn)
        self.assertIn("NOW.profile===scoreKey", fn)
        self.assertIn("esc(n.name)", fn)
        self.assertIn('id="nextBoss"', block(html, "async function renderScore(game,r,profile){"))
        self.assertIn("renderNextBoss();", block(html, "async function pollNow(){"))


if __name__ == "__main__":
    unittest.main()
