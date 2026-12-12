"""The top bar on a narrow window or a phone (2026-12-12): at 390 px the seven buttons were squeezed to 28 px each,
their labels ran into one another and the page scrolled sideways.

Now the name and Stream mode share the first row and the tabs get a full-width row that scrolls sideways, fades at an
edge with more tabs past it and keeps the open tab in view. Desktop keeps one row. Checked by screenshot at 390, 800
and 1280 px; these checks keep the pieces from being lost in a later edit.
"""
import os
import re
import unittest

import sandbox

box = sandbox.get()


def page():
    with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
        return f.read()


class NarrowHeader(unittest.TestCase):
    def test_stream_mode_is_not_one_of_the_tabs(self):
        html = page()
        nav = re.search(r"<nav[^>]*>(.*?)</nav>", html, re.S)
        self.assertIsNotNone(nav)
        self.assertIn('id="tabs"', nav.group(0))
        self.assertNotIn("streamBtn", nav.group(1))      # a toggle, not a tab: it stays on screen when the tabs scroll
        header = html[html.index("<header>"):html.index("</header>")]
        self.assertIn('id="streamBtn"', header)
        for t in ("Play", "Log", "Stats", "Dex", "Mods", "Help"):
            self.assertIn(f'id="tab{t}"', nav.group(1))

    def test_tabs_scroll_sideways_when_narrow(self):
        html = page()
        m = re.search(r"@media\(max-width:940px\)\{(.*?)\n\}", html, re.S)
        self.assertIsNotNone(m, "the narrow-window header rules are missing")
        rules = m.group(1)
        self.assertIn("flex-wrap:wrap", rules)
        self.assertRegex(rules, r"nav\{[^}]*overflow-x:auto")
        self.assertRegex(rules, r"nav button\{[^}]*white-space:nowrap")
        self.assertIn("nav.more-r", rules)

    def test_open_tab_is_kept_in_view(self):
        html = page()
        fn = html[html.index("function tab(name"):]
        fn = fn[:fn.index("\n$(")]
        self.assertIn("showActiveTab()", fn)
        self.assertIn('aria-current', fn)
        self.assertIn("function showActiveTab()", html)
        self.assertIn('$("tabs").addEventListener("scroll",navEdges', html)


if __name__ == "__main__":
    unittest.main()
