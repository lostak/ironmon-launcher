"""Discord Rich Presence (app/discord.py): opt-in, the player's own Application ID, the local IPC pipe only."""
import io
import json
import os
import struct
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
core = box.core
from app import discord, statslink  # noqa: E402

CID = "123456789012345678"
RUN = {"run": {"status": "Running", "gameName": "Emerald", "rulesetName": "Kaizo", "n": 12, "badges": 3,
               "started": 1796400000}}


class FakePipe:
    """Discord's side: answers every frame with a READY/ok frame."""
    def __init__(self):
        self.frames, self.out, self.closed = [], io.BytesIO(), False

    def write(self, data):
        op, n = struct.unpack("<II", data[:8])
        self.frames.append((op, json.loads(data[8:8 + n])))
        body = json.dumps({"evt": "READY" if op == 0 else None}).encode()
        pos = self.out.tell()
        self.out.seek(0, 2)
        self.out.write(struct.pack("<II", 1, len(body)) + body)
        self.out.seek(pos)

    def read(self, n):
        return self.out.read(n)

    def close(self):
        self.closed = True


class Discord(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: os.path.exists(discord.STORE) and os.remove(discord.STORE))
        discord._close()
        discord._state.update(sent=None, error="", next_try=0.0)

    def test_off_by_default_and_the_id_is_checked(self):
        self.assertFalse(discord.load()["on"])
        with self.assertRaises(ValueError):
            discord.save(True, "")
        with self.assertRaises(ValueError):
            discord.save(True, "my-app")
        self.assertTrue(discord.save(True, " " + CID + " ")["on"])
        self.assertEqual(discord.load()["client_id"], CID)

    def test_activity_text(self):
        with mock.patch.object(core, "bizhawk_running", return_value=True):
            a = discord.activity(RUN)
            self.assertEqual((a["details"], a["state"]), ("Emerald Kaizo", "Attempt 12 · 3 badges"))
            self.assertEqual(a["timestamps"]["start"], 1796400000)
            self.assertIsNone(discord.activity({"run": dict(RUN["run"], status="Died")}))
        with mock.patch.object(core, "bizhawk_running", return_value=False):
            self.assertIsNone(discord.activity(RUN))

    def test_tick_sends_once_then_clears(self):
        discord.save(True, CID)
        pipe = FakePipe()
        opened = []
        real_open = open

        def fake_open(name, *a, **k):
            if str(name).startswith(r"\\.\pipe\discord-ipc-"):
                opened.append(name)
                return pipe
            return real_open(name, *a, **k)
        with mock.patch("builtins.open", fake_open), mock.patch.object(core, "bizhawk_running", return_value=True), \
                mock.patch.object(statslink, "current", return_value=RUN):
            discord.tick(now=100)
            discord.tick(now=105)                       # nothing changed: nothing sent
            self.assertEqual([op for op, _ in pipe.frames], [0, 1])
            self.assertEqual(pipe.frames[0][1], {"v": 1, "client_id": CID})
            self.assertEqual(pipe.frames[1][1]["args"]["activity"]["state"], "Attempt 12 · 3 badges")
            self.assertTrue(discord.status()["connected"])
        with mock.patch("builtins.open", fake_open), mock.patch.object(core, "bizhawk_running", return_value=False):
            discord.tick(now=110)                       # the game closed: presence cleared, pipe closed
        self.assertIsNone(pipe.frames[-1][1]["args"]["activity"])
        self.assertTrue(pipe.closed)

    def test_discord_not_running_waits(self):
        discord.save(True, CID)
        with mock.patch.object(core, "bizhawk_running", return_value=True), \
                mock.patch.object(statslink, "current", return_value=RUN), \
                mock.patch.object(discord, "PIPES", [r"\\.\pipe\no-such-ironmon-test-pipe"]):
            discord.tick(now=100)
            self.assertIn("isn't running", discord.status()["error"])
            self.assertEqual(discord._state["next_try"], 130)


if __name__ == "__main__":
    unittest.main()
