"""The local attempt log: built automatically from tracker events, with your own notes on top."""
import csv
import re
import io
import json
import os
import threading
import time
import unicodedata

from . import catalog, core

LOG_FILE = os.path.join(core.DATA, "attempts.json")

CAUSES = ["Crit", "Bad RNG / miss", "Misplay", "Status (sleep, para, burn, poison)", "Underleveled",
          "Unknown moveset / ability", "Wild Pokemon", "Softlock / reset", "Other"]
MILESTONE_GROUPS = ("Gym", "Elite 4", "Rival", "Boss")
LEGACY_PROFILES = {"RSE Kaizo": "emerald-kaizo"}

_lock = threading.RLock()


def _blank():
    # a new log is built from the events with its splits (apply_event): no backfill_splits pass to do
    return {"version": 1, "attempts": {}, "offsets": {}, "splitsFilled": SPLITS_FILLED}


def load():
    """The attempt log. A damaged attempts.json is kept aside (core.load_json) and the newest good backup is put back
    in its place, so a crash mid-write or a bad hand edit can't wipe every note, cause and edit. With no backup the
    log starts empty and is rebuilt from the tracker's events (ingest)."""
    from . import backup
    db = core.load_json(LOG_FILE, None, valid=backup.good_log, recover=_restore_from_backup)
    if db is None:
        return _blank()
    db.setdefault("offsets", {})
    return db


RECOVERED_SHOWN = 7 * 86400  # seconds the Log tab mentions a restore for


def _restore_from_backup():
    from . import backup
    db, src = backup.latest_log()
    if db is None:
        core._log("attempts.json: no readable backup to restore; the log is rebuilt from the tracker's events.")
        return None
    when = int(os.path.getmtime(src)) if os.path.exists(src) else None
    db["recovered"] = {"at": int(time.time()), "from": os.path.basename(src), "backupTime": when}
    db.setdefault("offsets", {})
    core.save_json(LOG_FILE, db)  # in place now, so the next load doesn't find the file gone and start empty
    core._log(f"attempts.json: restored {len(db['attempts'])} attempts from {src}.")
    return db


def recovered_notice(db, now=None):
    """What the Log tab says after attempts.json was put back from a backup (for a week), or None."""
    r = db.get("recovered")
    if not isinstance(r, dict) or not isinstance(r.get("at"), (int, float)):
        return None
    if (now or time.time()) - r["at"] > RECOVERED_SHOWN:
        return None
    when = time.strftime("%b %d %H:%M", time.localtime(r["backupTime"])) if r.get("backupTime") else "the latest backup"
    if r.get("imported"):  # restored from a backup zip the player picked (backup.import_pending)
        when = time.strftime("%b %d %H:%M", time.localtime(r["backupTime"])) if r.get("backupTime") else None
        return (f"The attempt log was restored from {r['imported']}{f' (made {when})' if when else ''}, as you asked. "
                "Everything it changed was kept first: pick \"Before you restored a backup zip\" under Backups to "
                "undo it.")
    if r.get("undone"):  # a restore from a backup zip was undone (backup.undo_import)
        return ("A restore from a backup zip was undone, as you asked: every file it changed is back as it was. What "
                "the undo changed is kept too, under Backups, so it can be redone.")
    if r.get("manual"):  # put back from Backups by the player (backup.restore)
        kept = f" The log as it was before is kept as {r['kept']}: pick it under Backups to undo this." if r.get("kept") else ""
        return (f"The attempt log was put back from the backup of {when}, as you asked. Attempts played after that came "
                f"back from the tracker's events; notes or edits made since then are not in it.{kept}")
    return (f"The attempt log file was damaged, so it was put back from {when} ({r.get('from')}). Anything logged "
            "after that came back from the tracker's events; notes or edits made since then may be missing. "
            "The damaged file was kept in Launcher\\data.")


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


def _variant_of(pid):
    """{"id", "name"} of the variant this attempt's run plays (Kaizo Ironmon+ Touring / Minus), or None."""
    try:
        from . import variants
        game_id, rs_id = catalog.split_profile(pid)
        v = variants.chosen(game_id, rs_id)
        return {"id": v["id"], "name": v.get("name") or v["id"]} if v else None
    except Exception:
        core.note_error("attempts._variant_of")
        return None


def _setup_of(pid):
    """A Custom attempt's setup {"id", "label"} (customrules), or None for every other ruleset."""
    game_id, rs_id = catalog.split_profile(pid)
    if catalog.base_ruleset(rs_id) != "custom":
        return None
    try:
        from . import customrules
        return customrules.setup_brief(game_id, rs_id)
    except Exception:
        core.note_error("attempts._setup_of")
        return None


def _get(db, pid, n, t):
    key = f"{pid}#{n}"
    rec = db["attempts"].get(key)
    if rec is None:
        rec = _new(pid, n, t)
        setup = _setup_of(pid)
        if setup:
            rec["setup"] = setup
        variant = _variant_of(pid)
        if variant:
            rec["variant"] = variant
        db["attempts"][key] = rec
        # Any older attempt of this profile that never recorded a death was reset/abandoned
        for other in db["attempts"].values():
            if other["profile"] == pid and other["n"] < n and other["status"] == "Running":
                _close(other)
    return rec


