"""Stream sessions (2026-12-18): Start session on the Play tab, End session when you go offline.

The launcher already counted play time per day (session.py) and the stream overlay had a Stream recap of the latest
stretch of play (compute.stream_session: no break over 2 hours). Neither knows when a stream really starts and ends,
or that a runner steps away for ten minutes in the middle of one. A session does: you press Start session when you go
live and End session when you stop, so

  - the Play tab's Session panel counts the stream: its clock, attempts, deaths and wins this session, the best run,
    what ended the runs (big fights, trainers, wild Pokemon), who ended the most and the new PBs, live;
  - a break reminder nudges you every N minutes of play (Take a break, or Snooze), and Take a break / I'm back keeps
    the time away out of the session's play time (the overlay's Session card shows "Be right back" meanwhile);
  - End session opens its recap (Copy for a chat), with VOD chapters that start at the session's own start and stop
    at its end, breaks marked; past sessions stay in the recap's history;
  - the overlay's Session card (?show=live) and session.txt show it on stream.

The numbers come from ironstats' compute.live_session (the overlay's Session card uses the same function), so the
panel, the recap and the card agree. Stored in data/livesession.json:
  {"current": {"id", "start", "title", "breakEvery" (minutes, 0: off), "breaks": [{"start", "end"}], "snooze"} or None,
   "history": [{"id", "start", "end", "title", "breakEvery", "breaks", "attempts", "deaths", "wins", "best"}]}
oldest first, at most KEEP. A session ended with no attempts isn't kept (a Start pressed by mistake).
"""
import json
import os
import threading
import time

from . import core

