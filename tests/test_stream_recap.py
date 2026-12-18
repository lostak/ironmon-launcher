"""The overlay card fits its OBS size with every line showing, cheer.txt for an OBS Text source, and the Stream recap
card (2026-12-14).

- The card needed 442 px (plus its 6 px border) of the 560 x 440 Browser Source once the New PB line wrapped to three
  lines: the New PB line now stops at two lines and an achievement line at one, and fitCard leaves out Where, then the
  second PB line, then Progress's caption when a long line still runs past the bottom (a Custom setup's second title
  line, say).
- Stream mode writes the overlay's celebration of a big win to data/stream/cheer.txt for about 20 seconds after it
  (stream.cheer), and Make an OBS scene adds it as a hidden Text source with the other counters.
- ?show=stream turns the overlay into the Stream recap card: the latest stretch of play (no break over 2 hours,
  ironstats compute.stream_session over /api/session) for an ending scene. The Stats tab's overlay builder has a
  "Show the recap" button for the preview and the recap's own address; the OBS scene gets it as a hidden source.
The overlay's and the builder's JS run in node on made-up data.
"""
import json
import os
import re
import shutil
import subprocess
import unittest

import sandbox

box = sandbox.get()
from app import obs, stream  # noqa: E402

UI = ("Launcher", "ui", "index.html")
OVERLAY = ("modules", "stats", "ironstats", "overlay.html")
T = 1765000000


def read(*parts):
    with open(os.path.join(box.root, *parts), encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n")


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def node(js):
    out = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, timeout=30, env={**os.environ, "TZ": "UTC"}, encoding="utf-8", errors="replace")
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


def win(**kw):
    m = {"id": "emerald-kaizo#9:2", "name": "Leader Wattson", "group": "Gym", "label": "Badge 3", "badge": 3, "t": T,
         "count": 3, "first": True, "furthest": True, "won": 1, "lost": 0}
    m.update(kw)
    return m


class CheerText(unittest.TestCase):
    def test_the_line(self):
        self.assertEqual(stream.cheer(win(), T + 3), "Badge 3: Leader Wattson defeated! First time ever, furthest ever")
        self.assertEqual(stream.cheer(win(first=False, furthest=False, won=6, lost=1), T),
                         "Badge 3: Leader Wattson defeated! Record 6-1")
        self.assertEqual(stream.cheer(win(first=True, furthest=False, won=1, lost=4), T),
                         "Badge 3: Leader Wattson defeated! First time ever, record 1-4")
        e4 = win(name="Elite Four Sidney", group="Elite 4", label="Elite Four", badge=None, first=False,
                 furthest=False, won=1, lost=0)
        self.assertEqual(stream.cheer(e4, T), "Elite Four Sidney defeated!")      # the name says which fight it is
        rival = win(name="Rival May", group="Rival", label="Rival", badge=None, first=False, furthest=True)
        self.assertEqual(stream.cheer(rival, T), "Rival May defeated! Furthest ever")
        self.assertEqual(stream.cheer(win(name="Brock", label="Boss", badge=None, first=False, furthest=False), T),
                         "Boss: Brock defeated!")

    def test_only_for_a_little_while_after_the_win(self):
        self.assertTrue(stream.cheer(win(), T + stream.CHEER_SECONDS - 1))
        self.assertEqual(stream.cheer(win(), T + stream.CHEER_SECONDS), "")
        self.assertEqual(stream.cheer(win(), T - 60), "")                         # a clock that's off: not a win yet
        self.assertEqual(stream.cheer(None, T), "")
        self.assertEqual(stream.cheer({"t": T}, T), "")
        self.assertGreater(stream.CHEER_SECONDS, 12)                              # the overlay's default, and a tick

    def test_counters_and_files(self):
        cur = {"run": {"n": 9, "status": "Running", "gameName": "Emerald", "rulesetName": "Kaizo"},
               "milestone": win(), "generated": T + 5, "totals": {}, "best": None}
        self.assertEqual(stream.counters(cur)["cheer"], "Badge 3: Leader Wattson defeated! First time ever, furthest ever")
        self.assertEqual(stream.counters({**cur, "generated": T + 60})["cheer"], "")
        self.assertEqual(stream.counters({**cur, "run": {**cur["run"], "status": "Died"}})["cheer"], "")
        self.assertEqual(stream.counters(None)["cheer"], "")
        self.assertTrue(stream.counters(cur)["cheer"].isascii())
        self.assertEqual(stream.status()["files"]["cheer"], os.path.join(stream.FOLDER, "cheer.txt"))
        self.assertEqual(set(stream.counters(None)), set(stream.FILES))


