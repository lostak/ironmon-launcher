"""The rules for one game + mode, for the Rules quick-panel: the mode's own rules plus every mode it inherits
(a rule with the same id in a later mode replaces the earlier one), then the game family's extra rules.

Read from the module rules files (modules/rulesets/rules/rules.json for Gen 3, modules/gen12/rules/rules.json for
Gen 1/2); the launcher holds no rule text of its own.
"""
import json
import os
import re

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


def _rule(r, source, game_id=None):
    kw = r.get("keywords") or []
    kw = list(kw) if isinstance(kw, list) else [kw]
    by_game = r.get("keywords_by_game") or {}
    if isinstance(by_game, dict):  # names that belong to one game only (gym leaders): searched there, never shown
        extra = by_game.get(game_id) or []
        kw += extra if isinstance(extra, list) else [extra]
    return {"id": r["id"], "title": r.get("title", ""), "text": r.get("text", ""), "from": source,
            "keywords": [str(k) for k in kw]}


def haystack(rule):
    """Everything a search matches against (lower case). Keywords are searched but never shown."""
    return " ".join([rule.get("title", ""), rule.get("text", ""), rule.get("from", "")] + rule.get("keywords", [])).lower()


WORD = re.compile(r"[a-z0-9]+")


def matches(rule, query):
    """True when every word of the query starts a word of the rule (its text or its keywords): "heal" finds
    "healing", but "red" no longer finds "required" or "covered" (QA round 10)."""
    words = WORD.findall(haystack(rule).replace("é", "e"))
    for q in WORD.findall(query.lower().replace("é", "e")):
        if not any(w.startswith(q) for w in words):
            return False
    return True


def rules(game_id, mode, exact=False):
    """{"game", "mode", "name", "summary", "rules": [{id, title, text, from}], "error"?}. mode is a rules mode or a
    ruleset id, run included ("kaizo@r4k2q"): a run's rules are its ruleset's, or its variant's (variants.py) unless
    exact (the mode as given)."""
    g = catalog.GAME.get(game_id)
    if not g:
        return {"error": "Unknown game.", "rules": []}
    if not exact and catalog.base_ruleset(mode) in catalog.RULESET_INFO:
        try:
            from . import variants
            mode = variants.rules_mode(game_id, mode)
        except Exception:
            mode = catalog.base_ruleset(mode)
    if catalog.base_ruleset(mode) == "custom":  # Custom: the player's own seed and no rules to follow
        return {"game": g["name"], "mode": "custom", "name": "Custom", "rules": [],
                "summary": "Custom has no Ironmon rules. Play however you like."}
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

    def put(r, source):
        # same id: the later version replaces the text, keeping the rule's place in the list. "replaces": X puts the
        # rule in X's place and drops X, so a mode never shows a rule next to the one it overrides (QA Q16).
        new = _rule(r, source, game_id)
        old = r.get("replaces")
        olds = old if isinstance(old, list) else [old] if old else []
        slot = next((o for o in olds if o in merged), None)
        if slot is not None and r["id"] not in merged:
            items = [(new["id"], new) if k == slot else (k, v) for k, v in merged.items()]
            merged.clear()
            merged.update(items)
        else:
            merged[r["id"]] = new
        for o in olds:
            if o != r["id"] and o != slot:
                merged.pop(o, None)

    for mid in order:
        for r in modes[mid].get("rules") or []:
            put(r, modes[mid].get("name", mid))
    for r in (data.get("game_rules") or {}).get(FAMILY.get(g["family"], ""), []):
        if mode not in (r.get("modes") or []):
            continue
        if r.get("games") and game_id not in r["games"]:
            continue
        put(r, g["name"])
    return {"game": g["name"], "mode": mode, "name": m.get("name", mode), "summary": m.get("summary", ""),
            "rules": list(merged.values())}


def as_text(game_id, mode):
    """Plain text of the rules (for a quick look or copy)."""
    r = rules(game_id, mode)
    out = [f"{r.get('game', '')} {r.get('name', '')}".strip(), r.get("summary", ""), ""]
    out += [f"- {x['title']}: {x['text']}" for x in r["rules"]]
    return "\n".join(out)
