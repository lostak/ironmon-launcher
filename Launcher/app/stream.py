"""Stream mode (the owner, 2026-12-04, idea #6): one switch that gets the launcher ready for OBS.

On: the stream overlay starts (modules/stats' OverlayServer, a Browser Source), the launcher's page hides personal
folder paths (C:\\Users\\<name>\\... becomes ~\\...), and plain-text counters are kept up to date for OBS Text
sources: data/stream/attempt.txt, deaths.txt, best.txt, run.txt, next.txt (the run's next big fight and your
record against it, empty with no run going), cheer.txt (the overlay's celebration of a big win as one line for
CHEER_SECONDS after it, empty the rest of the time), pace.txt (the run's latest badge against your fastest to it,
empty with no run going or no time to compare), pb.txt (your furthest run, or "NEW PB! ..." while the latest run
has broken a record) and session.txt (the stream session going now: its time, attempts, deaths and best, empty with
none; livesession.obs_line). Stays on across restarts until turned off.
"""
import json
import os
import threading
import time

from . import core, statslink

STORE = os.path.join(core.DATA, "stream.json")
FOLDER = os.path.join(core.DATA, "stream")
FILES = ("attempt", "deaths", "best", "run", "next", "cheer", "pace", "pb", "session")
# cheer.txt holds the celebration this long after the win: a little longer than the overlay's 12 seconds, as the files
# are rewritten every few seconds (host.every_few_seconds), so it shows for about as long as the card's
CHEER_SECONDS = 20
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
            "files": {k: os.path.join(FOLDER, k + ".txt") for k in FILES},
            "folder": FOLDER}


ON_TIMES_KEPT = 50  # the times stream mode came on, kept for VOD timestamps (vod.default_live: when you went live)


def on_times():
    """When stream mode came on (or came back on with the launcher), oldest first: VOD timestamps take the latest one
    shortly before a stream's first attempt as the moment you went live."""
    return [t for t in load().get("onTimes") or [] if isinstance(t, (int, float)) and not isinstance(t, bool)]


def _write(on, now=None):
    with _lock:
        os.makedirs(core.DATA, exist_ok=True)
        times = on_times()
        if on:
            times = (times + [int(time.time() if now is None else now)])[-ON_TIMES_KEPT:]
        tmp = STORE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"on": bool(on), "onTimes": times}, f)
        os.replace(tmp, STORE)


def set_on(on, now=None):
    """The paths are hidden and the text files written even when the overlay can't start; status()["overlay"]["error"] says why."""
    _write(on, now)
    why = (statslink.set_overlay(bool(on)) or {}).get("error")
    if on:
        _last.clear()
        tick()
    st = status()
    if why:
        st["overlay"] = dict(st["overlay"], error=why)
    return st


def restore():
    """At startup: stream mode left on last time comes back on (the overlay with it)."""
    if is_on():
        try:
            _write(True)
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


def cheer(m, now=None):
    """The overlay's celebration (compute.milestone) as one line for an OBS Text source, for CHEER_SECONDS after the
    win: "Badge 3: Leader Wattson defeated! First time ever, furthest ever", "Elite Four Sidney defeated! Record 4-2",
    "" before or after that, or with no big fight beaten yet. Plain ASCII, like up_next."""
    if not isinstance(m, dict) or not m.get("name"):
        return ""
    now = time.time() if now is None else now
    age = now - (m.get("t") or 0)
    if not -5 < age < CHEER_SECONDS:
        return ""
    big = f"Badge {m['badge']}" if m.get("badge") else str(m.get("label") or "")
    name = str(m["name"])
    head = f"{name} defeated!" if not big or name.lower().startswith(big.lower()) else f"{big}: {name} defeated!"
    won, lost = m.get("won") or 0, m.get("lost") or 0
    extra = ", ".join(x for x, on in (("first time ever", m.get("first")), ("furthest ever", m.get("furthest")),
                                      (f"record {won}-{lost}", won + lost > 1)) if on)
    return f"{head} {extra[0].upper()}{extra[1:]}" if extra else head


def _clock(s):
    s = max(0, int(round(s or 0)))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