# Picking Continue on the Tracker's game-over screen sets an attempt Running again ("continued" below). When the next
# attempt starts and that one is still Running, it was a death the player didn't play on from: under this much
# in-game play after the Continue, it stays Died (at the faint), not Reset. Matches stats' "Deaths the log lost".
PLAYED_ON = 30  # in-game seconds


def _lost_death(faint, continued_at, playtime):
    if not faint or continued_at is None:
        return False
    return (playtime or 0) - continued_at < PLAYED_ON


def _close(rec):
    """An older Running attempt as the next one starts: a death the player didn't play on from, or a reset."""
    if _lost_death(rec.get("faint"), rec.get("continuedAt"), rec.get("playtime")):
        f = rec["faint"]
        rec["status"], rec["ended"], rec["statusFrom"] = "Died", f.get("t") or rec["lastSeen"], "events"
        if f.get("location"):
            rec["location"] = f["location"]
    else:
        rec["status"], rec["ended"] = "Reset", rec["lastSeen"]


def normalize(ev):
    """Gen 1/2 events come from modules/gen12 (gen12_link) with names already filled in. An event with only raw ids
    (written by the launcher's old built-in Gen 1/2 tracker, now removed: REVIEW #9/#10) still counts, unnamed."""
    if ev.get("gen") not in (1, 2) or ev.get("src") == "gen12":
        return ev
    lead = ev.get("lead")
    if lead and not lead.get("species"):
        lead["species"] = f"#{lead.get('speciesId')}"
    b = ev.get("battle")
    if b and not b.get("wild") and not b.get("trainer"):
        b["trainer"], b["group"] = "Trainer", "Other"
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
    if "team" in ev:  # the party, for the death recap: [{name, level}]; an empty Lua table arrives as {}
        team = ev["team"] if isinstance(ev["team"], list) else []
        team = [{"name": str(m["name"])[:40], "level": m.get("level") if isinstance(m.get("level"), int) else None}
                for m in team if isinstance(m, dict) and isinstance(m.get("name"), str) and m["name"]][:6]
        if team:
            ev["team"] = team
        else:
            del ev["team"]
    if "t" in ev and (isinstance(ev["t"], bool) or not isinstance(ev["t"], (int, float))):
        del ev["t"]
    return ev


def note_split(rec, badges, playtime, t):
    """Badge splits (the Stats tab's Personal bests: fastest to each badge; the Play tab's pace line): the in-game
    time ("pt", seconds) and the moment ("t") a run's badge count went up by one, as {"1": {"pt", "t"}, ...}.
    Only a step of exactly one counts: a jump (from 0 to 3, an attempt the launcher first saw mid-run) would stamp
    badges earned earlier with a later time, so they get none. A badge keeps the first time it was earned."""
    old = rec.get("badges") or 0
    if badges != old + 1 or isinstance(playtime, bool) or not isinstance(playtime, (int, float)) or playtime <= 0:
        return
    splits = rec.get("splits") if isinstance(rec.get("splits"), dict) else {}
    splits.setdefault(str(badges), {"pt": int(playtime), "t": t})
    rec["splits"] = splits


SPLITS_FILLED = 1  # db["splitsFilled"]: the one pass that gives attempts logged before splits existed theirs


