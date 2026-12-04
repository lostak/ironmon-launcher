"""Stats over attempt records (see logdata.view for the record shape). Pure functions, no I/O."""
import datetime as _dt
import re
import time

FINISHED = ("Died", "Won", "Reset")
TOP_N = 8


# ---------------------------------------------------------------- helpers
def _day(t):
    return _dt.datetime.fromtimestamp(t).date()


def progress_key(r):
    """Bigger is further: won, then badges, then big fights beaten, then level, then trainers beaten."""
    return (1 if r.get("status") == "Won" else 0, r.get("badges") or 0, len(r.get("milestones") or []),
            r.get("level") or 0, r.get("trainers") or 0)


def run_length(r, now=None):
    """Wall-clock seconds the attempt was open (started -> ended, or -> last seen while running)."""
    s = r.get("started")
    if not s:
        return 0
    e = r.get("ended") or r.get("lastSeen") or s
    return max(0, int(e - s))


def brief(r):
    if not r:
        return None
    return {k: r.get(k) for k in ("id", "profile", "game", "gameName", "ruleset", "rulesetName", "gen", "n", "status",
                                  "starter", "lead", "level", "badges", "furthest", "location", "playtime", "trainers",
                                  "killerTrainer", "killerMon", "cause", "started", "ended", "seed")} | {
        "milestones": [m.get("name") for m in r.get("milestones") or []]}


def _count(values, n=TOP_N):
    counts = {}
    for v in values:
        if v:
            counts[v] = counts.get(v, 0) + 1
    items = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return [{"name": k, "count": c} for k, c in items[:n]]


def _strip_level(mon):
    return re.sub(r"\s*\(Lv\.? ?\d+\)$", "", mon or "").strip()


def filter_rows(rows, game=None, ruleset=None, gen=None, profile=None, since=None):
    out = rows
    if profile:
        out = [r for r in out if r.get("profile") == profile]
    if game:
        out = [r for r in out if r.get("game") == game]
    if ruleset:
        out = [r for r in out if r.get("ruleset") == ruleset]
    if gen:
        out = [r for r in out if r.get("gen") == int(gen)]
    if since:
        out = [r for r in out if (r.get("started") or 0) >= since]
    return out


def chrono(rows):
    return sorted(rows, key=lambda r: (r.get("started") or 0, r.get("n") or 0))


# ---------------------------------------------------------------- streaks
def _run_streaks(flags):
    """(current, longest) run of True at the end of / anywhere in a list of booleans."""
    longest = cur = 0
    for f in flags:
        cur = cur + 1 if f else 0
        longest = max(longest, cur)
    return cur, longest


def streaks(rows, now=None):
    now = now or time.time()
    ordered = chrono(rows)
    ended = [r for r in ordered if r.get("status") in ("Died", "Won")]
    days = sorted({_day(r["started"]) for r in ordered if r.get("started")})
    longest_days = cur_days = 0
    prev = None
    run = 0
    for d in days:
        run = run + 1 if prev and (d - prev).days == 1 else 1
        longest_days = max(longest_days, run)
        prev = d
    today = _day(now)
    if days and (today - days[-1]).days <= 1:
        cur_days = run
    win_cur, win_long = _run_streaks([r["status"] == "Won" for r in ended])
    badge_cur, badge_long = _run_streaks([(r.get("badges") or 0) >= 1 for r in ended])
    loss_cur, loss_long = _run_streaks([r["status"] != "Won" for r in ended])
    best = max(ordered, key=progress_key) if ordered else None
    since_best = len(ordered) - 1 - ordered.index(best) if best else 0
    return {
        "playDays": {"current": cur_days, "longest": longest_days, "total": len(days)},
        "wins": {"current": win_cur, "longest": win_long},
        "firstBadge": {"current": badge_cur, "longest": badge_long},
        "withoutWin": {"current": loss_cur, "longest": loss_long},
        "attemptsSinceBest": since_best,
    }


