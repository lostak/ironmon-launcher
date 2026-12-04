"""Passive watcher: runs the probe checks every few seconds without touching any window, and logs each new
failure (with a screenshot) to qa\\shots\\watch.log. Safe to run while the owner uses the PC.

    python qa\\watch.py [minutes=60] [interval=5]
"""
import os
import sys
import time

import probe

LOG = os.path.join(probe.SHOTS, "watch.log")


def main(argv):
    minutes = float(argv[0]) if argv else 60
    every = float(argv[1]) if len(argv) > 1 else 5
    end = time.time() + minutes * 60
    seen = set()
    host_seen = None
    os.makedirs(probe.SHOTS, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as log:
        def note(msg, shot=False):
            stamp = time.strftime("%H:%M:%S")
            path = ""
            if shot:
                path = probe.screenshot(os.path.join(probe.SHOTS, "w-" + time.strftime("%H%M%S") + ".png"))
            line = f"{stamp} {msg}" + (f"  [{os.path.basename(path)}]" if path else "")
            print(line, flush=True)
            log.write(line + "\n")
            log.flush()
        note(f"watch start ({minutes:g} min, every {every:g}s)")
        while time.time() < end:
            try:
                found, z = probe.ironmon_windows()
                host = found["host"]
                if host_seen is not None and bool(host) != host_seen:
                    note("host appeared" if host else "host GONE (closed or crashed); game " +
                         ("still visible" if found["game"] and probe.user32.IsWindowVisible(found["game"]) else "hidden"),
                         shot=not host)
                host_seen = bool(host)
                fails = set()
                if host:
                    for ok, name, detail in probe.checks(found, z):
                        if ok is False:
                            fails.add(f"{name}: {detail}")
                for f in fails - seen:
                    note("FAIL " + f, shot=True)
                for f in seen - fails:
                    note("cleared " + f)
                seen = fails
            except Exception as e:          # a window vanished mid-query
                note(f"probe error {e!r}")
            time.sleep(every)
        note("watch end")


if __name__ == "__main__":
    main(sys.argv[1:])
