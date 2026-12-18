"""Stats over attempt records (see logdata.view for the record shape). Pure functions, no I/O."""
import datetime as _dt
import re
import time
import unicodedata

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
                                  "killerTrainer", "killerMon", "cause", "started", "ended", "seed", "setup")} | {
        "milestones": [m.get("name") for m in r.get("milestones") or []],
        "tags": [t for t in r.get("tags") or [] if isinstance(t, str)] if isinstance(r.get("tags"), list) else []}


def fold(text):
    """The key a name is counted under: no accents, any case, no spaces at the ends ("Flabébé", "flabebe " are one).
    The launcher's Attempt log filters with the same rule (attempts.started_with / ended_by), so a starter or a cause
    has the same count in the Stats tab, the Log tab's bars and the log once it's clicked."""
    text = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in text if not unicodedata.combining(ch)).casefold().strip()


def _spelling(names):
    """The name to show for one folded group: the spelling used most, then the one seen last (oldest first: the latest)."""
    seen = {}
    for i, v in enumerate(names):
        c, _ = seen.get(v, (0, 0))
        seen[v] = (c + 1, i)
    return max(seen, key=lambda v: seen[v])


def _count(values, n=TOP_N):
    groups = {}
    for v in values:
        if isinstance(v, str):
            v = v.strip()
        if v:
            groups.setdefault(fold(v), []).append(v)
    items = sorted(((_spelling(vs), len(vs)) for vs in groups.values()), key=lambda kv: (-kv[1], kv[0]))
    return [{"name": k, "count": c} for k, c in items[:n]]


def _strip_level(mon):
    return re.sub(r"\s*\(Lv\.? ?\d+\)$", "", mon or "").strip()


def group_key(r):
    """What a row is counted under: its profile ("emerald-kaizo", a run's "emerald-kaizo@4K2Q"), or for a Custom
    attempt the setup it was made with ("emerald-custom:<setup id>"), so different Custom setups never mix."""
    return r.get("group") or r.get("profile") or f"{r.get('game')}-{r.get('ruleset')}"


def filter_rows(rows, game=None, ruleset=None, gen=None, profile=None, since=None):
    """profile matches a row's profile or its group (a Custom setup's "emerald-custom:<id>").
    ruleset matches exactly, by ruleset without its run ("kaizo" takes "kaizo@4K2Q"), or "custom:<id>" for one setup."""
    out = rows
    if profile:
        out = [r for r in out if r.get("profile") == profile or group_key(r) == profile]
    if game:
        out = [r for r in out if r.get("game") == game]
    if ruleset:
        out = [r for r in out if r.get("ruleset") == ruleset or base_ruleset(r.get("ruleset")) == ruleset
               or pb_group(r)[1] == ruleset]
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


# ---------------------------------------------------------------- charts
_K = ["Brock", "Misty", "Lt. Surge", "Erika", "Koga", "Sabrina", "Blaine", "Giovanni"]
_H = ["Roxanne", "Brawly", "Wattson", "Flannery", "Norman", "Winona", "Tate & Liza"]
_J = ["Falkner", "Bugsy", "Whitney", "Morty", "Chuck", "Jasmine", "Pryce", "Clair",
      "Brock", "Misty", "Lt. Surge", "Erika", "Janine", "Sabrina", "Blaine", "Blue"]
# The leader whose badge is the Nth one, in the usual order, per game
LEADERS = {"red": _K, "blue": _K, "yellow": _K, "firered": _K, "leafgreen": _K,
           "gold": _J, "silver": _J, "crystal": _J,
           "ruby": _H + ["Wallace"], "sapphire": _H + ["Wallace"], "emerald": _H + ["Juan"]}


def badge_label(badges, game=None):
    """0 -> 'No badges'; 3 with game 'emerald' -> '3 badges (after Wattson)'."""
    if not badges:
        return "No badges"
    leaders = LEADERS.get(game) or []
    after = f" (after {leaders[badges - 1]})" if 0 < badges <= len(leaders) else ""
    return f"{badges} badge{'s' if badges != 1 else ''}{after}"


def charts(rows):
    """Bar-chart data for where runs end. Each chart is [{"label", "count"}], biggest or in order.

    deathsByLocation: every location deaths happened at (most first).
    deathsByBadge:    deaths at each badge count, 0 up to the most reached, named by the leader when one game is shown.
    endedAfter:       the last big fight beaten before each death.
    """
    died = [r for r in rows if r.get("status") == "Died"]
    games = {r.get("game") for r in rows}
    game = games.pop() if len(games) == 1 else None
    top = max([r.get("badges") or 0 for r in died] or [0])
    by_badge = [0] * (top + 1)
    for r in died:
        by_badge[r.get("badges") or 0] += 1
    rel = lambda items: [{"label": x["name"], "count": x["count"]} for x in items]
    return {
        "deathsByLocation": rel(_count([r.get("location") or "Unknown" for r in died], n=30)),
        "deathsByBadge": [{"label": badge_label(b, game), "badges": b, "count": c} for b, c in enumerate(by_badge)]
        if died else [],
        "endedAfter": rel(_count([r.get("furthest") or "Before any big fight" for r in died], n=30)),
    }


# ---------------------------------------------------------------- how far runs get
FORM_WINDOW = 10   # finished runs counted as "recent" in form()
WALL_MIN = 3       # runs that must reach a badge before it can be called your wall


def _badge_cap(r):
    return 16 if r.get("gen") == 2 else 8


def funnel(rows):
    """How far finished runs (died or won) get, badge by badge, oldest badge first:
    [{"step", "badges", "leader", "label", "reached", "pct", "arrived", "passRate"}].

    reached:  runs that earned at least this many badges (a won run counts as earning them all)
    pct:      reached out of every finished run
    arrived:  runs that got as far as trying for it (reached the step before)
    passRate: reached / arrived, i.e. how often you get past this leader once you're there
    The list goes one badge past the most ever earned, so the next badge to beat shows at 0%. When a run has earned
    every badge of its game, a last "Won" step follows. Resets and running attempts are left out.
    Badges only line up within one game, so rows from several games give [] (show one game or mode at a time)."""
    done = [r for r in rows if r.get("status") in ("Died", "Won")]
    games = {r.get("game") for r in done}
    if len(games) != 1:
        return []
    leaders = LEADERS.get(games.pop()) or []
    cap = _badge_cap(done[0])
    got = [cap if r["status"] == "Won" else min(r.get("badges") or 0, cap) for r in done]
    out, arrived = [], len(done)
    for k in range(1, min(max(got) + 1, cap) + 1):
        n = sum(g >= k for g in got)
        leader = leaders[k - 1] if k <= len(leaders) else None
        out.append({"step": f"badge{k}", "badges": k, "leader": leader,
                    "label": f"Badge {k}" + (f" ({leader})" if leader else ""), "reached": n,
                    "pct": round(n / len(done), 4), "arrived": arrived, "passRate": round(n / arrived, 4) if arrived else None})
        arrived = n
    all_badges = sum(g >= cap for g in got)
    if all_badges:
        wins = sum(r["status"] == "Won" for r in done)
        out.append({"step": "won", "badges": None, "leader": None, "label": "Won the game", "reached": wins,
                    "pct": round(wins / len(done), 4), "arrived": all_badges, "passRate": round(wins / all_badges, 4)})
    return out


def wall(steps):
    """The step of funnel() that stops the biggest share of the runs that reach it, or None. Only steps at least
    WALL_MIN runs have reached count, so one unlucky run doesn't name a wall. Ties go to the step more runs reached."""
    cand = [s for s in steps if s["arrived"] >= WALL_MIN and s["passRate"] is not None and s["passRate"] < 1]
    return min(cand, key=lambda s: (s["passRate"], -s["arrived"])) if cand else None


