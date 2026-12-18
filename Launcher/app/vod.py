"""VOD timestamps (2026-12-15): YouTube chapters for a stream, worked out from the attempt log.

After a stream, a runner who uploads the VOD wants chapters so viewers can jump to each attempt, each big fight and
each death. The log already knows when every attempt started and ended and when each big fight was won (wall-clock
`t`), so the launcher writes the list:

    0:00:00 Stream start
    0:04:10 #41 Mudkip · 2 badges · died to Leader Wattson
    0:21:40 #41 Badge 1: Leader Roxanne
    ...

A stream is a stretch of play with no break over 2 hours (compute.stream_session's rule, so a stream past midnight is
one stream). Times are counted from when you went live: by default when stream mode came on (if that was shortly
before the first attempt), else the first attempt's start; the page lets you set the real time.

YouTube turns the list into chapters when it's in the description and: the first is at 0:00, there are at least 3,
they go up, and each is at least 10 seconds long. chapters() keeps to all four and to the 5000-character description,
leaving out the least useful chapters (attempts that ended before a badge, then deaths) when it has to.
"""
import time

STREAM_GAP = 2 * 3600     # a longer break starts a new stream (the same as compute.STREAM_GAP)
MIN_GAP = 10              # YouTube: a chapter is at least 10 seconds long
MIN_CHAPTERS = 3          # YouTube: at least 3 chapters
MAX_CHARS = 5000          # YouTube: a description holds at most 5000 characters
BUDGET = 4500             # the list stays under this, leaving room for the streamer's own words
LEADS = (0, 30, 60, 120, 180)   # seconds a big fight's chapter starts before the win (the log only knows the win)
DEFAULT_LEAD = 60
LIVE_EARLIEST = 12 * 3600  # "went live" can be at most this long before the stream's first attempt
DEATH_AFTER = 120         # a death gets its own chapter this long after the attempt's previous one (or more)
STREAM_ON_WINDOW = 3 * 3600  # stream mode coming on this long before the first attempt counts as going live

# what a chapter is, from the most to the least worth keeping when the list is too long: attempts that ended before a
# badge are left out first, then deaths, then a session's breaks, then the start of the other attempts
BIG, KEPT_START, BREAK, DEATH, SHORT_START = 0, 1, 1.5, 2, 3


def _started(r):
    s = r.get("started")
    return s if isinstance(s, (int, float)) and not isinstance(s, bool) else None


def _last_active(r):
    return max(x for x in (r.get("ended"), r.get("lastSeen"), _started(r), 0)
               if isinstance(x, (int, float)) and not isinstance(x, bool))


def _clock_of_day(t):
    return time.strftime("%H:%M", time.localtime(t))


def _date(t, now):
    lt = time.localtime(t)
    label = time.strftime("%a, %b ", lt) + str(lt.tm_mday)
    return label + (time.strftime(", %Y", lt) if lt.tm_year != time.localtime(now).tm_year else "")


def streams(rows, gap=STREAM_GAP, now=None):
    """Every stream (stretch of play with no break over `gap`), newest first:
    [{"id": its first start as an int, "start", "end", "attempts", "label": "Sat, Dec 12 · 19:02 to 23:40"}]."""
    now = time.time() if now is None else now
    ordered = sorted((r for r in rows if _started(r) is not None), key=lambda r: (_started(r), r.get("n") or 0))
    out, cur, last = [], None, None
    for r in ordered:
        if cur is None or _started(r) - last > gap:
            cur = {"rows": []}
            out.append(cur)
            last = _started(r)
        cur["rows"].append(r)
        last = max(last, _last_active(r))
    result = []
    for s in out:
        start, end = _started(s["rows"][0]), max(_last_active(r) for r in s["rows"])
        result.append({"id": int(start), "start": start, "end": end, "attempts": len(s["rows"]),
                       "label": f"{_date(start, now)} · {_clock_of_day(start)} to {_clock_of_day(end)}",
                       "rows": s["rows"]})
    return result[::-1]


def stamp(sec, long):
    """0:00 / 12:05, or 0:00:00 / 1:02:05 when the VOD is an hour or longer (one style for the whole list)."""
    s = max(0, int(sec))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if long else f"{s // 60}:{s % 60:02d}"


