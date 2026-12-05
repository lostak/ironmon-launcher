"""Achievements, worked out from the attempts log alone (nothing is stored: the same log always gives the same list).

achievements(rows) -> {"unlocked": n, "total": n, "items": [ITEM], "recent": [ITEM, newest first, up to 5]}
ITEM: {id, name, description, category, unlocked, unlockedAt (unix time), attempt (the brief run that unlocked it),
       progress: {value, goal}}
new_for(rows, rec) -> the ITEMs that rec unlocked (for a toast on the overlay when they happen).
Ironmon-fair: everything is about what the player did, never about hidden game data.
"""
import datetime as _dt

from . import compute

KAIZO_RULESETS = ("kaizo", "superkaizo", "subkaizo", "doubles")


def _hour(t):
    return _dt.datetime.fromtimestamp(t).hour


def _ruleset(r):
    return compute.base_ruleset(r.get("ruleset"))


def _bosses(r):
    return len(r.get("milestones") or [])


# Each: (id, name, description, category, goal, kind, fn)
#   kind "count": fn(r) -> how much r adds to a running total (unlocks when the total reaches goal)
#   kind "best":  fn(r) -> r's value; unlocks when one attempt reaches goal
#   kind "flag":  fn(r, earlier) -> True when r earns it (goal 1)
def _defs():
    D = []

    def count(i, n, d, cat, goal, fn=lambda r: 1):
        D.append((i, n, d, cat, goal, "count", fn))

    def best(i, n, d, cat, goal, fn):
        D.append((i, n, d, cat, goal, "best", fn))

    def flag(i, n, d, cat, fn):
        D.append((i, n, d, cat, 1, "flag", fn))

    count("attempts1", "First Steps", "Start an attempt", "Attempts", 1)
    count("attempts10", "Back for More", "Start 10 attempts", "Attempts", 10)
    count("attempts50", "Seed Shuffler", "Start 50 attempts", "Attempts", 50)
    count("attempts100", "Centurion", "Start 100 attempts", "Attempts", 100)
    count("attempts500", "Iron Will", "Start 500 attempts", "Attempts", 500)
    best("badge1", "On the Board", "Earn a badge", "Progress", 1, lambda r: r.get("badges") or 0)
    best("badge4", "Halfway There", "Earn 4 badges in one run", "Progress", 4, lambda r: r.get("badges") or 0)
    best("badge8", "Full Case", "Earn 8 badges in one run", "Progress", 8, lambda r: r.get("badges") or 0)
    flag("champion", "Champion", "Win a run", "Progress", lambda r, e: r.get("status") == "Won")
    flag("kaizoBadge", "Kaizo Credentials", "Earn a badge in a Kaizo-style run", "Progress",
         lambda r, e: _ruleset(r) in KAIZO_RULESETS and (r.get("badges") or 0) >= 1)
    flag("kaizoChampion", "Kaizo Champion", "Win a Kaizo-style run", "Progress",
         lambda r, e: _ruleset(r) in KAIZO_RULESETS and r.get("status") == "Won")
    best("boss1", "Giant Slayer", "Beat a gym leader, rival or boss", "Progress", 1, _bosses)
    best("level25", "Growing Up", "Get your lead to level 25", "Progress", 25, lambda r: r.get("level") or 0)
    best("level50", "Heavy Hitter", "Get your lead to level 50", "Progress", 50, lambda r: r.get("level") or 0)
    best("trainers10", "Route Sweeper", "Beat 10 trainers in one run", "Progress", 10,
         lambda r: r.get("trainers") or 0)
    best("trainers30", "Trainer Gauntlet", "Beat 30 trainers in one run", "Progress", 30,
         lambda r: r.get("trainers") or 0)
    best("hour1", "In It for the Long Haul", "Play one run for an hour", "Progress", 3600,
         lambda r: r.get("playtime") or 0)
    best("hour3", "Marathon", "Play one run for three hours", "Progress", 3 * 3600, lambda r: r.get("playtime") or 0)
    flag("comeback", "Never Give Up", "Set a new personal best after 10 attempts at the same game and ruleset",
         "Personal", lambda r, e: _late_pb(r, e))
    flag("nightOwl", "Night Owl", "Start a run between 2 and 5 in the morning", "Personal",
         lambda r, e: bool(r.get("started")) and 2 <= _hour(r["started"]) < 5)
    flag("speedBump", "Speed Bump", "Faint in under five minutes of play", "Personal",
         lambda r, e: r.get("status") == "Died" and 0 < (r.get("playtime") or 0) < 300)
    flag("notes", "Field Notes", "Write a run note", "Personal", lambda r, e: bool(compute.parse_notes(r.get("notes"))))
    flag("dailyTen", "One More Seed", "Start 10 attempts in one day", "Personal", lambda r, e: _same_day(r, e) >= 10)
    flag("custom", "House Rules", "Play a Custom setup", "Variety", lambda r, e: bool(r.get("setup")))
    best("games3", "Globetrotter", "Play 3 different games", "Variety", 3, None)
    best("gens", "Through the Generations", "Play a game from Gen 1, Gen 2 and Gen 3", "Variety", 3, None)
    return D