def backfill_splits(db, paths=None):
    """Badge splits for attempts logged before they were kept, worked out from the tracker's event files (they're
    never trimmed), once per log. A badge that already has its split keeps it; attempts whose events are gone (a log
    restored on another PC) are left as they are. Returns the ids given splits."""
    paths = paths or (core.TRACKER_EVENTS, core.GB_EVENTS)
    seen = {}  # id -> {"badges", "splits"}
    for path in paths:
        if not os.path.exists(path):
            continue
        with open(path, "rb") as f:
            for line in f:
                try:
                    ev = clean_event(json.loads(line.decode("utf-8", "replace")))
                except ValueError:
                    continue
                if not ev or not isinstance(ev.get("badges"), int):
                    continue
                pid, n = resolve_profile(ev.get("profile")), ev.get("attempt")
                if not pid or not isinstance(n, int):
                    continue
                s = seen.setdefault(f"{pid}#{n}", {"badges": 0})   # an attempt starts at 0, as in apply_event
                note_split(s, ev["badges"], ev.get("playtime"), ev.get("t") or 0)
                s["badges"] = max(s["badges"], ev["badges"])
    changed = []
    for key, rec in db["attempts"].items():
        s = seen.get(key)
        if not s or not s.get("splits"):
            continue
        have = rec.get("splits") if isinstance(rec.get("splits"), dict) else {}
        add = {k: v for k, v in s["splits"].items() if k not in have}
        if add:
            rec["splits"] = {**have, **add}
            changed.append(key)
    db["splitsFilled"] = SPLITS_FILLED
    return changed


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
        note_split(rec, ev["badges"], ev.get("playtime"), t)
        rec["badges"] = max(rec["badges"] or 0, ev["badges"])
    if ev.get("team") and rec["status"] == "Running":  # the team as the run ended (kept after the game over)
        rec["team"] = ev["team"]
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
        rec.pop("continuedAt", None)
        if ev.get("result") == "won":
            rec["status"] = "Won"
            rec.pop("faint", None)
        else:
            rec["status"] = "Died"
            rec["faint"] = {"t": t, "playtime": ev.get("playtime"), "location": ev.get("location") or rec["location"]}
            rec.pop("killerGroup", None)
            if b.get("wild"):
                rec["killerTrainer"] = "Wild Pokemon"
            elif b.get("trainer"):
                rec["killerTrainer"] = tidy_trainer(b["trainer"])
                if b.get("group") in MILESTONE_GROUPS:  # a big fight (the Stats tab's Boss record counts it)
                    rec["killerGroup"] = b["group"]
            enemy = b.get("enemy") or {}
            if enemy.get("species"):
                rec["killerMon"] = enemy["species"] + (f" (Lv {enemy['level']})" if enemy.get("level") else "")
            if b.get("wild") and not rec["cause"]:
                rec["cause"] = "Wild Pokemon"
    elif typ == "continued" and rec["status"] in ("Died", "Won"):
        rec["status"], rec["ended"] = "Running", None
        rec["continuedAt"] = ev.get("playtime") if isinstance(ev.get("playtime"), (int, float)) else rec["playtime"]


def restore_lost_deaths(db, paths=None):
    """One-off repair for logs written before _close existed: every Reset attempt whose events show a faint, then
    Continue, then under PLAYED_ON in-game seconds of play goes back to Died at the faint (statusFrom "events").
    A status set by hand (edits) is left alone. Returns the ids changed."""
    paths = paths or (core.TRACKER_EVENTS, core.GB_EVENTS)
    seen = {}   # id -> {"faint", "continuedAt", "playtime"}
    for path in paths:
        if not os.path.exists(path):
            continue
        with open(path, "rb") as f:
            for line in f:
                try:
                    ev = clean_event(json.loads(line.decode("utf-8", "replace")))
                except ValueError:
                    continue
                if not ev:
                    continue
                pid, n = resolve_profile(ev.get("profile")), ev.get("attempt")
                if not pid or not isinstance(n, int):
                    continue
                s = seen.setdefault(f"{pid}#{n}", {"faint": None, "continuedAt": None, "playtime": None})
                pt = ev.get("playtime") if isinstance(ev.get("playtime"), (int, float)) else None
                if pt:
                    s["playtime"] = pt
                if ev.get("type") == "game_over":
                    s["continuedAt"] = None
                    s["faint"] = None if ev.get("result") == "won" else {
                        "t": ev.get("t"), "playtime": pt, "location": ev.get("location")}
                elif ev.get("type") == "continued" and s["faint"]:
                    s["continuedAt"] = pt if pt is not None else s["playtime"]
    changed = []
    for key, rec in db["attempts"].items():
        s = seen.get(key)
        if rec.get("status") != "Reset" or not s or "status" in (rec.get("edits") or {}):
            continue
        if _lost_death(s["faint"], s["continuedAt"], s["playtime"]):
            rec["faint"], rec["continuedAt"] = s["faint"], s["continuedAt"]
            _close(rec)
            changed.append(key)
    return changed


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
        if db.get("splitsFilled") != SPLITS_FILLED:
            try:
                backfill_splits(db)
            except OSError:
                core.note_error("attempts.backfill_splits")
            else:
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
EDITABLE = {"cause", "notes", "starter", "level", "badges", "killerTrainer", "killerMon", "furthest", "status", "location",
            "tags"}
STATUSES = ("Died", "Won", "Reset", "Running")
FIELD_NAMES = {"cause": "Cause", "notes": "Notes", "starter": "Starter", "level": "Level", "badges": "Badges",
               "killerTrainer": "Killed by (trainer)", "killerMon": "Killed by (Pokemon)", "furthest": "Furthest",
               "status": "Result", "location": "Location", "tags": "Tags"}
TEXT_MAX = {"notes": 5000}  # characters; every other text field: TEXT_MAX_SHORT
TEXT_MAX_SHORT = 120


# Tags: your own labels on an attempt ("race", "seed of the week", "practice"), to find and count them together on the
# Log tab. Kept on the record like notes and cause (never automatic), each at most TAG_MAX characters, TAGS_MAX a run.
TAG_MAX = 24
TAGS_MAX = 8
TAG_SUGGESTIONS = ("practice", "on stream", "race", "seed of the week", "new strat")


def tag_list(v):
    """An attempt's tags as stored, tolerant of a hand-edited log: a list of non-empty strings, else []."""
    if not isinstance(v, list):
        return []
    return [t for t in v if isinstance(t, str) and t.strip()]


