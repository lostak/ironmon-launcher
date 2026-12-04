"""Stats dashboard and the OBS overlay, from modules/stats (ironstats). Optional: the app works without it."""
import os
import sys

from . import core

_stats = None
_overlay = None


def stats():
    global _stats
    if _stats is None:
        try:
            path = os.path.join(core.ROOT, "modules", "stats")
            if path not in sys.path:
                sys.path.insert(0, path)
            import ironstats
            _stats = ironstats.Stats()
        except Exception:
            _stats = False
    return _stats or None


def dashboard(filters):
    s = stats()
    if not s:
        return None
    allowed = {k: v for k, v in filters.items() if k in ("game", "ruleset", "gen", "profile", "since") and v}
    if "gen" in allowed:
        allowed["gen"] = int(allowed["gen"])
    return s.dashboard(**allowed)


def overlay_status():
    url = None
    if _overlay:
        try:
            url = _overlay.url
        except Exception:
            url = "http://127.0.0.1:47920/"
    return {"available": stats() is not None, "on": bool(_overlay), "url": url}


def set_overlay(on):
    global _overlay
    s = stats()
    if not s:
        return overlay_status()
    if on and not _overlay:
        import ironstats
        srv = ironstats.OverlayServer(s)
        srv.start()
        _overlay = srv
    elif not on and _overlay:
        try:
            _overlay.stop()
        finally:
            _overlay = None
    return overlay_status()
