"""The Play tab's Getting started card (core.setup_checks) for first-time players, and the page's accessibility bits."""
import os
import unittest

import sandbox

box = sandbox.get()
core = box.core


class Setup(unittest.TestCase):
    def setUp(self):
        box.reset_log()

    def test_steps(self):
        d = core.setup_checks()
        ids = [s["id"] for s in d["steps"]]
        self.assertEqual(ids, ["bizhawk", "tracker", "randomizer", "rom", "play"])
        st = {s["id"]: s for s in d["steps"]}
        self.assertFalse(st["bizhawk"]["done"])                  # the sandbox has no BizHawk
        self.assertFalse(st["play"]["done"])                     # an empty log
        self.assertEqual(st["rom"]["done"], box.has_emerald)
        self.assertEqual(st["rom"]["folder"], core.ROMS)
        self.assertIn("never downloads", st["rom"]["fix"])
        self.assertFalse(d["done"])
        os.makedirs(core.BIZHAWK, exist_ok=True)
        with open(core.EMUHAWK, "wb"):
            pass
        self.addCleanup(os.remove, core.EMUHAWK)
        self.assertTrue({s["id"]: s for s in core.setup_checks()["steps"]}["bizhawk"]["done"])

    def test_page_respects_reduced_motion(self):
        with open(os.path.join(os.path.dirname(core.__file__), "..", "ui", "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("prefers-reduced-motion:reduce", html)
        self.assertIn(".visually-hidden{", html)
        self.assertIn('id="setupBox"', html)
        self.assertIn('data-f="morechips"', html)   # the log's run filters fold past 8 (2026-12-05)


if __name__ == "__main__":
    unittest.main()