def clean_tags(v):
    """The tags typed in the Edit dialog or sent by the page: a list, or one string split at commas. Each is tidied
    (spaces squeezed, a leading # dropped) and kept once, whatever its case ("Race" and "race" are one tag; the first
    spelling stays). Raises ValueError with a message for the player for too many or too long a tag."""
    if v is None:
        return []
    if isinstance(v, str):
        v = v.split(",")
    if not isinstance(v, (list, tuple)):
        raise ValueError("Tags must be text.")
    out, seen = [], set()
    for t in v:
        if not isinstance(t, (str, int, float)) or isinstance(t, bool):
            raise ValueError("Tags must be text.")
        t = " ".join(str(t).replace(",", " ").split()).lstrip("#").strip()
        if not t:
            continue
        if len(t) > TAG_MAX:
            raise ValueError(f"The tag \"{t[:TAG_MAX]}…\" is too long ({len(t)} characters; at most {TAG_MAX}).")
        if _fold(t) in seen:
            continue
        seen.add(_fold(t))
        out.append(t)
    if len(out) > TAGS_MAX:
        raise ValueError(f"That's {len(out)} tags; an attempt can have at most {TAGS_MAX}.")
    return out


def max_badges(game):
    """8 badges, or 16 in Gold/Silver/Crystal (Johto + Kanto). An unknown game gets 16, so it's never refused."""
    g = catalog.GAME.get(game)
    return 8 if g and g.get("gen") != 2 else 16


def clean_fields(fields, game=None):
    """The editable fields of `fields`, checked and tidied: {key: value, ...} with "" or None meaning "clear my edit".
    Raises ValueError with a message for the player (shown as is) on the first bad value, so nothing is half-saved.
    Unknown keys are dropped."""
    if not isinstance(fields, dict):
        raise ValueError("Nothing to save.")
    out = {}
    for k, v in fields.items():
        if k not in EDITABLE:
            continue
        name = FIELD_NAMES[k]
        if k == "tags":
            out[k] = clean_tags(v)
        elif v is None or (isinstance(v, str) and not v.strip()):
            out[k] = ""
        elif k == "status":
            match = [s for s in STATUSES if s.lower() == str(v).strip().lower()]
            if not match:
                raise ValueError(f"{name} must be one of: {', '.join(STATUSES)}.")
            out[k] = match[0]
        elif k in ("level", "badges"):
            lo, hi = (1, 100) if k == "level" else (0, max_badges(game))
            try:
                if isinstance(v, bool):
                    raise ValueError
                f = float(v)
                if f != int(f):
                    raise ValueError
                n = int(f)
            except (TypeError, ValueError, OverflowError):
                raise ValueError(f"{name} must be a whole number from {lo} to {hi}.") from None
            if not lo <= n <= hi:
                raise ValueError(f"{name} must be from {lo} to {hi}" + (" in this game." if k == "badges" else "."))
            out[k] = n
        else:
            if not isinstance(v, (str, int, float)):
                raise ValueError(f"{name} must be text.")
            text = str(v).strip()
            limit = TEXT_MAX.get(k, TEXT_MAX_SHORT)
            if len(text) > limit:
                raise ValueError(f"{name} is too long ({len(text)} characters; at most {limit}).")
            out[k] = text
    return out


def view(rec):
    """The record as shown: automatic values with your edits on top."""
    out = dict(rec)
    out.update(rec.get("edits") or {})
    out["cause"] = rec.get("cause", "")
    out["notes"] = rec.get("notes", "")
    out["tags"] = tag_list(rec.get("tags"))
    out["gameName"] = (catalog.GAME.get(rec.get("game")) or {}).get("name") or str(rec.get("game") or "Unknown")
    out["rulesetName"] = (catalog.RULESET_INFO.get(rec.get("ruleset")) or (str(rec.get("ruleset") or "Unknown"),))[0]
    out["runName"] = run_name(rec)
    if isinstance(rec.get("variant"), dict) and rec["variant"].get("name"):  # "Ironmon+ Touring" (variants.py)
        out["rulesetName"] = rec["variant"]["name"]
    if rec.get("ruleset") == "custom":  # Custom attempts go by their setup (the owner, 2026-12-04)
        out["setup"] = rec.get("setup") or (_setup_of(rec["profile"]) if rec.get("profile") else None)
        if out["setup"]:
            out["rulesetName"] += " · " + out["setup"]["label"]
    elif rec.get("run"):  # an extra run says which one everywhere it's listed (QA Q18)
        out["rulesetName"] += " · " + out["runName"]
    stem = catalog.file_stem(*catalog.split_profile(rec["profile"])) if rec.get("profile") else         catalog.file_stem(rec["game"], rec["ruleset"])
    files = {}
    for key, suffix in (("screenshot", "death.png"), ("seedLog", "seed.log"), ("seedLog1", "seed part1.log")):
        path = core.run_file(stem, rec["n"], suffix)
        if os.path.exists(path):
            files[key] = os.path.basename(path)
    out["files"] = files
    out["group"] = group(out)
    return out


