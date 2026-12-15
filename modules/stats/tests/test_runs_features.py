"""Death recap, personal bests, run notes and the where-runs-end charts (the owner's picks #1, #2, #7, #8)."""
import json, os, sys, tempfile, unittest, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import ironstats  # noqa: E402
from ironstats import compute, logdata, svgchart  # noqa: E402
from test_ironstats import NOW, rec, sample_db  # noqa: E402


def rows_of(*recs):
    return [logdata.view(r) for r in recs]


def sample():
    return [logdata.view(r) for r in sample_db()["attempts"].values()]


class PersonalBests(unittest.TestCase):
    def test_records_per_game_and_ruleset(self):
        by = {(g["game"], g["ruleset"]): g for g in compute.records(sample())}
        em = by[("emerald", "kaizo")]["records"]
        self.assertEqual(em["badges"]["value"], 2)
        self.assertEqual(em["level"]["text"], "Lv 26")                       # the player's correction counts
        self.assertEqual(em["playtime"]["text"], "1:30:00")
        self.assertEqual(em["furthest"]["attempt"]["n"], 4)
        self.assertNotIn("fastestWin", em)                                   # no win yet
        cr = by[("crystal", "kaizo")]["records"]
        self.assertEqual((cr["furthest"]["text"], cr["fastestWin"]["text"]), ("Won", "16:40:00"))
        self.assertEqual([g["game"] for g in compute.records(sample(), game="crystal")], ["crystal"])

    def test_parallel_runs_share_records(self):
        rows = rows_of(rec("emerald-kaizo", 1, "Died", 1, badges=3, level=30),
                       rec("emerald-kaizo@4K2Q", 1, "Died", 2, badges=4, level=31))
        groups = compute.records(rows)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["ruleset"], "kaizo")
        self.assertEqual(groups[0]["records"]["badges"]["value"], 4)
        self.assertEqual([p["id"] for p in compute.new_pbs(rows, rows[1])], ["furthest", "badges", "level"])

    def test_new_pbs(self):
        rows = sample()
        by = {r["id"]: r for r in rows}
        self.assertEqual(compute.new_pbs(rows, by["emerald-kaizo#1"]), [])     # a first attempt doesn't flash
        pbs = {p["id"]: p for p in compute.new_pbs(rows, by["emerald-kaizo#4"])}
        self.assertEqual(set(pbs), {"furthest", "badges", "level", "trainers", "playtime"})
        self.assertEqual((pbs["badges"]["previous"], pbs["badges"]["previousAttempt"]), (1, 2))
        self.assertEqual(pbs["level"]["previousText"], "Lv 18")
        self.assertEqual(compute.new_pbs(rows, by["emerald-kaizo#3"]), [])     # a reset that got nowhere
        self.assertEqual(compute.new_pbs(rows, None), [])

    def test_ties_and_fastest_win(self):
        rows = rows_of(rec("crystal-kaizo", 1, "Won", 1, badges=16, level=70, playtime=9000),
                       rec("crystal-kaizo", 2, "Won", 2, badges=16, level=70, playtime=8000),
                       rec("crystal-kaizo", 3, "Won", 3, badges=16, level=70, playtime=8500))
        self.assertEqual([p["id"] for p in compute.new_pbs(rows, rows[1])], ["fastestWin"])   # equal is not a PB
        self.assertEqual(compute.new_pbs(rows, rows[2]), [])
        self.assertEqual(compute.records(rows)[0]["records"]["fastestWin"]["attempt"]["n"], 2)

    def test_live_run_shows_new_pbs(self):
        rows = sample()
        live = {"profile": "emerald-kaizo", "n": 5, "badges": 3, "level": 12}
        db = sample_db()
        db["attempts"]["emerald-kaizo#5"] = rec("emerald-kaizo", 5, "Running", 5, badges=0, level=5)
        rows = [logdata.view(r) for r in db["attempts"].values()]
        self.assertEqual(compute.current(rows, None, None, NOW)["newPbs"], [])
        cur = compute.current(rows, None, live, NOW)
        self.assertEqual([p["id"] for p in cur["newPbs"]], ["furthest", "badges"])
        # the recap of the attempt that just ended stays reachable while the next one runs
        self.assertEqual(cur["lastEnded"]["id"], "emerald-kaizo#4")
        self.assertIsNone(compute.current(rows_of(rec("yellow-kaizo", 1, "Running", 1)), None, None, NOW)["lastEnded"])


class Notes(unittest.TestCase):
    def test_note_lines(self):
        self.assertEqual(compute.note_line("  Brock has\nMega Punch ", 3725, "Pewter Gym"),
                         "[1:02:05 · Pewter Gym] Brock has Mega Punch")
        self.assertEqual(compute.note_line("plain"), "plain")
        self.assertEqual(compute.note_line("x", 5, "Odd ] place"), "[0:00:05 · Odd ) place] x")
        self.assertEqual(compute.note_line("   "), "")

    def test_add_and_parse(self):
        n = compute.add_note("", "Rival has a Spearow", 600, "Route 22")
        n = compute.add_note(n, "Bought 5 potions", 900)
        n = compute.add_note(n, "")                                          # nothing to add
        n = compute.add_note(n + "\n\n", "typed by hand, no time")
        self.assertEqual(compute.parse_notes(n), [
            {"time": "0:10:00", "where": "Route 22", "text": "Rival has a Spearow"},
            {"time": "0:15:00", "where": None, "text": "Bought 5 potions"},
            {"time": None, "where": None, "text": "typed by hand, no time"}])
        self.assertEqual(compute.parse_notes(None), [])


class Recap(unittest.TestCase):
    def test_death_recap(self):
        db = sample_db()
        r = db["attempts"]["emerald-kaizo#4"]
        r["notes"] = compute.add_note("", "Zubat confused me twice", 5000, "Granite Cave")
        r["team"] = [{"name": "Marshtomp", "level": 26}, {"name": "Zigzagoon", "level": 12}, {"bad": 1}]
        rows = [logdata.view(x) for x in db["attempts"].values()]
        c = compute.recap(rows, "emerald-kaizo#4", NOW)
        self.assertEqual(c["headline"], "Knocked out by Wild Pokemon's Zubat (Lv 20) at Granite Cave")
        self.assertEqual(c["team"], [{"name": "Marshtomp", "level": 26}, {"name": "Zigzagoon", "level": 12}])
        self.assertEqual((c["badges"], c["rank"], c["of"]), (2, 1, 4))
        self.assertEqual(c["time"]["playtimeText"], "1:30:00")
        self.assertEqual(c["vsAverage"]["level"], 12.5)                       # 26 vs the other deaths' 9 and 18
        self.assertIsNone(c["killer"]["cause"])                              # cause lives in "cause", not in edits
        self.assertTrue(c["newPbs"])
        self.assertEqual(c["notes"][0]["text"], "Zubat confused me twice")
        lines = c["lines"]
        self.assertEqual(lines[0], "Attempt 4 · Emerald Kaizo")
        self.assertIn("Team: Marshtomp Lv 26, Zigzagoon Lv 12", lines)
        self.assertIn("Run 1 of 4 for this game and ruleset", lines)
        self.assertTrue(any(x.startswith("New PB: furthest run") for x in lines))
        self.assertEqual(lines[-1], "Note: Zubat confused me twice")

    def test_default_is_latest_finished_and_team_falls_back_to_lead(self):
        c = compute.recap(sample(), now=NOW)
        self.assertEqual((c["id"], c["headline"]), ("crystal-kaizo#1", "You beat the game!"))
        self.assertEqual(c["team"], [{"name": "Totodile", "level": 80}])
        self.assertIsNone(compute.recap(sample(), "nope"))
        self.assertIsNone(compute.recap([]))
        only = rows_of(rec("yellow-standard", 1, "Died", 1))
        c = compute.recap(only)
        self.assertEqual((c["headline"], c["team"], c["newPbs"]), ("Knocked out", [], []))
        self.assertEqual(c["vsAverage"], {"level": None, "playtime": None})


