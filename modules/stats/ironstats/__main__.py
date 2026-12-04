"""python -m ironstats serve [--port 47920] [--log PATH]      run the overlay server until Ctrl+C
python -m ironstats report [--game G] [--ruleset R] [--log PATH]   print dashboard JSON
python -m ironstats current [--log PATH]                         print the current-run JSON"""
import argparse, json, sys, time

from . import logdata
from .server import Stats, OverlayServer, DEFAULT_PORT


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ironstats")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("serve", "report", "current"):
        p = sub.add_parser(name)
        p.add_argument("--log", default=logdata.DEFAULT_LOG)
        p.add_argument("--state", default=logdata.DEFAULT_STATE)
        p.add_argument("--theme", default=logdata.DEFAULT_THEME)
        if name == "serve":
            p.add_argument("--port", type=int, default=DEFAULT_PORT)
        if name == "report":
            p.add_argument("--game")
            p.add_argument("--ruleset")
            p.add_argument("--gen", type=int)
    a = ap.parse_args(argv)
    s = Stats(a.log, a.state, a.theme)
    if a.cmd == "serve":
        srv = OverlayServer(s, port=a.port)
        print("Overlay:", srv.start())
        print("Add it to OBS as a Browser Source (add ?bg=transparent for no background, ?layout=bar for a strip).")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            srv.stop()
    elif a.cmd == "report":
        print(json.dumps(s.dashboard(game=a.game, ruleset=a.ruleset, gen=a.gen), indent=1, ensure_ascii=False))
    else:
        print(json.dumps(s.current(), indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
