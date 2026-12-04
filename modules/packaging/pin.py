"""Pins the third-party tools the app needs: downloads each official release once, records its SHA-256 and
size in deps.json, and checks it two ways:
  1. against the hash the publisher states (GitHub release "digest", Adoptium API checksum) when there is one;
  2. against the copy already installed on this PC (the files must be byte-identical), when there is one.

Usage: python pin.py            (re-downloads only what isn't cached; writes deps.json)
Run it when moving to a new tool version. build.py copies deps.json into the distributable, and the
first-run setup refuses any download whose hash doesn't match it.
"""
import hashlib, io, json, os, sys, urllib.parse, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
LIVE = os.path.dirname(os.path.dirname(HERE))   # the install this module sits in (read only)
UA = {"User-Agent": "ironmon-packaging"}

COMPONENTS = [
    {
        "id": "bizhawk", "name": "BizHawk", "version": "2.10",
        "homepage": "https://github.com/TASEmulators/BizHawk", "license": "MIT (frontend); cores under their own licenses",
        "release_api": "https://api.github.com/repos/TASEmulators/BizHawk/releases/tags/2.10",
        "asset": "BizHawk-2.10-win-x64.zip",
        "dest": "BizHawk", "strip_top": False, "marker": "EmuHawk.exe",
        "crosscheck": ["EmuHawk.exe", "dll/lua54.dll"],
        "why": "The emulator. 2.10, not 2.11: the Ironmon Tracker doesn't support 2.11 yet.",
    },
    {
        "id": "tracker", "name": "Ironmon Tracker", "version": "9.4.0",
        "homepage": "https://github.com/besteon/Ironmon-Tracker", "license": "MIT",
        "release_api": "https://api.github.com/repos/besteon/Ironmon-Tracker/releases/tags/v9.4.0",
        "asset": "Ironmon-Tracker.zip",
        "dest": "Ironmon-Tracker", "strip_top": "auto", "marker": "Ironmon-Tracker.lua",
        "crosscheck": ["Ironmon-Tracker.lua"],
        "why": "The Gen 3 tracker that runs inside BizHawk.",
    },
    {
        "id": "randomizer", "name": "Universal Pokemon Randomizer ZX", "version": "4.6.1",
        "homepage": "https://github.com/Ajarmar/universal-pokemon-randomizer-zx", "license": "GPL-3.0",
        "release_api": "https://api.github.com/repos/Ajarmar/universal-pokemon-randomizer-zx/releases/tags/v4.6.1",
        "asset": "PokeRandoZX-v4_6_1.zip",
        "dest": "Randomizer", "strip_top": "auto", "marker": "PokeRandoZX.jar",
        "crosscheck": ["PokeRandoZX.jar"],
        "why": "Makes the randomized seeds. The official Ironmon settings target ZX 4.6.x.",
    },
    {
        "id": "java", "name": "Eclipse Temurin JRE", "version": "21.0.13.1+2",
        "homepage": "https://adoptium.net/", "license": "GPL-2.0 with Classpath Exception",
        "adoptium_api": "https://api.adoptium.net/v3/assets/release_name/eclipse/jdk-21.0.13.1%2B2?architecture=x64&image_type=jre&os=windows&jvm_impl=hotspot",
        "asset": "OpenJDK21U-jre_x64_windows_hotspot_21.0.13.1_2.zip",
        "dest": "Java", "strip_top": "auto", "marker": "bin/java.exe",
        "crosscheck_dir": r"C:\Program Files\Eclipse Adoptium\jre-21.0.13.10002-hotspot",
        "crosscheck": ["bin/java.exe", "lib/modules"],
        "optional": True,
        "why": "Runs the randomizer. Skipped when Java 17 or newer is already installed.",
    },
    # The next two are for the full (zero-dependency) build only; first-run setup never downloads them.
    {
        "id": "python", "name": "Python", "version": "3.14.6",
        "homepage": "https://www.python.org/", "license": "PSF License (Python-2.0)",
        "pymanager_index": "https://www.python.org/ftp/python/index-windows.json",
        "asset": "python-3.14.6-amd64.zip", "url": "https://www.python.org/ftp/python/3.14.6/python-3.14.6-amd64.zip",
        "dest": "Python", "strip_top": False, "marker": "pythonw.exe",
        "crosscheck_dir": r"C:\Python314", "crosscheck": ["python314.dll", "DLLs/_tkinter.pyd"],  # tk86t.dll: same 8.6.15, re-signed, not byte-identical
        "bundle_only": True,
        "why": "Runs the launcher. The full Windows package from python.org (the one the Python install manager uses), "
               "which unlike the embeddable zip includes tkinter and Tcl/Tk. 3.14.6 = the version the launcher is tested on (Tk 8.6; later 3.14.x ship Tk 9).",
    },
    {
        "id": "jdk", "name": "Eclipse Temurin JDK", "version": "21.0.13.1+2",
        "homepage": "https://adoptium.net/", "license": "GPL-2.0 with Classpath Exception",
        "adoptium_api": "https://api.adoptium.net/v3/assets/release_name/eclipse/jdk-21.0.13.1%2B2?architecture=x64&image_type=jdk&os=windows&jvm_impl=hotspot",
        "asset": "OpenJDK21U-jdk_x64_windows_hotspot_21.0.13.1_2.zip",
        "dest": "", "strip_top": "auto", "marker": "bin/jlink.exe",
        "crosscheck": [], "build_tool": True,
        "why": "Build tool only, never shipped: its jlink makes the small Java runtime (Java\\) that the full build ships.",
    },
]


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.load(r)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve(c):
    """(download url, size, publisher sha256 or None) from the publisher's API."""
    if "release_api" in c:
        rel = get_json(c["release_api"])
        a = next(a for a in rel["assets"] if a["name"] == c["asset"])
        digest = a.get("digest") or ""
        return a["browser_download_url"], a["size"], digest.split(":", 1)[1] if digest.startswith("sha256:") else None
    if "pymanager_index" in c:
        url = c["pymanager_index"]
        while url:                                     # the index is paged through "next"
            idx = get_json(url)
            for v in idx.get("versions", []):
                if v.get("url") == c["url"]:
                    with urllib.request.urlopen(urllib.request.Request(c["url"], headers=UA, method="HEAD"), timeout=60) as r:
                        size = int(r.headers["Content-Length"])
                    return c["url"], size, v["hash"]["sha256"]
            nxt = idx.get("next")
            url = urllib.parse.urljoin(url, nxt) if nxt else None
        raise RuntimeError(f"{c['asset']} not in the python.org package index")
    data = get_json(c["adoptium_api"])
    for b in data["binaries"]:
        p = b.get("package") or {}
        if p.get("name") == c["asset"]:
            return p["link"], p["size"], p["checksum"]
    raise RuntimeError(f"{c['asset']} not in the Adoptium API answer")