class Charts(unittest.TestCase):
    def test_where_runs_end(self):
        ch = compute.charts([r for r in sample() if r["game"] == "emerald"])
        self.assertEqual([x["label"] for x in ch["deathsByBadge"]],
                         ["No badges", "1 badge (after Roxanne)", "2 badges (after Brawly)"])
        self.assertEqual(sum(x["count"] for x in ch["deathsByLocation"]), 3)
        self.assertEqual({x["label"] for x in ch["endedAfter"]}, {"Before any big fight", "Leader Roxanne", "Leader Brawly"})
        self.assertIn("charts", compute.summarize(sample(), NOW))

    def test_badge_labels(self):
        self.assertEqual(compute.badge_label(8, "emerald"), "8 badges (after Juan)")
        self.assertEqual(compute.badge_label(8, "sapphire"), "8 badges (after Wallace)")
        self.assertEqual(compute.badge_label(16, "crystal"), "16 badges (after Blue)")
        self.assertEqual(compute.badge_label(5, "firered"), "5 badges (after Koga)")
        self.assertEqual(compute.badge_label(3, None), "3 badges")           # several games mixed: no names
        self.assertEqual(compute.badge_label(99, "red"), "99 badges")
        for g, leaders in compute.LEADERS.items():
            self.assertEqual(len(leaders), 16 if g in ("gold", "silver", "crystal") else 8, g)
        self.assertEqual(compute.charts([])["deathsByBadge"], [])

    def test_svg(self):
        svg = svgchart.bars([{"label": "<Route & 1>", "count": 3}, {"label": "x" * 50, "count": 0}], 'Deaths "here"')
        self.assertTrue(svg.startswith("<svg") and svg.endswith("</svg>"))
        self.assertIn("&lt;Route &amp; 1&gt;", svg)
        self.assertNotIn("<Route", svg)
        self.assertIn('aria-label="Deaths &quot;here&quot;"', svg)
        self.assertIn("…", svg)
        import xml.dom.minidom
        xml.dom.minidom.parseString(svg)                                     # well-formed
        self.assertIn("Nothing to show yet", svgchart.bars([], "t"))

    def test_svg_narrow_layout(self):
        """The Stats tab on a phone asks for 320 wide: labels get a smaller share and clip sooner, bars stay inside."""
        import re
        items = [{"label": "Victory Road (the long cave)", "count": 4}, {"label": "Route 104", "count": 1}]
        wide = svgchart.bars(items, "t")
        self.assertIn('width="500"', wide)
        self.assertIn('<text x="182" y="41"', wide)                          # the desktop layout is unchanged
        narrow = svgchart.bars(items, "t", width=320)
        self.assertIn('width="320"', narrow)
        self.assertIn("…</text>", narrow)
        self.assertIn("<title>Victory Road (the long cave)</title>", narrow)  # the full name on hover
        for x, w in re.findall(r'<rect x="(\d+)" y="\d+" width="(\d+)"', narrow):
            self.assertLessEqual(int(x) + int(w), 280)                        # room left for the count
        self.assertIn(f'width="{svgchart.MIN_W}"', svgchart.bars(items, width=50))

    def test_svg_without_its_title(self):
        """show_title=False: a page that captions the chart itself (the launcher's Stats tab) doesn't get it twice."""
        items = [{"label": "Route 104", "count": 2}]
        titled, bare = svgchart.bars(items, "Deaths by badge"), svgchart.bars(items, "Deaths by badge", show_title=False)
        self.assertIn(">Deaths by badge</text>", titled)
        self.assertNotIn(">Deaths by badge</text>", bare)
        self.assertIn('aria-label="Deaths by badge"', bare)                 # still named for a screen reader
        self.assertLess(int(bare.split('height="')[1].split('"')[0]), int(titled.split('height="')[1].split('"')[0]))


def custom(n, setup, day, badges=0, level=None, profile="emerald-custom", **kw):
    r = rec(profile, n, "Died", day, badges=badges, level=level, **kw)
    if setup:
        r["setup"] = {"id": setup, "label": {"s1": "Mono Water", "s2": "No items"}.get(setup, setup)}
    return r


