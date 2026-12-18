"""Splits (2026-12-18): every gym against your PB, LiveSplit style.

From tracker events to the attempt log's badge times, then /api/stats ("splits", the Stats tab's panel) and /api/now
("splits", the Play tab's table while a run is going); the page's renderSplitsPanel and splitsLiveHtml and the
overlay's splitsHtml run in node on what the server sends; the overlay builder's Splits address; the OBS scene's
Splits card. With IRONMON_BROWSER=1, tests/splits_sweep.js drives it all in headless Chromium at 1280, 412 and 390 px.
Every number is worked out by hand from the made-up times below.
"""
import json
import os
import shutil
import subprocess
import time
import unittest
import urllib.request

import sandbox

box = sandbox.get()
A, core = box.attempts, box.core
T0 = 1765000000

# badge times (in-game seconds) per attempt; badges earned = len, then the run ends (or, for #5, keeps going)
RUNS = {1: [600, 1500, 2700], 2: [500, 1600], 3: [700, 1400, 2300, 3600], 4: [], 5: [450, 1300]}
LIVE_PT = 1900


def ev(n, t, typ="status", **kw):
    return {"profile": "emerald-kaizo", "attempt": n, "t": T0 + n * 10000 + t, "type": typ, **kw}


def events():
    out = []
    for n, times in RUNS.items():
        out.append(ev(n, 0, badges=0, playtime=20, lead={"species": "Mudkip", "level": 5}, location="Route 101"))
        for b, pt in enumerate(times, 1):
            out.append(ev(n, b * 100, badges=b, playtime=pt))
        if n == 5:
            out.append(ev(n, 900, badges=len(times), playtime=LIVE_PT))
        else:
            out.append(ev(n, 1000, "game_over", result="lost", badges=len(times), playtime=times[-1] + 300 if times else 400,
                          location="Route 110", battle={"trainer": "LEADER NORMAN", "group": "Gym"}))
    return out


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
    # the script goes in on stdin: on Windows a command line stops at 32,767 characters, and a script with the stats
    # in it passed that (Dec 18 desktop CI: "[WinError 206] The filename or extension is too long")
    out = subprocess.run([shutil.which("node"), "-"], input=js, capture_output=True, text=True, timeout=60,
                         encoding="utf-8", errors="replace")
    if out.returncode:
        raise AssertionError(out.stderr[-2000:])
    return json.loads(out.stdout.strip().splitlines()[-1])


def stats_on_path():
    """The sandbox's modules/stats on sys.path (statslink puts it there), for ironstats itself."""
    from app import statslink
    statslink.stats()


def build_log():
    box.reset_log()
    db = A._blank()
    for e in events():
        A.apply_event(db, e)
    A.save(db)
    st = core.state()
    st["last"] = {"game": "emerald", "ruleset": "kaizo"}
    core.save_state(st)


