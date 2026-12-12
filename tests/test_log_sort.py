"""The Attempt log's Sort picker (2026-12-12): Newest first, Furthest first, Longest first, Highest level, Oldest first.

Sorting happens in the page, inside each game's group, so these check the pieces it rests on: the picker offers exactly
the orders the page knows, a remembered choice that isn't one of them falls back to Newest first, "Furthest first"
ranks like the best run (ironstats.compute.progress_key), and /api/log sends every field the orders read.
"""
import json
import os
import re
import unittest
import urllib.request

import sandbox

box = sandbox.get()
A = box.attempts


def page():
    with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
        return f.read()


def sorts_block(html):
    start = html.index("const LOG_SORTS={")
    return html[start:html.index("\n};", start)]


class SortPicker(unittest.TestCase):
    def test_picker_offers_the_known_orders(self):
        html = page()
        picker = re.search(r'<select id="logSort"[^>]*>(.*?)</select>', html).group(1)
        options = re.findall(r'<option value="(\w+)">', picker)
        self.assertEqual(options[0], "new")                         # the usual order comes first
        keys = re.findall(r"^\s*(\w+):\(a,b\)=>", sorts_block(html), re.M)
        self.assertEqual(sorted(options), sorted(keys))
        self.assertIn('aria-label="Sort attempts by"', html)

    def test_remembered_choice_is_checked(self):
        html = page()
        self.assertIn('let logSort=(k=>LOG_SORTS[k]?k:"new")(localStorage.getItem("ironmon.logSort"));', html)
        self.assertIn('logSort=LOG_SORTS[e.target.value]?e.target.value:"new";localStorage.setItem("ironmon.logSort",logSort)', html)

    def test_sorting_stays_inside_each_group(self):
        # game, mode and run (or Custom setup) first, so every group heading appears once; the picked order only
        # within a group
        self.assertIn("a.gameName.localeCompare(b.gameName)||a.rulesetName.localeCompare(b.rulesetName)"
                      "||logGroup(a).localeCompare(logGroup(b))||LOG_SORTS[logSort](a,b)", page())
        self.assertIn('const logGroup=r=>String(r.group||r.profile||"");', page())

    def test_furthest_ranks_like_the_best_run(self):
        far = re.search(r"far:\(a,b\)=>(.*?),\n\s*long:", sorts_block(page()), re.S).group(1)
        fields = re.findall(r"\(b\.(\w+)", far)
        self.assertEqual(fields, ["status", "badges", "milestones", "level", "trainers"])
        import sys
        sys.path.insert(0, os.path.join(box.root, "modules", "stats"))
        from ironstats import compute
        base = {"status": "Died", "badges": 3, "milestones": [{}], "level": 20, "trainers": 5}
        # each field outranks the ones after it, in the same order as the page
        for i, (field, more) in enumerate((("status", "Won"), ("badges", 4), ("milestones", [{}, {}]),
                                           ("level", 21), ("trainers", 6))):
            ahead = dict(base, **{field: more})
            behind = dict(base, **{f: v for f, v in (("status", "Died"), ("badges", 99), ("milestones", [{}] * 9),
                                                     ("level", 99), ("trainers", 99))[i + 1:]})
            self.assertGreater(compute.progress_key(ahead), compute.progress_key(behind), field)


class LogRowsCarrySortFields(unittest.TestCase):
    def test_api_log_rows_have_what_the_orders_read(self):
        box.reset_log()
        db = A._blank()
        r = A._new("emerald-kaizo", 1, 1765000000)
        r.update(status="Died", badges=2, level=17, playtime=3600, milestones=[{"name": "Leader Roxanne", "t": 1}])
        db["attempts"][r["id"]] = r
        A.save(db)
        port = box.start_server()
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/log", timeout=10) as resp:
            row = json.loads(resp.read())["rows"][0]
        for field in ("n", "status", "badges", "milestones", "level", "trainers", "playtime", "profile", "gameName", "rulesetName"):
            self.assertIn(field, row)
        self.assertEqual((row["badges"], row["level"], row["playtime"], len(row["milestones"])), (2, 17, 3600, 1))


if __name__ == "__main__":
    unittest.main()
