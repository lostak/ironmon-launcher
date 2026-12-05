"""Friend leaderboard (autopilot, 2026-12-04): swap personal-best codes with friends, see who got furthest.

No server and no account: your code ("IRONPB1-...") holds your name and your best run for each game and ruleset
(from modules/stats records). Paste a friend's code and they join the board; paste a newer one and it replaces
theirs. Only the numbers go in a code: no paths, seeds, saves or ROMs.
Stored in data/friends.json: {"me": "name", "friends": {name_key: {"name", "t", "boards": [...]}}}.
"""
import base64
import json
import os
import re
import threading
import time
import zlib

from . import catalog, core, statslink

STORE = os.path.join(core.DATA, "friends.json")
PREFIX = "IRONPB1-"
MAX_CODE = 20000
MAX_FRIENDS = 50
_lock = threading.Lock()


class BoardError(ValueError):
    pass


def load():
    try:
        with open(STORE, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            return {"me": str(d.get("me") or ""), "friends": d.get("friends") if isinstance(d.get("friends"), dict) else {}}
    except (OSError, ValueError):
        pass
    return {"me": "", "friends": {}}


def _save(d):
    with _lock:
        os.makedirs(core.DATA, exist_ok=True)
        tmp = STORE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, STORE)


def clean_name(name):
    name = re.sub(r"[\x00-\x1f<>]", "", str(name or "")).strip()[:24]
    return name


def my_boards():
    """[{game, ruleset, setup, attempts, furthest: [..], text, level, wins}] from modules/stats records()."""
    out = []
    for r in statslink.records() or []:
        rec = r.get("records") or {}
        far = rec.get("furthest")
        if not far or r.get("ruleset", "").startswith("custom"):
            continue   # a Custom setup isn't comparable between players
        out.append({"game": r["game"], "ruleset": r["ruleset"], "attempts": r.get("attempts") or 0,
                    "furthest": far.get("value"), "text": far.get("text") or "",
                    "level": (rec.get("level") or {}).get("value")})
    return out


def make_code(name):
    name = clean_name(name)
    if not name:
        raise BoardError("Type the name your friends know you by first.")
    d = load()
    d["me"] = name
    _save(d)
    obj = {"v": 1, "name": name, "t": int(time.time()), "b": [
        [b["game"], b["ruleset"], b["attempts"], b["furthest"], b["text"], b["level"]] for b in my_boards()]}
    raw = zlib.compress(json.dumps(obj, separators=(",", ":")).encode(), 9)
    return PREFIX + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode(code):
    code = re.sub(r"\s+", "", str(code or ""))
    if not code.startswith(PREFIX):
        raise BoardError("That isn't a personal-best code. They start with IRONPB1-.")
    if len(code) > MAX_CODE:
        raise BoardError("That code is too long to be a personal-best code.")
    body = code[len(PREFIX):]
    try:
        obj = json.loads(zlib.decompressobj().decompress(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)),
                                                         200000))
    except (ValueError, zlib.error):
        raise BoardError("That code is damaged: copy the whole thing, from IRONPB1- to the end.")
    if not isinstance(obj, dict) or obj.get("v") != 1 or not clean_name(obj.get("name")):
        raise BoardError("That code is from a newer launcher, or isn't a personal-best code.")
    boards = []
    for b in obj.get("b") or []:
        try:
            game, rs, att, far, text, level = b
        except (TypeError, ValueError):
            continue
        if game not in catalog.GAME or not isinstance(rs, str) or not isinstance(far, list) \
                or not all(isinstance(x, (int, float)) for x in far):
            continue
        boards.append({"game": game, "ruleset": rs[:40], "attempts": int(att) if isinstance(att, int) else 0,
                       "furthest": far[:8], "text": str(text)[:80], "level": level if isinstance(level, int) else None})
    t = obj.get("t") if isinstance(obj.get("t"), int) else 0
    return {"name": clean_name(obj["name"]), "t": t, "boards": boards}


def add_friend(code):
    f = decode(code)
    d = load()
    key = f["name"].lower()
    if d["me"] and key == d["me"].lower():
        raise BoardError("That's your own code.")
    old = d["friends"].get(key)
    if old and old.get("t", 0) > f["t"]:
        raise BoardError(f"You already have a newer code from {old['name']}.")
    if not old and len(d["friends"]) >= MAX_FRIENDS:
        raise BoardError(f"The board holds {MAX_FRIENDS} friends: remove one first.")
    d["friends"][key] = f
    _save(d)
    return board()


def remove_friend(name):
    d = load()
    d["friends"].pop(str(name or "").lower(), None)
    _save(d)
    return board()


def board():
    """Per game and ruleset, everyone's best run, best first: [{game, gameName, ruleset, rulesetName, rows: [...]}]."""
    d = load()
    people = [{"name": d["me"] or "You", "me": True, "t": int(time.time()), "boards": my_boards()}]
    people += [dict(f, me=False) for f in d["friends"].values()]
    groups = {}
    for p in people:
        for b in p["boards"]:
            key = (b["game"], b["ruleset"])
            groups.setdefault(key, []).append({"name": p["name"], "me": p["me"], "t": p.get("t"), "text": b["text"],
                                               "furthest": b["furthest"], "attempts": b["attempts"]})
    out = []
    for (game, rs), rows in groups.items():
        if not any(not r["me"] for r in rows):
            continue   # only boards a friend is on
        rows.sort(key=lambda r: (r["furthest"] or [], -(r["attempts"] or 0)), reverse=True)
        for i, r in enumerate(rows):
            r["place"] = i + 1
        base = rs.split("@")[0]
        out.append({"game": game, "gameName": catalog.GAME[game]["name"], "ruleset": rs,
                    "rulesetName": catalog.RULESET_INFO.get(base, (base.title(),))[0], "rows": rows})
    out.sort(key=lambda g: (g["gameName"], g["rulesetName"]))
    return {"me": d["me"], "friends": sorted((f["name"] for f in d["friends"].values()), key=str.lower),
            "boards": out}
