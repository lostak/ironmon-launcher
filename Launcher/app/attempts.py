"""The local attempt log: built automatically from tracker events, with your own notes on top."""
import csv
import re
import io
import json
import os
import threading
import time

from . import catalog, core

LOG_FILE = os.path.join(core.DATA, "attempts.json")
with open(os.path.join(core.APP_DIR, "gbdata.json"), encoding="utf-8") as _f:
    GBDATA = json.load(_f)

CAUSES = ["Crit", "Bad RNG / miss", "Misplay", "Status (sleep, para, burn, poison)", "Underleveled",
          "Unknown moveset / ability", "Wild Pokemon", "Softlock / reset", "Other"]
MILESTONE_GROUPS = ("Gym", "Elite 4", "Rival", "Boss")
# Gen 1/2 trainer classes that count as milestones (gyms, E4, champion, rivals, bosses)
GB_MILESTONES = {
    1: {"Brock": "Gym", "Misty": "Gym", "Lt Surge": "Gym", "Erika": "Gym", "Koga": "Gym", "Sabrina": "Gym", "Blaine": "Gym",
        "Giovanni": "Boss", "Lorelei": "Elite 4", "Bruno": "Elite 4", "Agatha": "Elite 4", "Lance": "Elite 4",
        "Rival1": "Rival", "Rival2": "Rival", "Rival3": "Elite 4"},
    2: {"Falkner": "Gym", "Bugsy": "Gym", "Whitney": "Gym", "Morty": "Gym", "Chuck": "Gym", "Jasmine": "Gym", "Pryce": "Gym",
        "Clair": "Gym", "Brock": "Gym", "Misty": "Gym", "Lt Surge": "Gym", "Erika": "Gym", "Janine": "Gym", "Sabrina": "Gym",
        "Blaine": "Gym", "Blue": "Gym", "Will": "Elite 4", "Koga": "Elite 4", "Bruno": "Elite 4", "Karen": "Elite 4",
        "Champion": "Elite 4", "Rival1": "Rival", "Rival2": "Rival", "Red": "Boss"},
}
CLASS_RENAME = {"Rival1": "Rival", "Rival2": "Rival", "Rival3": "Champion (Rival)", "Champion": "Champion Lance",
                "Lt Surge": "Lt. Surge", "Pokemon Prof": "Prof. Oak", "Cooltrainerm": "Cooltrainer", "Cooltrainerf": "Cooltrainer",
                "Gruntm": "Rocket Grunt", "Gruntf": "Rocket Grunt", "Executivem": "Rocket Executive",
                "Executivef": "Rocket Executive", "Psychic T": "Psychic", "Blackbelt T": "Blackbelt",
                "Swimmerm": "Swimmer", "Swimmerf": "Swimmer", "Pokefanm": "Pokefan", "Pokefanf": "Pokefan",
                "Mysticalman": "Mystical Man"}
LEGACY_PROFILES = {"RSE Kaizo": "emerald-kaizo"}

_lock = threading.RLock()


def _blank():
    return {"version": 1, "attempts": {}, "offsets": {}}


def load():
    return core.load_json(LOG_FILE, _blank())


def save(db):
    core.save_json(LOG_FILE, db)
    from . import backup
    backup.soon()


def resolve_profile(name):
    """Event 'profile' is a profile id (Gen 1/2) or a settings-file stem (Gen 3)."""
    if not name:
        return None
    if "-" in name and name.split("-", 1)[0] in catalog.GAME:
        return name
    if name in LEGACY_PROFILES:
        return LEGACY_PROFILES[name]
    import re
    m = re.match(r"^(.*) run-([a-z0-9]+)$", name)  # an extra run's stem: "Emerald Kaizo run-r4k2q"
    if m:
        base = resolve_profile(m.group(1))
        return f"{base}@{m.group(2)}" if base else None
    for g in catalog.GAMES:
        for rs in catalog.RULESET_INFO:
            if catalog.profile_name(g["id"], rs) == name:
                return catalog.profile_id(g["id"], rs)
    return None