class CustomSetups(unittest.TestCase):
    """Custom runs are grouped by the Custom setup they started with, never lumped together (the owner, 2026-12-04)."""

    def rows(self):
        return rows_of(custom(1, "s1", 1, 2, 20, location="Dewford Gym"), custom(2, "s1", 2, 1, 15, location="Route 104"),
                       custom(3, "s2", 3, 5, 40, location="Lavaridge Gym"),
                       custom(4, "s2", 4, 3, 30, profile="emerald-custom@r4k2q", location="Mauville Gym"),
                       custom(5, None, 5, 1, 10), rec("emerald-kaizo", 1, "Died", 1, badges=1, level=12))

    def test_view_names_the_setup(self):
        r = self.rows()[0]
        self.assertEqual((r["group"], r["rulesetName"]), ("emerald-custom:s1", "Custom · Mono Water"))
        self.assertEqual(self.rows()[4]["group"], "emerald-custom")          # no setup: by profile, as before
        self.assertEqual(self.rows()[4]["rulesetName"], "Custom")
        odd = logdata.view({**custom(9, None, 1), "setup": "not a dict"})
        self.assertNotIn("setup", odd)
        kz = logdata.view({**rec("emerald-kaizo", 1, "Died", 1), "setup": {"id": "x", "label": "y"}})
        self.assertNotIn("setup", kz)                                        # only Custom attempts have a setup

    def test_dashboard_groups_and_options(self):
        d = compute.dashboard(self.rows(), now=NOW)
        by = {p["profile"]: p for p in d["byProfile"]}
        self.assertEqual(by["emerald-custom:s1"]["attempts"], 2)
        self.assertEqual(by["emerald-custom:s2"]["attempts"], 2)             # its parallel run counts with it
        self.assertEqual(by["emerald-custom:s2"]["rulesetName"], "Custom · No items")
        self.assertEqual(by["emerald-custom"]["attempts"], 1)
        opts = {o["profile"]: o for o in d["options"]}
        self.assertEqual(set(opts), {"emerald-custom:s1", "emerald-custom:s2", "emerald-custom", "emerald-kaizo"})
        self.assertEqual(opts["emerald-custom:s1"]["setup"]["label"], "Mono Water")
        one = compute.dashboard(self.rows(), profile="emerald-custom:s1", now=NOW)
        self.assertEqual(one["overall"]["attempts"], 2)
        self.assertEqual({x["label"] for x in one["overall"]["charts"]["deathsByLocation"]}, {"Dewford Gym", "Route 104"})
        self.assertEqual(compute.dashboard(self.rows(), ruleset="custom:s2", now=NOW)["overall"]["attempts"], 2)

    def test_records_and_pbs_per_setup(self):
        recs = {g["ruleset"]: g for g in compute.records(self.rows(), game="emerald")}
        self.assertEqual(set(recs), {"custom:s1", "custom:s2", "custom", "kaizo"})
        self.assertEqual(recs["custom:s1"]["records"]["badges"]["value"], 2)
        self.assertEqual(recs["custom:s2"]["records"]["badges"]["value"], 5)
        self.assertEqual(recs["custom:s2"]["rulesetName"], "Custom · No items")
        self.assertEqual([g["ruleset"] for g in compute.records(self.rows(), ruleset="custom:s1")], ["custom:s1"])
        rows = self.rows()
        # s2's first attempt isn't a PB against s1's runs, and s1's second run doesn't beat s1's first
        self.assertEqual(compute.new_pbs(rows, rows[2]), [])
        self.assertEqual(compute.new_pbs(rows, rows[1]), [])
        self.assertEqual(compute.new_pbs(rows, rows[4]), [])                 # no setup: its own group, first attempt

    def test_recap_and_current(self):
        rows = self.rows()
        c = compute.recap(rows, rows[3]["id"], NOW)
        self.assertEqual((c["rank"], c["of"], c["setup"]["label"]), (2, 2, "No items"))
        self.assertEqual(c["lines"][0], "Attempt 4 · Emerald Custom · No items")
        self.assertIn("Run 2 of 2 for this custom setup", c["lines"])
        live = rows_of(custom(1, "s1", 1, 2, 20), custom(2, "s2", 2, 0, 5))
        live[1]["status"] = "Running"
        cur = compute.current(live, None, None, NOW)
        self.assertEqual(cur["run"]["setup"]["id"], "s2")
        self.assertEqual(cur["totals"]["attempts"], 1)                       # s1's run isn't counted with s2
        self.assertEqual(cur["best"]["id"], "emerald-custom#2")              # not s1's further run


class Endpoints(unittest.TestCase):
    def test_records_recap_and_chart(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "attempts.json")
            with open(log, "w", encoding="utf-8") as f:
                json.dump(sample_db(), f)
            srv = ironstats.OverlayServer(ironstats.Stats(log, os.path.join(d, "s.json"), os.path.join(d, "t.json")), port=0)
            url = srv.start()
            try:
                def get(p):
                    with urllib.request.urlopen(url + p, timeout=5) as r:
                        return r.headers.get("Content-Type"), r.read()
                ct, body = get("api/records?game=emerald")
                self.assertEqual([g["game"] for g in json.loads(body)], ["emerald"])
                ct, body = get("api/recap?id=" + urllib.request.quote("emerald-kaizo#2"))
                self.assertEqual(json.loads(body)["attempt"], 2)
                ct, body = get("api/chart/deathsByBadge.svg?game=emerald")
                self.assertTrue(ct.startswith("image/svg+xml"))
                self.assertIn(b"after Roxanne", body)
                self.assertIn(b'width="500"', body)
                self.assertIn(b'width="320"', get("api/chart/deathsByBadge.svg?game=emerald&w=320")[1])
                self.assertIn(b'width="500"', get("api/chart/deathsByBadge.svg?w=99999")[1])
                self.assertIn(b">Deaths by badge</text>", body)
                self.assertNotIn(b">Deaths by badge</text>", get("api/chart/deathsByBadge.svg?game=emerald&title=0")[1])
                for bad in ("api/chart/nope.svg", "api/recap?id=nope"):
                    with self.assertRaises(urllib.error.HTTPError) as e:
                        get(bad)
                    self.assertEqual(e.exception.code, 404)
                    e.exception.close()
                _, page = get("")
                self.assertIn(b"/api/recap", page)
                self.assertIn(b"New PB!", page)
                # Custom runs: the setup label goes on its own cut-off line under "<Game> Custom", on the card and
                # the recap alike, instead of wrapping the title (a label like "Random starters ... + 8 more")
                self.assertEqual(page.count(b"${titleHtml("), 2)
                self.assertIn(b"text-overflow:ellipsis", page)
            finally:
                srv.stop()


class Starters(unittest.TestCase):
    """The Stats tab's Starters panel (2026-12-12): how each starter does, the most picked first."""

    def rows(self):
        return rows_of(
            rec("emerald-kaizo", 1, "Died", 1, badges=1, level=18, starter="Mudkip", milestones=["Leader Roxanne"]),
            rec("emerald-kaizo", 2, "Died", 2, badges=3, level=25, starter="Mudkip"),
            rec("emerald-kaizo", 3, "Reset", 3, badges=0, level=5, starter="Mudkip"),
            rec("emerald-kaizo", 4, "Died", 4, badges=0, level=9, starter="Torchic"),
            rec("emerald-kaizo", 5, "Running", 5, badges=4, level=30, starter="Torchic"),
            rec("crystal-kaizo", 1, "Won", 6, badges=16, level=60, starter="Cyndaquil"),
            rec("emerald-kaizo", 6, "Died", 7, badges=0, level=7, starter=None),
            rec("emerald-kaizo", 7, "Died", 8, badges=0, level=7, starter="  "),
        )

    def test_most_picked_first_with_the_furthest_run(self):
        st = compute.starters(self.rows())
        self.assertEqual([s["name"] for s in st], ["Mudkip", "Torchic", "Cyndaquil"])   # no starter: left out
        mudkip, torchic, cyndaquil = st
        self.assertEqual((mudkip["count"], mudkip["wins"], mudkip["finished"]), (3, 0, 2))
        self.assertEqual(mudkip["best"]["n"], 2)                     # 3 badges beats 1 badge and a big fight
        self.assertEqual((mudkip["bestBadges"], mudkip["bestLevel"]), (3, 25))
        self.assertEqual(mudkip["avgBadges"], 2.0)                   # the reset doesn't count: (1 + 3) / 2
        self.assertEqual(torchic["best"]["n"], 5)                    # a run still going counts for its furthest...
        self.assertEqual((torchic["finished"], torchic["avgBadges"]), (1, 0.0))   # ...not for the average
        self.assertEqual((cyndaquil["wins"], cyndaquil["best"]["status"]), (1, "Won"))

    def test_ties_go_to_the_starter_that_got_further(self):
        rows = rows_of(rec("emerald-kaizo", 1, "Died", 1, badges=1, starter="Ralts"),
                       rec("emerald-kaizo", 2, "Died", 2, badges=2, starter="Wingull"))
        self.assertEqual([s["name"] for s in compute.starters(rows)], ["Wingull", "Ralts"])

    def test_no_finished_run_has_no_average(self):
        st = compute.starters(rows_of(rec("emerald-kaizo", 1, "Running", 1, starter="Treecko")))
        self.assertIsNone(st[0]["avgBadges"])
        self.assertEqual(compute.starters([]), [])

    def test_summary_and_dashboard_carry_it(self):
        self.assertEqual(compute.summarize(self.rows(), NOW)["starters"], compute.starters(self.rows()))
        self.assertLessEqual(len(compute.starters(rows_of(*[rec("emerald-kaizo", n, "Died", 1, starter=f"Mon{n}")
                                                             for n in range(1, 20)]))), compute.TOP_N)

    def test_one_starter_in_any_case_or_accents(self):
        # the Attempt log's starter filter matches the whole name in any case or accents (attempts.started_with), so
        # the panel counts the same way: one row per starter, its spelling the one used most (then the latest)
        rows = rows_of(rec("emerald-kaizo", 1, "Died", 1, starter="Mudkip"), rec("emerald-kaizo", 2, "Died", 2, starter="mudkip "),
                       rec("emerald-kaizo", 3, "Died", 3, starter="Mudkip"), rec("emerald-kaizo", 4, "Died", 4, starter="Flabébé"),
                       rec("emerald-kaizo", 5, "Died", 5, starter="FLABEBE"))
        st = {s["name"]: s["count"] for s in compute.starters(rows)}
        self.assertEqual(st, {"Mudkip": 3, "FLABEBE": 2})
        self.assertEqual(compute.fold(" Flabébé "), compute.fold("flabebe"))


