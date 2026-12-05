"""Reads the trackers' event logs (read-only), grouped by attempt, for run replays.

Files (written by the launcher's Gen 3 tracker extension and its Gen 1/2 tracker), one JSON object per line:
  Launcher/data/events/tracker.jsonl   Gen 3: session, status, battle_end, game_over, continued
  Launcher/data/events/gb.jsonl        Gen 1/2 (modules/gen12): session, starter, caught, evolved, level_up, badge,
                                       location, battle_end, boss_defeated, game_over (and status-like fields)
Every event has "type", "t" (unix seconds) and "attempt"; Gen 3 events carry "profile" as the settings-file stem
("LeafGreen Custom", "Emerald Kaizo run-r472j", legacy "RSE Kaizo"), Gen 1/2 ones a profile id or game + ruleset.
An attempt's id in the attempts log is "<profile id>#<n>", e.g. "leafgreen-custom#4", "emerald-kaizo@r472j#2".
"""
import json, os, re, threading

from . import logdata

EVENTS_DIR = os.path.join(logdata.IRONMON_ROOT, "Launcher", "data", "events")
DEFAULT_EVENTS = [os.path.join(EVENTS_DIR, "tracker.jsonl"), os.path.join(EVENTS_DIR, "gb.jsonl")]

LEGACY_PROFILES = {"RSE Kaizo": "emerald-kaizo"}          # Emerald Kaizo kept its pre-launcher file names
_GAME_IDS = {v.lower(): k for k, v in logdata.GAME_NAMES.items()}
_RULESET_IDS = {v.lower(): k for k, v in logdata.RULESET_NAMES.items()}
MAX_LINE = 64 * 1024                                       # a longer line is not an event


def resolve_profile(name):
    """Profile id for an event's "profile": a profile id already, a legacy stem, or "<Game> <Ruleset>[ run-<id>]"."""
    if not isinstance(name, str) or not name:
        return None
    if "-" in name and name.split("-", 1)[0] in logdata.GAME_NAMES:
        return name
    if name in LEGACY_PROFILES:
        return LEGACY_PROFILES[name]
    m = re.match(r"^(.*) run-([a-z0-9]+)$", name)
    if m:
        base = resolve_profile(m.group(1))
        return f"{base}@{m.group(2)}" if base else None
    game, _, rs = name.partition(" ")
    g, r = _GAME_IDS.get(game.lower()), _RULESET_IDS.get(rs.lower())
    return f"{g}-{r}" if g and r else None


def attempt_id(ev, resolve=resolve_profile):
    """"<profile id>#<n>" for an event, or None."""
    n = ev.get("attempt")
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        return None
    pid = resolve(ev.get("profile")) if ev.get("profile") else None
    if not pid and isinstance(ev.get("game"), str) and isinstance(ev.get("ruleset"), str):
        game = ev["game"].lower()
        pid = f"{_GAME_IDS.get(game, game)}-{ev['ruleset']}"
    return f"{pid}#{n}" if pid else None


class EventLog:
    """Reads new lines as the files grow (a shrunk file is read again from the start) and keeps the events
    grouped by attempt id. for_attempt() gives one attempt's events in time order."""

    def __init__(self, paths=None, resolve=resolve_profile):
        self.paths = list(DEFAULT_EVENTS if paths is None else paths)
        self.resolve = resolve
        self._offsets = {}
        self._by_attempt = {}
        self._lock = threading.Lock()

    def _read(self, path):
        try:
            size = os.path.getsize(path)
        except OSError:
            return False
        off = self._offsets.get(path, 0)
        if size < off:                     # rotated or rewritten: start over for every file
            self._offsets, self._by_attempt = {}, {}
            return None
        if size == off:
            return False
        with open(path, "rb") as f:
            f.seek(off)
            chunk = f.read()
        end = chunk.rfind(b"\n") + 1      # whole lines only; a half-written last line waits
        for line in chunk[:end].splitlines():
            if not line.strip() or len(line) > MAX_LINE:
                continue
            try:
                ev = json.loads(line.decode("utf-8", "replace"))
            except ValueError:
                continue
            if not isinstance(ev, dict) or not isinstance(ev.get("type"), str):
                continue
            t = ev.get("t")
            if isinstance(t, bool) or not isinstance(t, (int, float)):
                continue
            key = attempt_id(ev, self.resolve)
            if key:
                self._by_attempt.setdefault(key, []).append(ev)
        self._offsets[path] = off + end
        return True

    def refresh(self):
        with self._lock:
            for _ in range(2):             # a second pass after a reset
                if all(self._read(p) is not None for p in self.paths):
                    break

    def for_attempt(self, rec_id):
        self.refresh()
        with self._lock:
            return sorted(self._by_attempt.get(rec_id, []), key=lambda e: e["t"])

    def by_attempt(self):
        """{attempt id: [events in time order]} for every attempt, read once."""
        self.refresh()
        with self._lock:
            return {k: sorted(v, key=lambda e: e["t"]) for k, v in self._by_attempt.items()}

    def attempts(self):
        self.refresh()
        with self._lock:
            return sorted(self._by_attempt)


CONTINUE_GRACE = 30   # in-game seconds of play after a "Continue" that count as really carrying on


def reconcile(rows, by_attempt):
    """Rows with a death the log lost, put back as deaths. The launcher marks an attempt Running again when the player
    picks Continue on the Tracker's game-over screen, and Reset when the next attempt starts; a run that fainted, was
    "continued" and then abandoned for a new seed without playing on is a death, so it counts as one here:
    status "Died", ended and location at the faint, statusFrom "events". A status the user set by hand is never changed, and a run
    that kept playing after Continue stays as it is."""
    out = []
    for r in rows:
        evs = by_attempt.get(r.get("id")) or []
        if r.get("status") != "Reset" or "status" in (r.get("edits") or {}) or not evs:
            out.append(r)
            continue
        over = [e for e in evs if e["type"] == "game_over" and e.get("result") != "won"]
        if not over:
            out.append(r)
            continue
        last = over[-1]
        at = last.get("playtime") if isinstance(last.get("playtime"), (int, float)) else None
        later = [e.get("playtime") for e in evs if e["t"] > last["t"] and isinstance(e.get("playtime"), (int, float))]
        if at is not None and any(p > at + CONTINUE_GRACE for p in later):
            out.append(r)
            continue
        fixed = {**r, "status": "Died", "ended": int(last["t"]), "statusFrom": "events"}
        if last.get("location") and "location" not in (r.get("edits") or {}):
            fixed["location"] = last["location"]           # where it fainted, not the Pokemon Center after
        out.append(fixed)
    return out
