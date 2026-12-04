"""Session timer and daily goals (the owner, 2026-12-04, idea #4).

Play time is counted while BizHawk is open, per day, and as a "session": play with no break longer than
SESSION_GAP. A goal is one nudge for today, like "beat Roxanne" or "reach 3 badges"; it's ticked off from the
attempt log on its own. Stored in data/session.json:
  {"days": {"YYYY-MM-DD": seconds}, "session": {"start": t, "last": t, "seconds": s},
   "goal": {"date": "YYYY-MM-DD", "kind": ..., "target": ..., "text": ..., "set": t, "done": t or None}}
"""
import json
import os
import threading
import time

from . import core

STORE = os.path.join(core.DATA, "session.json")
SESSION_GAP = 30 * 60   # a longer break starts a new session
MAX_STEP = 60           # a tick later than this (sleep, a hang) doesn't count as play
KEEP_DAYS = 400
KINDS = {
    "badges": "Reach {target} badges",
    "beat": "Beat {target}",
    "attempts": "Play {target} attempts",
    "minutes": "Play {target} minutes",
    "text": "{target}",
}
_lock = threading.RLock()
_last_tick = [None]


def today(t=None):
    return time.strftime("%Y-%m-%d", time.localtime(t if t is not None else time.time()))


def load():
    with _lock:
        try:
            with open(STORE, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                d.setdefault("days", {})
                return d
        except (OSError, ValueError):
            pass
        return {"days": {}, "session": None, "goal": None}


def _save(d):
    with _lock:
        if len(d["days"]) > KEEP_DAYS:
            for k in sorted(d["days"])[:-KEEP_DAYS]:
                del d["days"][k]
        os.makedirs(os.path.dirname(STORE), exist_ok=True)
        tmp = STORE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, STORE)


def tick(playing, now=None):
    """Called every few seconds with whether a game is open. Adds the time since the last tick to today and
    to the session. Returns the stored data."""
    now = time.time() if now is None else now
    with _lock:
        prev, _last_tick[0] = _last_tick[0], (now if playing else None)
        if not playing or prev is None:
            return load()
        step = now - prev
        if step <= 0 or step > MAX_STEP:
            return load()
        d = load()
        day = today(now)
        d["days"][day] = round(d["days"].get(day, 0) + step, 1)
        s = d.get("session")
        if not s or now - s.get("last", 0) > SESSION_GAP + step:
            s = {"start": prev, "last": now, "seconds": 0}
        s["seconds"] = round(s["seconds"] + step, 1)
        s["last"] = now
        d["session"] = s
        _save(d)
        return d


def _attempts_today(rows, now):
    day = today(now)
    return [r for r in rows if r.get("started") and today(r["started"]) == day]


def goal_done(goal, rows, d, now=None):
    """Is today's goal met, from the attempt log (rows) and the play time (d)?"""
    now = time.time() if now is None else now
    if not goal or goal.get("date") != today(now):
        return False
    mine = _attempts_today(rows, now)
    kind, target = goal["kind"], goal["target"]
    if kind == "badges":
        return any((r.get("badges") or 0) >= target for r in mine)
    if kind == "beat":
        want = target.lower()
        return any(want in (m or "").lower() for r in mine for m in (r.get("milestones") or []) + [r.get("furthest")])
    if kind == "attempts":
        return len(mine) >= target
    if kind == "minutes":
        return d["days"].get(today(now), 0) >= target * 60
    return bool(goal.get("done"))   # a free-text goal is ticked by hand


def clean_goal(g):
    if not isinstance(g, dict) or g.get("kind") not in KINDS:
        raise ValueError("Pick a kind of goal.")
    kind, target = g["kind"], g.get("target")
    if kind in ("badges", "attempts", "minutes"):
        try:
            target = int(target)
        except (TypeError, ValueError):
            raise ValueError("The goal needs a number.")
        lo, hi = {"badges": (1, 16), "attempts": (1, 500), "minutes": (5, 1440)}[kind]
        if not lo <= target <= hi:
            raise ValueError(f"Pick a number from {lo} to {hi}.")
    else:
        target = " ".join(str(target or "").split())[:80]
        if not target:
            raise ValueError("Say what the goal is.")
    return {"kind": kind, "target": target}


def set_goal(g, now=None):
    now = time.time() if now is None else now
    g = clean_goal(g)
    with _lock:
        d = load()
        d["goal"] = dict(g, date=today(now), text=KINDS[g["kind"]].format(target=g["target"]), set=now, done=None)
        _save(d)
        return d["goal"]


def clear_goal(done_by_hand=False, now=None):
    now = time.time() if now is None else now
    with _lock:
        d = load()
        if done_by_hand and d.get("goal"):
            d["goal"]["done"] = now
        else:
            d["goal"] = None
        _save(d)


def suggest(rows, now=None):
    """A goal one step past today's (or the latest) best: the next badge."""
    now = time.time() if now is None else now
    best = max([r.get("badges") or 0 for r in rows] or [0])
    if best >= 8:
        return {"kind": "attempts", "target": 3}
    return {"kind": "badges", "target": best + 1}


def status(rows, now=None):
    """What the Play tab's Today strip shows."""
    now = time.time() if now is None else now
    d = load()
    s = d.get("session")
    live = bool(s and now - s.get("last", 0) <= SESSION_GAP)
    g = d.get("goal")
    if g and g.get("date") != today(now):
        g = None   # yesterday's goal is gone
    out_goal = None
    if g:
        done = goal_done(g, rows, d, now)
        if done and not g.get("done"):
            g["done"] = now
            with _lock:
                d2 = load()
                if d2.get("goal") and d2["goal"].get("set") == g.get("set"):
                    d2["goal"]["done"] = now
                    _save(d2)
        out_goal = dict(g, met=bool(done or g.get("done")))
    week = sum(v for k, v in d["days"].items() if k >= today(now - 6 * 86400))
    return {"today": round(d["days"].get(today(now), 0)), "week": round(week),
            "session": round(s["seconds"]) if live else 0, "sessionStart": s["start"] if live else None,
            "playing": _last_tick[0] is not None, "goal": out_goal,
            "attemptsToday": len(_attempts_today(rows, now)), "suggest": suggest(rows, now),
            "kinds": [{"id": k, "label": v.replace("{target}", "…")} for k, v in KINDS.items()]}
