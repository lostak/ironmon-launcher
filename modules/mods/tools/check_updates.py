r"""Report catalog mods whose GitHub project has a newer release than the catalog records.

  python tools\check_updates.py            (uses `gh` if it's installed and signed in, else the public API)
  python tools\check_updates.py --json     machine-readable output

Read-only: it never downloads release files or edits the catalog. To take an update, follow
"Maintaining the catalog" in INTEGRATION.md (new sha1/sha256, re-run the tests).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from ironmods import catalog  # noqa: E402

REPO_RE = re.compile(r"https://github\.com/([^/]+)/([^/#?]+)")


def repo_of(entry):
    """owner/name of the mod's GitHub project, or None."""
    d = entry.get("download_assets")
    if d and d.get("repo"):
        return d["repo"]
    for key in ("download", "homepage"):
        m = REPO_RE.match(entry.get(key) or "")
        if m:
            return f"{m.group(1)}/{m.group(2)}"
    return None


def known_tag(entry):
    """The release the catalog describes: download_assets.tag, else the tag in a /releases/tag/ link, else version."""
    d = entry.get("download_assets")
    if d and d.get("tag") and not d["tag"].endswith("(main)"):
        return d["tag"]
    m = re.search(r"/releases/tag/([^/#?]+)", entry.get("download") or "")
    if m:
        return m.group(1)
    return entry.get("version")


def _norm(tag):
    return re.sub(r"^[^0-9]*", "", str(tag or "")).strip().lower()


def pinned_commit(entry):
    """For a repo with no releases, the commit the catalog's raw download URL is pinned to (or None)."""
    for a in (entry.get("download_assets") or {}).get("assets", []):
        m = re.match(r"https://raw\.githubusercontent\.com/[^/]+/[^/]+/([0-9a-f]{40})/", a.get("url", ""))
        if m:
            return m.group(1)
    return None


def compare(entry, latest_tag):
    """'current', 'newer' (GitHub has a release or commit the catalog doesn't know), 'pinned' or 'unknown'."""
    if "/releases/tag/" in (entry.get("download") or ""):
        return "pinned"  # deliberately an older release (e.g. Faster Emerald 1.2.1)
    commit = pinned_commit(entry)
    if commit and latest_tag and re.fullmatch(r"[0-9a-f]{40}", latest_tag):
        return "current" if latest_tag == commit else "newer"
    mine = known_tag(entry)
    if not latest_tag or not mine:
        return "unknown"
    return "current" if _norm(mine) == _norm(latest_tag) else "newer"


def latest_commit(repo):
    if shutil.which("gh"):
        p = subprocess.run(["gh", "api", f"repos/{repo}/commits?per_page=1", "--jq", ".[0].sha"],
                           capture_output=True, text=True, encoding="utf-8")
        return p.stdout.strip() or None if p.returncode == 0 else None
    return None


def latest_release(repo):
    if shutil.which("gh"):
        p = subprocess.run(["gh", "api", f"repos/{repo}/releases/latest", "--jq", ".tag_name"],
                           capture_output=True, text=True, encoding="utf-8")
        if p.returncode == 0:
            return p.stdout.strip() or None
        if "Not Found" in p.stderr:
            return None
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                 headers={"User-Agent": "ironmods-check-updates", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r).get("tag_name")
    except Exception:
        return None


def check(entries=None, fetch=latest_release):
    out = []
    for e in entries if entries is not None else catalog.entries():
        if e.get("original"):
            continue
        repo = repo_of(e)
        if not repo:
            continue
        latest = fetch(repo)
        if latest is None and pinned_commit(e) and fetch is latest_release:
            latest = latest_commit(repo)
        out.append({"id": e["id"], "name": e["name"], "repo": repo, "catalog": known_tag(e), "latest": latest,
                    "status": compare(e, latest)})
    return out


def main(argv):
    rows = check()
    if "--json" in argv:
        print(json.dumps(rows, indent=1))
        return 0
    for r in rows:
        if r["status"] in ("newer", "unknown"):
            print(f"{r['status']:8} {r['id']:32} catalog {r['catalog']!s:14} github {r['latest']!s:14} {r['repo']}")
    print(f"{sum(r['status'] == 'current' for r in rows)} of {len(rows)} GitHub mods are current.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