def running_attempt():
    """The id of the attempt being played now (the newest Running one), or None."""
    db = load()
    live = [r for r in db["attempts"].values() if r.get("status") == "Running" and not r.get("archived")]
    return max(live, key=lambda r: r.get("lastSeen") or 0)["id"] if live else None


def add_note(rec_id, text):
    """A quick note on an attempt (idea #7), stamped with the in-game time and place: "[1:02:05 · Pewter Gym] ...".
    Returns the updated record (view), or None for an unknown attempt."""
    text = " ".join(str(text or "").split())[:300]
    if not text:
        raise ValueError("Type a note first.")
    with _lock:
        db = load()
        rec = db["attempts"].get(rec_id)
        if not rec:
            return None
        from . import statslink
        c = statslink.compute()
        old = rec.get("notes") or ""
        if c and hasattr(c, "add_note"):
            notes = c.add_note(old, text, playtime=rec.get("playtime"), location=rec.get("location"))
        else:
            notes = (old + "\n" if old else "") + text
        rec["notes"] = notes
        save(db)
        return view(rec)


def retag(rec_id, add=None, remove=None):
    """Adds the tag `add` to an attempt and/or takes `remove` off it (any case), for the Play tab's quick tags while a
    run is going. Returns the record as shown, None for an unknown attempt; raises ValueError (a message for the
    player) for a bad tag or one too many, before anything is changed."""
    with _lock:
        db = load()
        rec = db["attempts"].get(rec_id)
        if not rec:
            return None
        tags = tag_list(rec.get("tags"))
        if remove not in (None, ""):
            gone = _fold(" ".join(str(remove).split()).lstrip("#"))
            tags = [t for t in tags if _fold(t) != gone]
        if add not in (None, ""):
            new = clean_tags([add])
            if not new:
                raise ValueError("Type a tag first.")
            tags = clean_tags(tags + new)
        if tags:
            rec["tags"] = tags
        else:
            rec.pop("tags", None)
        save(db)
        return view(rec)


def tag_counts(rows):
    """The tags on these attempts with how many each is on, most used first: [{name, count}]. Two spellings of one
    tag ("Race", "race") count as one, under the spelling used most recently."""
    counts, names, last = {}, {}, {}
    for r in rows:
        for t in tag_list(r.get("tags")):
            k = _fold(t)
            counts[k] = counts.get(k, 0) + 1
            when = r.get("started") or 0
            if k not in names or when >= last[k]:
                names[k], last[k] = t, when
    order = sorted(counts.items(), key=lambda kv: (-kv[1], names[kv[0]].casefold()))
    return [{"name": names[k], "count": n} for k, n in order]


def tags_info(rec_id=None, limit=10):
    """For the Play tab's and the Run over card's tag pickers: the attempt's tags (none for no or an unknown id), the
    tags you use most (every current attempt) and the starter suggestions you haven't used yet, together at most
    `limit` to offer, and every tag in use with its count (the overlay builder's PB card picker):
    {tags, offer, used, max, perRun}."""
    db = load()
    rec = db["attempts"].get(rec_id) if rec_id else None
    mine = tag_list(rec.get("tags")) if rec else []
    have = {_fold(t) for t in mine}
    offer = []
    used = tag_counts([r for r in db["attempts"].values() if not r.get("archived")])
    for name in [c["name"] for c in used] + list(TAG_SUGGESTIONS):
        if _fold(name) not in have and _fold(name) not in {_fold(o) for o in offer}:
            offer.append(name)
    return {"tags": mine, "offer": offer[:limit], "used": used, "max": TAG_MAX, "perRun": TAGS_MAX}


def previous_notes(rec_id):
    """The notes of the latest earlier attempt of the same run that has any, for the next attempt to see ("Last time:
    Brock's Geodude has Rock Tomb"). {id, n, notes} or None."""
    with _lock:
        db = load()
        rec = db["attempts"].get(rec_id)
        if not rec:
            return None
        earlier = [r for r in db["attempts"].values() if r.get("profile") == rec.get("profile")
                   and (r.get("n") or 0) < (rec.get("n") or 0) and (r.get("notes") or "").strip()
                   and not r.get("archived")]
        if not earlier:
            return None
        last = max(earlier, key=lambda r: r["n"])
        return {"id": last["id"], "n": last["n"], "notes": last["notes"]}


def heatmap(db=None, now=None):
    """Attempts started per weekday (0 = Monday) and hour, local time, with how they ended: {cells: [{d, h, n, deaths,
    badges}], max, total}. For the Stats tab: when do you play, and when do runs go best."""
    db = db or load()
    cells = {}
    for r in db["attempts"].values():
        t = r.get("started")
        if not isinstance(t, (int, float)) or r.get("archived"):
            continue
        lt = time.localtime(t)
        c = cells.setdefault((lt.tm_wday, lt.tm_hour), {"d": lt.tm_wday, "h": lt.tm_hour, "n": 0, "deaths": 0, "badges": 0})
        c["n"] += 1
        c["deaths"] += r.get("status") == "Died"
        c["badges"] += r.get("badges") or 0
    out = sorted(cells.values(), key=lambda c: (c["d"], c["h"]))
    return {"cells": out, "max": max((c["n"] for c in out), default=0), "total": sum(c["n"] for c in out)}


