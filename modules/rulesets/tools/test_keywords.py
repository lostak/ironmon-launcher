"""Tests the hidden search keywords in rules/rules.json, Gen 3.

    python tools\\test_keywords.py            (exit code 0 = all good)

It builds each game + mode's rule list the way the launcher does (inherited modes first, `replaces`, then the
family's game rules), adds each rule's `keywords` plus `keywords_by_game[<game>]`, and searches by word start.
Checks: every Gen 3 gym leader, Elite Four member and champion finds the rules about them in their own games,
and no name leaks into the other family's games (no Brock on Emerald, no Roxanne on FireRed).
If the launcher is next door, it also says whether its rulebook reads `keywords_by_game` yet.
"""
import json
import os
import re
import sys


def _read(path, mode="r", **kw):
    with open(path, mode, **kw) as f:
        return f.read()


def _jload(path, **kw):
    with open(path, **kw) as f:
        return json.load(f)


def _jdump(obj, path, mode="w", indent=None, **kw):
    with open(path, mode, **kw) as f:
        json.dump(obj, f, indent=indent)

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = os.path.join(HERE, "..", "rules", "rules.json")
GAMES = {"ruby": "rse", "sapphire": "rse", "emerald": "rse", "firered": "frlg", "leafgreen": "frlg"}
MODES = ["original", "standard", "ultimate", "kaizo", "survival", "superkaizo", "doubles", "kaizoplus", "kaizoplus_touring", "kaizoplus_minus"]
KP = {"emerald", "firered", "leafgreen"}  # Kaizo Ironmon+ (unofficial) is built for these only
NO_SK = {"ruby", "sapphire"}  # no Super Kaizo for Ruby/Sapphire

RSE_GYMS = ["roxanne", "brawly", "wattson", "flannery", "norman", "winona", "tate", "liza"]
RSE_E4 = ["sidney", "phoebe", "glacia", "drake"]
FRLG_GYMS = ["brock", "misty", "surge", "erika", "koga", "sabrina", "blaine", "giovanni"]
FRLG_E4 = ["lorelei", "bruno", "agatha", "lance"]
GYMS = {"ruby": RSE_GYMS + ["wallace"], "sapphire": RSE_GYMS + ["wallace"], "emerald": RSE_GYMS + ["juan"],
        "firered": FRLG_GYMS, "leafgreen": FRLG_GYMS}
E4 = {"ruby": RSE_E4, "sapphire": RSE_E4, "emerald": RSE_E4, "firered": FRLG_E4, "leafgreen": FRLG_E4}
CHAMP = {"ruby": ["steven"], "sapphire": ["steven"], "emerald": ["wallace", "steven"], "firered": [], "leafgreen": []}
# names that belong to one family only: they must find nothing in the other family's games
ONLY = {"rse": ["roxanne", "brawly", "flannery", "winona", "tate", "liza", "sidney", "phoebe", "glacia", "juan"],
        "frlg": ["brock", "misty", "erika", "koga", "sabrina", "blaine", "giovanni", "lorelei", "bruno", "agatha",
                 "lance"]}
WORD = re.compile(r"[a-z0-9]+")


def rules_for(data, game, mode):
    modes = data["modes"]
    order, seen = [], set()

    def walk(mid):
        if mid in seen or mid not in modes:
            return
        seen.add(mid)
        for p in modes[mid].get("inherits") or []:
            walk(p)
        order.append(mid)

    walk(mode)
    merged = {}

    def add(r):
        if r.get("replaces"):
            merged.pop(r["replaces"], None)
        merged[r["id"]] = r

    for mid in order:
        for r in modes[mid].get("rules") or []:
            add(r)
    for r in data["game_rules"].get(GAMES[game], []):
        if mode in (r.get("modes") or []) and (not r.get("games") or game in r["games"]):
            add(r)
    return list(merged.values())


def hay(r, game):
    kw = list(r.get("keywords") or []) + list((r.get("keywords_by_game") or {}).get(game, []))
    return WORD.findall(" ".join([r.get("title", ""), r.get("text", "")] + kw).lower())


def hits(rules, game, q):
    qs = WORD.findall(q.lower())
    return [r["id"] for r in rules if all(any(w.startswith(x) for w in hay(r, game)) for x in qs)]


def main():
    data = _jload(RULES, encoding="utf-8")
    fails = []
    # shape: keywords are lower-case strings; keywords_by_game only names Gen 3 games
    for r in [r for m in data["modes"].values() for r in m["rules"]] + \
             [r for fam in data["game_rules"].values() for r in fam]:
        for k in (r.get("keywords") or []) + [k for v in (r.get("keywords_by_game") or {}).values() for k in v]:
            if not isinstance(k, str) or k != k.lower() or not k.strip():
                fails.append(f"{r['id']}: bad keyword {k!r}")
        for g in r.get("keywords_by_game") or {}:
            if g not in GAMES:
                fails.append(f"{r['id']}: keywords_by_game names unknown game {g!r}")
    checked = 0
    for game, fam in GAMES.items():
        for mode in MODES:
            if mode == "superkaizo" and game in NO_SK:
                continue
            if mode.startswith("kaizoplus") and game not in KP:
                continue
            rules = rules_for(data, game, mode)
            # every mode: the Elite Four and the champion find the win condition
            for name in E4[game] + CHAMP[game]:
                checked += 1
                if not hits(rules, game, name):
                    fails.append(f"{game}/{mode}: '{name}' finds nothing")
            # gym rules exist from Ultimate on: each leader finds at least one
            if mode not in ("original", "standard"):
                for name in GYMS[game]:
                    checked += 1
                    if not hits(rules, game, name):
                        fails.append(f"{game}/{mode}: gym leader '{name}' finds nothing")
            # no leaks across families
            other = "frlg" if fam == "rse" else "rse"
            for name in ONLY[other]:
                checked += 1
                h = hits(rules, game, name)
                if h:
                    fails.append(f"{game}/{mode}: '{name}' is not in this game but finds {h}")
    # game-specific within RSE: Juan is Emerald's 8th leader only, Wallace is Ruby/Sapphire's
    for game, name, want in (("ruby", "juan", False), ("emerald", "juan", True), ("ruby", "wallace", True)):
        h = hits(rules_for(data, game, "kaizo"), game, name)
        checked += 1
        if bool(h) != want:
            fails.append(f"{game}/kaizo: '{name}' {'finds nothing' if want else 'should find nothing but finds ' + str(h)}")
    # the launcher, if present: does its rulebook read keywords_by_game yet?
    launcher = os.path.normpath(os.path.join(HERE, "..", "..", "..", "Launcher"))
    note = ""
    if os.path.isdir(os.path.join(launcher, "app")):
        sys.path.insert(0, launcher)
        try:
            from app import rulebook  # noqa: E402
            got = [r["title"] for r in rulebook.rules("emerald", "kaizo")["rules"] if rulebook.matches(r, "roxanne")]
            note = ("launcher rulebook reads keywords_by_game: yes" if got else
                    "launcher rulebook reads keywords_by_game: NOT YET (gym leader names on shared rules won't be found "
                    "in the app until rulebook._rule adds r['keywords_by_game'][game_id] to the keywords)")
        except Exception as e:  # the launcher is not this module's; never fail the test on it
            note = f"launcher rulebook not checked: {e}"
    for f in fails:
        print("FAIL", f)
    print(f"{checked} searches checked, {len(fails)} failures")
    if note:
        print(note)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
