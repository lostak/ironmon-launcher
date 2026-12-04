"""python qa\\hostshot.py NAME : capture the Ironmon window with PrintWindow (works while it's covered; never
activates or moves anything). Docked children (Edge page) are included; the BizHawk overlay is a separate
top-level window, so it is captured too and pasted at its position."""
import ctypes
import ctypes.wintypes as wt
import os
import struct
import sys
import zlib

import probe
from probe import user32, gdi32


def grab(h):
    l, t, r, b = probe.rect(h)
    w, hh = r - l, b - t
    hdc = user32.GetDC(None)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, hh)
    gdi32.SelectObject(mdc, bmp)
    user32.PrintWindow(h, mdc, 2)   # PW_RENDERFULLCONTENT

    class BIH(ctypes.Structure):
        _fields_ = [("biSize", wt.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long), ("biPlanes", wt.WORD),
                    ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                    ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wt.DWORD),
                    ("biClrImportant", wt.DWORD)]
    bi = BIH(ctypes.sizeof(BIH), w, -hh, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * hh * 4)
    gdi32.GetDIBits(mdc, bmp, 0, hh, buf, ctypes.byref(bi), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(None, hdc)
    return (l, t, w, hh), bytearray(buf.raw)


def main(name):
    found, z = probe.ironmon_windows()
    host = found["host"]
    if not host:
        print("no host")
        return 1
    (hl, ht, W, H), canvas = grab(host)
    for k in ("game", "seam", "console"):
        h = found[k]
        if h and user32.IsWindowVisible(h) and not user32.IsIconic(host):
            (l, t, w, hh), px = grab(h)
            for y in range(hh):
                ty = t - ht + y
                if not 0 <= ty < H:
                    continue
                x0, x1 = max(0, l - hl), min(W, l - hl + w)
                if x0 >= x1:
                    continue
                sx = x0 - (l - hl)
                canvas[(ty * W + x0) * 4:(ty * W + x1) * 4] = px[(y * w + sx) * 4:(y * w + sx + x1 - x0) * 4]
    rows = []
    for r in range(H):
        line = canvas[r * W * 4:(r + 1) * W * 4]
        rgb = bytearray(W * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = line[2::4], line[1::4], line[0::4]
        rows.append(b"\x00" + bytes(rgb))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(b"".join(rows), 6)) + chunk(b"IEND", b"")
    path = os.path.join(probe.SHOTS, name + ".png")
    with open(path, "wb") as f:
        f.write(png)
    print(path)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "host"))
