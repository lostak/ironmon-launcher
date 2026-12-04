"""The rules for one game + mode, for the Rules quick-panel: the mode's own rules plus every mode it inherits
(a rule with the same id in a later mode replaces the earlier one), then the game family's extra rules.

Read from the module rules files (modules/rulesets/rules/rules.json for Gen 3, modules/gen12/rules/rules.json for
Gen 1/2); the launcher holds no rule text of its own.
"""
import json
import os

from . import catalog, core

FILES = {3: os.path.join(core.ROOT, "modules", "rulesets", "rules", "rules.json"),
         1: os.path.join(core.ROOT, "modules", "gen12", "rules", "rules.json"),
         2: os.path.join(core.ROOT, "modules", "gen12", "rules", "rules.json")}
FAMILY = {"rse": "rse", "frlg": "frlg", "rby": "gen1", "gsc": "gen2"}


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


# Search matches a rule's title, text, where it comes from and its hidden "keywords" (rules.json field: everyday words
# a player might type, such as "potion" or "dead"; searched, never shown). No extra synonym expansion here: the
# keywords are curated per rule, and a broad expansion matched too much (QA Q10).


def _rule(r, source):
    kw = r.get("keywords") or []
    return {"id": r["id"], "title": r.get("title", ""), "text": r.get("text", ""), "from": source,
            "keywords": [str(k) for k in (kw if isinstance(kw, list) else [kw])]}


def haystack(rule):
    """Everything a search matches against (lower case). Keywords are searched but never shown."""
    return " ".join([rule.get("title", ""), rule.get("text", ""), rule.get("from", "")] + rule.get("keywords", [])).lower()


def matches(rule, query):
    """True when every word of the query appears in the rule (its text or its keywords)."""
    hay = haystack(rule)
    for word in query.lower().split():
        if word not in hay:
            return False
    return True


def rules(game_id, mode):
    """{"game", "mode", "name", "summary", "rules": [{id, title, text, from}], "error"?}."""
    g = catalog.GAME.get(game_id)
    if not g:
        return {"error": "Unknown game.", "rules": []}
    data = _load(FILES[g["gen"]])
    modes = data.get("modes") or {}
    m = modes.get(mode)
    if not m:
        return {"game": g["name"], "mode": mode, "name": (catalog.RULESET_INFO.get(mode) or (mode,))[0],
                "summary": "", "rules": [], "error": "There are no written rules for this mode."}
    order, seen = [], set()

    def walk(mid):  # inherited modes first, each once, then the mode itself
        if mid in seen or mid not in modes:
            return
        seen.add(mid)
        for parent in modes[mid].get("inherits") or []:
            walk(parent)
        order.append(mid)

    walk(mode)
    merged = {}
    for mid in order:
        for r in modes[mid].get("rules") or []:
            # same id: the later mode's version replaces the text, keeping the rule's place in the list
            merged[r["id"]] = _rule(r, modes[mid].get("name", mid))
    for r in (data.get("game_rules") or {}).get(FAMILY.get(g["family"], ""), []):
        if mode not in (r.get("modes") or []):
            continue
        if r.get("games") and game_id not in r["games"]:
            continue
        merged[r["id"]] = _rule(r, g["name"])
    return {"game": g["name"], "mode": mode, "name": m.get("name", mode), "summary": m.get("summary", ""),
            "rules": list(merged.values())}


def as_text(game_id, mode):
    """Plain text of the rules (for a quick look or copy)."""
    r = rules(game_id, mode)
    out = [f"{r.get('game', '')} {r.get('name', '')}".strip(), r.get("summary", ""), ""]
    out += [f"- {x['title']}: {x['text']}" for x in r["rules"]]
    return "\n".join(out)
