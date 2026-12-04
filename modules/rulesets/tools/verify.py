"""Self-test the app can run at startup: every settings file in manifest.json exists, matches its
sha256, decodes with the installed randomizer's layout, and still says what the rules require.
Optional: --rom <path> <game id> checks a ROM's header against the manifest.
Exit code 0 = all good. Prints one line per problem.
"""
import hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import zxsettings as zx, build


def _read(path, mode="r", **kw):
    with open(path, mode, **kw) as f:
        return f.read()


def _jload(path, **kw):
    with open(path, **kw) as f:
        return json.load(f)


def _jdump(obj, path, mode="w", indent=None, **kw):
    with open(path, mode, **kw) as f:
        json.dump(obj, f, indent=indent)

def check_rom(path, game):
    g = _jload(os.path.join(ROOT, "manifest.json"), encoding="utf-8")["games"][game]
    with open(path, "rb") as fh:
        fh.seek(0xAC); code = fh.read(4).decode("ascii", "replace"); fh.seek(0xBC); ver = fh.read(1)[0]
    ok = code == g["rom_code"] and ver in g["rom_versions"]
    return ok, f"{os.path.basename(path)}: code {code} version {ver} -> {'OK' if ok else 'not a supported ' + g['name'] + ' ROM'}"

def main():
    m = _jload(os.path.join(ROOT, "manifest.json"), encoding="utf-8")
    bad = []
    for key, f in m["settings_files"].items():
        p = os.path.join(ROOT, f["file"])
        if not os.path.exists(p): bad.append(f"missing {f['file']}"); continue
        if hashlib.sha256(_read(p, "rb")).hexdigest() != f["sha256"]: bad.append(f"changed {f['file']}")
        try:
            d = zx.decode(zx.read_rnqs(p))
            bad += [f"{f['file']}: {c['field']} is {c['actual']}, rule {c['rule']} needs {c['expected']}"
                    for c in build.run_checks(key, d, key.split('_', 1)[1]) if not c["ok"]]
        except zx.SettingsError as e:
            bad.append(f"{f['file']}: {e}")
    if "--rom" in sys.argv:
        i = sys.argv.index("--rom"); ok, msg = check_rom(sys.argv[i + 1], sys.argv[i + 2]); print(msg)
        if not ok: bad.append(msg)
    for b in bad: print(b)
    print("OK" if not bad else f"{len(bad)} problem(s)")
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    main()
