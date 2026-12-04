"""Mods tab "Get it (command)": for a catalog mod whose download is a GitHub release, open a PowerShell window
with the download command shown, which runs only when the owner presses Enter. Files land in the Mods folder (the drop
zone), and the Mods tab's next scan imports them and checks them by sha1 like any dropped file.

Only GitHub release URLs from the mods catalog are used, never a URL from a page or a request. ROMs are never fetched:
catalog files are patches (.ips/.ups/.bps) and tracker extensions.
"""
import os
import re
import subprocess

from . import core

_REL = re.compile(r"^https://github\.com/([\w.-]+)/([\w.-]+)/releases/(latest|tag/([\w.%+-]+))/?$")
_NAME = re.compile(r"^[\w .+()%-]+\.(ips|ups|bps|zip|lua)$", re.I)


def asset_urls(entry):
    """[(url, file name, sha1)] for a catalog entry whose download is a GitHub release with named files, else []."""
    m = _REL.match((entry or {}).get("download") or "")
    if not m:
        return []
    owner, repo, _, tag = m.groups()
    out = []
    for f in entry.get("files") or []:
        name = f.get("name") or ""
        if not _NAME.match(name):
            continue
        base = f"https://github.com/{owner}/{repo}/releases/"
        url = base + (f"download/{tag}/" if tag else "latest/download/") + name.replace(" ", "%20")
        out.append((url, name, (f.get("sha1") or "").lower()))
    return out


def _ps(s):
    return "'" + s.replace("'", "''") + "'"


def script(entry, mods_dir):
    """The PowerShell script text: show the commands, wait for Enter, download, check sha1."""
    files = asset_urls(entry)
    cmds = [f"Invoke-WebRequest {_ps(u)} -OutFile {_ps(os.path.join(mods_dir, n))}" for u, n, _ in files]
    lines = [
        "$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'",
        f"$Host.UI.RawUI.WindowTitle = {_ps('Get ' + entry.get('name', 'mod'))}",
        f"Write-Host {_ps('Download ' + entry.get('name', 'mod') + ' from GitHub into ' + mods_dir)} -ForegroundColor Yellow",
        "Write-Host ''",
    ]
    lines += [f"Write-Host {_ps('  ' + c)} -ForegroundColor Cyan" for c in cmds]
    lines += [
        "Write-Host ''",
        "Read-Host 'Press Enter to run it (or close this window to cancel)' | Out-Null",
        f"New-Item -ItemType Directory -Force {_ps(mods_dir)} | Out-Null",
        "$bad = 0",
    ]
    for (u, n, sha), c in zip(files, cmds):
        out = _ps(os.path.join(mods_dir, n))
        lines.append(f"try {{ {c}; Write-Host {_ps('Downloaded ' + n)} -ForegroundColor Green")
        if sha:
            lines.append(f"  $h = (Get-FileHash {out} -Algorithm SHA1).Hash.ToLower()")
            lines.append(f"  if ($h -ne {_ps(sha)}) {{ $bad++; Write-Host {_ps(n + ': this is a different version than the launcher knows. It will still be checked when the Mods tab imports it.')} -ForegroundColor Yellow }}")
        lines.append(f"}} catch {{ $bad++; Write-Host ({_ps(n + ' failed: ')} + $_.Exception.Message) -ForegroundColor Red;"
                     f" Write-Host {_ps('The release may have a newer file name. Use the Get it page link instead: ' + entry.get('download', ''))} }}")
    lines += [
        "Write-Host ''",
        "if ($bad -eq 0) { Write-Host 'Done. Open (or refresh) the Mods tab to import it.' -ForegroundColor Green }",
        "Read-Host 'Press Enter to close' | Out-Null",
    ]
    return "\r\n".join(lines) + "\r\n"


def open_terminal(mod_id):
    """Open the download window for a catalog mod. Returns (status, body) for the server."""
    lib = core.mods_lib()
    if not lib:
        return 404, {"error": "The mods module isn't installed."}
    from ironmods import catalog as cat
    entry = cat.by_id(lib.catalog_path).get(str(mod_id))
    if not entry or entry.get("bundled") or not asset_urls(entry):
        return 400, {"error": "That mod has no GitHub release file to fetch. Use its page link."}
    mods_dir = lib.p["mods"]
    os.makedirs(os.path.join(core.DATA, "getmod"), exist_ok=True)
    path = os.path.join(core.DATA, "getmod", f"get-{re.sub(r'[^\w-]', '_', entry['id'])}.ps1")
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write(script(entry, mods_dir))
    subprocess.Popen(["powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path],
                     creationflags=subprocess.CREATE_NEW_CONSOLE, cwd=mods_dir)
    return 200, {"ok": True}
