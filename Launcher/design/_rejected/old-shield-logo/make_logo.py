"""Draws the launcher's original logo (an iron shield with a flame) to assets/: logo.png, logo-512.png, icon.ico."""
import os
from PIL import Image, ImageDraw, ImageFilter

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
N = 1024  # draw big, scale down for smooth edges


def shield(cx, top, w, h):
    """Heater shield: flat top, straight sides that curve into a point."""
    pts = []
    for i in range(101):
        t = i / 100
        pts.append((cx + (w / 2) * (1 - t ** 2.2), top + h * t))
    for i in range(100, -1, -1):
        t = i / 100
        pts.append((cx - (w / 2) * (1 - t ** 2.2), top + h * t))
    return pts


def flame(cx, base, h, w, lean=0.10):
    """Teardrop with the point at the top, leaning slightly right like a flickering flame."""
    import math
    raw = []
    for i in range(361):
        t = math.radians(i)
        x = math.sin(t) * math.sin(t / 2) ** 1.4
        y = (1 + math.cos(t)) / 2  # 1 at the tip (top), 0 at the bottom
        raw.append((x, y))
    mx = max(abs(x) for x, _ in raw) or 1
    return [(cx + x / mx * w / 2 + y * y * w * lean, base - y * h) for x, y in raw]


def draw(size=N):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 1024
    # outer rim
    d.polygon(shield(512 * s, 70 * s, 820 * s, 900 * s), fill=(58, 63, 74, 255))
    # inner plate
    d.polygon(shield(512 * s, 120 * s, 700 * s, 790 * s), fill=(28, 31, 38, 255))
    # rivets
    for x, y in ((190, 150), (834, 150), (512, 120)):
        r = 26 * s
        d.ellipse((x * s - r, y * s - r + 20 * s, x * s + r, y * s + r + 20 * s), fill=(140, 146, 158, 255))
    # flame: outer orange, inner gold
    d.polygon(flame(512 * s, 790 * s, 560 * s, 400 * s), fill=(232, 112, 40, 255))
    d.polygon(flame(512 * s, 780 * s, 360 * s, 230 * s), fill=(240, 190, 70, 255))
    d.polygon(flame(512 * s, 770 * s, 180 * s, 110 * s), fill=(255, 238, 190, 255))
    return img


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    big = draw()
    big.resize((512, 512), Image.LANCZOS).save(os.path.join(OUT, "logo-512.png"))
    big.resize((128, 128), Image.LANCZOS).save(os.path.join(OUT, "logo.png"))
    big.resize((24, 24), Image.LANCZOS).save(os.path.join(OUT, "logo-24.png"))
    big.resize((48, 48), Image.LANCZOS).save(os.path.join(OUT, "logo-48.png"))
    big.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT, "icon.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("ok", OUT)