def _badge_of(r, t):
    """The badge a Gym win at `t` earned, from the attempt's badge splits (stamped when the count went up), or None."""
    best = None
    for k, v in (r.get("splits") or {}).items():
        if isinstance(v, dict) and isinstance(v.get("t"), (int, float)) and str(k).isdigit() and abs(v["t"] - t) <= 120:
            if best is None or abs(v["t"] - t) < best[0]:
                best = (abs(v["t"] - t), int(k))
    return best and best[1]


def _killer(r):
    who = str(r.get("killerTrainer") or "").strip()
    mon = str(r.get("killerMon") or "").strip()
    if who.lower() in ("wild pokemon", "wild pokémon"):
        return f"a wild {mon}" if mon else "a wild Pokemon"
    return who or mon


def _title(r, tag):
    """The attempt's chapter title, saying how it went: "#41 Mudkip · 2 badges · died to Leader Wattson"."""
    st = r.get("status")
    bits = [tag + (f" {r['starter']}" if r.get("starter") else "")]
    if st == "Won":
        return " · ".join(bits + ["WON!"])
    if r.get("badges"):
        bits.append(f"{r['badges']} badge{'' if r['badges'] == 1 else 's'}")
    if st == "Died":
        k = _killer(r)
        bits.append(f"died to {k}" if k else "died" + (f" at Lv {r['level']}" if r.get("level") else ""))
    elif st == "Reset":
        bits.append("reset")
    elif st == "Running":
        bits.append("still going")
    return " · ".join(bits)


def _events(r, tag, live, lead, firsts):
    """The chapters one attempt gives: its start (titled with how it went), each big fight it won, and its death.
    at: seconds into the VOD. Events before going live are left out, except the start of an attempt that was still
    going then (it's on screen from the first second)."""
    s, end = _started(r), r.get("ended")
    out = []
    going_at_live = r.get("status") == "Running" or not isinstance(end, (int, float)) or end > live
    if s >= live or going_at_live:
        kind = KEPT_START if r.get("badges") or r.get("status") in ("Won", "Running") or (
            isinstance(end, (int, float)) and end - s >= 600) else SHORT_START
        out.append({"at": max(0, s - live), "t": s, "kind": kind, "text": _title(r, tag), "start": True})
    floor, last = s + MIN_GAP, s
    for m in r.get("milestones") or []:
        if not isinstance(m, dict) or not m.get("name") or not isinstance(m.get("t"), (int, float)):
            continue
        t = max(m["t"] - lead, floor)
        last, floor = t, t + MIN_GAP
        badge = _badge_of(r, m["t"]) if m.get("group") == "Gym" else None
        text = f"{tag} " + (f"Badge {badge}: {m['name']}" if badge else f"beats {m['name']}")
        if (r.get("id"), str(m["name"]).lower()) in firsts:
            text += " (first time ever!)"
        if t >= live:
            out.append({"at": t - live, "t": t, "kind": BIG, "text": text})
    if r.get("status") == "Died" and isinstance(end, (int, float)):
        t = max(end - lead, floor)
        if t >= live and t - last >= DEATH_AFTER:   # a quick death is told by the attempt's own chapter
            k = _killer(r)
            out.append({"at": t - live, "t": t, "kind": DEATH, "text": f"{tag} dies" + (f" to {k}" if k else "")})
    return out


def _merge(events):
    """YouTube's rules: ascending, each chapter at least MIN_GAP long, the first at 0:00. Two attempt starts closer
    than MIN_GAP keep the later one (the earlier attempt lasted seconds); anything else that close is joined."""
    out = []
    for e in sorted(events, key=lambda e: (e["at"], e["kind"])):
        e = dict(e, text=" ".join(str(e["text"]).split()))    # a line break typed in a name can't fake a chapter
        if out and e["at"] - out[-1]["at"] < MIN_GAP:
            prev = out[-1]
            if prev.get("start") and e.get("start"):
                out[-1] = dict(e, at=prev["at"], t=prev["t"])
            else:
                prev["text"] = f"{prev['text']} · {e['text']}"
                prev["kind"] = min(prev["kind"], e["kind"])
            continue
        out.append(e)
    if out and out[0]["at"] < MIN_GAP:
        out[0]["at"] = 0
    elif out:
        out.insert(0, {"at": 0, "t": None, "kind": BIG, "text": "Stream start"})
    return out