STORE = os.path.join(core.DATA, "livesession.json")
KEEP = 200
BREAK_EVERY = (0, 30, 45, 60, 90, 120)   # the reminder's choices, in minutes of play since the last break (0: off)
DEFAULT_BREAK = 60
SNOOZE = (5, 10, 15, 30)                 # Snooze pushes the reminder back this many minutes
TITLE_MAX = 60
_lock = threading.RLock()


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def load():
    with _lock:
        try:
            with open(STORE, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = None
        if not isinstance(d, dict):
            d = {}
        cur = d.get("current")
        d["current"] = cur if isinstance(cur, dict) and _num(cur.get("start")) else None
        d["history"] = [h for h in d.get("history") or [] if isinstance(h, dict) and _num(h.get("start"))
                        and _num(h.get("end"))] if isinstance(d.get("history"), list) else []
        return d


def _save(d):
    with _lock:
        d["history"] = d["history"][-KEEP:]
        core.write_text_atomic(STORE, json.dumps(d, indent=1))


def clean_title(t):
    """One line of at most TITLE_MAX printable characters ("" for none)."""
    t = " ".join("".join(ch if ch.isprintable() else " " for ch in str(t or "")).split())
    return t[:TITLE_MAX].rstrip()


def clean_every(v):
    try:
        v = int(v)
    except (TypeError, ValueError):
        raise ValueError("Pick how often to be reminded.") from None
    if v not in BREAK_EVERY:
        raise ValueError("The break reminder is off or every " + ", ".join(map(str, BREAK_EVERY[1:])) + " minutes.")
    return v


def current():
    return load()["current"]


def start(title="", break_every=DEFAULT_BREAK, now=None):
    """Starts a session now. ValueError while one is going or for a reminder that isn't one of BREAK_EVERY."""
    now = time.time() if now is None else now
    every = clean_every(break_every)
    with _lock:
        d = load()
        if d["current"]:
            raise ValueError("A session is already going. End it first.")
        d["current"] = {"id": int(now), "start": now, "title": clean_title(title), "breakEvery": every, "breaks": [],
                        "snooze": None}
        _save(d)
        return d["current"]


def _going():
    d = load()
    if not d["current"]:
        raise ValueError("There's no session going. Start one first.")
    return d


def update(title=None, break_every=None):
    """Renames the session going now or changes its break reminder."""
    with _lock:
        d = _going()
        if title is not None:
            d["current"]["title"] = clean_title(title)
        if break_every is not None:
            d["current"]["breakEvery"] = clean_every(break_every)
            d["current"]["snooze"] = None
        _save(d)
        return d["current"]


def on_break(cur):
    b = (cur or {}).get("breaks") or []
    return bool(b) and isinstance(b[-1], dict) and not _num(b[-1].get("end"))


def take_break(now=None):
    now = time.time() if now is None else now
    with _lock:
        d = _going()
        cur = d["current"]
        if on_break(cur):
            raise ValueError("You're already on a break.")
        cur["breaks"] = (cur.get("breaks") or []) + [{"start": now, "end": None}]
        cur["snooze"] = None
        _save(d)
        return cur


def back(now=None):
    now = time.time() if now is None else now
    with _lock:
        d = _going()
        cur = d["current"]
        if not on_break(cur):
            raise ValueError("You're not on a break.")
        cur["breaks"][-1]["end"] = max(now, cur["breaks"][-1]["start"])
        _save(d)
        return cur


def snooze(minutes=10, now=None):
    now = time.time() if now is None else now
    try:
        minutes = int(minutes)
    except (TypeError, ValueError):
        minutes = 0
    if minutes not in SNOOZE:
        raise ValueError("Snooze for " + ", ".join(map(str, SNOOZE)) + " minutes.")
    with _lock:
        d = _going()
        d["current"]["snooze"] = now + minutes * 60
        _save(d)
        return d["current"]


def reminder(cur, now=None):
    """The break reminder: {"every" (minutes, 0: off), "since" (the start or the last break's end), "at" (when it's
    due: `every` minutes of play after `since`, or later when snoozed), "due", "snoozed"}."""
    now = time.time() if now is None else now
    every = (cur or {}).get("breakEvery") or 0
    if not cur or not every or on_break(cur):
        return {"every": every, "since": None, "at": None, "due": False, "snoozed": False}
    since = max([cur["start"]] + [b["end"] for b in cur.get("breaks") or [] if isinstance(b, dict) and _num(b.get("end"))])
    at = since + every * 60
    sn = cur.get("snooze")
    snoozed = _num(sn) and sn > at
    if snoozed:
        at = sn
    return {"every": every, "since": since, "at": at, "due": now >= at, "snoozed": bool(snoozed)}


def summarize(rows, sess, compute, now=None):
    """compute.live_session, or the times alone without the stats module."""
    now = time.time() if now is None else now
    if compute:
        return compute.live_session(rows, sess, now)
    until = sess.get("end") if _num(sess.get("end")) else now
    return {"id": sess.get("id"), "title": sess.get("title") or "", "start": sess["start"], "end": sess.get("end"),
            "live": not _num(sess.get("end")), "elapsed": round(until - sess["start"]), "breakTime": 0,
            "playTime": round(until - sess["start"]), "breaks": 0, "onBreak": on_break(sess), "breakStart": None,
            "attempts": 0, "deaths": 0, "wins": 0, "resets": 0, "carried": 0, "running": None, "best": None,
            "bossWins": 0, "deathsBy": [], "killers": [], "avgDeathLevel": None, "perHour": None, "games": [],
            "pbs": [], "firsts": [], "strip": [], "generated": int(now)}


def _brief_best(b):
    return {k: b.get(k) for k in ("n", "status", "badges", "level", "furthest", "gameName", "rulesetName")} if b else None


def end(rows, compute, now=None):
    """Ends the session going now (and the break it's on): its recap, and whether it's kept in the history (not with
    no attempts)."""
    now = time.time() if now is None else now
    with _lock:
        d = _going()
        cur = dict(d["current"])
        if on_break(cur):
            cur["breaks"] = cur["breaks"][:-1] + [dict(cur["breaks"][-1], end=now)]
        cur["end"] = max(now, cur["start"])
        cur.pop("snooze", None)
        s = summarize(rows, cur, compute, now)
        kept = s["attempts"] > 0
        if kept:
            d["history"].append(dict(cur, attempts=s["attempts"], deaths=s["deaths"], wins=s["wins"],
                                     best=_brief_best(s["best"])))
        d["current"] = None
        _save(d)
    out = recap_of(s, d["history"], now)
    out["kept"] = kept
    return out


def discard():
    """Drops the session going now without keeping it (Start pressed by mistake)."""
    with _lock:
        d = _going()
        d["current"] = None
        _save(d)


def _clock(sec):
    sec = max(0, int(round(sec or 0)))
    return f"{sec // 3600}:{sec // 60 % 60:02d}:{sec % 60:02d}"


def _hm(sec):
    sec = max(0, int(sec or 0))
    h, m = sec // 3600, sec % 3600 // 60
    return f"{h}h {m:02d}m" if h else f"{m}m"


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _when(t, now):
    lt = time.localtime(t)
    label = time.strftime("%a, %b ", lt) + str(lt.tm_mday)
    return label + (time.strftime(", %Y", lt) if lt.tm_year != time.localtime(now).tm_year else "")


def label(s, now=None):
    """"Fri, Dec 18 · 19:02 to 21:40", or "Fri, Dec 18 · since 19:02" while it's going."""
    now = time.time() if now is None else now
    day = _when(s["start"], now)
    hm = lambda t: time.strftime("%H:%M", time.localtime(t))
    return f"{day} · since {hm(s['start'])}" if s.get("end") is None else f"{day} · {hm(s['start'])} to {hm(s['end'])}"


def where(b):
    """A run as words: "Won!" or "3 badges · Leader Wattson · Lv 28"."""
    if not b:
        return ""
    if b.get("status") == "Won":
        return "Won!"
    return " · ".join(x for x in (_plural(b.get("badges") or 0, "badge"), b.get("furthest"),
                                  f"Lv {b['level']}" if b.get("level") else None) if x)


def text(s, now=None):
    """The session as plain lines, to paste in a chat (the recap's Copy)."""
    now = time.time() if now is None else now
    head = f"Ironmon session · {label(s, now)}"
    times = [_hm(s["elapsed"])] + ([f"{_hm(s['playTime'])} played", _plural(s["breaks"], "break")] if s["breaks"] else [])
    lines = [head + f" ({', '.join(times)})"]
    if s.get("title"):
        lines.append(s["title"])
    if not s["attempts"]:
        lines.append("No attempts.")
        return "\n".join(lines)
    games = ", ".join(f"{g['name']} {g['count']}" for g in s["games"]) if len(s["games"]) > 1 else s["games"][0]["name"]
    tally = [_plural(s["deaths"], "death"), _plural(s["wins"], "win")] + (
        [_plural(s["resets"], "reset")] if s["resets"] else []) + (
        [_plural(s["bossWins"], "big fight") + " won"] if s["bossWins"] else [])
    lines.append(f"{_plural(s['attempts'], 'attempt')} ({games}) · " + " · ".join(tally))
    b = s.get("best")
    if b:
        lines.append(f"Best: {b.get('gameName')} {b.get('rulesetName')} #{b.get('n')}"
                     + (f" · {b['starter']}" if b.get("starter") else "") + f" · {where(b)}")
    for g in s.get("pbs") or []:
        r = g["records"][0]
        more = [x["label"].lower() for x in g["records"][1:]]
        lines.append(f"New PB ({g['gameName']} {g['rulesetName']}): {r['label'].lower()} {r['text']}"
                     + (f" (was {r['previousText']})" if r.get("previousText") else "")
                     + (f"; also {', '.join(more)}" if more else ""))
    if s.get("firsts"):
        lines.append("First time beating: " + ", ".join(f["name"] for f in s["firsts"][:6])
                     + (f" + {len(s['firsts']) - 6} more" if len(s["firsts"]) > 6 else ""))
    if s.get("deathsBy"):
        lines.append("Deaths: " + ", ".join(f"{x['label']} {x['count']}" for x in s["deathsBy"]))
    if s.get("killers"):
        lines.append("Ended by: " + ", ".join(f"{x['name']} ({x['count']})" for x in s["killers"]))
    return "\n".join(lines)


def obs_line(s):
    """session.txt for an OBS Text source, plain ASCII like stream mode's other files: "Session 1h 23m - 12 attempts,
    9 deaths - Best: 3 badges", "On a break - Session 1h 23m - ..." or "" with no session going. Minutes, so the file
    changes once a minute, not every tick."""
    if not s or not s.get("live"):
        return ""
    bits = [f"Session {_hm(s['elapsed'])}", f"{_plural(s['attempts'], 'attempt')}, {_plural(s['deaths'], 'death')}"
            + (f", {_plural(s['wins'], 'win')}" if s["wins"] else "")]
    b = s.get("best")
    if b:
        bits.append("Best: " + ("Won!" if b.get("status") == "Won" else _plural(b.get("badges") or 0, "badge")))
    return ("On a break - " if s.get("onBreak") else "") + " - ".join(bits)


def _entry(h, now):
    return {"id": h.get("id"), "start": h["start"], "end": h["end"], "title": h.get("title") or "",
            "attempts": h.get("attempts") or 0, "deaths": h.get("deaths") or 0, "wins": h.get("wins") or 0,
            "best": h.get("best"), "label": label(h, now), "length": round(h["end"] - h["start"])}


def recap_of(s, history, now):
    """A session's summary with what the recap dialog needs: its label, the text to copy, and the sessions before
    and after it in the history (ids)."""
    ids = [h.get("id") for h in history]
    i = ids.index(s["id"]) if s.get("id") in ids else None
    if s.get("live"):
        prev = ids[-1] if ids else None
        nxt = None
    else:
        prev = ids[i - 1] if i else None
        nxt = ids[i + 1] if i is not None and i + 1 < len(ids) else None
    return dict(s, label=label(s, now), text=text(s, now), prev=prev, next=nxt)


def status(rows, compute, now=None):
    """What the Play tab's Session panel shows: {"current": the session going now (recap_of) with its "reminder",
    or None; "history": the last 30 kept, newest first; "choices": the reminder's and Snooze's minutes}."""
    now = time.time() if now is None else now
    d = load()
    cur = d["current"]
    out = {"current": None, "history": [_entry(h, now) for h in d["history"][::-1][:30]],
           "choices": {"breakEvery": list(BREAK_EVERY), "snooze": list(SNOOZE), "default": DEFAULT_BREAK}}
    if cur:
        s = recap_of(summarize(rows, cur, compute, now), d["history"], now)
        s["breakEvery"] = cur.get("breakEvery") or 0
        s["reminder"] = reminder(cur, now)
        out["current"] = s
    return out


def find(sid):
    """The session with this id (the one going now or a kept one), or None."""
    d = load()
    try:
        sid = int(sid)
    except (TypeError, ValueError):
        return None
    if d["current"] and d["current"].get("id") == sid:
        return d["current"]
    return next((h for h in d["history"] if h.get("id") == sid), None)


def recap(rows, sid, compute, now=None):
    """A session's recap (the one going now or a kept one; None: the latest kept). ValueError for an unknown id."""
    now = time.time() if now is None else now
    d = load()
    if sid in (None, ""):
        if not d["history"]:
            raise ValueError("No sessions yet: press Start session on the Play tab when you go live.")
        sess = d["history"][-1]
    else:
        sess = find(sid)
        if not sess:
            raise ValueError("There's no session with that id.")
    return recap_of(summarize(rows, sess, compute, now), d["history"], now)


def windows():
    """Every session as (id, start, end or None, breaks), oldest first: VOD chapters for a session start at its start."""
    d = load()
    out = [(h["id"], h["start"], h["end"], h.get("breaks") or []) for h in d["history"]]
    if d["current"]:
        c = d["current"]
        out.append((c["id"], c["start"], None, c.get("breaks") or []))
    return out
