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
            _stats = ironstats.Stats()   # its log leaves archived attempts out, like the Attempt log (QA Q18)
        except Exception:
            _stats = False
    return _stats or None


def compute():
    """ironstats.compute (the one place the stats math lives: Log tab, Stats tab and overlay agree), or None."""
    if not stats():
        return None
    from ironstats import compute as c
    return c


def dashboard(filters):
    s = stats()
    if not s:
        return None
    allowed = {k: v for k, v in filters.items() if k in ("game", "ruleset", "gen", "profile", "since") and v}
    if "gen" in allowed:
        allowed["gen"] = int(allowed["gen"])
    return _name_runs(s.dashboard(**allowed))


def _name_runs(obj):
    """ironstats knows profiles, not parallel runs: an extra run's entries say which run they are
    ("Kaizo · Run 4K2Q"), so three Emerald Kaizo runs don't look identical (QA Q18)."""
    if isinstance(obj, list):
        for x in obj:
            _name_runs(x)
    elif isinstance(obj, dict):
        pid = obj.get("profile")
        custom = isinstance(pid, str) and "-custom" in pid   # Custom: by its setup, main run too
        if isinstance(pid, str) and ("@" in pid or custom) and isinstance(obj.get("rulesetName"), str)                 and "·" not in obj["rulesetName"]:
            try:
                from . import catalog
                game, rs = catalog.split_profile(pid)
                label = core.run_label(game, rs)
                if custom and label.startswith("Main · "):
                    label = label[len("Main · "):]
                if not (custom and label == "Main run"):
                    obj["rulesetName"] += " · " + label
            except Exception:
                core.note_error("statslink._name_runs")
        for v in obj.values():
            if isinstance(v, (list, dict)):
                _name_runs(v)
    return obj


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
        try:
            srv.start()
        except OSError as e:   # its port is taken: said in plain words, never "Something went wrong" (Dec 26 2026)
            core._log(f"overlay: port {srv.port} can't be opened: {e}")
            return dict(overlay_status(), error=f"The overlay can't start: another program on this PC is using its address (port {srv.port}). "
                                                "Close that program, or a second launcher, then turn it on again.")
        _overlay = srv
    elif not on and _overlay:
        try:
            _overlay.stop()
        finally:
            _overlay = None
    return overlay_status()


# ---------------------------------------------------------------- personal bests, death recap, charts (ideas #1 #2 #8)
def current():
    s = stats()
    return _name_runs(s.current()) if s else None


def records(game=None, ruleset=None):
    s = stats()
    return _name_runs(s.records(game=game or None, ruleset=ruleset or None)) if s else None


def recap(rec_id=None):
    s = stats()
    if not s:
        return None
    try:
        return _name_runs(s.recap(rec_id or None))
    except (KeyError, ValueError):
        return None


def achievements():
    """modules/stats achievements(): 26 of them, worked out from the attempt log (None without the module)."""
    s = stats()
    if not s or not hasattr(s, "achievements"):
        return None
    return _name_runs(s.achievements())


def replay(rec_id=None):
    """modules/stats replay(): one attempt as a timeline of moments. None for an unknown id or no module."""
    s = stats()
    if not s or not hasattr(s, "replay"):
        return None
    try:
        return _name_runs(s.replay(rec_id or None))
    except (KeyError, ValueError):
        return None


def chart_svg(name, filters):
    s = stats()
    if not s:
        return None
    allowed = {k: v for k, v in filters.items() if k in ("game", "ruleset", "gen", "profile", "since") and v}
    if "gen" in allowed:
        allowed["gen"] = int(allowed["gen"])
    w = str(filters.get("w") or "")
    if w.isdigit() and 260 <= int(w) <= 1200:  # the Stats tab on a phone asks for a narrow layout (?w=320)
        allowed["width"] = int(w)
    if str(filters.get("title") or "") == "0":   # the Stats tab captions each chart itself: no second title inside
        allowed["titled"] = False
    return s.chart_svg(name, **allowed)
