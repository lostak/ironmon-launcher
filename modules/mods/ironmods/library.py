"""The user's mod library: what's available, what's on, in what order, and whether it all fits.

State lives in <root>\\Mods\\mods.json. Files the user adds are copied into <root>\\Mods\\patches
(ROM patches) or <root>\\Mods\\extensions\\<id> (tracker extensions). Bundled extensions are read
from modules\\mods\\bundled and never copied into the library.
"""
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import zipfile

from . import catalog as cat
from . import formats
from . import ports
from . import tracker as trk
from ._paths import BUNDLED, MODULE, ROOT, romtools, user_paths

GEN3 = ["ruby", "sapphire", "emerald", "firered", "leafgreen"]
ALL_GAMES = ["red", "blue", "yellow", "gold", "silver", "crystal"] + GEN3
GAME_NAMES = {"red": "Red", "blue": "Blue", "yellow": "Yellow", "gold": "Gold", "silver": "Silver",
              "crystal": "Crystal", "ruby": "Ruby", "sapphire": "Sapphire", "emerald": "Emerald",
              "firered": "FireRed", "leafgreen": "LeafGreen"}
NAME_HINTS = [("leafgreen", "leafgreen"), ("leaf green", "leafgreen"), ("leaf.green", "leafgreen"),
              ("firered", "firered"), ("fire red", "firered"), ("fire.red", "firered"), ("frlg", "firered"),
              ("emerald", "emerald"), ("sapphire", "sapphire"), ("ruby", "ruby"), ("crystal", "crystal"),
              ("yellow", "yellow"), ("gold", "gold"), ("silver", "silver")]
ROM_EXTS = (".gba", ".gb", ".gbc", ".sgb", ".nds", ".3ds")
PATCH_EXTS = tuple(formats.EXTS)
SKIP_IN_PACKAGE = re.compile(r"(^|/)(readme[^/]*|license[^/]*|licence[^/]*|changelog[^/]*|\.git[^/]*|\.vscode|\.github|"
                             r"[^/]*\.zip|[^/]*\.ips|[^/]*\.bps|[^/]*\.ups|how to use[^/]*)(/|$)", re.I)
MAX_ZIP_TOTAL = 256 * 1024 * 1024
MAX_ZIP_FILES = 5000
MAX_PATCH = 64 * 1024 * 1024


# files in the drop zone that aren't (finished) mods
SKIP_SUFFIXES = (".tmp", ".part", ".partial", ".crdownload", ".download", ".opdownload", ".ini", ".db")
SETTLE_SECONDS = 1  # a file changed this recently may still be downloading


def _newest_mtime(folder):
    newest = os.path.getmtime(folder)
    for root, _, names in os.walk(folder):
        for n in names:
            newest = max(newest, os.path.getmtime(os.path.join(root, n)))
    return newest


def _read_tree(folder):
    files, total = {}, 0
    for root, _, names in os.walk(folder):
        for n in names:
            p = os.path.join(root, n)
            total += os.path.getsize(p)
            if total > MAX_ZIP_TOTAL:
                raise ModsError("That folder is too big to be a mod.")
            with open(p, "rb") as fh:
                files[os.path.relpath(p, folder).replace(os.sep, "/")] = fh.read()
    return files


def _version_tuple(v):
    """'v1.2.10' -> (1, 2, 10); anything without digits -> ()."""
    return tuple(int(x) for x in re.findall(r"\d+", str(v or ""))[:4])


class ModsError(Exception):
    """A user-facing problem; the message can be shown as it is."""


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _sha1(data):
    return hashlib.sha1(data).hexdigest()


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:48] or "mod"


def _game_from_name(name):
    low = name.lower()
    for hint, game in NAME_HINTS:
        if hint in low:
            return game
    if re.search(r"(^|[^a-z])fr([^a-z]|$)", low):
        return "firered"
    if re.search(r"(^|[^a-z])lg([^a-z]|$)", low):
        return "leafgreen"
    return None


def ruleset_uses_prereq(game, mode, root=ROOT):
    """Does <game>-<mode> run the 60% prereq randomizer pass? True/False, or None if unknown.

    Read from modules/rulesets/manifest.json (a once-per-ROM randomize step), falling back to the
    published rule: Kaizo, Survival and Super Kaizo for Emerald, Ruby, Sapphire and Gen 2.
    """
    path = os.path.join(root, "modules", "rulesets", "manifest.json")
    try:
        with open(path, encoding="utf-8") as fh:
            rulesets = {r["id"]: r for r in json.load(fh)["rulesets"]}
        r = rulesets.get(f"{game}-{mode}")
        if r is not None:
            return any(s["kind"] == "randomize" and s.get("once_per_rom") for s in r.get("steps", []))
    except (OSError, ValueError, KeyError):
        pass
    if game in ("emerald", "ruby", "sapphire", "gold", "silver", "crystal"):
        return mode in ("kaizo", "survival", "superkaizo")
    if game in ("firered", "leafgreen"):
        return False
    return None


RULESET_NAMES = {"standard": "Standard", "ultimate": "Ultimate", "kaizo": "Kaizo", "survival": "Survival",
                 "superkaizo": "Super Kaizo"}
LEGAL_WORDS = {"yes": "Allowed", "personal": "Your own runs only", "no": "Not a counted attempt",
               "separate": "Separate challenge", "unknown": "Unknown"}


def _about(v, entry, names=None):
    """A ready-made, plain-text summary for an expandable details panel (see INTEGRATION.md 'Mod details')."""
    game_list = [GAME_NAMES.get(g, g) for g in v["games"]]
    vers = {}
    for f in entry.get("files") or []:
        if f.get("game") is not None and f.get("version") is not None:
            vers.setdefault(f["game"], set()).add(f["version"])
    games = []
    for g in v["games"]:
        n = GAME_NAMES.get(g, g)
        if vers.get(g):
            n += " (" + ", ".join(f"v1.{x}" for x in sorted(vers[g])) + ")"
        games.append(n)
    rs = v["rulesets"]
    rulesets = "All rulesets" if rs == "all" else ", ".join(RULESET_NAMES.get(r, r) for r in rs)
    legal = LEGAL_WORDS.get(v["legal"], v["legal"])
    cat_text = v["category_text"]
    if entry.get("original") or entry.get("unlisted"):
        # our own mods, and community ones not on the Tracker's add-on list: nobody reviewed them, so don't claim it
        cat_text = cat_text.replace(" Verified by the Tracker team.", "")
    if entry.get("unlisted"):
        cat_text += " Not on the Ironmon Tracker's official add-on list: it's a community extension found on GitHub."
    why = " ".join(x for x in (cat_text, v["ironmon_note"]) if x)
    lic = v["license"]
    if v["bundled"]:
        license_text = f"{lic or 'Unknown'} (included with the app)"
    elif lic and lic != "NOASSERTION":
        license_text = f"{lic} (not included: get it from the link)"
    else:
        license_text = "No license stated, so it isn't included: get it from the link"
    return {
        "games": ", ".join(games) if games else "Any game the tracker supports",
        "game_list": game_list,
        "rulesets": rulesets,
        "legality": f"{legal} in {rulesets.lower() if rs == 'all' else rulesets}",
        "legality_why": why,
        "conflicts": [(names or {}).get(c, c) for c in v["conflicts_with"]],
        "author": v["author"] or "Unknown",
        "license": license_text,
        "requires": v.get("requires") or "",
    }


def _ps(s):
    return "'" + s.replace("'", "''") + "'"


