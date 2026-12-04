"""The launcher's own pixel font (an original 5x7 face) for the Tk window, from assets/pixfont.json.
The page draws the same glyphs as SVG, so the window chrome and the page match exactly."""
import json
import os

_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "pixfont.json")
_glyphs = None
_cache = {}


def glyphs():
    global _glyphs
    if _glyphs is None:
        try:
            with open(_FILE, encoding="utf-8") as f:
                _glyphs = json.load(f)["glyphs"]
        except (OSError, ValueError, KeyError):
            _glyphs = {}
    return _glyphs


def size(text, scale=2):
    n = len(text)
    return (max(1, n * 6 - 1) * scale, 7 * scale)


def image(text, fg, scale=2, shadow=None):
    """A transparent tk.PhotoImage of `text` (upper-cased) in colour `fg`; `shadow` adds a 1-dot drop shadow.
    Images are cached, so call freely."""
    import tkinter as tk
    text = str(text).upper()
    key = (text, fg, scale, shadow)
    if key in _cache:
        return _cache[key]
    G = glyphs()
    w, h = size(text, scale)
    pad = scale if shadow else 0
    img = tk.PhotoImage(width=w + pad, height=h + pad)
    for colour, off in ((shadow, scale), (fg, 0)) if shadow else ((fg, 0),):
        x = 0
        for ch in text:
            g = G.get(ch) or G.get("?") or ""
            for i, c in enumerate(g):
                if c == "#":
                    px, py = x + (i % 5) * scale + off, (i // 5) * scale + off
                    img.put(colour, to=(px, py, px + scale, py + scale))
            x += 6 * scale
    _cache[key] = img
    return img
