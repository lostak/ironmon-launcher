"""Run replays: one attempt's story as a timeline of moments, from its tracker events plus the attempts log.

replay(rec, events) -> {id, attempt: brief, moments, path, levels, summary, source}
  moments: [{kind, t, playtime, progress (0..1 along the run), title, detail, badges, level, lead, location, ...}]
    kinds: start, location, badge, trainer, boss, level, lead, evolved, caught, close_call, note, continued,
           death, won, reset
  path:    [{location, from, to}]  places in the order they were reached, with playtime spans
  levels:  [{playtime, level}]     the lead's level over the run (for a sparkline)
  summary: {badges, level, trainers, bosses, closeCalls, places, playtime, events}
Gen 3 events (tracker.jsonl) and Gen 1/2 events (gb.jsonl) are both read; with no events at all the replay is
built from the record alone (its milestones, notes, start and end), so every attempt has one.
"""
import ntpath, re  # ntpath: the tracker writes Windows paths; split them the same on any OS

from . import compute

CLOSE_CALL = 0.15          # won a fight with the lead at or under 15% HP
MILESTONE_GROUPS = ("Gym", "Elite 4", "Rival", "Boss")
# rooms and shops stay on the path but don't make the timeline: houses, marts, centres, labs, "2F" floors
INDOORS = re.compile(r"House|Mart\b|Pok[eé]mon Center|Pok[eé]Center|\bLab\b|\bB?\d+F$|Gate$", re.I)


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _mon(m):
    """{"species", "level"} -> 'Quilava Lv 17'."""
    if not isinstance(m, dict):
        return str(m) if m else None
    s = m.get("species") or m.get("name")
    lv = _num(m.get("level"))
    return f"{s} Lv {lv}" if s and lv else s


class _State:
    def __init__(self):
        self.badges = 0
        self.level = None
        self.lead = None
        self.location = None
        self.t0 = None


