"""The Attempt log and Stats tabs on a narrow window or a phone (2026-12-12).

At 390 px the attempt table was 900 px wide in a sideways-scrolling box (Starter broke as "Wing / l"), Personal bests
squeezed the game names one letter per line and ran past its panel, and the Where runs end charts (500 wide SVGs) shrank
to 8 px text. Now under 720 px each attempt is a card, Personal bests is a card per game and the charts fit the panel;
under 560 px the page asks for the same charts laid out 320 wide. Desktop is pixel-for-pixel the same (screenshots at
800 and 1280 px compared before and after). These checks keep the pieces from being lost in a later edit.

Later the same day: between 720 and 960 px the table still scrolled sideways (it needs about 1060 px), so from 959 px
down each attempt is a wide card (number, result and date down the left, Recap and Edit down the right); the phone card
only rearranges it. "Every game and mode" puts the attempt count on its own line under 960 px instead of breaking it
anywhere, and the Friends leaderboard's code box gets a whole row under 720 px so its hint isn't cut off. From 960 px
the page is pixel-for-pixel the same (screenshots at 390, 800, 940 and 1280 px compared before and after).

Then 960 to 1279 px: the desktop table still needed about 1060 px, so it scrolled sideways with Recap/Edit cut off and
broke names mid-word ("Wingul / l", "Petalbu / rg"). There the Game column goes (the group heading says it), the cause
wraps at its spaces, names break only between words and the start time stays whole ("Dec 7, / 6:46 AM"). From 1280 px
and under 960 px the page is pixel-for-pixel the same (screenshots at 390, 800, 959, 1280, 1440 and 1920 px).

Then 1280 px and up: the wide table still broke "Zigzagoo / n" and "Dec 7, 6:46 / AM" at a column edge. The two
word-boundary rules (names between words, the start time whole) now apply from 960 px up, in a block of their own; the
Game column, the table's minimum width and the cause pill stay as they were from 1280 px. Under 1280 px nothing moved
(screenshots at 390, 800, 959, 960, 1100 and 1279 px compared before and after); at 1280, 1440 and 1920 px a script
found no word or start time split across lines.
"""
import os
import re
import unittest
import urllib.request

import sandbox

box = sandbox.get()


def page():
    with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
        return f.read()


MID = "min-width:960px) and (max-width:1279px"           # the desktop table between 960 and 1279 px
WIDE = "min-width:960px"                                  # the desktop table at any width: word-boundary rules only
WORDS = "#tbl .atbl td.as,#tbl .atbl td.af,#tbl .atbl td.ae{overflow-wrap:break-word}"
WHOLE_TIME = ("#tbl .atbl td.aw .d1{display:none}#tbl .atbl td.aw .d2{display:inline}"
              "#tbl .atbl td.aw .tm{white-space:nowrap}")


def media_blocks(html, width):
    """The rule blocks of every @media(max-width:<width>px), or of @media(<width>) when width is a string."""
    out = []
    query = re.escape(width) if isinstance(width, str) else "max-width:%dpx" % width
    for m in re.finditer(r"@media\(%s\)\{" % query, html):
        depth, i = 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(html[i], 0)
            i += 1
        out.append(html[m.end():i - 1])
    return out


def media(html, width):
    return "\n".join(media_blocks(html, width))


def style(html):
    return html[html.index("<style>"):html.index("</style>")]


