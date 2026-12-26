"""The overlay's port is held by another program (2026-12-26: turning stream mode on then said "Something went wrong" while
it was saved as on). Real sockets and the real server."""
import json
import socket
import unittest
import urllib.request

import sandbox

box = sandbox.get()
from app import statslink, stream  # noqa: E402
statslink.stats()
import ironstats  # noqa: E402  (stats() puts modules/stats on the path)


class PortTaken(unittest.TestCase):
    def setUp(self):
        self.port = box.start_server()
        statslink.set_overlay(False)
        self.addCleanup(lambda: stream.set_on(False))
        self.other = socket.socket()
        self.addCleanup(self.other.close)
        self.other.bind(("127.0.0.1", 0))
        self.other.listen()
        taken, start = self.other.getsockname()[1], ironstats.OverlayServer.__init__
        def on_taken(this, stats=None, port=None, host="127.0.0.1"):
            start(this, stats, taken, host)
        ironstats.OverlayServer.__init__ = on_taken
        self.addCleanup(setattr, ironstats.OverlayServer, "__init__", start)
        self.taken = taken

    def post(self, path, on):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/{path}", data=json.dumps({"on": on}).encode(),
                                   headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=10) as a:
            return a.status, json.loads(a.read())

    def test_stream_mode_still_hides_paths_and_says_why_there_is_no_overlay(self):
        code, st = self.post("stream", True)
        self.assertEqual((code, st["on"], st["overlay"]["on"]), (200, True, False))
        self.assertIn(f"another program on this PC is using its address (port {self.taken})", st["overlay"]["error"])
        self.other.close()
        _, st = self.post("stream", True)      # the other program is gone: trying again works
        self.assertEqual((st["overlay"]["on"], "error" in st["overlay"]), (True, False))
        _, st = self.post("stream", False)
        self.assertEqual((st["on"], st["overlay"]["on"]), (False, False))

    def test_the_overlay_button_says_it_too(self):
        code, o = self.post("overlay", True)
        self.assertEqual((code, o["on"]), (200, False))
        self.assertIn("The overlay can't start", o["error"])

    def test_a_start_with_stream_mode_on_goes_on_without_it(self):
        self.post("stream", True)
        stream.restore()
        self.assertTrue(stream.is_on())
        self.assertFalse(statslink.overlay_status()["on"])


if __name__ == "__main__":
    unittest.main()