# ---------------------------------------------------------------- the summary
def personal_bests(rows):
    """Attempts that pushed the record further, oldest first (attempts with no progress at all are skipped)."""
    out, best = [], (0, 0, 0, 0, 0)
    for r in chrono(rows):
        k = progress_key(r)
        if k > best:
            best = k
            out.append(brief(r))
    return out


def summarize(rows, now=None):
    now = now or time.time()
    died = [r for r in rows if r.get("status") == "Died"]
    won = [r for r in rows if r.get("status") == "Won"]
    finished = [r for r in rows if r.get("status") in ("Died", "Won")]
    ranked = sorted(rows, key=progress_key, reverse=True)

    playtimes = [r["playtime"] for r in rows if r.get("playtime")]
    fin_play = [r["playtime"] for r in finished if r.get("playtime")]
    levels = [r["level"] for r in died if r.get("level")]
    max_badges = 16 if any(r.get("gen") == 2 for r in rows) else 8
    badge_hist = [0] * (max_badges + 1)
    for r in died:
        badge_hist[min(r.get("badges") or 0, max_badges)] += 1
    level_buckets = {}
    for lv in levels:
        b = f"{(lv // 10) * 10}-{(lv // 10) * 10 + 9}"
        level_buckets[b] = level_buckets.get(b, 0) + 1
    beaten = []
    for r in rows:
        seen = set()
        for m in r.get("milestones") or []:
            if m.get("name") and m["name"] not in seen:
                seen.add(m["name"])
                beaten.append(m["name"])
    starters = {}
    for r in rows:
        s = r.get("starter")
        if not s:
            continue
        e = starters.setdefault(s, {"name": s, "count": 0, "wins": 0, "bestBadges": 0, "bestLevel": 0})
        e["count"] += 1
        e["wins"] += r.get("status") == "Won"
        e["bestBadges"] = max(e["bestBadges"], r.get("badges") or 0)
        e["bestLevel"] = max(e["bestLevel"], r.get("level") or 0)
    starter_list = sorted(starters.values(), key=lambda e: (-e["count"], e["name"]))[:TOP_N]

    return {
        "attempts": len(rows),
        "deaths": len(died),
        "wins": len(won),
        "resets": sum(r.get("status") == "Reset" for r in rows),
        "running": sum(r.get("status") == "Running" for r in rows),
        "winRate": round(len(won) / len(finished), 4) if finished else None,
        "time": {
            "playtime": sum(playtimes),                 # in-game clock, summed
            "wallClock": sum(run_length(r, now) for r in rows),
            "avgRunPlaytime": int(sum(fin_play) / len(fin_play)) if fin_play else None,
            "longestRun": brief(max((r for r in rows if r.get("playtime")), key=lambda r: r["playtime"], default=None)),
        },
        "best": [brief(r) for r in ranked[:5]],
        "mostBadges": max([r.get("badges") or 0 for r in rows] or [0]),
        "highestLevel": max([r.get("level") or 0 for r in rows] or [0]),
        "avgDeathLevel": round(sum(levels) / len(levels), 1) if levels else None,
        "deathsByBadges": badge_hist,
        "deathsByLevel": [{"range": k, "count": v} for k, v in sorted(level_buckets.items(), key=lambda kv: int(kv[0].split("-")[0]))],
        "causes": _count((r.get("cause") or "Not recorded") for r in died),
        "killerTrainers": _count(r.get("killerTrainer") for r in died),
        "killerPokemon": _count(_strip_level(r.get("killerMon")) for r in died),
        "deathLocations": _count(r.get("location") for r in died),
        "endedAfter": _count((r.get("furthest") or "Before any big fight") for r in died),
        "milestonesBeaten": _count(beaten, n=40),
        "starters": starter_list,
        "streaks": streaks(rows, now),
        "personalBests": personal_bests(rows),
        "perDay": _count((_day(r["started"]).isoformat() for r in rows if r.get("started")), n=10_000),
    }


