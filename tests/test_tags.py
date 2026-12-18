"""Tags on attempts (2026-12-15): your own labels ("race", "seed of the week", "practice") to find runs again.

A tag is added in the Edit attempt dialog (Tags, commas between), on the Play tab while a run is going and on the Run
over card (a click on one you use, or a new one). The Log tab shows a chip per tag with its count over the log and each
attempt's tags in its Notes cell; a click on either shows just the attempts with that tag (/api/log?tag=), and the
search box, the CSV export and the run recap carry them too. Made-up attempts only.
"""
import csv
import http.client
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import urllib.parse

import sandbox

box = sandbox.get()
A = box.attempts


def page():
    with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
        return f.read()


def three():
    """An Emerald Kaizo race death, an Emerald Kaizo win tagged race and seed of the week, a FireRed practice run."""
    a = A.add_manual({"game": "emerald", "ruleset": "kaizo", "status": "Died", "starter": "Mudkip", "badges": 2,
                      "killerTrainer": "Leader Brawly", "tags": "race"})
    b = A.add_manual({"game": "emerald", "ruleset": "kaizo", "status": "Won", "starter": "Torchic", "badges": 8,
                      "tags": ["Race", "seed of the week"]})
    c = A.add_manual({"game": "firered", "ruleset": "standard", "status": "Died", "starter": "Treecko", "badges": 1,
                      "tags": "#practice"})
    return a, b, c


class CleanTags(unittest.TestCase):
    def test_tidied_and_kept_once(self):
        self.assertEqual(A.clean_tags(" race ,  seed   of the week,,#practice "),
                         ["race", "seed of the week", "practice"])
        self.assertEqual(A.clean_tags(["Race", "race", "RACE "]), ["Race"])   # one tag, the first spelling
        self.assertEqual(A.clean_tags(["Pokémon", "pokemon"]), ["Pokémon"])    # accents too
        self.assertEqual(A.clean_tags(["a,b"]), ["a b"])                       # a comma can't hide inside one
        self.assertEqual(A.clean_tags(""), [])
        self.assertEqual(A.clean_tags(None), [])
        self.assertEqual(A.clean_tags([3]), ["3"])

    def test_refused_with_a_reason(self):
        with self.assertRaisesRegex(ValueError, "too long"):
            A.clean_tags("x" * (A.TAG_MAX + 1))
        with self.assertRaisesRegex(ValueError, "at most 8"):
            A.clean_tags([f"t{i}" for i in range(A.TAGS_MAX + 1)])
        for bad in ({"a": 1}, [None], [True], 5):
            with self.assertRaises(ValueError, msg=bad):
                A.clean_tags(bad)

    def test_a_hand_edited_log_is_tolerated(self):
        self.assertEqual(A.tag_list(["race", 4, None, " ", "ok"]), ["race", "ok"])
        self.assertEqual(A.tag_list("race"), [])


class Store(unittest.TestCase):
    def setUp(self):
        box.reset_log()

    def test_edit_sets_and_clears(self):
        a, b, c = three()
        self.assertEqual(a["tags"], ["race"])
        self.assertEqual(c["tags"], ["practice"])
        r = A.update(a["id"], {"tags": "race, bad seed"})
        self.assertEqual(r["tags"], ["race", "bad seed"])
        self.assertEqual(A.load()["attempts"][a["id"]]["tags"], ["race", "bad seed"])   # on the record, not an edit
        self.assertNotIn("tags", A.load()["attempts"][a["id"]].get("edits", {}))
        r = A.update(a["id"], {"tags": ""})
        self.assertEqual(r["tags"], [])
        self.assertNotIn("tags", A.load()["attempts"][a["id"]])
        r = A.update(a["id"], {"notes": "x"})        # an edit without tags leaves them alone
        self.assertEqual(A.update(b["id"], {"notes": "gg"})["tags"], ["Race", "seed of the week"])

    def test_bad_tags_change_nothing(self):
        a, _, _ = three()
        with self.assertRaises(ValueError):
            A.update(a["id"], {"notes": "changed", "tags": ["x"] * 3 + [f"t{i}" for i in range(9)]})
        rec = A.load()["attempts"][a["id"]]
        self.assertEqual((rec["notes"], rec["tags"]), ("", ["race"]))

    def test_retag_adds_and_removes(self):
        a, _, _ = three()
        self.assertEqual(A.retag(a["id"], add="  on   stream ")["tags"], ["race", "on stream"])
        self.assertEqual(A.retag(a["id"], add="RACE")["tags"], ["race", "on stream"])      # already there
        self.assertEqual(A.retag(a["id"], remove="#Race")["tags"], ["on stream"])
        self.assertEqual(A.retag(a["id"], remove="on stream")["tags"], [])
        self.assertNotIn("tags", A.load()["attempts"][a["id"]])
        with self.assertRaisesRegex(ValueError, "Type a tag"):
            A.retag(a["id"], add=" # ")
        self.assertIsNone(A.retag("nope#1", add="x"))
        for i in range(A.TAGS_MAX):
            A.retag(a["id"], add=f"t{i}")
        with self.assertRaisesRegex(ValueError, "at most"):
            A.retag(a["id"], add="one more")

    def test_tags_info_offers_your_tags_first(self):
        a, b, c = three()
        d = A.tags_info(a["id"])
        self.assertEqual(d["tags"], ["race"])
        self.assertEqual(d["offer"][:2], ["practice", "seed of the week"])   # yours (not race: it has it), then
        self.assertIn("on stream", d["offer"])                                # the starter suggestions
        self.assertNotIn("practice", d["offer"][2:])                          # each once
        self.assertLessEqual(len(d["offer"]), 10)
        self.assertEqual(A.tags_info(None)["tags"], [])
        self.assertEqual((d["max"], d["perRun"]), (A.TAG_MAX, A.TAGS_MAX))