def update(rec_id, fields):
    """Your edits to one attempt. Returns the record as shown, None for an unknown attempt; raises ValueError (with a
    message for the player) on a bad value, before anything is changed."""
    with _lock:
        db = load()
        rec = db["attempts"].get(rec_id)
        if not rec:
            return None
        clean = clean_fields(fields, rec.get("game"))
        edits = rec.setdefault("edits", {})
        if not isinstance(edits, dict):
            edits = rec["edits"] = {}
        for k, v in clean.items():
            if k == "tags":
                if v:
                    rec["tags"] = v
                else:
                    rec.pop("tags", None)
            elif k in ("cause", "notes"):
                rec[k] = v
            elif v == "":
                edits.pop(k, None)
            else:
                edits[k] = v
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

    def number(key, lo, hi, default, label):
        v = fields.get(key)
        if v in (None, ""):
            return default
        try:
            v = int(float(v))
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"{label} must be a whole number from {lo} to {hi}.") from None
        if not lo <= v <= hi:
            raise ValueError(f"{label} must be from {lo} to {hi}.")
        return v
    clean = clean_fields(fields, game)  # before anything is written: a bad value leaves the log untouched
    with _lock:
        db = load()
        pid = catalog.profile_id(game, rs)
        nums = [r["n"] for r in db["attempts"].values() if r["profile"] == pid]
        n = number("n", 1, 1_000_000, max(nums) + 1 if nums else 1, "Attempt number")
        t = number("t", 0, int(time.time()) + 86400, int(time.time()), "Date")
        rec = db["attempts"].get(f"{pid}#{n}") or _new(pid, n, t)
        rec["status"] = clean.get("status") or "Died"
        rec["ended"] = t
        db["attempts"][rec["id"]] = rec
        save(db)
    return update(rec["id"], clean)


# ---------------------------------------------------------------- stats
def progress_score(r):
    return ({"Won": 1}.get(r["status"], 0), r.get("badges") or 0, len(r.get("milestones") or []), r.get("level") or 0)


def stats(rows):
    """The Log tab's summary. Worked out by the stats module (ironstats.compute.summarize) when it's installed, so the
    Log tab, the Stats tab and the stream overlay can't disagree (REVIEW #12); the launcher's own sums otherwise."""
    from . import statslink
    c = statslink.compute()
    if c is None:
        return _local_stats(rows)
    s = c.summarize(rows)
    pairs = lambda items, n=6: [(x["name"], x["count"]) for x in items if x["name"] != "Not recorded"][:n]
    best = s["best"][0]["id"] if s["best"] else None
    return {
        "attempts": s["attempts"], "deaths": s["deaths"], "wins": s["wins"], "running": s["running"],
        "best": best, "mostBadges": s["mostBadges"], "avgLevel": s["avgDeathLevel"],
        "avgPlaytime": s["time"]["avgRunPlaytime"], "badgeDeaths": s["deathsByBadges"],
        "causes": pairs(s["causes"]), "trainers": pairs(s["killerTrainers"]), "killers": pairs(s["killerPokemon"]),
        "starters": [(x["name"], x["count"]) for x in s["starters"]][:6],
    }


def _local_stats(rows):
    """Fallback when modules/stats isn't installed."""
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


# What the Log tab's search box looks through: who you started with and ended on, who and what ended the run, where,
# your notes and cause, the seed, the run's name, and the bosses beaten on the way (milestones)
SEARCH_FIELDS = ("starter", "lead", "furthest", "location", "killerTrainer", "killerMon", "cause", "notes", "seed",
                 "runName", "gameName", "rulesetName", "status")  # and the attempt's tags
SEARCH_MAX = 100


def _fold(text):
    """Lower case without accents, so "pokemon" finds "Pokémon" and "flannery" finds "FLANNERY"."""
    text = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()


def _haystack(r):
    parts = [r.get(k) for k in SEARCH_FIELDS]
    parts += tag_list(r.get("tags"))
    parts += [m.get("name") for m in (r.get("milestones") if isinstance(r.get("milestones"), list) else [])
              if isinstance(m, dict)]
    return _fold(" | ".join(str(p) for p in parts if p not in (None, "")))


def matches(r, q):
    """True when every word of q is found in the attempt (any field, any order). A word like #12 means attempt 12;
    "quoted words" must appear together."""
    hay = None
    for phrase, word in re.findall(r'"([^"]*)"|(\S+)', q or ""):
        term = (phrase or word).strip()
        if not term:
            continue
        num = re.fullmatch(r"#(\d+)", term)
        if num:
            if r.get("n") != int(num.group(1)):
                return False
            continue
        if hay is None:
            hay = _haystack(r)
        if _fold(term) not in hay:
            return False
    return True