def replay(rec, events=(), now=None):
    """The replay of one attempt (a logdata.view() row) from its events (EventLog.for_attempt(rec["id"]))."""
    if not rec:
        return None
    game = rec.get("game")
    events = [e for e in events if isinstance(e, dict) and _num(e.get("t")) is not None]
    events.sort(key=lambda e: e["t"])
    st = _State()
    st.t0 = rec.get("started") or (events[0]["t"] if events else None)
    moments, levels, path = [], [], []
    seen_loc, trainers, bosses = set(), set(), set()
    last_pt = [0]

    def pt_of(e):
        p = _num(e.get("playtime"))
        if p is None and st.t0 is not None:
            p = max(0, int(e["t"] - st.t0))
        if p is not None:
            last_pt[0] = max(last_pt[0], p)
        return p

    def add(kind, e, title, detail=None, **extra):
        m = {"kind": kind, "t": e.get("t"), "playtime": pt_of(e) if e.get("t") is not None else None,
             "title": title, "detail": detail, "badges": st.badges, "level": st.level, "lead": st.lead,
             "location": st.location}
        m.update({k: v for k, v in extra.items() if v is not None})
        moments.append(m)
        return m

    def set_lead(lead, e, quiet=False):
        if not isinstance(lead, dict):
            return
        sp, lv = lead.get("species"), _num(lead.get("level"))
        if sp and st.lead and sp != st.lead and not quiet:
            add("lead", e, f"{sp} takes the lead", f"after {st.lead}")
        if sp:
            st.lead = sp
        if lv:
            if st.level and lv > st.level and (lv // 5) > (st.level // 5) and not quiet:
                add("level", e, f"{st.lead} reached Lv {lv}")
            if lv != st.level:
                levels.append({"playtime": pt_of(e), "level": lv})
            st.level = lv

    def set_location(loc, e):
        if not loc or loc == st.location:
            return
        if path:
            path[-1]["to"] = pt_of(e)
        path.append({"location": loc, "from": pt_of(e), "to": None})
        st.location = loc
        if loc not in seen_loc:
            seen_loc.add(loc)
            if len(seen_loc) > 1 and not INDOORS.search(loc):
                add("location", e, f"Reached {loc}")

    def set_badges(n, e):
        n = _num(n)
        if n is None or n <= st.badges:
            return
        leaders = compute.LEADERS.get(game) or []
        for b in range(st.badges + 1, int(n) + 1):
            st.badges = b
            add("badge", e, f"Badge {b}" + (f": {leaders[b - 1]}" if b <= len(leaders) else ""),
                compute.badge_label(b, game))

    def battle(e, b, outcome):
        if not isinstance(b, dict):
            return
        name = b.get("trainer")
        group = b.get("group")
        if b.get("wild") or not name:
            return
        key = (b.get("trainerId"), name)
        if outcome == "won" and key not in trainers:
            trainers.add(key)
            kind = "boss" if group in MILESTONE_GROUPS or b.get("final") else "trainer"
            if kind == "boss":
                bosses.add(name)
            # plain trainers are many; only bosses and close calls make the timeline
            enemy = _mon(b.get("enemy"))
            lead = e.get("lead") if isinstance(e.get("lead"), dict) else {}
            hp, mx = _num(lead.get("hp")), _num(lead.get("maxhp") or lead.get("maxHp"))
            close = hp is not None and mx and 0 < hp <= mx * CLOSE_CALL
            if kind == "boss":
                add("boss", e, f"Beat {name}", group, enemy=enemy, hp=hp, maxHp=mx)
            if close:
                add("close_call", e, f"Close call vs {name}", f"{st.lead or 'Lead'} left on {hp}/{mx} HP",
                    hp=hp, maxHp=mx)

    started_added = False
    for e in events:
        typ = e["type"]
        if not started_added:
            add("start", e, f"Attempt #{rec.get('n')} started",
                f"Seed {e.get('seed') or rec.get('seed')}" if (e.get("seed") or rec.get("seed")) else None)
            started_added = True
        if typ == "session":
            team = e.get("team")
            if isinstance(team, list) and team:
                set_lead(team[0] if isinstance(team[0], dict) else None, e, quiet=True)
            set_lead(e.get("lead"), e, quiet=True)
            set_badges(e.get("badges"), e)
            set_location(e.get("location"), e)
        elif typ == "status":
            set_lead(e.get("lead"), e)
            set_badges(e.get("badges"), e)
            set_location(e.get("location"), e)
        elif typ == "battle_end":
            set_lead(e.get("lead"), e)
            battle(e, e.get("battle"), e.get("outcome"))
        elif typ == "boss_defeated":
            name = e.get("trainer")
            if name and name not in bosses:
                bosses.add(name)
                add("boss", e, f"Beat {name}")
        elif typ == "starter":
            sp = e.get("species") or e.get("starter")
            if sp:
                st.lead = sp
                add("lead", e, f"Chose {sp}")
        elif typ == "caught":
            sp = e.get("species")
            if sp:
                add("caught", e, f"Caught {sp}")
        elif typ == "evolved":
            fr, to = e.get("from"), e.get("to")
            if to:
                if not st.lead or st.lead == fr:
                    st.lead = to
                add("evolved", e, f"{fr or 'Lead'} evolved into {to}")
        elif typ == "level_up":
            to = _num(e.get("to"))
            if to and (e.get("slot") in (None, 0, 1)):
                if st.level is None and _num(e.get("from")):
                    st.level = e["from"]
                set_lead({"species": e.get("species") or st.lead, "level": to}, e)
        elif typ == "badge":
            set_badges(e.get("count"), e)
        elif typ == "location":
            set_location(e.get("location") or e.get("name"), e)
        elif typ == "continued":
            add("continued", e, "Continued after a faint")
        elif typ == "game_over":
            set_lead(e.get("lead"), e, quiet=True)
            if e.get("location"):
                set_location(e["location"], e)
            res = e.get("result")
            if res == "won":
                add("won", e, "Became Champion!")
            else:
                b = e.get("battle") if isinstance(e.get("battle"), dict) else {}
                killer = b.get("trainer") or rec.get("killerTrainer")
                mon = _mon(b.get("enemy")) or rec.get("killerMon")
                shot = e.get("screenshot")
                add("death", e, _fainted(killer, mon),
                    " · ".join(x for x in (mon, st.location) if x) or e.get("reason"),
                    killer=killer, killerMon=mon, screenshot=ntpath.basename(shot) if isinstance(shot, str) else None)

    # what the log knows that the events may not
    if not started_added and st.t0 is not None:
        add("start", {"t": st.t0, "playtime": 0}, f"Attempt #{rec.get('n')} started",
            f"Seed {rec['seed']}" if rec.get("seed") else None)
    for ms in rec.get("milestones") or []:
        name = ms.get("name")
        if name and name not in bosses and ms.get("t"):
            bosses.add(name)
            add("boss", {"t": ms["t"]}, f"Beat {name}", ms.get("group"))
    for note in compute.parse_notes(rec.get("notes")):
        secs = _clock_secs(note.get("time"))
        add("note", {"t": None}, note.get("text") or "", note.get("where"), playtime_hint=secs)
    status = rec.get("status")
    end_t = rec.get("ended")
    kinds = {m["kind"] for m in moments}
    if status == "Died" and "death" not in kinds and end_t:
        add("death", {"t": end_t, "playtime": rec.get("playtime")},
            _fainted(rec.get("killerTrainer"), rec.get("killerMon")),
            " · ".join(x for x in (rec.get("killerMon"), rec.get("location")) if x) or rec.get("cause"),
            killer=rec.get("killerTrainer"), killerMon=rec.get("killerMon"), fromLog=True)
    elif status == "Won" and "won" not in kinds and end_t:
        add("won", {"t": end_t, "playtime": rec.get("playtime")}, "Became Champion!", fromLog=True)
    elif status == "Reset" and end_t and "death" not in kinds:
        add("reset", {"t": end_t, "playtime": rec.get("playtime")}, "Reset", fromLog=True)

    # notes carry their own clock; everything else is ordered by when it happened
    for m in moments:
        if m.get("playtime_hint") is not None:
            m["playtime"] = m.pop("playtime_hint")
        m.pop("playtime_hint", None)
    total = max([rec.get("playtime") or 0, last_pt[0]] + [m["playtime"] or 0 for m in moments])
    moments.sort(key=lambda m: (_order(m), m["playtime"] if m["playtime"] is not None else 0,
                                m["t"] or 0))
    # a run that ended in a death and was only "continued" on its way to a new seed ends at the death
    while status == "Died" and len(moments) > 1 and moments[-1]["kind"] == "continued":
        moments.pop()
    for m in moments:
        m["progress"] =round((m["playtime"] or 0) / total, 4) if total else 0.0
    if path:
        path[-1]["to"] = total or path[-1]["from"]
    brief = compute.brief(rec)
    return {
        "id": rec.get("id"),
        "attempt": brief,
        "moments": moments,
        "path": path,
        "levels": levels,
        "summary": {"badges": max(st.badges, rec.get("badges") or 0),
                    "level": max(st.level or 0, rec.get("level") or 0) or None,
                    "trainers": max(len(trainers), rec.get("trainers") or 0), "bosses": sum(m["kind"] == "boss" for m in moments),
                    "closeCalls": sum(m["kind"] == "close_call" for m in moments), "places": len(seen_loc),
                    "playtime": total, "events": len(events)},
        "source": "events" if events else "log",
    }


def _fainted(killer, mon):
    """'Fainted to Leader Brawly', 'Fainted to a wild Bagon', 'Fainted'."""
    if killer and killer.lower().startswith("wild"):
        sp = compute._strip_level(mon).split(" Lv ")[0] if mon else None
        return f"Fainted to a wild {sp}" if sp else "Fainted to a wild Pokemon"
    return "Fainted" + (f" to {killer}" if killer else "")


def _order(m):
    """Start first and an end taken from the log last, whatever their clocks say; the rest by when they happened."""
    return 0 if m["kind"] == "start" else 2 if m.get("fromLog") else 1


def _clock_secs(s):
    try:
        h, mi, se = (int(x) for x in str(s).split(":"))
        return h * 3600 + mi * 60 + se
    except ValueError:
        return None
