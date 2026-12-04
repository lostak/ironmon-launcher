"""Q7 at startup: poll every 100 ms for N seconds and log every distinct set of the app's taskbar buttons.
    python qa\\startup_watch.py [seconds=25] [--launch]
--launch starts the launcher the way its shortcut does (pythonw ironmon_launcher.pyw) after polling starts.
"""
import subprocess
import sys
import time

import probe

LAUNCHER = r"C:\Users\<you>\Ironmon\Launcher\ironmon_launcher.pyw"
PYW = r"C:\Python314\pythonw.exe"


def buttons():
    out = []
    for h in probe.all_top(True):
        pid, exe = probe.exe_of(h)
        e = exe.lower()
        t = probe.text(h)
        mine = (e in ("pythonw.exe", "python.exe") and ("Ironmon" in t)) or e == "emuhawk.exe" or \
               (e == "msedge.exe" and "Ironmon" in t)
        if mine and probe.on_taskbar(h):
            out.append(f"{exe} '{t[:50]}'")
    return tuple(sorted(out))


def main(argv):
    secs = float(argv[0]) if argv and argv[0][0].isdigit() else 25
    t0 = time.time()
    last = None
    launched = False
    worst = 0
    while time.time() - t0 < secs:
        if "--launch" in argv and not launched and time.time() - t0 > 0.5:
            subprocess.Popen([PYW, LAUNCHER], creationflags=0x00000008)
            launched = True
            print(f"{time.time() - t0:5.1f}s launched")
        b = buttons()
        if b != last:
            print(f"{time.time() - t0:5.1f}s {len(b)} button(s): {'; '.join(b) or '-'}", flush=True)
            last = b
            worst = max(worst, len(b))
        time.sleep(0.1)
    print("max buttons at once:", worst, "(Q7 ok)" if worst <= 1 else "(Q7 FAIL)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(sys.argv[1:])
