"""Draws the Gen 1/2 info panel to a PNG, the way the bridge draws it in BizHawk, so its layout can be checked without
a Game Boy ROM.

    python tools/preview_panel.py [panel.txt] [--out preview.png] [--scale 3]

With no panel.txt it renders a set of sample states (outside battle, in battle with stat stages, a long nickname with
a status and an item, an empty party) built from synthetic ROM tables, side by side next to a blank 160x144 game
screen. Needs Pillow. Uses Franklin Gothic Medium (the font the bridge asks BizHawk for) when Windows has it.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from gen12 import panel, romdata  # noqa: E402

FONT = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "framd.ttf")
GAME_W, GAME_H = 160, 144
GAP = 3        # px of clear space wanted between two texts on a line


def parse(text):
    """(header, items) from panel.txt text: header (w, h, bg, border); items as panel.build() makes them."""
    header, items = None, []
    for line in text.splitlines():
        parts = line.split("|")
        if parts[0] == "G12P" and len(parts) >= 6:
            header = (int(parts[2]), int(parts[3]), parts[4], parts[5])
        elif parts[0] == "T" and len(parts) >= 5:
            items.append(("T", int(parts[1]), int(parts[2]), parts[3], "|".join(parts[4:])))
        elif parts[0] == "R" and len(parts) >= 6:
            items.append(("R", int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4]), parts[5]))
    return header, items


def problems(text, measure=None):
    """Text that runs past the panel's right edge, or into the next text on the same line, as readable strings.
    measure(s) -> width in px at 1x; default: the panel font through Pillow."""
    if measure is None:
        from PIL import ImageFont
        try:
            font = ImageFont.truetype(FONT, 9)
        except OSError:
            font = ImageFont.load_default()
        measure = font.getlength
    header, items = parse(text)
    width = header[0] if header else panel.WIDTH
    out, rows = [], {}
    for it in items:
        if it[0] == "T" and it[4]:
            rows.setdefault(it[2], []).append((it[1], it[1] + measure(it[4]), it[4]))
    for y, row in sorted(rows.items()):
        row.sort()
        for (x1, r1, s1), (x2, _, s2) in zip(row, row[1:]):
            if r1 + GAP > x2:
                out.append(f"'{s1}' runs into '{s2}' (y {y})")
        x, r, s = row[-1]
        if r > width - 2:
            out.append(f"'{s}' runs past the panel (y {y})")
    return out


def _rgb(hexcolor):
    return tuple(int(hexcolor[i:i + 2], 16) for i in (0, 2, 4))


def draw(text, scale=3):
    """A PIL image of the game area (blank) plus the panel, like BizHawk with 150 px of right padding. Drawn at 1x
    (BizHawk draws 9 px text into the 1x frame; checked against a live Tracker screenshot, whose text widths match
    Pillow's 9 px Franklin Gothic) and then enlarged with square pixels, as BizHawk's window does."""
    from PIL import Image, ImageDraw, ImageFont
    header, items = parse(text)
    w, h, bg, border = header or (panel.WIDTH, panel.HEIGHT, "16212B", "323C44")
    img = Image.new("RGB", (GAME_W + w, max(GAME_H, h)), (0, 0, 0))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(FONT, 9)
    except OSError:
        font = ImageFont.load_default()
    x0 = GAME_W
    d.rectangle([x0, 0, x0 + w - 1, h - 1], fill=_rgb(bg), outline=_rgb(border))
    for it in items:
        if it[0] == "R":
            _, x, y, rw, rh, col = it
            if rw > 0 and rh > 0:
                d.rectangle([x0 + x, y, x0 + x + rw - 1, y + rh - 1], fill=_rgb(col))
        else:
            _, x, y, col, s = it
            d.text((x0 + x, y), s, font=font, fill=_rgb(col))
    return img.resize((img.width * scale, img.height * scale), Image.NEAREST), problems(text)


def samples():
    """[(label, panel.txt text)] for the sample states."""
    import test_panel as tp
    rd = romdata.RomData("crystal", romdata.parse_file(tp.crystal_rom().file()))
    c = panel.DEFAULT_THEME
    battle = {"kind": "trainer", "player_slot": 1, "player_stages": {"atk": 2, "spe": -1, "acc": -1},
              "player_mon": {"moves": [{"id": 52, "pp": 3}]}, "enemy_mon": {"types": ["Grass"]}}
    long = tp.cyndaquil(nickname="QUILAVALANCHE", status="PAR", held_item="Mystery Berry", level=13, exp=1800)
    widest = tp.cyndaquil(nickname="MMMMMMMMMMMMMM", status="FRZ", held_item="Brightpowder Plus", level=100, exp=0,
                          hp=999, max_hp=999, stats={k: 999 for k in ("atk", "def", "spe", "spa", "spd")},
                          moves=[{"id": 33, "name": "Dynamicpunch", "pp": 56, "pp_ups": 3},
                                 {"id": 52, "name": "Thunderpunch", "pp": 40, "pp_ups": 3},
                                 {"id": 45, "name": "Hidden Power", "pp": 64, "pp_ups": 3},
                                 {"id": 10, "name": "Dragonbreath", "pp": 56, "pp_ups": 3}])
    stages = {"kind": "wild", "player_slot": 1, "enemy_mon": {"types": ["Ghost"]},
              "player_stages": {"atk": 6, "def": -6, "spe": 6, "spa": -6, "spd": 6, "acc": -6, "eva": 6}}
    out = [("outside battle", tp.snap(tp.cyndaquil())),
           ("widest values", tp.snap(widest, stages)),
           ("in battle vs Grass", tp.snap(tp.cyndaquil(), battle)),
           ("long name, status, item", tp.snap(long)),
           ("empty party", {"party": []})]
    tally = {"Route 29": {"PIDGEY": 4, "SENTRET": 2, "HOOTHOOT": 1}, "Route 46": {"GEODUDE": 3, "SPEAROW": 3,
             "RATTATA": 2, "PHANPY": 1, "JIGGLYPUFF": 1}}
    here = [("encounter odds here", dict(tp.snap(tp.cyndaquil()), location={"name": "Route 29"})),
            ("many species here, long name", dict(tp.snap(long), location={"name": "Route 46"})),
            ("odds in a wild battle", dict(tp.snap(tp.cyndaquil(), stages), location={"name": "Route 46"}))]
    return ([(label, panel.render(panel.build(s, rd, c), c)) for label, s in out]
            + [(label, panel.render(panel.build(s, rd, c, tally), c)) for label, s in here])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("panel", nargs="?", help="a panel.txt to draw (default: the sample states)")
    ap.add_argument("--out", default="panel_preview.png")
    ap.add_argument("--scale", type=int, default=3)
    a = ap.parse_args(argv)
    from PIL import Image
    if a.panel:
        with open(a.panel, encoding="utf-8") as f:
            shots = [(os.path.basename(a.panel), f.read())]
    else:
        shots = samples()
    images, found = [], []
    for label, text in shots:
        img, _ = draw(text, a.scale)
        images.append(img)
        found += [f"{label}: {p}" for p in problems(text)]
    gap = 4 * a.scale
    sheet = Image.new("RGB", (max(i.width for i in images), sum(i.height for i in images) + gap * (len(images) - 1)), (40, 40, 40))
    y = 0
    for img in images:
        sheet.paste(img, (0, y))
        y += img.height + gap
    sheet.save(a.out)
    print(f"wrote {a.out}")
    for p in found:
        print("LAYOUT " + p)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
