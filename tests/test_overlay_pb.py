"""The Personal bests card on the stream overlay (2026-12-15).

?show=pb turns the overlay into a card of your records (modules/stats compute.pb_card over /api/pbcard): furthest and
longest run, fastest win, fastest to each badge, attempts, day streak and attempts since your best, for the game and
mode you play (or ?game= &ruleset=) among the attempts with ?tag= (or all). A record the run going now sets is gold
with NEW and a "New PB!" banner pops in for ?cheer= seconds. The Stats tab's overlay builder previews it and gives
its own address with the tag and game picked; the OBS scene adds it hidden; stream mode writes pb.txt. The overlay's
and the builder's JS run in node on made-up data; the stats module's test_pb_card.py covers the math and the route.
"""
import http.client
import json
import os
import re
import shutil
import subprocess
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
A = box.attempts
from app import obs, stream, statslink  # noqa: E402

UI = ("Launcher", "ui", "index.html")
OVERLAY = ("modules", "stats", "ironstats", "overlay.html")
B = "http://127.0.0.1:47920/"
FURTHEST = {"id": "furthest", "label": "Furthest run", "text": "5 badges · Leader Norman · Lv 38",
            "previousText": "4 badges · Leader Flannery · Lv 34", "previousAttempt": 39}
CARD = {"game": "emerald", "gameName": "Emerald", "ruleset": "kaizo", "rulesetName": "Kaizo", "setup": None,
        "tag": "race", "attempts": 41, "wins": 0, "deaths": 40, "dayStreak": 3, "sinceBest": 0,
        "furthest": {"text": FURTHEST["text"], "n": 41, "new": True, "previous": {"text": FURTHEST["previousText"], "n": 39}},
        "longest": {"text": "1:36:33", "n": 4, "new": False, "previous": None},
        "fastestWin": None,
        "splits": [{"badge": k, "text": f"0:{10 * k}:00", "n": 41, "new": k < 3} for k in range(1, 4)],
        "run": {"id": "emerald-kaizo#41", "n": 41, "status": "Running"},
        "newPbs": [FURTHEST, {"id": "split2", "label": "Fastest to badge 2", "text": "0:20:00",
                              "previousText": "0:25:00", "previousAttempt": 7}]}