class SameNameCounts(unittest.TestCase):
    def test_causes_and_killers_in_any_case_or_accents(self):
        # the Log tab's "What ends runs" / "Deadliest" bars, counted the way a click on one filters the log (ended_by)
        rows = rows_of(rec("emerald-kaizo", 1, "Died", 1, cause="Crit", killerTrainer="Leader Brawly", killerMon="Makuhita (Lv 19)"),
                       rec("emerald-kaizo", 2, "Died", 2, cause="crit", killerTrainer="LEADER BRAWLY", killerMon="makuhita"),
                       rec("emerald-kaizo", 3, "Died", 3, cause="Crit ", killerTrainer="Leader Brawly", killerMon="Flabébé (Lv 5)"),
                       rec("emerald-kaizo", 4, "Died", 4, cause="Misplay", killerMon="Flabebe"))
        s = compute.summarize(rows, NOW)
        self.assertEqual(s["causes"][:2], [{"name": "Crit", "count": 3}, {"name": "Misplay", "count": 1}])
        self.assertEqual(s["killerTrainers"], [{"name": "Leader Brawly", "count": 3}])
        # a tie between two spellings shows the latest one
        self.assertEqual({k["name"]: k["count"] for k in s["killerPokemon"]}, {"makuhita": 2, "Flabebe": 2})


class OneDay(unittest.TestCase):
    """pbs_between / firsts_between: what a day's recap (the launcher's Day recap) says was new that day."""

    def rows(self):
        return rows_of(rec("emerald-kaizo", 1, "Died", 1, badges=1, level=15, milestones=["Roxanne"]),
                       rec("emerald-kaizo", 2, "Died", 2, badges=2, level=22, milestones=["Roxanne", "Brawly"]),
                       rec("emerald-kaizo@4K2Q", 1, "Died", 2, badges=1, level=25, milestones=["roxanne"]),
                       rec("crystal-kaizo", 1, "Died", 2, badges=1, level=12, milestones=["Falkner"]))

    def test_pbs_of_a_day_against_the_days_before(self):
        rows, day2 = self.rows(), compute.chrono(self.rows())[1]["started"]
        start, end = day2 - 3600, day2 + 20 * 3600
        out = compute.pbs_between(rows, start, end)
        self.assertEqual([(g["game"], g["ruleset"]) for g in out], [("emerald", "kaizo")])   # Crystal: its first day
        recs = {r["id"]: r for r in out[0]["records"]}
        self.assertEqual((recs["furthest"]["previousText"], recs["furthest"]["attempt"]["n"]),
                         ("1 badge · Lv 15", 2))
        self.assertEqual(recs["level"]["text"], "Lv 25")            # the best of the day, from another run of it
        self.assertEqual(compute.pbs_between(rows, 0, start), [])

    def test_bosses_beaten_for_the_first_time(self):
        rows, day2 = self.rows(), compute.chrono(self.rows())[1]["started"]
        firsts = compute.firsts_between(rows, day2 - 3600, day2 + 20 * 3600)
        self.assertEqual([f["name"] for f in firsts], ["Falkner", "Brawly"])   # "roxanne" was beaten the day before


class ArchivedAttempts(unittest.TestCase):
    def test_the_log_reader_leaves_archived_attempts_out(self):
        # "Reset attempts" or archiving a run keeps the attempts with "archived": the launcher's log leaves them out,
        # and so do the stats and the overlay (python -m ironstats too), so their counts agree
        db = {"attempts": {r["id"]: r for r in (rec("emerald-kaizo", 1, "Died", 1, starter="Mudkip"),
                                                  dict(rec("emerald-kaizo", 2, "Died", 2, starter="Mudkip"), archived=NOW),
                                                  rec("emerald-kaizo", 3, "Won", 3, starter="Treecko"))}}
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "attempts.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(db, f)
            self.assertEqual(sorted(r["n"] for r in logdata.AttemptLog(path).load()), [1, 3])
            self.assertEqual(len(logdata.AttemptLog(path, include_archived=True).load()), 3)
            s = ironstats.Stats(path, os.path.join(d, "state.json"), os.path.join(d, "theme.json"), event_paths=[])
            o = s.dashboard()["overall"]
            self.assertEqual(o["attempts"], 2)
            self.assertEqual({x["name"]: x["count"] for x in o["starters"]}, {"Mudkip": 1, "Treecko": 1})


def boss_run(n, status, day, beaten=(), killer=None, badges=None, game="emerald-kaizo", group="Gym", killerGroup=None,
             **kw):
    r = rec(game, n, status, day, badges=len(beaten) if badges is None else badges, level=10 + 5 * len(beaten),
            killerTrainer=killer, **kw)
    if killerGroup:
        r["killerGroup"] = killerGroup
    r["milestones"] = [{"name": m, "group": g, "t": r["started"]} for m, g in
                       ((b if isinstance(b, tuple) else (b, group)) for b in beaten)]
    return logdata.view(r)


