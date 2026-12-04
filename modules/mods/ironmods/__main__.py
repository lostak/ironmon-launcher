"""Command line: python -m ironmods <command>   (run from modules\\mods)

  list [game]                     every mod and its state
  add <file> [...]                add mod files
  scan                            import files dropped in the Mods folder
  on <id> [...] / off <id> [...]  enable / disable
  order <id> [...]                set ROM patch apply order
  target <id> <game> [version]    say which game a patch is for
  check <game> [mode] [rom]       conflicts and ruleset fit
  build <game> <mode> <rom>       write the modded ROM, print its path
  sync                            push extension changes to the tracker
  remove <id>                     remove a mod you added
"""
import json
import sys

from . import Library, ModsError, build_rom


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    lib = Library()
    cmd, args = argv[0], argv[1:]
    try:
        if cmd == "list":
            for m in lib.list(game=args[0] if args else None):
                flag = "ON " if m["enabled"] else "off"
                where = "" if m["available"] else "  (not downloaded)"
                order = f"#{m['order']} " if m["order"] else ""
                print(f"{flag} {order}{m['id']:28} {m['kind']:17} {m['name']} [{m['category_label']}]{where}")
                for p in m["problems"]:
                    print(f"      ! {p}")
        elif cmd == "add":
            for f in args:
                for m in lib.add_file(f)["added"]:
                    print("added", m.get("id"), "-", m.get("name"), *m.get("problems", []))
        elif cmd == "scan":
            print(json.dumps(lib.scan(), indent=1, default=str))
        elif cmd in ("on", "off"):
            print(json.dumps(lib.set_enabled_many({i: cmd == "on" for i in args}), indent=1))
        elif cmd == "order":
            print(lib.set_order(args))
        elif cmd == "target":
            print(lib.set_target(args[0], args[1], int(args[2]) if len(args) > 2 else None)["target"])
        elif cmd == "check":
            r = lib.check(args[0], args[1] if len(args) > 1 else None, rom=args[2] if len(args) > 2 else None)
            print(json.dumps(r, indent=1))
            return 0 if r["ok"] else 1
        elif cmd == "build":
            r = build_rom(lib, args[0], args[1], args[2])
            print(json.dumps({k: r[k] for k in ("rom", "changed", "cached", "applied", "skip_ruleset_patches")}, indent=1))
        elif cmd == "sync":
            print(json.dumps(lib.sync_tracker(), indent=1))
        elif cmd == "remove":
            print(lib.remove(args[0]))
        else:
            print(__doc__)
            return 2
    except ModsError as e:
        print("error:", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