def _new(pid, n, t):
    game_id, rs_id = catalog.split_profile(pid)
    return {
        "id": f"{pid}#{n}", "profile": pid, "game": game_id, "ruleset": catalog.base_ruleset(rs_id),
        "run": catalog.run_of(rs_id), "gen": (catalog.GAME.get(game_id) or {}).get("gen"),
        "n": n, "started": t, "ended": None, "lastSeen": t, "status": "Running",
        "starter": None, "lead": None, "level": None, "badges": 0, "location": None, "playtime": None,
        "furthest": None, "milestones": [], "trainers": 0, "killerTrainer": None, "killerMon": None,
        "seed": None, "cause": "", "notes": "", "edits": {},
    }


def _get(db, pid, n, t):
    key = f"{pid}#{n}"
    rec = db["attempts"].get(key)
    if rec is None:
        rec = _new(pid, n, t)
        db["attempts"][key] = rec
        # Any older attempt of this profile that never recorded a death was reset/abandoned
        for other in db["attempts"].values():
            if other["profile"] == pid and other["n"] < n and other["status"] == "Running":
                other["status"] = "Reset"
                other["ended"] = other["lastSeen"]
    return rec


# ---------------------------------------------------------------- name lookups for Gen 1/2 raw ids
def _gbtable(ev):
    if ev.get("gen") == 1:
        return GBDATA["gen1"]
    return GBDATA["gen2_crystal"] if ev.get("variant") == "c" else GBDATA["gen2_gold"]


def _gb_species(ev, sid):
    return _gbtable(ev)["species"].get(str(sid)) if sid else None


def _gb_location(ev):
    tbl = _gbtable(ev)["maps"]
    if ev.get("gen") == 1:
        return tbl.get(str(ev.get("mapId")))
    return tbl.get(f"{ev.get('mapGroup')}:{ev.get('mapId')}")


def _gb_class(ev, cid):
    raw = _gbtable(ev)["classes"].get(str(cid))
    return raw


def normalize(ev):
    """Turns a Gen 1/2 event (raw ids) into the same shape the Gen 3 tracker bridge writes."""
    if ev.get("gen") not in (1, 2) or ev.get("src") == "gen12":
        return ev
    lead = ev.get("lead")
    if lead:
        lead["species"] = _gb_species(ev, lead.get("speciesId")) or f"#{lead.get('speciesId')}"
    if "mapId" in ev:
        ev["location"] = _gb_location(ev)
    b = ev.get("battle")
    if b:
        enemy = _gb_species(ev, b.get("enemyId"))
        if enemy:
            b["enemy"] = {"species": enemy, "level": b.get("enemyLevel")}
        if not b.get("wild"):
            raw = _gb_class(ev, b.get("classId")) or "Trainer"
            b["group"] = GB_MILESTONES[ev["gen"]].get(raw, "Other")
            b["trainer"] = CLASS_RENAME.get(raw, raw)
    return ev


def tidy_trainer(name):
    """'LEADER Roxanne' -> 'Leader Roxanne' (Gen 3 class names are all caps)."""
    return " ".join(w.capitalize() if w.isupper() and len(w) > 1 else w for w in str(name).split())


def clean_event(ev):
    """The event with any field of the wrong shape dropped, or None if it isn't an event at all. The tracker
    file is written by Lua scripts (and could be edited by hand): one odd line must never stop the log."""
    if not isinstance(ev, dict):
        return None
    ev = dict(ev)
    for k in ("lead", "battle"):
        if k in ev and not isinstance(ev[k], dict):
            del ev[k]
    b = ev.get("battle")
    if b is not None and "enemy" in b and not isinstance(b["enemy"], dict):
        ev["battle"] = {k: v for k, v in b.items() if k != "enemy"}
    for k in ("location", "seed", "trainer", "result", "outcome", "type", "profile"):
        if k in ev and ev[k] is not None and not isinstance(ev[k], (str, int)):
            del ev[k]
    if "badges" in ev and (isinstance(ev["badges"], bool) or not isinstance(ev["badges"], int)):
        del ev["badges"]
    if "t" in ev and (isinstance(ev["t"], bool) or not isinstance(ev["t"], (int, float))):
        del ev["t"]
    return ev