class Filter(unittest.TestCase):
    def setUp(self):
        box.reset_log()

    def ids(self, **f):
        return sorted(r["id"] for r in A.summary(**f)["rows"])

    def test_the_whole_tag_any_case(self):
        a, b, c = three()
        self.assertEqual(self.ids(tag="race"), sorted([a["id"], b["id"]]))
        self.assertEqual(self.ids(tag=" #RACE "), sorted([a["id"], b["id"]]))
        self.assertEqual(self.ids(tag="rac"), [])                       # the whole tag, not part of it
        self.assertEqual(self.ids(tag="seed of the week"), [b["id"]])
        self.assertEqual(len(self.ids(tag=" ")), 3)
        self.assertEqual(self.ids(tag="race", status="Won"), [b["id"]])
        self.assertEqual(self.ids(tag="race", profile="firered-standard"), [])
        with self.assertRaises(ValueError):
            A.summary(tag="x" * 101)

    def test_search_box_finds_tags(self):
        a, b, c = three()
        self.assertEqual(self.ids(q='"seed of the week"'), [b["id"]])
        self.assertEqual(self.ids(q="practice"), [c["id"]])

    def test_chips_count_the_picked_game(self):
        a, b, c = three()
        d = A.summary()
        self.assertEqual(d["tags"], [{"name": "Race", "count": 2}, {"name": "practice", "count": 1},
                                     {"name": "seed of the week", "count": 1}])   # the latest spelling shows
        self.assertEqual([t["name"] for t in A.summary(profile="firered-standard")["tags"]], ["practice"])
        self.assertEqual(A.summary(profile="firered-standard")["allTags"], d["allTags"])   # suggestions: every tag
        self.assertEqual(A.summary(tag="practice")["tags"], d["tags"])   # the chips don't shrink when one is picked
        self.assertIn("on stream", d["tagSuggestions"])

    def test_csv_recap_and_file_name(self):
        a, b, c = three()
        text = A.export_csv(tag="race")
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(sorted(r["tags"] for r in rows), ["Race; seed of the week", "race"])
        self.assertEqual(A.CSV_COLUMNS[-1], "tags")   # new columns go at the end
        self.assertEqual(A.export_name(tag="Seed of the Week"), "ironmon-attempts-tag-seed-of-the-week.csv")
        self.assertIn("Tags: Race, seed of the week", A.recap(b["id"]))
        self.assertNotIn("Tags:", A.recap(a["id"]).replace("Tags: race", ""))


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def setUp(self):
        box.reset_log()

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Origin": f"http://127.0.0.1:{self.port}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h.update({"Content-Type": "application/json", "Content-Length": str(len(data))})
        c.request(method, path, data, h)
        r = c.getresponse()
        out = r.status, r.getheader("Content-Disposition"), r.read()
        c.close()
        return out

    def test_log_export_and_edit(self):
        a, b, c = three()
        st, _, body = self.call("GET", "/api/log?tag=race&status=Died")
        d = json.loads(body)
        self.assertEqual((st, [r["id"] for r in d["rows"]], d["total"]), (200, [a["id"]], 3))
        self.assertEqual(d["rows"][0]["tags"], ["race"])
        st, disp, body = self.call("GET", "/api/export.csv?" + urllib.parse.urlencode({"tag": "practice"}))
        self.assertEqual(st, 200)
        self.assertIn('filename="ironmon-attempts-tag-practice.csv"', disp)
        self.assertEqual(len(body.decode("utf-8-sig").strip().splitlines()), 2)
        st, _, body = self.call("POST", "/api/attempt/" + urllib.parse.quote(a["id"]), {"tags": "x" * 40})
        self.assertEqual(st, 400)
        self.assertIn("too long", json.loads(body)["error"])
        st, _, body = self.call("POST", "/api/attempt/" + urllib.parse.quote(a["id"]), {"tags": "race, bad seed"})
        self.assertEqual((st, json.loads(body)["tags"]), (200, ["race", "bad seed"]))

    def test_quick_tag_and_offer(self):
        a, _, _ = three()
        st, _, body = self.call("POST", "/api/tag", {"add": "race"})        # nothing running
        self.assertEqual(st, 400)
        self.assertIn("no run going", json.loads(body)["error"])
        st, _, body = self.call("POST", "/api/tag", {"id": a["id"], "add": "on stream"})
        self.assertEqual((st, json.loads(body)["tags"]), (200, ["race", "on stream"]))
        st, _, body = self.call("POST", "/api/tag", {"id": a["id"], "remove": "race"})
        self.assertEqual(json.loads(body)["tags"], ["on stream"])
        st, _, body = self.call("POST", "/api/tag", {"id": "nope#1", "add": "x"})
        self.assertEqual(st, 400)
        st, _, body = self.call("GET", "/api/tags?id=" + urllib.parse.quote(a["id"]))
        d = json.loads(body)
        self.assertEqual((st, d["tags"]), (200, ["on stream"]))
        self.assertIn("seed of the week", d["offer"])

    def test_the_running_attempt_is_tagged(self):
        db = A.load()
        A.apply_event(db, {"profile": "emerald-kaizo", "attempt": 9, "t": 1796400000, "type": "status",
                           "playtime": 60, "location": "Route 101"})
        A.save(db)
        st, _, body = self.call("POST", "/api/tag", {"add": "seed of the week"})
        self.assertEqual((st, json.loads(body)["attempt"]), (200, "emerald-kaizo#9"))
        from ironstats import compute   # the Play tab knows the running attempt's tags (/api/now's run)
        self.assertEqual(compute.brief(A.view(A.load()["attempts"]["emerald-kaizo#9"]))["tags"], ["seed of the week"])


