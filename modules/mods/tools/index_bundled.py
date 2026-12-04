"""Rebuild bundled/index.json: the sha256 and size of every bundled file.

Run after adding or updating a bundled mod:  python tools\\index_bundled.py
The module checks bundled files against this index before installing them, and the tests check it is current.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BUNDLED = os.path.join(os.path.dirname(HERE), "bundled")


def build():
    index = {}
    for kind in sorted(os.listdir(BUNDLED)):
        kdir = os.path.join(BUNDLED, kind)
        if not os.path.isdir(kdir):
            continue
        for mod in sorted(os.listdir(kdir)):
            mdir = os.path.join(kdir, mod)
            files = []
            for root, _, names in os.walk(mdir):
                for n in names:
                    p = os.path.join(root, n)
                    rel = os.path.relpath(p, mdir).replace(os.sep, "/")
                    with open(p, "rb") as fh:
                        data = fh.read()
                    files.append({"path": rel, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
            index[f"{kind}/{mod}"] = sorted(files, key=lambda f: f["path"])
    return index


def main():
    index = build()
    with open(os.path.join(BUNDLED, "index.json"), "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=1)
        fh.write("\n")
    print(f"indexed {sum(len(v) for v in index.values())} files in {len(index)} bundled mods")


if __name__ == "__main__":
    sys.exit(main())
