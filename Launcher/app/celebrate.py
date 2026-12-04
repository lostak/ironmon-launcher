"""The win screen: shown over the game when a run is completed (arcade style, follows the chosen palette)."""
import math
import random
import tkinter as tk

from . import skins


def fmt_time(sec):
    if not sec:
        return ""
    sec = int(sec)
    h, m = sec // 3600, sec % 3600 // 60
    return f"{h}h {m:02d}m" if h else f"{m}m"


class Celebration:
    def __init__(self, root, rect, skin, rec, on_close=None):
        """rect = (x, y, w, h) in screen pixels to cover; rec = the attempt record (view form)."""
        self.on_close = on_close
        x, y, W, H = rect
        self.top = t = tk.Toplevel(root)
        t.title("Ironmon win")
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        t.geometry(f"{W}x{H}+{x}+{y}")
        self.W, self.H = W, H
        self.s = s = skins.merged(skin)
        self.cv = cv = tk.Canvas(t, width=W, height=H, bg=s["well"], highlightthickness=0)
        cv.pack(fill="both", expand=True)
        acc, ink = s["accent"], s["ink"]
        cx = W / 2
        # glowing frame
        for i, f in enumerate((-0.6, -0.4, 0.0)):
            skins.round_rect(cv, 18 + i * 2, 18 + i * 2, W - 18 - i * 2, H - 18 - i * 2, 22, fill="", outline=skins.shade(acc, f), width=4 - i)
        self.title = cv.create_text(cx, H * 0.30, text="RUN COMPLETE", fill=ink, font=("Segoe UI Black", max(28, W // 16), "italic"))
        cv.create_text(cx + 3, H * 0.30 + 3, text="RUN COMPLETE", fill=skins.shade(acc, -0.55), font=("Segoe UI Black", max(28, W // 16), "italic"))
        cv.tag_raise(self.title)
        name = f"{rec.get('gameName', '')} {rec.get('rulesetName', '')}".strip()
        n = rec.get("n")
        cv.create_text(cx, H * 0.43, text=(f"{name}  ·  attempt {n}" if n else name).upper(), fill=acc, font=("Consolas", max(12, W // 55), "bold"))
        lead = rec.get("lead") or rec.get("starter") or ""
        bits = [b for b in (f"{lead} Lv {rec.get('level')}" if lead and rec.get("level") else lead,
                            f"{rec.get('badges')} badges" if rec.get("badges") is not None else "",
                            fmt_time(rec.get("playtime"))) if b]
        cv.create_text(cx, H * 0.53, text="   ·   ".join(bits), fill=ink, font=("Segoe UI Semibold", max(12, W // 60)))
        cv.create_text(cx, H * 0.64, text="Congratulations! That's an Ironmon win.", fill=s["mute"], font=("Segoe UI", max(11, W // 70)))
        btn = cv.create_text(cx, H * 0.78, text="[ CONTINUE ]", fill=acc, font=("Consolas", max(12, W // 55), "bold"))
        cv.tag_bind(btn, "<Button-1>", lambda e: self.close())
        t.bind("<Key>", lambda e: self.close())
        t.bind("<Button-3>", lambda e: self.close())
        self.parts = []
        colours = [acc, ink, skins.shade(acc, 0.4), s["mute"], skins.shade(acc, -0.2)]
        for _ in range(90):
            px, py = random.uniform(0, W), random.uniform(-H, 0)
            size = random.uniform(4, 9)
            item = cv.create_rectangle(px, py, px + size, py + size * 0.6, fill=random.choice(colours), outline="")
            self.parts.append([item, random.uniform(-1.2, 1.2), random.uniform(2, 5), random.uniform(0, 6.28)])
        self.frame = 0
        t.after(30, self.animate)
        t.focus_force()

    def animate(self):
        try:
            self.frame += 1
            for p in self.parts:
                item, vx, vy, ph = p
                self.cv.move(item, vx + math.sin(self.frame / 9 + ph) * 0.8, vy)
                x0, y0, x1, y1 = self.cv.coords(item)
                if y0 > self.H:
                    self.cv.move(item, 0, -self.H - 20)
            pulse = (math.sin(self.frame / 8) + 1) / 2
            self.cv.itemconfigure(self.title, fill=skins.shade(self.s["ink"], -0.25 * pulse))
            self.top.after(30, self.animate)
        except tk.TclError:
            pass

    def close(self):
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        if self.on_close:
            self.on_close()
