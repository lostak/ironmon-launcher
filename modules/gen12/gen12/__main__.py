"""Command line for the Gen 1/2 module.  Run from modules/gen12:

  python -m gen12 watch <runtime_dir> [--ruleset kaizo] [--attempt N]   print events as the bridge writes snapshots
  python -m gen12 rules <gen 1|2> <ruleset>                              print the rule text
  python -m gen12 recipe <game> <ruleset>                                show the settings files and steps for a seed
  python -m gen12 make-seed <game> <ruleset> <rom> <out.gbc> [--java J] [--jar ZX] [--work DIR] [--gen1-patched]
  python -m gen12 detect <rom>                                           which game a ROM is
  python -m gen12 selftest                                               run the test suite
"""
import argparse, json, os, shutil, sys, time

from . import ROOT, detect_file, rules, settings, Session


def _default_jar():
    return os.path.abspath(os.path.join(ROOT, "..", "..", "Randomizer", "PokeRandoZX.jar"))


def _default_java():
    return shutil.which("java") or "java"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gen12", description="Gen 1/2 Ironmon tracking module")
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("watch")
    w.add_argument("runtime_dir")
    w.add_argument("--ruleset", default="kaizo")
    w.add_argument("--attempt", type=int)
    w.add_argument("--interval", type=float, default=0.25)
    r = sub.add_parser("rules")
    r.add_argument("gen", type=int, choices=[1, 2])
    r.add_argument("ruleset")
    rc = sub.add_parser("recipe")
    rc.add_argument("game")
    rc.add_argument("ruleset")
    ms = sub.add_parser("make-seed")
    ms.add_argument("game")
    ms.add_argument("ruleset")
    ms.add_argument("rom")
    ms.add_argument("out")
    ms.add_argument("--java", default=None)
    ms.add_argument("--jar", default=None)
    ms.add_argument("--work", default=None)
    ms.add_argument("--gen1-patched", action="store_true")
    d = sub.add_parser("detect")
    d.add_argument("rom")
    sub.add_parser("selftest")
    a = ap.parse_args(argv)

    if a.cmd == "watch":
        s = Session(a.runtime_dir, ruleset=a.ruleset, attempt=a.attempt)
        print(f"Watching {a.runtime_dir} (Ctrl+C to stop)")
        while True:
            for ev in s.poll():
                brief = {k: v for k, v in ev.items() if k not in ("t", "game", "gen", "ruleset", "attempt", "summary")}
                print(ev["type"], json.dumps(brief, ensure_ascii=False)[:300])
            for req in s.requests():
                print("request", req)
            time.sleep(a.interval)
    elif a.cmd == "rules":
        r = rules.ruleset(a.gen, a.ruleset)
        print(f"{r['name']} (Gen {a.gen}){'' if r['official'] else ' [unofficial]'}: {r['summary']}")
        if r["status_note"]:
            print("Note:", r["status_note"])
        for x in r["rules"]:
            print(f"- {x['title']}: {x['text']}")
    elif a.cmd == "recipe":
        r = settings.recipe(a.game, a.ruleset)
        if r is None:
            print("No seed recipe for that game and ruleset.")
            return 1
        print(json.dumps(r, indent=1))
    elif a.cmd == "make-seed":
        work = a.work or os.path.join(ROOT, "runtime", "seedwork")
        out = settings.make_seed(a.game, a.ruleset, a.rom, a.out, a.java or _default_java(), a.jar or _default_jar(),
                                 work, gen1_patched=a.gen1_patched)
        print(out)
    elif a.cmd == "detect":
        print(detect_file(a.rom) or "unknown")
    elif a.cmd == "selftest":
        import unittest
        suite = unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests"), top_level_dir=os.path.join(ROOT, "tests"))
        res = unittest.TextTestRunner(verbosity=1).run(suite)
        return 0 if res.wasSuccessful() else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
