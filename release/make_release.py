r"""Publishes a versioned GitHub release of the packaged app, for the launcher's auto-update.

  python release\make_release.py [--dry-run] [--allow-dirty] [--notes TEXT]

1. Builds the full and the slim copy with modules/packaging/build.py. That build already refuses ROMs, saves,
   savestates, logs, the attempt log and every other personal file, checks ROM headers, and scrubs local paths.
2. Writes the version into each copy's BUILD_INFO.json, so the installed app knows what it is running.
3. Zips each copy and checks every zip entry again (no ROM header, no save, nothing from Launcher/data).
4. Writes release.json (version, commit, assets with size and SHA-256) and publishes a GitHub release tagged
   v<version> with the two zips and release.json attached, using `gh` (already signed in on this PC).

Version scheme: YYYY.M.D.N (N counts releases that day, from 1), tag "v" + version. Versions compare as tuples of ints.
Outputs go to %LOCALAPPDATA%\ironmon-release (build.py only builds outside the install). Run the half-hourly sync (or commit) first so the tag matches the build;
the build reads the live folder, so uncommitted changes would ship without being in the tagged commit.
"""
import argparse, datetime as dt, hashlib, json, os, re, shutil, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "ironmon-release")  # build.py refuses folders inside the install
REPO = "lostak/ironmon-launcher"
SCHEMA = 1

sys.path.insert(0, os.path.join(ROOT, "modules", "packaging"))
import build  # noqa: E402  (modules/packaging/build.py)


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace", check=True).stdout.strip()


