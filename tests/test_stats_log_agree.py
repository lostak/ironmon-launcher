"""The Stats tab and the Attempt log count the same attempts (2026-12-12).

A starter in the Stats tab's Starters panel opens the log on just its runs, so "Mudkip · 3 runs" must find 3 runs
there. These check that each count on the Stats tab is what the log finds with the same filter:
  * archived attempts ("Reset attempts", an archived run) are left out of both, and the Stats tab says how many
    it leaves out, with a link to them in the log;
  * a starter, a cause, a trainer or a Pokemon spelled in another case or with accents counts as one, like the log's
    starter and Ended by filters;
  * a Custom setup's chip on the Stats tab ("emerald-custom:<setup>") opens the same attempts in the log, where the
    setups have a chip and a group heading each.
All attempts here are made up.
"""
import json
import os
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


def add(db, profile, n, status="Died", starter=None, archived=None, setup=None, **extra):
    r = A._new(profile, n, T0 + len(db["attempts"]) * 3600)
    r.update(status=status, starter=starter, badges=extra.pop("badges", 1), level=extra.pop("level", 12),
             ended=r["started"] + 1800, **extra)
    if archived:
        r["archived"] = archived
    if setup:
        r["setup"] = {"id": setup, "label": "Setup " + setup.upper()}
    db["attempts"][r["id"]] = r
    return r


class Agree(unittest.TestCase):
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

    def assert_starters_agree(self, profile=None):
        stats = self.get("/api/stats", profile=profile)
        for s in stats["overall"]["starters"]:
            rows = self.get("/api/log", profile=profile, starter=s["name"])["rows"]
            self.assertEqual(len(rows), s["count"], f"{s['name']} in {profile or 'every game'}")
        return stats

    def test_archived_attempts_are_left_out_of_both_and_counted(self):
        db = A._blank()
        add(db, "emerald-kaizo", 1, starter="Mudkip")
        add(db, "emerald-kaizo", 2, starter="Mudkip", archived=T0)              # "Reset attempts"
        add(db, "emerald-kaizo", 3, starter="Mudkip", archived=T0)
        add(db, "emerald-kaizo", 4, starter="Mudkip")
        add(db, "firered-standard", 1, starter="Mudkip", archived=T0)           # an archived run
        add(db, "firered-standard", 2, "Won", starter="Squirtle")
        A.save(db)
        stats = self.assert_starters_agree()
        o = stats["overall"]
        self.assertEqual((o["attempts"], {s["name"]: s["count"] for s in o["starters"]}), (3, {"Mudkip": 2, "Squirtle": 1}))
        self.assertEqual(len(self.get("/api/log")["rows"]), o["attempts"])
        self.assertEqual(stats["archivedCount"], 3)
        self.assertEqual(self.get("/api/stats", profile="emerald-kaizo")["archivedCount"], 2)   # of what it shows
        self.assertEqual(self.get("/api/stats", profile="firered-standard")["archivedCount"], 1)
        self.assert_starters_agree("emerald-kaizo")
        # the link opens them: the log's Archived chip with the same run
        self.assertEqual(len(self.get("/api/log", archived="1", profile="emerald-kaizo")["rows"]), 2)
        self.assertEqual(self.get("/api/log")["archivedCount"], 3)

    def test_no_archived_attempts_no_note(self):
        db = A._blank()
        add(db, "emerald-kaizo", 1, starter="Mudkip")
        A.save(db)
        self.assertEqual(self.get("/api/stats")["archivedCount"], 0)

    def test_a_name_in_any_case_or_accents_is_one(self):
        db = A._blank()
        for n, (starter, cause, trainer) in enumerate((("Mudkip", "Crit", "Leader Brawly"),
                                                       ("mudkip ", "crit", "LEADER BRAWLY"),
                                                       ("Flabébé", "Crit", "Leader Brawly"),
                                                       ("flabebe", "Misplay", None),
                                                       ("Mudkip", "Misplay", None)), start=1):
            add(db, "emerald-kaizo", n, starter=starter, cause=cause, killerTrainer=trainer)
        A.save(db)
        stats = self.assert_starters_agree()
        self.assertEqual({s["name"]: s["count"] for s in stats["overall"]["starters"]}, {"Mudkip": 3, "flabebe": 2})
        # the Log tab's bars: a click shows that many attempts
        log = self.get("/api/log")["stats"]
        self.assertEqual(dict(log["starters"]), {"Mudkip": 3, "flabebe": 2})
        for name, count in log["causes"] + log["trainers"]:
            self.assertEqual(len(self.get("/api/log", ended=name)["rows"]), count, name)
        self.assertEqual(dict(log["causes"]), {"Crit": 3, "Misplay": 2})
        self.assertEqual(dict(log["trainers"]), {"Leader Brawly": 3})

    def test_custom_setups_open_the_same_attempts(self):
        db = A._blank()
        add(db, "emerald-custom", 1, starter="Mudkip", setup="abc")
        add(db, "emerald-custom", 2, starter="Mudkip", setup="abc")
        add(db, "emerald-custom", 3, starter="Mudkip", setup="xyz")
        add(db, "emerald-kaizo", 1, starter="Mudkip")
        A.save(db)
        options = {o["profile"]: o["count"] for o in self.get("/api/stats")["options"]}
        self.assertEqual(options, {"emerald-custom:abc": 2, "emerald-custom:xyz": 1, "emerald-kaizo": 1})
        for profile, count in options.items():
            self.assertEqual(len(self.get("/api/log", profile=profile)["rows"]), count, profile)
            self.assert_starters_agree(profile)
        log = self.get("/api/log")
        combos = {c["profile"]: (c["count"], c["rulesetName"]) for c in log["combos"]}
        self.assertEqual(combos["emerald-custom:abc"], (2, "Custom · Setup ABC"))
        self.assertEqual(combos["emerald-custom:xyz"], (1, "Custom · Setup XYZ"))
        self.assertEqual({r["group"] for r in log["rows"]}, set(options))
        self.assertEqual(len(self.get("/api/log", profile="emerald-custom")["rows"]), 3)  # the whole profile still works
        self.assertIn("emerald-custom-abc", A.export_name(profile="emerald-custom:abc"))


class Page(unittest.TestCase):
    def test_stats_tab_says_what_it_leaves_out(self):
        html = page()
        stats = html[html.index('<section id="stats"'):html.index("</section>", html.index('<section id="stats"'))]
        self.assertIn('<p class="note" id="sArchived" hidden></p>', stats)
        block = html[html.index("function renderStats(d){"):html.index("function renderStarters(o){")]
        self.assertIn("d.archivedCount", block)
        self.assertIn('id="sShowArchived"', block)
        click = html[html.index('$("sArchived").onclick='):]
        self.assertIn('logF=statsF.profile?{archived:"1",profile:statsF.profile}:{archived:"1"}', click[:400])

    def test_page_matches_names_like_the_server(self):
        html = page()
        self.assertIn('normalize("NFKD").replace(/\\p{M}/gu,"").toLowerCase().trim()', html)
        self.assertIn("const on=sameName(logS.ended,k);", html)
        self.assertIn("const groupHead=(r,i)=>i===0||logGroup(rows[i-1])!==logGroup(r)?", html)


if __name__ == "__main__":
    unittest.main()