def dashboard(rows, game=None, ruleset=None, gen=None, profile=None, since=None, now=None):
    """Everything a stats page needs: overall numbers for the filter, a block per game+mode, and filter options."""
    sel = filter_rows(rows, game, ruleset, gen, profile, since)
    groups = {}
    for r in sel:
        groups.setdefault(r.get("profile") or f"{r.get('game')}-{r.get('ruleset')}", []).append(r)
    per = []
    for pid, rs in groups.items():
        s = summarize(rs, now)
        per.append({"profile": pid, "game": rs[0].get("game"), "gameName": rs[0].get("gameName"),
                    "ruleset": rs[0].get("ruleset"), "rulesetName": rs[0].get("rulesetName"), "gen": rs[0].get("gen"),
                    **s})
    per.sort(key=lambda p: -p["attempts"])
    options = {}
    for r in rows:
        o = options.setdefault(r.get("profile"), {"profile": r.get("profile"), "game": r.get("game"), "gameName": r.get("gameName"),
                                                 "ruleset": r.get("ruleset"), "rulesetName": r.get("rulesetName"), "count": 0})
        o["count"] += 1
    by_game = {}
    for r in sel:
        by_game.setdefault(r.get("game"), []).append(r)
    return {
        "filters": {"game": game, "ruleset": ruleset, "gen": gen, "profile": profile, "since": since},
        "overall": summarize(sel, now),
        "byProfile": per,
        "byGame": [{"game": g, "gameName": rs[0].get("gameName"), "attempts": len(rs),
                    "wins": sum(r.get("status") == "Won" for r in rs),
                    "best": brief(max(rs, key=progress_key))} for g, rs in sorted(by_game.items(), key=lambda kv: -len(kv[1]))],
        "options": sorted(options.values(), key=lambda o: -o["count"]),
        "generated": int(now or time.time()),
    }


def _best(rows):
    """The furthest attempt, or None when no attempt got anywhere yet."""
    b = max(rows, key=progress_key) if rows else None
    return b if b and progress_key(b) > (0, 0, 0, 0, 0) else None


def current(rows, state=None, live=None, now=None):
    """The run in progress (or the latest one), its attempt number, the record for its game+mode, and today's tally.

    state: Launcher/data/state.json (its "last" says which game+mode was played last); optional.
    live:  optional dict pushed by the app with fresher values (lead, level, hp, badges, location...).
    """
    now = now or time.time()
    profile = None
    if live and live.get("profile"):
        profile = live["profile"]
    elif state and (state.get("last") or {}).get("game"):
        profile = f"{state['last']['game']}-{state['last']['ruleset']}"
    cands = [r for r in rows if not profile or r.get("profile") == profile] or rows
    run = None
    if cands:
        running = [r for r in cands if r.get("status") == "Running"]
        pool = running or cands
        run = max(pool, key=lambda r: (r.get("lastSeen") or r.get("started") or 0, r.get("n") or 0))
        profile = run.get("profile")
    same = [r for r in rows if r.get("profile") == profile]
    best = _best(same)
    today = _day(now)
    todays = [r for r in same if r.get("started") and _day(r["started"]) == today]
    cur = brief(run)
    if cur and live:
        for k in ("lead", "level", "badges", "location", "playtime", "hp", "maxHp", "status", "n", "starter"):
            if live.get(k) is not None:
                cur[k] = live[k]
    return {
        "profile": profile,
        "run": cur,
        "attempt": (cur or {}).get("n"),
        "best": brief(best),
        "isBest": bool(run and best and run.get("id") == best.get("id") and progress_key(run) > (0, 0, 0, 0, 0)),
        "totals": {"attempts": len(same), "wins": sum(r.get("status") == "Won" for r in same),
                   "deaths": sum(r.get("status") == "Died" for r in same)},
        "today": {"attempts": len(todays), "deaths": sum(r.get("status") == "Died" for r in todays),
                  "best": brief(_best(todays))},
        "generated": int(now),
    }