def apply_event(db, ev):
    ev = clean_event(ev)
    if ev is None:
        return
    pid = resolve_profile(ev.get("profile"))
    n = ev.get("attempt")
    if not pid or not isinstance(n, int) or n < 1:
        return
    ev = normalize(ev)
    t = ev.get("t") or int(time.time())
    rec = _get(db, pid, n, t)
    rec["lastSeen"] = max(rec["lastSeen"] or t, t)
    if ev.get("seed"):
        rec["seed"] = ev["seed"]
    lead = ev.get("lead")
    if lead and lead.get("species"):
        if not rec["starter"]:
            rec["starter"] = lead["species"]
        rec["lead"] = lead["species"]
        if lead.get("level"):
            rec["level"] = lead["level"]
    if isinstance(ev.get("badges"), int):
        rec["badges"] = max(rec["badges"] or 0, ev["badges"])
    if ev.get("location"):
        rec["location"] = ev["location"]
    if ev.get("playtime"):
        rec["playtime"] = ev["playtime"]
    typ = ev.get("type")
    b = ev.get("battle") or {}
    if typ == "battle_end" and ev.get("outcome") == "won" and not b.get("wild"):
        rec["trainers"] += 1
        if b.get("group") in MILESTONE_GROUPS and b.get("trainer"):
            name = tidy_trainer(b["trainer"])
            rec["milestones"].append({"name": name, "group": b["group"], "t": t})
            rec["furthest"] = name
    elif typ == "game_over":
        rec["ended"] = t
        if ev.get("result") == "won":
            rec["status"] = "Won"
        else:
            rec["status"] = "Died"
            if b.get("wild"):
                rec["killerTrainer"] = "Wild Pokemon"
            elif b.get("trainer"):
                rec["killerTrainer"] = tidy_trainer(b["trainer"])
            enemy = b.get("enemy") or {}
            if enemy.get("species"):
                rec["killerMon"] = enemy["species"] + (f" (Lv {enemy['level']})" if enemy.get("level") else "")
            if b.get("wild") and not rec["cause"]:
                rec["cause"] = "Wild Pokemon"
    elif typ == "continued" and rec["status"] in ("Died", "Won"):
        rec["status"], rec["ended"] = "Running", None


def ingest():
    """Reads any new tracker events into the log. Cheap to call often."""
    with _lock:
        db = load()
        changed = False
        rolls = {}  # profile -> (attempt, seed) from the tracker's session events
        for path in (core.TRACKER_EVENTS, core.GB_EVENTS):
            if not os.path.exists(path):
                continue
            off = db["offsets"].get(path, 0)
            size = os.path.getsize(path)
            if size < off:
                off = 0
            if size == off:
                continue
            with open(path, "rb") as f:
                f.seek(off)
                chunk = f.read()
            end = chunk.rfind(b"\n") + 1  # only whole lines
            for line in chunk[:end].splitlines():
                try:
                    ev = json.loads(line.decode("utf-8", "replace"))
                    apply_event(db, ev)
                    if isinstance(ev, dict) and ev.get("type") == "session" and isinstance(ev.get("attempt"), int):
                        pid = resolve_profile(ev.get("profile"))
                        if pid and ev["attempt"] >= rolls.get(pid, (0, None))[0]:
                            rolls[pid] = (ev["attempt"], ev.get("seed"))
                except (ValueError, KeyError, TypeError, AttributeError, IndexError):
                    continue
            db["offsets"][path] = off + end
            changed = True
        if changed:
            save(db)
        if rolls:
            core.note_rolls(rolls)
        return db


def record_roll(pid, n, seed):
    with _lock:
        db = load()
        rec = _get(db, pid, n, int(time.time()))
        if seed:
            rec["seed"] = seed
        save(db)


