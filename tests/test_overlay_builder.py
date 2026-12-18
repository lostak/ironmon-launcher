"""The Stats tab's overlay builder (2026-12-14): switches for what the stream overlay shows instead of ?options typed
into its address, a live preview, and one Copy address button.

The page (Launcher/ui/index.html) keeps the picks in localStorage (ironmon.overlayOpts), turns them into the overlay's
own query (ovQuery: only options that differ from the overlay's defaults, in a fixed order, so the plain address is
still ?bg=transparent) and shows the real overlay in a frame at the Browser Source size it needs (ovSize). Make an OBS
scene sends the picks too; app/obs.py keeps only options it knows (card_query) and sizes the card for them
(card_size). The JS is run in node on made-up picks; nothing here touches a real OBS or attempt log.
"""
import json
import os
import re
import shutil
import subprocess
import unittest
import urllib.request

import sandbox

box = sandbox.get()
from app import obs, stream  # noqa: E402

UI = ("Launcher", "ui", "index.html")
OVERLAY = ("modules", "stats", "ironstats", "overlay.html")


def read(*parts):
    with open(os.path.join(box.root, *parts), encoding="utf-8") as f:
        return f.read()


def builder_js():
    """The builder's pure part: OV_DEF ... ovSize (between `const OV_KEY=` and `let ovBase=`)."""
    html = read(*UI)
    return html[html.index("const OV_KEY="):html.index("let ovBase=")]


@unittest.skipUnless(shutil.which("node"), "needs node")
class Address(unittest.TestCase):
    """ovClean / ovQuery / overlayUrl / ovSize in node: what Copy address gives for a set of switches."""

    def run_js(self, calls, stored="{}"):
        js = (f"const localStorage = {{getItem: () => {json.dumps(stored)}}};\n" + builder_js()
              + f"\nconsole.log(JSON.stringify([{calls}]));")
        out = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_defaults_are_the_addresses_stream_mode_always_gave(self):
        base = "http://127.0.0.1:47920/"
        card, bar = self.run_js(f'overlayUrl("{base}", {{}}), overlayUrl("{base}", {{layout: "bar"}})')
        urls = stream.status()["urls"]
        self.assertEqual(card, urls["card"])
        self.assertEqual(bar, urls["bar"])
        self.assertEqual(card, base + "?bg=transparent")

    def test_every_switch(self):
        b = "http://127.0.0.1:47920/"
        got = self.run_js(", ".join(f'overlayUrl("{b}", {o})' for o in [
            '{bg: false}',
            '{bg: false, next: false}',
            '{prog: false}',
            '{prog: false, progBy: "level"}',     # off wins over the measure, which is kept for when it's back on
            '{progBy: "level"}', '{progBy: "badges"}',
            '{scale: "1.5"}', '{scale: 2}',
            '{recap: "0"}', '{recap: "60"}',
            '{layout: "bar", bg: false, next: false, prog: true, progBy: "badges", scale: "1.25", recap: "40"}',
        ]))
        self.assertEqual(got, [
            b, b + "?next=0", b + "?bg=transparent&progress=0", b + "?bg=transparent&progress=0",
            b + "?bg=transparent&progress=level", b + "?bg=transparent&progress=badges",
            b + "?bg=transparent&scale=1.5", b + "?bg=transparent&scale=2",
            b + "?bg=transparent&recap=0", b + "?bg=transparent&recap=60",
            b + "?layout=bar&scale=1.25&next=0&progress=badges&recap=40",
        ])

    def test_base_from_any_overlay_address(self):
        got = self.run_js('overlayUrl("http://127.0.0.1:5000", {}), overlayUrl("http://127.0.0.1:5000/?layout=bar", {}),'
                          ' overlayUrl("", {}), overlayUrl(null, {bg: false})')
        self.assertEqual(got, ["http://127.0.0.1:5000/?bg=transparent", "http://127.0.0.1:5000/?bg=transparent",
                               "http://127.0.0.1:47920/?bg=transparent", "http://127.0.0.1:47920/"])

    def test_bad_stored_picks_fall_back_to_the_defaults(self):
        bad = json.dumps({"layout": "huge", "bg": "no", "next": 0, "prog": None, "progBy": "<x>", "scale": "9",
                          "recap": "-1", "cheer": "15", "pace": "yes", "extra": "&evil=1"})
        got = self.run_js('ovOpts, ovQuery(ovOpts), ovClean(null), ovClean("x"), ovClean([1])', stored=bad)
        d = {"layout": "card", "bg": True, "next": True, "pace": False, "prog": True, "progBy": "", "scale": "1",
             "recap": "25", "cheer": "12", "pbFor": "", "pbTag": "",       # the Personal bests card's picks (2026-12-15)
             "spVs": "pb"}                                                  # what the Splits card compares with (12-18)
        self.assertEqual(got, [d, "bg=transparent", d, d, d])
        self.assertEqual(self.run_js("ovOpts", stored="{not json")[0], d)
        kept = json.dumps({"layout": "bar", "bg": False, "next": False, "prog": False, "progBy": "level",
                           "scale": "0.75", "recap": "10"})
        self.assertEqual(self.run_js("ovQuery(ovOpts)", stored=kept), ["layout=bar&scale=0.75&next=0&progress=0&recap=10"])

    def test_the_obs_scene_gets_the_card(self):
        got = self.run_js('ovQuery({layout: "bar", next: false}, true), ovQuery({layout: "bar"}, false)')
        self.assertEqual(got, ["bg=transparent&next=0", "layout=bar&bg=transparent"])

    def test_browser_source_size(self):
        got = self.run_js('ovSize({}), ovSize({prog: false}), ovSize({scale: "1.5"}), ovSize({scale: "0.75", prog: false}),'
                          ' ovSize({layout: "bar"}), ovSize({layout: "bar", scale: "1.25"})')
        self.assertEqual(got, [list(obs.CARD), [560, 360], [840, 660], [420, 270], [1920, 80], [1920, 100]])
        # the same sizes Make an OBS scene gives the card
        for o, q in [("{}", "bg=transparent"), ("{prog: false}", "progress=0"), ('{scale: "1.5"}', "scale=1.5"),
                     ('{scale: "0.75", prog: false}', "scale=0.75&progress=0")]:
            self.assertEqual(self.run_js(f"ovSize({o})")[0], list(obs.card_size(q)), o)


