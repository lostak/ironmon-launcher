r"""Check that every link the Mods tab shows still opens: info pages, homepages, download pages,
release files and screenshots.

  python tools\check_links.py            human-readable; exit code 1 if any link is broken
  python tools\check_links.py --json     machine-readable output

Read-only and light: one small request per unique link (a HEAD, or a 1 KB ranged GET when the site
refuses HEAD). Release files are never downloaded in full. Nothing in the catalog is changed.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from ironmods import catalog  # noqa: E402

UA = "ironmods-link-check/1.0"
FIELDS = ("info_url", "homepage", "download", "screenshot_url")


def links(entries):
    """[(url, [(mod_id, field), ...])] for every http(s) link in the catalog, de-duplicated."""
    seen = {}
    for e in entries:
        for f in FIELDS:
            u = e.get(f)
            if isinstance(u, str) and u.startswith(("http://", "https://")):
                seen.setdefault(u, []).append((e["id"], f))
        for a in (e.get("download_assets") or {}).get("assets") or []:
            u = a.get("url")
            if isinstance(u, str) and u.startswith("https://"):
                seen.setdefault(u, []).append((e["id"], "download_assets:" + a.get("name", "")))
    return sorted(seen.items())


def probe(url, timeout=20):
    """(ok, status_or_error). A 403/429 from a site that blocks bots counts as ok-but-unverified."""
    for method, headers in (("HEAD", {}), ("GET", {"Range": "bytes=0-1023"})):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": UA, **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return True, r.status
        except urllib.error.HTTPError as e:
            e.close()
            if e.code in (404, 410):
                return False, e.code
            if method == "GET":
                return e.code in (401, 403, 429), e.code
        except Exception as e:  # noqa: BLE001 - network errors are reported, not raised
            if method == "GET":
                return False, type(e).__name__ + ": " + str(e)[:80]
    return False, "unreachable"


def run(entries=None, workers=8):
    items = links(entries if entries is not None else catalog.entries())
    with ThreadPoolExecutor(workers) as ex:
        results = list(ex.map(lambda it: probe(it[0]), items))
    rows = [{"url": u, "used_by": [{"id": i, "field": f} for i, f in used], "ok": ok, "status": st}
            for (u, used), (ok, st) in zip(items, results)]
    return rows


def main(argv):
    rows = run()
    bad = [r for r in rows if not r["ok"]]
    if "--json" in argv:
        print(json.dumps(rows, indent=2))
    else:
        for r in bad:
            who = ", ".join(f"{u['id']} ({u['field']})" for u in r["used_by"])
            print(f"BROKEN {r['status']}: {r['url']}\n   used by {who}")
        print(f"{len(rows) - len(bad)} of {len(rows)} links open.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
