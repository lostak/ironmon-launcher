"""The Help tab: /api/help (docs/index.json) and /api/help/page/<id> (docs/pages/*.md).

Runs the real server (sandbox copy) on a free port. The sandbox copies docs/ like the build and the
updater do, so a missing docs folder or a broken page link shows up here instead of as a silent 404.
"""
import json
import os
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

import sandbox

box = sandbox.get()
core, server = box.core, box.server


class Help(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = f"http://127.0.0.1:{box.start_server()}"

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def index(self):
        status, body = self.get("/api/help")
        self.assertEqual(status, 200, body)
        return body

    def test_docs_live_in_the_install_root(self):
        self.assertEqual(os.path.realpath(server.DOCS_DIR), os.path.realpath(os.path.join(core.ROOT, "docs")))
        self.assertTrue(os.path.isfile(os.path.join(server.DOCS_DIR, "index.json")))
        from app import updater
        self.assertIn("docs", updater.APP_DIRS)          # updates replace docs/ along with the code

    def test_index_answers(self):
        idx = self.index()
        self.assertIn(idx["start"], idx["pages"])
        self.assertGreater(len(idx["pages"]), 5)

    def test_every_page_loads(self):
        for pid in self.index()["pages"]:
            with self.subTest(page=pid):
                status, body = self.get("/api/help/page/" + urllib.parse.quote(pid))
                self.assertEqual(status, 200)
                self.assertGreater(len(body["text"].strip()), 50)

    def test_sections_and_contexts_point_at_real_pages(self):
        idx = self.index()
        for s in idx["sections"]:
            for pid in s["pages"]:
                self.assertIn(pid, idx["pages"], f"section {s.get('id')!r}")
        for ctx, target in idx["contexts"].items():
            self.assertIn(target.split("#")[0], idx["pages"], f"context {ctx!r}")

    def test_unknown_or_escaping_page_is_404(self):
        for pid in ("no-such-page", "../README", "..%2F..%2FLauncher%2Fapp%2Fserver.py", "%2Fetc%2Fpasswd"):
            with self.subTest(page=pid):
                status, body = self.get("/api/help/page/" + pid)
                self.assertEqual(status, 404)
                self.assertIsNone(body["text"])

    def test_without_docs_it_says_so(self):
        with tempfile.TemporaryDirectory() as empty, mock.patch.object(server, "DOCS_DIR", empty):
            status, body = self.get("/api/help")
            self.assertEqual(status, 404)
            self.assertIn("not installed", body["error"])
            self.assertEqual(self.get("/api/help/page/getting-started")[0], 404)


if __name__ == "__main__":
    unittest.main()
