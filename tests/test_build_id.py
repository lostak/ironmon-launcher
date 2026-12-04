"""QA U1: the server serves the page it started with, and says when an update on disk is waiting for a restart."""
import http.client
import json
import os
import time
import unittest

import sandbox

box = sandbox.get()


class BuildId(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = box.start_server()

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", path)
        r = c.getresponse()
        out = r.read()
        c.close()
        return out

    def test_page_and_server_agree_and_updates_wait(self):
        server = box.server
        page = self.get("/")
        self.assertIn(f'PAGE_BUILD="{server.BUILD}"'.encode(), page)
        ping = json.loads(self.get("/api/ping"))
        self.assertEqual((ping["build"], ping["updateWaiting"]), (server.BUILD, False))
        ui = os.path.join(server.UI_DIR, "index.html")
        original = open(ui, "rb").read()
        try:
            with open(ui, "ab") as f:
                f.write(b"<!-- a newer page -->")
            future = time.time() + 5
            os.utime(ui, (future, future))
            server._disk_build["t"] = 0
            self.assertTrue(json.loads(self.get("/api/ping"))["updateWaiting"])
            self.assertEqual(self.get("/"), page)   # still the page it started with
        finally:
            with open(ui, "wb") as f:
                f.write(original)
            server._disk_build["t"] = 0


if __name__ == "__main__":
    unittest.main()
