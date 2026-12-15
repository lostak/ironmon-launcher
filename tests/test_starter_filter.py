"""The Attempt log's starter filter (2026-12-12): click a starter, see just the runs that started with it.

Clicking a starter in the Stats tab's Starters panel, or in the Log tab's Starter cell, shows a "Starter: Mudkip x"
chip and asks /api/log for ?starter=Mudkip. The match is the whole starter name (any case or accents), never the
search box: searching "mudkip" also finds a run a Mudkip ended. Export CSV follows it and names the file after it, and
it combines with the search, the result buttons, the Ended by chip and the sort.
"""
import csv
import io
import json
import os
import re
import unittest
import urllib.error
import urllib.parse
import urllib.request

import sandbox

box = sandbox.get()
A = box.attempts


def page():
    with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
        return f.read()


def three():
    """A Mudkip death, a Mudkip win, and a Treecko run that a Mudkip ended (made-up attempts)."""
    a = A.add_manual({"game": "emerald", "ruleset": "kaizo", "status": "Died", "starter": "Mudkip", "badges": 2,
                      "killerTrainer": "Leader Brawly", "killerMon": "Makuhita (Lv 19)", "cause": "Crit"})
    b = A.add_manual({"game": "emerald", "ruleset": "kaizo", "status": "Won", "starter": "Mudkip", "badges": 8})
    c = A.add_manual({"game": "firered", "ruleset": "standard", "status": "Died", "starter": "Treecko", "badges": 1,
                      "killerTrainer": "Rival May", "killerMon": "Mudkip (Lv 15)", "cause": "Misplay"})
    return a, b, c


class StarterFilter(unittest.TestCase):
    def setUp(self):
        box.reset_log()

    def ids(self, **f):
        return sorted(r["id"] for r in A.summary(**f)["rows"])

    def test_matches_the_starter_only(self):
        a, b, c = three()
        self.assertEqual(self.ids(starter="Mudkip"), sorted([a["id"], b["id"]]))   # not the run a Mudkip ended
        self.assertEqual(self.ids(q="mudkip"), sorted([a["id"], b["id"], c["id"]]))  # why the search box won't do
        self.assertEqual(self.ids(starter=" mudkíp "), sorted([a["id"], b["id"]]))  # any case or accents
        self.assertEqual(self.ids(starter="Mud"), [])                                # the whole name
        self.assertEqual(self.ids(starter="Treecko"), [c["id"]])
        self.assertEqual(len(self.ids(starter="  ")), 3)                             # blank = no filter

    def test_combines_with_the_other_filters(self):
        a, b, c = three()
        self.assertEqual(self.ids(starter="Mudkip", status="Died"), [a["id"]])
        self.assertEqual(self.ids(starter="Mudkip", q="brawly"), [a["id"]])
        self.assertEqual(self.ids(starter="Mudkip", ended="Crit"), [a["id"]])
        self.assertEqual(self.ids(starter="Mudkip", profile="firered-standard"), [])
        s = A.summary(starter="Mudkip")
        self.assertEqual((len(s["rows"]), s["total"], s["stats"]["wins"]), (2, 3, 1))  # KPIs follow what's shown

    def test_bad_starter_is_refused(self):
        with self.assertRaises(ValueError):
            A.summary(starter="x" * 101)
        with self.assertRaises(ValueError):
            A.export_csv(starter="x" * 101)

    def test_csv_and_its_name_follow_it(self):
        a, b, c = three()
        rows = list(csv.DictReader(io.StringIO(A.export_csv(starter="Mudkip", status="Won"))))
        self.assertEqual([r["id"] for r in rows], [b["id"]])
        self.assertEqual(A.export_name(starter="Mudkip"), "ironmon-attempts-starter-mudkip.csv")
        self.assertEqual(A.export_name(profile="emerald-kaizo", status="Died", starter="Mr. Mime", q="crit"),
                         "ironmon-attempts-emerald-kaizo-died-starter-mr-mime-crit.csv")


class StarterFilterServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def setUp(self):
        box.reset_log()

    def get(self, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def test_api_log_and_export(self):
        a, b, c = three()
        status, body, _ = self.get("/api/log?starter=Mudkip&status=Died")
        self.assertEqual(status, 200)
        d = json.loads(body)
        self.assertEqual(([r["id"] for r in d["rows"]], d["total"]), ([a["id"]], 3))
        status, body, headers = self.get("/api/export.csv?" + urllib.parse.urlencode({"starter": "Mudkip"}))
        self.assertEqual(status, 200)
        self.assertEqual(len(body.decode("utf-8-sig").strip().splitlines()), 3)   # header + the two Mudkip runs
        self.assertIn('filename="ironmon-attempts-starter-mudkip.csv"', headers["Content-Disposition"])

    def test_too_long_is_a_400(self):
        for path in ("/api/log?starter=" + "x" * 101, "/api/export.csv?starter=" + "x" * 101):
            status, body, _ = self.get(path)
            self.assertEqual(status, 400, path)
            self.assertIn("error", json.loads(body))


class StarterFilterPage(unittest.TestCase):
    """The page's wiring, like test_attempt_log's search row: state, chip, cells, Stats panel, export link."""

    def test_query_carries_the_starter(self):
        html = page()
        self.assertIn('logS={q:"",status:"",ended:"",starter:"",tag:""}', html)
        # start, Clear search, and the Stats tab's "see them in the Attempt log" (archived attempts)
        self.assertEqual(html.count('{q:"",status:"",ended:"",starter:"",tag:""}'), 3)
        self.assertIn("logS.starter", re.search(r"const logNarrowed=\(\)=>(.*)", html).group(1))
        # logQuery sends every logS key, and the export link is built from the same query
        self.assertIn("Object.entries({...logF,...logS})", html)
        self.assertIn('ex.href="/api/export.csv"+(q?"?"+q:"")', html)

    def test_chip_and_clear(self):
        html = page()
        self.assertIn('data-st-clear="starter" title="Stop filtering by starter">Starter: ${esc(logS.starter)}'
                      '<span class="x" aria-hidden="true">×</span>', html)
        self.assertIn("that started with <b>${esc(logS.starter)}</b>", html)   # the empty result says so

    def test_starter_cell_is_a_button(self):
        html = page()
        self.assertIn('<td class="as" data-l="Starter">${starterCell(r.starter)}</td>', html)
        cell = html[html.index("function starterCell(name){"):html.index("function filterStarter")]
        self.assertIn('data-starter="${esc(name)}"', cell)
        self.assertIn("aria-pressed", cell)
        self.assertIn('if(s)filterStarter(s.dataset.starter)', html)
        # styled like the text it replaces, at every width: no layout of its own, so the table and cards keep their sizes
        rule = re.search(r"#tbl \.sbtn,[^{]*\{([^}]*)\}", html).group(1)
        self.assertIn("padding:0;border:0", rule)
        self.assertIn("font:inherit", rule)
        self.assertNotRegex(rule, r"(^|;)\s*(display|width|min-width|white-space)\s*:")

    def test_stats_panel_opens_the_log(self):
        html = page()
        block = html[html.index("function renderStarters(o){"):html.index("const starterRank=")]
        self.assertIn('<button type="button" class="bar strow', block)
        self.assertIn('data-starter="${esc(x.name)}"', block)
        handler = re.search(r'\$\("sStarters"\)\.onclick=e=>\{(.*?)tab\("log"\)', html, re.S).group(1)
        self.assertIn("logF=statsF.profile?{profile:statsF.profile}:{}", handler)   # the runs the panel counted
        self.assertIn('starter:b.dataset.starter', handler)


if __name__ == "__main__":
    unittest.main()