class FromTheTracker(unittest.TestCase):
    """Tracker events -> the attempt log -> /api/stats and /api/now, as the page gets them."""

    @classmethod
    def setUpClass(cls):
        build_log()
        cls.port = box.start_server()

    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as r:
            return json.loads(r.read())

    def test_the_log_keeps_each_badge_time(self):
        db = A.load()
        self.assertEqual({k: v["pt"] for k, v in db["attempts"]["emerald-kaizo#3"]["splits"].items()},
                         {"1": 700, "2": 1400, "3": 2300, "4": 3600})

    def test_stats_tab_splits(self):
        s = self.get("/api/stats")["splits"]
        self.assertEqual(len(s), 1)
        s = s[0]
        b = {x["badge"]: x for x in s["badges"]}
        # the run going now (#5) counts on the Stats tab: its 450 is the best badge 1
        self.assertEqual([(b[k]["best"]["seg"], b[k]["best"]["n"]) for k in (1, 2, 3, 4)],
                         [(450, 5), (700, 3), (900, 3), (1300, 3)])
        self.assertEqual([b[k]["median"] for k in (1, 2, 3, 4)], [550, 875, 1050, 1300])
        self.assertEqual(s["sumOfBest"], {"badge": 4, "time": 3350})
        self.assertEqual(s["possible"], {"badge": 4, "fastest": 3600, "sob": 3350, "save": 250, "n": 3})
        self.assertEqual((s["pbRun"]["n"], s["pbRun"]["time"]), (3, 3600))
        self.assertEqual(s["biggestGap"]["badge"], 1)                      # PB run's 700 against #5's 450
        self.assertEqual([(b[k]["reached"], b[k]["arrived"]) for k in (1, 2, 3, 4, 5)],
                         [(3, 4), (3, 3), (2, 3), (1, 2), (0, 1)])         # #4 died with no badge
        self.assertEqual((s["attempts"], s["timed"], s["shown"]), (5, 4, 5))
        one = self.get("/api/stats?profile=emerald-kaizo")["splits"]
        self.assertEqual(one[0]["sumOfBest"], s["sumOfBest"])

    def test_play_tab_splits(self):
        s = self.get("/api/now")["splits"]
        r = s["run"]
        self.assertEqual((r["n"], r["badges"], r["playtime"]), (5, 2, LIVE_PT))
        self.assertEqual([x["delta"] for x in r["splits"]],
                         [{"pb": -250, "best": -50, "sob": -50, "median": -150},
                          {"pb": -100, "best": -100, "sob": 100, "median": -200}])
        self.assertEqual([x["gold"] for x in r["splits"]], [True, False])
        self.assertEqual((r["current"]["badge"], r["current"]["seg"], r["current"]["best"]), (3, 600, 900))


def panel_js(d, pick=""):
    html = page()
    return "\n".join([
        "const els = {}; const $ = id => els[id] || (els[id] = {innerHTML: '', textContent: ''});",
        line(html, "const esc=s=>"),
        line(html, "const clockT="), line(html, "const gapT="),
        between(html, "let splitsPick=", "\n$(\"sSplits\").onclick="),
        f"splitsPick = {json.dumps(pick)};",
        f"renderSplitsPanel({json.dumps(d)});",
        "console.log(JSON.stringify({html: els.sSplits.innerHTML, note: els.sSplitsNote.textContent}));"])


def live_js(now, vs, profile="emerald-kaizo"):
    html = page()
    return "\n".join([
        "const store = {}; const localStorage = {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = String(v) }};",
        "const els = {splitsBox: {innerHTML: '', hidden: true}}; const $ = id => els[id];",
        "const document = {addEventListener() {}, querySelector() { return null }};",
        line(html, "const esc=s=>"),
        line(html, "const clockT="), line(html, "const gapT="),
        f"store['ironmon.splitVs'] = {json.dumps(vs)};",
        between(html, "const SPLIT_VS_KEY=", "\ndocument.addEventListener(\"toggle\""),
        f"let NOW = {json.dumps(now)}, scoreKey = {json.dumps(profile)};",
        "renderSplitsLive();",
        "console.log(JSON.stringify({html: els.splitsBox.innerHTML, hidden: els.splitsBox.hidden, vs: splitVs}));"])


