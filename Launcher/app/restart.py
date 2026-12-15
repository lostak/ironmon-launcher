"""Restart now (2026-12-15): after Update now (or going back to the previous version), one click hands off to the
version on disk instead of asking the player to close the launcher and start it again by hand (#29's report).

How the hand-off goes:
  1. The page asks for it (POST /api/update/restart). The server refuses while a game is open or a job (a launch, an
     update) is running: a restart is for between runs.
  2. The running copy closes its window as on a normal close (BizHawk's windows are given back, the watchdog's
     record is cleared), runs its exit backup, stops its server so the port is free, and only then starts the new
     copy with RESTARTED in its arguments.
  3. The new copy waits for the port to be free (in case the old one is slow to let go), then starts as any start
     does, so bootguard counts it as a start of the version on trial. Its own page loading confirms the update; the
     old page still open in separate-window mode is never taken as that (see server /api/ping: only a page of the
     build being served confirms it), so a new version whose page doesn't load still goes back by itself.

Standard library only: it runs in the last moments of the old copy and the first of the new one.
"""
import os
import socket
import subprocess
import sys
import time

RESTARTED = "--restarted"   # added to the new copy's arguments: wait for the port, and (separate window) reuse the page
NO_WINDOW, DETACHED, NEW_GROUP, BREAKAWAY = 0x08000000, 0x00000008, 0x00000200, 0x01000000

_want = {"at": None}


def why_not(game_open, job_running):
    """None when a restart can go ahead now, else what to do first (shown on the page)."""
    if game_open:
        return "Close the game first: restarting is for between runs. Your run and its saves are safe either way."
    if job_running:
        return "Something is still running (a game starting or an update). Try again when it's done."
    return None


def request():
    _want["at"] = time.time()


def requested():
    return _want["at"] is not None


def cancel():
    _want["at"] = None


def child_args(script, argv, exe=None):
    """The new copy's command line: the same arguments (minus an earlier RESTARTED), plus RESTARTED."""
    exe = exe or sys.executable
    if exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
        exe = exe[:-10] + "pythonw.exe"   # never a console window for the launcher
    return [exe, os.path.abspath(script), *(a for a in argv if a != RESTARTED), RESTARTED]


def hand_off(script, argv, httpd=None, popen=subprocess.Popen):
    """Frees the port, then starts the new copy. True when it started; False when Windows wouldn't start it (the
    caller says so: the player can still start the launcher as usual)."""
    if httpd is not None:   # free the port first, or the new copy would think it's already running and just exit
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception:
            pass
    args = child_args(script, argv)
    flags = (NO_WINDOW | DETACHED | NEW_GROUP) if os.name == "nt" else 0
    for extra in ((BREAKAWAY, 0) if os.name == "nt" else (0,)):   # out of our job object if it allows it
        try:
            popen(args, creationflags=flags | extra, close_fds=True, cwd=os.path.dirname(os.path.dirname(
                os.path.abspath(script))))
            return True
        except OSError:
            continue
    return False


def port_free(port, host="127.0.0.1"):
    with socket.socket() as s:
        return s.connect_ex((host, port)) != 0


def wait_port_free(port, timeout=20.0, step=0.2):
    """The new copy, started by hand_off: waits until the old copy has let go of the port. True when it's free."""
    end = time.time() + timeout
    while True:
        if port_free(port):
            return True
        if time.time() >= end:
            return False
        time.sleep(step)


def is_restart(argv=None):
    return RESTARTED in (sys.argv if argv is None else argv)
