"""The Gen 1/2 tracker's side panel (modules/gen12, 2026-12-04) widens BizHawk's picture by 150 px: the game frame
must size to game + panel, and follow the panel when it comes or goes."""
import os
import unittest

import sandbox

if not sandbox.HAS_TK:
    raise unittest.SkipTest("needs tkinter (the launcher's Windows UI)")

box = sandbox.get()
core = box.core
from app import host  # noqa: E402


class Fake:
    gb_panel_width = host.Host.gb_panel_width
    picture_shape = host.Host.picture_shape


class GbPanel(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(core.DATA, "gen12", "panel.txt")
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.addCleanup(lambda: os.path.exists(self.path) and os.remove(self.path))

    def shape(self, f):
        with unittest.mock.patch.object(host.w, "_text", lambda h: "Pokemon Crystal [Gameboy Color] - BizHawk"):
            return f.picture_shape(1)

    def test_panel_widens_the_picture(self):
        f = Fake()
        self.assertEqual(self.shape(f), (10 / 9, 10 / 9))   # no panel yet
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("G12P|1|150|144|202020|ffffff\nT|2|2|ffffff|Lv 12\n")
        os.utime(self.path, (1, 1))
        self.assertEqual(self.shape(f), ((160 + 150) / 144, 10 / 9))
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("junk\n")
        os.utime(self.path, (2, 2))
        self.assertEqual(f.gb_panel_width(), 0)


import unittest.mock  # noqa: E402

if __name__ == "__main__":
    unittest.main()
