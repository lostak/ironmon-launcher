"""Reads the launcher's attempts log (Launcher/data/attempts.json) without changing it.

Log format (written by Launcher/app/attempts.py, schema version 1):
  {"version": 1, "attempts": {"<profile>#<n>": record, ...}, "offsets": {...}}
  record: id, profile ("emerald-kaizo"), game, ruleset, gen, n, started, ended, lastSeen (unix seconds),
          status (Running | Died | Won | Reset), starter, lead, level, badges, location, playtime (seconds),
          furthest, milestones [{name, group, t}], trainers, killerTrainer, killerMon ("Geodude (Lv 12)"),
          seed, cause, notes, edits {field: value}   <- user corrections, shown on top of the automatic values
"""
import json, os

MODULE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IRONMON_ROOT = os.path.dirname(os.path.dirname(MODULE_ROOT))
DEFAULT_LOG = os.path.join(IRONMON_ROOT, "Launcher", "data", "attempts.json")
DEFAULT_STATE = os.path.join(IRONMON_ROOT, "Launcher", "data", "state.json")
DEFAULT_THEME = os.path.join(IRONMON_ROOT, "Launcher", "data", "ui_theme.json")
# the launcher's stream session (Launcher/app/livesession.py): {"current": {...} or None, "history": [...]}
DEFAULT_SESSION = os.path.join(IRONMON_ROOT, "Launcher", "data", "livesession.json")

GAME_NAMES = {"red": "Red", "blue": "Blue", "yellow": "Yellow", "gold": "Gold", "silver": "Silver", "crystal": "Crystal",
              "ruby": "Ruby", "sapphire": "Sapphire", "emerald": "Emerald", "firered": "FireRed", "leafgreen": "LeafGreen"}
GAME_GEN = {"red": 1, "blue": 1, "yellow": 1, "gold": 2, "silver": 2, "crystal": 2,
            "ruby": 3, "sapphire": 3, "emerald": 3, "firered": 3, "leafgreen": 3}
RULESET_NAMES = {"standard": "Standard", "ultimate": "Ultimate", "kaizo": "Kaizo", "survival": "Survival",
                 "superkaizo": "Super Kaizo", "doubles": "Kaizo Doubles", "original": "Original", "custom": "Custom"}
EDITABLE = {"cause", "notes", "starter", "level", "badges", "killerTrainer", "killerMon", "furthest", "status", "location"}


def _name(table, key):
    return table.get(key) or str(key or "").replace("-", " ").title()


def view(rec):
    """The record as the launcher shows it: automatic values with the user's edits on top, plus display names."""
    out = dict(rec)
    for k, v in (rec.get("edits") or {}).items():
        if k in EDITABLE:
            out[k] = v
    out["cause"] = rec.get("cause") or ""
    out["notes"] = rec.get("notes") or ""
    game, rs = out.get("game"), out.get("ruleset")
    if (not game or not rs) and out.get("profile") and "-" in out["profile"]:
        game, rs = out["profile"].split("-", 1)
        out["game"], out["ruleset"] = game, rs
    out["gameName"] = _name(GAME_NAMES, game)
    out["rulesetName"] = _name(RULESET_NAMES, str(rs or "").split("@", 1)[0])
    # Custom attempts go by the setup they were made with (the owner, 2026-12-04): each setup is its own group
    setup = rec.get("setup")
    if str(rs or "").split("@", 1)[0] == "custom" and isinstance(setup, dict) and setup.get("id"):
        out["setup"] = {"id": str(setup["id"]), "label": str(setup.get("label") or setup["id"])}
        out["group"] = f"{game}-custom:{out['setup']['id']}"
        out["rulesetName"] = "Custom · " + out["setup"]["label"]
    else:
        out.pop("setup", None)
        out["group"] = out.get("profile") or f"{game}-{rs}"
    out.setdefault("gen", GAME_GEN.get(game))
    out["milestones"] = rec.get("milestones") or []
    for k in ("badges", "trainers"):
        try:
            out[k] = int(out.get(k) or 0)
        except (TypeError, ValueError):
            out[k] = 0
    try:
        out["level"] = int(out["level"]) if out.get("level") not in (None, "") else None
    except (TypeError, ValueError):
        out["level"] = None
    return out


class AttemptLog:
    """Cached reader: load() re-reads the file only when it changed on disk. Attempts archived by the launcher's
    "Reset attempts" or by archiving a run (a record with "archived") are left out, as the launcher's Attempt log
    leaves them out until "Archived" is picked: the stats, the overlay and the log count the same attempts.
    include_archived=True reads them too."""

    def __init__(self, path=DEFAULT_LOG, include_archived=False):
        self.path = path
        self.include_archived = include_archived
        self._mtime = None
        self._rows = []

    def load(self):
        try:
            mtime = os.stat(self.path).st_mtime_ns
        except OSError:
            self._rows, self._mtime = [], None
            return self._rows
        if mtime != self._mtime:
            try:
                with open(self.path, encoding="utf-8-sig") as f:     # -sig: a file saved by Notepad starts with a BOM
                    db = json.load(f)
            except (OSError, ValueError):
                return self._rows  # mid-write; keep the last good copy
            att = db.get("attempts") if isinstance(db, dict) else None
            recs = att.values() if isinstance(att, dict) else att if isinstance(att, list) else []
            self._rows = [view(r) for r in recs if isinstance(r, dict) and (self.include_archived or not r.get("archived"))]
            self._mtime = mtime
        return self._rows


def read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None
