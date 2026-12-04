"""Rule text and per-mode behaviour for Gen 1/2 Ironmon (from rules/rules.json)."""
import json, os

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES = json.load(open(os.path.join(_ROOT, "rules", "rules.json"), encoding="utf-8"))
MODES = list(RULES["modes"])


def ruleset(gen, mode, game=None):
    """Rules for one gen + mode: {'id','name','official','run_ends','summary','rules': [...]}.

    rules are in reading order: inherited modes first, then the mode's own rules, then game-specific
    rules for that gen (only those for `game`, a game id, when a rule lists its games). Each rule has id, title,
    text, 'keywords' (hidden search words, never shown) and 'from' (the mode it comes from, or 'gen1'/'gen2').
    A rule with "replaces": "<id>" (or a list of ids) takes the place of that inherited rule, so each game shows
    one version of it.
    """
    if mode not in RULES["modes"]:
        raise ValueError(f"unknown ruleset {mode!r}; expected one of {', '.join(MODES)}")
    m = RULES["modes"][mode]
    out = []

    def add(rule):
        gone = rule.get("replaces") or []
        gone = [gone] if isinstance(gone, str) else list(gone)
        at = [i for i, x in enumerate(out) if x["id"] in gone or x["id"] == rule["id"]]
        if at:
            out[at[0]] = rule
            for i in reversed(at[1:]):
                del out[i]
        else:
            out.append(rule)

    for parent in m["inherits"] + [mode]:
        for r in RULES["modes"][parent]["rules"]:
            add(dict(r, **{"from": parent}))
    key = f"gen{gen}"
    for r in RULES["game_rules"].get(key, []):
        if mode in r["modes"] and (game is None or game in r.get("games", [game])):
            rule = {"id": r["id"], "title": r["title"], "text": r["text"], "keywords": r.get("keywords", []),
                    "from": key}
            if r.get("replaces"):
                rule["replaces"] = r["replaces"]
            add(rule)
    return {
        "id": mode, "name": m["name"], "official": m["official"], "run_ends": m["run_ends"],
        "summary": m["summary"], "status_note": m.get("status_note"),
        "seed_supported": m.get("seed_supported", True), "games": m.get("games"),
        "rules": out,
    }
