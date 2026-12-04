"""Q2 retest: kill the Ironmon host process hard, check what the watchdog leaves, then start the launcher again
and check that it re-adopts BizHawk.   python qa\\killtest.py [round]   (only runs when the PC is idle)
"""
import os
import subprocess
import sys
import time

import probe
import scenarios
from probe import user32

LAUNCHER = r"C:\Users\<you>\Ironmon\Launcher\ironmon_launcher.pyw"
PYW = r"C:\Python314\pythonw.exe"


def state(found, z):
    out = {}
    for k in ("game", "console", "page"):
        h = found[k]
        if h:
            i = probe.info(h, z)
            out[k] = {x: i[x] for x in ("title", "visible", "iconic", "topmost", "caption", "rect", "owner", "z")}
    return out


def main(argv):
    name = argv[0] if argv else "kill"
    need = float(os.environ.get("QA_IDLE", "180"))
    if scenarios.idle_seconds() < need:
        print(f"PC in use (idle {scenarios.idle_seconds():.0f}s): not killing the app")
        return 3
    found, z = probe.ironmon_windows()
    if not found["host"]:
        print("no host")
        return 2
    pid, _ = probe.exe_of(found["host"])
    print("before:", state(found, z))
    subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
    time.sleep(4)
    found, z = probe.ironmon_windows()
    st = state(found, z)
    print("after kill:", st)
    probe.screenshot(os.path.join(probe.SHOTS, f"{name}-afterkill.png"))
    g = st.get("game", {})
    problems = []
    if found["host"]:
        problems.append("a host window is still there")
    if g:
        if not g["caption"]:
            problems.append("BizHawk still has no title bar")
        if g["topmost"]:
            problems.append("BizHawk topmost")
        if not g["visible"]:
            problems.append("BizHawk hidden (user can't reach it)")
        x0, y0, x1, y1 = g["rect"]
        sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        if x0 < -8 or y0 < -8 or x1 > sw + 8 or y1 > sh + 8:
            problems.append(f"BizHawk off screen {g['rect']}")
    p = st.get("page")
    if p and p["visible"]:
        x0, y0, x1, y1 = p["rect"]
        if y1 > user32.GetSystemMetrics(1) + 8 or y0 < -8:
            problems.append(f"Edge page runs off screen {p['rect']}")
    print("after-kill problems:", problems or "none")
    subprocess.Popen([PYW, LAUNCHER], cwd=os.path.dirname(LAUNCHER), creationflags=0x00000008)  # DETACHED_PROCESS
    for _ in range(40):
        time.sleep(1)
        found, z = probe.ironmon_windows()
        if found["host"] and found["game"] and probe.info(found["game"], z)["caption"] is False:
            break
    time.sleep(3)
    found, z = probe.ironmon_windows()
    print("after restart:", state(found, z))
    res = probe.checks(found, z)
    for ok, n, d in res:
        print("  ", "INFO" if ok is None else ("ok  " if ok else "FAIL"), n, d)
    probe.screenshot(os.path.join(probe.SHOTS, f"{name}-restart.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