class BossRecord(unittest.TestCase):
    """compute.bosses: your record against each big fight, in the order you meet them (2026-12-12)."""

    def rows(self):
        return [boss_run(1, "Died", 1, killer="Leader Roxanne"),
                boss_run(2, "Died", 2, ["Leader Roxanne"], killer="LEADER BRAWLY"),
                boss_run(3, "Died", 3, ["Leader Roxanne"], killer="Leader Brawly"),
                boss_run(4, "Died", 4, ["Leader Roxanne", "Leader Brawly"], killer="Wild Pokemon"),
                boss_run(5, "Died", 5, ["leader roxanne"], killer="Youngster Calvin"),
                boss_run(6, "Reset", 6, ["Leader Roxanne"]),
                boss_run(7, "Running", 7, ["Leader Roxanne"])]

    def test_wins_losses_and_order(self):
        got = [(b["name"], b["group"], b["won"], b["lost"], b["fights"], b["runs"]) for b in compute.bosses(self.rows())]
        self.assertEqual(got, [("Leader Roxanne", "Gym", 6, 1, 7, 7),       # any case counts as one, spelled as most
                               ("Leader Brawly", "Gym", 1, 2, 3, 3)])       # a wild Pokemon or Youngster isn't a boss
        b = compute.bosses(self.rows())
        self.assertEqual(b[1]["winRate"], 0.3333)
        self.assertEqual([x["toughest"] for x in b], [False, True])          # 3 fights, the lowest win rate

    def test_toughest_needs_three_fights_and_a_loss(self):
        rows = self.rows()[:2]                                               # Roxanne 1-1, Brawly 0-1
        self.assertFalse(any(b["toughest"] for b in compute.bosses(rows)))
        rows = [boss_run(n, "Won", n, ["Leader Roxanne"], badges=8) for n in range(1, 5)]
        self.assertFalse(any(b["toughest"] for b in compute.bosses(rows)))   # never lost: nothing to call tough

    def test_a_boss_never_beaten_still_counts(self):
        # deaths to a trainer that starts with Leader / Elite Four / Champion / Rival are big fights even before any
        # run beat them; the tracker's own group (killerGroup) counts too, unless the killer was edited by hand
        rows = [boss_run(1, "Died", 1, killer="Elite Four Sidney", badges=8),
                boss_run(2, "Died", 2, killer="Rival May"),
                boss_run(3, "Died", 3, killer="Pkmn Trainer Wally", killerGroup="Rival"),
                boss_run(4, "Died", 4, killer="Team Aqua Grunt"),
                boss_run(5, "Died", 5, killer="Hiker Mike", killerGroup="Boss", edits={"killerTrainer": "Hiker Mike"})]
        self.assertEqual({b["name"]: (b["group"], b["lost"]) for b in compute.bosses(rows)},
                         {"Elite Four Sidney": ("Elite 4", 1), "Rival May": ("Rival", 1), "Pkmn Trainer Wally": ("Rival", 1)})

    def test_every_fight_counts_and_order_is_where_it_comes_in_a_run(self):
        may = ("Rival May", "Rival")
        rows = [boss_run(1, "Died", 1, [may, "Leader Roxanne", may], killer="Leader Brawly"),
                boss_run(2, "Died", 2, [may, "Leader Roxanne"], killer="Rival May")]
        b = {x["name"]: x for x in compute.bosses(rows)}
        self.assertEqual((b["Rival May"]["won"], b["Rival May"]["lost"], b["Rival May"]["runs"]), (3, 1, 2))
        self.assertEqual([x["name"] for x in compute.bosses(rows)], ["Rival May", "Leader Roxanne", "Leader Brawly"])

    def test_one_game_at_a_time(self):
        rows = self.rows() + [boss_run(1, "Died", 1, ["Leader Falkner"], game="crystal-kaizo")]
        self.assertEqual(compute.bosses(rows), [])
        self.assertEqual(compute.bosses([]), [])

    def test_summary_and_dashboard_carry_it(self):
        rows = self.rows() + [boss_run(1, "Died", 1, ["Leader Falkner"], game="crystal-kaizo")]
        d = compute.dashboard(rows)
        self.assertEqual(d["overall"]["bosses"], [])                         # two games
        per = {p["profile"]: p for p in d["byProfile"]}
        self.assertEqual([b["name"] for b in per["emerald-kaizo"]["bosses"]], ["Leader Roxanne", "Leader Brawly"])
        self.assertEqual([b["name"] for b in per["crystal-kaizo"]["bosses"]], ["Leader Falkner"])


class NextBoss(unittest.TestCase):
    """compute.next_boss: the Play tab's "Up next" line for the run in progress (2026-12-12)."""

    def test_the_next_badge_and_your_record_against_it(self):
        rows = BossRecord().rows()
        n = compute.next_boss(rows, rows[-1])                                # 1 badge: Brawly is next
        self.assertEqual(n, {"label": "Badge 2", "name": "Leader Brawly", "badge": 2, "won": 1, "lost": 2,
                             "fights": 3, "winRate": 0.3333})
        self.assertEqual(compute.current(rows)["nextBoss"], n)

    def test_first_time_and_names_with_symbols(self):
        rows = [boss_run(1, "Running", 1, badges=6)]
        n = compute.next_boss(rows, rows[0])
        self.assertEqual((n["name"], n["badge"], n["fights"], n["winRate"]), ("Tate & Liza", 7, 0, None))
        rows = [boss_run(1, "Died", 1, killer="Leader Tate & Liza", badges=6), boss_run(2, "Running", 2, badges=6)]
        self.assertEqual(compute.next_boss(rows, rows[1])["name"], "Leader Tate & Liza")

    def test_live_badges_and_after_the_last_badge(self):
        e4 = [("Elite Four Sidney", "Elite 4"), ("Elite Four Phoebe", "Elite 4")]
        rows = [boss_run(1, "Died", 1, e4, killer="Elite Four Glacia", badges=8),
                boss_run(2, "Running", 2, e4[:1], badges=7)]
        self.assertEqual(compute.next_boss(rows, rows[1])["name"], "Juan")
        cur = compute.current(rows, live={"profile": "emerald-kaizo", "badges": 8})
        self.assertEqual((cur["nextBoss"]["label"], cur["nextBoss"]["name"]), ("Elite Four", "Elite Four Phoebe"))
        self.assertIsNone(compute.next_boss(rows, rows[0]))                  # not running

    def test_nothing_left_to_name(self):
        rows = [boss_run(1, "Running", 1, badges=8)]
        self.assertIsNone(compute.next_boss(rows, rows[0]))
        self.assertIsNone(compute.current([])["nextBoss"])

    def test_the_overlay_gets_it(self):
        """The stream overlay reads /api/current: it carries nextBoss while a run is going (2026-12-12)."""
        db = {"version": 1, "offsets": {}, "attempts": {}}
        for r in (rec("emerald-kaizo", 1, "Died", 1, 1, killerTrainer="Leader Brawly", milestones=["Leader Roxanne"]),
                  rec("emerald-kaizo", 2, "Running", 2, 1, milestones=["Leader Roxanne"])):
            db["attempts"][r["id"]] = r
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "attempts.json")
            with open(log, "w", encoding="utf-8") as f:
                json.dump(db, f)
            srv = ironstats.OverlayServer(ironstats.Stats(log, os.path.join(d, "s.json"), os.path.join(d, "t.json")), port=0)
            url = srv.start()
            try:
                with urllib.request.urlopen(url + "api/current", timeout=5) as r:
                    n = json.load(r)["nextBoss"]
                self.assertEqual((n["name"], n["won"], n["lost"]), ("Leader Brawly", 0, 1))
                with urllib.request.urlopen(url + "?next=0", timeout=5) as r:
                    self.assertIn(b"function nextHtml(n, r)", r.read())
            finally:
                srv.stop()