def _get_it(entry, mods_dir):
    """Direct-download plan for a GitHub-hosted mod that isn't bundled (see INTEGRATION.md 'Get it from a terminal')."""
    d = entry.get("download_assets")
    if not d or entry.get("bundled"):
        return None
    assets, cmds = [], []
    # an extension released as several loose files (not a zip) goes into its own folder, added as one package
    loose = entry.get("kind") == "tracker_extension" and len(d["assets"]) > 1         and not any(a["name"].lower().endswith(".zip") for a in d["assets"])
    for a in d["assets"]:
        dest = os.path.join(mods_dir, entry["id"], a["name"]) if loose else os.path.join(mods_dir, a["name"])
        item = dict(a, dest=dest)
        cmd = (f"curl.exe -L --fail --create-dirs -o {_ps(dest)} {_ps(a['url'])}; "
               f"if ($LASTEXITCODE -ne 0) {{ Write-Host {_ps('Download failed: ' + a['name'])} }}")
        if a.get("sha256"):
            cmd += (f" elseif ((Get-FileHash -Algorithm SHA256 {_ps(dest)}).Hash -eq {_ps(a['sha256'].upper())}) "
                    f"{{ Write-Host {_ps('OK: ' + a['name'] + ' matches the official release.')} }} "
                    f"else {{ Write-Host {_ps('WARNING: ' + a['name'] + ' does not match the official release. Do not use it.')} }}")
        item["command"] = cmd
        assets.append(item)
        cmds.append(cmd)
    command = "; ".join(cmds)
    # a PowerShell window that shows the command and runs it when the user presses Enter
    script = (f"Write-Host {_ps('Download ' + (entry.get('name') or '') + ' from github.com/' + d['repo'] + ' (' + d['tag'] + '):')}; "
              + "; ".join(f"Write-Host {_ps('  ' + c)}" for c in cmds)
              + f"; Read-Host {_ps('Press Enter to download it into the Mods folder, or close this window to cancel')}; "
              + command + f"; Write-Host {_ps('Done. Go back to the launcher.')}")
    encoded = __import__("base64").b64encode(script.encode("utf-16-le")).decode("ascii")
    return {"repo": d["repo"], "tag": d["tag"], "release_page": entry.get("download") or "",
            "assets": assets, "command": command,
            "terminal": ["powershell.exe", "-NoExit", "-NoProfile", "-EncodedCommand", encoded]}


def _info_url(url):
    """A web link as is; a catalog path such as docs/X.md becomes the absolute path of that file."""
    if not url or url.startswith(("https://", "http://")):
        return url
    p = os.path.normpath(os.path.join(MODULE, *url.split("/")))  # may point into a sibling module's docs
    return p if os.path.isfile(p) else ""