def _late_pb(r, earlier):
    same = [x for x in earlier if compute.pb_group(x) == compute.pb_group(r)]
    if len(same) < 10:
        return False
    k = compute.progress_key(r)
    return k > (0, 0, 0, 0, 0) and all(compute.progress_key(x) < k for x in same)


def _same_day(r, earlier):
    if not r.get("started"):
        return 0
    d = compute._day(r["started"])
    return 1 + sum(1 for x in earlier if x.get("started") and compute._day(x["started"]) == d)


DEFS = _defs()


def _scan(rows):
    """[(def, unlocking row or None, progress value)] in definition order."""
    ordered = compute.chrono(rows)
    out = []
    for d in DEFS:
        i, name, desc, cat, goal, kind, fn = d
        hit, value = None, 0
        if i == "games3":
            seen = set()
            for r in ordered:
                seen.add(r.get("game"))
                if hit is None and len(seen) >= goal:
                    hit = r
            value = len(seen)
        elif i == "gens":
            seen = set()
            for r in ordered:
                if r.get("gen") in (1, 2, 3):
                    seen.add(r.get("gen"))
                if hit is None and len(seen) >= goal:
                    hit = r
            value = len(seen)
        elif kind == "count":
            for r in ordered:
                value += fn(r)
                if hit is None and value >= goal:
                    hit = r
        elif kind == "best":
            for r in ordered:
                v = fn(r)
                value = max(value, v)
                if hit is None and v >= goal:
                    hit = r
        else:
            for j, r in enumerate(ordered):
                if fn(r, ordered[:j]):
                    hit = r
                    break
            value = 1 if hit else 0
        out.append((d, hit, value))
    return out


def _item(d, hit, value):
    i, name, desc, cat, goal, kind, fn = d
    return {"id": i, "name": name, "description": desc, "category": cat, "unlocked": hit is not None,
            "unlockedAt": (hit.get("ended") or hit.get("lastSeen") or hit.get("started")) if hit else None,
            "attempt": compute.brief(hit), "progress": {"value": min(value, goal), "goal": goal}}


def achievements(rows):
    items = [_item(*x) for x in _scan(rows)]
    got = [x for x in items if x["unlocked"]]
    recent = sorted(got, key=lambda x: -(x["unlockedAt"] or 0))[:5]
    return {"unlocked": len(got), "total": len(items), "items": items, "recent": recent}


def new_for(rows, rec):
    """The achievements rec unlocked: earned with rec counted and not without it."""
    if not rec:
        return []
    rid = rec.get("id")
    merged = [rec if r.get("id") == rid else r for r in rows]
    if not any(r.get("id") == rid for r in rows):
        merged.append(rec)
    return [_item(d, hit, v) for d, hit, v in _scan(merged) if hit is not None and hit.get("id") == rid]
