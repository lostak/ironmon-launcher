"""Mods tab "Download in a terminal": for a GitHub-hosted mod, opens the PowerShell window that the mods module plans
(`get_it`, see modules/mods/INTEGRATION.md "Get it from a terminal"). The window shows the curl.exe command and runs it
only when the owner presses Enter. Files land in the Mods drop folder; before the Mods tab's next scan imports them,
`check_downloads` verifies each against the official release and sets aside any that don't match.

Only the catalog's own release URLs are used (the mods module builds the command); never a URL from a page or request.
"""
import os
import shutil
import subprocess
import time

from . import core


def open_terminal(mod_id):
    """Open the download window for one mod. Returns (status, body) for the server."""
    lib = core.mods_lib()
    if not lib:
        return 404, {"error": "The mods module isn't installed."}
    v = next((m for m in lib.list() if m.get("id") == str(mod_id)), None)
    plan = (v or {}).get("get_it")
    if not plan or not plan.get("terminal"):
        return 400, {"error": "That mod has no GitHub release file to download. Use its page link."}
    os.makedirs(lib.p["mods"], exist_ok=True)
    subprocess.Popen(plan["terminal"], creationflags=subprocess.CREATE_NEW_CONSOLE, cwd=lib.p["mods"])
    return 200, {"ok": True}


def check_downloads(lib, listed):
    """Verify files the terminal downloaded (before scan() imports them). A file that doesn't match the official
    release is moved to Mods\\removed (kept, not deleted) so it never gets used. Returns [{file, error}] like scan()'s errors."""
    notes = []
    for m in listed:
        for a in ((m.get("get_it") or {}).get("assets") or []):
            dest = a.get("dest")
            if not dest or not os.path.isfile(dest):
                continue
            try:
                r = lib.verify_download(m["id"], dest)
            except Exception as e:
                r = {"ok": False, "text": str(e)}
            if r.get("ok") or a.get("source_archive"):
                continue
            away = os.path.join(lib.p["removed"], f"unverified-{time.strftime('%Y%m%d-%H%M%S')}-{os.path.basename(dest)}")
            try:
                os.makedirs(lib.p["removed"], exist_ok=True)
                shutil.move(dest, away)
                notes.append({"file": os.path.basename(dest), "error": "didn't match the official release, so it "
                              f"wasn't added (moved to {away}). {r.get('text', '')}"})
            except OSError as e:
                notes.append({"file": os.path.basename(dest), "error": f"{r.get('text', '')} ({e})"})
    return notes
