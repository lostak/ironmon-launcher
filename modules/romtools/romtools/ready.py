""""Is this game + ruleset ready to play, and what's missing?"

readiness(game, mode) -> {
  "id": "emerald-kaizo", "ready": bool, "summary": "one line for the UI",
  "rom": <identify() result of the ROM that would be used, or None>,
  "items": [{"id", "label", "state", "detail", "fix"}],
}
state is one of:
  "ok"       present and verified
  "missing"  the owner has to supply or fix something (blocks "ready")
  "auto"     the app will build it (e.g. the 60% Source ROM, a patched ROM); does not block
  "warn"     works, but worth showing (unofficial ruleset, adapted strings...)
  "error"    cannot be done at all (unsupported combination); blocks "ready"
Read-only: never writes, never downloads.
"""
import hashlib, json, os, shutil

from . import roms as ident, patching


def _read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
GEN12 = _load_json(os.path.join(_DATA, "gen12_recipes.json"))
GEN3_FOLDERS = {"ruby": "Ruby", "sapphire": "Sapphire", "emerald": "Emerald", "firered": "FireRed", "leafgreen": "LeafGreen"}
JAVA_FALLBACKS = [r"C:\Program Files\Eclipse Adoptium", r"C:\Program Files\Java"]


def _item(id, label, state, detail="", fix=""):
    return {"id": id, "label": label, "state": state, "detail": detail, "fix": fix}


def _paths(root):
    return {"rom": os.path.join(root, "ROM"), "jar": os.path.join(root, "Randomizer", "PokeRandoZX.jar"),
            "manifest": os.path.join(root, "modules", "rulesets", "manifest.json"),
            "tracker": os.path.join(root, "Ironmon-Tracker", "Ironmon-Tracker.lua"),
            "bizhawk": os.path.join(root, "BizHawk", "EmuHawk.exe")}


def find_java():
    j = shutil.which("java")
    if j:
        return j
    for base in JAVA_FALLBACKS:
        if os.path.isdir(base):
            for d in sorted(os.listdir(base), reverse=True):
                p = os.path.join(base, d, "bin", "java.exe")
                if os.path.exists(p):
                    return p
    return None


def _load_manifest(path):
    try:
        return _load_json(path)
    except (OSError, ValueError):
        return None


def _pick_rom(folder, game, versions=None):
    roms = ident.find_roms(folder, game)
    good = [r for r in roms if r["status"] == "clean" and (versions is None or r["version"] in versions)]
    return (good[0] if good else None), roms


def _rom_item(game_name, folder, game, versions, rel_folder):
    rom, seen = _pick_rom(folder, game, versions)
    if rom:
        return rom, _item("rom", f"{game_name} ROM", "ok", f"{os.path.basename(rom['path'])}: {rom['name']} (verified clean)")
    fix = f"Put an unmodified English {game_name} ROM (.gba/.gb/.gbc or a .zip) in {rel_folder}."
    if not seen:
        return None, _item("rom", f"{game_name} ROM", "missing", "No ROM found.", fix)
    worst = seen[0]
    why = " ".join(worst["problems"]) or worst["status"]
    if worst["status"] == "clean":   # clean but an unsupported version
        why = f"{os.path.basename(worst['path'])} is v{worst['label']}, which this ruleset doesn't support."
    elif worst["status"] == "patched":
        why = f"{os.path.basename(worst['path'])} is already patched; a clean ROM is needed as the starting point."
    else:
        why = f"{os.path.basename(worst['path'])}: {why}"
    return None, _item("rom", f"{game_name} ROM", "missing", why, fix)


def _patch_item(patch_id, rom, folder, rel_folder, required=True):
    entry = next(p for p in patching.REGISTRY if p["id"] == patch_id)
    alts = [patch_id] + [p["id"] for p in patching.REGISTRY if p.get("alternative_to") == patch_id]
    found = [c for c in patching.find_patches(folder) if c["patch_id"] in alts]
    label = f"{entry['label']} patch"
    fix = f"Get it from {entry['page']} and put the file in {rel_folder}."
    if rom is None:
        if found:
            return _item(f"patch:{patch_id}", label, "warn",
                         f"{len(found)} candidate file(s); they can be checked once the ROM is there.")
        return _item(f"patch:{patch_id}", label, "missing" if required else "warn", "No patch file found.", fix)
    fits = []
    for c in found:
        if c["format"] == "bps":
            if c.get("source_crc32") == rom["crc32"]:
                fits.append(c)
        elif any(t["game"] == rom["game"] and t["version"] == rom["version"] for t in c["targets"]):
            fits.append(c)
    if fits:
        c = fits[0]
        note = f" ({'; '.join(c['problems'])})" if c["problems"] else ""
        return _item(f"patch:{patch_id}", label, "ok", f"{os.path.basename(c['path'])} fits {rom['name']}{note}")
    if found:
        names = ", ".join(os.path.basename(c["path"]) for c in found)
        return _item(f"patch:{patch_id}", label, "missing" if required else "warn",
                     f"Found {names}, but none fits {rom['name']} (wrong game or version).", fix)
    return _item(f"patch:{patch_id}", label, "missing" if required else "warn", "No patch file found.", fix)