def form(rows, window=FORM_WINDOW):
    """Are runs getting further? The latest finished runs (died or won; up to `window`, and never more than half)
    against every earlier one: {"recent": {...}, "earlier": {...}, "trend": "up" | "down" | "steady", "by"}, each side
    {"runs", "avgBadges", "avgLevel", "wins"}. "by" says what decided the trend: "badges", or "level" when badges
    barely moved. None until there are at least 3 runs on each side, and None for rows from several games (badges and
    levels of different games don't compare)."""
    done = [r for r in chrono(rows) if r.get("status") in ("Died", "Won")]
    if len({r.get("game") for r in done}) > 1:
        return None
    w = min(window, len(done) // 2)
    if w < 3:
        return None

    def side(rs):
        levels = [r["level"] for r in rs if r.get("level")]
        return {"runs": len(rs), "avgBadges": round(sum(r.get("badges") or 0 for r in rs) / len(rs), 2),
                "avgLevel": round(sum(levels) / len(levels), 1) if levels else None,
                "wins": sum(r["status"] == "Won" for r in rs)}
    recent, earlier = side(done[-w:]), side(done[:-w])
    trend, by = "steady", "badges"
    d_badges = recent["avgBadges"] - earlier["avgBadges"]
    if abs(d_badges) >= 0.25:
        trend = "up" if d_badges > 0 else "down"
    elif recent["avgLevel"] is not None and earlier["avgLevel"] is not None:
        d_level = recent["avgLevel"] - earlier["avgLevel"]
        if abs(d_level) >= 2:
            trend, by = ("up" if d_level > 0 else "down"), "level"
    return {"recent": recent, "earlier": earlier, "trend": trend, "by": by}


PROGRESS_SHOWN = 60   # attempts the Progress chart draws (the latest)
PROGRESS_AVG = 5      # attempts in its moving average


def progress(rows, limit=PROGRESS_SHOWN, window=PROGRESS_AVG):
    """Every attempt that's over (died, won or reset), in the order played, for the Stats tab's Progress chart: how far
    each got, which ones set a new best, and a moving average to show the trend.
    {"runs": [{"id", "n", "status", "badges", "level", "furthest", "starter", "started", "pb", "avgBadges",
    "avgLevel"}] (the latest `limit`), "total", "cap", "pbs", "since"}, or None with nothing over yet or rows from
    several games (badges and levels of different games don't compare).

    pb:        further than every attempt before it (progress_key, like personal_bests), so it counts attempts older
               than the ones drawn too
    avgBadges: the mean badges of this attempt and the `window` - 1 before it (fewer at the start); avgLevel likewise,
               over the attempts with a level
    cap:       the game's badge count (8, or 16 for Gen 2); a win is drawn at the top
    pbs:       new bests among every attempt; since: attempts after the latest new best (0: the last one set it)"""
    done = [r for r in chrono(rows) if r.get("status") in FINISHED]
    if not done or len({r.get("game") for r in done}) > 1:
        return None
    out, best, pbs, since = [], (0, 0, 0, 0, 0), 0, 0
    for i, r in enumerate(done):
        k = progress_key(r)
        pb = k > best
        if pb:
            best, pbs, since = k, pbs + 1, 0
        else:
            since += 1
        last = done[max(0, i - window + 1):i + 1]
        levels = [x["level"] for x in last if x.get("level")]
        out.append({"id": r.get("id"), "n": r.get("n"), "status": r.get("status"), "badges": r.get("badges") or 0,
                    "level": r.get("level"), "furthest": r.get("furthest"), "starter": r.get("starter"),
                    "started": r.get("started"), "pb": pb,
                    "avgBadges": round(sum(x.get("badges") or 0 for x in last) / len(last), 2),
                    "avgLevel": round(sum(levels) / len(levels), 1) if levels else None})
    return {"runs": out[-limit:], "total": len(out), "cap": _badge_cap(done[0]), "pbs": pbs, "since": since}


OVERLAY_PROGRESS = 30   # attempts the stream overlay's Progress strip draws (the latest)


def overlay_progress(rows, limit=OVERLAY_PROGRESS):
    """The Progress chart cut down for the stream overlay (current()["progress"]): the latest `limit` attempts that are
    over, with only what a column needs, and "by": what the columns measure, "badges" once a quarter of the attempts
    drawn earned one (or won) and "level" before that, like the Stats tab's chart with no pick. None like progress().
    {"runs": [{"n", "status", "badges", "level", "pb", "avgBadges", "avgLevel"}], "total", "cap", "pbs", "since", "by"}"""
    p = progress(rows, limit=limit)
    if not p:
        return None
    keep = ("n", "status", "badges", "level", "pb", "avgBadges", "avgLevel")
    runs = [{k: r.get(k) for k in keep} for r in p["runs"]]
    got = sum(1 for r in runs if r["badges"] or r["status"] == "Won")
    return {**{k: p[k] for k in ("total", "cap", "pbs", "since")}, "runs": runs,
            "by": "badges" if got * 4 >= len(runs) else "level"}


# ---------------------------------------------------------------- boss record
BOSS_GROUPS = ("Gym", "Elite 4", "Rival", "Boss")   # the tracker's big fights (attempts.MILESTONE_GROUPS)
# A death to a trainer whose name starts with one of these is a big fight even before any run has beaten it (older
# attempts don't say which group their killer was in: attempts.py records killerGroup from 2026-12-12)
_BOSS_CLASSES = (("leader ", "Gym"), ("elite four ", "Elite 4"), ("champion ", "Boss"), ("rival", "Rival"))
TOUGHEST_MIN = 3   # fights a boss needs before it can be called your toughest


def _boss_group(name, known):
    k = fold(name)
    if k in known:
        return known[k]
    for prefix, group in _BOSS_CLASSES:
        if k.startswith(prefix):
            return group
    return None


def bosses(rows):
    """Your record against each big fight (gym leaders, rivals, the Elite Four, the champion), in the order you meet
    them: [{"name", "group", "won", "lost", "fights", "runs", "winRate", "toughest"}].

    won:     times a run beat it (a rival fought three times in one run counts three)
    lost:    deaths to it (finished runs whose killer is this trainer): what the Attempt log's "Ended by" filter finds
             with the Died result button on
    runs:    attempts that fought it at least once
    winRate: won / fights
    The order is where it usually comes in a run (its first place among that run's big fights, on average). A death
    counts as a big fight when the tracker said so (killerGroup), when any run beat that trainer as one, or when the
    name starts with Leader, Elite Four, Champion or Rival. Names count the same in any case or accents (fold).
    "toughest" marks the lowest win rate among bosses fought at least TOUGHEST_MIN times (ties: the most fights), and
    only when it lost at least once. Bosses differ by game, so rows from several games give []."""
    if len({r.get("game") for r in rows}) != 1:
        return []
    known, spell, by = {}, {}, {}

    def entry(key):
        return by.setdefault(key, {"won": 0, "lost": 0, "runs": set(), "places": []})

    for r in rows:
        for m in r.get("milestones") or []:
            if isinstance(m, dict) and m.get("name") and m.get("group") in BOSS_GROUPS:
                known.setdefault(fold(m["name"]), m["group"])
    for i, r in enumerate(rows):
        seen = {}
        for m in r.get("milestones") or []:
            if not (isinstance(m, dict) and m.get("name") and m.get("group") in BOSS_GROUPS):
                continue
            k = fold(m["name"])
            e = entry(k)
            e["won"] += 1
            e["runs"].add(i)
            spell.setdefault(k, []).append(str(m["name"]).strip())
            if k not in seen:
                seen[k] = len(seen)
                e["places"].append(seen[k])
        killer = r.get("killerTrainer")
        if r.get("status") != "Died" or not isinstance(killer, str) or not killer.strip():
            continue
        tracked = r.get("killerGroup") in BOSS_GROUPS and "killerTrainer" not in (r.get("edits") or {})
        group = r["killerGroup"] if tracked else _boss_group(killer, known)
        if not group:
            continue
        k = fold(killer)
        known.setdefault(k, group)
        e = entry(k)
        e["lost"] += 1
        e["runs"].add(i)
        spell.setdefault(k, []).append(killer.strip())
        if k not in seen:
            e["places"].append(len(seen))
    out = []
    for k, e in by.items():
        fights = e["won"] + e["lost"]
        out.append({"name": _spelling(spell[k]), "group": known.get(k), "won": e["won"], "lost": e["lost"],
                    "fights": fights, "runs": len(e["runs"]), "winRate": round(e["won"] / fights, 4),
                    "order": round(sum(e["places"]) / len(e["places"]), 3) if e["places"] else 99.0,
                    "toughest": False})
    out.sort(key=lambda b: (b["order"], -b["fights"], b["name"].lower()))
    cand = [b for b in out if b["fights"] >= TOUGHEST_MIN and b["lost"]]
    if cand:
        min(cand, key=lambda b: (b["winRate"], -b["fights"]))["toughest"] = True
    return out


def _is_leader(name, leader):
    """'Leader Tate & Liza' / 'LEADER Brawly' is the leader 'Tate & Liza' / 'Brawly' (the name ends with it)."""
    n, want = fold(name), fold(leader)
    return n == want or n.endswith(" " + want)


def next_boss(rows, run):
    """The next big fight of a run in progress and your record against it, for the Play tab: {"label", "name",
    "badge", "won", "lost", "fights", "winRate"} or None when the run isn't running. The next badge's leader
    (LEADERS) while badges are left; then the first Elite Four member or champion (in the order of bosses()) that
    this run hasn't beaten. rows: this game and mode's attempts (the record counts them all, the run included)."""
    if not run or run.get("status") != "Running":
        return None
    record = bosses([r for r in rows if r.get("game") == run.get("game")])
    leaders = LEADERS.get(run.get("game")) or []
    badges = run.get("badges") or 0
    if badges < len(leaders):
        leader = leaders[badges]
        hit = next((b for b in record if b["group"] == "Gym" and _is_leader(b["name"], leader)), None)
        label, badge = f"Badge {badges + 1}", badges + 1
        name = hit["name"] if hit else leader
    else:
        beaten = {fold(m.get("name")) for m in run.get("milestones") or [] if isinstance(m, dict) and m.get("name")}
        hit = next((b for b in record if b["group"] in ("Elite 4", "Boss") and fold(b["name"]) not in beaten), None)
        if not hit:
            return None
        label, badge, name = ("Champion" if hit["group"] == "Boss" else "Elite Four"), None, hit["name"]
    won, lost = (hit["won"], hit["lost"]) if hit else (0, 0)
    return {"label": label, "name": name, "badge": badge, "won": won, "lost": lost, "fights": won + lost,
            "winRate": round(won / (won + lost), 4) if won + lost else None}


def milestone(rows, run):
    """The latest big fight a run in progress beat, for the stream overlay's celebration (2026-12-14):
    {"id", "name", "group", "label", "badge", "t", "count", "first", "furthest", "won", "lost"} or None.

    id:       "<attempt id>:<index>", so the overlay celebrates each win once
    label:    "Badge 3" for a gym leader (the run's 3rd gym win), "Elite Four", "Champion", "Rival" or "Boss"
    t:        when it was beaten (the tracker's time); the overlay shows it for a few seconds after that
    count:    big fights this run has beaten so far
    first:    no attempt of this game and mode (parallel runs included: pb_group) beat this trainer before, and this run
              hadn't either (a rival fought three times is a first once)
    furthest: this run has now beaten more big fights than any earlier attempt of the game and mode (new territory);
              never on the first attempt, which has nothing to be further than
    won/lost: your record against this trainer with this win counted, in this game and mode like Up next (bosses())
    None when the run isn't running or hasn't beaten a big fight yet. rows: the attempt log (any games)."""
    if not run or run.get("status") != "Running":
        return None
    ms = [m for m in run.get("milestones") or []
          if isinstance(m, dict) and m.get("name") and m.get("group") in BOSS_GROUPS]
    if not ms:
        return None
    m, i = ms[-1], len(ms) - 1
    key, group, t = fold(m["name"]), pb_group(run), m.get("t") or 0
    others = [r for r in rows if pb_group(r) == group and r.get("id") != run.get("id")]
    beat_before = any(fold(x.get("name") or "") == key and (x.get("t") or 0) < t
                      for r in others for x in r.get("milestones") or [] if isinstance(x, dict))
    first = not beat_before and all(fold(x["name"]) != key for x in ms[:-1])
    earlier = [r for r in others if ((r.get("started") or 0), r.get("n") or 0)
               < ((run.get("started") or 0), run.get("n") or 0)]
    most = max((sum(1 for x in r.get("milestones") or [] if isinstance(x, dict) and x.get("group") in BOSS_GROUPS)
                for r in earlier), default=None)
    g = m["group"]
    badge = None
    if g == "Gym":
        gyms = []
        for x in ms:
            if x["group"] == "Gym" and fold(x["name"]) not in gyms:
                gyms.append(fold(x["name"]))
        badge = gyms.index(key) + 1
        label = f"Badge {badge}"
    elif g == "Elite 4":
        label = "Elite Four"
    elif g == "Boss":
        label = "Champion" if key.startswith("champion") else "Boss"
    else:
        label = "Rival"
    same = [r for r in rows if group_key(r) == group_key(run)]   # the record Up next showed before the fight
    rec = next((b for b in bosses(same) if fold(b["name"]) == key), None)
    return {"id": f"{run.get('id')}:{i}", "name": str(m["name"]).strip(), "group": g, "label": label, "badge": badge,
            "t": t, "count": len(ms), "first": first, "furthest": most is not None and len(ms) > most,
            "won": rec["won"] if rec else 1, "lost": rec["lost"] if rec else 0}


# ---------------------------------------------------------------- what ends my runs
INSIGHT_WINDOW = 10     # the latest attempts that are over, counted as "recent" (and the ones before as "earlier")
INSIGHT_TIMELINE = 20   # attempts the trend strip draws (the latest that are over)
INSIGHT_TOP = 6         # killers listed per kind
TIP_MIN = 3             # times something has to have happened before a tip names it
TIPS_SHOWN = 4
OUTLEVELLED = 5         # levels the Pokemon that ended a run is above your lead for it to count as out-levelled
LEVEL_GAP_TIP = 3       # average levels a killer is above your lead before a tip mentions arriving higher
_WILD = "wild pokemon"
SITUATIONS = (("boss", "Big fights"), ("trainer", "Other trainers"), ("wild", "Wild Pokemon"),
              ("early", "Before badge 1"), ("outlevelled", f"Out-levelled {OUTLEVELLED}+"))


def mon_level(mon):
    """The level in a killer's "Makuhita (Lv 24)", or None."""
    m = re.search(r"\(Lv\.? ?(\d+)\)\s*$", mon or "") if isinstance(mon, str) else None
    return int(m.group(1)) if m else None


def _death_kind(r, known):
    """What a death was: "boss" (a gym leader, rival, Elite Four member or champion, as bosses() decides), "trainer"
    (any other trainer), "wild", or None when the log doesn't say."""
    t = r.get("killerTrainer")
    t = t.strip() if isinstance(t, str) else ""
    if fold(t) == _WILD or (not t and fold(r.get("cause") or "") == _WILD):
        return "wild"
    if not t:
        return None
    tracked = r.get("killerGroup") in BOSS_GROUPS and "killerTrainer" not in (r.get("edits") or {})
    return "boss" if tracked or _boss_group(t, known) else "trainer"


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def death_insights(rows, window=INSIGHT_WINDOW):
    """What ends my runs (the Stats tab's panel): for one game's attempts (one game and mode is what the panel shows),
    the trainers, Pokemon and situations that end runs, how the latest `window` attempts that are over compare with the
    `window` before them, the latest INSIGHT_TIMELINE as a strip, and a few tips that only restate what the log shows.

    {"deaths", "over" (died, won or reset), "window": {"recent", "earlier"} (attempts in each),
     "trainers" / "pokemon": [{"name", "count", "share", "recent", "earlier", "kind", "group", "lead", "foe"}],
     "situations": [{"id", "label", "count", "of", "recent", "recentOf", "earlier", "earlierOf"}],
     "causes": [{"name", "count"}] (the causes picked by hand), "untagged" (deaths with none),
     "timeline": [{"id", "n", "status", "badges", "kind", "killer", "mon"}], oldest first,
     "tips": [{"id", "text", "tone": "warn" | "good" | "info", "ended" (a name for the Attempt log's Ended by filter),
               "place" (a location, for its search)}]}

    recent / earlier count deaths among the latest `window` attempts that are over and the `window` before them. lead /
    foe: the average level of your lead and of the Pokemon that ended those runs, where the log has both. Names count
    the same in any case or accents (fold); a killer's "(Lv N)" is left off. A tip needs TIP_MIN of a thing; at most
    TIPS_SHOWN. None for rows from several games (killers differ by game) or with no attempt over yet."""
    if len({r.get("game") for r in rows}) != 1:
        return None
    over = [r for r in chrono(rows) if r.get("status") in FINISHED]
    if not over:
        return None
    known = {}
    for r in rows:
        for m in r.get("milestones") or []:
            if isinstance(m, dict) and m.get("name") and m.get("group") in BOSS_GROUPS:
                known.setdefault(fold(m["name"]), m["group"])
    recent_runs, earlier_runs = over[-window:], over[-2 * window:-window] if len(over) > window else []
    recent_ids, earlier_ids = {id(r) for r in recent_runs}, {id(r) for r in earlier_runs}
    died = [r for r in over if r.get("status") == "Died"]
    kind = {id(r): _death_kind(r, known) for r in died}

    def gap(r):
        a, b = r.get("level"), mon_level(r.get("killerMon"))
        return (a, b) if isinstance(a, int) and a > 0 and b else None

    def tally(key):
        groups = {}
        for r in died:
            v = key(r)
            if isinstance(v, str) and v.strip():
                groups.setdefault(fold(v), []).append((v.strip(), r))
        out = []
        for g in groups.values():
            rs = [r for _, r in g]
            lv = [x for x in map(gap, rs) if x]
            kinds = [kind[id(r)] for r in rs if kind[id(r)]]
            name = _spelling([v for v, _ in g])
            k = max(sorted(set(kinds)), key=kinds.count) if kinds else None
            out.append({"name": name, "count": len(rs), "share": round(len(rs) / len(died), 4),
                        "recent": sum(id(r) in recent_ids for r in rs), "earlier": sum(id(r) in earlier_ids for r in rs),
                        "kind": k, "group": (next((r["killerGroup"] for r in rs if r.get("killerGroup") in BOSS_GROUPS),
                                                  None) or _boss_group(name, known)) if k == "boss" else None,
                        "lead": round(sum(a for a, _ in lv) / len(lv), 1) if lv else None,
                        "foe": round(sum(b for _, b in lv) / len(lv), 1) if lv else None, "_rows": rs})
        out.sort(key=lambda x: (-x["count"], -x["recent"], x["name"].lower()))
        return out

    trainers = tally(lambda r: r.get("killerTrainer") if fold(r.get("killerTrainer") or "") != _WILD else None)
    pokemon = tally(lambda r: _strip_level(r.get("killerMon")))

    def is_sit(r, sid):
        if sid in ("boss", "trainer", "wild"):
            return kind[id(r)] == sid
        if sid == "early":
            return not (r.get("badges") or 0)
        g = gap(r)
        return bool(g) and g[1] - g[0] >= OUTLEVELLED

    def among(rs, sid):
        pool = [r for r in rs if r.get("status") == "Died" and (sid != "outlevelled" or gap(r))]
        return sum(is_sit(r, sid) for r in pool), len(pool)

    situations = []
    for sid, label in SITUATIONS:
        c, of = among(died, sid)
        rc, rof = among(recent_runs, sid)
        ec, eof = among(earlier_runs, sid)
        situations.append({"id": sid, "label": label, "count": c, "of": of, "recent": rc, "recentOf": rof,
                           "earlier": ec, "earlierOf": eof})
    picked = [r.get("cause") for r in died if r.get("cause") and fold(r["cause"]) != _WILD]
    untagged = sum(1 for r in died if not r.get("cause"))
    causes = _count(picked)

    timeline = []
    for r in over[-INSIGHT_TIMELINE:]:
        k = kind.get(id(r))
        t, mon = r.get("killerTrainer"), _strip_level(r.get("killerMon"))
        timeline.append({"id": r.get("id"), "n": r.get("n"), "status": r.get("status"), "badges": r.get("badges") or 0,
                         "kind": k, "killer": (t if t and k != "wild" else ("Wild " + mon if mon else t)) or mon or None,
                         "mon": mon or None})

    tips = _death_tips(died, recent_runs, earlier_runs, trainers, pokemon, situations, causes, untagged,
                       bosses(rows), gap)
    for x in trainers + pokemon:
        x.pop("_rows")
    return {"deaths": len(died), "over": len(over), "window": {"recent": len(recent_runs), "earlier": len(earlier_runs)},
            "trainers": trainers[:INSIGHT_TOP], "pokemon": pokemon[:INSIGHT_TOP], "situations": situations,
            "causes": causes, "untagged": untagged, "timeline": timeline, "tips": tips}


def _death_tips(died, recent, earlier, trainers, pokemon, situations, causes, untagged, record, gap):
    """death_insights' tips: short lines built only from counts and levels in the log, most pressing first."""
    tips, used = [], set()
    w, we = len(recent), len(earlier)
    rec_ids = {id(r) for r in recent}
    last = f"your last {w} runs"

    def add(tid, text, tone="warn", ended=None, place=None):
        if len(tips) < TIPS_SHOWN:
            tips.append({"id": tid, "text": text, "tone": tone, "ended": ended, "place": place})
        if ended:
            used.add(fold(ended))

    def covered(rs):
        """The same deaths told again by their Pokemon or their place would only repeat a tip: skip those names."""
        for key in (lambda r: _strip_level(r.get("killerMon")), lambda r: r.get("location")):
            used.update(fold(x["name"]) for x in _count(map(key, rs)) if x["count"] * 2 >= len(rs))

    # 1. the trainer ending the most of your latest runs, with your record and the levels at those deaths
    t = max(trainers, key=lambda x: (x["recent"], x["count"]), default=None)
    if t and t["recent"] >= TIP_MIN:
        text = f"{t['recent']} of {last} ended at {t['name']}."
        b = next((b for b in record if fold(b["name"]) == fold(t["name"])), None)
        if b:
            text += f" Your record against them: {b['won']}–{b['lost']}."
        mine = [r for r in t["_rows"] if id(r) in rec_ids]
        mons = _count(_strip_level(r.get("killerMon")) for r in mine)
        if t["lead"] is not None and t["foe"] - t["lead"] >= LEVEL_GAP_TIP:
            text += (f" At those deaths your lead averaged Lv {t['lead']:g} and theirs Lv {t['foe']:g}:"
                     " consider arriving a few levels higher.")
        elif mons and mons[0]["count"] >= 2:
            text += f" {mons[0]['name']} landed the final hit in {mons[0]['count']} of them."
        covered(mine)
        add("trainer", text, ended=t["name"])
    # 2. a Pokemon ending several of your latest runs (wild or from different trainers)
    p = max((x for x in pokemon if fold(x["name"]) not in used), key=lambda x: (x["recent"], x["count"]), default=None)
    if p and p["recent"] >= TIP_MIN:
        rs = [r for r in p["_rows"] if id(r) in rec_ids]
        wild = sum(1 for r in rs if fold(r.get("killerTrainer") or r.get("cause") or "") == _WILD)
        who = len({fold(r.get("killerTrainer")) for r in rs if r.get("killerTrainer") and
                   fold(r["killerTrainer"]) != _WILD})
        src = "all wild" if wild == len(rs) else ", ".join(
            x for x in ((f"{wild} wild" if wild else ""), (f"from {_plural(who, 'trainer')}" if who else "")) if x)
        text = f"{p['name']} ended {p['recent']} of {last}" + (f" ({src})." if src else ".")
        if p["lead"] is not None and p["foe"] - p["lead"] >= LEVEL_GAP_TIP:
            text += f" It averaged Lv {p['foe']:g} against your lead's Lv {p['lead']:g}."
        locs = _count(r.get("location") for r in rs)
        if locs and locs[0]["count"] >= 2:
            c = locs[0]["count"]
            text += f" {f'All {c}' if c == len(rs) else f'{c} of them'} at {locs[0]['name']}."
        covered(rs)
        add("pokemon", text, ended=p["name"])
    sit = {s["id"]: s for s in situations}
    # 3. runs ending before the first badge
    e = sit["early"]
    if e["recent"] >= TIP_MIN and e["recent"] * 10 >= w * 4:
        text = f"{e['recent']} of {last} ended before the first badge"
        text += f" (against {e['earlier']} of the {we} before)." if we >= 5 else "."
        locs = _count(r.get("location") for r in recent if r.get("status") == "Died" and not (r.get("badges") or 0))
        if locs and locs[0]["count"] >= 2:
            text += f" {locs[0]['count']} of them at {locs[0]['name']}."
            used.add(fold(locs[0]["name"]))
        add("early", text)
    # 4. something that used to end runs and has stopped
    if we >= 5:
        gone = [x for x in trainers + pokemon if x["earlier"] >= TIP_MIN and x["recent"] <= 1 and fold(x["name"]) not in used]
        g = max(gone, key=lambda x: x["earlier"] - x["recent"], default=None)
        if g:
            add("better", f"{g['name']} ended {g['earlier']} of the {we} runs before your last {w}; since then, "
                          f"{'none' if not g['recent'] else 'only 1'}.", tone="good", ended=g["name"])
    # 5. out-levelled at most deaths
    o = sit["outlevelled"]
    if o["count"] >= TIP_MIN and o["of"] >= 5 and o["count"] * 2 >= o["of"]:
        add("outlevelled", f"In {o['count']} of the {o['of']} deaths with both levels logged, the Pokemon that ended the "
                           f"run was {OUTLEVELLED} or more levels above your lead.")
    # 6. a place where several of the latest runs ended
    locs = _count(r.get("location") for r in recent if r.get("status") == "Died")
    loc = next((x for x in locs if fold(x["name"]) not in used), None)
    if loc and loc["count"] >= TIP_MIN:
        add("place", f"{loc['count']} of {last} ended at {loc['name']}.", place=loc["name"])
    # 7. the causes you pick: too few to tell, or one that stands out
    if len(died) >= 5 and untagged * 2 >= len(died):
        add("untagged", f"{untagged} of your {len(died)} deaths have no cause picked. Pick one with Edit in the "
                        "Attempt log to see what went wrong, not just who.", tone="info")
    elif causes and causes[0]["count"] >= TIP_MIN and causes[0]["count"] * 10 >= len(
            [r for r in died if r.get("cause") and fold(r["cause"]) != _WILD]) * 4:
        n = len([r for r in died if r.get("cause") and fold(r["cause"]) != _WILD])
        add("cause", f"You picked {causes[0]['name']} for {causes[0]['count']} of the {n} deaths you gave a cause.",
            tone="info", ended=causes[0]["name"])
    return tips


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


def starters(rows, n=TOP_N):
    """How each starter does (the Stats tab's Starters panel): the most picked first. Per starter: attempts, wins,
    the furthest run (brief, ranked like the best run), its badges and level, and the average badges of its finished
    runs (deaths and wins; None until one has finished). The same name counts as one starter in every game, in any case
    or accents (fold), shown as it's spelled most often: the count is what the Attempt log's starter filter finds."""
    by = {}
    for r in chrono(rows):
        s = r.get("starter")
        if not isinstance(s, str) or not s.strip():
            continue
        by.setdefault(fold(s), []).append(r)
    out = []
    for rs in by.values():
        name = _spelling([r["starter"].strip() for r in rs])
        best = max(rs, key=progress_key)
        done = [r.get("badges") or 0 for r in rs if r.get("status") in ("Died", "Won")]
        out.append({"name": name, "count": len(rs), "wins": sum(r.get("status") == "Won" for r in rs),
                    "bestBadges": max(r.get("badges") or 0 for r in rs),
                    "bestLevel": max(r.get("level") or 0 for r in rs),
                    "finished": len(done), "avgBadges": round(sum(done) / len(done), 1) if done else None,
                    "best": brief(best)})
    out.sort(key=lambda e: (-e["count"], tuple(-x for x in progress_key(e["best"])), e["name"].lower()))
    return out[:n]


def summarize(rows, now=None):
    now = now or time.time()
    died = [r for r in rows if r.get("status") == "Died"]
    won = [r for r in rows if r.get("status") == "Won"]
    finished = [r for r in rows if r.get("status") in ("Died", "Won")]
    ranked = sorted(rows, key=progress_key, reverse=True)
    steps = funnel(rows)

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
    starter_list = starters(rows)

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
        "charts": charts(rows),
        "funnel": steps,
        "wall": wall(steps),
        "bosses": bosses(rows),
        "insights": death_insights(rows),
        "form": form(rows),
        "progress": progress(rows),
        "perDay": _count((_day(r["started"]).isoformat() for r in rows if r.get("started")), n=10_000),
    }