def gh(*args, check=True):
    return subprocess.run(["gh", *args], cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace", check=check)


def next_version(today=None):
    today = today or dt.date.today()
    base = f"{today.year}.{today.month}.{today.day}"
    tags = set(git("tag", "--list", f"v{base}.*").split())
    r = gh("release", "list", "--repo", REPO, "--limit", "100", "--json", "tagName", check=False)
    if r.returncode == 0 and r.stdout.strip():
        tags |= {t["tagName"] for t in json.loads(r.stdout)}
    n = 1
    while f"v{base}.{n}" in tags:
        n += 1
    return f"{base}.{n}"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def zip_tree(src, zpath, top="Ironmon"):
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for dirpath, _, files in os.walk(src):
            for f in sorted(files):
                p = os.path.join(dirpath, f)
                rel = os.path.relpath(p, src).replace("\\", "/")
                if rel != build.MARKER:
                    z.write(p, f"{top}/{rel}")
        z.writestr(f"{top}/ROM/", "")


# Releases are public: the owner's first name in notes and comments becomes "the owner", like the repo's commit filter
# (.git/scrub-home.sh). MANIFEST.sha256 is rewritten afterwards so it still matches every file.
FIRST = bytes.fromhex("427261646c6579")  # the owner's first name, spelled in hex so the commit filter leaves this code alone
NAME_REPL = [(b"Copyright (c) 2026 " + FIRST + b" (Ironmon app)", b"Copyright (c) 2026 lostak (Ironmon app)"),
             (FIRST, b"the owner")]
NAME_TERMS = (FIRST.lower(), bytes.fromhex("6c6f7374616b40676d61696c"))  # and the owner's mail address
# bundled third-party runtimes are shipped as published: never scrubbed, never name-checked
THIRD_PARTY_TOP = ("Python/", "Java/", "BizHawk/", "Ironmon-Tracker/", "Randomizer/")


def scrub_names(folder):
    changed = 0
    for dirpath, _, files in os.walk(folder):
        for f in files:
            p = os.path.join(dirpath, f)
            if os.path.splitext(f)[1].lower() not in build.TEXT_EXT and f != "LICENSE":
                continue
            if os.path.relpath(p, folder).replace("\\", "/").startswith(THIRD_PARTY_TOP):
                continue
            data = build.read_bytes(p)
            new = data
            for a, b in NAME_REPL:
                new = re.sub(re.escape(a), b, new, flags=re.I)
            if new != data:
                with open(p, "wb") as fh:
                    fh.write(new)
                changed += 1
    lines = []
    for dirpath, _, files in os.walk(folder):
        for f in files:
            p = os.path.join(dirpath, f)
            rel = os.path.relpath(p, folder).replace("\\", "/")
            if rel in (build.MARKER, "MANIFEST.sha256", "BUILD_INFO.json"):
                continue
            lines.append(f"{sha256(p)} *{rel}\n")
    with open(os.path.join(folder, "MANIFEST.sha256"), "w", encoding="utf-8", newline="\n") as fh:
        fh.writelines(sorted(lines, key=lambda ln: ln.split("*", 1)[1]))
    return changed


def check_zip(zpath):
    """Second line of defence after build.scan: problems in the finished zip, [] when clean."""
    problems = []
    save_re = re.compile(r"\.(gba|gb|gbc|nds|sav|srm|sa1|state|saveram)(\.|$)", re.I)
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            name = info.filename
            rel = name.split("/", 1)[1] if "/" in name else name
            if info.is_dir():
                continue
            if rel.startswith("Launcher/data/") or (rel.startswith("ROM/") and rel != "ROM/README.txt"):
                problems.append(f"{rel}: personal folder")
            if save_re.search(rel):
                problems.append(f"{rel}: ROM or save file")
            with z.open(info) as f:
                head = f.read(0x110)
            kind = build.rom_header(head)
            if kind:
                problems.append(f"{rel}: looks like a {kind} ROM")
            if (os.path.splitext(rel)[1].lower() in build.TEXT_EXT or rel.endswith("LICENSE")) and not rel.startswith(THIRD_PARTY_TOP):
                with z.open(info) as f:
                    low = f.read().lower()
                for t in NAME_TERMS:
                    if t in low:
                        problems.append(f"{rel}: contains the owner's {t.decode()}")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="build and check everything, but don't tag or publish")
    ap.add_argument("--allow-dirty", action="store_true", help="release even with uncommitted changes in the folder")
    ap.add_argument("--notes", default="", help="text to put at the top of the release notes")
    ap.add_argument("--version", help="override the version (YYYY.M.D.N)")
    a = ap.parse_args(argv)

    dirty = git("status", "--porcelain")
    if dirty and not a.allow_dirty:
        sys.exit("Uncommitted changes in the folder (the build would ship code that isn't in the tag). "
                 "Run the sync first, or pass --allow-dirty.\n" + dirty[:2000])
    commit = git("rev-parse", "HEAD")
    if not a.dry_run and git("rev-list", "--count", "origin/main..HEAD") != "0":
        sys.exit("HEAD isn't pushed to origin/main yet; push first so the tag points at a commit GitHub has.")
    version = a.version or next_version()
    tag = f"v{version}"
    built = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    print(f"Release {tag} from {commit[:7]}{' (dirty)' if dirty else ''}")

    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    assets = {}
    for channel, full in (("full", True), ("slim", False)):
        folder = os.path.join(OUT, channel, "Ironmon")
        print(f"\n== {channel} build")
        r = build.build(folder, full=full, quiet=True)
        scrub_names(folder)
        info_path = os.path.join(folder, "BUILD_INFO.json")
        info = r["info"]
        info.update({"version": version, "tag": tag, "commit": commit, "channel": channel, "repo": REPO})
        build.write_json(info_path, info)
        zname = f"Ironmon-{version}-{channel}.zip"
        zpath = os.path.join(OUT, zname)
        zip_tree(folder, zpath)
        problems = check_zip(zpath)
        if problems:
            sys.exit(f"{zname} isn't clean, nothing published:\n  " + "\n  ".join(problems[:40]))
        assets[channel] = {"name": zname, "size": os.path.getsize(zpath), "sha256": sha256(zpath),
                           "files": info["files"], "unpacked_bytes": info["bytes"]}
        print(f"{zname}: {assets[channel]['size'] / 1e6:.1f} MB, {info['files']} files, zip check clean")

    prev = gh("release", "list", "--repo", REPO, "--limit", "1", "--json", "tagName", check=False)
    prev_tag = json.loads(prev.stdout)[0]["tagName"] if prev.returncode == 0 and prev.stdout.strip() not in ("", "[]") else None
    rng = f"{prev_tag}..{commit}" if prev_tag and git("tag", "--list", prev_tag) else commit
    log = git("log", "--format=- %s", rng, "--max-count=40")
    manifest = {"schema": SCHEMA, "version": version, "tag": tag, "commit": commit, "dirty": bool(dirty), "built": built, "repo": REPO,
                "previous": prev_tag, "components": info["components"], "assets": assets}
    mpath = os.path.join(OUT, "release.json")
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1)
    notes = (a.notes + "\n\n" if a.notes else "") + (
        "Changes:\n" + log + "\n\n" if log else "") + (
        f"`Ironmon-{version}-full.zip`: everything included (Python, Java, BizHawk, Tracker, randomizer), "
        f"nothing to install.\n`Ironmon-{version}-slim.zip`: the app only; the launcher's updater uses this one.\n"
        "No ROMs, saves or personal data are included. Bring your own ROMs.")
    with open(os.path.join(OUT, "NOTES.md"), "w", encoding="utf-8") as f:
        f.write(notes)

    if a.dry_run:
        print(f"\nDry run: {OUT} has the zips, release.json and NOTES.md. Nothing tagged or published.")
        return 0
    files = [os.path.join(OUT, x["name"]) for x in assets.values()] + [mpath]
    r = gh("release", "create", tag, *files, "--repo", REPO, "--target", commit, "--title", f"Ironmon {version}",
           "--notes-file", os.path.join(OUT, "NOTES.md"), check=False)
    if r.returncode != 0:
        sys.exit("gh release create failed:\n" + r.stderr)
    subprocess.run(["git", "fetch", "-q", "--tags", "origin"], cwd=ROOT)
    print(f"\nPublished {r.stdout.strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
