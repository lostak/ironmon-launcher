"""Ironmon stats: dashboard data from the launcher's attempts log, plus a local stream overlay.

    import ironstats
    s = ironstats.Stats()                 # reads Launcher/data/attempts.json (read-only)
    s.dashboard(game="emerald", ruleset="kaizo")
    s.current()
    srv = ironstats.OverlayServer(s); url = srv.start()   # http://127.0.0.1:47920/
"""
from . import compute, logdata, svgchart
from .server import Stats, OverlayServer, DEFAULT_PORT

__version__ = "1.1.0"