def _text(chapters):
    long = bool(chapters) and chapters[-1]["at"] >= 3600
    return "\n".join(f"{stamp(c['at'], long)} {c['text']}" for c in chapters)


def default_live(stream, stream_on=()):
    """When the stream went live, as far as the launcher knows: the latest time stream mode came on within
    STREAM_ON_WINDOW before the first attempt ("stream"), else the first attempt's start ("first")."""
    start = stream["start"]
    on = [t for t in stream_on or () if isinstance(t, (int, float)) and start - STREAM_ON_WINDOW <= t <= start]
    return (max(on), "stream") if on else (start, "first")


def chapters(rows, stream=None, live=None, lead=DEFAULT_LEAD, stream_on=(), compute=None, now=None, until=None,
             breaks=()):
    """YouTube chapters for one stream. rows: the log's views (archived ones left out); stream: a stream's id
    (default the latest); live: when you went live (unix seconds; default default_live); lead: seconds a big fight's
    chapter starts before the win (one of LEADS); stream_on: the times stream mode came on (stream.on_times);
    compute: ironstats.compute, to mark the bosses beaten for the first time ever (None: no marks).
    ValueError for a stream, live or lead that doesn't fit.

    {"streams": [{"id", "label", "attempts"}] newest first, "stream": {"id", "start", "end", "label", "attempts"},
     "prev"/"next": the ids of the streams before and after, "live", "liveFrom": "you" | "stream" | "first",
     "lead", "chapters": [{"at", "stamp", "text"}], "text", "count", "ok": YouTube will make chapters from it,
     "notes": [why it isn't ok, what was left out]} or {"streams": [], "stream": None, ...} with no attempts.
    until: nothing after this moment (a session's end: attempts started later and later fights are left out);
    breaks: [(start, end)] a session's breaks, each a "Break" chapter and, when it ended, a "Back" one."""
    now = time.time() if now is None else now
    try:
        lead = int(lead)
    except (TypeError, ValueError):
        raise ValueError("lead must be a number of seconds.") from None
    if lead not in LEADS:
        raise ValueError(f"lead must be one of {', '.join(map(str, LEADS))} seconds.")
    all_streams = streams(rows, now=now)
    listed = [{"id": s["id"], "label": s["label"], "attempts": s["attempts"]} for s in all_streams]
    if not all_streams:
        return {"streams": [], "stream": None, "prev": None, "next": None, "live": None, "liveFrom": None,
                "lead": lead, "chapters": [], "text": "", "count": 0, "ok": False,
                "notes": ["No attempts yet: play a stream first."]}
    if stream in (None, ""):
        i = 0
    else:
        try:
            sid = int(stream)
        except (TypeError, ValueError):
            raise ValueError("stream must be a stream's id.") from None
        i = next((j for j, s in enumerate(all_streams) if s["id"] == sid), None)
        if i is None:
            raise ValueError("No stream starts then.")
    s = all_streams[i]
    if live in (None, ""):
        live, source = default_live(s, stream_on)
    else:
        try:
            live = float(live)
        except (TypeError, ValueError):
            raise ValueError("live must be a time (unix seconds).") from None
        if live != live or not s["start"] - LIVE_EARLIEST <= live <= s["end"]:
            raise ValueError("You went live after the stream ended or over 12 hours before it: check the time.")
        source = "you"
    firsts = firsts_of(compute, rows, s)
    groups = {(r.get("gameName"), r.get("rulesetName")) for r in s["rows"]}
    events = []
    for r in s["rows"]:
        if until is not None and _started(r) > until:
            continue
        tag = f"#{r.get('n')}" if len(groups) == 1 else f"{r.get('gameName')} {r.get('rulesetName')} #{r.get('n')}"
        events += _events(r, tag, live, lead, firsts)
    for b0, b1 in breaks or ():
        if b0 >= live and (until is None or b0 <= until):
            mins = round((b1 - b0) / 60) if b1 is not None else None
            events.append({"at": b0 - live, "t": b0, "kind": BREAK,
                           "text": "Break" + (f" ({mins} min)" if mins else "")})
            if b1 is not None and (until is None or b1 < until):
                events.append({"at": b1 - live, "t": b1, "kind": BREAK, "text": "Back from the break"})
    if until is not None:
        events = [e for e in events if e["t"] <= until]
    left_out = {}
    out = _merge(events)
    while len(_text(out)) > BUDGET:
        drop = max((e["kind"] for e in events), default=BIG)
        if drop == BIG:
            break
        left_out[drop] = sum(1 for e in events if e["kind"] == drop)
        events = [e for e in events if e["kind"] != drop]
        out = _merge(events)
    notes = []
    if SHORT_START in left_out:
        notes.append(f"Left out {left_out[SHORT_START]} attempts that ended before a badge, to fit YouTube's "
                     f"{MAX_CHARS} characters.")
    if KEPT_START in left_out:
        notes.append(f"Left out the start of {left_out[KEPT_START]} attempts, to fit YouTube's {MAX_CHARS} characters.")
    if BREAK in left_out:
        notes.append(f"Left out {left_out[BREAK]} break chapters, to fit YouTube's {MAX_CHARS} characters.")
    if DEATH in left_out:
        notes.append(f"Left out {left_out[DEATH]} deaths (each attempt's chapter still says how it ended), to fit "
                     f"YouTube's {MAX_CHARS} characters.")
    if len(_text(out)) > MAX_CHARS:
        notes.append(f"Still over YouTube's {MAX_CHARS} characters: cut a few lines before you paste it.")
    if len(out) < MIN_CHAPTERS:
        notes.append(f"YouTube needs at least {MIN_CHAPTERS} chapters to show them; this stream has {len(out)}.")
    long = bool(out) and out[-1]["at"] >= 3600
    return {
        "streams": listed, "stream": {k: s[k] for k in ("id", "start", "end", "label", "attempts")},
        "prev": all_streams[i + 1]["id"] if i + 1 < len(all_streams) else None,
        "next": all_streams[i - 1]["id"] if i > 0 else None,
        "live": int(live), "liveFrom": source, "lead": lead,
        "chapters": [{"at": int(c["at"]), "stamp": stamp(c["at"], long), "text": c["text"]} for c in out],
        "text": _text(out), "count": len(out),
        "ok": MIN_CHAPTERS <= len(out) and len(_text(out)) <= MAX_CHARS, "notes": notes,
    }