def read(*parts):
    with open(os.path.join(box.root, *parts), encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n")


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def node(js):
    out = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


class TextFile(unittest.TestCase):
    def test_pb_line(self):
        self.assertEqual(stream.pb_line({"best": {"n": 132, "badges": 5, "furthest": "Leader Norman", "level": 38}}),
                         "PB: 5 badges, Leader Norman, Lv 38 (#132)")
        self.assertEqual(stream.pb_line({"best": {"n": 3, "badges": 1}}), "PB: 1 badge (#3)")
        self.assertEqual(stream.pb_line({"best": {"n": 77, "status": "Won", "badges": 8}}), "PB: Won! (#77)")
        self.assertEqual(stream.pb_line({"best": {"n": 3, "badges": 5}, "newPbs": [FURTHEST]}),
                         "NEW PB! Furthest run: 5 badges, Leader Norman, Lv 38 (was 4 badges, Leader Flannery, Lv 34)")
        # the record that matters most, whatever order they come in; no "was" for a first
        level = {"id": "level", "label": "Highest level", "text": "Lv 40", "previousText": "Lv 38"}
        split = {"id": "split3", "label": "Fastest to badge 3", "text": "0:31:40", "previousText": None}
        self.assertEqual(stream.pb_line({"newPbs": [level, split]}), "NEW PB! Fastest to badge 3: 0:31:40")
        self.assertEqual(stream.pb_line({"newPbs": [level]}), "NEW PB! Highest level: Lv 40 (was Lv 38)")
        for nothing in (None, {}, "x", {"best": None}, {"best": {}}, {"newPbs": [{"id": "x"}], "best": None}):
            self.assertEqual(stream.pb_line(nothing), "", nothing)
        self.assertNotIn("·", stream.pb_line({"newPbs": [FURTHEST]}))

    def test_stream_mode_writes_pb_txt(self):
        self.assertIn("pb", stream.FILES)
        cur = {"run": {"n": 41, "status": "Running"}, "best": {"n": 41, "badges": 5}, "newPbs": [FURTHEST], "totals": {}}
        self.assertTrue(stream.counters(cur)["pb"].startswith("NEW PB! Furthest run"))
        self.assertEqual(stream.counters({**cur, "newPbs": []})["pb"], "PB: 5 badges (#41)")
        self.assertEqual(stream.counters(None)["pb"], "")
        with mock.patch.object(statslink, "set_overlay", lambda on: None), \
                mock.patch.object(statslink, "current", lambda: cur):
            self.addCleanup(lambda: os.path.exists(stream.STORE) and os.remove(stream.STORE))
            st = stream.set_on(True)
            try:
                with open(st["files"]["pb"], encoding="utf-8") as f:
                    self.assertEqual(f.read(), stream.pb_line(cur))
            finally:
                stream.set_on(False)


class Scene(unittest.TestCase):
    def test_pb_query_keeps_only_good_picks(self):
        self.assertEqual(obs.pb_query("tag=race&game=emerald&ruleset=kaizo"), "tag=race&game=emerald&ruleset=kaizo")
        self.assertEqual(obs.pb_query("?ruleset=custom:S1&game=emerald&tag=seed%20of%20the%20week"),
                         "tag=seed%20of%20the%20week&game=emerald&ruleset=custom:S1")
        self.assertEqual(obs.pb_query("ruleset=kaizo"), "")                           # a ruleset needs its game
        self.assertEqual(obs.pb_query("tag=" + "x" * 25), "")
        self.assertEqual(obs.pb_query("tag=a%07b"), "")                               # no control characters
        self.assertEqual(obs.pb_query("tag=a%0A%20b"), "tag=a%20b")                   # spaces squeezed
        self.assertEqual(obs.pb_query("game=Emerald&bg=transparent&show=stream&tag=r&tag=s"), "tag=r")
        self.assertEqual(obs.pb_query("game=em/../x&ruleset=a&b"), "")
        self.assertEqual(obs.pb_query("tag=%26show%3Dstream"), "tag=%26show%3Dstream")  # stays one value
        self.assertEqual(obs.pb_query(None), "")

    def test_pb_url_and_the_live_card_never_gets_it(self):
        self.assertEqual(obs.pb_url(B + "?bg=transparent&scale=1.5&next=0&cheer=20", "tag=race"),
                         B + "?bg=transparent&scale=1.5&cheer=20&show=pb&tag=race")
        self.assertEqual(obs.pb_url(B), B + "?show=pb")
        for bad in ("show=pb", "tag=race", "game=emerald"):
            self.assertEqual(obs.card_query(bad), "", bad)

    def test_the_scene_has_it_hidden(self):
        with mock.patch.object(statslink, "overlay_status", lambda: {"url": B}):
            got = obs.write_scene("bg=transparent&scale=1.25", "tag=race&game=emerald&ruleset=kaizo")
        with open(got["path"], encoding="utf-8") as f:
            d = json.load(f)
        by = {s["name"]: s for s in d["sources"]}
        pb = by["Ironmon personal bests"]["settings"]
        self.assertEqual(pb["url"], B + "?bg=transparent&scale=1.25&show=pb&tag=race&game=emerald&ruleset=kaizo")
        self.assertEqual((pb["width"], pb["height"]), (700, 550))
        item = next(i for i in by["Ironmon"]["settings"]["items"] if i["name"] == "Ironmon personal bests")
        self.assertFalse(item["visible"])
        self.assertTrue(by["Ironmon pb (text)"]["settings"]["file"].endswith("pb.txt"))
        self.assertTrue(os.path.exists(by["Ironmon pb (text)"]["settings"]["file"]))
        with mock.patch.object(statslink, "overlay_status", lambda: {"url": B}):
            got = obs.write_scene(None)
        with open(got["path"], encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual({s["name"]: s for s in d["sources"]}["Ironmon personal bests"]["settings"]["url"],
                         B + "?bg=transparent&show=pb")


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
        out = r.status, json.loads(r.read() or b"null")
        c.close()
        return out

    def test_tags_in_use_for_the_picker(self):
        A.add_manual({"game": "emerald", "ruleset": "kaizo", "status": "Died", "badges": 2, "tags": "race"})
        A.add_manual({"game": "emerald", "ruleset": "kaizo", "status": "Died", "badges": 1, "tags": ["Race", "practice"]})
        st, d = self.call("GET", "/api/tags")
        self.assertEqual(st, 200)
        self.assertEqual([(t["name"].lower(), t["count"]) for t in d["used"]], [("race", 2), ("practice", 1)])

    def test_the_scene_takes_the_pb_picks(self):
        with mock.patch.object(statslink, "overlay_status", lambda: {"url": B}):
            st, d = self.call("POST", "/api/obs/scene", {"query": "bg=transparent", "pb": "tag=race&show=stream"})
        self.assertEqual(st, 200)
        with open(d["path"], encoding="utf-8") as f:
            src = {s["name"]: s for s in json.load(f)["sources"]}
        self.assertEqual(src["Ironmon personal bests"]["settings"]["url"], B + "?bg=transparent&show=pb&tag=race")
        with mock.patch.object(statslink, "overlay_status", lambda: {"url": B}):
            st, _ = self.call("POST", "/api/obs/scene", {"query": "bg=transparent", "pb": ["not", "text"]})
        self.assertEqual(st, 200)


@unittest.skipUnless(shutil.which("node"), "needs node")
class OverlayCard(unittest.TestCase):
    """pbHtml and the banner from the overlay page, in node."""

    def run_js(self, query, calls):
        h = read(*OVERLAY)
        js = "\n".join([
            f"const q = new URLSearchParams({json.dumps(query)});",
            between(h, "const CHEER_OPT =", "\n// ?show=stream"),
            between(h, "const CHEER_S =", "\n"),
            between(h, "const esc =", "\n"),
            "let cheerPopped = null; let flashes = 0; const flash = () => flashes++;",
            between(h, "const PB_ARGS =", "\nfunction renderPb(d) {"),
            f"const D = {json.dumps(CARD)};",
            f"console.log(JSON.stringify([{calls}]));"])
        return node(js)

    def test_the_card(self):
        h, = self.run_js("", "pbHtml(D, 1000)")
        self.assertIn('<span class="title">Personal bests</span><span class="setup">Emerald Kaizo &middot; #race</span>', h)
        self.assertIn('<span class="tag run">Live</span>', h)
        self.assertIn('<div class="big">New PB!</div><div class="who"><b>Furthest run</b> <span>5 badges · Leader Norman · Lv 38</span></div>', h)
        self.assertIn('<div class="was">was 4 badges · Leader Flannery · Lv 34 (#39)</div>', h)
        self.assertIn('<span class="chip far">+ Fastest to badge 2</span>', h)
        self.assertIn('<div class="row pbrow  new"><span class="lbl">Furthest</span>', h)
        # the place is the part that gives way on a long line; the badges and the level stay whole (quality pass)
        self.assertIn('<b>5 badges</b><b class="pn">&nbsp;&middot; Leader Norman</b><span class="m">&nbsp;&middot; Lv 38</span>', h)
        self.assertIn('<span class="nw">NEW</span>', h)
        self.assertIn('<div class="row pbrow pblong"><span class="lbl">Longest</span>', h)
        self.assertIn('<span class="n mono">#4</span>', h)
        self.assertNotIn("pbwin", h)                                             # no win yet: no Fastest win row
        cells = re.findall(r'<span class="sp([^"]*)" title="#41"><small>B(\d+)</small>', h)
        self.assertEqual(cells, [(" new", "1"), (" new", "2"), ("", "3")])
        nums = re.findall(r'<div class="(\w*)"><span class="num">([^<]*)</span><small>([^<]*)</small></div>', h)
        self.assertEqual(nums, [("", "41", "Attempts"), ("d", "40", "Deaths"), ("", "3", "Day streak"),
                                ("", "0", "Since best")])

    def test_the_banner_pops_once_then_goes(self):
        got = self.run_js("", "[pbHtml(D, 1000).includes('cheer pop'), pbHtml(D, 1002).includes('class=\"cheer\"'),"
                              " pbHtml(D, 1013).includes('New PB!'), pbHtml(D, 1013).includes('nw'), flashes]")[0]
        self.assertEqual(got, [True, True, False, True, 0])                      # no flash for what was there at first

    def test_a_new_one_while_watching_flashes(self):
        got = self.run_js("", "[pbHtml({...D, newPbs: [FURTHEST_ONLY]}, 1000).includes('New PB!'),"
                              " pbHtml({...D, newPbs: [FURTHEST_ONLY]}, 1020).includes('New PB!'),"
                              " pbHtml(D, 1030).includes('cheer pop'), flashes]"
                          .replace("FURTHEST_ONLY", json.dumps(FURTHEST)))[0]
        self.assertEqual(got, [True, False, True, 1])

    def test_cheer_options(self):
        self.assertNotIn("New PB!", self.run_js("cheer=0", "pbHtml(D, 1000)")[0])
        self.assertIn("New PB!", self.run_js("cheer=show", "pbHtml(D, 9000)")[0])
        pre, = self.run_js("cheer=show", "pbHtml({...D, newPbs: []}, 1000)")
        self.assertIn('<span class="chip pre">Preview</span>', pre)
        self.assertIn("<b>Furthest run</b> <span>5 badges · Leader Norman · Lv 38</span>", pre)
        self.assertNotIn("New PB!", self.run_js("cheer=20", "pbHtml({...D, newPbs: []}, 1000)")[0])

    def test_empty_states_and_escaping(self):
        h, = self.run_js("", "pbHtml({...D, attempts: 0, tag: '<b>x'}, 1)")
        self.assertIn("No attempts tagged &ldquo;&lt;b&gt;x&rdquo; yet", h)
        self.assertIn("#&lt;b&gt;x", h)
        h, = self.run_js("", "pbHtml({...D, attempts: 0, tag: null, gameName: null}, 1)")
        self.assertIn("No attempts logged yet", h)
        h, = self.run_js("", "pbHtml({...D, furthest: null, splits: [], newPbs: [], run: null, wins: 2}, 1)")
        self.assertIn("No progress yet: get a badge!", h)
        self.assertNotIn("tag run", h)
        self.assertIn('<div class="g"><span class="num">2</span><small>Wins</small></div>', h)
        h, = self.run_js("", "pbHtml({...D, newPbs: [], longest: {text: '<i>', n: '<n>'}}, 1)")
        self.assertIn("<b>&lt;i&gt;</b>", h)
        self.assertIn("#&lt;n&gt;", h)

    def test_sixteen_badges_keep_the_latest_eight(self):
        h, = self.run_js("", "pbHtml({...D, newPbs: [], splits: Array.from({length: 16}, (_, i) => "
                             "({badge: i + 1, text: '1:00:00', n: 1, new: false}))}, 1)")
        self.assertEqual(len(re.findall(r'class="sp early"', h)), 8)
        self.assertEqual(re.findall(r'<span class="sp( early)?"[^>]*><small>B(\d+)', h)[8], ("", "9"))

    def test_the_query_it_passes_on(self):
        got, = self.run_js("show=pb&tag=%20Seed%20of%20week%20&game=emerald&ruleset=custom:S1&scale=2", "PB_ARGS")
        self.assertEqual(got, "tag=Seed%20of%20week&game=emerald&ruleset=custom%3AS1")
        self.assertEqual(self.run_js("show=pb", "PB_ARGS")[0], "")

    def test_the_page(self):
        h = read(*OVERLAY)
        self.assertIn('const SHOW_PB = ["pb", "pbs"].includes((q.get("show") || "").toLowerCase());', h)
        self.assertIn('if (q.get("layout") === "bar" && !SHOW_PB && !SHOW_SPLITS && !SHOW_LIVE) document.body.classList.add("bar");', h)
        self.assertIn('if (SHOW_PB) return renderPb(await (await fetch("/api/pbcard" + (PB_ARGS ? "?" + PB_ARGS : "")', h)
        fit = between(h, "function fitCard() {", "\n}")
        self.assertIn(".concat(PB_FIT)", fit)
        self.assertIn('const PB_FIT = [[".sp.early", "fit-early"], [".pbsp .cap", "fit-spcap"], [".pbwin", "fit-win"],', h)
        self.assertIn(".card.fit-early .sp.early,.card.fit-win .pbwin,", h)
        self.assertIn("fitCard();", between(h, "function renderPb(d) {", "\n}"))
        self.assertEqual(obs.CARD, (560, 440))


@unittest.skipUnless(shutil.which("node"), "needs node")
class Builder(unittest.TestCase):
    def run_js(self, calls):
        html = read(*UI)
        js = ('const localStorage = {getItem: () => "{}"};\n' + html[html.index("const OV_KEY="):html.index("let ovBase=")]
              + f"\nconsole.log(JSON.stringify([{calls}]));")
        return node(js)

    def test_addresses(self):
        got = self.run_js(f'ovPbUrl("{B}", {{}}), ovPbUrl("{B}?x", {{bg: false, scale: "1.5", cheer: "20", layout: "bar",'
                          f' pbTag: "Seed of the week", pbFor: "emerald|custom:S1"}}), ovPbQuery({{pbTag: "race"}}),'
                          f' ovFrameUrl("{B}", {{}}, false, false, true), ovFrameUrl("{B}", {{pbTag: "race"}}, true, false, true),'
                          f' ovFrameUrl("{B}", {{cheer: "0"}}, true, false, true), ovFrameUrl("{B}", {{}}, false, true, true)')
        self.assertEqual(got, [B + "?bg=transparent&show=pb",
                               B + "?scale=1.5&cheer=20&show=pb&tag=Seed%20of%20the%20week&game=emerald&ruleset=custom:S1",
                               "tag=race", B + "?bg=transparent&show=pb", B + "?bg=transparent&show=pb&tag=race&cheer=show",
                               B + "?bg=transparent&cheer=0&show=pb", B + "?bg=transparent&show=stream"])
        # the scene keeps the same picks
        self.assertEqual(obs.pb_query("tag=Seed%20of%20the%20week&game=emerald&ruleset=custom:S1"),
                         "tag=Seed%20of%20the%20week&game=emerald&ruleset=custom:S1")

    def test_clean_picks(self):
        got = self.run_js('ovClean({pbTag: "  race   day ", pbFor: "emerald|kaizo"}), ovClean({pbTag: "x".repeat(25), '
                          'pbFor: "Emerald|kaizo"}), ovClean({pbTag: "a\\u0007b", pbFor: "emerald|ka izo"}), ovClean({pbTag: 3})')
        self.assertEqual([(g["pbTag"], g["pbFor"]) for g in got], [("race day", "emerald|kaizo"), ("", ""), ("", ""), ("", "")])

    def test_panel(self):
        html = read(*UI)
        fn = between(html, "function overlayBuilder(base){", "\n// The preview is")
        self.assertIn('<button type="button" id="ovPbB" data-ovpb aria-pressed="${ovPb}">', fn)
        self.assertIn('${ovPbPickers(o)}', fn)
        self.assertIn('<div class="obsurl ovurl ovspb"><span class="k">Personal bests</span><code>${esc(purl)}</code>', fn)
        self.assertIn('ovFrameUrl(base,o,ovDemo,ovRec,ovPb,ovSp,ovLv)', fn)
        self.assertIn('ovPb=!ovPb;ovDemo=false;if(ovPb){ovRec=false;ovSp=false;ovLv=false}', html)       # one preview at a time
        self.assertIn('if(ovRec){ovDemo=false;ovPb=false;ovSp=false;ovLv=false}', html)
        self.assertIn('pu.querySelector("button").dataset.copyurl=purl', html)    # follows Size, Transparent, picks
        self.assertIn('pb:ovPbQuery(ovOpts)', between(html, "async function makeObs(){", "\n"))
        pick = between(html, "function ovPbPickers(o){", "\n    +sel(")
        self.assertIn('<label class="ovl" for="ov_${k}">', pick)                 # named fields
        self.assertIn('value="${esc(v)}"', pick)                                 # a tag is the player's text
        self.assertIn('api("/api/records"),api("/api/tags")', html)


class Documented(unittest.TestCase):
    def test_help_changelog_whats_new(self):
        page = read("docs", "pages", "stats-and-overlay.md")
        self.assertIn("| `show=pb` |", page)
        self.assertIn("### Personal bests card", page)
        self.assertIn("pb.txt", page)
        self.assertIn("personal-bests-card", read("docs", "index.json"))
        self.assertIn("Personal bests card", read("Launcher", "CHANGELOG.md"))
        self.assertIn("2026-12-15-pb-card", read("Launcher", "app", "whatsnew.py"))
        self.assertIn("/api/pbcard", read("modules", "stats", "INTEGRATION.md"))
        self.assertIn("show=pb", read("modules", "stats", "ironstats", "server.py"))


if __name__ == "__main__":
    unittest.main()
