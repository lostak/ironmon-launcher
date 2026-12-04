"""Command line: python -m romtools <command> ...   (run from modules\\romtools)

  identify <file> [...]            what each ROM is and whether it is clean (JSON)
  scan [<rom folder>]              identify every ROM and patch under ROM\\ (JSON)
  patch <rom> <patch> <out>        apply an .ips/.bps patch with all checks
  ready <game> <mode>              readiness of one ruleset (JSON); exit code 0 = ready
  ready-all                        one line per ruleset
"""
import json, os, sys

from . import roms, patching, ready as readiness


def _dump(x):
    print(json.dumps(x, indent=1, default=str))


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, args = argv[0], argv[1:]
    if cmd == "identify":
        _dump([roms.identify(p) for p in args])
    elif cmd == "scan":
        base = args[0] if args else os.path.join(readiness.ROOT, "ROM")
        out = {}
        for d in sorted(os.listdir(base)):
            full = os.path.join(base, d)
            if os.path.isdir(full):
                out[d] = {"roms": [{k: r.get(k) for k in ("path", "status", "name", "label", "problems")} for r in roms.find_roms(full)],
                          "patches": [{k: c.get(k) for k in ("path", "patch_id", "targets", "problems")} for c in patching.find_patches(full)]}
        _dump(out)
    elif cmd == "patch":
        try:
            _dump(patching.patch_rom(*args[:3]))
        except (patching.PatchError, OSError, ValueError) as e:
            print(f"Patch failed: {e}")
            return 1
    elif cmd == "ready":
        r = readiness.readiness(args[0], args[1])
        _dump(r)
        return 0 if r["ready"] else 1
    elif cmd == "ready-all":
        for r in readiness.all_readiness():
            print(f"{r['id']:24} {'READY' if r['ready'] else '-----'}  {r['summary']}")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