class Page(unittest.TestCase):
    def test_query_and_empty_result(self):
        html = page()
        self.assertIn("logS.tag", re.search(r"const logNarrowed=\(\)=>(.*)", html).group(1))
        self.assertIn('${logS.tag?` tagged <b>${esc(logS.tag)}</b>`:""}', html)
        self.assertEqual(html.count('starter:"",tag:""}'), 5)   # every place that resets the search row

    def test_chips_cells_and_dialog(self):
        html = page()
        self.assertIn('<div class="filters tagrow" id="logTags" role="group" aria-label="Tags" hidden></div>', html)
        fn = html[html.index("function renderLogTags(d){"):html.index("function filterTag(")]
        self.assertIn('data-tag="${esc(t.name)}" aria-pressed="${on}"', fn)
        self.assertIn("${tagCell(r.tags)}", html)
        self.assertIn("if(t)filterTag(t.dataset.tag)", html)
        self.assertIn('<label class="full">Tags<input id="fTags"', html)
        self.assertIn('tags:$("fTags").value', html)
        self.assertIn('$("fTags").value=(v.tags||[]).join(", ")', html)

    def test_pickers_on_play_tab_and_run_card(self):
        html = page()
        self.assertIn('tb.id="tagBox";tb.className="tagpick"', html)
        self.assertIn('<div class="tagpick" id="cardTags" role="group" aria-label="Tags for this attempt"', html)
        picker = html[html.index("async function tagPicker(el){"):html.index("async function retag(")]
        self.assertIn('"/api/tags?id="', picker)
        self.assertIn('aria-label="New tag"', picker)
        self.assertIn('api("/api/tag",{id:el.dataset.id,...body})', html)

    def test_page_scripts_parse(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("needs node")
        for i, js in enumerate(re.findall(r"<script>(.*?)</script>", page(), re.S)):
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as t:
                t.write(js)
            self.addCleanup(os.remove, t.name)
            r = subprocess.run([node, "--check", t.name], capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, f"script {i + 1}: {r.stderr[-600:]}")


if __name__ == "__main__":
    unittest.main()