class Progress(unittest.TestCase):
    """compute.progress: every attempt that's over, in the order played, for the Stats tab's Progress chart (2026-12-12)."""

    def rows(self):
        plan = [("Died", 0, 9), ("Died", 1, 15), ("Reset", 0, 6), ("Died", 1, 14), ("Died", 3, 27), ("Died", 2, 22),
                ("Running", 4, 30)]
        return rows_of(*(rec("emerald-kaizo", n, st, n, badges=b, level=lv, starter="Mudkip")
                         for n, (st, b, lv) in enumerate(plan, start=1)))

    def test_order_new_bests_and_since(self):
        p = compute.progress(self.rows())
        self.assertEqual([r["n"] for r in p["runs"]], [1, 2, 3, 4, 5, 6])        # a run still going isn't drawn
        self.assertEqual([r["pb"] for r in p["runs"]], [True, True, False, False, True, False])
        self.assertEqual((p["total"], p["cap"], p["pbs"], p["since"]), (6, 8, 3, 1))
        first = p["runs"][0]
        for k in ("id", "status", "badges", "level", "furthest", "starter", "started", "avgBadges", "avgLevel"):
            self.assertIn(k, first)

    def test_new_bests_match_personal_bests(self):
        rows = [r for r in self.rows() if r["status"] != "Running"]
        p = compute.progress(rows)
        self.assertEqual([r["id"] for r in p["runs"] if r["pb"]], [b["id"] for b in compute.personal_bests(rows)])

    def test_moving_average(self):
        p = compute.progress(self.rows(), window=3)
        self.assertEqual([r["avgBadges"] for r in p["runs"]], [0, 0.5, 0.33, 0.67, 1.33, 2])
        self.assertEqual([r["avgLevel"] for r in p["runs"]], [9, 12, 10, 11.7, 15.7, 21])

    def test_the_latest_only_but_bests_count_every_attempt(self):
        p = compute.progress(self.rows(), limit=2)
        self.assertEqual([r["n"] for r in p["runs"]], [5, 6])
        self.assertEqual((p["total"], p["pbs"], p["since"]), (6, 3, 1))
        self.assertEqual([r["pb"] for r in p["runs"]], [True, False])             # #5 beat the 4 before it

    def test_a_win_and_gen_2(self):
        rows = rows_of(rec("crystal-kaizo", 1, "Died", 1, badges=9, level=40), rec("crystal-kaizo", 2, "Won", 2, badges=16, level=70))
        p = compute.progress(rows)
        self.assertEqual((p["cap"], p["since"], [r["pb"] for r in p["runs"]]), (16, 0, [True, True]))

    def test_nothing_over_or_several_games(self):
        self.assertIsNone(compute.progress([]))
        self.assertIsNone(compute.progress(rows_of(rec("emerald-kaizo", 1, "Running", 1, level=5))))
        both = self.rows() + rows_of(rec("crystal-kaizo", 1, "Died", 1, level=5))
        self.assertIsNone(compute.progress(both))

    def test_summary_and_dashboard_carry_it(self):
        rows = self.rows() + rows_of(rec("crystal-kaizo", 1, "Died", 1, level=5))
        d = compute.dashboard(rows)
        self.assertIsNone(d["overall"]["progress"])                             # two games
        per = {x["profile"]: x for x in d["byProfile"]}
        self.assertEqual(per["emerald-kaizo"]["progress"]["total"], 6)
        self.assertEqual(per["crystal-kaizo"]["progress"]["total"], 1)
        self.assertEqual(compute.dashboard(rows, profile="emerald-kaizo")["overall"]["progress"]["pbs"], 3)