class OverlayReadsThem(unittest.TestCase):
    """Every option the builder can put in the address is one the overlay page reads, with values it knows."""

    def test_names_and_values(self):
        js, page = builder_js(), read(*OVERLAY)
        names = set(re.findall(r'p\.push\("(\w+)=', js))
        self.assertEqual(names, {"layout", "bg", "scale", "next", "pace", "progress", "recap", "cheer", "show", "tag", "game",
                                 "vs"})
        for n in names - {"tag", "game"}:
            self.assertIn(f'q.get("{n}")', page, n)
        # the Personal bests card's picks are passed on to /api/pbcard as they are
        self.assertIn('p.push("game="+g,"ruleset="+', js)
        self.assertIn('const PB_ARGS = ["tag", "game", "ruleset"].filter(k => (q.get(k) || "").trim())', page)
        self.assertIn('q.get("layout") === "bar"', page)
        self.assertIn('q.get("bg") === "transparent"', page)
        self.assertIn('PROG_OPT === "level" || PROG_OPT === "badges"', page)
        self.assertIn('["0", "off", "no", "false"].includes(PROG_OPT)', page)
        self.assertIn('q.get("recap") === "0"', page)
        self.assertIn('+q.get("recap") || 25', page)          # the builder's default recap is the overlay's own 25 s


class Panel(unittest.TestCase):
    def setUp(self):
        self.html = read(*UI)

    def block(self, start):
        i = self.html.index(start)
        return self.html[i:self.html.index("\n}", i)]

    def test_builder_in_both_panels(self):
        fn = self.block("function renderOverlay(o){")
        self.assertEqual(fn.count("${overlayBuilder(base)}"), 2)       # overlay on, and stream mode
        self.assertIn("STREAM.overlay.url", fn)
        self.assertIn("Turn on the overlay", fn)                       # off: no builder, no frame to a dead address

    def test_switches_and_pickers(self):
        b = self.block("function overlayBuilder(base){")
        for k in ("bg", "next", "prog"):
            self.assertIn(f'ovSwitch("{k}"', b)
        self.assertIn('ovSeg("layout",[["card","Card"],["bar","Bar"]]', b)
        self.assertIn('ovSeg("progBy",[["","Auto"],["badges","Badges"],["level","Level"]],o.progBy,!o.prog)', b)
        self.assertIn('ovSelect("scale"', b)
        self.assertIn('ovSelect("recap"', b)
        self.assertIn('role="switch"', self.html)
        self.assertIn('aria-pressed="${cur===v}"', self.html)

    def test_live_preview_and_copy(self):
        b = self.block("function overlayBuilder(base){")
        self.assertIn('<iframe id="ovFrame" src="${esc(ovFrameUrl(base,o,ovDemo,ovRec,ovPb,ovSp,ovLv))}"', b)   # the address, Show a win, the Stream recap, PBs or Splits
        self.assertIn('data-copyurl="${esc(url)}"', b)
        self.assertIn("Copy address", b)
        self.assertIn("${w} × ${h}", b)                               # the Browser Source size for OBS
        self.assertIn('.ovprev.clear{background:repeating-conic-gradient', self.html)   # see-through shows as a checkerboard
        s = self.block("function ovSet(k,v){")
        self.assertIn("localStorage.setItem(OV_KEY", s)
        self.assertIn("f.src=furl", s)                                 # the frame is pointed, not rebuilt
        self.assertIn("dataset.copyurl=url", s)

    def test_a_stats_reload_keeps_the_preview(self):
        fn = self.block("function renderOverlay(o){")
        self.assertIn('if(key===ovShown&&$("ovB"))return', fn)

    def test_obs_scene_uses_the_picks(self):
        self.assertIn('api("/api/obs/scene",{query:ovQuery(ovOpts,true),pb:ovPbQuery(ovOpts),vs:ovOpts.spVs})', self.html)

    def test_full_width_panel(self):
        self.assertIn('<div class="panel" style="margin-top:16px"><h3>Stream overlay</h3><div id="sOverlay"></div></div>',
                      self.html)


