"""The Attempt log and Stats tabs on a narrow window or a phone (2026-12-12).

At 390 px the attempt table was 900 px wide in a sideways-scrolling box (Starter broke as "Wing / l"), Personal bests
squeezed the game names one letter per line and ran past its panel, and the Where runs end charts (500 wide SVGs) shrank
to 8 px text. Now under 720 px each attempt is a card, Personal bests is a card per game and the charts fit the panel;
under 560 px the page asks for the same charts laid out 320 wide. Desktop is pixel-for-pixel the same (screenshots at
800 and 1280 px compared before and after). These checks keep the pieces from being lost in a later edit.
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


def media_blocks(html, width):
    """The rule blocks of every @media(max-width:<width>px)."""
    out = []
    for m in re.finditer(r"@media\(max-width:%dpx\)\{" % width, html):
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

    def test_every_cell_has_a_card_place(self):
        tpl = self.row_template()
        self.assertIn('<table class="atbl">', tpl)
        row = tpl[tpl.index('<tr class="${r.id===s.best'):]
        cells = re.findall(r'<td class="(?:num )?(a[a-z])"', row)
        self.assertEqual(cells, ["an", "ag", "aw", "ar", "as", "al", "ab", "af", "ae", "at", "ao", "ax"])
        rules = media(page(), 720)
        areas = re.search(r"grid-template-areas:([^;]+);", rules).group(1)
        for c in set(cells) - {"ag"}:                       # the game is in the group heading above the cards
            self.assertIn(c, areas)
            self.assertRegex(rules, r"\.%s\{grid-area:%s" % (c, c))
        self.assertRegex(rules, r"\.ag\{display:none")

    def test_cards_label_their_values(self):
        row = self.row_template()
        for label in ("Starter", "Lv", "Badges", "Furthest", "Ended by", "Time"):
            self.assertIn(f'data-l="{label}"', row)
        rules = media(page(), 720)
        self.assertIn("td[data-l]::before{content:attr(data-l)", rules)
        self.assertIn("td:empty{display:none}", rules)       # no label over nothing
        self.assertRegex(rules, r"#tbl \.atbl thead\{display:none")
        self.assertRegex(rules, r"#tbl\{overflow:visible")   # no sideways scrolling box

    def test_the_table_stays_on_a_wide_window(self):
        outside = style(page())
        for block in media_blocks(outside, 720):
            outside = outside.replace(block, "")
        self.assertFalse(re.search(r"\.atbl|\.pbtbl", outside), "card rules belong under 720 px only")
        self.assertIn("#tbl table{min-width:900px}", outside)   # the wide table (QA V1) is untouched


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
        self.assertIn('<source media="(max-width:560px)" srcset="/api/chart/${n}.svg?${q?q+"&":""}w=320">', html)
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


if __name__ == "__main__":
    unittest.main()
