"""Looks for the Game tab: a modern frame with a retro-handheld feel (chunky rounded panels, bevelled
screen well, pixel-style labels, classic palettes). No console body or controls are drawn.

A palette sets every colour of the app window; a frame style sets how the game screen is framed.
"""

# "dex" and "capsule" carry extra keys for the window chrome: shell (the device body / top bar), shellink,
# shellmute, hot (red action colour) and blue. Other palettes derive their chrome from bg.
PALETTES = {
    "dex":     {"name": "Dex (default)",   "bg": "#0d1116", "panel": "#16212b", "well": "#070a0d", "ink": "#eef5f8", "mute": "#8fa6b8", "accent": "#ffcc1a",
                "shell": "#c8261d", "shellink": "#ffffff", "shellmute": "#ffd9d4", "hot": "#e8372c", "blue": "#4d86f0"},
    "capsule": {"name": "Capsule",         "bg": "#0b0b0e", "panel": "#18181f", "well": "#050507", "ink": "#f4f4f6", "mute": "#9a9aac", "accent": "#ffcc1a",
                "shell": "#121217", "shellink": "#f4f4f6", "shellmute": "#9a9aac", "hot": "#e8372c", "blue": "#3f74e8"},
    "neon":    {"name": "Neon arcade",     "bg": "#0a0a14", "panel": "#15142a", "well": "#040409", "ink": "#f3f1ff", "mute": "#8f8cb8", "accent": "#2de2e6"},
    "ember":   {"name": "Ember", "bg": "#14161b", "panel": "#1c1f26", "well": "#0d0f13", "ink": "#e9e9ec", "mute": "#959aa5", "accent": "#ff8a3d"},
    "dmg":     {"name": "Classic green",   "bg": "#0f380f", "panel": "#306230", "well": "#0b2a0b", "ink": "#9bbc0f", "mute": "#8bac0f", "accent": "#c4e05a"},
    "pocket":  {"name": "Pocket grey",     "bg": "#2b2b2e", "panel": "#c5c4bd", "well": "#3a3a3d", "ink": "#1d1d20", "mute": "#5d5c58", "accent": "#8b1d3f"},
    "berry":   {"name": "Berry",           "bg": "#1d1020", "panel": "#3b1d42", "well": "#12081a", "ink": "#f4e6f7", "mute": "#b79bbd", "accent": "#ff4f9a"},
    "teal":    {"name": "Teal",            "bg": "#0d1d21", "panel": "#163238", "well": "#081316", "ink": "#e2f4f3", "mute": "#8fb5b6", "accent": "#3fd1c4"},
    "grape":   {"name": "Grape",           "bg": "#17142a", "panel": "#2b2550", "well": "#0e0c1c", "ink": "#ecebff", "mute": "#a7a3d6", "accent": "#a68bff"},
}

STYLES = {
    "dex": "Dex device",
    "arcade": "Arcade marquee",
    "bevel": "Bevelled panel",
    "flat": "Flat",
    "none": "No frame",
}

COLOUR_KEYS = ("bg", "panel", "well", "ink", "mute", "accent")
DEFAULTS = {"style": "dex", "palette": "dex"}

# Pixel-ish label font: Windows' bitmap "Terminal"/"Fixedsys" look right but don't scale; Consolas is the fallback
PIXEL_FONT = ("Consolas", 10, "bold")


def merged(saved):
    """Settings with every colour filled in: palette colours, then any custom overrides."""
    saved = saved or {}
    out = dict(DEFAULTS)
    if saved.get("style") in STYLES:
        out["style"] = saved["style"]
    if saved.get("palette") in PALETTES:
        out["palette"] = saved["palette"]
    out.update({k: v for k, v in PALETTES[out["palette"]].items() if k != "name"})
    for k in COLOUR_KEYS:
        v = (saved.get("custom") or {}).get(k)
        if isinstance(v, str) and len(v) == 7 and v.startswith("#"):
            out[k] = v
    out["custom"] = {k: v for k, v in (saved.get("custom") or {}).items() if k in COLOUR_KEYS}
    return out


