"""Ironmon Launcher.

  ironmon_launcher.pyw                     open the launcher window
  ironmon_launcher.pyw play <game> <rule>  open BizHawk on that game + ruleset (current seed, or a new one)
  ironmon_launcher.pyw roll <game>-<rule>  make a new seed (used by the Gen 1/2 tracker's J+K+Enter)
"""
import os
import socket
import subprocess
import sys
import threading
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import bootguard  # noqa: E402  (standard library only: works even when an update broke the rest)


def message_box(text, title="Ironmon Launcher"):
    # IRONMON_NO_DIALOG=1 (tests, unattended runs): print instead. A Windows message box waits for a click, and on
    # the desktop's test runs nobody is there to click it (Dec 18: the rollback test hung until its 60 s limit).
    if os.environ.get("IRONMON_NO_DIALOG") == "1":
        print(text)
        return
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x40)
    except Exception:
        print(text)


def start_again(note):
    """An update didn't start and bootguard put the old version back: say so, then start the old version."""
    message_box(note + "\n\nThe launcher will now open again.")
    httpd = (getattr(sys.modules.get("app.server"), "HTTPD", None) or [None])[0]
    if httpd is not None:   # free the port, or the old version would think it's already running
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception:
            pass
    try:
        # a fresh process of its own: no handles of ours (a caller waiting on our output isn't kept waiting on it)
        subprocess.Popen([sys.executable, os.path.abspath(__file__), *sys.argv[1:]],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=0x08000000 if os.name == "nt" else 0)
    except OSError:
        pass
    sys.exit(0)


try:
    from app import core, catalog, attempts, backup, server, restart  # noqa: E402
except Exception:
    _note = bootguard.failed(traceback.format_exc(limit=3), at_import=True)
    if _note:
        start_again(_note)
    raise

LOG = os.path.join(core.DATA, "launcher.log")


def find_edge():
    for p in [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]:
        if os.path.exists(p):
            return p
    return None


def port_in_use():
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", server.PORT)) == 0


def open_window(url, offscreen=False):
    edge = find_edge()
    if edge:
        profile = os.path.join(core.DATA, "window")
        extra = ["--window-position=-4000,-4000"] if offscreen else []
        subprocess.Popen([edge, f"--app={url}", f"--user-data-dir={profile}", "--window-size=1280,860", *extra,
                          "--no-first-run", "--no-default-browser-check", "--disable-sync",
                          # no "We are now syncing your browsing data" card on a fresh profile (new installs)
                          "--disable-features=Translate,msImplicitSignin,msSyncConsentPrompt,msShowSignInIndicator"])
    else:
        import webbrowser
        webbrowser.open(url)


def gui():
    url = f"http://127.0.0.1:{server.PORT}/"
    if restart.is_restart():   # started by "Restart now": the copy before us is letting go of the port
        restart.wait_port_free(server.PORT)
    if port_in_use():  # already running: raise that window instead of opening a second one
        from app import winutil
        # the title is "Ironmon", or "<game · mode · attempt>  —  Ironmon" while a game runs. Right after a start
        # the window may not be there yet: wait for it rather than open a second page (2026-12-08: that page got
        # docked instead of the real one, so the tab bar stopped working and the page showed its own tabs)
        hwnd = None
        for _ in range(60):
            hwnd = next((h for h, t, c, pid, exe in winutil.top_windows(False)
                         if exe.lower().endswith(("pythonw.exe", "python.exe")) and
                         (t == "Ironmon" or t.endswith("—  Ironmon"))), None)
            if hwnd:
                break
            time.sleep(0.5)
        if hwnd:
            winutil.bring_to_front(hwnd)
        else:  # no Ironmon window: the running copy is the separate-window kind, so open a page for it
            try:
                import json, urllib.request
                with urllib.request.urlopen(url + "api/nav?seq=-1", timeout=5) as r:
                    hosted = json.load(r).get("hosted")
            except Exception:
                hosted = False
            if not hosted:
                open_window(url)
        return
    note = bootguard.begin()   # a just-installed update that never got its window open goes back here
    if note:
        start_again(note)
    core.ensure_rom_folders()
    try:
        attempts.ingest()
    except Exception:
        core.note_error("launcher.gui")
    backup.run()
    server.serve()
    if "--separate" not in sys.argv:
        try:
            from app import host
        except Exception:
            host = None
        if host:
            last = [0.0]

            def tick():
                if time.time() - last[0] > 5:
                    last[0] = time.time()
                    threading.Thread(target=_ingest, daemon=True).start()
            host.Host("Ironmon Launcher", lambda: open_window(url + "?embedded=1", offscreen=True), tick).run()
            backup.run()
            hand_off_if_asked()
            return
    if restart.is_restart():   # the page that asked for the restart is still open: it reloads itself
        started = time.time()
        while time.time() - started < 15 and server.last_ping[0] < started:
            time.sleep(0.5)
        if server.last_ping[0] < started:   # it didn't come back (closed meanwhile): open one
            open_window(url)
    else:
        open_window(url)
    # Separate-window mode: stay alive while the window is open (it pings every few seconds)
    n = 0
    while time.time() - server.last_ping[0] < 180 and not restart.requested():
        time.sleep(1)   # a second at a time, so Restart now doesn't wait
        n += 1
        if n % 5 == 0:
            _ingest()
    backup.run()
    hand_off_if_asked()


def hand_off_if_asked():
    """Restart now: this copy has closed its window and run its exit backup; start the version on disk."""
    if not restart.requested():
        return
    if not restart.hand_off(__file__, sys.argv[1:], server.HTTPD[0]):
        message_box("The launcher closed but couldn't open again by itself. Start it again as usual "
                    "(Start Ironmon.bat or the Start menu).")


def _ingest():
    try:
        attempts.ingest()
    except Exception:
        core.note_error("launcher._ingest")


def main(argv):
    if len(argv) >= 2 and argv[0] == "roll":
        game_id, rs_id = catalog.split_profile(argv[1])
        rom, n = core.roll(game_id, rs_id, progress=print)
        print(f"Attempt {n}: {rom}")
        return
    if len(argv) >= 3 and argv[0] == "play":
        try:
            core.launch(argv[1], argv[2])
            if catalog.GAME[argv[1]]["gen"] in (1, 2):
                from app import gen12_link
                gen12_link.wait()  # keep tracking until BizHawk closes
        except core.LaunchError as e:
            if str(e) == "BIZHAWK_RUNNING":
                message_box("BizHawk is already open. Close it first, then try again.")
            else:
                message_box(str(e))
        return
    gui()


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + traceback.format_exc() + "\n")
        if sys.argv[1:2] == ["roll"]:
            traceback.print_exc()
            sys.exit(1)
        note = bootguard.failed(traceback.format_exc(limit=3))   # only when this start was a just-installed update
        if note:
            start_again(note)
        message_box("Something went wrong. Details are in " + LOG)