@unittest.skipUnless(shutil.which("node"), "needs node")
class NodeHelper(unittest.TestCase):
    def test_a_script_longer_than_any_command_line_runs(self):
        pad = "x" * 200_000   # over Windows' 32,767 and Linux's 131,072 per argument
        o = node(f"const pad = {json.dumps(pad)}; console.log(JSON.stringify({{n: pad.length}}))")
        self.assertEqual(o, {"n": 200_000})


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build_log()
        port = box.start_server()
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/stats", timeout=10) as r:
            cls.stats = json.loads(r.read())
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/now", timeout=10) as r:
            cls.now = json.loads(r.read())

    def test_panel(self):
        o = node(panel_js(self.stats))
        h = o["html"]
        self.assertEqual(o["note"], "")                                     # one game and mode: no chips
        self.assertIn("<b>0:55:50</b><span>Sum of best to B4</span>", h)    # 3350 s
        self.assertIn("<b>1:00:00</b><span>Fastest to B4</span>", h)
        self.assertIn("<b>4:10</b><span>To gain</span>", h)
        self.assertIn("<b>1:00:00</b><span>PB run · 4 badges</span>", h)
        self.assertIn("Your PB run loses the most time on <b>Badge 1 (Roxanne)</b>: 11:40 from the badge before, "
                      "against your best of 7:30 (#5). That's 4:10 to find.", h)
        rows = h.split('<div class="sprow" ')[1:]
        self.assertEqual(len(rows), 5)                                       # 4 badges with times and the next one
        self.assertIn("<b>Wattson</b>", rows[2])
        self.assertIn('class="mk">67% <small>2/3</small>', rows[2])
        self.assertIn('data-l="Best segment" class="gold">15:00', rows[2])  # 900 s by #3
        self.assertIn('data-card="emerald-kaizo#3"', rows[2])
        self.assertIn('data-l="Median">17:30 <small>of 2</small>', rows[2])
        self.assertIn('data-l="Sum of best">0:34:10', rows[2])                # 450 + 700 + 900
        self.assertIn('data-l="Best segment">–', rows[4])                     # Norman: no time yet
        # the strips: the PB run's 4 segments, the sum of best's 4, on one scale
        self.assertEqual(h.count('<div class="spstrip">'), 2)
        self.assertIn('<span class="spv">1:00:00</span>', h)
        self.assertIn('<span class="spv">0:55:50</span>', h)

    def test_panel_chips_and_empty(self):
        d = json.loads(json.dumps(self.stats))
        other = json.loads(json.dumps(d["splits"][0]))
        other.update(game="firered", ruleset="standard", gameName="FireRed", rulesetName="Standard")
        d["splits"].append(other)
        o = node(panel_js(d, "firered|standard"))
        self.assertEqual(o["note"], "· FireRed Standard")
        self.assertIn('data-splits="firered|standard" aria-pressed="true"', o["html"])
        o = node(panel_js({"splits": []}))
        self.assertIn("Earn a badge", o["html"])

    def test_live_table_against_each_comparison(self):
        for vs, b1, b2 in (("pb", "−4:10", "−1:40"), ("best", "−0:50", "−1:40"), ("sob", "−0:50", "+1:40"),
                           ("median", "−2:30", "−3:20")):
            o = node(live_js(self.now, vs))
            self.assertFalse(o["hidden"], vs)
            self.assertEqual(o["vs"], vs)
            rows = o["html"].split("<tr class=")[1:]                         # the header row has no class
            self.assertEqual(len(rows), 5, vs)
            self.assertIn(f">{b1}</td>", rows[0], vs)
            self.assertIn(f">{b2}</td>", rows[1], vs)
            self.assertIn(f'<option value="{vs}" selected', o["html"])
        o = node(live_js(self.now, "pb"))
        rows = o["html"].split("<tr class=")[1:]
        self.assertTrue(rows[0].startswith('"gold"'))                        # 7:30 beat the best 8:20
        self.assertIn('class="t seg">7:30<', rows[0])
        self.assertIn('class="t d g">−4:10<', rows[0])
        self.assertTrue(rows[1].startswith('""'))
        self.assertTrue(rows[2].startswith('"cur"'))                         # Wattson: 10:00 on it so far
        self.assertIn('class="t seg">10:00<', rows[2])
        self.assertIn('class="t m">0:38:20<', rows[2])                       # the PB run got there at 2300
        self.assertTrue(rows[3].startswith('"up"'))
        self.assertIn("PB run #3</option>", o["html"])
        self.assertIn('<span class="rec g">−1:40</span>', o["html"])          # the summary: the latest badge's delta
        # the run's own 450 doesn't count here: 500 + 700 + 900 + 1300
        self.assertIn("Sum of best to B4 <b>0:56:40</b> · B3 best segment <b>15:00</b>", o["html"])

    def test_live_table_only_for_the_run_picked(self):
        self.assertTrue(node(live_js(self.now, "pb", profile="firered-standard"))["hidden"])
        done = dict(self.now, run=dict(self.now["run"], status="Died"))
        self.assertTrue(node(live_js(done, "pb"))["hidden"])
        self.assertEqual(node(live_js(self.now, "bogus"))["vs"], "pb")       # an unknown saved pick: the default

    def test_over_the_comparison_on_the_badge_being_played_for(self):
        now = json.loads(json.dumps(self.now))
        cur = now["splits"]["run"]["current"]
        cur.update(seg=1300, over={"pb": 300, "best": 300, "sob": 500, "median": None})
        rows = node(live_js(now, "sob"))["html"].split("<tr class=")[1:]
        self.assertIn('class="t d r">+8:20<', rows[2])


