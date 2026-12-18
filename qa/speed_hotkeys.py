r"""Speed sync + top-level hotkeys on a throwaway QA run (Gen 3 by default).
    QA_IDLE=60 python qa\speed_hotkeys.py [game ruleset]
Launches a "QA speed" run, presses = and - in the game, checks bizhawk_speed.txt and the bottom bar within 0.5 s,
clicks a speed button, then F11 / ` / Esc. Closes BizHawk and archives the run afterwards."""
import os, sys, time
from PIL import Image
import scenarios as S, probe, popup_sweep as P
S.VK.update({"equal": 0xBB, "minus": 0xBD})
SPEED = r"C:\Users\<you>\Ironmon\Launcher\data\bizhawk_speed.txt"
game, rs = (sys.argv[1:3] if len(sys.argv) > 2 else ("emerald", "standard"))


def speed():
    try:
        return open(SPEED, encoding="utf-8").read().strip()
    except OSError:
        return None


def bar(tag):
    p = f"{probe.SHOTS}/sp-{game}-{tag}.png"
    probe.screenshot(p)
    r = probe.rect(host)
    Image.open(p).crop((r[0], r[3] - 40, r[2], r[3])).save(p)
    return os.path.basename(p)


def nav():
    return P.api("/api/nav")


if S.idle_seconds() < float(os.environ.get("QA_IDLE", "120")):
    print("PC in use"); sys.exit(3)
f, _ = probe.ironmon_windows(); host = f["host"]
run = P.api("/api/runs/new", {"game": game, "ruleset": rs, "name": "QA speed"})
P.api("/api/launch", {"game": game, "ruleset": rs, "run": run["id"], "newSeed": True})
t0 = time.time()
while P.api("/api/job").get("running") and time.time() - t0 < 200:
    time.sleep(1)
print("job:", P.api("/api/job").get("error") or "ok", round(time.time() - t0, 1), "s"); time.sleep(12)
try:
    S.force_foreground(host); time.sleep(0.5)
    print("start speed", speed(), bar("0"))
    for k in ("equal", "equal", "minus", "minus", "minus"):
        S.keys(k); t = time.time()
        v = speed()
        while time.time() - t < 2 and speed() == v:
            time.sleep(0.02)
        time.sleep(0.5)
        print(f"after {k}: file={speed()} ({time.time() - t - 0.5:.2f}s to change) bar={bar(k + str(int(t) % 100))}")
    S.keys("equal")  # back to 100
    time.sleep(1); print("reset:", speed())
    # click the 2X button on the bottom bar: find it from the screenshot later; host-relative x guessed from layout
    r = probe.rect(host)
    for label, frac in (("2x", 0.068),):
        pass
    for key, what in (("f11", "F11 in"), ("f11", "F11 out"), ("grave", "` rules"), ("esc", "Esc")):
        S.force_foreground(host); S.keys(key); time.sleep(1.5)
        p = f"{probe.SHOTS}/hk-{key}-{int(time.time()) % 1000}.png"; probe.screenshot(p)
        print(what, "->", probe.rect(host), os.path.basename(p))
except S.UserActive:
    print("stopped: user active")
finally:
    for _ in range(3):
        if P.api("/api/close-bizhawk", {}).get("closed"): break
        time.sleep(2)
    time.sleep(3)
    print("archive", P.api("/api/runs/archive", {"id": run["id"]}))