def download(url, dest):
    tmp = dest + ".part"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r, open(tmp, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    os.replace(tmp, dest)


def top_folder(names):
    tops = {n.split("/", 1)[0] for n in names if n.strip("/")}
    return tops.pop() if len(tops) == 1 and all("/" in n or n.endswith("/") for n in names if n.strip("/")) else None


def crosscheck(c, zpath):
    if not c["crosscheck"]:
        return []
    base = c.get("crosscheck_dir") or os.path.join(LIVE, c["dest"])
    results = []
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        top = top_folder(names) if c["strip_top"] else None
        for rel in c["crosscheck"]:
            member = f"{top}/{rel}" if top else rel
            live = os.path.join(base, *rel.split("/"))
            if member not in names:
                results.append({"file": rel, "result": "not in archive"})
                continue
            if not os.path.exists(live):
                results.append({"file": rel, "result": "no installed copy to compare"})
                continue
            zh = hashlib.sha256(z.read(member)).hexdigest()
            results.append({"file": rel, "result": "identical" if zh == sha256_file(live) else "DIFFERENT"})
    return results


def main():
    os.makedirs(CACHE, exist_ok=True)
    out = []
    ok = True
    for c in COMPONENTS:
        url, size, published = resolve(c)
        path = os.path.join(CACHE, c["asset"])
        if not os.path.exists(path) or os.path.getsize(path) != size:
            print(f"Downloading {c['asset']} ({size / 1e6:.1f} MB) ...")
            download(url, path)
        got = sha256_file(path)
        if os.path.getsize(path) != size:
            sys.exit(f"{c['asset']}: size {os.path.getsize(path)} != {size}")
        if published and published.lower() != got:
            sys.exit(f"{c['asset']}: SHA-256 {got} doesn't match the published {published}")
        cc = crosscheck(c, path)
        if any(r["result"] == "DIFFERENT" for r in cc):
            ok = False
        with zipfile.ZipFile(path) as z:
            bad = z.testzip()
            if bad:
                sys.exit(f"{c['asset']}: corrupt member {bad}")
            top = top_folder(z.namelist())
        entry = {k: c[k] for k in ("id", "name", "version", "homepage", "license", "dest", "marker", "why")}
        entry.update({"url": url, "file": c["asset"], "size": size, "sha256": got,
                      "hash_source": "publisher" if published else "pinned at build (publisher states none)",
                      "strip_top": top if c["strip_top"] else None, "optional": c.get("optional", False),
                      "crosscheck": cc})
        for flag in ("bundle_only", "build_tool"):
            if c.get(flag):
                entry[flag] = True
        out.append(entry)
        print(f"{c['name']} {c['version']}: {got}  [{entry['hash_source']}]  " +
              ", ".join(f"{r['file']}: {r['result']}" for r in cc))
    with open(os.path.join(HERE, "deps.json"), "w", encoding="utf-8") as f:
        json.dump({"schema": 1, "components": out}, f, indent=1)
    print("wrote deps.json")
    if not ok:
        sys.exit("A download differs from the installed copy; check before shipping.")


if __name__ == "__main__":
    main()