@unittest.skipUnless(shutil.which("node"), "needs node")
class OverlayCard(unittest.TestCase):
    def card(self, d, vs="pb"):
        html = overlay_page()
        js = "\n".join([
            f"const q = new URLSearchParams({json.dumps('vs=' + vs)});",
            f"const SPLIT_VS = {json.dumps(vs)};",
            line(html, "const esc = s =>"),
            between(html, "const clockT = s =>", "function paceHtml"),
            between(html, "const SPLIT_VS_LABEL", "function renderSplits"),
            f"console.log(JSON.stringify(splitsHtml({json.dumps(d)})));"])
        return node(js)

    def splits(self, live=True):
        from ironstats import compute   # the sandbox's copy, through the launcher
        rows = []
        for n, times in RUNS.items():
            r = {"id": f"emerald-kaizo#{n}", "profile": "emerald-kaizo", "game": "emerald", "ruleset": "kaizo",
                 "gen": 3, "n": n, "started": T0 + n * 10000, "status": "Running" if n == 5 else "Died",
                 "ended": None if n == 5 else T0 + n * 10000 + 1000, "badges": len(times),
                 "playtime": LIVE_PT if n == 5 else None, "gameName": "Emerald", "rulesetName": "Kaizo",
                 "splits": {str(b): {"pt": pt, "t": 0} for b, pt in enumerate(times, 1)}}
            rows.append(r)
        if not live:
            rows = rows[:4]
        return compute.splits(rows, rows[4] if live else None, game="emerald", now=T0 + 99999)

    def setUp(self):
        stats_on_path()

    def test_live(self):
        h = self.card(self.splits())
        rows = h.split('<div class="srw ')[1:]
        self.assertEqual(len(rows), 8)                                       # every badge of the game
        self.assertTrue(rows[0].startswith('gold"'))
        self.assertIn('<span class="d g">&minus;4:10</span>', rows[0])
        self.assertIn('<span class="d g">&minus;1:40</span>', rows[1])
        self.assertTrue(rows[2].startswith('cur"'))
        self.assertIn('<span class="t seg">10:00</span><span class="t m">0:38:20</span>', rows[2])
        self.assertTrue(rows[7].startswith('up"'))
        self.assertIn("<b>Juan</b>", rows[7])
        self.assertIn("Emerald Kaizo &middot; vs PB run #3", h)
        self.assertIn("Sum of best to B4 <b>0:56:40</b>", h)
        self.assertIn("B3 best segment <b>15:00</b>", h)
        self.assertIn("<small>LIVE</small>5", h)

    def test_other_comparisons(self):
        h = self.card(self.splits(), "sob")
        rows = h.split('<div class="srw ')[1:]
        self.assertIn('<span class="d r">+1:40</span>', rows[1])
        self.assertIn("vs sum of best", h)

    def test_no_run_shows_the_pb_run(self):
        h = self.card(self.splits(live=False))
        rows = h.split('<div class="srw ')[1:]
        self.assertIn("Emerald Kaizo &middot; PB run #3", h)
        self.assertIn('<span class="t seg">11:40</span><span class="t">0:11:40</span>', rows[0])   # #3's 700
        self.assertIn('<span class="d m">8:20</span>', rows[0])                                      # best seg 500
        self.assertIn("<b>3:20</b> to gain", h)                                  # 3600 against 3400
        self.assertNotIn("spkey", h)

    def test_sixteen_badges_show_eight_around_the_one_being_played_for(self):
        win = node("\n".join([between(overlay_page(), "const SPLIT_ROWS", "\nconst SPLIT_ARGS"),
                              between(overlay_page(), "function splitWindow", "function splitsHtml"),
                              "console.log(JSON.stringify([splitWindow(16, 0), splitWindow(16, 9), splitWindow(16, 15), splitWindow(8, 7)]))"]))
        self.assertEqual(win, [[0, 8], [5, 13], [8, 16], [0, 8]])


