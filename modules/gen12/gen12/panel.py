"""The Gen 1/2 info panel: the Pokemon you're using, shown beside the game in BizHawk without any clicks.

Session.poll() writes <runtime>/panel.txt from the latest snapshot; the bridge (lua/gen12_bridge.lua) widens the
BizHawk screen and draws it to the right of the game, like the Gen 3 Ironmon Tracker.

What it shows, for your lead (in battle: the Pokemon you have out):
    name, level, types, HP (coloured by how much is left), status, held item (Gen 2)
    exp to the next level, the level it evolves at (or how) and the next level it learns a move
    its stats, and in battle its stat stages (+1 Atk, -2 Spe ...)
    each move's type, PP left / max, power and accuracy; in battle the power is coloured by how well it hits the
    opponent's types (green: super effective, red: resisted, grey: no effect)

Ironmon-fair: only your own Pokemon. Move, growth and evolution data come from the seed's own ROM (romdata.py), the
same kind of facts the Gen 3 Tracker shows; nothing reads the opponent's party or a trainer's team. The opponent's
types are the ones the battle shows.

panel.txt format (read by the bridge), one item per line, '|' separated:
    G12P|1|<width>|<height>|<background RRGGBB>|<border RRGGBB>
    T|<x>|<y>|<RRGGBB>|<text>        text at x, y inside the panel
    R|<x>|<y>|<w>|<h>|<RRGGBB>       a filled box (HP and exp bars)
"""
import configparser
import os

from . import encounters, romdata

WIDTH, HEIGHT = 150, 144          # 144: the Game Boy screen's height
LINE = 10
# Move table columns, from measured widths at the bridge's font (9 px Franklin Gothic Medium): a 12-letter move name
# is ~58 px (3 px clear before Type), "NOR" 18, "40/40" 24, "Pow" 16, "100" 15 (tools/preview_panel.py checks nothing overlaps)
COL_TYPE, COL_PP, COL_POW, COL_ACC = 65, 86, 113, 132
STAT_LABELS = {"atk": "ATK", "def": "DEF", "spe": "SPD", "spc": "SPC", "spa": "SAT", "spd": "SDF"}
STAGE_LABELS = {"atk": "Atk", "def": "Def", "spe": "Spe", "spc": "Spc", "spa": "SpA", "spd": "SpD", "acc": "Acc",
                "eva": "Eva"}
DEFAULT_THEME = {"Default_text": "EEF5F8", "Header_text": "FFCC1A", "Upper_box_border": "323C44",
                 "Upper_box_background": "16212B", "Positive_text": "7ED36F", "Negative_text": "EF5B55",
                 "Intermediate_text": "E0B84A", "Lower_box_text": "EEF5F8"}
_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRACKER_SETTINGS = os.path.join(_HERE, "..", "..", "Ironmon-Tracker", "Settings.ini")


def theme(settings_path=TRACKER_SETTINGS):
    """The Ironmon Tracker's colours ([theme] in its Settings.ini, which the launcher keeps in step with its look),
    so Gen 1/2 matches Gen 3. Defaults when the file or a key is missing."""
    out = dict(DEFAULT_THEME)
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(settings_path, encoding="utf-8")
        for k, v in (cp["theme"] if cp.has_section("theme") else {}).items():
            v = v.strip().lstrip("#")
            if len(v) == 6 and all(c in "0123456789abcdefABCDEF" for c in v):
                out[k] = v.upper()
    except (OSError, configparser.Error, UnicodeDecodeError):
        pass
    return out


# Pixel widths of ASCII 32..126 in the bridge's 9 px Franklin Gothic Medium (tools/preview_panel.py measures the same)
_WIDTHS = "22355762335522245555555555225555655565566236476656654558555343555554553552252855553435464443535"


def text_width(s):
    """Width in px of s as the bridge draws it (other characters count as 6)."""
    return sum(int(_WIDTHS[ord(ch) - 32]) if 32 <= ord(ch) < 127 else 6 for ch in str(s))


def _mix(a, b):
    """The colour halfway between two RRGGBB colours (a dimmed text colour that still reads on the background)."""
    try:
        return "".join(f"{(int(a[i:i + 2], 16) + int(b[i:i + 2], 16)) // 2:02X}" for i in (0, 2, 4))
    except (TypeError, ValueError):
        return a


