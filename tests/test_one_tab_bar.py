"""One tab bar (2026-12-08): starting the launcher a second time while it was still opening made a plain launcher page,
and the Ironmon window docked that one. Its own tab row showed under the window's, and the window's tabs did nothing.

Now the page asks the server whether the Ironmon window is running (/api/nav?seq=-1 -> "hosted") and follows its
tab bar even without ?embedded, and a second start waits for the window instead of opening another page.
"""
import json
import os
import unittest
import urllib.request

import sandbox

box = sandbox.get()


class OneTabBar(unittest.TestCase):
    def nav(self):
        port = box.start_server()
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/nav?seq=-1", timeout=5) as r:
            return json.load(r)

    def test_server_says_when_the_window_is_running(self):
        from app import server
        try:
            server.HOSTED["on"] = False
            self.assertFalse(self.nav()["hosted"])
            server.HOSTED["on"] = True
            self.assertTrue(self.nav()["hosted"])
        finally:
            server.HOSTED["on"] = False

    def test_page_follows_the_window_without_embedded(self):
        with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn("function becomeEmbedded()", page)
        self.assertIn("j.hosted&&!EMBEDDED)becomeEmbedded()", page)

    def test_second_start_never_opens_a_page_beside_the_window(self):
        with open(os.path.join(box.root, "Launcher", "ironmon_launcher.pyw"), encoding="utf-8") as f:
            src = f.read()
        block = src[src.index("if port_in_use():"):src.index("core.ensure_rom_folders()")]
        self.assertIn("time.sleep(0.5)", block)          # waits for the window
        self.assertIn('get("hosted")', block)            # and opens a page only for a copy with no window


if __name__ == "__main__":
    unittest.main()
