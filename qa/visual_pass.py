"""Visual pass: every tab of the Ironmon window at a few sizes, top and scrolled to the bottom.
    python qa\\visual_pass.py NAME [WxH ...|full]
Screenshots go to qa/shots/NAME-<size>-<tab>-top.png and -bottom.png. Restores the window's size afterwards.
Refuses unless the PC has been idle QA_IDLE seconds (default 120); stops if someone touches the PC."""
import os
import sys
import time

import probe
import scenarios as S
from probe import user32

S.VK.update({str(n): 0x30 + n for n in range(10)})

# the host binds Ctrl+1..7 to its tabs in header order (the header shrinks with the window, so no fixed click spots)
TABS = ["play", "game", "console", "log", "stats", "mods", "help"]


def main(name, sizes):
    need = float(os.environ.get("QA_IDLE", "120"))
    if S.idle_seconds() < need:
        print(f"PC in use (idle {S.idle_seconds():.0f}s): not driving")
        return 3
    found, _ = probe.ironmon_windows()
    host = found["host"]
    if not host:
        print("no Ironmon window")
        return 2
    orig = probe.rect(host)
    was_max = bool(user32.IsZoomed(host))
    try:
        for size in sizes:
            S.force_foreground(host)
            if size == "full":
                user32.ShowWindow(host, 3)  # maximize
            else:
                w, h = map(int, size.split("x"))
                user32.ShowWindow(host, 9)
                S.wait(0.5)
                user32.MoveWindow(host, 20, 10, w, h, True)
            S.wait(2)
            r = probe.rect(host)
            print(size, "->", r)
            for i, tab in enumerate(TABS, 1):
                S.force_foreground(host)
                S.wait(0.3)
                S.keys("ctrl", str(i))
                S.wait(1.8)
                probe.screenshot(f"{probe.SHOTS}/{name}-{size}-{tab}-top.png")
                if tab != "game":
                    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2 + 40
                    user32.SetCursorPos(cx, cy)
                    for _ in range(25):
                        user32.mouse_event(0x0800, 0, 0, -480, 0)  # wheel down
                        time.sleep(0.03)
                    S._my_last[0] = S.last_input_tick()
                    S.wait(0.8)
                    probe.screenshot(f"{probe.SHOTS}/{name}-{size}-{tab}-bottom.png")
                    for _ in range(25):
                        user32.mouse_event(0x0800, 0, 0, 480, 0)
                        time.sleep(0.03)
                    S._my_last[0] = S.last_input_tick()
    except S.UserActive:
        print("stopped: someone started using the PC")
        return 4
    finally:
        user32.ShowWindow(host, 9)
        S.wait(0.5)
        user32.MoveWindow(host, orig[0], orig[1], orig[2] - orig[0], orig[3] - orig[1], True)
        if was_max:
            user32.ShowWindow(host, 3)
        S.force_foreground(host)
        S.keys("ctrl", "1")  # back on the Play tab
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = sys.argv[1:]
    sys.exit(main(a[0] if a else time.strftime("v%H%M"), a[1:] or ["900x600", "1280x720", "full"]))