def dashboard(rows, game=None, ruleset=None, gen=None, profile=None, since=None, now=None):
    """Everything a stats page needs: overall numbers for the filter, a block per game+mode, and filter options."""
    sel = filter_rows(rows, game, ruleset, gen, profile, since)
    groups = {}
    for r in sel:
        groups.setdefault(group_key(r), []).append(r)
    per = []
    for pid, rs in groups.items():
        s = summarize(rs, now)
        per.append({"profile": pid, "game": rs[0].get("game"), "gameName": rs[0].get("gameName"),
                    "ruleset": rs[0].get("ruleset"), "rulesetName": rs[0].get("rulesetName"), "gen": rs[0].get("gen"),
                    "setup": rs[0].get("setup"), **s})
    per.sort(key=lambda p: -p["attempts"])
    options = {}
    for r in rows:
        o = options.setdefault(group_key(r), {"profile": group_key(r), "game": r.get("game"), "gameName": r.get("gameName"),
                                              "ruleset": r.get("ruleset"), "rulesetName": r.get("rulesetName"),
                                              "setup": r.get("setup"), "count": 0})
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
        # badge splits per game and mode (the Stats tab's Splits panel), the most played first
        "splits": splits_table(sel, now),
        "generated": int(now or time.time()),
    }


def _best(rows):
    """The furthest attempt, or None when no attempt got anywhere yet."""
    b = max(rows, key=progress_key) if rows else None
    return b if b and progress_key(b) > (0, 0, 0, 0, 0) else None