class LogCards(unittest.TestCase):
    def row_template(self):
        html = page()
        start = html.index('$("tbl").innerHTML=')
        return html[start:html.index("</tbody></table>`", start)]

    def cells(self):
        row = self.row_template()
        row = row[row.index('<tr class="${r.id===s.best'):]
        return re.findall(r'<td class="(?:num )?(a[a-z])"', row)

    def test_every_cell_has_a_card_place(self):
        self.assertIn('<table class="atbl">', self.row_template())
        cells = self.cells()
        self.assertEqual(cells, ["an", "ag", "aw", "ar", "as", "al", "ab", "af", "ae", "at", "ao", "ax"])
        shared = media(page(), 959)
        for c in set(cells) - {"ag"}:                       # the game is in the group heading above the cards
            self.assertRegex(shared, r"\.%s\{grid-area:%s" % (c, c))
        self.assertRegex(shared, r"\.ag\{display:none")
        for width in (959, 720):                            # the mid-size card and the phone card
            with self.subTest(width=width):
                areas = re.findall(r"grid-template-areas:([^;]+);", media(page(), width))
                self.assertEqual(len(areas), 1)
                self.assertEqual(set(re.findall(r"a[a-z]", areas[0])), set(cells) - {"ag"})

    def test_mid_size_card_lines_up(self):
        rules = media(page(), 959)
        tr = re.search(r"#tbl \.atbl tr\{([^}]+)\}", rules).group(1)
        cols = re.search(r"grid-template-columns:([^;]+);", tr).group(1).split()
        self.assertEqual(len(cols), 6)
        self.assertRegex(cols[-1], r"^\d+px$")               # Recap / Add cause: one width in every card
        self.assertIn('"an as al ab at ax" "ar af af ae ae ax" "aw ao ao ao ao ax"', tr)
        self.assertRegex(rules, r"#tbl \.atbl \.ax\{grid-area:ax;display:flex!important;flex-direction:column")
        phone = media(page(), 720)
        self.assertIn('"an ar aw aw" "as al ab at" "af af ae ae" "ao ao ao ao" "ax ax ax ax"', phone)
        self.assertIn("#tbl .atbl .ax{flex-direction:row;justify-content:flex-end}", phone)

    def test_cards_label_their_values(self):
        row = self.row_template()
        for label in ("Starter", "Lv", "Badges", "Furthest", "Ended by", "Time"):
            self.assertIn(f'data-l="{label}"', row)
        rules = media(page(), 959)
        self.assertIn("td[data-l]::before{content:attr(data-l)", rules)
        self.assertIn("td:empty{display:none}", rules)       # no label over nothing
        self.assertRegex(rules, r"#tbl \.atbl thead\{display:none")
        self.assertRegex(rules, r"#tbl\{overflow:visible")   # no sideways scrolling box from 959 px down

    def test_cause_is_shown_whole(self):
        self.assertIn('<span class="pill" title="${esc(r.cause)}">', self.row_template())   # hover on the desktop table
        self.assertIn("#tbl .atbl .ae .pill{white-space:normal}", media(page(), 959))     # wraps in a card

    def test_the_table_stays_on_a_wide_window(self):
        html = page()
        outside = style(html)
        for width in (959, 720, MID, WIDE):
            for block in media_blocks(outside, width):
                outside = outside.replace(block, "")
        self.assertFalse(re.search(r"\.atbl|\.pbtbl", outside), "card and table rules belong in their media blocks")
        self.assertIn("#tbl table{min-width:900px}", outside)   # the wide table (QA V1) is untouched
        for m in re.finditer(r"@media\(max-width:(\d+)px\)\{", style(html)):
            if int(m.group(1)) >= 960:
                block = media(html, int(m.group(1)))
                self.assertNotRegex(block, r"#tbl|\.atbl|#sProfiles|\.boardrow", "desktop (960 px and up) stays as it was")
        # the only other queries touching the table are 960-1279 px and the word-boundary block from 960 px
        for m in re.finditer(r"@media\(([^{]*)\)\{", style(html)):
            q = m.group(1)
            if q.startswith("max-width:") and q[10:-2].isdigit() or "prefers-" in q:
                continue
            self.assertIn(q, (MID, WIDE), "a new media query: check what it does at 1280 px and up")

    def test_wide_table_only_gets_the_word_boundary_rules(self):
        # 1280 px and up may change in exactly one way: names break between words and the start time stays whole
        blocks = media_blocks(style(page()), WIDE)
        self.assertEqual(len(blocks), 1)
        rules = re.sub(r"/\*.*?\*/", "", blocks[0], flags=re.S)
        self.assertEqual(re.sub(r"\s+", "", rules), re.sub(r"\s+", "", WORDS + WHOLE_TIME),
                         "the 960 px and up block is for the word-boundary rules only")


class MidWidthTable(unittest.TestCase):
    """960-1279 px: the desktop table fits the window instead of scrolling sideways."""

    def setUp(self):
        self.rules = media(page(), MID)

    def test_game_column_goes(self):
        # the rows are always under a "Crystal Survival 6 attempts" heading, so the Game column only repeats it
        self.assertIn("#tbl .atbl th:nth-child(2),#tbl .atbl td.ag{display:none}", self.rules)
        html = page()
        self.assertIn('<th>#</th><th>Game</th><th>Started</th>', html)      # the 2nd header cell is the Game column
        self.assertIn("const groupHead=(r,i)=>i===0||logGroup(rows[i-1])!==logGroup(r)?", html)

    def test_no_sideways_scrolling(self):
        self.assertIn("#tbl table.atbl{min-width:0}", self.rules)
        self.assertIn("#tbl .atbl .ae .pill{white-space:normal}", self.rules)   # the cause was 260 px of nowrap

    def test_only_layout_rules_here(self):
        # the word-boundary rules live in the 960 px and up block, so 1280 px and up gets them too
        self.assertNotIn("overflow-wrap", self.rules)
        self.assertNotIn(".tm", self.rules)

    def test_names_break_only_between_words(self):
        # td{overflow-wrap:anywhere} let a squeezed column break "Wingul / l" (960-1279 px) and "Zigzagoo / n" (1280 px
        # and up); break-word counts whole words as the column's narrowest width, so the table makes room for them
        self.assertIn(WORDS, media(page(), WIDE))

    def test_start_time_stays_whole(self):
        html = page()
        self.assertIn('<td class="num aw">${r.started?`<span class="d1">${fmtDate(r.started)}</span>'
                      '<span class="d2">${dateTime(r.started)}</span>`:""}</td>', html)
        self.assertIn('<span class="tm">', html[html.index("const dateTime="):])
        self.assertIn("#tbl .aw .d2{display:none}", style(html))          # the cards: the plain text, as before
        self.assertIn(WHOLE_TIME, media(html, WIDE))                        # 960 px and up: never "6:46 / AM"