# ---------------------------------------------------------------- edits from the UI
EDITABLE = {"cause", "notes", "starter", "level", "badges", "killerTrainer", "killerMon", "furthest", "status", "location"}


def view(rec):
    """The record as shown: automatic values with your edits on top."""
    out = dict(rec)
    out.update(rec.get("edits") or {})
    out["cause"] = rec.get("cause", "")
    out["notes"] = rec.get("notes", "")
    out["gameName"] = (catalog.GAME.get(rec.get("game")) or {}).get("name") or str(rec.get("game") or "Unknown")
    out["rulesetName"] = (catalog.RULESET_INFO.get(rec.get("ruleset")) or (str(rec.get("ruleset") or "Unknown"),))[0]
    out["runName"] = run_name(rec)
    if rec.get("run"):  # an extra run says which one everywhere it's listed (QA Q18)
        out["rulesetName"] += " · " + out["runName"]
    stem = catalog.file_stem(*catalog.split_profile(rec["profile"])) if rec.get("profile") else         catalog.file_stem(rec["game"], rec["ruleset"])
    files = {}
    for key, suffix in (("screenshot", "death.png"), ("seedLog", "seed.log"), ("seedLog1", "seed part1.log")):
        path = core.run_file(stem, rec["n"], suffix)
        if os.path.exists(path):
            files[key] = os.path.basename(path)
    out["files"] = files
    return out


def update(rec_id, fields):
    with _lock:
        db = load()
        rec = db["attempts"].get(rec_id)
        if not rec:
            return None
        for k, v in fields.items():
            if k not in EDITABLE:
                continue
            if k in ("cause", "notes"):
                rec[k] = str(v or "")
            elif v in (None, ""):
                rec["edits"].pop(k, None)
            else:
                if k in ("level", "badges"):
                    try:
                        v = int(v)
                    except (TypeError, ValueError):
                        continue
                rec["edits"][k] = v
        save(db)
        return view(rec)


def delete(rec_id):
    with _lock:
        db = load()
        db["attempts"].pop(rec_id, None)
        save(db)


def add_manual(fields):
    """Log an attempt by hand (e.g. one played before the launcher existed)."""
    game, rs = fields.get("game"), fields.get("ruleset")
    if game not in catalog.GAME or not any(r["id"] == rs for r in catalog.rulesets_for(game)):
        raise ValueError(f"Unknown game or ruleset: {game} {rs}")

    def number(key, lo, hi, default):
        v = fields.get(key)
        if v in (None, ""):
            return default
        try:
            v = int(float(v))
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be a number")
        if not lo <= v <= hi:
            raise ValueError(f"{key} must be between {lo} and {hi}")
        return v
    for key, lo, hi in (("level", 1, 100), ("badges", 0, 16)):
        number(key, lo, hi, None)
    with _lock:
        db = load()
        pid = catalog.profile_id(game, rs)
        nums = [r["n"] for r in db["attempts"].values() if r["profile"] == pid]
        n = number("n", 1, 1_000_000, max(nums) + 1 if nums else 1)
        t = number("t", 0, int(time.time()) + 86400, int(time.time()))
        rec = db["attempts"].get(f"{pid}#{n}") or _new(pid, n, t)
        rec["status"] = fields.get("status") or "Died"
        rec["ended"] = t
        db["attempts"][rec["id"]] = rec
        save(db)
    return update(rec["id"], {k: v for k, v in fields.items() if k in EDITABLE})


# ---------------------------------------------------------------- stats
def progress_score(r):
    return ({"Won": 1}.get(r["status"], 0), r.get("badges") or 0, len(r.get("milestones") or []), r.get("level") or 0)