def session_chapters(rows, sess, lead=DEFAULT_LEAD, compute=None, now=None):
    """YouTube chapters for a session (livesession: Start session to End session): the stream it was part of, timed
    from the session's start (when you went live) up to its end (now while it's going), its breaks marked.
    sess: {"id", "start", "end" or None, "breaks"}. The answer is chapters()'s with "liveFrom": "session" and
    "session": {"id", "start", "end"}; with no attempt played in the session yet, no stream and a note saying so."""
    now = time.time() if now is None else now
    start = sess["start"]
    until = sess["end"] if isinstance(sess.get("end"), (int, float)) else now
    found = [s for s in streams(rows, now=now) if s["start"] <= until and s["end"] >= start]
    brk = [(b["start"], b.get("end") if isinstance(b.get("end"), (int, float)) else None)
           for b in sess.get("breaks") or [] if isinstance(b, dict) and isinstance(b.get("start"), (int, float))]
    info = {"id": sess.get("id"), "start": start, "end": sess.get("end")}
    if not found:
        try:
            lead = int(lead)
        except (TypeError, ValueError):
            lead = DEFAULT_LEAD
        return {"streams": [], "stream": None, "prev": None, "next": None, "live": int(start), "liveFrom": "session",
                "lead": lead, "chapters": [], "text": "", "count": 0, "ok": False, "session": info,
                "notes": ["No attempts in this session yet: its chapters show here once you've played."]}
    s = found[-1]   # streams() is newest first: the earliest stream the session touches
    out = chapters(rows, s["id"], start, lead, compute=compute, now=now, until=until, breaks=brk)
    out["liveFrom"] = "session"
    out["session"] = info
    return out


def firsts_of(compute, rows, stream):
    """{(attempt id, boss lowercased)} beaten for the first time ever during the stream (compute.firsts_between)."""
    if not compute or not stream:
        return set()
    try:
        found = compute.firsts_between(rows, stream["start"], stream["end"] + 1)
    except Exception:
        return set()
    return {((f.get("attempt") or {}).get("id"), str(f.get("name") or "").lower()) for f in found}