def pick_run(rows, state=None, live=None):
    """(run, profile): the attempt the overlay is about, in the game and mode pushed live or played last (state.json's
    "last"), the one going now before the latest one; (None, that profile) with no attempts."""
    profile = None
    if live and live.get("profile"):
        profile = live["profile"]
    elif state and (state.get("last") or {}).get("game"):
        profile = f"{state['last']['game']}-{state['last']['ruleset']}"
    cands = [r for r in rows if not profile or r.get("profile") == profile] or rows
    if not cands:
        return None, profile
    running = [r for r in cands if r.get("status") == "Running"]
    run = max(running or cands, key=lambda r: (r.get("lastSeen") or r.get("started") or 0, r.get("n") or 0))
    return run, run.get("profile")


def current(rows, state=None, live=None, now=None):
    """The run in progress (or the latest one), its attempt number, the record for its game+mode, and today's tally.

    state: Launcher/data/state.json (its "last" says which game+mode was played last); optional.
    live:  optional dict pushed by the app with fresher values (lead, level, hp, badges, location...).
    """
    now = now or time.time()
    run, profile = pick_run(rows, state, live)
    group = group_key(run) if run else profile
    same = [r for r in rows if group_key(r) == group] if run else [r for r in rows if r.get("profile") == profile]
    best = _best(same)
    today = _day(now)
    todays = [r for r in same if r.get("started") and _day(r["started"]) == today]
    ended = [r for r in same if r.get("status") in ("Died", "Won") and r.get("ended")]
    last_ended = max(ended, key=lambda r: r["ended"], default=None)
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
        "newPbs": new_pbs(rows, {**run, **{k: v for k, v in (cur or {}).items() if k in ("level", "badges", "playtime", "status")}})
        if run else [],
        # the latest run of this game and ruleset to end, even once the next attempt has started: the overlay shows
        # its recap for a while, and a new seed usually comes seconds after a faint
        "lastEnded": {"id": last_ended.get("id"), "n": last_ended.get("n"), "status": last_ended.get("status"),
                      "ended": last_ended.get("ended")} if last_ended else None,
        # the run's next big fight and your record against it (the Play tab's "Up next" line)
        "nextBoss": next_boss(same, {**run, **{k: cur[k] for k in ("badges", "status") if cur.get(k) is not None}})
        if run else None,
        # the run's badge splits against your fastest (the Play tab's Pace line)
        "pace": pace(rows, {**run, **{k: cur[k] for k in ("badges", "status") if cur.get(k) is not None}})
        if run else None,
        # the run's badge splits against your PB run, best splits, sum of best and median (the Play tab's Splits)
        "splits": splits(rows, {**run, **{k: cur[k] for k in ("badges", "status", "playtime") if cur.get(k) is not None}},
                         now=now) if run and (cur or {}).get("status") == "Running" else None,
        # the latest big fight the run beat, for the overlay's celebration (milestone)
        "milestone": milestone(rows, {**run, **{k: cur[k] for k in ("status",) if cur.get(k) is not None}})
        if run else None,
        # every attempt of this game and mode that's over, for the overlay's Progress strip (overlay_progress)
        "progress": overlay_progress(same) if run else None,
        "isBest": bool(run and best and run.get("id") == best.get("id") and progress_key(run) > (0, 0, 0, 0, 0)),
        "totals": {"attempts": len(same), "wins": sum(r.get("status") == "Won" for r in same),
                   "deaths": sum(r.get("status") == "Died" for r in same)},
        "today": {"attempts": len(todays), "deaths": sum(r.get("status") == "Died" for r in todays),
                  "best": brief(_best(todays))},
        "generated": int(now),
    }


# ---------------------------------------------------------------- personal bests, death recap, run notes
# Bigger is better unless "low" is set. value(r) -> number or None (None: this attempt doesn't count).
PB_CATEGORIES = [
    {"id": "furthest", "label": "Furthest run"},
    {"id": "badges", "label": "Most badges", "value": lambda r: r.get("badges") or None},
    {"id": "level", "label": "Highest level", "value": lambda r: r.get("level") or None},
    {"id": "trainers", "label": "Most trainers beaten", "value": lambda r: r.get("trainers") or None},
    {"id": "playtime", "label": "Longest run", "value": lambda r: r.get("playtime") or None},
    {"id": "fastestWin", "label": "Fastest win", "low": True,
     "value": lambda r: r.get("playtime") if r.get("status") == "Won" and r.get("playtime") else None},
]
SPLIT_MAX = 16  # Gold, Silver and Crystal have 16 badges


def split_time(r, badge):
    """In-game seconds the attempt took to earn its badge-th badge (the launcher's attempts.note_split), or None."""
    s = r.get("splits")
    v = s.get(str(badge)) if isinstance(s, dict) else None
    pt = v.get("pt") if isinstance(v, dict) else None
    return pt if isinstance(pt, (int, float)) and not isinstance(pt, bool) and pt > 0 else None


# Badge splits: fastest to each badge. Records like the rest; a new one only counts as a new PB against an earlier
# time to the same badge (the first run to get there sets "Most badges" instead), and only the deepest one shows.
SPLIT_CATEGORIES = [{"id": f"split{k}", "label": f"Fastest to badge {k}", "low": True, "badge": k,
                     "value": (lambda r, k=k: split_time(r, k))} for k in range(1, SPLIT_MAX + 1)]
