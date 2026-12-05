"""Ruleset variants: a ruleset in modules/rulesets/manifest.json can list "variants" (Kaizo Ironmon+ has Ironmon+
Touring and Kaizo Ironmon-), each with its own rules mode and settings. The Play tab offers them as a picker inside the
ruleset's card, per run, like a Custom run's setup: the main run of Emerald Kaizo Ironmon+ can be Touring while an
extra run is Minus. No pick means the ruleset itself.

A run keeps the variant it was first launched with (lock(), from core.launch), so its attempts and records stay
comparable; to play another variant, start a new run. Stored in data/variants.json:
{"version": 1, "runs": {"emerald-kaizoplus@r4k2q": {"id": "minus", "locked": true}}}.

catalog.ruleset swaps in the variant's settings (recipe), rulebook.rules its rules mode (rules_mode); the game-over
check stays the Tracker's default, LeadPokemonFaints."""
import json
import os
import threading
import time

from . import catalog

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
STORE = os.path.join(DATA, "variants.json")
_lock = threading.RLock()


class VariantLocked(ValueError):
    """The run was already played with another variant."""


def _load():
    try:
        with open(STORE, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("runs"), dict):
            return d
    except (OSError, ValueError):
        pass
    return {"version": 1, "runs": {}}


def _save(d):
    os.makedirs(DATA, exist_ok=True)
    with open(STORE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(STORE + ".tmp", STORE)


def listed(game_id, rs_id):
    """The manifest's variants for this game + ruleset ([] for most): [{id, name, rules_mode, settings, ...}]."""
    entry = catalog.MANIFEST.get(f"{game_id}-{catalog.base_ruleset(rs_id)}")
    v = (entry[0].get("variants") if entry else None) or []
    return [x for x in v if isinstance(x, dict) and x.get("id")]


def chosen(game_id, rs_id):
    """The variant this run plays (its manifest dict), or None for the ruleset itself."""
    vs = listed(game_id, rs_id)
    if not vs:
        return None
    with _lock:
        pick = (_load()["runs"].get(catalog.profile_id(game_id, rs_id)) or {}).get("id")
    return next((x for x in vs if x["id"] == pick), None)


def locked(game_id, rs_id):
    with _lock:
        return bool((_load()["runs"].get(catalog.profile_id(game_id, rs_id)) or {}).get("locked"))


def choose(game_id, rs_id, vid):
    """Sets this run's variant ("" or None = the ruleset itself). Raises ValueError for an unknown one and
    VariantLocked once the run has been played with another."""
    vid = vid or ""
    vs = listed(game_id, rs_id)
    if vid and vid not in {x["id"] for x in vs}:
        raise ValueError(f"There's no variant called {vid!r} here.")
    with _lock:
        d = _load()
        pid = catalog.profile_id(game_id, rs_id)
        cur = d["runs"].get(pid) or {}
        if cur.get("locked") and (cur.get("id") or "") != vid:
            raise VariantLocked(f"This run already plays {name_of(game_id, rs_id)}. A run keeps the variant it "
                                "started with, so its records stay comparable: start a new run for another.")
        d["runs"][pid] = {"id": vid, "locked": bool(cur.get("locked")), "t": int(time.time())}
        _save(d)


def lock(game_id, rs_id):
    """Locks this run to its variant (first launch). No-op for a ruleset without variants."""
    if not listed(game_id, rs_id):
        return
    with _lock:
        d = _load()
        pid = catalog.profile_id(game_id, rs_id)
        cur = d["runs"].get(pid) or {"id": ""}
        if not cur.get("locked"):
            d["runs"][pid] = dict(cur, locked=True, t=int(time.time()))
            _save(d)


def name_of(game_id, rs_id):
    v = chosen(game_id, rs_id)
    return v.get("name") or v["id"] if v else catalog.ruleset_name(rs_id)


def rules_mode(game_id, rs_id):
    """The rules mode to show for this run: its variant's, else the ruleset's own (run id dropped)."""
    v = chosen(game_id, rs_id)
    return (v.get("rules_mode") if v else None) or catalog.base_ruleset(rs_id)


def apply(game_id, rs_id, recipe, files):
    """catalog.ruleset's recipe with the run's variant swapped in (settings, name tag, a note)."""
    v = chosen(game_id, rs_id)
    if not v or not recipe:
        return recipe
    s = v.get("settings_string") or files.get(v.get("settings"))
    if not s:
        return recipe
    r = dict(recipe, steps=[s], variant={"id": v["id"], "name": v.get("name") or v["id"]})
    r["notes"] = [f"Variant: {r['variant']['name']} (rules mode {v.get('rules_mode') or '-'})."] + list(recipe.get("notes") or [])
    return r


def status(game_id, rs_id):
    """What the Play tab's picker shows: {options: [{id, name, summary}], chosen, locked}."""
    from . import rulebook
    vs = listed(game_id, rs_id)
    if not vs:
        return {"options": [], "chosen": "", "locked": False}
    base = catalog.base_ruleset(rs_id)

    def summary(mode):
        try:
            return rulebook.rules(game_id, mode, exact=True).get("summary") or ""
        except Exception:
            return ""
    opts = [{"id": "", "name": catalog.ruleset_name(base), "summary": summary(base)}]
    opts += [{"id": x["id"], "name": x.get("name") or x["id"], "summary": summary(x.get("rules_mode") or base),
              "sameSeed": x.get("settings_string") == (catalog.MANIFEST[f"{game_id}-{base}"][0].get("settings_string"))}
             for x in vs]
    v = chosen(game_id, rs_id)
    return {"options": opts, "chosen": v["id"] if v else "", "locked": locked(game_id, rs_id)}
