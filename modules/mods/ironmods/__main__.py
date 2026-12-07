"""Command line: python -m ironmods <command>   (run from modules\\mods)

  list [game]                     every mod and its state
  add <file> [...]                add mod files
  scan                            import files dropped in the Mods folder
  on <id> [...] / off <id> [...]  enable / disable
  order <id> [...]                set ROM patch apply order
  target <id> <game> [version]    say which game a patch is for
  check <game> [mode] [rom]       conflicts and ruleset fit
  summary <game> [mode]           one line: what's on, and the first problem
  presets <game> [mode]           the one-click mod sets for that game
  preset <id> <game> [mode] [off] turn a preset on (or off)
  make-faster-ruby <ruby rom> [faster sapphire ips]   port Faster Sapphire to Ruby v1.1 (experimental)
  make-port <id> <rom> [source ips]   faster_ruby_port or faster_leafgreen_port (experimental)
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
        elif cmd == "summary":
            r = lib.summary(args[0], args[1] if len(args) > 1 else None)
            print(r["text"])
            if r["first_problem"]:
                print(f"! {r['first_problem']}  ({r['errors']} errors, {r['warnings']} warnings)")
            return 1 if r["errors"] else 0
        elif cmd == "presets":
            for p in lib.presets(args[0], args[1] if len(args) > 1 else None):
                flag = "ON " if p["on"] else "   "
                names = [m["name"] + ("" if m["available"] else " (download)") for m in p["mods"]]
                print(f"{flag} {p['id']:14} {p['name']}: {', '.join(names) or '(nothing for this game)'}")
        elif cmd == "preset":
            on = not (len(args) > 2 and args[-1] == "off")
            rest = [a for a in args[1:] if a != "off"]
            r = lib.apply_preset(args[0], rest[0], rest[1] if len(rest) > 1 else None, on=on)
            print(lib.summary(rest[0], rest[1] if len(rest) > 1 else None)["text"])
            for m in r.get("missing") or []:
                if m.get("make"):
                    print(f"  make first: {m['name']}. {m['make']['text']}")
                    continue
                page = (m.get("get_it") or {}).get("release_page") or ""
                print(f"  download first: {m['name']}  {page}".rstrip())
        elif cmd in ("make-faster-ruby", "make-port"):
            if cmd == "make-faster-ruby":
                args = ["faster_ruby_port"] + args
            m = lib.make_port(args[0], args[1], args[2] if len(args) > 2 else None)["added"][0]
            print("added", m["id"], "-", m["name"], *m.get("problems", []))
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
