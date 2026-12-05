"""Favorites and Nemesis (autopilot, 2026-12-04): the player's 3 favorite Pokemon and their 1 nemesis, picked once
and shown on the Play tab and in the Rules panel, so the starter pick in the lab is quick to check.

The rules (docs/pages/rules-kaizo.md, rulesets/sources/rules_gist.md):
  - Favorites clause: skip the random starter only if one of your 3 favorites is offered.
  - At most one favorite may be a legendary (sub-legendaries and mythicals count), and it must be under 600 BST.
  - Nemesis clause: one Pokemon you may never catch (one wild kill per run). If it's a starter, take the one that
    fights it, unless a favorite is offered.
The species list (Gen 1-3, BST, legendary flag) is app/species.json, made from the tracker's PokemonData.lua.
Stored in data/picks.json: {"favorites": [names], "nemesis": name or "", "set": t}.
"""
import json
import os
import threading
import time

from . import core

STORE = os.path.join(core.DATA, "picks.json")
SPECIES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "species.json")
MAX_FAVORITES = 3
LEGENDARY_BST_CAP = 600   # a legendary favorite must be under this
_lock = threading.RLock()
_species = []


def species():
    """[{name, bst, gen, legendary?}] for Gen 1-3, in the tracker's order (cached)."""
    if not _species:
        try:
            with open(SPECIES_FILE, encoding="utf-8") as f:
                _species.extend(json.load(f)["species"])
        except (OSError, ValueError, KeyError):
            core.note_error("picks.species")
    return _species


def _by_name():
    return {s["name"].lower(): s for s in species()}


def find(name):
    """The species entry for a name typed any way ("ho-oh", " Mudkip "), or None."""
    return _by_name().get(str(name or "").strip().lower())


def load():
    with _lock:
        try:
            with open(STORE, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                return {"favorites": [x for x in d.get("favorites") or [] if isinstance(x, str)][:MAX_FAVORITES],
                        "nemesis": d.get("nemesis") if isinstance(d.get("nemesis"), str) else "",
                        "set": d.get("set")}
        except (OSError, ValueError):
            pass
        return {"favorites": [], "nemesis": "", "set": None}


def check(favorites, nemesis):
    """Cleans the picks and checks them against the rules. Returns (favorites, nemesis, problems); a problem is a
    sentence. Unknown names, a 4th favorite or a repeat are problems too."""
    probs, favs = [], []
    for raw in favorites or []:
        raw = str(raw or "").strip()
        if not raw:
            continue
        s = find(raw)
        if not s:
            probs.append(f"{raw} isn't a Gen 1-3 Pokemon.")
        elif s["name"] in favs:
            probs.append(f"{s['name']} is on the list twice.")
        else:
            favs.append(s["name"])
    if len(favs) > MAX_FAVORITES:
        probs.append(f"Only {MAX_FAVORITES} favorites are allowed.")
    legs = [find(n) for n in favs if find(n).get("legendary")]
    if len(legs) > 1:
        probs.append("Only one favorite may be a legendary (" + ", ".join(s["name"] for s in legs) + ").")
    for s in legs:
        if s["bst"] >= LEGENDARY_BST_CAP:
            probs.append(f"A legendary favorite must be under {LEGENDARY_BST_CAP} BST: {s['name']} has {s['bst']}.")
    nem = str(nemesis or "").strip()
    if nem:
        s = find(nem)
        if not s:
            probs.append(f"{nem} isn't a Gen 1-3 Pokemon.")
        else:
            nem = s["name"]
            if nem in favs:
                probs.append(f"{nem} can't be a favorite and your nemesis.")
    return favs, nem, probs


def save(favorites, nemesis, now=None):
    """Saves the picks if they follow the rules; raises ValueError with the problems if not."""
    favs, nem, probs = check(favorites, nemesis)
    if probs:
        raise ValueError(" ".join(probs))
    d = {"favorites": favs, "nemesis": nem, "set": now if now is not None else time.time()}
    with _lock:
        os.makedirs(os.path.dirname(STORE), exist_ok=True)
        tmp = STORE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, STORE)
    return d


def status():
    """What the Play tab shows: the picks with their BST and legendary flag, and the species list for the picker."""
    d = load()
    info = lambda n: dict(find(n) or {"name": n, "bst": None})
    return {"favorites": [info(n) for n in d["favorites"]],
            "nemesis": info(d["nemesis"]) if d["nemesis"] else None,
            "max": MAX_FAVORITES, "legendaryCap": LEGENDARY_BST_CAP,
            "species": [s["name"] for s in species()]}


def summary():
    """One line for the Rules panel, or "" when nothing is picked."""
    d = load()
    parts = []
    if d["favorites"]:
        parts.append("Favorites: " + ", ".join(d["favorites"]))
    if d["nemesis"]:
        parts.append("Nemesis: " + d["nemesis"])
    return " · ".join(parts)