def ended_by(r, name):
    """True when name is what ended the run: its cause, the trainer, or the Pokemon (any level). The Log tab's
    "What ends runs" / "Deadliest" bars filter with this when clicked."""
    want = _fold(name).strip()
    got = (r.get("cause"), r.get("killerTrainer"), re.sub(r"\s*\(Lv\.? ?\d+\)$", "", r.get("killerMon") or ""))
    return any(v and _fold(v).strip() == want for v in got)


def started_with(r, name):
    """True when the run's starter is name, the whole name (any case or accents): "Mudkip" is not "Mudkip Jr", and
    unlike the search box it never matches a run a Mudkip ended. The Stats tab's Starters panel and the Log tab's
    Starter cells filter with this when clicked."""
    got = r.get("starter")
    return isinstance(got, str) and _fold(got).strip() == _fold(name).strip()


def has_tag(r, name):
    """True when the attempt carries the tag name, the whole tag (any case or accents, a leading # ignored): "race"
    is not "race practice". The Log tab's tag chips and the tags on each attempt filter with this when clicked."""
    want = _fold(" ".join(str(name or "").split()).lstrip("#")).strip()
    return bool(want) and any(_fold(t).strip() == want for t in tag_list(r.get("tags")))


def group(r):
    """What the attempt is listed and counted under: its profile ("emerald-kaizo", a run's "emerald-kaizo@r4k2q"), or
    for a Custom attempt the setup it was made with ("emerald-custom:<setup id>"), so two Custom setups never mix.
    The same key as the stats module's (ironstats.compute.group_key), so a Stats tab chip opens the same attempts."""
    setup = r.get("setup")
    if isinstance(setup, dict) and setup.get("id") and catalog.base_ruleset(r.get("ruleset") or "") == "custom":
        return f"{r.get('game')}-custom:{setup['id']}"
    return r.get("profile")


def filtered(rows, game=None, ruleset=None, gen=None, profile=None, status=None, q=None, ended=None, starter=None,
             tag=None):
    """The Log tab's filters (also used by the CSV export, so it saves what the tab shows). profile: a run's profile or
    a Custom setup's group (see group); status: Died, Won, Reset or Running; q: the search box (see matches); ended:
    what ended the run (see ended_by); starter: the starter picked (see started_with); tag: one of your tags (see
    has_tag). Raises ValueError for a bad value."""
    if profile:
        rows = [r for r in rows if r.get("profile") == profile or group(r) == profile]
    if gen:
        try:
            gen = int(gen)
        except (TypeError, ValueError):
            raise ValueError("gen must be 1, 2 or 3.") from None
        rows = [r for r in rows if r.get("gen") == gen]
    if game:
        rows = [r for r in rows if r.get("game") == game]
    if ruleset:
        rows = [r for r in rows if r.get("ruleset") == ruleset]
    if status:
        match = [s for s in STATUSES if s.lower() == str(status).strip().lower()]
        if not match:
            raise ValueError(f"status must be one of: {', '.join(STATUSES)}.")
        rows = [r for r in rows if r.get("status") == match[0]]
    for name, text in (("Search", q), ("ended", ended), ("starter", starter), ("tag", tag)):
        if text and len(str(text)) > SEARCH_MAX:
            raise ValueError(f"{name} is too long (at most {SEARCH_MAX} characters).")
    if q and str(q).strip():
        rows = [r for r in rows if matches(r, str(q))]
    if ended and str(ended).strip():
        rows = [r for r in rows if ended_by(r, str(ended))]
    if starter and str(starter).strip():
        rows = [r for r in rows if started_with(r, str(starter))]
    if tag and str(tag).strip():
        rows = [r for r in rows if has_tag(r, str(tag))]
    return list(rows)


def archived_count(db=None, game=None, ruleset=None, gen=None, profile=None):
    """How many attempts are archived ("Reset attempts", an archived run): left out of the log and every stat until
    the Log tab's Archived chip is picked. With a filter, just those of that game, mode or run (the Stats tab says how
    many it leaves out of what it shows)."""
    db = db or ingest()
    if not any((game, ruleset, gen, profile)):
        return sum(1 for r in db["attempts"].values() if r.get("archived"))
    return len(filtered(safe_views(db, True), game, ruleset, gen, profile))