class OverlayProgress(unittest.TestCase):
    """compute.overlay_progress: the Progress chart cut down for the stream overlay, in current() (2026-12-14)."""

    def rows(self, plan, profile="emerald-kaizo"):
        recs = []
        for n, (st, b, lv) in enumerate(plan, start=1):
            r = rec(profile, n, st, 1, badges=b, level=lv, starter="Mudkip")
            r["started"] += n * 3600                                         # one an hour, in order
            r["lastSeen"] = r["started"] + 1800
            r["ended"] = None if st == "Running" else r["lastSeen"]
            recs.append(r)
        return rows_of(*recs)

    def test_only_what_a_column_needs(self):
        rows = Progress().rows()
        o = compute.overlay_progress(rows)
        full = compute.progress(rows)
        self.assertEqual({k: o[k] for k in ("total", "cap", "pbs", "since")}, {k: full[k] for k in ("total", "cap", "pbs", "since")})
        self.assertEqual(set(o["runs"][0]), {"n", "status", "badges", "level", "pb", "avgBadges", "avgLevel"})
        self.assertEqual([r["pb"] for r in o["runs"]], [r["pb"] for r in full["runs"]])
        self.assertNotIn("starter", json.dumps(o))                         # nothing a player typed goes on stream here

    def test_the_latest_30(self):
        rows = self.rows([("Died", n // 10, 5 + n) for n in range(45)])
        o = compute.overlay_progress(rows)
        self.assertEqual((compute.OVERLAY_PROGRESS, len(o["runs"]), o["total"]), (30, 30, 45))
        self.assertEqual((o["runs"][0]["n"], o["runs"][-1]["n"]), (16, 45))
        self.assertEqual(len(compute.overlay_progress(rows, limit=10)["runs"]), 10)

    def test_badges_once_a_quarter_earned_one(self):
        early = [("Died", 0, 9)] * 7 + [("Died", 1, 15)]                    # 1 of 8 with a badge: level says more
        self.assertEqual(compute.overlay_progress(self.rows(early))["by"], "level")
        self.assertEqual(compute.overlay_progress(self.rows(early + [("Died", 1, 16)] * 2))["by"], "badges")   # 3 of 10
        self.assertEqual(compute.overlay_progress(self.rows([("Won", 8, 60)] + [("Died", 0, 9)] * 3))["by"], "badges")

    def test_none_like_progress(self):
        self.assertIsNone(compute.overlay_progress([]))
        self.assertIsNone(compute.overlay_progress(self.rows([("Running", 1, 12)])))

    def test_current_carries_the_run_s_game_and_mode_only(self):
        rows = self.rows([("Died", 0, 9), ("Died", 1, 15), ("Running", 1, 18)]) \
            + self.rows([("Died", 3, 30)] * 4, profile="crystal-kaizo")
        cur = compute.current(rows, state={"last": {"game": "emerald", "ruleset": "kaizo"}})
        self.assertEqual((cur["run"]["n"], cur["progress"]["total"], cur["progress"]["cap"]), (3, 2, 8))
        self.assertIsNone(compute.current([])["progress"])
        first = compute.current(self.rows([("Running", 0, 5)]))
        self.assertIsNone(first["progress"])                                 # nothing over yet

    def test_the_overlay_gets_it(self):
        db = {"version": 1, "offsets": {}, "attempts": {}}
        for r in (rec("emerald-kaizo", 1, "Died", 1, 1, level=14), rec("emerald-kaizo", 2, "Reset", 2, level=6),
                  rec("emerald-kaizo", 3, "Running", 3, 2, level=20)):
            db["attempts"][r["id"]] = r
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "attempts.json")
            with open(log, "w", encoding="utf-8") as f:
                json.dump(db, f)
            srv = ironstats.OverlayServer(ironstats.Stats(log, os.path.join(d, "s.json"), os.path.join(d, "t.json")), port=0)
            url = srv.start()
            try:
                with urllib.request.urlopen(url + "api/current", timeout=5) as r:
                    p = json.load(r)["progress"]
                self.assertEqual([(x["n"], x["status"], x["pb"]) for x in p["runs"]], [(1, "Died", True), (2, "Reset", False)])
                self.assertEqual((p["pbs"], p["since"], p["by"]), (1, 1, "badges"))
                with urllib.request.urlopen(url + "?progress=0", timeout=5) as r:
                    self.assertIn(b"function progHtml(p, r, isBest, caption)", r.read())
            finally:
                srv.stop()


def cheer_run(n, status, day, beaten=(), **kw):
    """boss_run with each big fight beaten a minute after the one before it (the celebration goes by when)."""
    r = boss_run(n, status, day, beaten, **kw)
    for i, m in enumerate(r["milestones"]):
        m["t"] = r["started"] + 60 * (i + 1)
    return r


class Milestone(unittest.TestCase):
    """compute.milestone: the latest big fight a running run beat, for the overlay's celebration (2026-12-14)."""

    def test_badge_first_time_and_new_territory(self):
        rows = [cheer_run(1, "Died", 1, ["Leader Roxanne"], killer="Leader Brawly"),
                cheer_run(2, "Died", 2, ["Leader Roxanne"], killer="Leader Brawly"),
                cheer_run(3, "Running", 3, ["Leader Roxanne", "LEADER BRAWLY"])]
        m = compute.milestone(rows, rows[-1])
        self.assertEqual(m, {"id": "emerald-kaizo#3:1", "name": "LEADER BRAWLY", "group": "Gym", "label": "Badge 2",
                             "badge": 2, "t": rows[-1]["started"] + 120, "count": 2, "first": True, "furthest": True,
                             "won": 1, "lost": 2})
        self.assertEqual(compute.current(rows)["milestone"], m)

    def test_a_boss_beaten_before_is_not_a_first(self):
        rows = [cheer_run(1, "Died", 1, ["Leader Roxanne", "Leader Brawly"], killer="Leader Wattson"),
                cheer_run(2, "Running", 2, ["leader roxanne"])]
        m = compute.milestone(rows, rows[-1])
        self.assertEqual((m["label"], m["first"], m["furthest"], m["won"], m["lost"], m["count"]),
                         ("Badge 1", False, False, 2, 0, 1))

    def test_first_attempt_has_firsts_but_nothing_to_be_further_than(self):
        rows = [cheer_run(1, "Running", 1, ["Leader Roxanne"])]
        m = compute.milestone(rows, rows[0])
        self.assertEqual((m["first"], m["furthest"]), (True, False))

    def test_a_rival_twice_and_the_other_labels(self):
        may = ("Rival May", "Rival")
        rows = [cheer_run(1, "Running", 1, [may, "Leader Roxanne", may])]
        m = compute.milestone(rows, rows[0])
        self.assertEqual((m["label"], m["badge"], m["first"], m["won"]), ("Rival", None, False, 2))
        e4 = [("Elite Four Sidney", "Elite 4"), ("Champion Wallace", "Boss"), ("Maxie", "Boss")]
        for upto, label in ((1, "Elite Four"), (2, "Champion"), (3, "Boss")):
            r = cheer_run(2, "Running", 2, e4[:upto], badges=8)
            self.assertEqual(compute.milestone([r], r)["label"], label)

    def test_parallel_runs_share_firsts_but_only_by_when(self):
        # a parallel run (emerald-kaizo@4K2Q) beat Brawly first: not a first here; one that beats him later doesn't count
        other = cheer_run(1, "Died", 1, ["Leader Roxanne", "Leader Brawly"], game="emerald-kaizo@4K2Q",
                          killer="Leader Wattson")
        run = cheer_run(1, "Running", 2, ["Leader Roxanne", "Leader Brawly"])
        self.assertFalse(compute.milestone([other, run], run)["first"])
        later = cheer_run(2, "Died", 4, ["Leader Roxanne", "Leader Brawly"], game="emerald-kaizo@4K2Q",
                          killer="Leader Wattson")
        self.assertTrue(compute.milestone([later, run], run)["first"])
        crystal = cheer_run(1, "Died", 1, ["Leader Falkner", "Leader Bugsy", "Leader Whitney"], game="crystal-kaizo",
                            killer="Leader Morty")
        self.assertEqual(compute.milestone([crystal, run], run)["first"], True)   # another game's runs don't count
        self.assertFalse(compute.milestone([crystal, run], run)["furthest"])      # nor make this run "further"

    def test_nothing_to_celebrate(self):
        self.assertIsNone(compute.milestone([], None))
        r = cheer_run(1, "Running", 1)
        self.assertIsNone(compute.milestone([r], r))                         # no big fight yet
        r = cheer_run(1, "Died", 1, ["Leader Roxanne"], killer="Leader Brawly")
        self.assertIsNone(compute.milestone([r], r))                         # over: the recap card takes it from here
        r = cheer_run(1, "Running", 1, ["Youngster Calvin"], group="Trainer")
        self.assertIsNone(compute.milestone([r], r))                         # not a big fight
        self.assertIsNone(compute.current([])["milestone"])

    def test_the_overlay_gets_it(self):
        db = {"version": 1, "offsets": {}, "attempts": {}}
        a = rec("emerald-kaizo", 1, "Died", 1, 1, killerTrainer="Leader Brawly", milestones=["Leader Roxanne"])
        b = rec("emerald-kaizo", 2, "Running", 2, 2, milestones=["Leader Roxanne", "Leader Brawly"])
        b["milestones"][1]["t"] += 60
        for r in (a, b):
            db["attempts"][r["id"]] = r
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "attempts.json")
            with open(log, "w", encoding="utf-8") as f:
                json.dump(db, f)
            srv = ironstats.OverlayServer(ironstats.Stats(log, os.path.join(d, "s.json"), os.path.join(d, "t.json")), port=0)
            url = srv.start()
            try:
                with urllib.request.urlopen(url + "api/current", timeout=5) as r:
                    m = json.load(r)["milestone"]
                self.assertEqual((m["name"], m["label"], m["first"], m["furthest"], m["won"], m["lost"]),
                                 ("Leader Brawly", "Badge 2", True, True, 1, 1))
                with urllib.request.urlopen(url + "?cheer=0", timeout=5) as r:
                    self.assertIn(b"function cheerHtml(", r.read())
            finally:
                srv.stop()


if __name__ == "__main__":
    unittest.main()


def stream_run(n, status, start, minutes=20, beaten=(), killer=None, profile="emerald-kaizo", group="Gym", **kw):
    """An attempt started at `start` (a timestamp) that lasted `minutes`, its big fights beaten along the way."""
    r = rec(profile, n, status, 1, badges=sum(1 for _ in beaten) if group == "Gym" else 0,
            level=10 + 5 * len(beaten), killerTrainer=killer, **kw)
    r.update(started=start, lastSeen=start + 60 * minutes, ended=None if status == "Running" else start + 60 * minutes)
    r["milestones"] = [{"name": m, "group": group, "t": start + 60 * (i + 1)} for i, m in enumerate(beaten)]
    return logdata.view(r)


class StreamSession(unittest.TestCase):
    """compute.stream_session: the latest stretch of play for the overlay's Stream recap card (?show=stream)."""
    H = 3600

    def history(self):
        """Last week: 5 attempts, the best one 1 badge (Roxanne). Tonight from NOW - 3 h: 4 attempts and one going."""
        old = NOW - 7 * 86400
        rows = [stream_run(i + 1, "Died", old + i * 1800, beaten=["Leader Roxanne"] if i == 2 else (),
                           killer="Leader Roxanne") for i in range(5)]
        t = NOW - 3 * self.H
        rows += [stream_run(6, "Died", t, killer="Leader Roxanne"),
                 stream_run(7, "Died", t + 30 * 60, beaten=["Leader Roxanne"], killer="Leader Brawly"),
                 stream_run(8, "Reset", t + 60 * 60, minutes=5),
                 stream_run(9, "Died", t + 70 * 60, beaten=["Leader Roxanne", "Leader Brawly"], killer="Leader Wattson"),
                 stream_run(10, "Running", t + 120 * 60, minutes=50, beaten=["Leader Roxanne"])]
        return rows

    def test_tonight_only(self):
        s = compute.stream_session(self.history(), now=NOW)
        self.assertEqual((s["start"], s["live"], s["attempts"], s["deaths"], s["wins"], s["resets"]),
                         (NOW - 3 * self.H, True, 5, 3, 0, 1))
        self.assertEqual(s["end"], NOW - 3 * self.H + 170 * 60)              # the run going now was seen last
        self.assertEqual(s["running"]["n"], 10)
        self.assertEqual(s["games"], [{"name": "Emerald Kaizo", "count": 5}])
        self.assertEqual(s["bossWins"], 1 + 2 + 1)
        self.assertEqual(s["best"]["n"], 9)                                  # 2 badges: further than every other
        self.assertEqual([f["name"] for f in s["firsts"]], ["Leader Brawly"])   # Roxanne was beaten last week
        self.assertEqual([(f["n"], f["gameName"]) for f in s["firsts"]], [(9, "Emerald")])
        recs = {x["id"]: x for x in s["pbs"][0]["records"]}
        self.assertEqual((recs["badges"]["text"], recs["badges"]["previousText"], recs["badges"]["attempt"]),
                         ("2", "1", {"id": "emerald-kaizo#9", "n": 9}))
        self.assertEqual(s["killers"], [{"name": "Leader Brawly", "count": 1}, {"name": "Leader Roxanne", "count": 1},
                                        {"name": "Leader Wattson", "count": 1}])

    def test_progress_strip_of_the_stream(self):
        p = compute.stream_session(self.history(), now=NOW)["progress"]
        self.assertEqual([(x["n"], x["status"], x["pb"]) for x in p["runs"]],
                         [(6, "Died", False), (7, "Died", False), (8, "Reset", False), (9, "Died", True)])
        # a new best against every attempt before it (attempt 7 only ties last week's 1 badge), only the stream's
        self.assertEqual((p["total"], p["pbs"], p["cap"], p["by"], p["running"]), (4, 1, 8, "badges", True))

    def test_a_break_of_more_than_two_hours_starts_a_new_stream(self):
        t = NOW - 10 * self.H
        rows = [stream_run(1, "Died", t), stream_run(2, "Died", t + 20 * 60 + 2 * self.H)]   # a break of exactly 2 h
        self.assertEqual(compute.stream_session(rows, now=NOW)["attempts"], 2)
        rows.append(stream_run(3, "Died", t + 40 * 60 + 4 * self.H + 1))                    # 2 h and a second
        s = compute.stream_session(rows, now=NOW)
        self.assertEqual((s["attempts"], s["start"]), (1, rows[2]["started"]))

    def test_a_long_run_bridges_the_gap(self):
        t = NOW - 6 * self.H
        rows = [stream_run(1, "Died", t, minutes=200), stream_run(2, "Died", t + 10 * 60, minutes=5),
                stream_run(3, "Died", t + 4 * self.H)]                       # 3h20 run: 40 min before attempt 3
        self.assertEqual(compute.stream_session(rows, now=NOW)["attempts"], 3)

    def test_last_stream_and_past_midnight(self):
        t = NOW - 30 * self.H                                                 # yesterday, 14:00 to past midnight
        rows = [stream_run(i + 1, "Died", t + i * 3 * 3600 + 0, minutes=170) for i in range(4)]
        s = compute.stream_session(rows, now=NOW)
        self.assertEqual((s["attempts"], s["live"]), (4, False))             # one stream across midnight, over now

    def test_several_games_and_nothing(self):
        t = NOW - self.H
        rows = [stream_run(1, "Died", t, profile="crystal-kaizo"), stream_run(2, "Died", t + 600),
                stream_run(3, "Died", t + 1200), stream_run(4, "Running", t + 1800, profile="crystal-kaizo")]
        s = compute.stream_session(rows, now=NOW)
        self.assertEqual([g["count"] for g in s["games"]], [2, 2])
        self.assertEqual(s["progress"]["group"], "crystal-kaizo")            # a tie: the one played last
        self.assertIsNone(compute.stream_session([], now=NOW))
        self.assertIsNone(compute.stream_session([{"id": "x", "status": "Died"}], now=NOW))

    def test_api_session_with_live_values(self):
        db = {"version": 1, "offsets": {}, "attempts": {}}
        now = __import__("time").time()
        for r in (stream_run(1, "Died", now - 1800, beaten=["Leader Roxanne"]), stream_run(2, "Running", now - 600)):
            db["attempts"][r["id"]] = {k: v for k, v in r.items()}
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "attempts.json")
            with open(log, "w", encoding="utf-8") as f:
                json.dump(db, f)
            stats = ironstats.Stats(log, os.path.join(d, "s.json"), os.path.join(d, "t.json"))
            stats.set_live({"profile": "emerald-kaizo", "n": 2, "badges": 2, "level": 30})
            srv = ironstats.OverlayServer(stats, port=0)
            url = srv.start()
            try:
                with urllib.request.urlopen(url + "api/session", timeout=5) as r:
                    s = json.load(r)
                self.assertEqual((s["attempts"], s["live"], s["running"]["badges"], s["best"]["n"]), (2, True, 2, 2))
                with urllib.request.urlopen(url + "?show=stream", timeout=5) as r:
                    page = r.read()
                self.assertIn(b'fetch("/api/session"', page)
                self.assertIn(b"function streamHtml(s)", page)
            finally:
                srv.stop()
        with tempfile.TemporaryDirectory() as d:                              # no log yet: null, not an error
            srv = ironstats.OverlayServer(ironstats.Stats(os.path.join(d, "a.json"), os.path.join(d, "s.json"),
                                                          os.path.join(d, "t.json")), port=0)
            url = srv.start()
            try:
                with urllib.request.urlopen(url + "api/session", timeout=5) as r:
                    self.assertIsNone(json.load(r))
            finally:
                srv.stop()
