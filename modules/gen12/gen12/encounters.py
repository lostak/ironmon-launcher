"""Encounter odds for Gen 1/2: how often each wild species has shown up on each map of this seed.

Ironmon-fair: only encounters the player has had are counted; the seed's encounter tables are never read.
"New species" odds are the Good-Turing estimate (the share of encounters here that were a species met once).
The panel and the launcher read the same numbers from Tracker.summary()["encounters"].
"""

# Gen 1/2 grass and cave maps have 10 wild slots, water 10 (Gen 1) / 3 (Gen 2); the decoder can't tell land from
# water, so no "up to N more" is given for these games.


def record(tally, location, species):
    """tally: {location: {species: count}}; returns the new count."""
    here = tally.setdefault(location, {})
    here[species] = here.get(species, 0) + 1
    return here[species]


def odds(counts):
    """{species: n} -> {total, rows: [{species, n, pct}] most first, newPct (None with no encounters)}."""
    counts = counts or {}
    total = sum(counts.values())
    rows = sorted(({"species": s, "n": n} for s, n in counts.items()), key=lambda r: (-r["n"], r["species"]))
    for r in rows:
        r["pct"] = round(100 * r["n"] / total) if total else 0
    singles = sum(1 for n in counts.values() if n == 1)
    return {"total": total, "rows": rows, "newPct": round(100 * singles / total) if total else None}


def panel_line(tally, location, width=34, fits=None):
    """'7 met: Pidgey 57% Rattata 29% +1' (wild encounters on this map), or None when nothing was met here yet.
    fits(line) -> bool decides what fits (the panel measures pixels); default: at most width characters."""
    fits = fits or (lambda line: len(line) <= width)
    o = odds((tally or {}).get(location))
    if not o["total"]:
        return None
    rows = o["rows"]
    parts = [f"{r['species'].title()} {r['pct']}%" for r in rows]
    for keep in range(len(parts), 0, -1):
        more = len(parts) - keep
        line = " ".join([f"{o['total']} met:"] + parts[:keep]) + (f" +{more}" if more else "")
        if fits(line) or keep == 1:
            return line
