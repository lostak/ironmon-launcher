"""Session timer and daily goals (the owner, 2026-12-04, idea #4).

Play time is counted while BizHawk is open, per day, and as a "session": play with no break longer than
SESSION_GAP. A goal is one nudge for today, like "beat Roxanne" or "reach 3 badges"; it's ticked off from the
attempt log on its own. Stored in data/session.json:
  {"days": {"YYYY-MM-DD": seconds}, "session": {"start": t, "last": t, "seconds": s},
   "goal": {"date": "YYYY-MM-DD", "kind": ..., "target": ..., "text": ..., "set": t, "done": t or None}}
"""
import calendar
import json
import os
import re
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
        # the log keeps a milestone as {"name", "group", "t"} (attempts.apply_event); a plain name is read too
        names = lambda r: [m.get("name") if isinstance(m, dict) else m for m in (r.get("milestones") or [])]
        return any(isinstance(n, str) and want in n.lower() for r in mine for n in names(r) + [r.get("furthest")])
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


# ---------------------------------------------------------------- month and year recap: the Day recap, zoomed out
PERIODS = ("month", "year")
MONTH_RE, YEAR_RE = r"^\d{4}-\d{2}$", r"^\d{4}$"
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")


def period_key(period, t):
    """The month ("2026-12") or year ("2026") a moment falls in, local time."""
    return time.strftime("%Y-%m" if period == "month" else "%Y", time.localtime(t))


def _period_bounds(period, key):
    """[start, end) of a month or year as local timestamps, and its days ("YYYY-MM-DD") or months ("YYYY-MM").
    ValueError for a key that isn't one."""
    if period not in PERIODS:
        raise ValueError("period must be day, month or year.")
    if not isinstance(key, str) or not re.match(MONTH_RE if period == "month" else YEAR_RE, key):
        raise ValueError("month must be like 2026-12." if period == "month" else "year must be like 2026.")
    y = int(key[:4])
    m = int(key[5:]) if period == "month" else 1
    if not 1970 <= y <= 2999 or not 1 <= m <= 12:
        raise ValueError("month must be like 2026-12." if period == "month" else "year must be like 2026.")
    start = time.mktime((y, m, 1, 0, 0, 0, 0, 0, -1))
    if period == "month":
        end = time.mktime((y + (m == 12), m % 12 + 1, 1, 0, 0, 0, 0, 0, -1))
        steps = [f"{key}-{d:02d}" for d in range(1, calendar.monthrange(y, m)[1] + 1)]
    else:
        end = time.mktime((y + 1, 1, 1, 0, 0, 0, 0, 0, -1))
        steps = [f"{key}-{i:02d}" for i in range(1, 13)]
    return start, end, steps


def _period_label(period, key):
    if period == "year":
        return key
    return f"{MONTHS[int(key[5:]) - 1]} {key[:4]}"


def _streak(days):
    """The longest run of days in a row among days ("YYYY-MM-DD", sorted): {"days", "from", "to"} or None."""
    best = cur = None
    prev = None
    for d in days:
        t = _day_start(d)
        if prev is not None and today(prev + 36 * 3600) == d:
            cur = (cur[0], d, cur[2] + 1)
        else:
            cur = (d, d, 1)
        if best is None or cur[2] > best[2]:
            best = cur
        prev = t
    return {"days": best[2], "from": best[0], "to": best[1]} if best else None