PB_CATEGORIES += SPLIT_CATEGORIES


def _split_pbs(found):
    """Of the new PBs found, the other records and only the deepest badge split that beat an earlier time."""
    splits = [x for x in found if x["id"].startswith("split") and x.get("previousText") is not None]
    rest = [x for x in found if not x["id"].startswith("split")]
    return rest + splits[-1:]


def base_ruleset(rs):
    """'kaizo@4K2Q' (a parallel run) -> 'kaizo': personal bests are per game and ruleset, across runs."""
    return str(rs or "").split("@", 1)[0]


def pb_group(r):
    """(game, ruleset) records are kept under; a Custom attempt's ruleset is "custom:<setup id>"."""
    if r.get("setup"):
        return (r.get("game"), "custom:" + r["setup"]["id"])
    return (r.get("game"), base_ruleset(r.get("ruleset")))


def _pb_value(cat, r):
    if cat["id"] == "furthest":
        k = progress_key(r)
        return k if k > (0, 0, 0, 0, 0) else None
    return cat["value"](r)


def pb_text(cat_id, r):
    """How a record reads on screen: 'Won', '5 badges · Lv 38', '1:02:05', '42'."""
    if cat_id == "furthest":
        if r.get("status") == "Won":
            return "Won"
        parts = [f"{r.get('badges') or 0} badge{'s' if (r.get('badges') or 0) != 1 else ''}"]
        if r.get("furthest"):
            parts.append(r["furthest"])
        if r.get("level"):
            parts.append(f"Lv {r['level']}")
        return " · ".join(parts)
    if cat_id in ("playtime", "fastestWin"):
        return clock(r.get("playtime"))
    if cat_id.startswith("split"):
        return clock(split_time(r, int(cat_id[5:])))
    if cat_id == "level":
        return f"Lv {r.get('level')}"
    return str(r.get(cat_id) or 0)


def _better(cat, a, b):
    """Is value a better than b (b None: nothing to beat)?"""
    if a is None:
        return False
    if b is None:
        return True
    return a < b if cat.get("low") else a > b


def records(rows, game=None, ruleset=None):
    """The personal best in each category, per game and ruleset:
    [{"game", "gameName", "ruleset", "rulesetName", "attempts", "records": {cat: {"label", "value", "attempt"}}}]."""
    groups = {}
    for r in chrono(rows):
        if game and r.get("game") != game or ruleset and ruleset not in (pb_group(r)[1], base_ruleset(r.get("ruleset"))):
            continue
        groups.setdefault(pb_group(r), []).append(r)
    out = []
    for (g, rs), items in groups.items():
        recs = {}
        for cat in PB_CATEGORIES:
            best = prev = None
            for r in items:
                v = _pb_value(cat, r)
                if _better(cat, v, best and best[0]):
                    best, prev = (v, r), best
            if best:
                v, r = best
                recs[cat["id"]] = {"label": cat["label"], "value": list(v) if isinstance(v, tuple) else v,
                                   "text": pb_text(cat["id"], r), "attempt": brief(r), "set": record_set(cat, r),
                                   # the record it broke, for "was 0:58:10 (#30)" next to a new one
                                   "previous": {"text": pb_text(cat["id"], prev[1]), "n": prev[1].get("n")}
                                   if prev else None}
        out.append({"game": g, "gameName": items[0].get("gameName"), "ruleset": rs,
                    "rulesetName": items[0].get("rulesetName") if items[0].get("setup") else logdata_name(rs),
                    "setup": items[0].get("setup"), "attempts": len(items), "records": recs})
    out.sort(key=lambda o: -o["attempts"])
    return out


def record_set(cat, r):
    """When attempt r set its record in category cat: the moment it earned the badge for a split, else when the
    attempt ended (or was last seen, for one still going)."""
    if cat.get("badge"):
        v = (r.get("splits") or {}).get(str(cat["badge"])) or {}
        if isinstance(v.get("t"), (int, float)) and v["t"]:
            return int(v["t"])
    return int(r.get("ended") or r.get("lastSeen") or r.get("started") or 0) or None


def pace(rows, run):
    """A run that's going against your badge splits (the Play tab's Pace line): its latest badge's time against the
    fastest any other attempt of its game and ruleset got there, and the fastest time to the next badge.
    {"badge", "time", "best", "bestAttempt", "delta" (seconds, minus is ahead), "next": {"badge", "best", "attempt"}}
    with "badge" None before the first one; None when the run is over or there's no time to compare with."""
    if not run or run.get("status") != "Running":
        return None
    others = [r for r in rows if pb_group(r) == pb_group(run) and r.get("id") != run.get("id")]

    def fastest(badge):
        best = None
        for r in others:
            v = split_time(r, badge)
            if v is not None and (best is None or (v, r.get("n") or 0) < (best[0], best[1].get("n") or 0)):
                best = (v, r)
        return best

    have = run.get("badges") or 0
    k = have if have and split_time(run, have) is not None else None   # no time for a badge it jumped to
    mine, best = (split_time(run, k), fastest(k)) if k else (None, None)
    nxt = fastest(have + 1)
    if not best and not nxt:
        return None
    return {"badge": k, "time": mine, "best": best[0] if best else None,
            "bestAttempt": best[1].get("n") if best else None,
            "delta": int(mine - best[0]) if best else None,
            "next": {"badge": have + 1, "best": nxt[0], "attempt": nxt[1].get("n")} if nxt else None}


def logdata_name(rs):
    from .logdata import RULESET_NAMES, _name
    return _name(RULESET_NAMES, rs)


def new_pbs(rows, rec):
    """The categories in which rec beats every earlier attempt of the same game and ruleset.
    [{"id", "label", "value", "previous", "previousAttempt"}]; empty for the very first attempt of a game and ruleset,
    so the first run doesn't flash "new PB" for everything."""
    if not rec:
        return []
    started = rec.get("started") or 0
    earlier = [r for r in rows if pb_group(r) == pb_group(rec) and r.get("id") != rec.get("id")
               and ((r.get("started") or 0), r.get("n") or 0) < (started, rec.get("n") or 0)]
    if not earlier:
        return []
    out = []
    for cat in PB_CATEGORIES:
        v = _pb_value(cat, rec)
        prev = None
        for r in earlier:
            pv = _pb_value(cat, r)
            if _better(cat, pv, prev and prev[0]):
                prev = (pv, r)
        if _better(cat, v, prev and prev[0]):
            out.append({"id": cat["id"], "label": cat["label"], "value": list(v) if isinstance(v, tuple) else v,
                        "text": pb_text(cat["id"], rec),
                        "previousText": pb_text(cat["id"], prev[1]) if prev else None,
                        "previous": (list(prev[0]) if isinstance(prev[0], tuple) else prev[0]) if prev else None,
                        "previousAttempt": prev[1].get("n") if prev else None})
    return _split_pbs(out)


def pbs_between(rows, start, end):
    """Personal bests set by the attempts started in [start, end) (a day's recap), per game and ruleset:
    [{"game", "gameName", "ruleset", "rulesetName", "records": [{"id", "label", "text", "previousText", "attempt"}]}].
    Each category once, the best of the period against the best before it; a game and ruleset first played in the
    period sets none (like new_pbs: the first run doesn't flash "new PB" for everything)."""
    groups = {}
    for r in chrono(rows):
        t = r.get("started") or 0
        if t < end:
            groups.setdefault(pb_group(r), ([], []))[0 if t < start else 1].append(r)
    out = []
    for (g, rs), (before, during) in groups.items():
        if not before or not during:
            continue
        recs = []
        for cat in PB_CATEGORIES:
            prev = now = None
            for r in before:
                v = _pb_value(cat, r)
                if _better(cat, v, prev and prev[0]):
                    prev = (v, r)
            for r in during:
                v = _pb_value(cat, r)
                if _better(cat, v, now and now[0]):
                    now = (v, r)
            if now and _better(cat, now[0], prev and prev[0]):
                recs.append({"id": cat["id"], "label": cat["label"], "text": pb_text(cat["id"], now[1]),
                             "previousText": pb_text(cat["id"], prev[1]) if prev else None, "attempt": brief(now[1])})
        recs = _split_pbs(recs)
        if recs:
            first = during[0]
            out.append({"game": g, "gameName": first.get("gameName"), "ruleset": rs,
                        "rulesetName": first.get("rulesetName") if first.get("setup") else logdata_name(rs),
                        "records": recs})
    return out


def firsts_between(rows, start, end):
    """Big fights (milestones) beaten for the first time by attempts started in [start, end), per game and ruleset,
    in the order they were beaten: [{"name", "gameName", "rulesetName", "attempt": brief}]. A game and ruleset first
    played in the period counts too: every boss is a first then."""
    seen, out = set(), []
    for r in chrono(rows):
        t = r.get("started") or 0
        if t >= end:
            break
        for m in r.get("milestones") or []:
            key = (pb_group(r), fold(m.get("name") or ""))
            if not m.get("name") or key in seen:
                continue
            seen.add(key)
            if t >= start:
                out.append({"name": m["name"], "gameName": r.get("gameName"), "rulesetName": r.get("rulesetName"),
                            "attempt": brief(r)})
    return out


STREAM_GAP = 2 * 3600   # a longer break between attempts starts a new stream (stream_session)
STREAM_SHOWN = 30       # attempts the stream recap's Progress strip draws (the latest of the stream)


def _last_active(r):
    return r.get("ended") or r.get("lastSeen") or r.get("started") or 0