def stats(rows):
    done = [r for r in rows if r["status"] in ("Died", "Won", "Reset")]
    died = [r for r in rows if r["status"] == "Died"]
    best = max(rows, key=progress_score) if rows else None

    def top(key, src):
        counts = {}
        for r in src:
            v = (r.get(key) or "").strip()
            if key == "killerMon":
                v = re.sub(r" \(Lv \d+\)$", "", v)
            if v:
                counts[v] = counts.get(v, 0) + 1
        return sorted(counts.items(), key=lambda kv: -kv[1])[:6]

    levels = [r["level"] for r in died if r.get("level")]
    playtimes = [r["playtime"] for r in done if r.get("playtime")]
    max_badges = 16 if any(r["game"] in ("gold", "silver", "crystal") for r in rows) else 8
    hist = [0] * (max_badges + 1)
    for r in died:
        hist[min(r.get("badges") or 0, max_badges)] += 1
    return {
        "attempts": len(rows), "deaths": len(died), "wins": sum(r["status"] == "Won" for r in rows),
        "running": sum(r["status"] == "Running" for r in rows),
        "best": best["id"] if best else None,
        "mostBadges": max([r.get("badges") or 0 for r in rows] or [0]),
        "avgLevel": round(sum(levels) / len(levels), 1) if levels else None,
        "avgPlaytime": int(sum(playtimes) / len(playtimes)) if playtimes else None,
        "badgeDeaths": hist,
        "causes": top("cause", died), "trainers": top("killerTrainer", died), "killers": top("killerMon", died),
        "starters": top("starter", rows),
    }


def archive_profile(pid):
    """Moves every attempt of one game + ruleset into the archive (kept, just hidden from the log and stats)."""
    db = ingest()
    stamp = int(time.time())
    n = 0
    for rec in db["attempts"].values():
        if rec.get("profile") == pid and not rec.get("archived"):
            rec["archived"] = stamp
            n += 1
    save(db)
    return n


def archive_run_attempts(pid):
    """A run was archived: its attempts leave the log and stats (kept, under "archived"), and one still Running
    ends as Reset (QA Q18). Marked runArchived so Restore can bring exactly these back."""
    db = ingest()
    stamp, n = int(time.time()), 0
    for rec in db["attempts"].values():
        if rec.get("profile") == pid and not rec.get("archived"):
            if rec.get("status") == "Running":
                rec["status"], rec["ended"] = "Reset", rec.get("lastSeen")
            rec["archived"], rec["runArchived"] = stamp, True
            n += 1
    if n:
        save(db)
    return n


def restore_run_attempts(pid):
    """Undo archive_run_attempts (attempts archived by "Reset attempts" stay archived)."""
    db = ingest()
    n = 0
    for rec in db["attempts"].values():
        if rec.get("profile") == pid and rec.pop("runArchived", None):
            rec.pop("archived", None)
            n += 1
    if n:
        save(db)
    return n


def sync_archived_runs(pids):
    """Runs archived before archive_run_attempts existed still had live attempts: archive those now."""
    return sum(archive_run_attempts(pid) for pid in pids)


def run_name(rec):
    """ "Main run" or the extra run's name, for labels (several runs of one game and mode look alike otherwise)."""
    run = rec.get("run")
    if not run:
        return "Main run"
    try:
        return core.run_label(rec["game"], catalog.with_run(rec["ruleset"], run))
    except Exception:  # a run that's gone from runs.json
        return "Run " + str(run)[1:].upper()


def safe_views(db, archived=False):
    """Every record ready for display; a broken record is skipped instead of breaking the whole log."""
    out = []
    for rec in db["attempts"].values():
        if bool(rec.get("archived")) != archived:
            continue
        try:
            out.append(view(rec))
        except Exception:  # one hand-edited or old record must not take the Log tab down
            continue
    return out