def _common_items(P, java_needed=True):
    items = []
    if java_needed:      # the Original (vanilla) ruleset plays the clean ROM: no randomizer, so no Java
        java = find_java()
        items.append(_item("java", "Java", "ok" if java else "missing", java or "Java not found.",
                           "" if java else "Install a 64-bit Java (e.g. Temurin JRE)."))
        items.append(_item("randomizer", "Randomizer ZX", "ok" if os.path.exists(P["jar"]) else "missing",
                           P["jar"] if os.path.exists(P["jar"]) else "PokeRandoZX.jar not found.",
                           "" if os.path.exists(P["jar"]) else "Put PokeRandoZX.jar (ZX 4.6.x) in the Randomizer folder."))
    items.append(_item("emulator", "BizHawk", "ok" if os.path.exists(P["bizhawk"]) else "missing",
                       P["bizhawk"] if os.path.exists(P["bizhawk"]) else "EmuHawk.exe not found.",
                       "" if os.path.exists(P["bizhawk"]) else "Install BizHawk 2.10 in the BizHawk folder."))
    return items


def readiness(game, mode, root=ROOT):
    P = _paths(root)
    rid = f"{game}-{mode}"
    items, rom = [], None
    if game in GEN3_FOLDERS:
        m = _load_manifest(P["manifest"])
        if m is None:
            items.append(_item("rulesets", "Ruleset data", "error", "modules\\rulesets\\manifest.json is missing or unreadable."))
            return _done(rid, items, None)
        rs = next((r for r in m["rulesets"] if r["id"] == rid), None)
        if rs is None:
            items.append(_item("ruleset", "Ruleset", "error", f"No ruleset called {rid}."))
            return _done(rid, items, None)
        if rs["status"] == "unsupported":
            items.append(_item("ruleset", rs["name"], "error", " ".join(rs["notes"])))
            return _done(rid, items, None)
        if rs["status"] in ("adapted", "unofficial"):
            items.append(_item("ruleset", rs["name"], "warn", " ".join(rs["notes"][:2])))
        g = m["games"][game]
        folder = os.path.join(P["rom"], GEN3_FOLDERS[game])
        rel = f"ROM\\{GEN3_FOLDERS[game]}\\"
        rom, it = _rom_item(g["name"], folder, game, g["rom_versions"], rel)
        items.append(it)
        for st in rs["steps"]:
            if st["kind"] == "patch":
                pid = st["patch"]
                items.append(_patch_item(pid, rom, folder, rel))
            elif st["once_per_rom"]:
                items.append(_item("source_rom", "60% Source ROM", "auto", "Built automatically from the ROM (only once)."))
        for f in sorted({st["settings"] for st in rs["steps"] if st["kind"] == "randomize"}):
            p = os.path.join(os.path.dirname(P["manifest"]), f)
            sha = next((v["sha256"] for v in m["settings_files"].values() if v["file"] == f), None)
            ok = os.path.exists(p) and hashlib.sha256(_read_bytes(p)).hexdigest() == sha
            items.append(_item(f"settings:{os.path.basename(f)}", f"Settings {os.path.basename(f)}", "ok" if ok else "missing",
                               "verified" if ok else "missing or changed", "" if ok else "Rebuild with modules\\rulesets\\tools\\build.py."))
        items += _common_items(P, java_needed=not rs.get("vanilla"))
        items.append(_item("tracker", "Ironmon Tracker", "ok" if os.path.exists(P["tracker"]) else "missing",
                           P["tracker"] if os.path.exists(P["tracker"]) else "Ironmon-Tracker.lua not found.",
                           "" if os.path.exists(P["tracker"]) else "Install the Ironmon Tracker in the Ironmon-Tracker folder."))
        return _done(rid, items, rom)

    if game in GEN12["games"]:
        g = GEN12["games"][game]
        if mode not in GEN12["modes"]:
            items.append(_item("ruleset", f"{g['name']} {mode}", "error", f"{mode} isn't a Gen 1/2 ruleset."))
            return _done(rid, items, None)
        vanilla = mode == "original"    # the unmodified game: clean ROM only
        if g.get("unofficial") and not vanilla:
            items.append(_item("ruleset", f"{g['name']} {mode.title()}", "warn", g["note"]))
        folder = os.path.join(P["rom"], g["folder"])
        rel = f"ROM\\{g['folder']}\\"
        rom, it = _rom_item(g["name"], folder, game, None, rel)
        items.append(it)
        if g.get("required_patch") and not vanilla:
            items.append(_patch_item(g["required_patch"], rom, folder, rel))
            items.append(_item("patched_rom", "Patched ROM", "auto", "Built automatically from the ROM and patch (only once)."))
        if g.get("optional_patch") and not vanilla:
            p = _patch_item(g["optional_patch"], rom, folder, rel, required=False)
            if p["state"] == "ok":
                items.append(p)
        if mode in g.get("prereq_modes", []) and not vanilla:
            items.append(_item("source_rom", "60% Source ROM", "auto", "Built automatically (only once)."))
        items += _common_items(P, java_needed=not vanilla)
        return _done(rid, items, rom)

    items.append(_item("game", game, "error", "Unknown game."))
    return _done(rid, items, None)


def _done(rid, items, rom):
    blocking = [i for i in items if i["state"] in ("missing", "error")]
    if not blocking:
        summary = "Ready to play."
    elif any(i["state"] == "error" for i in blocking):
        summary = next(i["detail"] for i in blocking if i["state"] == "error")
    else:
        summary = "Missing: " + ", ".join(i["label"] for i in blocking) + "."
    return {"id": rid, "ready": not blocking, "summary": summary, "rom": rom, "items": items}


def all_readiness(root=ROOT):
    """Readiness for every game and mode the tools know about."""
    out = []
    m = _load_manifest(_paths(root)["manifest"])
    if m:
        for r in m["rulesets"]:
            out.append(readiness(r["game"], r["mode"], root))
    for g in GEN12["games"]:
        for mode in GEN12["modes"]:
            out.append(readiness(g, mode, root))
    return out
