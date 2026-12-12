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


# ---------------------------------------------------------------- day recap: one day's play, to look back on or share
DAY_RE = r"^\d{4}-\d{2}-\d{2}$"


def _day_start(day):
    """Local midnight at the start of day ("YYYY-MM-DD"), as a timestamp. ValueError for a bad day."""
    return time.mktime(time.strptime(day, "%Y-%m-%d") [:8] + (-1,))


def _date_label(day, now):
    """"Sat, Dec 12" (and the year when it isn't this year's)."""
    t = time.strptime(day, "%Y-%m-%d")
    label = time.strftime("%a, %b ", t) + str(t.tm_mday)
    return label + (time.strftime(", %Y", t) if t.tm_year != time.localtime(now).tm_year else "")


def _day_label(day, now):
    if day == today(now):
        return "Today"
    if day == today(now - 86400):
        return "Yesterday"
    return _date_label(day, now)


def _clock(sec):
    sec = int(sec or 0)
    h, m = sec // 3600, sec % 3600 // 60
    return f"{h}h {m:02d}m" if h else f"{m}m"


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def day_recap(rows, day=None, now=None, compute=None):
    """One day's play: what the Play tab's Day recap shows and copies for a chat. rows: every current attempt (the
    log's views, archived ones left out like everywhere else); day: "YYYY-MM-DD" (default today, or the last day
    with attempts); compute: ironstats.compute for the personal bests, first-time bosses and what ended runs (None:
    just the counts). ValueError for a day that isn't a date."""
    import re
    now = time.time() if now is None else now
    played_days = sorted({today(r["started"]) for r in rows if isinstance(r.get("started"), (int, float))})
    if day is None:
        day = today(now) if today(now) in played_days or not played_days else played_days[-1]
    if not isinstance(day, str) or not re.match(DAY_RE, day):
        raise ValueError("day must be a date like 2026-12-12.")
    try:
        start = _day_start(day)
    except (ValueError, OverflowError):
        raise ValueError("day must be a date like 2026-12-12.") from None
    end = _day_start(today(start + 36 * 3600))          # the next local midnight (a 23 or 25 hour day too)
    mine = sorted((r for r in rows if isinstance(r.get("started"), (int, float)) and today(r["started"]) == day),
                  key=lambda r: (r["started"], r.get("n") or 0))
    count = lambda st: sum(r.get("status") == st for r in mine)
    games = {}
    for r in mine:
        k = f"{r.get('gameName')} {r.get('rulesetName')}"
        games[k] = games.get(k, 0) + 1
    key = compute.progress_key if compute else (lambda r: ((r.get("status") == "Won"), r.get("badges") or 0,
                                                           len(r.get("milestones") or []), r.get("level") or 0))
    best = max(mine, key=key) if mine else None
    out = {
        "day": day, "label": _day_label(day, now), "date": _date_label(day, now), "isToday": day == today(now),
        "prev": max((d for d in played_days if d < day), default=None),
        "next": min((d for d in played_days if d > day), default=None),
        "attempts": len(mine), "deaths": count("Died"), "wins": count("Won"), "resets": count("Reset"),
        "running": count("Running"), "played": round(load()["days"].get(day, 0)),
        "inGame": sum(r["playtime"] for r in mine if isinstance(r.get("playtime"), (int, float))),
        "games": [{"name": k, "count": v} for k, v in sorted(games.items(), key=lambda kv: -kv[1])],
        "best": None, "pbs": [], "firsts": [], "causes": [], "killers": [], "starters": [], "avgDeathLevel": None,
        "goal": None,
    }
    if best and key(best) > key({}):
        out["best"] = {k: best.get(k) for k in ("id", "n", "gameName", "rulesetName", "status", "starter", "badges",
                                                "level", "furthest", "location", "killerTrainer", "killerMon")}
    if compute and mine:
        s = compute.summarize(mine, now)
        out["causes"] = [x for x in s["causes"] if x["name"] != "Not recorded"][:3]
        out["killers"] = s["killerTrainers"][:3]
        out["starters"] = [{"name": x["name"], "count": x["count"]} for x in s["starters"]][:5]
        out["avgDeathLevel"] = s["avgDeathLevel"]
        slim = lambda a: {k: a.get(k) for k in ("id", "n")} if a else None   # which attempt; the page needs no more
        out["pbs"] = [dict(g, records=[dict(x, attempt=slim(x["attempt"])) for x in g["records"]])
                      for g in compute.pbs_between(rows, start, end)]
        out["firsts"] = [dict(x, attempt=slim(x["attempt"])) for x in compute.firsts_between(rows, start, end)]
    if out["isToday"]:
        g = status(rows, now).get("goal")
        out["goal"] = {"text": g["text"], "met": g["met"]} if g else None
    out["text"] = recap_text(out)
    return out


def recap_text(o):
    """The day recap as plain lines, to paste in a chat or a stream title."""
    if not o["attempts"]:
        return f"Ironmon · {o['date']}: no attempts."
    lines = [f"Ironmon day recap · {o['date']}"]
    games = ", ".join(f"{g['name']} {g['count']}" for g in o["games"]) if len(o["games"]) > 1 else o["games"][0]["name"]
    lines.append(f"{_plural(o['attempts'], 'attempt')} ({games})" + (f" · {_clock(o['played'])} played" if o["played"]
                                                                       >= 60 else ""))
    tally = [_plural(o["deaths"], "death"), _plural(o["wins"], "win")] + (
        [_plural(o["resets"], "reset")] if o["resets"] else [])
    lines.append(" · ".join(tally))
    b = o["best"]
    if b:
        where = "Won!" if b["status"] == "Won" else " · ".join(
            x for x in (_plural(b["badges"] or 0, "badge"), b.get("furthest"), f"Lv {b['level']}" if b.get("level")
                        else None) if x)
        lines.append(f"Best: {b['gameName']} {b['rulesetName']} #{b['n']}" + (f" · {b['starter']}" if b.get("starter")
                                                                              else "") + f" · {where}")
    for g in o["pbs"]:
        r = g["records"][0]
        more = [x["label"].lower() for x in g["records"][1:]]
        lines.append(f"New PB ({g['gameName']} {g['rulesetName']}): {r['label'].lower()} {r['text']}"
                     + (f" (was {r['previousText']})" if r.get("previousText") else "")
                     + (f"; also {', '.join(more)}" if more else ""))
    if o["firsts"]:
        lines.append("First time beating: " + ", ".join(f["name"] for f in o["firsts"][:6])
                     + (f" + {len(o['firsts']) - 6} more" if len(o["firsts"]) > 6 else ""))
    enders = [f"{x['name']} ({x['count']})" for x in (o["causes"] or [])[:2] + (o["killers"] or [])[:2]]
    if enders:
        lines.append("Ended by: " + ", ".join(enders))
    if o["starters"]:
        lines.append("Starters: " + ", ".join(f"{x['name']} ×{x['count']}" for x in o["starters"]))
    if o.get("goal"):
        lines.append(f"Goal: {o['goal']['text']}" + (" ✓" if o["goal"]["met"] else " (not yet)"))
    return "\n".join(lines)
