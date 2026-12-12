"""Stream mode (the owner, 2026-12-04, idea #6): one switch that gets the launcher ready for OBS.

On: the stream overlay starts (modules/stats' OverlayServer, a Browser Source), the launcher's page hides personal
folder paths (C:\\Users\\<name>\\... becomes ~\\...), and plain-text counters are kept up to date for OBS Text
sources: data/stream/attempt.txt, deaths.txt, best.txt, run.txt and next.txt (the run's next big fight and your
record against it, empty with no run going). Stays on across restarts until turned off.
"""
import json
import os
import threading

from . import core, statslink

STORE = os.path.join(core.DATA, "stream.json")
FOLDER = os.path.join(core.DATA, "stream")
_lock = threading.Lock()
_last = {}


def load():
    try:
        with open(STORE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def is_on():
    return bool(load().get("on"))


def home():
    return os.path.expanduser("~")


def mask(text):
    """A path with the user's home folder (their name) swapped for ~."""
    h = home()
    return str(text).replace(h, "~").replace(h.replace("\\", "/"), "~") if text else text


def status():
    ov = statslink.overlay_status()
    url = (ov.get("url") or "http://127.0.0.1:47920/").rstrip("/") + "/"
    return {"on": is_on(), "overlay": ov, "home": home(),
            "urls": {"card": url + "?bg=transparent", "bar": url + "?layout=bar&bg=transparent"},
            "files": {k: os.path.join(FOLDER, k + ".txt") for k in ("attempt", "deaths", "best", "run", "next")},
            "folder": FOLDER}


def set_on(on):
    with _lock:
        os.makedirs(core.DATA, exist_ok=True)
        tmp = STORE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"on": bool(on)}, f)
        os.replace(tmp, STORE)
    statslink.set_overlay(bool(on))
    if on:
        _last.clear()
        tick()
    return status()


def restore():
    """At startup: stream mode left on last time comes back on (the overlay with it)."""
    if is_on():
        try:
            statslink.set_overlay(True)
            tick()
        except Exception:
            core.note_error("stream.restore")


def up_next(n):
    """The overlay's Up next as one line for an OBS Text source: "Up next: Leader Brawly, 13-5 (72%)",
    "Up next: Tate & Liza, first time", or "" when no run is going or there's no boss left to name (compute.next_boss).
    Plain ASCII, so any font OBS picks shows it."""
    if not isinstance(n, dict) or not n.get("name"):
        return ""
    if n.get("fights"):
        return f"Up next: {n['name']}, {n.get('won', 0)}-{n.get('lost', 0)} ({round(100 * (n.get('winRate') or 0))}%)"
    return f"Up next: {n['name']}, first time"


def counters(cur):
    run = (cur or {}).get("run") or {}
    best = (cur or {}).get("best") or {}
    totals = (cur or {}).get("totals") or {}

    def where(b):
        if not b:
            return "None yet"
        if b.get("status") == "Won":
            return "Won!"
        return b.get("furthest") or (f"{b['badges']} badges" if b.get("badges") else "Early game")
    return {
        "attempt": f"Attempt {run.get('n') or cur.get('attempt') or 0}" if cur else "Attempt 0",
        "deaths": f"Deaths {totals.get('deaths', 0)}",
        "best": f"Best: {where(best)}",
        "run": " ".join(x for x in (run.get("gameName"), run.get("rulesetName")) if x) or "",
        "next": up_next((cur or {}).get("nextBoss")) if run.get("status") == "Running" else "",
    }


def tick():
    """Rewrites the OBS text files when the numbers change (a few times a minute at most)."""
    if not is_on():
        return
    try:
        cur = statslink.current()
    except Exception:
        cur = None
    vals = counters(cur)
    if vals == _last:
        return
    os.makedirs(FOLDER, exist_ok=True)
    for k, v in vals.items():
        core.write_text_atomic(os.path.join(FOLDER, k + ".txt"), v)
    _last.clear()
    _last.update(vals)