def max_pp(base, ups):
    return base + (base // 5) * (ups or 0)


def _abbr(type_name):
    return (type_name or "")[:3].upper()


def _clip(text, n):
    text = str(text or "")
    return text if len(text) <= n else text[:n - 1] + "."


def selected(snap):
    """(party slot, party mon, battle mon or None): the Pokemon you have out in battle, else your lead."""
    party = (snap or {}).get("party") or []
    if not party:
        return None, None, None
    b = (snap or {}).get("battle") or {}
    if b.get("kind") in ("wild", "trainer"):
        slot = b.get("player_slot") or 1
        if 1 <= slot <= len(party):
            return slot, party[slot - 1], b.get("player_mon")
    return 1, party[0], None


def evolution_text(evos, level):
    """'Evolves Lv 16', 'Can evolve now', 'Evo: Fire Stone', 'Evo: trade', 'Evo: happy (night)' (happiness) or None."""
    if not evos:
        return None
    e = evos[0]
    if e["method"] in ("level", "stats"):
        return "Can evolve now" if level >= e["level"] else f"Evolves Lv {e['level']}"
    if e["method"] == "item":
        return f"Evo: {e.get('item') or 'item'}"
    if e["method"] == "happiness":
        return "Evo: happy" + (f" ({e['when']})" if e.get("when") else "")
    return "Evo: trade"


def build(snap, rom=None, colors=None, tally=None):
    """The panel as a list of draw items: ("T", x, y, color, text) and ("R", x, y, w, h, color).
    tally: the tracker's wild encounter counts ({map: {species: n}}) for the "7 met: Pidgey 57% ..." odds line."""
    c = dict(DEFAULT_THEME, **(colors or {}))
    out = []

    def text(x, y, s, color=None):
        out.append(("T", x, y, color or c["Default_text"], str(s)))

    slot, mon, bmon = selected(snap)
    if not mon:
        text(4, 4, "Gen 1/2 tracker", c["Header_text"])
        text(4, 4 + LINE, "No Pokemon in your party yet")
        return out
    gen = (snap or {}).get("gen") or (rom.gen if rom else 1)
    sid = (mon.get("species") or {}).get("id")
    y = 3
    # name and level
    name = mon.get("nickname") or (mon.get("species") or {}).get("name") or "?"
    text(4, y, _clip(name.upper(), 14), c["Header_text"])
    text(112, y, f"Lv {mon.get('level')}")
    y += LINE
    # types and HP
    types = (bmon or {}).get("types") or mon.get("types") or (rom.types(sid) if rom else None) or []
    text(4, y, "/".join(_abbr(t) for t in types) or "")
    hp, mhp = mon.get("hp") or 0, mon.get("max_hp") or 0
    frac = hp / mhp if mhp else 0
    hp_col = c["Positive_text"] if frac > 0.5 else c["Intermediate_text"] if frac > 0.2 else c["Negative_text"]
    text(80, y, f"HP {hp}/{mhp}", hp_col)
    y += LINE
    out.append(("R", 80, y - 1, 64, 2, c["Upper_box_border"]))
    if mhp:
        out.append(("R", 80, y - 1, max(1, round(64 * frac)) if hp else 0, 2, hp_col))
    status = mon.get("status")            # "SLP", "PSN", "BRN", "FRZ", "PAR" or None
    if status:
        text(4, y, status, c["Negative_text"])
    if mon.get("held_item"):
        text(30 if status else 4, y, _clip(f"Item: {mon['held_item']}", 24 if status else 28))
    if status or mon.get("held_item"):
        y += LINE
    # exp, evolution, next move
    exp = rom.exp_progress(sid, mon.get("level") or 0, mon.get("exp")) if rom and sid else None
    if exp:
        if exp["next_level"]:
            text(4, y, f"Exp {exp['to_next']} to Lv {exp['next_level']}")
            out.append(("R", 104, y + 4, 40, 2, c["Upper_box_border"]))
            out.append(("R", 104, y + 4, round(40 * exp["percent"] / 100), 2, c["Intermediate_text"]))
        else:
            text(4, y, "Lv 100: max level")
        y += LINE
    if rom and sid:
        evos, levels = rom.evos_and_moves(sid)
        lv = mon.get("level") or 0
        nxt = min((v for v in levels if v > lv), default=None)
        parts = [p for p in (evolution_text(evos, lv), f"move Lv {nxt}" if nxt else "no more moves") if p]
        text(4, y, _clip(", ".join(parts), 31), c["Intermediate_text"])
        y += LINE
    # stats and stages
    stats = mon.get("stats") or {}
    keys = [k for k in ("atk", "def", "spe", "spc", "spa", "spd") if k in stats]
    for row in (keys[:3], keys[3:]):
        for i, k in enumerate(row):
            text(4 + i * 48, y, f"{STAT_LABELS[k]} {stats[k]}")
        if row:
            y += LINE
    stages = ((snap or {}).get("battle") or {}).get("player_stages") or {}
    moved = [(k, v) for k, v in stages.items() if v]
    if moved:
        x = 4
        for k, v in moved[:5]:
            s = f"{STAGE_LABELS.get(k, k)}{v:+d}"
            text(x, y, s, c["Positive_text"] if v > 0 else c["Negative_text"])
            x += 6 * len(s) - 2
        y += LINE
    # encounter odds on this map (not during a trainer battle), when there's room above the moves
    here = encounters.panel_line(tally, ((snap or {}).get("location") or {}).get("name"),
                                 fits=lambda line: text_width(line) <= WIDTH - 8)
    if here and ((snap or {}).get("battle") or {}).get("kind") != "trainer" and y + LINE <= HEIGHT - 5 * LINE - 2:
        text(4, y, here, c["Intermediate_text"])
        y += LINE
    # moves
    y = max(y + 2, HEIGHT - 5 * LINE - 2)
    out.append(("R", 2, y - 2, WIDTH - 4, 1, c["Upper_box_border"]))
    for x, h in ((4, "Move"), (COL_TYPE, "Type"), (COL_PP, "PP"), (COL_POW, "Pow"), (COL_ACC, "Acc")):
        text(x, y, h, c["Header_text"])
    y += LINE
    enemy_types = (((snap or {}).get("battle") or {}).get("enemy_mon") or {}).get("types")
    chart = rom.type_chart() if rom and enemy_types else None
    pp_now = {m["id"]: m.get("pp") for m in ((bmon or {}).get("moves") or [])}
    for m in (mon.get("moves") or [])[:4]:
        info = rom.move(m["id"]) if rom else None
        text(4, y, _clip(m.get("name"), 12))
        if info:
            text(COL_TYPE, y, _abbr(info["type"]))
            left = pp_now.get(m["id"], m.get("pp"))
            mx = max_pp(info["pp"], m.get("pp_ups"))
            text(COL_PP, y, f"{left}/{mx}", c["Negative_text"] if left == 0 else None)
            power = str(info["power"]) if info["power"] > 1 else "-"
            col = None
            if chart is not None and info["power"]:
                eff = rom.effectiveness(info["type"], enemy_types, chart)
                col = (c["Positive_text"] if eff > 1 else c["Negative_text"] if 0 < eff < 1
                       else _mix(c["Default_text"], c["Upper_box_background"]) if eff == 0 else None)
            text(COL_POW, y, power, col)
            text(COL_ACC, y, f"{info['accuracy']}")
        else:
            text(COL_PP, y, f"{m.get('pp')}")
        y += LINE
    return out


def render(items, colors=None):
    """panel.txt contents for build()'s items."""
    c = dict(DEFAULT_THEME, **(colors or {}))
    lines = [f"G12P|1|{WIDTH}|{HEIGHT}|{c['Upper_box_background']}|{c['Upper_box_border']}"]
    for it in items:
        if it[0] == "T":
            lines.append(f"T|{it[1]}|{it[2]}|{it[3]}|{str(it[4]).replace('|', '/').replace(chr(10), ' ')}")
        else:
            lines.append(f"R|{it[1]}|{it[2]}|{it[3]}|{it[4]}|{it[5]}")
    return "\n".join(lines) + "\n"