class Library:
    def __init__(self, root=ROOT, catalog_path=None):
        self.root = os.path.abspath(root)
        self.p = user_paths(self.root)
        self.catalog_path = catalog_path or cat.CATALOG
        self._effects = {}

    # ------------------------------------------------------------ state
    def _load(self):
        try:
            with open(self.p["state"], encoding="utf-8") as fh:
                st = json.load(fh)
        except FileNotFoundError:
            st = {}
        except ValueError:
            # broken JSON (e.g. cut off by a crash): keep a copy instead of silently overwriting it on the next save
            st = None
        except OSError as e:
            # locked or unreadable right now: don't treat it as broken, and don't let a save overwrite it
            raise ModsError(f"Couldn't read the mods list ({self.p['state']}): {e}. Try again in a moment.")
        if not isinstance(st, dict):
            self._keep_broken_state()
            st = {"_recovered": True}
        st.setdefault("schema", 1)
        if not isinstance(st.get("order"), list):
            st["order"] = []
        st["order"] = [i for i in st["order"] if isinstance(i, str)]
        for k in ("enabled", "user", "installed"):
            if not isinstance(st.get(k), dict):
                st[k] = {}
        st["user"] = {i: u for i, u in st["user"].items() if isinstance(u, dict) and u.get("kind")}
        st["installed"] = {i: v for i, v in st["installed"].items() if isinstance(v, dict)}
        st.setdefault("pending_tracker", False)
        if st.pop("_recovered", False):
            self._save(st)  # the broken file is kept beside it; start clean so it's copied only once
        return st

    def _keep_broken_state(self):
        src = self.p["state"]
        if not os.path.exists(src):
            return
        dst = src + ".broken-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        try:
            if not os.path.exists(dst):
                shutil.copyfile(src, dst)
        except OSError:
            pass

    def _save(self, st):
        os.makedirs(self.p["mods"], exist_ok=True)
        tmp = self.p["state"] + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(st, fh, indent=1)
        os.replace(tmp, self.p["state"])

    def ensure_folders(self):
        for k in ("mods", "patches", "extensions"):
            os.makedirs(self.p[k], exist_ok=True)
        readme = os.path.join(self.p["mods"], "README.txt")
        if not os.path.exists(readme):
            with open(readme, "w", encoding="utf-8") as fh:
                fh.write("Drop mod files here: ROM patches (.ips, .bps, .ups) and Ironmon Tracker extensions\n"
                         "(.lua or the extension's release .zip). The launcher's Mods tab picks them up.\n"
                         "Don't put ROMs here: they go in ..\\ROM\\<Game>\\.\n")

    # ------------------------------------------------------------ listing
    def _catalog(self):
        return cat.by_id(self.catalog_path)

    def _bundled_dir(self, entry):
        d = cat.bundle_dir(entry)
        return os.path.join(d, "files") if d and os.path.isdir(os.path.join(d, "files")) else None

    def list(self, kind=None, game=None):
        """Every mod the UI should show: bundled, catalog links and user files, with state.

        kind: "rom_patch" / "tracker_extension" / "bizhawk_script" / None. game: only mods for that game (and
        ones for any game). ROM patches come in apply order; enabled first.
        """
        st = self._load()
        catalog = self._catalog()
        ini = trk.extension_states(self.p["tracker_ini"]) if os.path.exists(self.p["tracker_ini"]) else {}
        ids = list(catalog)
        ids += [i for i in st["user"] if i not in catalog]
        out = [self._view(i, catalog.get(i), st, ini) for i in ids]
        out += self._unmanaged_extensions(st, out, ini)
        if kind:
            out = [m for m in out if m["kind"] == kind]
        if game:
            out = [m for m in out if not m["games"] or game in m["games"]]
        order = {i: n for n, i in enumerate(st["order"])}

        def key(m):
            if m["kind"] == "rom_patch":
                return (0, not m["enabled"], order.get(m["id"], 10_000), not m["available"], m["name"].lower())
            return (1, not m["enabled"], not m["available"], m["name"].lower())
        out.sort(key=key)
        n = 0
        for m in out:
            if m["kind"] == "rom_patch" and m["enabled"]:
                n += 1
                m["order"] = n
        return out

    def verify_download(self, mod_id, path):
        """Checks a downloaded file against the catalog's release asset (size, then sha256 or sha1).

        Returns {"ok", "asset" (name or None), "text"}. Call it after the "Get it" command, before scan()."""
        entry = cat.by_id(self.catalog_path).get(mod_id) or {}
        assets = (entry.get("download_assets") or {}).get("assets") or []
        if not assets:
            return {"ok": False, "asset": None, "text": "No release file is recorded for this mod."}
        if not os.path.isfile(path):
            return {"ok": False, "asset": None, "text": "The file wasn't downloaded."}
        with open(path, "rb") as fh:
            data = fh.read()
        s1, s256 = hashlib.sha1(data).hexdigest(), hashlib.sha256(data).hexdigest()
        for a in assets:
            if (a.get("sha256") and a["sha256"] == s256) or (a.get("sha1") and a["sha1"] == s1):
                return {"ok": True, "asset": a["name"], "text": f"{a['name']} matches the official release."}
        name = os.path.basename(path)
        known = next((a for a in assets if a["name"] == name), None)
        if known and known.get("source_archive"):
            return {"ok": False, "asset": name, "text": "This is GitHub's source archive; it can change when GitHub "
                    "rebuilds it. Its contents are still checked when you add it."}
        return {"ok": False, "asset": known and name,
                "text": f"{name} doesn't match the release the catalog knows (a newer version, or a damaged download)."}

    def get(self, mod_id):
        for m in self.list():
            if m["id"] == mod_id:
                return m
        raise ModsError(f"No mod called {mod_id}.")

    def _view(self, mod_id, entry, st, ini):
        user = st["user"].get(mod_id)
        entry = entry or {}
        meta = (user or {}).get("meta", {})
        kind = entry.get("kind") or user["kind"]
        cats = cat.categories(self.catalog_path)
        iron = entry.get("ironmon") or {"category": None, "rulesets": "all", "note": ""}
        c = cats.get(iron.get("category") or "", {})
        v = {
            "id": mod_id, "kind": kind,
            "name": entry.get("name") or meta.get("name") or (user or {}).get("orig_name", mod_id),
            "author": entry.get("author") or meta.get("author") or "",
            "version": meta.get("version") or entry.get("version") or "",
            "description": entry.get("description") or meta.get("description") or "",
            "homepage": entry.get("homepage") or meta.get("url") or "",
            "info_url": _info_url(entry.get("info_url") or entry.get("homepage") or meta.get("url") or ""),
            "download": entry.get("download") or "",
            "license": entry.get("license"),
            "source": "user" if user else ("bundled" if entry.get("bundled") else "catalog"),
            "bundled": bool(entry.get("bundled")),
            "not_bundled_why": entry.get("not_bundled_why", ""),
            # the Ironmon Tracker (and so every tracker extension) runs only on the Gen 3 games
            "games": list(entry.get("games") or (GEN3 if kind == "tracker_extension" else [])),
            "category": iron.get("category"), "category_label": c.get("label", "Unknown"),
            "legal": c.get("legal", "unknown"), "category_text": c.get("text", "Not in the catalog: check it yourself."),
            "rulesets": iron.get("rulesets", "all"), "ironmon_note": iron.get("note", ""),
            "conflicts_with": entry.get("conflicts_with", []), "includes": entry.get("includes", []),
            "apply_before": entry.get("apply_before", []),
            "replaces_ruleset_patch": entry.get("replaces_ruleset_patch"),
            "contains_prereq": entry.get("contains_prereq"),
            "exclusive": bool(entry.get("exclusive")), "tags": list(entry.get("tags") or []),
            "randomizer": entry.get("randomizer"),
            "requires_rom_hack": entry.get("requires_rom_hack", ""),
            "requires": entry.get("requires", ""),  # something outside the app it needs to do anything
            # an explicit choice wins; otherwise the catalog's "default_on" (e.g. Coverage on for Gen 3)
            "enabled": bool(st["enabled"][mod_id]) if mod_id in st["enabled"] else bool(entry.get("default_on")),
            "default_on": bool(entry.get("default_on")), "order": None,
            "available": False, "problems": [],
        }
        if kind == "rom_patch":
            v.update(file=None, format=None, sha1=None, match=None, target=None, target_how=None)
            if user:
                path = os.path.join(self.p["patches"], user["file"])
                v.update(file=path, format=user.get("format"), sha1=user.get("sha1"), match=user.get("match"),
                         target=user.get("target"), target_how=user.get("target_how"),
                         file_name=user.get("orig_name"), available=os.path.exists(path))
                if not v["available"]:
                    v["problems"].append("The patch file is missing from the Mods folder.")
                if user.get("match") == "name_only":
                    v["problems"].append("The file name looks like this mod, but it isn't the release the catalog knows "
                                         "(another version?). It will be applied, but check it.")
                if not v["games"] and user.get("target"):
                    v["games"] = [user["target"]["game"]]
                if not user.get("target"):
                    v["problems"].append("Unknown target game: choose the game this patch is for.")
            else:
                files = entry.get("files", [])
                v["files_expected"] = [f["name"] for f in files]
            if user and v["enabled"] is None:
                v["enabled"] = False
        elif kind == "bizhawk_script":
            # our own BizHawk Lua add-ons for games the Ironmon Tracker doesn't run (Gen 1/2)
            key = (entry.get("extension") or {}).get("key")
            pkg = self._bundled_dir(entry) if entry.get("bundled") else None
            script = os.path.join(pkg, key + ".lua") if pkg and key else None
            v.update(package=pkg, keys=[key] if key else [], script=script,
                     available=bool(script and os.path.isfile(script)))
        else:
            key = (entry.get("extension") or {}).get("key")
            pkg = None
            if user:
                pkg = os.path.join(self.p["extensions"], user["dir"])
                keys = user.get("keys") or ([key] if key else [])
            elif entry.get("bundled"):
                pkg = self._bundled_dir(entry)
                keys = [key] if key else []
            else:
                keys = [key] if key else []
            inst = st["installed"].get(mod_id)
            v.update(package=pkg, keys=keys, available=bool(pkg and os.path.isdir(pkg)),
                     tracker={"installed": bool(inst),
                              "enabled": any(ini.get(k) for k in keys) if keys else False,
                              "in_settings": any(k in ini for k in keys),
                              "pending": bool(st.get("pending_tracker")) and v["enabled"] != bool(inst and any(ini.get(k) for k in keys))})
            if keys and not inst and any(os.path.exists(os.path.join(self.p["tracker_ext"], k + ".lua")) for k in keys):
                v["tracker"]["installed_by_hand"] = True
            if v["requires_rom_hack"]:
                v["problems"].append("Needs its own ROM hack: " + v["requires_rom_hack"])
        v["make"] = None
        if entry.get("made_from") and not v["available"]:
            src = entry["made_from"]
            have = bool(st["user"].get(src["mod"]))
            v["make"] = {"from_mod": src["mod"], "have_source": have, "rom": src["rom"], "tool": src["tool"],
                         "text": ("Ready to make: choose your clean " + src["rom"] + " ROM." if have else
                                  "First add " + (cat.by_id(self.catalog_path).get(src["mod"], {}).get("name") or src["mod"])
                                  + " (its download button), then make this from your " + src["rom"] + " ROM.")}
            v["problems"].append("Not made yet. " + v["make"]["text"])
        elif not v["available"] and v["source"] == "catalog":
            v["problems"].append("Not downloaded. Get it from the link and drop the file in the Mods folder.")
        v["details"] = entry.get("details") or v["description"]
        v["features"] = list(entry.get("features") or [])
        shot = entry.get("screenshot")
        shot = os.path.normpath(os.path.join(MODULE, shot)) if shot else None
        v["screenshot"] = shot if shot and os.path.isfile(shot) else None
        url = entry.get("screenshot_url")
        v["screenshot_url"] = url if isinstance(url, str) and url.startswith("https://") else None
        v["get_it"] = None if v["available"] else _get_it(entry, self.p["mods"])
        v["about"] = _about(v, entry, {i: e.get("name", i) for i, e in cat.by_id(self.catalog_path).items()})
        return v

    def _unmanaged_extensions(self, st, views, ini):
        """Extensions in the tracker folder that no mod entry covers (installed by hand)."""
        known = set()
        for v in views:
            known.update(k.lower() for k in v.get("keys", []) or [])
        out = []
        if not os.path.isdir(self.p["tracker_ext"]):
            return out
        for n in sorted(os.listdir(self.p["tracker_ext"])):
            stem, ext = os.path.splitext(n)
            if ext.lower() != ".lua" or stem in trk.PROTECTED_KEYS or stem.lower() in known:
                continue
            meta = trk.lua_meta(os.path.join(self.p["tracker_ext"], n))
            out.append({
                "id": "tracker:" + stem, "kind": "tracker_extension", "name": meta.get("name", stem),
                "author": meta.get("author", ""), "version": meta.get("version", ""),
                "description": meta.get("description", ""), "homepage": meta.get("url", ""),
                "info_url": _info_url(meta.get("url", "")), "download": "",
                "license": None, "source": "tracker", "bundled": False, "not_bundled_why": "", "games": list(GEN3),
                "category": None, "category_label": "Unknown", "legal": "unknown",
                "category_text": "Installed in the tracker by hand.", "rulesets": "all", "ironmon_note": "",
                "conflicts_with": [], "includes": [], "apply_before": [], "replaces_ruleset_patch": None,
                "contains_prereq": None, "exclusive": False, "tags": [], "randomizer": None, "requires_rom_hack": "", "enabled": bool(ini.get(stem)), "order": None, "available": True,
                "problems": [], "package": None, "keys": [stem],
                "tracker": {"installed": True, "enabled": bool(ini.get(stem)), "in_settings": stem in ini,
                            "pending": False, "installed_by_hand": True},
            })
        return out

    # ------------------------------------------------------------ adding files
    def scan(self, settle=SETTLE_SECONDS):
        """Import every file dropped straight into the Mods folder. Returns {"added": [...], "errors": [...]}.

        Files changed in the last `settle` seconds are left for the next scan (they may still be downloading),
        and so are partial downloads (.part, .crdownload...). A folder with a .lua in it is added as one
        extension package (multi-file downloads land in Mods\\<id>\\)."""
        self.ensure_folders()
        added, errors = [], []
        reserved = {os.path.basename(self.p[k]).lower() for k in ("patches", "extensions", "built", "removed")}
        now = datetime.datetime.now().timestamp()
        for n in sorted(os.listdir(self.p["mods"])):
            path = os.path.join(self.p["mods"], n)
            low = n.lower()
            if os.path.isdir(path):
                # a folder holding an extension's files (e.g. a multi-file download): add it as one package
                if low in reserved or not any(x.lower().endswith(".lua") for x in os.listdir(path)):
                    continue
                if now - _newest_mtime(path) < settle:
                    continue
                try:
                    files = _read_tree(path)
                    added.append(self._add_extension_files(n, files, n))
                    self._retire(path)
                except (ModsError, OSError) as e:
                    errors.append({"file": n, "error": str(e)})
                continue
            if (low in ("mods.json", "readme.txt") or low.endswith(SKIP_SUFFIXES) or ".broken-" in low
                    or low.startswith(("~", "."))):
                continue
            try:
                if now - os.path.getmtime(path) < settle:
                    continue  # still being written (a download in progress); the next scan picks it up
            except OSError:
                continue
            try:
                res = self.add_file(path)
                added.extend(res["added"])
                os.remove(path)
            except ModsError as e:
                errors.append({"file": n, "error": str(e)})
        return {"added": added, "errors": errors}

    def add_file(self, path):
        """Add a mod from a file the user picked or dropped. Returns {"added": [mod views]}.

        .ips/.bps/.ups -> ROM patch; .lua -> tracker extension; .zip -> an extension package
        and/or the patches inside it. Raises ModsError with a message for the user.
        """
        if not os.path.isfile(path):
            raise ModsError("That file doesn't exist.")
        if os.path.getsize(path) > MAX_ZIP_TOTAL:
            raise ModsError("That file is too big to be a mod.")
        with open(path, "rb") as fh:
            data = fh.read()
        return self.add_bytes(os.path.basename(path), data)

    def add_bytes(self, filename, data):
        """Same as add_file, for an upload (file name + contents)."""
        filename = os.path.basename(filename.replace("\\", "/"))
        ext = os.path.splitext(filename)[1].lower()
        self.ensure_folders()
        is_rom = ext in ROM_EXTS or (ext not in PATCH_EXTS + (".lua", ".zip")
                                     and romtools.identify_bytes(data).get("game"))
        if is_rom:
            raise ModsError("That's a ROM. ROMs aren't mods: put it in ROM\\<Game>\\ for the launcher to find.")
        if ext in PATCH_EXTS:
            return {"added": [self._add_patch(filename, data)]}
        if ext == ".lua":
            return {"added": [self._add_extension_files(os.path.splitext(filename)[0], {filename: data}, filename)]}
        if ext == ".zip":
            return {"added": self._add_zip(filename, data)}
        raise ModsError("Mods are .ips, .bps or .ups ROM patches, or tracker extensions (.lua or a .zip).")

    def _add_patch(self, filename, data):
        fmt = formats.patch_format(data)
        if not fmt:
            raise ModsError(f"{filename} isn't a valid IPS, BPS or UPS patch (the header is wrong).")
        if len(data) > MAX_PATCH:
            raise ModsError(f"{filename} is too big for a patch.")
        if formats.EXTS.get(os.path.splitext(filename)[1].lower()) != fmt:
            filename = os.path.splitext(filename)[0] + "." + fmt
        try:
            if fmt == "ips":
                romtools.patching.parse_ips(data)
            else:
                info = formats.header_info(data)
                if not info or not info["patch_crc_ok"]:
                    raise ModsError(f"{filename} is damaged (its checksum is wrong). Download it again.")
        except formats.PatchError as e:
            raise ModsError(f"{filename} is damaged: {e}")
        # Ruleset patches (Smart AI, pseudo-fluctuating...) belong to romtools' readiness flow.
        tmp_cls = self._classify_ruleset_patch(filename, data)
        if tmp_cls:
            raise ModsError(f"{filename} is the {tmp_cls['label']} patch a ruleset needs, not an optional mod. "
                            f"Put it in ROM\\{GAME_NAMES.get(tmp_cls['game'], '<Game>')}\\ and the launcher uses it for "
                            "the rulesets that need it.")
        sha1 = _sha1(data)
        entry, fentry, how = cat.match_patch(filename, sha1, len(data), self.catalog_path)
        st = self._load()
        if entry:
            mod_id = entry["id"]
        else:
            mod_id = "user:" + _slug(os.path.splitext(filename)[0])
            for uid, u in st["user"].items():
                if u.get("sha1") == sha1:
                    mod_id = uid
                    break
        target, target_how = self._detect_target(filename, data, fentry, entry)
        stored = sha1[:8] + "_" + re.sub(r"[^\w.\- ]+", "_", filename)
        with open(os.path.join(self.p["patches"], stored), "wb") as fh:
            fh.write(data)
        old = st["user"].get(mod_id)
        if old and old.get("file") != stored:
            self._retire(os.path.join(self.p["patches"], old["file"]))
        st["user"][mod_id] = {"kind": "rom_patch", "file": stored, "orig_name": filename, "sha1": sha1,
                              "size": len(data), "format": fmt, "added": _now(), "match": how,
                              "catalog_id": entry["id"] if entry else None, "target": target, "target_how": target_how}
        if mod_id not in st["order"]:
            st["order"].append(mod_id)
        self._save(st)
        return self.get(mod_id)

    def _classify_ruleset_patch(self, filename, data):
        tmp = os.path.join(self.p["patches"], ".classify_" + _sha1(data)[:8] + "_" + _slug(filename) + os.path.splitext(filename)[1])
        try:
            with open(tmp, "wb") as fh:
                fh.write(data)
            res = romtools.classify_patch(tmp)
        except Exception:  # classification is advisory
            return None
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
        if res.get("patch_id") and res.get("targets"):
            if res["patch_id"] in ("faster_firered_super_kaizo",):
                return None   # also an optional mod in our catalog
            return {"label": res.get("label") or res["patch_id"], "game": res["targets"][0]["game"]}
        return None

    def _clean_crcs(self):
        """{crc32: (game, version)} of the clean ROMs in ROM\\<Game>\\ folders."""
        out = {}
        if not os.path.isdir(self.p["rom"]):
            return out
        for d in os.listdir(self.p["rom"]):
            folder = os.path.join(self.p["rom"], d)
            if not os.path.isdir(folder):
                continue
            for r in romtools.find_roms(folder):
                if r.get("status") == "clean" and r.get("crc32"):
                    out[str(r["crc32"]).lower().rjust(8, "0")] = (r["game"], r["version"])
        return out

    def _detect_target(self, filename, data, fentry, entry):
        if fentry and fentry.get("game"):
            return {"game": fentry["game"], "version": fentry.get("version")}, "catalog"
        info = formats.header_info(data)
        if info:
            hit = self._clean_crcs().get(info["source_crc32"])
            if hit:
                return {"game": hit[0], "version": hit[1]}, "checksum"
        if entry and len(entry.get("games") or []) == 1:
            return {"game": entry["games"][0], "version": None}, "catalog"
        g = _game_from_name(filename)
        if g:
            return {"game": g, "version": None}, "name"
        return None, None

    def set_target(self, mod_id, game, version=None):
        """Say which game (and version: 0 = v1.0, 1 = v1.1...) a user patch is for."""
        if game not in ALL_GAMES:
            raise ModsError(f"Unknown game {game}.")
        st = self._load()
        u = st["user"].get(mod_id)
        if not u or u["kind"] != "rom_patch":
            raise ModsError("Only ROM patches you added have a target to set.")
        u["target"], u["target_how"] = {"game": game, "version": version}, "user"
        self._save(st)
        return self.get(mod_id)

    def _add_zip(self, filename, data):
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise ModsError(f"{filename} isn't a readable zip file.")
        infos = [i for i in z.infolist() if not i.is_dir()]
        if len(infos) > MAX_ZIP_FILES or sum(i.file_size for i in infos) > MAX_ZIP_TOTAL:
            raise ModsError(f"{filename} is too big to be a mod package.")
        names = []
        for i in infos:
            n = i.filename.replace("\\", "/")
            if n.startswith("/") or re.match(r"^[a-zA-Z]:", n) or ".." in n.split("/"):
                raise ModsError(f"{filename} contains an unsafe path ({n}); not installing it.")
            if n.startswith("__MACOSX/"):
                continue
            if os.path.splitext(n)[1].lower() in ROM_EXTS:
                raise ModsError(f"{filename} contains a ROM ({n}). Mods never include ROMs; not using it.")
            names.append((n, i))
        added = []
        patches = [(n, i) for n, i in names if os.path.splitext(n)[1].lower() in PATCH_EXTS]
        luas = [n for n, _ in names if n.lower().endswith(".lua")]
        if luas:
            depth = min(n.count("/") for n in luas)
            roots = sorted({n.rsplit("/", 1)[0] if "/" in n else "" for n in luas if n.count("/") == depth})
            if len(roots) != 1:
                raise ModsError(f"{filename} holds several extension folders; unzip it and add each one.")
            base = roots[0]
            pre = base + "/" if base else ""
            files = {}
            for n, i in names:
                if not n.startswith(pre):
                    continue
                rel = n[len(pre):]
                if not rel or SKIP_IN_PACKAGE.search(rel):
                    continue
                files[rel] = z.read(i)
            key = os.path.splitext(sorted(n for n in files if "/" not in n and n.lower().endswith(".lua"))[0])[0]
            added.append(self._add_extension_files(key, files, filename))
        # A release zip with several variants (Shin Pokemon ships 13 patches): when some of them are
        # official catalog files, add only those and skip the other variants instead of adding
        # each as an unknown mod.
        known = []
        for n, i in patches:
            data = z.read(i)
            e, _fe, how = cat.match_patch(n.rsplit("/", 1)[-1], hashlib.sha1(data).hexdigest(), len(data))
            if e and how == "sha1":
                known.append((n, i))
        if known and len(known) < len(patches):
            for n, i in patches:
                if (n, i) not in known:
                    added.append({"id": None, "name": n, "skipped": True,
                                  "problems": ["Skipped: another variant in the same release (not in the catalog)."]})
            patches = known
        for n, i in patches:
            try:
                added.append(self._add_patch(n.rsplit("/", 1)[-1], z.read(i)))
            except ModsError as e:
                if not luas:
                    raise
                added.append({"id": None, "name": n, "problems": [str(e)]})
        if not added:
            raise ModsError(f"{filename} has no tracker extension (.lua) or ROM patch in it.")
        return added

    def _add_extension_files(self, key, files, orig_name):
        keys = sorted(os.path.splitext(n)[0] for n in files if "/" not in n and n.lower().endswith(".lua"))
        if not keys:
            raise ModsError("No extension .lua file found.")
        if any(k in trk.PROTECTED_KEYS for k in keys):
            raise ModsError("That's the launcher's own tracker bridge; it's managed by the launcher.")
        entry = None
        for k in keys:
            entry = entry or cat.match_extension(k, self.catalog_path)
        mod_id = entry["id"] if entry and entry["kind"] == "tracker_extension" else "user:" + _slug(keys[0])
        st = self._load()
        dest_rel = _slug(mod_id)
        dest = os.path.join(self.p["extensions"], dest_rel)
        if os.path.isdir(dest):
            self._retire(dest)
        for rel, data in files.items():
            p = os.path.join(dest, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as fh:
                fh.write(data)
        meta = trk.lua_meta(os.path.join(dest, keys[0] + ".lua"))
        st["user"][mod_id] = {"kind": "tracker_extension", "dir": dest_rel, "orig_name": orig_name, "keys": keys,
                              "added": _now(), "meta": meta, "catalog_id": entry["id"] if entry else None}
        self._save(st)
        view = self.get(mod_id)
        if meta.get("warning"):
            view["problems"].append(meta["warning"])
        return view

    def _retire(self, path):
        """Move a replaced/removed library file out of the way (Mods\\removed), never delete it."""
        if not os.path.exists(path):
            return None
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = os.path.join(self.p["removed"], stamp + "_" + os.path.basename(path.rstrip("\\/")))
        os.makedirs(self.p["removed"], exist_ok=True)
        n = 1
        while os.path.exists(dest):
            dest = f"{dest}_{n}"
            n += 1
        shutil.move(path, dest)
        return dest

    def remove(self, mod_id):
        """Remove a mod the user added (moved to Mods\\removed). Bundled/catalog mods can only be disabled."""
        st = self._load()
        u = st["user"].get(mod_id)
        if not u:
            raise ModsError("Only mods you added can be removed; turn this one off instead.")
        if u["kind"] == "tracker_extension" and mod_id in st["installed"]:
            self._uninstall(mod_id, st)
        target = os.path.join(self.p["patches"], u["file"]) if u["kind"] == "rom_patch" else \
            os.path.join(self.p["extensions"], u["dir"])
        moved = self._retire(target)
        del st["user"][mod_id]
        st["enabled"].pop(mod_id, None)
        if mod_id in st["order"] and mod_id not in self._catalog():
            st["order"].remove(mod_id)
        self._save(st)
        return {"ok": True, "moved_to": moved}

    # ------------------------------------------------------------ enabling and order
    def make_port(self, port_id, rom, source_patch=None):
        """Make a ported patch (ironmods.ports.PORTS: faster_ruby_port, faster_leafgreen_port) from the user's
        own source patch and clean ROM, and add it to the library.

        source_patch: path of the source game's patch; default the copy already in the Mods library.
        Raises ModsError with a plain reason when a file is missing or isn't the exact version needed.
        """
        info = ports.PORTS.get(port_id)
        if not info:
            raise ModsError(f"There is no port called {port_id}.")
        if source_patch is None:
            u = self._load()["user"].get(info["source_mod"])
            if not u:
                raise ModsError(f"Add {info['source_name']} first (its download button), then make this.")
            source_patch = os.path.join(self.p["patches"], u["file"])
        try:
            with open(source_patch, "rb") as fh:
                ips_bytes = fh.read()
            with open(rom, "rb") as fh:
                rom_bytes = fh.read()
            ips, _ = ports.port(ips_bytes, rom_bytes, port_id=port_id)
        except OSError as e:
            raise ModsError(f"Couldn't read {e.filename}.")
        except ports.PortError as e:
            raise ModsError(str(e))
        return self.add_bytes(info["out_name"], ips)

    def make_faster_ruby(self, rom, sapphire_patch=None):
        """make_port("faster_ruby_port", ...): Faster Sapphire 1.0 ported to the user's Ruby v1.1."""
        return self.make_port("faster_ruby_port", rom, sapphire_patch)

    def summary(self, game, mode=None):
        """One line for the Play tab before a launch: which mods will be active for this game and ruleset.

        Returns {"count", "names" (in apply order: patches, then extensions/add-ons), "text",
        "errors", "warnings" (counts from check()), "first_problem" (text of the first error, else warning)}."""
        r = self.check(game, mode)
        by_id = {m["id"]: m for m in self.list()}
        names = [p["name"] for p in sorted(r["patches"], key=lambda p: p["order"] or 0) if p["status"] == "apply"]
        for m in by_id.values():
            if m["enabled"] and m["kind"] in ("tracker_extension", "bizhawk_script") and game in (m["games"] or []):
                names.append(m["name"])
        errors = [i for i in r["issues"] if i["level"] == "error"]
        warns = [i for i in r["issues"] if i["level"] == "warn"]
        if not names:
            text = "No mods on."
        elif len(names) <= 3:
            text = f"Mods on: {', '.join(names)}."
        else:
            text = f"{len(names)} mods on: {', '.join(names[:2])} and {len(names) - 2} more."
        first = (errors or warns or [{}])[0].get("text", "")
        return {"count": len(names), "names": names, "text": text, "errors": len(errors), "warnings": len(warns),
                "first_problem": first}

    def presets(self, game, mode=None, views=None):
        """One-click mod sets (data/presets.json) resolved for a game and ruleset.

        Returns [{"id", "name", "description", "mods": [{"id", "name", "enabled", "available", "get_it"}],
        "ready" (every picked mod is available), "on" (every picked mod is enabled)}]. Presets with no mod
        for this game are left out."""
        path = os.path.join(os.path.dirname(self.catalog_path), "presets.json")
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return []
        views = views or {m["id"]: m for m in self.list()}
        out = []
        for p in data.get("presets", []):
            picked = []
            for mod_id in p.get("mods", []):
                v = views.get(mod_id)
                if not v or v["legal"] != "yes" or game not in v["games"]:
                    continue
                if mode and v["rulesets"] != "all" and mode not in v["rulesets"]:
                    continue
                if any(mod_id in x["conflicts_with"] or x["id"] in v["conflicts_with"] for x in picked):
                    continue
                picked.append(v)
            if not picked:
                continue
            mods = [{"id": v["id"], "name": v["name"], "enabled": v["enabled"], "available": v["available"],
                     "get_it": v.get("get_it"), "make": v.get("make")} for v in picked]
            out.append({"id": p["id"], "name": p["name"], "description": p.get("description", ""), "mods": mods,
                        "ready": all(m["available"] for m in mods), "on": all(m["enabled"] for m in mods)})
        return out

    def apply_preset(self, preset_id, game, mode=None, on=True):
        """Turn a preset's mods on (or off with on=False). Mods that aren't downloaded yet are skipped and
        returned in "missing" with their get_it plan. Returns set_enabled_many's result plus "missing"."""
        views = {m["id"]: m for m in self.list()}
        p = next((x for x in self.presets(game, mode, views) if x["id"] == preset_id), None)
        if p is None:
            raise ModsError(f"No preset called {preset_id} for {GAME_NAMES.get(game, game)}.")
        changes = {m["id"]: bool(on) for m in p["mods"] if m["available"] or not on}
        res = self.set_enabled_many(changes) if changes else {}
        res = dict(res or {})
        res["missing"] = [m for m in p["mods"] if not m["available"]] if on else []
        return res

    def set_enabled(self, mod_id, on=True):
        return self.set_enabled_many({mod_id: on})

    def set_enabled_many(self, changes):
        """Turn several mods on/off at once: {id: bool}. Tracker extensions are installed/enabled
        right away when BizHawk is closed, otherwise on the next sync_tracker() (result "pending")."""
        views = {m["id"]: m for m in self.list()}
        st = self._load()
        for mod_id, on in changes.items():
            v = views.get(mod_id)
            if not v:
                raise ModsError(f"No mod called {mod_id}.")
            if on and not v["available"]:
                raise ModsError(f"{v['name']} isn't downloaded yet. Get it from {v['download'] or v['homepage']} "
                                "and drop the file in the Mods folder.")
            if v["source"] == "tracker":
                continue
            st["enabled"][mod_id] = bool(on)
            if v["kind"] == "rom_patch" and mod_id not in st["order"]:
                st["order"].append(mod_id)
        hand = {k[len("tracker:"):]: on for k, on in changes.items() if k.startswith("tracker:")}
        if any(views[k]["kind"] == "tracker_extension" for k in changes):
            st["pending_tracker"] = True
        self._save(st)
        result = {"ok": True, "tracker": None}
        if any(views[k]["kind"] == "tracker_extension" for k in changes):
            result["tracker"] = self.sync_tracker(extra=hand)
        return result

    def launch_lua(self, game, base_lua):
        """The Lua script to start BizHawk with for a Gen 1/2 game.

        With no enabled BizHawk add-on for `game`, returns `base_lua` unchanged. Otherwise writes
        Mods/built/lua/<game>_launch.lua, which loads each enabled add-on (each only registers frame
        callbacks) and then runs `base_lua` (the launcher's gen12 wrapper around the gen12 bridge), and
        returns its path. Pass that path to EmuHawk's --lua instead.
        """
        mods = [m for m in self.list("bizhawk_script", game)
                if m["enabled"] and m["available"] and (not m["games"] or game in m["games"])]
        if not mods:
            return base_lua
        out_dir = os.path.join(self.p["built"], "lua")
        os.makedirs(out_dir, exist_ok=True)

        def q(path):
            return "[==[" + path.replace("\\", "/") + "]==]"
        lines = [
            "-- Written by the Ironmon app's mods module (ironmods). Rewritten at each launch: don't edit.",
            "-- Loads the enabled BizHawk add-ons, then the tracker script.",
            "IRONMODS_CONFIG = { game = %s, tracker_dir = %s }" % (q(game), q(self.p["tracker"])),
            "local function log(s) if console and console.log then console.log(s) end end",
        ]
        for m in mods:
            lines.append("do local ok, err = pcall(dofile, %s) if not ok then log(%s .. tostring(err)) end end"
                         % (q(m["script"]), q(m["name"] + " didn't start: ")))
        lines.append("dofile(%s)" % q(os.path.abspath(base_lua)))
        path = os.path.join(out_dir, f"{game}_launch.lua")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
        os.replace(tmp, path)
        return path

    def set_order(self, ids):
        """Set the ROM patch apply order (first applied first). Ids not listed keep their relative order after."""
        st = self._load()
        known = set(st["order"]) | set(self._catalog()) | set(st["user"])
        bad = [i for i in ids if i not in known]
        if bad:
            raise ModsError("Unknown mods: " + ", ".join(bad))
        st["order"] = list(dict.fromkeys(list(ids) + [i for i in st["order"] if i not in ids]))
        self._save(st)
        return [m["id"] for m in self.list("rom_patch") if m["enabled"]]

    def move(self, mod_id, to_index):
        """Move one ROM patch to a position among the enabled patches (0 = applied first)."""
        enabled = [m["id"] for m in self.list("rom_patch") if m["enabled"]]
        if mod_id not in enabled:
            raise ModsError("Only enabled ROM patches have an order.")
        enabled.remove(mod_id)
        enabled.insert(max(0, min(int(to_index), len(enabled))), mod_id)
        return self.set_order(enabled)

    # ------------------------------------------------------------ tracker
    def sync_tracker(self, extra=None):
        """Make the tracker match the enabled extensions. Needs BizHawk closed.

        Returns {"ok", "pending", "installed", "uninstalled", "enabled", "disabled", "errors", "message"}.
        """
        res = {"ok": True, "pending": False, "installed": [], "uninstalled": [], "enabled": [], "disabled": [],
               "errors": [], "kept": [], "message": ""}
        if not os.path.isdir(self.p["tracker"]):
            res.update(ok=False, message="The Ironmon Tracker folder wasn't found.")
            return res
        if trk.bizhawk_running():
            res.update(pending=True, message="BizHawk is open; the change is saved and goes to the tracker "
                                             "the next time it's closed or the launcher starts a game.")
            return res
        st = self._load()
        views = {m["id"]: m for m in self.list("tracker_extension")}
        ini_updates = {}
        for mod_id, v in views.items():
            if v["source"] == "tracker":
                continue
            want = v["enabled"]
            inst = st["installed"].get(mod_id)
            if want:
                if not v["available"]:
                    res["errors"].append(f"{v['name']}: files missing.")
                    continue
                if not self._verify_bundle(v):
                    res["errors"].append(f"{v['name']}: bundled files don't match the index; not installed.")
                    continue
                try:
                    owned = trk.install(v["package"], self.p["tracker_ext"], (inst or {}).get("files"))
                except (FileExistsError, OSError) as e:
                    res["errors"].append(f"{v['name']}: {e}")
                    continue
                if not inst or inst.get("files") != owned:
                    res["installed"].append(mod_id)
                st["installed"][mod_id] = {"files": owned, "keys": v["keys"], "at": _now()}
                for k in v["keys"]:
                    ini_updates[k] = "true"
                res["enabled"].append(mod_id)
            elif inst:
                for k in inst.get("keys", []):
                    ini_updates[k] = "false"
                res["disabled"].append(mod_id)
        for key, on in (extra or {}).items():
            ini_updates[key] = "true" if on else "false"
        if ini_updates:
            trk.ini_update(self.p["tracker_ini"], "extensions", ini_updates)
            if any(v == "true" for v in ini_updates.values()) and not trk.custom_code_enabled(self.p["tracker_ini"]):
                trk.ini_update(self.p["tracker_ini"], "config", {"Enable_custom_extensions": "true"})
        st["pending_tracker"] = False
        self._save(st)
        res["ok"] = not res["errors"]
        return res

    def uninstall_extension(self, mod_id):
        """Remove a tracker extension's files from the tracker (keeps it in the library, turned off)."""
        if trk.bizhawk_running():
            raise ModsError("Close BizHawk first: the tracker rewrites its settings when it exits.")
        st = self._load()
        st["enabled"][mod_id] = False
        out = self._uninstall(mod_id, st)
        self._save(st)
        return out

    def _uninstall(self, mod_id, st):
        inst = st["installed"].pop(mod_id, None)
        if not inst:
            return {"removed": [], "kept": []}
        removed, kept = trk.uninstall(self.p["tracker_ext"], inst.get("files", {}))
        if os.path.exists(self.p["tracker_ini"]):
            trk.ini_update(self.p["tracker_ini"], "extensions", {k: None for k in inst.get("keys", [])})
        return {"removed": removed, "kept": kept}

    def _verify_bundle(self, view):
        if view["source"] != "bundled":
            return True
        try:
            with open(os.path.join(BUNDLED, "index.json"), encoding="utf-8") as fh:
                index = json.load(fh)
        except (OSError, ValueError):
            return False
        rel = os.path.relpath(os.path.dirname(view["package"]), BUNDLED).replace(os.sep, "/")
        want = {f["path"][len("files/"):]: f["sha256"] for f in index.get(rel, []) if f["path"].startswith("files/")}
        have = {r: trk.sha256(os.path.join(view["package"], *r.split("/"))) for r in trk.package_files(view["package"])}
        return bool(want) and want == have

    # ------------------------------------------------------------ checks
    def _rom_info(self, rom):
        info = romtools.identify(rom)
        if info["status"] not in ("clean", "patched"):
            raise ModsError(f"The ROM isn't usable for mods ({info['status']}): " + " ".join(info.get("problems", [])))
        return info

    def _clean_bytes(self, rom, info, clean_rom=None):
        if info["status"] == "clean":
            return romtools.roms.read_rom_bytes(rom)
        want = info["patched"]["source_sha1"]
        cands = [clean_rom] if clean_rom else []
        folder = os.path.join(self.p["rom"], GAME_NAMES.get(info["game"], ""))
        cands += [r["path"] for r in romtools.find_roms(folder) if r.get("sha1") == want] if os.path.isdir(folder) else []
        for c in cands:
            if c and romtools.identify(c).get("sha1") == want:
                return romtools.roms.read_rom_bytes(c)
        raise ModsError("Can't find the clean ROM this patched ROM was made from; keep it in ROM\\"
                        f"{GAME_NAMES.get(info['game'], '<Game>')}\\.")

    def _effect(self, mod, clean, clean_sha1):
        key = (mod["sha1"], clean_sha1)
        if key not in self._effects:
            with open(mod["file"], "rb") as fh:
                patch = fh.read()
            self._effects[key] = formats.effect(clean, patch)
        return self._effects[key]

    def check(self, game, mode=None, rom=None, clean_rom=None):
        """Does the enabled set fit this game/ruleset? With rom, also checks versions and byte conflicts.

        Returns {"ok", "game", "mode", "patches": [...], "extensions": [...], "issues": [...],
        "skip_ruleset_patches": [...]}. issue level: error (blocks the build), warn, info.
        """
        mods = self.list()
        cats = cat.categories(self.catalog_path)
        issues = []
        enabled = [m for m in mods if m["enabled"]]
        by_id = {m["id"]: m for m in mods}
        rinfo = None
        if rom:
            rinfo = self._rom_info(rom)
            if rinfo["game"] != game:
                issues.append({"level": "error", "mods": [], "text": f"The ROM is {GAME_NAMES.get(rinfo['game'])}, not {GAME_NAMES.get(game)}."})
        patches = []
        for m in [m for m in enabled if m["kind"] == "rom_patch"]:
            p = {"id": m["id"], "name": m["name"], "order": m["order"], "status": "apply", "reason": ""}
            tgt = m.get("target")
            games = m["games"] or ([tgt["game"]] if tgt else [])
            if games and game not in games:
                p.update(status="skip", reason=f"For {', '.join(GAME_NAMES.get(g, g) for g in games)}.")
            elif not m["available"]:
                p.update(status="missing", reason="File missing.")
                issues.append({"level": "error", "mods": [m["id"]], "text": f"{m['name']} is on but its file is missing."})
            elif not tgt:
                p.update(status="error", reason="Unknown target game.")
                issues.append({"level": "error", "mods": [m["id"]], "text": f"Choose which game {m['name']} is for."})
            elif rinfo and tgt.get("version") is not None and rinfo.get("version") != tgt["version"]:
                p.update(status="error", reason=f"For v1.{tgt['version']}; the ROM is v1.{rinfo.get('version')}.")
                issues.append({"level": "error", "mods": [m["id"]],
                               "text": f"{m['name']} is for {GAME_NAMES.get(game)} v1.{tgt['version']}, but the ROM is v1.{rinfo.get('version')}."})
            patches.append(p)
        active = [by_id[p["id"]] for p in patches if p["status"] == "apply"]
        active_ids = {m["id"] for m in active}
        for m in active:
            if m.get("file") and m.get("sha1"):
                try:
                    with open(m["file"], "rb") as fh:
                        now = _sha1(fh.read())
                except OSError:
                    now = m["sha1"]
                if now != m["sha1"]:
                    issues.append({"level": "warn", "mods": [m["id"]],
                                   "text": f"{m['name']}'s file in the Mods folder changed after it was added, so what "
                                           "the app knows about it may be out of date. Remove it and drop the new file in again."})
        seen = set()
        for m in active:
            for other in m["conflicts_with"]:
                if other in active_ids and frozenset((m["id"], other)) not in seen:
                    seen.add(frozenset((m["id"], other)))
                    why = "already includes" if other in m["includes"] else "can't be used with"
                    issues.append({"level": "error", "mods": [m["id"], other],
                                   "text": f"{m['name']} {why} {by_id[other]['name']}. Turn one off."})
            for later in m["apply_before"]:
                if later in active_ids and [x["id"] for x in active].index(later) < [x["id"] for x in active].index(m["id"]):
                    issues.append({"level": "warn", "mods": [m["id"], later],
                                   "text": f"The author says apply {m['name']} before {by_id[later]['name']}. Move it up."})
        for m in active:
            if m["randomizer"] and m["randomizer"].get("works") is False:
                if m["category"] == "rom_hack":
                    text = (f"{m['name']} is a whole ROM hack that the Ironmon randomizer can't read, so it can't be "
                            "used for a seed. Play it on its own, outside Ironmon runs.")
                else:
                    text = (f"{m['name']} needs its own randomizer, so the launcher's can't make a seed with it. "
                            f"{m['randomizer'].get('evidence') or ''}").strip()
                issues.append({"level": "error", "mods": [m["id"]], "text": text})
            if m["exclusive"] and len(active) > 1:
                issues.append({"level": "error", "mods": [x["id"] for x in active],
                               "text": f"{m['name']} rebuilds the whole game, so no other ROM patch can go with it."})
        skip_rs = []
        for m in active:
            if m["replaces_ruleset_patch"]:
                if mode and m["rulesets"] != "all" and mode not in m["rulesets"]:
                    continue
                skip_rs.append(m["replaces_ruleset_patch"])
                issues.append({"level": "info", "mods": [m["id"]],
                               "text": f"{m['name']} includes the ruleset's {m['replaces_ruleset_patch']} patch, so that step is skipped."})
        skip_prereq = False
        uses_prereq = ruleset_uses_prereq(game, mode, self.root) if mode else None
        prereq_mods = set()
        for m in active:
            if m["contains_prereq"]:
                prereq_mods.add(m["id"])
                if uses_prereq:
                    skip_prereq = True
                    issues.append({"level": "info", "mods": [m["id"]],
                                   "text": f"{m['name']} already contains the 60% prereq step (+6% trainer and wild levels), "
                                           "so that step is skipped. Running it too would raise levels about 12%."})
                elif uses_prereq is False:
                    issues.append({"level": "warn", "mods": [m["id"]],
                                   "text": f"{m['name']} raises trainer and wild levels 6% (it contains the Kaizo-style 60% prereq), "
                                           f"which {mode.capitalize()} doesn't use. Use Faster Emerald 1.2.1 for {mode.capitalize()}."})
        if len(prereq_mods) > 1:
            issues.append({"level": "error", "mods": sorted(prereq_mods),
                           "text": "Two enabled patches both contain the 60% prereq levels. Use only one."})
        for m in [m for m in enabled if m["id"] in active_ids or m["kind"] in ("tracker_extension", "bizhawk_script")]:
            if m["kind"] in ("tracker_extension", "bizhawk_script") and m["games"] and game not in m["games"]:
                issues.append({"level": "info", "mods": [m["id"]],
                               "text": f"{m['name']} only does something in {', '.join(GAME_NAMES.get(g, g) for g in m['games'])}."})
                continue
            c = cats.get(m["category"] or "", {})
            if mode and m["rulesets"] != "all" and mode not in m["rulesets"] and not (m["id"] in prereq_mods and uses_prereq is False):
                issues.append({"level": "warn", "mods": [m["id"]],
                               "text": f"{m['name']} is meant for {', '.join(m['rulesets'])}, not {mode}. {m['ironmon_note']}".strip()})
            if c.get("legal") == "no":
                issues.append({"level": "warn", "mods": [m["id"]], "text": f"{m['name']}: {c['text']}"})
            elif c.get("legal") in ("personal", "separate"):
                issues.append({"level": "info" if c.get("legal") == "personal" else "warn", "mods": [m["id"]],
                               "text": f"{m['name']} ({c['label']}): {c['text']}"})
            elif m["category"] is None:
                issues.append({"level": "info", "mods": [m["id"]], "text": f"{m['name']} isn't in the catalog, so its effect on the rules is unknown."})
        keys = {}
        for m in [m for m in enabled if m["kind"] == "tracker_extension"]:
            for k in m.get("keys", []):
                keys.setdefault(k.lower(), []).append(m)
        for k, ms in keys.items():
            if len(ms) > 1:
                issues.append({"level": "error", "mods": [x["id"] for x in ms],
                               "text": f"{' and '.join(x['name'] for x in ms)} both install {k}.lua. Turn one off."})
        issues += self._extension_health(enabled, mods, game)
        if rinfo and len(active) > 0 and not any(i["level"] == "error" for i in issues):
            issues += self._byte_conflicts(active, rom, rinfo, clean_rom)
        exts = [{"id": m["id"], "name": m["name"], "enabled": m["enabled"], "tracker": m["tracker"]}
                for m in mods if m["kind"] == "tracker_extension" and (m["enabled"] or m["tracker"]["enabled"])]
        return {"ok": not any(i["level"] == "error" for i in issues), "game": game, "mode": mode,
                "patches": patches, "extensions": exts, "issues": issues, "skip_ruleset_patches": sorted(set(skip_rs)),
                "skip_prereq": skip_prereq}

    def _extension_health(self, enabled, mods, game):
        """Tracker-side problems that would make an enabled extension do nothing, plus available updates."""
        issues = []
        exts = [m for m in enabled if m["kind"] == "tracker_extension" and (not m["games"] or game in m["games"])]
        ini_path = self.p["tracker_ini"]
        if exts and os.path.exists(ini_path) and not trk.custom_code_enabled(ini_path):
            issues.append({"level": "warn", "mods": [m["id"] for m in exts],
                           "text": "The Tracker's \"Allow custom code to run\" is off, so no extension runs. Starting a game "
                                   "from the launcher turns it back on (or use the Tracker's gear, Extensions)."})
        for m in exts:
            if m.get("requires"):
                issues.append({"level": "info", "mods": [m["id"]], "text": f"{m['name']} needs {m['requires']} to do anything."})
        by_id = cat.by_id(self.catalog_path)
        for m in mods:
            if m["kind"] != "tracker_extension" or not (m["enabled"] or m["tracker"].get("enabled")):
                continue
            entry = by_id.get(m["id"]) or by_id.get(((self._load()["user"].get(m["id"]) or {}).get("catalog_id")) or "")
            if not entry or entry.get("bundled") or not entry.get("version"):
                continue
            have = self._installed_version(m)
            if have and _version_tuple(have) < _version_tuple(entry["version"]):
                issues.append({"level": "info", "mods": [m["id"]],
                               "text": f"{m['name']} {have} is installed; {entry['version']} is out. "
                                       "Get the new one from its page (or the download button) and drop it in the Mods folder."})
        return issues

    def _installed_version(self, m):
        """The version the extension's own Lua declares, for one added by the user or installed in the Tracker by hand."""
        if m["source"] == "user":
            return (self._load()["user"].get(m["id"]) or {}).get("meta", {}).get("version")
        if m["tracker"].get("installed_by_hand"):
            for k in m.get("keys") or []:
                p = os.path.join(self.p["tracker_ext"], k + ".lua")
                if os.path.exists(p):
                    return trk.lua_meta(p).get("version")
        return None

    def _byte_conflicts(self, active, rom, rinfo, clean_rom=None):
        issues = []
        try:
            clean = self._clean_bytes(rom, rinfo, clean_rom)
        except ModsError as e:
            return [{"level": "warn", "mods": [], "text": f"Couldn't check for overlapping patches: {e}"}]
        csha = _sha1(clean)
        effects = []
        if rinfo["status"] == "patched":
            base = romtools.roms.read_rom_bytes(rom)
            effects.append(({"id": "ruleset", "name": rinfo["patched"].get("patch_label", "the ROM's earlier patch")},
                            formats.Effect(formats.diff_ranges(clean, base), base, len(base))))
        for m in active:
            try:
                effects.append((m, self._effect(m, clean, csha)))
            except formats.PatchError as e:
                issues.append({"level": "error", "mods": [m["id"]], "text": f"{m['name']} doesn't apply to this ROM: {e}"})
        for i in range(len(effects)):
            for j in range(i + 1, len(effects)):
                (a, ea), (b, eb) = effects[i], effects[j]
                ov = formats.overlaps(ea, eb)
                diff = [o for o in ov if not o[2]]
                if diff:
                    n = sum(h - l for l, h, _ in diff)
                    issues.append({"level": "error", "mods": [x for x in (a["id"], b["id"]) if x != "ruleset"],
                                   "text": f"{a['name']} and {b['name']} change the same part of the ROM "
                                           f"({n:,} bytes from 0x{diff[0][0]:06X}) in different ways. Use only one."})
                elif ov:
                    issues.append({"level": "info", "mods": [a["id"], b["id"]],
                                   "text": f"{a['name']} and {b['name']} make some identical changes; that's fine."})
        return issues