class Scene(unittest.TestCase):
    def test_cheer_text_and_the_recap_card(self):
        d = obs.collection("http://127.0.0.1:47920/?bg=transparent&scale=1.5&next=0",
                           {"next": r"C:\x\next.txt", "cheer": r"C:\x\cheer.txt"})
        by = {s["name"]: s for s in d["sources"]}
        self.assertEqual(by["Ironmon cheer (text)"]["settings"]["file"], r"C:\x\cheer.txt")
        rec = by["Ironmon stream recap"]["settings"]
        self.assertEqual((rec["url"], rec["width"], rec["height"]),
                         ("http://127.0.0.1:47920/?bg=transparent&scale=1.5&show=stream", 840, 660))
        items = {i["name"]: i for i in by["Ironmon"]["settings"]["items"]}
        self.assertFalse(items["Ironmon stream recap"]["visible"])                # tick it on for the ending scene
        self.assertEqual(items["Ironmon stream recap"]["pos"], {"x": (1920 - 840) // 2, "y": (1080 - 660) // 2})
        self.assertEqual(len({i["id"] for i in items.values()}), len(items))
        uuids = {s["uuid"] for s in d["sources"]}
        self.assertTrue(all(i["source_uuid"] in uuids for i in items.values()))

    def test_recap_url(self):
        self.assertEqual(obs.recap_url("http://h:1/"), "http://h:1/?show=stream")
        self.assertEqual(obs.recap_url("http://h:1/?layout=bar&next=0&cheer=0"), "http://h:1/?show=stream")
        self.assertEqual(obs.recap_url("http://h:1/?scale=2&bg=transparent&evil=1"),
                         "http://h:1/?scale=2&bg=transparent&show=stream")
        self.assertNotIn("show=", obs.card_query("show=stream&bg=transparent"))   # never on the live card

    def test_write_scene_makes_cheer_txt(self):
        r = obs.write_scene("bg=transparent")
        with open(r["path"], encoding="utf-8") as f:
            d = json.load(f)
        files = [s["settings"]["file"] for s in d["sources"] if s["id"] == "text_gdiplus"]
        self.assertIn(os.path.join(stream.FOLDER, "cheer.txt"), files)
        self.assertTrue(all(os.path.exists(p) for p in files))


SESSION = {
    "start": T, "end": T + 3 * 3600 + 17 * 60, "live": True, "attempts": 13, "deaths": 12, "wins": 0, "resets": 0,
    "running": {"id": "emerald-kaizo#53", "n": 53, "status": "Running", "badges": 1, "level": 18},
    "games": [{"name": "Emerald Kaizo", "count": 13}],
    "best": {"id": "emerald-kaizo#50", "n": 50, "status": "Died", "badges": 3, "furthest": "Leader Wattson",
             "level": 32, "starter": "Mudkip", "gameName": "Emerald"},
    "bossWins": 13,
    "pbs": [{"game": "emerald", "gameName": "Emerald", "ruleset": "kaizo", "rulesetName": "Kaizo", "records": [
        {"id": "furthest", "label": "Furthest run", "text": "3 badges · Leader Wattson", "previousText": "2 badges",
         "attempt": {"id": "emerald-kaizo#50", "n": 50}},
        {"id": "level", "label": "Highest level", "text": "Lv 32", "previousText": "Lv 26",
         "attempt": {"id": "emerald-kaizo#50", "n": 50}}]}],
    "firsts": [{"name": "Leader Wattson", "gameName": "Emerald", "rulesetName": "Kaizo", "n": 50}],
    "killers": [{"name": "Leader Brawly", "count": 4}, {"name": "<b>Bug Catcher</b>", "count": 3},
                {"name": "Lass Tiana", "count": 2}],
    "progress": {"runs": [{"n": 49, "status": "Died", "badges": 1, "level": 15, "pb": False, "avgBadges": 1, "avgLevel": 15},
                          {"n": 50, "status": "Died", "badges": 3, "level": 32, "pb": True, "avgBadges": 2, "avgLevel": 23}],
                 "total": 12, "cap": 8, "pbs": 1, "by": "badges", "group": "emerald-kaizo", "running": True},
}


@unittest.skipUnless(shutil.which("node"), "needs node")
class RecapCard(unittest.TestCase):
    """streamHtml run in node on a made-up session: what the ending scene shows."""

    def run_js(self, calls, query=""):
        h = read(*OVERLAY)
        js = "\n".join([
            f"const q = new URLSearchParams({json.dumps(query)});",
            between(h, "const PROG_OPT =", "\n// ?cheer=0"),
            between(h, "const esc =", "\n"),
            between(h, "function statusTag(r, isBest) {", "\n}") + "\n}",
            between(h, "function progScale(p, by, live) {", "\n// The celebration"),
            between(h, "const hm = t =>", "\nfunction renderStream(s) {"),
            f"const S = {json.dumps(SESSION)};",
            f"console.log(JSON.stringify([{calls}]));"])
        return node(js)

    def test_what_it_shows(self):
        h, = self.run_js("streamHtml(S)")
        self.assertIn('<span class="title">This stream</span>', h)
        self.assertIn('<span class="setup">Emerald Kaizo &middot; Since ', h)
        cells = re.findall(r'<div class="(\w*)"><span class="num">([^<]*)</span><small>([^<]*)</small></div>', h)
        self.assertEqual(cells, [("", "13", "Attempts"), ("d", "12", "Deaths"), ("g", "13", "Boss wins"),
                                 ("", "3h 17m", "Played")])
        self.assertIn('<span class="m mono">#50</span> <b>3</b> badges &middot; Leader Wattson &middot; Lv 32'
                      ' <span class="m">&middot; Mudkip</span>', h)
        self.assertNotIn("Fainted", h)                                           # a best that died: no tag
        self.assertIn("New PB! <span>Furthest run 3 badges · Leader Wattson (was 2 badges); also highest level</span>", h)
        self.assertIn('First time beating <span>Leader Wattson</span>', h)
        self.assertIn('Leader Brawly <span class="m">&times;4</span> &middot; &lt;b&gt;Bug Catcher&lt;/b&gt;', h)
        self.assertNotIn("Lass Tiana", h)                                        # two fit on the line
        self.assertIn('<span class="tag run">Live</span>', h)                    # the stream is live; the best isn't
        self.assertIn('12 runs over + 1 going &middot; <b class="g">1</b> new best</span>', h)
        cols = re.findall(r'<span class="pc ([^"]*)">', h)
        self.assertEqual(cols, ["Died", "Died pb", "Running now"])

    def test_the_run_going_now_as_the_best(self):
        h, = self.run_js("""streamHtml({...S, best: {...S.running, furthest: null, starter: null},
            pbs: [{...S.pbs[0], records: [{...S.pbs[0].records[0], attempt: {id: S.running.id, n: 53}}]}]})""")
        self.assertEqual(h.count('<span class="tag run">Live</span>'), 1)       # on the best run, not twice
        self.assertIn('<b class="g">2</b> new bests', h)                         # the run going now is one too
        self.assertEqual(re.findall(r'<span class="pc ([^"]*)">', h)[-1], "Running pb now")

    def test_a_past_stream_with_a_win_and_several_games(self):
        h, = self.run_js("""streamHtml({...S, live: false, running: null, wins: 1, pbs: [], firsts: [], killers: [],
            games: [{name: "Emerald Kaizo", count: 8}, {name: "FireRed Kaizo", count: 5}],
            best: {...S.best, status: "Won", gameName: "FireRed"}, progress: {...S.progress, running: false}})""")
        self.assertIn('<span class="title">Last stream</span>', h)
        self.assertIn("2 games &middot; ", h)
        self.assertRegex(h, r"&middot; \d{1,2}:\d\d\s[AP]M&ndash;\d{1,2}:\d\d\s[AP]M</span>")
        self.assertIn('<div class="g"><span class="num">1</span><small>Wins</small></div>', h)   # in place of deaths
        self.assertIn("<b>Won!</b>", h)
        self.assertIn('<span class="m">(FireRed)</span>', h)
        self.assertIn('<span class="tag won">Champion</span>', h)
        for gone in ("New PB!", "First time beating", "Ended by", "tag run", "going"):
            self.assertNotIn(gone, h)

    def test_progress_off_and_played_under_an_hour(self):
        h, = self.run_js("streamHtml({...S, end: S.start + 42 * 60})", query="progress=0")
        self.assertNotIn('class="prog"', h)
        self.assertIn('<span class="num">42m</span><small>Played</small>', h)

    def test_the_page_fetches_it(self):
        h = read(*OVERLAY)
        self.assertIn('const SHOW_STREAM = ["stream", "session"].includes((q.get("show") || "").toLowerCase());', h)
        self.assertIn('if (SHOW_STREAM) return renderStream(await (await fetch("/api/session", {cache: "no-store"})).json());', h)
        self.assertIn('`<div class="empty">No attempts logged yet</div>`', between(h, "function renderStream(s) {", "\n}"))


class CardFits(unittest.TestCase):
    """The live card keeps its 560 x 440 Browser Source with every line (measured in Chromium: 448 px before, 432 now)."""

    def setUp(self):
        self.html = read(*OVERLAY)

    def test_new_pb_and_achievement_lines_are_clamped(self):
        self.assertIn(".pbs{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}", self.html)
        self.assertIn(".pbs.ach,.card.fit-pb .pbs{-webkit-line-clamp:1}", self.html)

    def test_fit_card_steps(self):
        fn = between(self.html, "function fitCard() {", "\n}")
        self.assertIn('[[".where", "fit-where"], [".pbs", "fit-pb"], [".prog .row", "fit-cap"], [".pace", "fit-pace"]]', fn)
        self.assertIn("card.getBoundingClientRect().bottom + 6 > innerHeight + 0.5", fn)   # the stepped border too
        self.assertIn('if (document.body.classList.contains("bar") || !card) return;', fn)
        self.assertIn(".card.fit-where .where,.card.fit-cap .prog .row{display:none}", self.html)
        self.assertIn("fitBar(); fitCard();", between(self.html, "function render(d) {", "\n}"))
        self.assertIn('addEventListener("resize", fitCard);', self.html)
        self.assertEqual(obs.CARD, (560, 440))                                   # the size users already have


@unittest.skipUnless(shutil.which("node"), "needs node")
class Builder(unittest.TestCase):
    def run_js(self, calls):
        html = read(*UI)
        js = ('const localStorage = {getItem: () => "{}"};\n' + html[html.index("const OV_KEY="):html.index("let ovBase=")]
              + f"\nconsole.log(JSON.stringify([{calls}]));")
        return node(js)

    def test_the_recap_address_and_size(self):
        b = "http://127.0.0.1:47920/"
        got = self.run_js(f'ovStreamUrl("{b}", {{}}), ovStreamUrl("{b}?layout=bar", {{bg: false, scale: "1.5", next: false,'
                          f' layout: "bar", cheer: "0"}}), ovStreamSize({{}}), ovStreamSize({{scale: "2", layout: "bar", prog: false}}),'
                          f' ovFrameUrl("{b}", {{}}, true, true), ovFrameUrl("{b}", {{}}, false, false)')
        self.assertEqual(got, [b + "?bg=transparent&show=stream", b + "?scale=1.5&show=stream", [560, 440], [1120, 880],
                               b + "?bg=transparent&show=stream", b + "?bg=transparent"])
        # the scene's recap source is the same address
        self.assertEqual(obs.recap_url(b + "?bg=transparent&scale=1.5&next=0"), b + "?bg=transparent&scale=1.5&show=stream")

    def test_panel(self):
        html = read(*UI)
        fn = between(html, "function overlayBuilder(base){", "\n// The preview is")
        self.assertIn('<button type="button" id="ovRec" data-ovrec aria-pressed="${ovRec}">', fn)
        self.assertIn('<div class="obsurl ovurl ovsrec"><span class="k">Stream recap</span><code>${esc(surl)}</code>', fn)
        self.assertIn('data-copyurl="${esc(surl)}"', fn)
        self.assertIn('<code>${esc(url)}</code>', fn)                            # Copy address never gets show=stream
        self.assertIn('ovRec=!ovRec;if(ovRec){ovDemo=false;ovPb=false;ovSp=false;ovLv=false}', html)   # one preview at a time
        self.assertIn('ovDemo=!ovDemo;if(ovDemo){ovRec=false;ovSp=false;ovLv=false}', html)
        self.assertIn('su.querySelector("button").dataset.copyurl=surl', html)  # follows Size and Transparent


class Documented(unittest.TestCase):
    def test_help_changelog_whats_new(self):
        page = read("docs", "pages", "stats-and-overlay.md")
        self.assertIn("| `show=stream` |", page)
        self.assertIn("cheer.txt", page)
        self.assertIn("Stream recap", page)
        self.assertIn("Stream recap", read("Launcher", "CHANGELOG.md"))
        self.assertIn("Stream recap", read("Launcher", "app", "whatsnew.py"))
        self.assertIn("/api/session", read("modules", "stats", "INTEGRATION.md"))
        self.assertIn("cheer.txt", read("Launcher", "app", "stream.py"))


if __name__ == "__main__":
    unittest.main()