@unittest.skipUnless(shutil.which("node"), "needs node")
class Builder(unittest.TestCase):
    def test_address(self):
        html = page()
        js = "\n".join([between(html, "const OV_DEF=", "let ovOpts="),
                        between(html, "function ovSplitsUrl", "function ovFrameUrl"),
                        "const B = 'http://127.0.0.1:47920/';",
                        "console.log(JSON.stringify([ovSplitsUrl(B, {}), ovSplitsUrl(B, {spVs: 'sob', scale: '1.5'}),"
                        " ovSplitsUrl(B, {spVs: 'evil', bg: false}), ovClean({spVs: 'median'}).spVs]))"])
        self.assertEqual(node(js), [
            "http://127.0.0.1:47920/?bg=transparent&show=splits",
            "http://127.0.0.1:47920/?bg=transparent&scale=1.5&show=splits&vs=sob",
            "http://127.0.0.1:47920/?show=splits", "median"])

    def test_obs_scene_gets_the_splits_card(self):
        from app import obs
        d = obs.collection("http://127.0.0.1:47920/?bg=transparent&scale=1.5", {}, vs="best")
        by = {s["name"]: s for s in d["sources"]}
        src = by["Ironmon splits"]["settings"]
        self.assertEqual(src["url"], "http://127.0.0.1:47920/?bg=transparent&scale=1.5&show=splits&vs=best")
        self.assertEqual((src["width"], src["height"]), (840, 660))
        item = next(i for i in by["Ironmon"]["settings"]["items"] if i["name"] == "Ironmon splits")
        self.assertFalse(item["visible"])
        items = by["Ironmon"]["settings"]["items"]
        self.assertEqual(len({i["id"] for i in items}), len(items))
        self.assertEqual(obs.splits_url("http://x/?bg=transparent&next=0", "<script>"), "http://x/?bg=transparent&show=splits")
        self.assertEqual(obs.splits_url("http://x/", "pb"), "http://x/?show=splits")

    def test_make_an_obs_scene_passes_the_pick(self):
        html = page()
        self.assertIn("vs:ovOpts.spVs", line(html, "async function makeObs"))
        port = box.start_server()
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/obs/scene", method="POST",
                                     data=json.dumps({"query": "bg=transparent", "vs": "median"}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            path = json.loads(r.read())["path"]
        with open(path, encoding="utf-8") as f:
            src = {s["name"]: s for s in json.load(f)["sources"]}
        self.assertTrue(src["Ironmon splits"]["settings"]["url"].endswith("?bg=transparent&show=splits&vs=median"))


@unittest.skipUnless(os.environ.get("IRONMON_BROWSER") or os.environ.get("IRONMON_AXE"),
                     "browser sweep: set IRONMON_BROWSER=1 (needs node and playwright)")
class SplitsSweep(unittest.TestCase):
    """tests/splits_sweep.js: the Play tab's Splits, the Stats tab's panel and the overlay card in headless Chromium."""

    def test_sweep(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("needs node")
        build_log()
        port = box.start_server()
        stats_on_path()
        import ironstats
        from app import statslink
        srv = ironstats.OverlayServer(statslink.stats(), port=0)
        ov = srv.start()
        self.addCleanup(srv.stop)
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "splits_sweep.js")
        out = subprocess.run([node_bin, script, f"http://127.0.0.1:{port}/", ov], capture_output=True, text=True,
                             timeout=600, encoding="utf-8", errors="replace")
        if out.returncode == 2 and "Cannot find module 'playwright'" in out.stderr:
            self.skipTest("needs playwright for node")
        self.assertEqual(out.returncode, 0, out.stderr[-1500:])
        found = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(found, [], json.dumps(found, indent=1)[:4000])


if __name__ == "__main__":
    unittest.main()
