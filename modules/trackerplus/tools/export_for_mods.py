r"""Writes the Tracker Plus extensions in modules/mods' bundled layout, ready for the mods owner to copy:

  python tools/export_for_mods.py <dest>        e.g. ..\mods\bundled\tracker   (then run mods' tools/index_bundled.py)

For each entry in catalog_entries.json: <dest>/<id>/files/<Key>.lua and <dest>/<id>/LICENSE (the app's MIT license).
Refuses to overwrite a folder that holds anything else.
"""
import json, os, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LICENSE = os.path.join(ROOT, "..", "..", "LICENSE")


def export(dest):
    with open(os.path.join(ROOT, "catalog_entries.json"), encoding="utf-8") as f:
        entries = json.load(f)["mods"]
    out = []
    for e in entries:
        key = e["extension"]["key"]
        target = os.path.join(dest, os.path.basename(e["bundle_dir"]))
        files = os.path.join(target, "files")
        if os.path.isdir(target):
            extra = set(os.listdir(target)) - {"files", "LICENSE"}
            extra |= set(os.listdir(files)) - {key + ".lua"} if os.path.isdir(files) else set()
            if extra:
                sys.exit(f"{target} holds other files ({', '.join(sorted(extra))}); not overwriting")
        os.makedirs(files, exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, "extensions", key + ".lua"), os.path.join(files, key + ".lua"))
        shutil.copyfile(LICENSE, os.path.join(target, "LICENSE"))
        out.append(target)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    for t in export(sys.argv[1]):
        print("wrote", t)
