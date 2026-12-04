"""Zero-popup sweep: launch every game x ruleset (on throwaway QA runs) and list every window that showed up.
    python qa\\popup_sweep.py [game:ruleset ...]
Each launch gets its own "QA popups" run, which is archived afterwards; Main runs are never touched.
Needs the launcher running and the PC idle (QA_IDLE, default 120 s). Writes qa/shots/popups-<time>.txt too."""
import json
import os
import sys
import time
import urllib.request

import flash_watch as F
import probe
import scenarios as S

B = "http://127.0.0.1:47913"
SHOT = [None]


def api(path, body=None, timeout=20):
    req = urllib.request.Request(B + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="GET" if body is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return json.load(e)


def watch_until(done, before, limit):
    """Poll windows until done() is true (then 6 s more) or limit seconds pass. Returns {hwnd: [first, last, ...]}."""
    seen, start, end = {}, time.time(), None
    while time.time() - start < limit:
        now = time.time()
        for h, rect in F.visible().items():
            if h in before:
                continue
            if h not in seen:
                seen[h] = [now - start, now - start, F.text(h), F.cls(h), F.exe(h), rect]
                if rect[0] > -30000 and rect[0] < 1360 and rect[1] < 715:  # on screen: what does it look like?
                    seen[h][5] = (rect, "cloaked" if probe.cloaked(h) else "shown")
                    if SHOT[0] and seen[h][4].lower() == "emuhawk.exe":
                        probe.screenshot(f"{probe.SHOTS}/{SHOT[0]}-{int(now * 1000) % 100000}.png")
            else:
                seen[h][1] = now - start
        if end is None and done():
            end = now + 6
        if end and now > end:
            break
        time.sleep(0.015)
    return seen


def one(game, ruleset, out):
    SHOT[0] = f"popup-{game}-{ruleset}"
    run = api("/api/runs/new", {"game": game, "ruleset": ruleset, "name": "QA popups"})
    if "id" not in run:
        out(f"{game}-{ruleset}: can't make a QA run: {run}")
        return
    before = set(F.visible())
    r = api("/api/launch", {"game": game, "ruleset": ruleset, "run": run["id"], "newSeed": True})
    state = {}

    def done():
        j = api("/api/job", timeout=5)
        state.update(j)
        return not j.get("running")
    seen = watch_until(done, before, 240)
    res = state.get("error") or (state.get("result") or {}).get("rom", "?")
    out(f"\n== {game}-{ruleset}: launch {r} -> {res}")
    for h, (a, b, t, c, e, rect) in sorted(seen.items(), key=lambda kv: kv[1][0]):
        out(f"   +{a:6.2f}s  {1000 * (b - a) + 15:7.0f} ms  {e:16} {c:30} {t!r}  {rect}")
    for _ in range(3):
        if api("/api/close-bizhawk", {}).get("closed"):
            break
        time.sleep(2)
    time.sleep(3)
    a = api("/api/runs/archive", {"id": run["id"]})
    if a.get("error"):
        out(f"   archive failed: {a}")


def main(argv):
    if S.idle_seconds() < float(os.environ.get("QA_IDLE", "120")):
        print(f"PC in use (idle {S.idle_seconds():.0f}s)")
        return 3
    games = api("/api/games")
    games = games["games"] if isinstance(games, dict) else games
    combos = [a.split(":") for a in argv] or [
        (g["id"], r["id"]) for g in games for r in g["rulesets"] if g["id"] in ("emerald", "leafgreen")]
    path = os.path.join(os.path.dirname(__file__), "shots", time.strftime("popups-%H%M.txt"))
    with open(path, "w", encoding="utf-8") as f:
        def out(s):
            print(s, flush=True)
            f.write(s + "\n")
            f.flush()
        for g, r in combos:
            if S.idle_seconds() < 30:  # this script injects no input, so any input is a person
                out("stopped: someone is using the PC")
                return 4
            one(g, r, out)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