def stream_session(rows, now=None, gap=STREAM_GAP):
    """The latest stretch of play, for the stream overlay's Stream recap card (?show=stream, 2026-12-14): the attempts
    started since the last break longer than `gap` (between one attempt's last moment and the next one's start), every
    game and mode. Meant for an ending scene, so it doesn't need a calendar day: a stream past midnight is one stream.
    None with no attempts.

    {"start", "end": first start and last moment, "live": played within `gap` of now, "attempts", "deaths", "wins",
     "resets", "running": brief of the attempt going now (or None), "games": [{"name", "count"}] most played first,
     "best": brief of the furthest attempt (progress_key; None if none got anywhere), "bossWins": big fights beaten,
     "pbs": pbs_between (records set during the stream, per game and mode), "firsts": firsts_between (big fights
     beaten for the first time ever), "killers": the trainers that ended the most runs [{"name", "count"}] (top 3),
     "progress": overlay_progress-like columns of the stream's attempts that are over in its most played game and mode
     (pb: a new best against every attempt before it, not only the stream's), or None}"""
    now = now or time.time()
    ordered = [r for r in chrono(rows) if r.get("started")]
    if not ordered:
        return None
    upto, m = [], 0          # upto[j]: the last moment of any attempt before ordered[j + 1]
    for r in ordered:
        m = max(m, _last_active(r))
        upto.append(m)
    i = len(ordered) - 1
    while i > 0 and ordered[i]["started"] - upto[i - 1] <= gap:
        i -= 1
    mine = ordered[i:]
    start, end = mine[0]["started"], max(_last_active(r) for r in mine)
    count = lambda st: sum(r.get("status") == st for r in mine)
    games = {}
    for r in mine:
        k = f"{r.get('gameName') or r.get('game') or '?'} {r.get('rulesetName') or ''}".strip()
        games[k] = games.get(k, 0) + 1
    best = _best(mine)
    running = max((r for r in mine if r.get("status") == "Running"), key=_last_active, default=None)
    # the stream's most played game and mode (the latest one played on a tie) for the Progress strip
    groups = {}
    for j, r in enumerate(mine):
        c, _ = groups.get(group_key(r), (0, 0))
        groups[group_key(r)] = (c + 1, j)
    top = max(groups, key=lambda g: groups[g])
    p = progress([r for r in rows if group_key(r) == top], limit=10 ** 9)
    prog = None
    if p:
        runs = [x for x in p["runs"] if (x.get("started") or 0) >= start][-STREAM_SHOWN:]
        if runs:
            keep = ("n", "status", "badges", "level", "pb", "avgBadges", "avgLevel")
            done = sum(1 for x in p["runs"] if (x.get("started") or 0) >= start)
            got = sum(1 for x in runs if x["badges"] or x["status"] == "Won")
            prog = {"runs": [{k: x.get(k) for k in keep} for x in runs], "total": done, "cap": p["cap"],
                    "pbs": sum(1 for x in p["runs"] if x["pb"] and (x.get("started") or 0) >= start),
                    "by": "badges" if got * 4 >= len(runs) else "level",
                    "group": top, "running": bool(running and group_key(running) == top)}
    return {
        "start": start, "end": end, "live": now - end <= gap,
        "attempts": len(mine), "deaths": count("Died"), "wins": count("Won"), "resets": count("Reset"),
        "running": brief(running),
        "games": [{"name": k, "count": v} for k, v in sorted(games.items(), key=lambda kv: -kv[1])],
        "best": brief(best),
        "bossWins": sum(1 for r in mine for m in r.get("milestones") or []
                        if isinstance(m, dict) and m.get("group") in BOSS_GROUPS),
        "pbs": [dict(g, records=[dict(x, attempt={k: (x.get("attempt") or {}).get(k) for k in ("id", "n")})
                                 for x in g["records"]]) for g in pbs_between(rows, start, end + 1)],
        "firsts": [{"name": f["name"], "gameName": f["gameName"], "rulesetName": f["rulesetName"],
                    "n": (f.get("attempt") or {}).get("n")} for f in firsts_between(rows, start, end + 1)],
        "killers": [{"name": x["name"], "count": x["count"]}
                    for x in _count((r.get("killerTrainer") for r in mine if r.get("status") == "Died"), n=3)],
        "progress": prog,
        "generated": int(now),
    }


# ---------------------------------------------------------------- a stream session (the launcher's Start session)
SESSION_STRIP = 40     # attempts the session's strip draws (the latest of the session)
SESSION_KILLERS = 3    # who ended the most runs this session
# what ended a session's runs (_death_kind), in this order on a tie
DEATH_CAUSES = (("boss", "Big fights"), ("trainer", "Trainers"), ("wild", "Wild Pokemon"), ("unknown", "Not recorded"))


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def session_breaks(sess, until):
    """The session's breaks as [(start, end)], each inside [start, until]; one still open runs to `until`."""
    start = sess.get("start")
    out = []
    for b in sess.get("breaks") or []:
        if not isinstance(b, dict) or not _num(b.get("start")):
            continue
        s = max(b["start"], start)
        e = min(b["end"] if _num(b.get("end")) else until, until)
        if e > s:
            out.append((s, e))
        elif not _num(b.get("end")) and s <= until:
            out.append((s, s))      # a break that just began: open, nothing counted yet
    return out


def session_rows(rows, start, end):
    """The attempts played in [start, end], oldest first, and the ids of those carried in: every attempt started in
    the window, and one started before it that was still going then (it ended, or was last seen, at or after start)."""
    mine, carried = [], set()
    for r in chrono(rows):
        s = r.get("started")
        if not _num(s) or s > end:
            continue
        if s >= start:
            mine.append(r)
        elif _last_active(r) >= start:
            mine.append(r)
            carried.add(r.get("id"))
    return mine, carried


def _status_at(r, end):
    """How the attempt stood when the session ended: one that ended after that was still going."""
    st = r.get("status")
    if st in FINISHED and _num(r.get("ended")) and r["ended"] > end:
        return "Running"
    return st


def _killer_name(r, kind):
    mon = _strip_level(r.get("killerMon"))
    if kind == "wild":
        return f"Wild {mon}" if mon else "Wild Pokemon"
    t = r.get("killerTrainer")
    return (t.strip() if isinstance(t, str) else "") or mon


def live_session(rows, sess, now=None):
    """A stream session (the launcher's Start session, 2026-12-18): what happened between pressing Start and End, for
    the Play tab's Session panel, its recap and the overlay's Session card (?show=live). sess: {"id", "start", "end"
    (None while it's going), "title", "breaks": [{"start", "end" (None while on it)}]}. rows: the log's views.

    The session's attempts are the ones started in it and the one carried in (going when it started); a run that ended
    after End counts as still going. Time on breaks isn't play time.

    {"id", "title", "start", "end", "live", "elapsed" (start to end or now), "breakTime", "playTime", "breaks" (how
     many), "onBreak", "breakStart", "attempts", "deaths", "wins", "resets", "carried" (1 if an attempt was going at
     the start), "running": brief of the attempt going now, "best": brief of the furthest attempt (None if none got
     anywhere), "bossWins": big fights won during the session, "deathsBy": [{"id", "label", "count"}] most first,
     "killers": [{"name", "count"}], "avgDeathLevel", "perHour": attempts per hour played (from 10 minutes),
     "games": [{"name", "count"}], "pbs" (pbs_between), "firsts" (firsts_between, beaten during the session),
     "strip": [{"id", "n", "status", "badges", "level", "best"}] the latest SESSION_STRIP, oldest first, "generated"}"""
    now = time.time() if now is None else now
    start = sess["start"]
    end = sess.get("end") if _num(sess.get("end")) else None
    until = max(start, end if end is not None else now)
    brk = session_breaks(sess, until)
    open_break = end is None and any(not _num(b.get("end")) for b in sess.get("breaks") or [] if isinstance(b, dict))
    break_time = sum(e - s for s, e in brk)
    mine, carried = session_rows(rows, start, until)
    st = {id(r): _status_at(r, until) for r in mine}
    count = lambda s: sum(1 for r in mine if st[id(r)] == s)
    known = {}
    for r in rows:
        for m in r.get("milestones") or []:
            if isinstance(m, dict) and m.get("name") and m.get("group") in BOSS_GROUPS:
                known.setdefault(fold(m["name"]), m["group"])
    died = [r for r in mine if st[id(r)] == "Died"]
    kinds = [(_death_kind(r, known) or "unknown") for r in died]
    order = {k: i for i, (k, _) in enumerate(DEATH_CAUSES)}
    deaths_by = sorted(({"id": k, "label": label, "count": kinds.count(k)} for k, label in DEATH_CAUSES
                        if kinds.count(k)), key=lambda x: (-x["count"], order[x["id"]]))
    games = {}
    for r in mine:
        k = f"{r.get('gameName') or r.get('game') or '?'} {r.get('rulesetName') or ''}".strip()
        games[k] = games.get(k, 0) + 1
    boss_wins = 0
    early = set()   # (attempt id, boss) won before the session: not a first of this session
    for r in mine:
        for m in r.get("milestones") or []:
            if not isinstance(m, dict) or m.get("group") not in BOSS_GROUPS:
                continue
            t = m.get("t")
            if _num(t) and not start <= t <= until or not _num(t) and r.get("id") in carried:
                early.add((r.get("id"), fold(m.get("name") or "")))
                continue
            boss_wins += 1
    best = _best(mine)
    running = max((r for r in mine if st[id(r)] == "Running" and r.get("status") == "Running"),
                  key=_last_active, default=None) if end is None else None
    levels = [r["level"] for r in died if _num(r.get("level")) and r["level"] > 0]
    played = max(0, until - start - break_time)
    # a carried-in attempt counts as the session's for new PBs and first-time wins (as if started at the start)
    shifted = [dict(r, started=start) if r.get("id") in carried else r for r in rows]
    firsts = [f for f in firsts_between(shifted, start, until + 1)
              if ((f.get("attempt") or {}).get("id"), fold(f["name"])) not in early]
    slim = lambda a: {k: (a or {}).get(k) for k in ("id", "n")}
    return {
        "id": sess.get("id"), "title": sess.get("title") or "", "start": start, "end": end, "live": end is None,
        "elapsed": round(until - start), "breakTime": round(break_time), "playTime": round(played),
        "breaks": len(brk), "onBreak": open_break, "breakStart": brk[-1][0] if open_break and brk else None,
        "attempts": len(mine), "deaths": count("Died"), "wins": count("Won"), "resets": count("Reset"),
        "carried": len(carried), "running": brief(running), "best": brief(best), "bossWins": boss_wins,
        "deathsBy": deaths_by,
        "killers": _count((_killer_name(r, k) for r, k in zip(died, kinds)), n=SESSION_KILLERS),
        "avgDeathLevel": round(sum(levels) / len(levels), 1) if levels else None,
        "perHour": round(len(mine) * 3600 / played, 1) if played >= 600 and mine else None,
        "games": [{"name": k, "count": v} for k, v in sorted(games.items(), key=lambda kv: -kv[1])],
        "pbs": [dict(g, records=[dict(x, attempt=slim(x.get("attempt"))) for x in g["records"]])
                for g in pbs_between(shifted, start, until + 1)],
        "firsts": [{"name": f["name"], "gameName": f["gameName"], "rulesetName": f["rulesetName"],
                    "n": (f.get("attempt") or {}).get("n")} for f in firsts],
        "strip": [{"id": r.get("id"), "n": r.get("n"), "status": st[id(r)], "badges": r.get("badges") or 0,
                   "level": r.get("level") or 0, "best": bool(best) and r is best} for r in mine[-SESSION_STRIP:]],
        "generated": int(now),
    }


# ---------------------------------------------------------------- the overlay's Personal bests card
PB_RECENT = 300   # seconds after a run ends that the PB card still calls the records it set new (its recap moment)
# the order the card's "New PB!" names a run's new records in: the one that matters most first
PB_NEW_ORDER = ("furthest", "fastestWin", "split", "playtime", "badges", "level", "trainers")


def has_tag(r, name):
    """True when the attempt carries the tag name: the whole tag in any case or accents, spaces squeezed and a leading #
    ignored ("race" is not "race practice"). The launcher's Attempt log filters with the same rule (attempts.has_tag)."""
    want = fold(" ".join(str(name or "").split()).lstrip("#"))
    tags = r.get("tags")
    return bool(want) and isinstance(tags, list) and any(
        isinstance(t, str) and fold(" ".join(t.split()).lstrip("#")) == want for t in tags)