def shade(hex_color, f):
    """Lighten (f > 0) or darken (f < 0) a #rrggbb colour."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    if f >= 0:
        r, g, b = (round(c + (255 - c) * f) for c in (r, g, b))
    else:
        r, g, b = (round(c * (1 + f)) for c in (r, g, b))
    return "#%02x%02x%02x" % (r, g, b)


def round_rect(cv, x0, y0, x1, y1, r, **kw):
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
           x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return cv.create_polygon(pts, smooth=True, splinesteps=24, **kw)


def fit(aw, ah, aspect):
    if not aspect:
        return aw, ah
    w = min(aw, round(ah * aspect))
    return w, min(ah, round(w / aspect))


def marquee_text(caption):
    """'Emerald  ·  Kaizo  ·  Attempt 3' -> ('EMERALD · KAIZO', 'ATTEMPT 3'); no game -> ('IRONMON', '')."""
    parts = [p.strip() for p in (caption or "").split("·") if p.strip()]
    if not parts:
        return "IRONMON", ""
    side = parts.pop() if len(parts) > 1 and parts[-1].lower().startswith("attempt") else ""
    return " · ".join(parts).upper(), side.upper()


def fit_font(cv, text, font, room):
    """The font, shrunk until `text` fits in `room` pixels (down to 12 pt)."""
    try:
        from tkinter import font as tkfont
        fam, size, *rest = font
        while size > 12:
            if tkfont.Font(root=cv, family=fam, size=size, weight="bold").measure(text) * 1.04 <= room:
                break
            size -= 2
        return (fam, size, *rest)
    except Exception:
        return font


def draw(cv, W, H, skin, aspect, game_aspect, caption=""):
    """Draws the frame on canvas `cv` (W x H). Returns ((x, y, w, h) for the game window in canvas pixels,
    seam rect or None, resolved skin). `aspect` is BizHawk's whole picture (game + tracker panel);
    `game_aspect` is the game screen alone (3:2 GBA, 10:9 GB)."""
    s = merged(skin)
    cv.delete("all")
    cv.configure(bg=s["bg"])
    style = s["style"]
    pad = {"none": (0, 0, 0, 0), "flat": (24, 24, 24, 24), "bevel": (48, 66, 48, 40), "arcade": (44, 96, 44, 34),
           "dex": (18, 50, 18, 18)}[style]
    aw, ah = max(50, W - pad[0] - pad[2]), max(50, H - pad[1] - pad[3])
    gw, gh = fit(aw, ah, aspect)
    gx = pad[0] + (aw - gw) // 2
    gy = pad[1] + (ah - gh) // 2
    seam = None
    if aspect and game_aspect and aspect > game_aspect * 1.08:
        seam = (gx + round(gh * game_aspect) - 3, gy, 6, gh)

    if style == "dex":
        _draw_dex(cv, W, H, s, gx, gy, gw, gh, caption)
    elif style == "arcade":
        acc = s["accent"]
        # cabinet-dark surround with faint scanlines
        for y in range(0, H, 4):
            cv.create_line(0, y, W, y, fill=shade(s["bg"], 0.035))
        # marquee: a lit band across the top with bold display type
        mx0, mx1 = gx - 24, gx + gw + 24
        round_rect(cv, mx0, 14, mx1, 74, 14, fill=s["panel"], outline="")
        for i, f in enumerate((-0.55, -0.35, 0.0)):  # neon glow: wide dim lines, then the bright tube
            round_rect(cv, mx0 + i, 14 + i, mx1 - i, 74 - i, 14, fill="", outline=shade(acc, f), width=3 - i)
        # the marquee names what's being played ('EMERALD · KAIZO'), with the attempt on the right
        title, side = marquee_text(caption)
        cv.create_rectangle(mx0 + 18, 40, mx0 + 26, 48, fill=acc, outline="")
        left = cv.create_text(mx0 + 36, 44, text="IRONMON" if caption else "", anchor="w", fill=s["mute"], font=PIXEL_FONT)
        right = cv.create_text(mx1 - 18, 44, text=side, anchor="e", fill=acc, font=PIXEL_FONT)
        lb, rb = cv.bbox(left) or (0, 0, mx0 + 26, 0), cv.bbox(right) or (mx1 - 18, 0, 0, 0)
        room = 2 * min((mx0 + mx1) / 2 - lb[2], rb[0] - (mx0 + mx1) / 2) - 24
        font = fit_font(cv, title, ("Segoe UI Black", 26, "italic"), room)
        cv.create_text((mx0 + mx1) / 2 + 2, 46, text=title, fill=shade(acc, -0.6), font=font)
        cv.create_text((mx0 + mx1) / 2, 44, text=title, fill=s["ink"], font=font)
        # bezel around the screen with a neon edge
        round_rect(cv, gx - 22, gy - 22, gx + gw + 22, gy + gh + 22, 18, fill=s["panel"], outline="")
        round_rect(cv, gx - 10, gy - 10, gx + gw + 10, gy + gh + 10, 10, fill=s["well"], outline="")
        for i, f in enumerate((-0.6, -0.4, 0.0)):
            round_rect(cv, gx - 22 + i, gy - 22 + i, gx + gw + 22 - i, gy + gh + 22 - i, 18, fill="", outline=shade(acc, f), width=3 - i)
    elif style == "flat":
        round_rect(cv, gx - 10, gy - 10, gx + gw + 10, gy + gh + 10, 12, fill=s["well"], outline="")
    elif style == "bevel":
        # chunky panel: soft drop shadow, highlight edge, body
        px0, py0, px1, py1 = gx - 30, gy - 48, gx + gw + 30, gy + gh + 26
        round_rect(cv, px0 + 3, py0 + 6, px1 + 3, py1 + 6, 26, fill=shade(s["bg"], -0.45), outline="")
        round_rect(cv, px0, py0, px1, py1, 26, fill=shade(s["panel"], 0.10), outline="")
        round_rect(cv, px0 + 2, py0 + 3, px1, py1, 24, fill=s["panel"], outline="")
        # bevelled screen well: dark top-left lip, light bottom-right lip
        round_rect(cv, gx - 14, gy - 14, gx + gw + 14, gy + gh + 14, 14, fill=shade(s["panel"], 0.14), outline="")
        round_rect(cv, gx - 14, gy - 14, gx + gw + 12, gy + gh + 12, 14, fill=shade(s["panel"], -0.35), outline="")
        round_rect(cv, gx - 12, gy - 12, gx + gw + 12, gy + gh + 12, 12, fill=s["well"], outline="")
        # header strip: status light + pixel labels
        cy = py0 + 22
        cv.create_rectangle(px0 + 26, cy - 4, px0 + 34, cy + 4, fill=s["accent"], outline="")  # square "pixel" light
        cv.create_text(px0 + 44, cy, text="IRONMON", anchor="w", fill=s["ink"], font=("Consolas", 12, "bold"))
        if caption:
            cv.create_text(px1 - 26, cy, text=caption.upper(), anchor="e", fill=s["mute"], font=PIXEL_FONT)
        # pixel dither dots along the bottom edge, a nod to old LCD grids
        for i in range(6):
            x = px1 - 34 - i * 9
            cv.create_rectangle(x, py1 - 14, x + 4, py1 - 10, fill=shade(s["panel"], -0.3), outline="")
    return (gx, gy, gw, gh), seam, s


def _draw_dex(cv, W, H, s, gx, gy, gw, gh, caption):
    """Dex look for the Game tab: the dark screen (the window draws the thin shell-coloured border round it),
    a title row in the launcher's pixel font with three status lights, and a slim frame round the game."""
    from . import pixfont
    shell = s.get("shell") or s["accent"]
    cv.configure(bg=s["bg"])
    # title row: three lights, what's being played, the attempt on the right
    for i, col in enumerate(("#ff4b3a", "#ffd23a", "#3ee07a")):
        x = 20 + i * 15
        cv.create_oval(x, 17, x + 9, 26, fill=col, outline="#000000", width=1)
    title, side = marquee_text(caption)
    room = W - 90 - (pixfont.size(side, 2)[0] + 40 if side else 20)
    scale = 3 if pixfont.size(title, 3)[0] <= room else 2
    th = pixfont.size(title, scale)[1]
    cv.create_image(76, 22 - th // 2, image=pixfont.image(title, s["ink"], scale, shadow="#000000"), anchor="nw")
    if side:
        cv.create_image(W - 20, 15, image=pixfont.image(side, s["accent"], 2, shadow="#000000"), anchor="ne")
    # slim frame: hard shadow, shell-coloured line, then the well
    cv.create_rectangle(gx - 6 + 5, gy - 6 + 5, gx + gw + 6 + 5, gy + gh + 6 + 5, fill="#000000", outline="")
    cv.create_rectangle(gx - 6, gy - 6, gx + gw + 6, gy + gh + 6, fill=s["well"], outline=shell, width=4)


# ---------------------------------------------------------------- one palette for everything (REVIEW #13)
# The Game tab look is the only place colours are chosen. The launcher page's CSS variables and the Ironmon
# Tracker's theme are both derived from it here; ui/index.html's :root values are just the first paint (Dex).
STATUS_COLOURS = {"good": "#7ed36f", "bad": "#ef5b55", "warn": "#e0b84a"}
STATUS_TEXT = {"--red": "#ff4b3a", "--gold": "#ffd23a", "--hpg": "#3ee07a", "--hpy": "#ffd23a", "--hpr": "#ff4b3a"}  # ui/index.html :root


def luminance(hex_color):
    """WCAG relative luminance of a #rrggbb colour (0 black .. 1 white)."""
    h = hex_color.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    """WCAG contrast ratio of two #rrggbb colours (1 .. 21)."""
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def mix(a, b, t):
    """a blended toward b by t (0..1)."""
    a, b = a.lstrip("#"), b.lstrip("#")
    return "#%02x%02x%02x" % tuple(round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t) for i in (0, 2, 4))


