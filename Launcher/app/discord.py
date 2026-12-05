"""Discord Rich Presence (autopilot, 2026-12-04): opt in, and your Discord profile shows the game, ruleset, attempt
and badges of the run you're playing ("Emerald Kaizo · Attempt 12 · 3 badges").

It talks to the Discord app on this PC over its local IPC pipe (\\\\.\\pipe\\discord-ipc-0..9): nothing goes to any
server from the launcher, and with Discord closed it just waits. Discord needs an Application ID to show presence
under; it's yours to make (discord.com/developers, New Application, name it "Ironmon"), then paste the ID in the Stats
tab. Stored in data/discord.json: {"on": bool, "client_id": "digits"}.
"""
import json
import os
import struct
import threading
import time
import uuid

from . import core

STORE = os.path.join(core.DATA, "discord.json")
PIPES = [r"\\.\pipe\discord-ipc-%d" % i for i in range(10)]
OP_HANDSHAKE, OP_FRAME, OP_CLOSE = 0, 1, 2
_lock = threading.Lock()
_state = {"pipe": None, "sent": None, "error": "", "connected": False, "next_try": 0.0}


def load():
    try:
        with open(STORE, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            return {"on": bool(d.get("on")), "client_id": str(d.get("client_id") or "")}
    except (OSError, ValueError):
        pass
    return {"on": False, "client_id": ""}


def valid_id(cid):
    return cid.isdigit() and 15 <= len(cid) <= 21


def save(on, client_id):
    cid = str(client_id or "").strip()
    if cid and not valid_id(cid):
        raise ValueError("A Discord Application ID is 17 to 20 digits (Developer Portal, your app, General Information).")
    if on and not cid:
        raise ValueError("Paste your Discord Application ID first.")
    with _lock:
        os.makedirs(core.DATA, exist_ok=True)
        tmp = STORE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"on": bool(on), "client_id": cid}, f)
        os.replace(tmp, STORE)
        _close()
        _state.update(sent=None, error="", next_try=0.0)
    return status()


def status():
    d = load()
    return {**d, "connected": _state["connected"], "error": _state["error"], "showing": _state["sent"]}


# ---------------------------------------------------------------- what to show
def activity(cur):
    """The presence for statslink.current(): None when nothing is being played."""
    run = (cur or {}).get("run") or {}
    if not run or run.get("status") != "Running" or not core.bizhawk_running():
        return None
    title = " ".join(x for x in (run.get("gameName"), run.get("rulesetName")) if x) or "Ironmon"
    bits = [f"Attempt {run['n']}" if run.get("n") else "", f"{run['badges']} badge{'s' if run['badges'] != 1 else ''}"
            if isinstance(run.get("badges"), int) else ""]
    act = {"details": title[:128], "state": " · ".join(b for b in bits if b)[:128] or "Playing",
           "assets": {"large_image": "ironmon", "large_text": "Ironmon Launcher"}}
    if run.get("started"):
        act["timestamps"] = {"start": int(run["started"])}
    return act


# ---------------------------------------------------------------- the IPC pipe
def _frame(op, payload):
    data = json.dumps(payload).encode("utf-8")
    return struct.pack("<II", op, len(data)) + data


def _read(pipe):
    head = pipe.read(8)
    if len(head) < 8:
        raise OSError("Discord closed the connection")
    op, n = struct.unpack("<II", head)
    body = pipe.read(n)
    return op, json.loads(body.decode("utf-8") or "{}")


def _close():
    p = _state["pipe"]
    _state["pipe"], _state["connected"] = None, False
    if p:
        try:
            p.close()
        except OSError:
            pass


def _connect(cid):
    for name in PIPES:
        try:
            p = open(name, "r+b", buffering=0)
        except OSError:
            continue
        try:
            p.write(_frame(OP_HANDSHAKE, {"v": 1, "client_id": cid}))
            op, msg = _read(p)
            if op == OP_CLOSE or msg.get("evt") == "ERROR":
                p.close()
                raise OSError((msg.get("data") or {}).get("message") or msg.get("message") or "Discord refused the ID")
            _state["pipe"], _state["connected"] = p, True
            return p
        except (OSError, ValueError, struct.error):
            try:
                p.close()
            except OSError:
                pass
            raise
    raise OSError("Discord isn't running")


def _send(act, cid):
    p = _state["pipe"] or _connect(cid)
    p.write(_frame(OP_FRAME, {"cmd": "SET_ACTIVITY", "args": {"pid": os.getpid(), "activity": act},
                              "nonce": str(uuid.uuid4())}))
    op, msg = _read(p)
    if msg.get("evt") == "ERROR":
        raise OSError((msg.get("data") or {}).get("message") or "Discord refused the presence")


def tick(now=None):
    """Called every few seconds (host.every_few_seconds): sends the presence when it changes; clears it when the run
    stops or the option goes off. A failure (Discord closed) waits 30 s before the next try."""
    now = time.time() if now is None else now
    d = load()
    want = None
    if d["on"] and valid_id(d["client_id"]):
        from . import statslink
        try:
            want = activity(statslink.current())
        except Exception:
            want = None
    with _lock:
        if want == _state["sent"] or now < _state["next_try"]:
            return
        if want is None and not _state["pipe"]:
            _state["sent"] = None
            return
        try:
            _send(want, d["client_id"])
            _state.update(sent=want, error="")
            if want is None:
                _close()
        except (OSError, ValueError, struct.error) as e:
            _close()
            _state.update(error=str(e), next_try=now + 30)
