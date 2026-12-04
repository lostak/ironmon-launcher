"""Draws the launcher's original logo, the "Iron Dex", to assets/: logo.png, logo-24/48/512.png and icon.ico.

An original handheld-dex device (not any official design): a red rounded body with a hinge line, a big blue lens
in a white ring, three status lights, and a dark screen with one cut corner that shows "MON" in the launcher's pixel font.
Small icon sizes are drawn on their own (bigger lens, no lights) so they stay readable at 16 px.
Dev tool only: needs Pillow (`pip install pillow`); the app itself just ships the PNG/ICO files.
"""
import os

from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
RED, RED_HI, RED_LO, INK = (214, 40, 30), (240, 78, 62), (120, 16, 10), (22, 10, 8)
BLUE, BLUE_HI, BLUE_LO = (77, 134, 240), (196, 228, 255), (26, 60, 150)
SCREEN, SCREEN_EDGE, VOLT = (14, 18, 24), (46, 60, 74), (255, 204, 26)
LEDS = ((255, 75, 58), (255, 210, 58), (62, 224, 122))

# "MON" in the launcher's own 5x7 pixel font (assets/pixfont.json)
_G = {"M": "#...###.###.#.##.#.##...##...##...#", "O": ".###.#...##...##...##...##...#.###.",
      "N": "#...##...###..##.#.##..###...##...#"}
WORD = "MON"


def word_dots(word=WORD):
    """(col, row) of every lit dot of `word`, 6 columns per letter."""
    return [(i * 6 + k % 5, k // 5) for i, ch in enumerate(word) for k, c in enumerate(_G[ch]) if c == "#"]


def draw(n, small=False):
    """The logo at n x n (drawn 4x and scaled down for smooth edges)."""
    S = n * 4
    k = S / 512
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def r(*v):
        return [round(x * k) for x in v]

    # body: outline, shadow lip, face, top highlight
    d.rounded_rectangle(r(20, 20, 492, 492), radius=round(96 * k), fill=INK)
    d.rounded_rectangle(r(34, 34, 478, 478), radius=round(84 * k), fill=RED_LO)
    d.rounded_rectangle(r(34, 34, 478, 462), radius=round(84 * k), fill=RED)
    d.rounded_rectangle(r(96, 46, 416, 64), radius=round(9 * k), fill=RED_HI)
    if small:
        lens = (58, 52, 222, 216)
        screen = (64, 250, 452, 452)
    else:
        lens = (70, 82, 230, 242)
        screen = (84, 276, 428, 440)
        for i, col in enumerate(LEDS):  # three lights
            x = 266 + i * 58
            d.ellipse(r(x - 4, 96, x + 40, 140), fill=INK)
            d.ellipse(r(x, 100, x + 36, 136), fill=col)
            d.ellipse(r(x + 8, 106, x + 18, 116), fill=(255, 255, 255))
        d.rounded_rectangle(r(266, 176, 440, 196), radius=round(6 * k), fill=RED_LO)  # a slot under the lights
    # lens: dark ring, white ring, glass, highlight
    x0, y0, x1, y1 = lens
    d.ellipse(r(x0 - 8, y0 - 8, x1 + 8, y1 + 8), fill=INK)
    d.ellipse(r(x0, y0, x1, y1), fill=(255, 255, 255))
    w = (x1 - x0) * 0.13
    d.ellipse(r(x0 + w, y0 + w, x1 - w, y1 - w), fill=BLUE_LO)
    d.ellipse(r(x0 + w + 6, y0 + w + 4, x1 - w - 2, y1 - w - 8), fill=BLUE)
    hl = (x1 - x0) * 0.24
    d.ellipse(r(x0 + w + 12, y0 + w + 10, x0 + w + 12 + hl, y0 + w + 10 + hl), fill=BLUE_HI)
    # screen with the bottom-left corner cut, a dark rim, and the pixel "I"
    sx0, sy0, sx1, sy1 = screen
    cut = (sy1 - sy0) * 0.34
    pts = [(sx0, sy0), (sx1, sy0), (sx1, sy1), (sx0 + cut, sy1), (sx0, sy1 - cut)]
    rim = [(sx0 - 9, sy0 - 9), (sx1 + 9, sy0 - 9), (sx1 + 9, sy1 + 9), (sx0 + cut - 3, sy1 + 9), (sx0 - 9, sy1 - cut + 3)]
    d.polygon([(round(x * k), round(y * k)) for x, y in rim], fill=INK)
    d.polygon([(round(x * k), round(y * k)) for x, y in pts], fill=SCREEN)
    d.line([(round(x * k), round(y * k)) for x, y in pts + pts[:1]], fill=SCREEN_EDGE, width=max(1, round(4 * k)))
    if not small:
        cols = 17
        dot = min((sx1 - sx0 - cut * 0.6 - 30) / cols, (sy1 - sy0) * 0.12)
        gx = (sx0 + sx1) / 2 - cols * dot / 2 + cut * 0.2
        gy = (sy0 + sy1) / 2 - 3.5 * dot
        for col, row in word_dots():
            X, Y = gx + col * dot, gy + row * dot
            d.rectangle(r(X, Y, X + dot * 0.92, Y + dot * 0.92), fill=VOLT)
    im = im.resize((n, n), Image.LANCZOS)
    if small:  # tiny icons: the word drawn on whole pixels so it stays sharp
        px = im.load()
        scale = max(1, n // 32)
        w_ = 17 * scale
        ox = round((sx0 + sx1) / 2 * n / 512 - w_ / 2 + 0.5)
        oy = round((sy0 + sy1) / 2 * n / 512 - 3.5 * scale + 0.5)
        if n < 24:  # 16-20 px: there's room for "M" only
            dots, w_ = [(c, r_) for c, r_ in word_dots("M")], 5 * scale
            ox = round((sx0 + sx1) / 2 * n / 512 - w_ / 2 + 0.5)
        else:
            dots = word_dots()
        for col, row in dots:
            for dx in range(scale):
                for dy in range(scale):
                    x, y = ox + col * scale + dx, oy + row * scale + dy
                    if 0 <= x < n and 0 <= y < n:
                        px[x, y] = VOLT + (255,)
    return im


def main():
    os.makedirs(OUT, exist_ok=True)
    draw(512).save(os.path.join(OUT, "logo-512.png"))
    draw(128).save(os.path.join(OUT, "logo.png"))
    draw(48).save(os.path.join(OUT, "logo-48.png"))
    draw(36).save(os.path.join(OUT, "logo-36.png"))
    draw(24, small=True).save(os.path.join(OUT, "logo-24.png"))
    sizes = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
    imgs = {s: draw(s, small=s <= 32) for s in sizes}
    imgs[256].save(os.path.join(OUT, "icon.ico"), sizes=[(s, s) for s in sizes],
                   append_images=[imgs[s] for s in sizes if s != 256])


if __name__ == "__main__":
    main()