def period_recap(rows, period="month", key=None, now=None, compute=None):
    """A month's or a year's play (the Day recap's Month and Year views, 2026-12-15): the same counts as day_recap
    plus the days played, the longest run of days in a row, the busiest day, the big fights won and badges earned,
    the best run of each game and mode, and one column per day (month) or per month (year) for a chart. key:
    "YYYY-MM" or "YYYY" (default this one, or the last one with attempts). ValueError for a bad period or key."""
    now = time.time() if now is None else now
    timed = [r for r in rows if isinstance(r.get("started"), (int, float))]
    played_keys = sorted({period_key(period, r["started"]) for r in timed}) if period in PERIODS else []
    if key is None:
        cur = period_key(period, now) if period in PERIODS else None
        key = cur if cur in played_keys or not played_keys else played_keys[-1]
    start, end, steps = _period_bounds(period, key)
    mine = sorted((r for r in timed if start <= r["started"] < end), key=lambda r: (r["started"], r.get("n") or 0))
    count = lambda st: sum(r.get("status") == st for r in mine)
    key_fn = compute.progress_key if compute else (lambda r: ((r.get("status") == "Won"), r.get("badges") or 0,
                                                              len(r.get("milestones") or []), r.get("level") or 0))
    slim_run = lambda b: {k: b.get(k) for k in ("id", "n", "gameName", "rulesetName", "status", "starter", "badges",
                                                "level", "furthest", "location", "killerTrainer", "killerMon")}
    groups = {}
    for r in mine:
        groups.setdefault(f"{r.get('gameName')} {r.get('rulesetName')}", []).append(r)
    games = []
    for name, rs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        b = max(rs, key=key_fn)
        games.append({"name": name, "count": len(rs), "wins": sum(r.get("status") == "Won" for r in rs),
                      "best": slim_run(b) if key_fn(b) > key_fn({}) else None})
    by_day = {}
    for r in mine:
        by_day.setdefault(today(r["started"]), []).append(r)
    days_played = sorted(by_day)
    sessions = load()["days"]
    step_of = (lambda d: d) if period == "month" else (lambda d: d[:7])
    cols = {s: {"key": s, "attempts": 0, "deaths": 0, "wins": 0, "badges": 0, "days": 0, "played": 0} for s in steps}
    for d, rs in by_day.items():
        c = cols.get(step_of(d))
        if c is None:
            continue
        c["attempts"] += len(rs)
        c["deaths"] += sum(r.get("status") == "Died" for r in rs)
        c["wins"] += sum(r.get("status") == "Won" for r in rs)
        c["badges"] = max([c["badges"]] + [r.get("badges") or 0 for r in rs])
        c["days"] += 1
    for d, sec in sessions.items():
        c = cols.get(step_of(d)) if isinstance(d, str) and d.startswith(key) else None
        if c is not None and isinstance(sec, (int, float)):
            c["played"] += round(sec)
    for s in steps:
        c = cols[s]
        if period == "month":
            c["label"] = str(int(s[8:]))
            c["title"] = _date_label(s, now)
        else:
            c["label"] = MONTHS[int(s[5:]) - 1][:3]
            c["title"] = f"{MONTHS[int(s[5:]) - 1]} {s[:4]}"
    busiest = max(days_played, key=lambda d: (len(by_day[d]), d), default=None)
    streak = _streak(days_played)
    best = max(mine, key=key_fn) if mine else None
    this = period_key(period, now)
    out = {
        "period": period, "key": key, "label": _period_label(period, key), "isCurrent": key == this,
        "prev": max((k for k in played_keys if k < key), default=None),
        "next": min((k for k in played_keys if k > key), default=None),
        "attempts": len(mine), "deaths": count("Died"), "wins": count("Won"), "resets": count("Reset"),
        "running": count("Running"), "played": sum(c["played"] for c in cols.values()),
        "inGame": sum(r["playtime"] for r in mine if isinstance(r.get("playtime"), (int, float))),
        "daysPlayed": len(days_played),
        "streak": dict(streak, fromLabel=_date_label(streak["from"], now), toLabel=_date_label(streak["to"], now))
        if streak and streak["days"] > 1 else None,
        "busiest": {"day": busiest, "date": _date_label(busiest, now), "attempts": len(by_day[busiest])}
        if busiest else None,
        "bigFights": sum(len(r.get("milestones") or []) for r in mine),
        "badgesEarned": sum(r.get("badges") or 0 for r in mine),
        "games": games, "columns": [cols[s] for s in steps],
        "best": slim_run(best) if best and key_fn(best) > key_fn({}) else None,
        "pbs": [], "firsts": [], "causes": [], "killers": [], "starters": [], "avgDeathLevel": None,
    }
    if compute and mine:
        s = compute.summarize(mine, now)
        out["causes"] = [x for x in s["causes"] if x["name"] != "Not recorded"][:4]
        out["killers"] = s["killerTrainers"][:4]
        out["starters"] = [{"name": x["name"], "count": x["count"], "wins": x["wins"], "bestBadges": x["bestBadges"]}
                           for x in s["starters"]][:6]
        out["avgDeathLevel"] = s["avgDeathLevel"]
        slim = lambda a: {k: a.get(k) for k in ("id", "n")} if a else None
        out["pbs"] = [dict(g, records=[dict(x, attempt=slim(x["attempt"])) for x in g["records"]])
                      for g in compute.pbs_between(rows, start, end)]
        out["firsts"] = [dict(x, attempt=slim(x["attempt"])) for x in compute.firsts_between(rows, start, end)]
    out["text"] = period_text(out)
    return out


def period_text(o):
    """A month or year recap as plain lines, to paste in a chat (Copy)."""
    title = f"Ironmon {o['label']} in review" if o["period"] == "year" else f"Ironmon · {o['label']}"
    if not o["attempts"]:
        return f"{title}: no attempts."
    lines = [title]
    games = ", ".join(f"{g['name']} {g['count']}" for g in o["games"]) if len(o["games"]) > 1 else o["games"][0]["name"]
    lines.append(f"{_plural(o['attempts'], 'attempt')} ({games}) over {_plural(o['daysPlayed'], 'day')}"
                 + (f" · {_clock(o['played'])} played" if o["played"] >= 60 else ""))
    lines.append(" · ".join([_plural(o["deaths"], "death"), _plural(o["wins"], "win")]
                            + ([_plural(o["resets"], "reset")] if o["resets"] else [])
                            + ([_plural(o["bigFights"], "big fight") + " won"] if o["bigFights"] else [])))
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
    groups = {}
    for f in o["firsts"]:
        groups.setdefault(f"{f.get('gameName')} {f.get('rulesetName')}", []).append(f["name"])
    for g, names in groups.items():   # the same leader in two games is two firsts: say which game each is
        lines.append("First time beating" + (f" ({g})" if len(groups) > 1 else "") + ": " + ", ".join(names[:8])
                     + (f" + {len(names) - 8} more" if len(names) > 8 else ""))
    if o["streak"]:
        lines.append(f"Longest streak: {o['streak']['days']} days in a row ({o['streak']['fromLabel']} to "
                     f"{o['streak']['toLabel']})")
    if o["busiest"] and o["daysPlayed"] > 1:
        lines.append(f"Busiest day: {o['busiest']['date']} ({_plural(o['busiest']['attempts'], 'attempt')})")
    if o["killers"] and o["killers"][0]["count"] > 1:   # one death doesn't make a nemesis
        k = o["killers"][0]
        lines.append(f"Nemesis: {k['name']} ({_plural(k['count'], 'run')} ended)")
    if o["starters"]:
        lines.append("Starters: " + ", ".join(f"{x['name']} ×{x['count']}" for x in o["starters"][:5]))
    return "\n".join(lines)