def _new_rank(x):
    cid = x.get("id") or ""
    k = "split" if cid.startswith("split") else cid
    return PB_NEW_ORDER.index(k) if k in PB_NEW_ORDER else len(PB_NEW_ORDER)


def pb_card(rows, run=None, tag=None, game=None, ruleset=None, now=None):
    """The stream overlay's Personal bests card (?show=pb, 2026-12-15): the records of one game and mode, for a
    "my PBs" scene. It follows `run` (the attempt the overlay is about, pick_run), else the attempt played last;
    game (and ruleset) pin it to one, the game's latest played mode when only game is given. tag keeps only the
    attempts with that tag (has_tag): "my race PBs". Records go by pb_group like records() (a parallel run counts
    with its ruleset, a Custom setup is its own).

    {"game", "gameName", "ruleset", "rulesetName", "setup", "tag" (as spelled on the latest attempt with it, or None),
     "attempts", "wins", "deaths", "dayStreak" (days played in a row up to today or yesterday), "sinceBest" (attempts
     since the furthest run), "furthest", "longest", "fastestWin": {"text", "value", "n", "id", "status", "previous",
     "new"} or None, "splits": [{"badge", "text", "value", "n", "id", "previous", "new"}] (fastest to each badge,
     in badge order), "run": {"id", "n", "status"} of the attempt whose records are new (going now, or over less than
     PB_RECENT ago) or None, "newPbs": new_pbs of that attempt (furthest first, PB_NEW_ORDER; with a new furthest run
    its most badges, highest level and most trainers left out, as part of it), "generated"}.
    "new" marks a record that attempt set by beating an earlier one (a first attempt of a game and mode sets none,
    like new_pbs). "attempts" is 0 with nothing to show (no attempts, or none with the tag)."""
    now = now or time.time()
    want = " ".join(str(tag or "").split()).lstrip("#").strip() or None
    if game:
        pool = [r for r in rows if r.get("game") == game
                and (not ruleset or ruleset in (pb_group(r)[1], base_ruleset(r.get("ruleset"))))]
        anchor = max(pool, key=_last_active, default=None)
    else:
        anchor = run or max(rows, key=_last_active, default=None)
    key = pb_group(anchor) if anchor else None
    mine = [r for r in chrono(rows) if key and pb_group(r) == key]
    tagged = [r for r in mine if has_tag(r, want)] if want else mine
    spelled = want
    if want:
        for r in tagged:      # oldest first: the latest attempt's spelling wins
            spelled = next(t for t in r["tags"] if isinstance(t, str) and has_tag({"tags": [t]}, want)).strip()
    head = (tagged or mine or [anchor or {}])[-1]
    out = {"game": key[0] if key else game, "gameName": head.get("gameName"),
           "ruleset": key[1] if key else ruleset,
           "rulesetName": head.get("rulesetName") if head.get("setup") or not key else logdata_name(key[1]),
           "setup": head.get("setup"), "tag": spelled, "attempts": len(tagged),
           "wins": sum(r.get("status") == "Won" for r in tagged),
           "deaths": sum(r.get("status") == "Died" for r in tagged),
           "dayStreak": 0, "sinceBest": 0, "furthest": None, "longest": None, "fastestWin": None, "splits": [],
           "run": None, "newPbs": [], "generated": int(now)}
    if not tagged:
        return out
    st = streaks(tagged, now)
    out["dayStreak"], out["sinceBest"] = st["playDays"]["current"], st["attemptsSinceBest"]
    # the attempt whose records count as new: the run the overlay is about when it's in here, else the latest one
    subject = next((r for r in tagged if run and r.get("id") == run.get("id")), None) or tagged[-1]
    if not (subject.get("status") == "Running" or (subject.get("ended") and now - subject["ended"] <= PB_RECENT)):
        subject = None
    fresh = sorted(new_pbs(tagged, subject), key=_new_rank) if subject else []
    new_ids = {x["id"] for x in fresh}
    if "furthest" in new_ids:   # the furthest run says it: more badges, a higher level, more trainers are part of it
        fresh = [x for x in fresh if x["id"] not in ("badges", "level", "trainers")]
    recs = records(tagged)[0]["records"]

    def entry(cid):
        x = recs.get(cid)
        if not x:
            return None
        a = x.get("attempt") or {}
        is_new = bool(subject and a.get("id") == subject.get("id") and x.get("previous")
                      and (cid in new_ids or cid.startswith("split")))
        return {"text": x["text"], "value": x["value"], "n": a.get("n"), "id": a.get("id"), "status": a.get("status"),
                "previous": x.get("previous"), "new": is_new}

    out.update(furthest=entry("furthest"), longest=entry("playtime"), fastestWin=entry("fastestWin"),
               splits=[dict(entry(c["id"]), badge=c["badge"]) for c in SPLIT_CATEGORIES if c["id"] in recs],
               run={k: subject.get(k) for k in ("id", "n", "status")} if subject else None,
               newPbs=[{k: x.get(k) for k in ("id", "label", "text", "previousText", "previousAttempt")} for x in fresh])
    return out


# ---------------------------------------------------------------- splits: time per gym against your PB (2026-12-18)
# LiveSplit-style badge splits. attempts.note_split stamps each badge with the run's in-game time; a "segment" is the
# time from one badge to the next (badge 1: from the start). For one game and mode (pb_group) this works out, badge by
# badge, the fastest segment ever (gold), the median segment, your PB run's time, the fastest time to the badge and
# the sum of best segments, and puts a run against them: where it's ahead or behind and the gold segments it set.
SPLIT_COMPARE = ("pb", "best", "sob", "median")
SPLIT_COMPARE_LABELS = {"pb": "PB run", "best": "Best splits", "sob": "Sum of best", "median": "Median run"}
SPLIT_GAP_MIN = 30   # seconds a PB run's segment must be slower than your best for "where your PB run loses time"


def segment_time(r, badge):
    """In-game seconds from the attempt's previous badge to this one (badge 1: from the start), or None when either
    time is missing (a badge it jumped to, or a log from before splits were kept)."""
    end = split_time(r, badge)
    if end is None:
        return None
    if badge == 1:
        return end
    start = split_time(r, badge - 1)
    return end - start if start is not None and end > start else None