TEXT_CONTRAST = 4.6   # WCAG AA asks 4.5:1 for body text; a little over so rounding never lands under it


def readable(fg, backs, need=TEXT_CONTRAST):
    """fg, moved toward white (dark backgrounds) or black (light ones) just far enough to read on every one of backs."""
    toward = "#ffffff" if max(luminance(b) for b in backs) < 0.2 else "#000000"
    for i in range(21):
        c = mix(fg, toward, i / 20)
        if min(contrast(c, b) for b in backs) >= need:
            return c
    return toward


def _until(colour, ok, step):
    """colour lightened (step > 0) or darkened (step < 0) a little at a time until ok(colour)."""
    for _ in range(40):
        if ok(colour):
            break
        colour = shade(colour, step)
    return colour


def page_css(skin):
    """CSS variables for the launcher page from a Game tab look.

    Every text colour is checked against the surfaces it sits on (WCAG AA, 4.5:1) and nudged just enough to pass, so
    any palette, or a custom colour, stays readable. A light palette (dark ink on light panels, like Pocket grey)
    gets a light page and light inputs; the top bar stays dark."""
    light = luminance(skin["ink"]) < luminance(skin["panel"])
    # Text has to read on the page, the panels and the inputs alike, so they all sit on one side: light (a light
    # palette) or dark. Every built-in palette already does but Pocket grey's page; a hand-picked colour may not.
    if light:
        panel = _until(skin["panel"], lambda c: luminance(c) >= 0.4, 0.05)
        bg, well = shade(panel, 0.35), shade(panel, 0.55)
    else:
        panel = _until(skin["panel"], lambda c: luminance(c) <= 0.1, -0.05)
        bg = skin["bg"] if luminance(skin["bg"]) <= 0.1 else shade(panel, -0.35)
        well = skin["well"] if luminance(skin["well"]) <= 0.1 else shade(panel, -0.5)
    soft, line = shade(panel, 0.06), shade(panel, 0.12)
    bar = shade(skin["bg"], -0.35)
    if luminance(bar) > 0.05:
        bar = shade(bar, -0.5)
    warn = mix(panel, STATUS_COLOURS["warn"], 0.12)   # a warning box (--warnbg over a panel)
    surfaces = [bg, panel, soft, well, warn]
    hot = skin.get("hot") or "#e8372c"
    em = readable(skin["accent"], [panel, bg, soft, warn])
    return {
        "--bg": bg, "--panel": panel, "--ink": readable(skin["ink"], surfaces), "--mute": readable(skin["mute"], surfaces),
        "--line": line, "--soft": soft,
        "--em": em, "--em2": readable(shade(skin["accent"], 0.2), [soft, panel, bg]), "--bar": bar,
        "--onem": "#111111" if contrast("#111111", em) >= contrast("#ffffff", em) else "#ffffff",
        "--barink": readable(skin.get("shellink") or "#ffffff", [bar]), "--barmute": readable(skin["mute"], [bar]),
        "--well": well, "--shell": skin.get("shell") or shade(skin["bg"], -0.35),
        "--shellink": skin.get("shellink") or skin["ink"],
        "--hot": hot, "--hotink": readable(hot, [panel, bg]), "--blue": readable(skin.get("blue") or "#4d86f0", [panel, bg]),
        # status colours (Died, Won, HP-bar green/yellow/red, gold for a new best) are text too: readable on the panels
        **{k: readable(v, [panel, bg]) for k, v in STATUS_TEXT.items()},
    }


def tracker_theme(skin):
    """The Ironmon Tracker's Settings.ini [Theme] colours (RRGGBB, no #) from a Game tab look."""
    def h(c):
        return c.lstrip("#").upper()
    border = h(shade(skin["panel"], 0.12))
    return {
        "Default_text": h(skin["ink"]), "Lower_box_text": h(skin["ink"]), "Header_text": h(skin["accent"]),
        "Positive_text": h(STATUS_COLOURS["good"]), "Negative_text": h(STATUS_COLOURS["bad"]),
        "Intermediate_text": h(STATUS_COLOURS["warn"]),
        "Upper_box_border": border, "Lower_box_border": border,
        "Upper_box_background": h(skin["panel"]), "Lower_box_background": h(skin["panel"]),
        "Main_background": h(skin["well"]),
    }
