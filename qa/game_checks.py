"""Checks that need a running game: keyboard reaching BizHawk (before and after clicking it), the speed buttons, and
the rules panel handing focus back to the game. Uses only speed keys (- and =) and the panel, never game buttons.
    python qa\\game_checks.py NAME
Refuses unless the PC has been idle QA_IDLE seconds (default 60); stops if someone touches the PC."""
import os
import sys
import time

import probe
import scenarios as S
from probe import user32

S.VK.update({"minus": 0xBD, "equals": 0xBB})


def fg_name():
    h = user32.GetForegroundWindow()
    return f"{probe.exe_of(h)[1]} '{probe.text(h)[:40]}' visible={bool(user32.IsWindowVisible(h))}"


def main(name):
    need = float(os.environ.get("QA_IDLE", "60"))
    if S.idle_seconds() < need:
        print(f"PC in use (idle {S.idle_seconds():.0f}s): not driving")
        return 3
    run = S.Run(name)
    found, _ = probe.ironmon_windows()
    host, game = found["host"], found["game"]
    if not (host and game):
        print("needs the Ironmon window with a game running")
        return 2
    gr = probe.rect(game)
    hr = probe.rect(host)
    try:
        panels = [h for h in probe.all_top(True) if probe.exe_of(h)[1].lower() == "pythonw.exe"
                  and user32.GetWindowLongW(h, -20) & 0x88 and probe.text(h) != "Ironmon divider"]
        for h in panels:  # a rules panel left open: click its X
            r = probe.rect(h)
            S.click(r[2] - 40, r[1] + 34)
            S.wait(1)
            print("closed a leftover rules panel at", r)
        print("start: foreground", fg_name())
        S.keys("equals")
        S.wait(1.5)
        run.check("keys-before-click", "pressed = (speed up) without clicking the game; foreground was " + fg_name())
        S.keys("minus")
        S.wait(1)
        S.click((gr[0] + gr[2]) / 2, (gr[1] + gr[3]) / 2)
        S.wait(1)
        print("after clicking the game: foreground", fg_name(), "| game is fg:", user32.GetForegroundWindow() == game)
        S.keys("equals")
        S.wait(1.5)
        run.check("keys-after-click", "clicked the game, pressed = (speed should go to 2x)")
        S.keys("minus")
        S.wait(1.5)
        run.check("keys-minus", "pressed - (back to 1x)")
        # Speed buttons in the footer: 1/2X ... MAX sit at the bottom-left of the Ironmon window (from r6-game.png).
        y = hr[3] - 38
        for label, x in (("4x", hr[0] + 319), ("1x", hr[0] + 187)):
            S.click(x, y)
            S.wait(1.5)
            run.check(f"speed-button-{label}", f"clicked the {label} speed button")
        S.click((gr[0] + gr[2]) / 2, (gr[1] + gr[3]) / 2)
        S.wait(1)
        S.keys("grave")
        S.wait(1.5)
        print("panel open: foreground", fg_name())
        run.check("panel-over-game", "` with the game focused")
        S.keys("esc")
        S.wait(1.5)
        fg = user32.GetForegroundWindow()
        print("after Esc: foreground", fg_name(), "| game is fg:", fg == game)
        run.check("panel-esc-focus", "Esc: the keyboard should be back on the game")
        if fg != game:
            run.results[-1]["fails"].append("after Esc the foreground is " + fg_name() + ", not the game")
        S.keys("equals")
        S.wait(1.5)
        run.check("keys-after-panel", "pressed = after closing the panel (2x if the game has the keyboard)")
        S.keys("minus")
        S.wait(1)
    except S.UserActive:
        print("stopped: someone started using the PC")
        return 4
    finally:
        run.save()
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else time.strftime("g%H%M")))
