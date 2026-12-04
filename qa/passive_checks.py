"""Read-only checks for Q4 (host inside the work area) and Q5 (state.json matches the running attempt)."""
import ctypes
import ctypes.wintypes as wt
import json
import os

import probe

DATA = r"C:\Users\<you>\Ironmon\Launcher\data"

found, z = probe.ironmon_windows()
probe.report(found, z)
if found["host"]:
    r = wt.RECT()
    ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)   # SPI_GETWORKAREA
    H = probe.rect(found["host"])
    zoomed = bool(probe.user32.IsZoomed(found["host"]))
    # windows 11 frames have ~7 px invisible borders; allow 8
    ok = H[0] >= r.left - 8 and H[1] >= r.top - 8 and H[2] <= r.right + 8 and H[3] <= r.bottom + 8
    print(f"Q4 {'ok  ' if ok else 'FAIL'} host {H} work area {(r.left, r.top, r.right, r.bottom)} zoomed={zoomed}")
    print("title:", ascii(probe.text(found["host"])))
st = json.load(open(os.path.join(DATA, "state.json"), encoding="utf-8"))
at = json.load(open(os.path.join(DATA, "attempts.json"), encoding="utf-8"))["attempts"]
for prof, p in st.get("profiles", {}).items():
    mine = sorted((a for a in at.values() if a["profile"] == prof), key=lambda a: a["n"])
    last = mine[-1] if mine else None
    ok = last and last["n"] == p.get("attempt") and str(last.get("seed")) == str(p.get("seed"))
    print(f"Q5 {'ok  ' if ok else 'FAIL'} {prof}: state attempt {p.get('attempt')} seed {p.get('seed')}; "
          f"log latest #{last and last['n']} {last and last['status']} seed {last and last.get('seed')}")
