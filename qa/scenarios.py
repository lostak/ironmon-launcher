"""Drives the Ironmon window through window-behaviour scenarios and checks the probe invariants after each.

    python qa\\scenarios.py [round-name] [scenario ...]

Scenarios: baseline cover minimize move resize maximize fullscreen tabs click_game popout
Each one restores what it changed. Screenshots go to qa\\shots\\<round>-<scenario>.png and a JSON summary to
qa\\shots\\<round>.json. Only the Ironmon window, its game and a throwaway cover window are touched.
"""
import ctypes
import json
import os
import subprocess
import sys
import time

import probe
from probe import user32

SW_MINIMIZE, SW_RESTORE, SW_MAXIMIZE = 6, 9, 3
KEYUP = 0x2
VK = {"alt": 0x12, "ctrl": 0x11, "f11": 0x7A, "esc": 0x1B, "1": 0x31, "2": 0x32, "3": 0x33, "grave": 0xC0}
VK.update({c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz"})


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def last_input_tick():
    li = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    user32.GetLastInputInfo(ctypes.byref(li))
    return li.dwTime


def idle_seconds():
    return (ctypes.windll.kernel32.GetTickCount() - last_input_tick()) / 1000.0


class UserActive(Exception):
    pass


_my_last = [0]          # tick of the last input this script injected


def guard():
    """Stop if the owner touched the keyboard or mouse since our last injected input: the scenarios steal focus."""
    t = last_input_tick()
    if _my_last[0] and t > _my_last[0] + 300:
        raise UserActive("someone is using the PC")


def wait(s=1.5):
    time.sleep(s)


def keys(*names):
    guard()
    for n in names:  # with scan codes: BizHawk reads the keyboard through DirectInput, which ignores scan code 0
        user32.keybd_event(VK[n], user32.MapVirtualKeyW(VK[n], 0), 0, 0)
    for n in reversed(names):
        user32.keybd_event(VK[n], user32.MapVirtualKeyW(VK[n], 0), KEYUP, 0)
    time.sleep(0.2)
    _my_last[0] = last_input_tick()


def force_foreground(h):
    """Windows refuses SetForegroundWindow from background apps; a tapped Alt lifts the lock."""
    keys("alt")
    user32.ShowWindow(h, SW_RESTORE) if user32.IsIconic(h) else None
    user32.SetForegroundWindow(h)
    wait(0.8)
    return user32.GetForegroundWindow() == h


def click(x, y):
    guard()
    user32.SetCursorPos(int(x), int(y))
    user32.mouse_event(0x2, 0, 0, 0, 0)
    user32.mouse_event(0x4, 0, 0, 0, 0)
    time.sleep(0.2)
    _my_last[0] = last_input_tick()


def set_rect(h, x, y, w, hgt):
    user32.SetWindowPos(h, 0, x, y, w, hgt, 0x4 | 0x10)   # NOZORDER | NOACTIVATE


class Run:
    def __init__(self, name):
        self.name, self.results = name, []

    def check(self, scenario, note=""):
        found, z = probe.ironmon_windows()
        res = probe.checks(found, z)
        shot = probe.screenshot(os.path.join(probe.SHOTS, f"{self.name}-{scenario}.png"))
        fails = [f"{n}: {d}" for ok, n, d in res if ok is False]
        if not found["host"]:
            fails.append("host: the Ironmon window is gone (closed or crashed)")
        fg = [d for ok, n, d in res if n == "foreground"]
        self.results.append({"scenario": scenario, "note": note, "fails": fails, "foreground": fg[0] if fg else "",
                             "shot": os.path.basename(shot)})
        print(f"[{scenario}] {'FAIL' if fails else 'ok'} {note}")
        for f in fails:
            print("    -", f)
        return found, fails

    def save(self):
        with open(os.path.join(probe.SHOTS, f"{self.name}.json"), "w", encoding="utf-8") as f:
            json.dump(self.results, f, indent=1)


def cover_window(rect):
    """A plain window of another process, placed over `rect`. Returns (process, hwnd)."""
    x0, y0, x1, y1 = rect
    code = ("import tkinter as tk; r=tk.Tk(); r.title('QA cover window'); r.configure(bg='#3060c0');"
            f"r.geometry('{x1 - x0 - 200}x{y1 - y0 - 150}+{x0 + 100}+{y0 + 80}'); r.mainloop()")
    p = subprocess.Popen([sys.executable, "-c", code])
    for _ in range(40):
        wait(0.25)
        for h in probe.all_top(True):
            if probe.text(h) == "QA cover window":
                return p, h
    return p, None


def main(argv):
    name = argv[0] if argv else time.strftime("r%H%M")
    wanted = argv[1:] or ["baseline", "cover", "minimize", "move", "resize", "maximize", "fullscreen", "tabs", "click_game", "quickpanel"]
    need = float(os.environ.get("QA_IDLE", "180"))
    if idle_seconds() < need:
        print(f"PC in use (idle {idle_seconds():.0f}s < {need:.0f}s): not driving windows. Set QA_IDLE=0 to force.")
        return 3
    run = Run(name)
    found, z = probe.ironmon_windows()
    host = found["host"]
    if not host:
        print("Ironmon window not found; start the launcher first.")
        return 2
    orig = probe.rect(host)
    was_max = bool(user32.IsZoomed(host))

    def back_to_game():
        force_foreground(host)
        keys("ctrl", "2")
        wait(1)

    try:
        if "baseline" in wanted:
            back_to_game()
            run.check("baseline", "Game tab, Ironmon in front")
        if "cover" in wanted:
            back_to_game()
            p, cov = cover_window(probe.rect(host))
            if cov:
                force_foreground(cov)
                wait(1.5)
                run.check("cover", "another app's window in front of Ironmon")
            else:
                print("[cover] couldn't open the cover window")
            p.terminate()
            wait(0.5)
        if "minimize" in wanted:
            back_to_game()
            user32.ShowWindow(host, SW_MINIMIZE)
            wait(2)
            run.check("minimize", "Ironmon minimized")
            user32.ShowWindow(host, SW_RESTORE)
            force_foreground(host)
            wait(2)
            run.check("restore", "Ironmon restored from minimized")
        if "move" in wanted:
            back_to_game()
            x0, y0, x1, y1 = probe.rect(host)
            set_rect(host, x0 + 60, y0 + 40, x1 - x0, y1 - y0)
            wait(2)
            run.check("move", "Ironmon moved 60,40")
            set_rect(host, *orig[:2], orig[2] - orig[0], orig[3] - orig[1])
            wait(1)
        if "resize" in wanted:
            back_to_game()
            set_rect(host, orig[0], orig[1], 900, 600)
            wait(2)
            run.check("resize-small", "Ironmon resized to 900x600")
            set_rect(host, *orig[:2], orig[2] - orig[0], orig[3] - orig[1])
            wait(2)
        if "maximize" in wanted:
            back_to_game()
            user32.ShowWindow(host, SW_MAXIMIZE)
            wait(2)
            run.check("maximize", "Ironmon maximized")
            user32.ShowWindow(host, SW_RESTORE)
            wait(2)
        if "fullscreen" in wanted:
            back_to_game()
            keys("f11")
            wait(2.5)
            run.check("fullscreen", "F11 pressed with Ironmon in front")
            keys("esc")
            wait(2)
            run.check("fullscreen-exit", "Esc pressed")
        if "tabs" in wanted:
            for k, tab in (("1", "launcher"), ("3", "console"), ("2", "game")):
                force_foreground(host)
                keys("ctrl", k)
                wait(1.5)
                run.check(f"tab-{tab}", f"Ctrl+{k}")
        if "click_game" in wanted:
            back_to_game()
            found, _ = probe.ironmon_windows()
            if found["game"]:
                r = probe.rect(found["game"])
                click((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
                wait(1.5)
                f2, fails = run.check("click_game", "clicked the middle of the game")
                fg = user32.GetForegroundWindow()
                if fg != found["game"]:
                    print(f"    - focus: foreground is '{probe.text(fg)}', not the game (keys won't reach BizHawk)")
                    run.results[-1]["fails"].append(f"focus after clicking the game: foreground '{probe.text(fg)}'")
        if "quickpanel" in wanted:
            back_to_game()
            found, _ = probe.ironmon_windows()
            if found["game"]:
                r = probe.rect(found["game"])
                click((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
                wait(1)
            keys("grave")
            wait(1.5)
            panel = [h for h in probe.all_top(True) if probe.exe_of(h)[1].lower() == "pythonw.exe"
                     and user32.GetWindowLongW(h, -20) & 0x8 and user32.IsWindowVisible(h)]
            fg = user32.GetForegroundWindow()
            print(f"    panel windows (topmost pythonw): {[probe.rect(h) for h in panel]}; foreground '{probe.text(fg)}' "
                  f"panel-has-focus={fg in panel}")
            run.check("quickpanel-open", "` pressed with the game focused")
            for c in "potion":
                keys(c)
            wait(1)
            run.check("quickpanel-search", "typed 'potion'")
            p, cov = cover_window(probe.rect(host))
            if cov:
                force_foreground(cov)
                wait(1.5)
                still = [h for h in panel if user32.IsWindowVisible(h)]
                print(f"    after another app took focus: panel still visible={bool(still)} (topmost over other apps?)")
                run.check("quickpanel-cover", "another app in front while the panel is open")
            p.terminate()
            wait(0.5)
            force_foreground(panel[0] if panel else host)
            keys("esc")
            wait(1.5)
            fg = user32.GetForegroundWindow()
            gone = not any(user32.IsWindow(h) and user32.IsWindowVisible(h) for h in panel)
            found, _ = probe.ironmon_windows()
            print(f"    after Esc: panel closed={gone}; foreground '{probe.text(fg)}' (game={fg == found['game']})")
            run.check("quickpanel-esc", "Esc in the panel")
            if not gone or fg != found["game"]:
                run.results[-1]["fails"].append(f"after Esc: panel closed={gone}, foreground '{probe.text(fg)}'")
            keys("grave")
            wait(1.5)
            keys("grave")
            wait(1.5)
            fg = user32.GetForegroundWindow()
            print(f"    ` twice: foreground '{probe.text(fg)}'")
            run.check("quickpanel-toggle", "` then ` again")
    except UserActive:
        print("stopped: someone started using the PC")
        run.save()
        return 4
    finally:
        if was_max:
            user32.ShowWindow(host, SW_MAXIMIZE)
        run.save()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