class Scene(unittest.TestCase):
    def test_card_query_keeps_known_options_once(self):
        self.assertEqual(obs.card_query("bg=transparent&next=0"), "bg=transparent&next=0")
        self.assertEqual(obs.card_query("?layout=bar&bg=transparent&progress=level&recap=40"),
                         "bg=transparent&progress=level&recap=40")
        self.assertEqual(obs.card_query("next=0&next=1&scale=1.5&scale=2"), "next=0&scale=1.5")
        for bad in ("evil=1", "scale=9", "scale=1.5x", "progress=x", "recap=7", "bg=red", "next=0 ", "javascript:x",
                    "bg=transparent#x", "", None, 5):
            self.assertEqual(obs.card_query(bad), "", bad)

    def test_card_size(self):
        self.assertEqual(obs.card_size(""), obs.CARD)
        self.assertEqual(obs.card_size("progress=0"), (560, 360))
        self.assertEqual(obs.card_size("scale=2&progress=badges"), (1120, 880))
        self.assertEqual(obs.card_size("scale=99"), obs.CARD)          # unknown: dropped

    def test_write_scene_with_and_without_picks(self):
        def card(d):
            return {s["name"]: s for s in d["sources"]}["Ironmon overlay card"]["settings"]

        base = stream.status()["urls"]["card"].split("?")[0]
        with open(obs.write_scene()["path"], encoding="utf-8") as f:
            c = card(json.load(f))
        self.assertEqual((c["url"], c["width"], c["height"]), (base + "?bg=transparent", 560, 440))
        with open(obs.write_scene("layout=bar&bg=transparent&scale=1.5&progress=0&x=1")["path"], encoding="utf-8") as f:
            d = json.load(f)
        c = card(d)
        self.assertEqual((c["url"], c["width"], c["height"]), (base + "?bg=transparent&scale=1.5&progress=0", 840, 540))
        item = [i for i in d["sources"][0]["settings"]["items"] if i["name"] == "Ironmon overlay card"][0]
        self.assertEqual(item["pos"]["x"], obs.CANVAS[0] - 840 - 24)   # still in the top-right corner
        with open(obs.write_scene("")["path"], encoding="utf-8") as f:
            self.assertEqual(card(json.load(f))["url"], base)          # transparency off: the plain address

    def test_server_passes_the_query(self):
        port = box.start_server()

        def post(body):
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/obs/scene", json.dumps(body).encode(),
                                         {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"})
            with urllib.request.urlopen(req, timeout=10) as r:
                path = json.loads(r.read())["path"]
            with open(path, encoding="utf-8") as f:
                return {s["name"]: s for s in json.load(f)["sources"]}["Ironmon overlay card"]["settings"]["url"]

        self.assertTrue(post({"query": "bg=transparent&next=0"}).endswith("/?bg=transparent&next=0"))
        self.assertTrue(post({}).endswith("/?bg=transparent"))
        self.assertTrue(post({"query": ["next=0"]}).endswith("/?bg=transparent"))   # not a string: as before


class Docs(unittest.TestCase):
    def test_help_and_whats_new(self):
        page = read("docs", "pages", "stats-and-overlay.md")
        self.assertIn("**Copy address**", page)
        self.assertIn("live preview", page)
        self.assertIn("2026-12-14-overlay-builder", read("Launcher", "app", "whatsnew.py"))


if __name__ == "__main__":
    unittest.main()
