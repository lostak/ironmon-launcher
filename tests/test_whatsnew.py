"""The "New since you last played" card (app/whatsnew.py): shown once, newest only on a fresh install."""
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
core = box.core
from app import whatsnew  # noqa: E402


class WhatsNew(unittest.TestCase):
    def setUp(self):
        s = core.state()
        s.pop("whatsnewSeen", None)
        core.save_state(s)

    def test_fresh_install_sees_only_the_newest_then_nothing(self):
        mock.patch.object(whatsnew, "_never_played", lambda: False).start()   # a player updating, with attempts logged
        self.addCleanup(mock.patch.stopall)
        self.assertEqual([e["id"] for e in whatsnew.unseen()], [whatsnew.ENTRIES[0]["id"]])
        whatsnew.mark_seen(whatsnew.ENTRIES[0]["id"])
        self.assertEqual(whatsnew.unseen(), [])

    def test_an_update_shows_every_entry_since_the_last_seen(self):
        entries = [{"id": "c", "title": "", "items": []}, {"id": "b", "title": "", "items": []},
                   {"id": "a", "title": "", "items": []}]
        with mock.patch.object(whatsnew, "ENTRIES", entries):
            whatsnew.mark_seen("a")
            self.assertEqual([e["id"] for e in whatsnew.unseen()], ["c", "b"])
            whatsnew.mark_seen("nonsense")   # an unknown id marks everything seen
            self.assertEqual(whatsnew.unseen(), [])

    def test_entries_are_well_formed(self):
        tabs = {"play", "log", "stats", "dex", "mods", "help"}
        ids = [e["id"] for e in whatsnew.ENTRIES]
        self.assertEqual(len(ids), len(set(ids)))
        for e in whatsnew.ENTRIES:
            self.assertTrue(e["items"])
            for i in e["items"]:
                self.assertTrue(i["title"] and i["text"])
                self.assertIn(i.get("tab", "play"), tabs)


if __name__ == "__main__":
    unittest.main()