def summary(game=None, ruleset=None, gen=None, archived=False, profile=None):
    """profile: only one run's attempts ('emerald-kaizo' = the main run, 'emerald-kaizo@r4k2q' = an extra run)."""
    db = ingest()
    rows = safe_views(db, archived)
    if profile:
        rows = [r for r in rows if r.get("profile") == profile]
    if gen:
        rows = [r for r in rows if r["gen"] == int(gen)]
    if game:
        rows = [r for r in rows if r["game"] == game]
    if ruleset:
        rows = [r for r in rows if r["ruleset"] == ruleset]
    rows.sort(key=lambda r: r.get("started") or 0, reverse=True)
    combos = {}
    for r in safe_views(db):
        c = combos.setdefault(r["profile"], {"profile": r["profile"], "game": r["game"], "ruleset": r["ruleset"],
                                             "gameName": r["gameName"], "rulesetName": r["rulesetName"],
                                             "run": r.get("run"), "runName": r["runName"], "count": 0})
        c["count"] += 1
    n_archived = sum(1 for r in db["attempts"].values() if r.get("archived"))
    return {"rows": rows, "stats": stats(rows), "causes": CAUSES, "archivedCount": n_archived,
            "combos": sorted(combos.values(), key=lambda c: -c["count"])}


def export_csv():
    db = ingest()
    cols = ["gameName", "rulesetName", "n", "status", "started", "ended", "playtime", "starter", "lead", "level", "badges",
            "furthest", "location", "killerTrainer", "killerMon", "cause", "trainers", "seed", "notes"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for r in sorted(safe_views(db), key=lambda r: r.get("started") or 0):
        row = []
        for c in cols:
            v = r.get(c)
            if c in ("started", "ended") and v:
                v = time.strftime("%Y-%m-%d %H:%M", time.localtime(v))
            if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", chr(9), chr(13)):
                v = "'" + v  # spreadsheet apps would run it as a formula
            row.append("" if v is None else v)
        w.writerow(row)
    return buf.getvalue()


# ---------------------------------------------------------------- run recap
def _dur(sec):
    if not sec:
        return None
    h, m = divmod(int(sec) // 60, 60)
    return f"{h}h {m:02d}m" if h else f"{m} minutes"


def recap(rec_id):
    """A short written summary of one attempt, built from what the tracker logged."""
    db = ingest()
    raw = db["attempts"].get(rec_id)
    if not raw:
        return None
    r = view(raw)
    title = f"{r['gameName']} {r['rulesetName']}, attempt {r['n']}"
    when = time.strftime("%b %d, %Y", time.localtime(r["started"])) if r.get("started") else ""
    mon = r.get("starter") or "an unknown Pokemon"
    lead = r.get("lead")
    evo = f", which became {lead}" if lead and lead != r.get("starter") else ""
    lines = [f"{title} ({when})" if when else title, ""]
    s1 = f"Ran {mon}{evo}"
    if r.get("level"):
        s1 += f" up to level {r['level']}"
    badges = r.get("badges") or 0
    s1 += f", earning {badges} badge{'s' if badges != 1 else ''}"
    if r.get("trainers"):
        s1 += f" and beating {r['trainers']} trainer{'s' if r['trainers'] != 1 else ''}"
    lines.append(s1 + ".")
    ms = [m["name"] for m in raw.get("milestones") or []]
    if ms:
        lines.append("Big wins: " + ", ".join(ms) + ".")
    status = r["status"]
    if status == "Won":
        lines.append("Result: WON. Ironmon complete!")
    elif status == "Died":
        who = r.get("killerTrainer")
        what = r.get("killerMon")
        end = "The run ended"
        if who and who != "Wild Pokemon":
            end += f" against {who}"
            if what:
                end += f"'s {what}"
        elif what:
            end += f" to a wild {what}"
        if r.get("location"):
            end += f" at {r['location']}"
        lines.append(end + ".")
        if r.get("cause"):
            lines.append(f"Cause: {r['cause']}.")
    elif status == "Reset":
        lines.append("Reset before a death was recorded" + (f", last seen at {r['location']}." if r.get("location") else "."))
    else:
        lines.append("Still in progress" + (f", currently at {r['location']}." if r.get("location") else "."))
    if r.get("playtime"):
        lines.append(f"Run time: {_dur(r['playtime'])}.")
    if r.get("seed"):
        lines.append(f"Seed: {r['seed']}")
    if r.get("notes"):
        lines.append("")
        lines.append("Notes: " + r["notes"])
    return chr(10).join(lines)