def summary(game=None, ruleset=None, gen=None, archived=False, profile=None, status=None, q=None, ended=None,
            starter=None, tag=None):
    """profile: only one run's attempts ('emerald-kaizo' = the main run, 'emerald-kaizo@r4k2q' = an extra run).
    status, q, ended, starter and tag narrow it further (filtered); the chips' counts and the archive count ignore
    them. tags: the tags on the attempts of the picked game, mode or run (the Log tab's tag chips); allTags: every tag
    you've used, for the Edit dialog's suggestions."""
    db = ingest()
    live = safe_views(db)  # each record is viewed once (REVIEW #12)
    base = filtered(safe_views(db, True) if archived else live, game, ruleset, gen, profile)
    rows = filtered(base, status=status, q=q, ended=ended, starter=starter, tag=tag)
    rows.sort(key=lambda r: r.get("started") or 0, reverse=True)
    combos = {}
    for r in live:  # a chip per run, and per setup for Custom (each setup's name on its own chip)
        c = combos.setdefault(group(r), {"profile": group(r), "game": r["game"], "ruleset": r["ruleset"],
                                             "gameName": r["gameName"], "rulesetName": r["rulesetName"],
                                             "run": r.get("run"), "runName": r["runName"], "count": 0})
        c["count"] += 1
    n_archived = archived_count(db)
    return {"rows": rows, "total": len(base), "stats": stats(rows), "causes": CAUSES, "archivedCount": n_archived,
            "combos": sorted(combos.values(), key=lambda c: -c["count"]), "recovered": recovered_notice(db),
            "tags": tag_counts(base), "allTags": tag_counts(live), "tagSuggestions": list(TAG_SUGGESTIONS),
            "tagMax": TAG_MAX, "tagsMax": TAGS_MAX}


# The export's columns, oldest first so a spreadsheet built on an older export still lines up; new ones go at the end
CSV_COLUMNS = ["gameName", "rulesetName", "n", "status", "started", "ended", "playtime", "starter", "lead", "level",
               "badges", "furthest", "location", "killerTrainer", "killerMon", "cause", "trainers", "seed", "notes",
               "runName", "milestones", "playtimeText", "id", "tags"]


def export_csv(game=None, ruleset=None, gen=None, profile=None, archived=False, status=None, q=None, ended=None,
               starter=None, tag=None):
    """The attempts as CSV, oldest first, with the same filters as the Log tab (summary): no filter = every current
    attempt; archived=True = the archived ones. Raises ValueError for a bad filter value."""
    db = ingest()
    rows = filtered(safe_views(db, bool(archived)), game, ruleset, gen, profile, status, q, ended, starter, tag)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLUMNS)
    for r in sorted(rows, key=lambda r: (r.get("started") or 0, r.get("n") or 0)):
        row = []
        for c in CSV_COLUMNS:
            v = r.get(c)
            if c in ("started", "ended") and v:
                v = time.strftime("%Y-%m-%d %H:%M", time.localtime(v))
            elif c == "milestones":
                v = "; ".join(str(m.get("name")) for m in (v if isinstance(v, list) else [])
                              if isinstance(m, dict) and m.get("name"))
            elif c == "tags":
                v = "; ".join(tag_list(v))
            elif c == "playtimeText":
                v = _clock(r.get("playtime"))
            if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", chr(9), chr(13)):
                v = "'" + v  # spreadsheet apps would run it as a formula
            row.append("" if v is None else v)
        w.writerow(row)
    return buf.getvalue()


def export_name(game=None, ruleset=None, gen=None, profile=None, archived=False, status=None, q=None, ended=None,
                starter=None, tag=None):
    """The CSV's file name, saying what's in it: "ironmon-attempts-emerald-kaizo.csv", "...-gen3-archived.csv",
    "...-died-brawly.csv", "...-starter-mudkip.csv", "...-tag-race.csv"."""
    parts = [str(x) for x in (profile, game, ruleset, f"gen{gen}" if gen else None, status) if x]
    if archived:
        parts.append("archived")
    if starter and str(starter).strip():
        parts.append("starter-" + _fold(starter))
    if tag and str(tag).strip():
        parts.append("tag-" + _fold(tag))
    parts += [_fold(x) for x in (ended, q) if x and str(x).strip()]
    tail = re.sub(r"[^A-Za-z0-9]+", "-", "-".join(parts)).strip("-").lower()[:60]
    return "ironmon-attempts" + ("-" + tail if tail else "") + ".csv"


def _clock(sec):
    """In-game time as h:mm:ss for spreadsheets ("" when unknown)."""
    if not isinstance(sec, (int, float)) or isinstance(sec, bool) or sec <= 0:
        return ""
    h, rest = divmod(int(sec), 3600)
    return f"{h}:{rest // 60:02d}:{rest % 60:02d}"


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
    if r.get("tags"):
        lines.append("Tags: " + ", ".join(r["tags"]))
    if r.get("notes"):
        lines.append("")
        lines.append("Notes: " + r["notes"])
    return chr(10).join(lines)


def stamp_setup(pid, setup):
    """Gives this profile's attempts that predate Custom setups (no "setup" yet) the setup its run is locked to, so
    the log and stats keep them with the rest of the run instead of in a separate, unlabelled group. Returns how
    many were stamped."""
    if not setup:
        return 0
    brief = {"id": setup["id"], "label": setup["label"]}
    with _lock:
        db = load()
        todo = [r for r in db["attempts"].values() if r.get("profile") == pid and not r.get("setup")]
        for r in todo:
            r["setup"] = dict(brief)
        if todo:
            save(db)
        return len(todo)
