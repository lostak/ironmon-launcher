"""Stats tab: the Starters and Deaths by level panels (2026-12-12).

The stats module already worked out per-starter numbers and deaths by level, but the page never showed them. Starters
lists each starter, the most picked first: its runs, wins and average badges (finished runs), with its furthest run on
the right and a star on the starter of your furthest run of all. These check the page reads what /api/stats sends,
ranks the star like the best run (ironstats.compute.progress_key) and keeps a narrow panel readable.
"""
import json
import os
import re
import sys
import unittest
import urllib.request

import sandbox

box = sandbox.get()
A = box.attempts


def page():
    with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
        return f.read()


def render_block(html):
    start = html.index("function renderStarters(o){")
    return html[start:html.index("\n}\n", start)]


class StartersPanel(unittest.TestCase):
    def test_panels_are_on_the_stats_tab(self):
        html = page()
        stats = html[html.index('<section id="stats"'):html.index("</section>", html.index('<section id="stats"'))]
        self.assertIn('<div id="sStarters"></div>', stats)
        self.assertIn('<div id="sLevels"></div>', stats)
        self.assertIn("renderStarters(o);", html[html.index("function renderStats(d){"):])

    def test_reads_the_fields_the_api_sends(self):
        block = render_block(page())
        for field in ("x.name", "x.count", "x.wins", "x.avgBadges", "x.best", "o.deathsByLevel", "o.avgDeathLevel"):
            self.assertIn(field, block)
        self.assertIn("esc(x.name)", block)                    # a starter name typed in by hand is escaped
        self.assertIn("esc(bestText(b))", block)

    def test_star_ranks_like_the_best_run(self):
        html = page()
        rank = re.search(r"const starterRank=b=>b\?\[(.*?)\]\.reduce", html).group(1)
        self.assertEqual(re.findall(r"b\.(\w+)", rank), ["status", "badges", "milestones", "level", "trainers"])
        sys.path.insert(0, os.path.join(box.root, "modules", "stats"))
        from ironstats import compute
        import inspect
        src = inspect.getsource(compute.progress_key)
        self.assertEqual(re.findall(r'r\.get\("(\w+)"\)', src), ["status", "badges", "milestones", "level", "trainers"])

    def test_narrow_panel_puts_the_counts_under_the_name(self):
        html = page()
        self.assertIn("#sStarters{container-type:inline-size}", html)
        self.assertIn('@container (max-width:520px){.strow{grid-template-columns:minmax(0,1fr) fit-content(55%);'
                      'grid-template-areas:"sn v" "sc sc"', html)
        self.assertIn('grid-template-areas:"sn sc v"', html)


class StartersFromTheServer(unittest.TestCase):
    def test_api_stats_sends_starters_and_deaths_by_level(self):
        box.reset_log()
        db = A._blank()
        for n, (starter, status, badges, level) in enumerate((("Mudkip", "Died", 1, 14), ("Mudkip", "Died", 3, 27),
                                                              ("Torchic", "Reset", 0, 6)), start=1):
            r = A._new("emerald-kaizo", n, 1765000000 + n * 3600)
            r.update(status=status, starter=starter, badges=badges, level=level, ended=r["started"] + 1800)
            db["attempts"][r["id"]] = r
        A.save(db)
        port = box.start_server()
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/stats", timeout=10) as resp:
            o = json.loads(resp.read())["overall"]
        self.assertEqual([s["name"] for s in o["starters"]], ["Mudkip", "Torchic"])
        mudkip = o["starters"][0]
        self.assertEqual((mudkip["count"], mudkip["wins"], mudkip["avgBadges"]), (2, 0, 2.0))
        self.assertEqual((mudkip["best"]["badges"], mudkip["best"]["level"], mudkip["best"]["n"]), (3, 27, 2))
        for field in ("gameName", "rulesetName", "status", "furthest", "milestones", "trainers"):
            self.assertIn(field, mudkip["best"])               # what bestText, the title and the star read
        self.assertIsNone(o["starters"][1]["avgBadges"])       # a reset isn't a finished run
        self.assertEqual(o["deathsByLevel"], [{"range": "10-19", "count": 1}, {"range": "20-29", "count": 1}])
        self.assertEqual(o["avgDeathLevel"], 20.5)


if __name__ == "__main__":
    unittest.main()