class StatsNarrow(unittest.TestCase):
    def test_personal_bests_become_cards(self):
        html = page()
        self.assertIn('<table class="rectbl pbtbl">', html)
        self.assertIn('<td data-l="${lab[c]}">', html)
        rules = media(html, 720)
        self.assertRegex(rules, r"#sRecords \.pbtbl tr\{display:grid")
        self.assertIn("#sRecords .pbtbl tr:first-child{display:none}", rules)

    def test_charts_fit_the_panel(self):
        html = page()
        # title=0: the page captions each chart itself, so the picture doesn't title it a second time
        self.assertIn('<source media="(max-width:560px)" srcset="/api/chart/${n}.svg?${q?q+"&":""}title=0&w=320">', html)
        self.assertIn(".charts{grid-template-columns:minmax(0,1fr)}", media(html, 720))

    def test_best_run_kpi_gets_a_whole_row(self):
        self.assertIn("#kpis .kpi:nth-child(3){grid-column:1/-1", media(page(), 520))


class NarrowChartSvg(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = f"http://127.0.0.1:{box.start_server()}"

    def svg(self, query=""):
        with urllib.request.urlopen(self.base + "/api/chart/deathsByLocation.svg" + query, timeout=10) as r:
            self.assertEqual(r.status, 200)
            return r.read().decode()

    def width(self, svg):
        return int(re.search(r'<svg[^>]* width="(\d+)"', svg).group(1))

    def test_default_is_the_desktop_chart(self):
        self.assertEqual(self.width(self.svg()), 500)

    def test_phone_asks_for_320(self):
        self.assertEqual(self.width(self.svg("?w=320")), 320)

    def test_bad_widths_are_ignored(self):
        for w in ("10", "5000", "abc", "-320", "320.5"):
            with self.subTest(w=w):
                self.assertEqual(self.width(self.svg("?w=" + w)), 500)

    def test_narrow_layout_keeps_labels_and_bars_inside(self):
        sys_path = os.path.join(box.root, "modules", "stats")
        import sys
        if sys_path not in sys.path:
            sys.path.insert(0, sys_path)
        from ironstats import svgchart
        items = [{"label": "Victory Road (the long cave)", "count": 4}, {"label": "Route 104", "count": 1}]
        wide = svgchart.bars(items, "Deaths by location")
        self.assertIn("Victory Road (the long cave)", wide)    # 500 wide: labels up to 30 characters
        narrow = svgchart.bars(items, "Deaths by location", width=320)
        self.assertEqual(self.width(narrow), 320)
        self.assertNotIn("(the long cave)</text>", narrow)      # clipped sooner...
        self.assertIn("<title>Victory Road (the long cave)</title>", narrow)   # ...with the full name on hover
        for x, w in re.findall(r'<rect x="(\d+)" y="\d+" width="(\d+)"', narrow):
            self.assertLessEqual(int(x) + int(w), 320 - 40)    # bars end before the count
        self.assertEqual(self.width(svgchart.bars(items, width=100)), svgchart.MIN_W)


class StatsSmallBits(unittest.TestCase):
    def test_profile_count_gets_its_own_line(self):
        html = page()
        start = html.index('$("sProfiles").innerHTML=')
        tpl = html[start:html.index("\n", start)]
        # desktop text unchanged: "Emerald Kaizo · 6 attempts" (.pw); under 960 px "6 attempts" on its own line (.pc)
        self.assertIn('</b><span class="pw"> · ${cnt}</span><span class="pc">${cnt}</span>', tpl)
        outside = style(html)
        for block in media_blocks(outside, 959):
            outside = outside.replace(block, "")
        self.assertIn("#sProfiles .pc{display:none}", outside)
        rules = media(html, 959)
        self.assertIn("#sProfiles .pw{display:none}", rules)
        self.assertIn("#sProfiles .pc{display:block", rules)

    def test_friend_code_box_gets_a_whole_row(self):
        html = page()
        self.assertIn('<div class="boardrow"><input id="bName"', html)
        start = html.index('<div class="boardrow">')
        row = html[start:html.index("</div>", start)]
        self.assertNotIn("style=", row)                      # layout in CSS, so a narrow window can change it
        self.assertIn(".boardrow{display:flex;gap:8px;flex-wrap:wrap;align-items:center}", style(html))
        self.assertIn(".boardrow #bCode{flex:1;min-width:220px}", style(html))
        rules = media(html, 720)
        self.assertIn(".boardrow{display:grid;grid-template-columns:minmax(0,1fr) max-content}", rules)
        self.assertIn(".boardrow #bCode{grid-column:1/-1;min-width:0}", rules)


if __name__ == "__main__":
    unittest.main()