def _median(xs):
    s = sorted(xs)
    n = len(s)
    if not n:
        return None
    return s[n // 2] if n % 2 else int(round((s[n // 2 - 1] + s[n // 2]) / 2))


def split_pb_run(rows):
    """The run splits are compared with ("PB run"): of the attempts with a time for their latest badge, the one with
    the most badges, and of those the fastest to it (then the earlier attempt). None with no such attempt."""
    cands = [r for r in rows if (r.get("badges") or 0) > 0 and split_time(r, r["badges"]) is not None]
    return min(cands, key=lambda r: (-r["badges"], split_time(r, r["badges"]), r.get("started") or 0, r.get("n") or 0),
               default=None)


def _split_cap(rows, game):
    return 16 if game in ("gold", "silver", "crystal") or any(r.get("gen") == 2 for r in rows) else 8


def splits(rows, run=None, game=None, ruleset=None, now=None):
    """Badge splits for one game and mode: the game and mode of `run` (else of game/ruleset, else of the attempt
    played last). run, when given, is put against the others (its own times never count in the comparisons).

    {"game", "gameName", "ruleset", "rulesetName", "setup", "cap" (8, or 16 for Gold/Silver/Crystal), "attempts",
     "timed" (attempts with at least one badge time),
     "pbRun": {"id", "n", "status", "badges", "time"} or None (split_pb_run of the others),
     "badges": [{"badge", "leader", "label", "arrived", "reached", "passRate" (finished runs: died or won, like
        funnel), "best": {"seg", "n", "id"} (fastest segment) or None, "fastest": {"time", "n", "id"} (fastest to the
        badge) or None, "median" (median segment) or None, "segRuns" (segments timed), "pb": {"time", "seg"} or None,
        "sob" (sum of best segments up to here) or None, "medianCum" (sum of median segments) or None,
        "cmp": {"pb", "best", "sob", "median"} (the time to the badge each comparison expects, or None),
        "gap" (pb seg - best seg) or None}] for badges 1..cap,
     "shown" (badges with any time, plus the next one, at most cap: what a table of your splits lists),
     "sumOfBest": {"badge", "time"} (the deepest badge every segment up to has a best for) or None,
     "possible": {"badge", "fastest", "sob", "save", "n"} (fastest to that badge against the sum of best) or None,
     "biggestGap": {"badge", "label", "pb", "best", "n", "gap"} (the segment your PB run loses the most time in,
        SPLIT_GAP_MIN or more) or None,
     "run": {"id", "n", "status", "badges", "playtime", "splits": [{"badge", "time", "seg", "delta": {comparison:
        seconds, minus is ahead}, "segDelta" (against the best segment), "gold" (beat every earlier segment),
        "first" (no earlier time to beat)}], "current": {"badge", "seg" (time on it so far), "best", "cmp",
        "over": {comparison: seconds past it, or None}} or None} or None,
     "generated"}. None when there's nothing to go on (no attempts in that game and mode)."""
    now = now or time.time()
    if run:
        key = pb_group(run)
    else:
        pool = [r for r in rows if (not game or r.get("game") == game)
                and (not ruleset or ruleset in (pb_group(r)[1], base_ruleset(r.get("ruleset"))))]
        anchor = max(pool, key=_last_active, default=None)
        if not anchor:
            return None
        key = pb_group(anchor)
    mine = [r for r in chrono(rows) if pb_group(r) == key]
    if not mine:
        return None
    others = [r for r in mine if not run or r.get("id") != run.get("id")]
    head = mine[-1]
    g = key[0]
    cap = _split_cap(mine, g)
    leaders = LEADERS.get(g) or []
    done = [r for r in mine if r.get("status") in ("Died", "Won")]
    got = [cap if r["status"] == "Won" else min(r.get("badges") or 0, cap) for r in done]
    pb = split_pb_run(others)
    out_badges, sob, med_cum, deepest_sob = [], 0, 0, None
    for k in range(1, cap + 1):
        segs = [(segment_time(r, k), r) for r in others]
        segs = [(s, r) for s, r in segs if s is not None]
        tos = [(split_time(r, k), r) for r in others]
        tos = [(t, r) for t, r in tos if t is not None]
        best = min(segs, key=lambda x: (x[0], x[1].get("started") or 0, x[1].get("n") or 0), default=None)
        fast = min(tos, key=lambda x: (x[0], x[1].get("started") or 0, x[1].get("n") or 0), default=None)
        med = _median([s for s, _ in segs])
        sob = sob + best[0] if sob is not None and best else None
        med_cum = med_cum + med if med_cum is not None and med is not None else None
        if sob is not None:
            deepest_sob = (k, sob)
        pb_t, pb_s = (split_time(pb, k), segment_time(pb, k)) if pb else (None, None)
        leader = leaders[k - 1] if k <= len(leaders) else None
        arrived, reached = sum(x >= k - 1 for x in got), sum(x >= k for x in got)
        out_badges.append({
            "badge": k, "leader": leader, "label": f"Badge {k}" + (f" ({leader})" if leader else ""),
            "arrived": arrived, "reached": reached, "passRate": round(reached / arrived, 4) if arrived else None,
            "best": {"seg": best[0], "n": best[1].get("n"), "id": best[1].get("id")} if best else None,
            "fastest": {"time": fast[0], "n": fast[1].get("n"), "id": fast[1].get("id")} if fast else None,
            "median": med, "segRuns": len(segs),
            "pb": {"time": pb_t, "seg": pb_s} if pb_t is not None else None,
            "sob": sob, "medianCum": med_cum,
            "cmp": {"pb": pb_t, "best": fast[0] if fast else None, "sob": sob, "median": med_cum},
            "gap": pb_s - best[0] if pb_s is not None and best else None})
    timed_to = max([x["badge"] for x in out_badges if x["fastest"]] or [0])
    # a run that's into new ground lists its own badges too
    run_to = (run.get("badges") or 0) if run else 0
    shown = min(cap, max(timed_to, run_to) + 1)
    possible = None
    if deepest_sob:
        k, s = deepest_sob
        f = out_badges[k - 1]["fastest"]
        if f:
            possible = {"badge": k, "fastest": f["time"], "sob": s, "save": f["time"] - s, "n": f["n"]}
    gaps = [x for x in out_badges if x["gap"] is not None and x["gap"] >= SPLIT_GAP_MIN]
    big = max(gaps, key=lambda x: (x["gap"], -x["badge"]), default=None)
    out = {"game": g, "gameName": head.get("gameName"), "ruleset": key[1],
           "rulesetName": head.get("rulesetName") if head.get("setup") else logdata_name(key[1]),
           "setup": head.get("setup"), "cap": cap, "attempts": len(mine),
           "timed": sum(1 for r in mine if any(split_time(r, k) is not None for k in range(1, cap + 1))),
           "pbRun": {"id": pb.get("id"), "n": pb.get("n"), "status": pb.get("status"), "badges": pb.get("badges"),
                     "time": split_time(pb, pb["badges"])} if pb else None,
           "badges": out_badges, "shown": shown,
           "sumOfBest": {"badge": deepest_sob[0], "time": deepest_sob[1]} if deepest_sob else None,
           "possible": possible,
           "biggestGap": {"badge": big["badge"], "label": big["label"], "pb": big["pb"]["seg"],
                          "best": big["best"]["seg"], "n": big["best"]["n"], "gap": big["gap"]} if big else None,
           "run": None, "generated": int(now)}
    if run:
        have = min(run.get("badges") or 0, cap)
        rs = []
        for k in range(1, have + 1):
            t, s = split_time(run, k), segment_time(run, k)
            if t is None:
                continue
            row = out_badges[k - 1]
            bs = row["best"]["seg"] if row["best"] else None
            rs.append({"badge": k, "time": t, "seg": s,
                       "delta": {c: (t - row["cmp"][c]) if row["cmp"][c] is not None else None for c in SPLIT_COMPARE},
                       "segDelta": s - bs if s is not None and bs is not None else None,
                       "gold": bool(s is not None and bs is not None and s < bs),
                       "first": bool(s is not None and bs is None)})
        cur = None
        pt = run.get("playtime")
        base = 0 if have == 0 else split_time(run, have)
        if run.get("status") == "Running" and have < cap and isinstance(pt, (int, float)) and base is not None \
                and pt >= base:
            row = out_badges[have]
            cur = {"badge": have + 1, "seg": pt - base, "best": row["best"]["seg"] if row["best"] else None,
                   "cmp": row["cmp"],
                   "over": {c: (pt - row["cmp"][c]) if row["cmp"][c] is not None and pt > row["cmp"][c] else None
                            for c in SPLIT_COMPARE}}
        out["run"] = {"id": run.get("id"), "n": run.get("n"), "status": run.get("status"), "badges": have,
                      "playtime": pt, "splits": rs, "current": cur}
    return out


def splits_card(rows, run=None, game=None, ruleset=None, now=None):
    """The stream overlay's Splits card (?show=splits): splits() for the game and mode the overlay follows (run, from
    pick_run) unless game (and ruleset) pin one, with the run put against them while it's going or for PB_RECENT
    after it ends; otherwise the card shows your PB run's splits. None with no attempts."""
    now = now or time.time()
    if game and not (run and run.get("game") == game
                     and (not ruleset or ruleset in (pb_group(run)[1], base_ruleset(run.get("ruleset"))))):
        run = None
    subject = run if run and (run.get("status") == "Running"
                              or (run.get("ended") and now - run["ended"] <= PB_RECENT)) else None
    if subject:
        return splits(rows, subject, now=now)
    if run and not game:
        game, ruleset = pb_group(run)
    return splits(rows, None, game=game, ruleset=ruleset, now=now)


def splits_table(rows, now=None):
    """splits() for every game and mode in rows that has a badge time, the most played first (the Stats tab)."""
    keys = {}
    for r in rows:
        keys.setdefault(pb_group(r), []).append(r)
    out = []
    for (g, rs), items in sorted(keys.items(), key=lambda kv: -len(kv[1])):
        if any(split_time(r, k) is not None for r in items for k in range(1, SPLIT_MAX + 1)):
            s = splits(items, None, game=g, ruleset=rs, now=now)
            if s:
                out.append(s)
    return out


def clock(seconds):
    """3725 -> '1:02:05'; None -> ''."""
    if seconds is None:
        return ""
    s = max(0, int(seconds))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


_NOTE_RE = re.compile(r"^\[(?P<time>\d+:\d\d:\d\d)(?: · (?P<where>[^\]]*))?\] ?(?P<text>.*)$")


def note_line(text, playtime=None, location=None):
    """One run note as a line of the attempt's notes: '[1:02:05 · Route 30] Brock has Mega Punch'.
    Without a play time the note is kept as plain text."""
    text = " ".join(str(text or "").split())
    if not text:
        return ""
    if playtime is None:
        return text
    where = " ".join(str(location or "").replace("]", ")").split())
    return f"[{clock(playtime)}{' · ' + where if where else ''}] {text}"


def add_note(notes, text, playtime=None, location=None):
    """The attempt's notes with one more line at the end (notes is the attempt log's "notes" string)."""
    line = note_line(text, playtime, location)
    if not line:
        return notes or ""
    return f"{notes.rstrip()}\n{line}" if (notes or "").strip() else line


def parse_notes(notes):
    """[{"time": "1:02:05" or None, "where": str or None, "text"}] for each non-empty line."""
    out = []
    for ln in str(notes or "").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        m = _NOTE_RE.match(ln)
        out.append({"time": m["time"], "where": m["where"] or None, "text": m["text"]} if m
                   else {"time": None, "where": None, "text": ln})
    return out


def _killer_line(r):
    trainer, mon = r.get("killerTrainer"), r.get("killerMon")
    if trainer and mon:
        return f"{trainer}'s {mon}"
    return trainer or mon or None


def recap(rows, rec_id=None, now=None):
    """The end-of-run card for one attempt (rec_id; default: the latest finished attempt).
    Everything is also in "lines", ready to show as text. None when there's no such attempt."""
    if rec_id:
        r = next((x for x in rows if x.get("id") == rec_id), None)
    else:
        done = [x for x in rows if x.get("status") in FINISHED]
        r = max(done, key=lambda x: (x.get("ended") or x.get("lastSeen") or x.get("started") or 0, x.get("n") or 0),
                default=None)
    if not r:
        return None
    same = [x for x in rows if pb_group(x) == pb_group(r)]
    ranked = sorted(same, key=progress_key, reverse=True)
    rank = next(i for i, x in enumerate(ranked, 1) if x.get("id") == r.get("id"))
    died = [x for x in same if x.get("status") == "Died" and x.get("id") != r.get("id")]
    lv = [x["level"] for x in died if x.get("level")]
    pt = [x["playtime"] for x in died if x.get("playtime")]
    killer = _killer_line(r)
    status = r.get("status")
    if status == "Won":
        headline = "You beat the game!"
    elif status == "Died":
        headline = f"Knocked out by {killer}" if killer else "Knocked out"
        if r.get("location"):
            headline += f" at {r['location']}"
    elif status == "Reset":
        headline = "Run reset"
    else:
        headline = "Run in progress"
    team = [m for m in (r.get("team") or []) if isinstance(m, dict) and m.get("name")]
    if not team and r.get("lead"):
        team = [{"name": _strip_level(r["lead"]), "level": r.get("level")}]
    pbs = new_pbs(rows, r)
    card = {
        "id": r.get("id"), "attempt": r.get("n"), "status": status, "headline": headline, "ended": r.get("ended"),
        "game": r.get("game"), "gameName": r.get("gameName"), "ruleset": r.get("ruleset"),
        "rulesetName": r.get("rulesetName"), "profile": r.get("profile"), "setup": r.get("setup"),
        "killer": {"trainer": r.get("killerTrainer"), "pokemon": r.get("killerMon"), "cause": r.get("cause") or None},
        "location": r.get("location"), "team": team, "starter": r.get("starter"),
        "badges": r.get("badges") or 0, "level": r.get("level"), "trainers": r.get("trainers") or 0,
        "milestones": [m.get("name") for m in r.get("milestones") or [] if m.get("name")],
        "furthest": r.get("furthest"),
        "time": {"playtime": r.get("playtime"), "playtimeText": clock(r.get("playtime")),
                 "wallClock": run_length(r, now), "wallClockText": clock(run_length(r, now))},
        "rank": rank, "of": len(same),
        "vsAverage": {"level": round(r["level"] - sum(lv) / len(lv), 1) if lv and r.get("level") else None,
                      "playtime": int(r["playtime"] - sum(pt) / len(pt)) if pt and r.get("playtime") else None},
        "newPbs": pbs, "notes": parse_notes(r.get("notes")),
    }
    lines = [f"Attempt {r.get('n')} · {r.get('gameName')} {r.get('rulesetName')}", headline]
    if card["killer"]["cause"]:
        lines.append(f"Cause: {card['killer']['cause']}")
    if team:
        lines.append("Team: " + ", ".join(f"{m['name']}{' Lv ' + str(m['level']) if m.get('level') else ''}" for m in team))
    lines.append(f"Badges: {card['badges']}" + (f" · Furthest: {r['furthest']}" if r.get("furthest") else ""))
    if r.get("playtime"):
        lines.append(f"Time: {clock(r['playtime'])}")
    lines.append(f"Run {rank} of {len(same)} for this " + ("custom setup" if r.get("setup") else "game and ruleset"))
    if pbs:
        lines.append("New PB: " + ", ".join(p["label"].lower() for p in pbs))
    lines += [f"Note: {n['text']}" for n in card["notes"]]
    card["lines"] = lines
    return card