def _gap(s):
    s = abs(int(round(s)))
    return _clock(s) if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def pace_line(p):
    """The overlay's Pace line (compute.pace) for an OBS Text source: "Pace: 8:30 ahead at badge 2 (0:30:20, best
    0:38:50) - badge 3 to beat: 1:03:23", "Pace: badge 1 to beat: 0:20:00", or "" with nothing to compare. In-game
    time, like the tracker's clock. Plain ASCII, like up_next."""
    if not isinstance(p, dict):
        return ""
    nxt = p.get("next") if isinstance(p.get("next"), dict) else None
    to_beat = f"badge {nxt['badge']} to beat: {_clock(nxt['best'])}" if nxt and nxt.get("best") else ""
    now = ""
    if p.get("badge") and p.get("best") is not None and p.get("time") is not None:
        d = p.get("delta") or 0
        state = f"{_gap(d)} ahead" if d < 0 else f"{_gap(d)} behind" if d > 0 else "dead even"
        now = f"{state} at badge {p['badge']} ({_clock(p['time'])}, best {_clock(p['best'])})"
    elif p.get("badge") and p.get("time"):
        now = f"badge {p['badge']} at {_clock(p['time'])}"
    line = " - ".join(x for x in (now, to_beat) if x)
    return f"Pace: {line}" if line else ""


# the record pb.txt names when the latest run broke several: the one that matters most (like the overlay's PB card)
_PB_FIRST = ("furthest", "fastestWin", "split", "playtime")


def _plain(text):
    return str(text or "").replace(" \u00b7 ", ", ").replace("\u00b7", ",")


def pb_line(cur):
    """Your personal best for an OBS Text source (pb.txt): "NEW PB! Furthest run: 5 badges, Leader Norman, Lv 38 (was
    4 badges, Leader Flannery, Lv 34)" while the latest attempt has broken a record (current()'s newPbs, until the next
    attempt starts), else the furthest run of the game and mode: "PB: 5 badges, Leader Norman, Lv 38 (#132)",
    "PB: Won! (#77)", or "" before any run got anywhere. Commas for the overlay's dots, like the other files."""
    if not isinstance(cur, dict):
        return ""
    new = [x for x in cur.get("newPbs") or [] if isinstance(x, dict) and x.get("label") and x.get("text")]
    if new:
        rank = lambda x: next((i for i, k in enumerate(_PB_FIRST) if str(x.get("id") or "").startswith(k)), len(_PB_FIRST))
        x = min(new, key=rank)
        was = f" (was {_plain(x['previousText'])})" if x.get("previousText") else ""
        return f"NEW PB! {x['label']}: {_plain(x['text'])}{was}"
    b = cur.get("best")
    if not isinstance(b, dict) or not b:
        return ""
    n = f" (#{b['n']})" if b.get("n") is not None else ""
    if b.get("status") == "Won":
        return f"PB: Won!{n}"
    k = b.get("badges") or 0
    parts = [f"{k} badge{'' if k == 1 else 's'}"] + ([str(b["furthest"])] if b.get("furthest") else []) \
        + ([f"Lv {b['level']}"] if b.get("level") else [])
    return f"PB: {', '.join(parts)}{n}"


def counters(cur, live=None):
    """The text files' lines from statslink.current() (cur) and the stream session going now (live:
    livesession.summarize, or None)."""
    from . import livesession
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
        "cheer": cheer((cur or {}).get("milestone"), (cur or {}).get("generated")) if run.get("status") == "Running"
        else "",
        "pace": pace_line((cur or {}).get("pace")) if run.get("status") == "Running" else "",
        "pb": pb_line(cur),
        "session": livesession.obs_line(live),
    }


def live_session():
    """The stream session going now as compute.live_session sees it (the overlay's Session card), or None."""
    from . import livesession
    sess = livesession.current()
    if not sess:
        return None
    s = statslink.stats()
    return livesession.summarize(s.fresh_rows() if s else [], sess, statslink.compute())


def tick():
    """Rewrites the OBS text files when the numbers change (a few times a minute at most)."""
    if not is_on():
        return
    try:
        cur = statslink.current()
    except Exception:
        cur = None
    try:
        live = live_session()
    except Exception:
        core.note_error("stream.live_session")
        live = None
    vals = counters(cur, live)
    if vals == _last:
        return
    os.makedirs(FOLDER, exist_ok=True)
    for k, v in vals.items():
        core.write_text_atomic(os.path.join(FOLDER, k + ".txt"), v)
    _last.clear()
    _last.update(vals)
