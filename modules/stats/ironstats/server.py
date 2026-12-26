"""Local HTTP server: the stream overlay page plus a small JSON API. Binds to 127.0.0.1 only.

GET  /                 overlay page (options: ?layout=card|bar  &bg=transparent  &scale=1.25  &next=0 (no Up next)
                       &pace=1 (a Pace line: ahead of or behind your fastest to the run's latest badge)
                       &progress=0 (no Progress strip; =badges or =level picks what it measures)  &cheer=0 (no
                       celebration of a big win)  &show=stream (the Stream recap card instead of the run, for an
                       ending scene)  &show=pb (the Personal bests card; &tag= &game= &ruleset= narrow it)
                       &show=splits (the Splits card; &vs=pb|best|sob|median picks what it compares with))
GET  /api/current      current run, attempt number, best for that game+mode, today's tally
GET  /api/stats        dashboard data (?game= &ruleset= &gen= &profile= &since=<unix>)
GET  /api/records      personal bests per game and ruleset (?game= &ruleset=)
GET  /api/recap        end-of-run card for an attempt (?id=<attempt id>; default: the latest finished attempt)
GET  /api/chart/<name>.svg   deathsByLocation | deathsByBadge | endedAfter as an SVG bar chart (same filters as /api/stats)
                            ?w=320 lays it out 320 wide (260-1200; default 500)
GET  /api/achievements every achievement, unlocked or not, with progress
GET  /api/replay       one attempt's timeline of moments (?id=<attempt id>; default: the latest attempt)
GET  /api/session      the latest stretch of play (no break over 2 hours), for the Stream recap card; null with none
GET  /api/pbcard       the Personal bests card (?show=pb): records of the game and mode played now (?game= &ruleset=
                       pin one) among the attempts with a tag (?tag=race) or all; 400 for a value over 60 characters
GET  /api/splits       the Splits card (?show=splits): the run against your PB run, best splits, sum of best and median
                       badge by badge, in the game and mode played now (?game= &ruleset= pin one); 400 like /api/pbcard
GET  /api/theme        {"css": {"--bg": ..., ...}} the launcher's colours, defaults if it has none
POST /api/live         JSON with fresher values for the current run (profile, n, lead, level, hp, maxHp, badges, location)
DELETE /api/live       forget pushed values
"""
import json, os, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

from . import achievements as _ach, compute, events as _events, logdata, replay as _replay, svgchart

DEFAULT_PORT = 47920
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overlay.html")

# The launcher's built-in palette (Launcher/ui/index.html :root); ui_theme.json overrides it when the user picks a look
THEME_DEFAULTS = {
    "--bg": "#14161b", "--panel": "#1c1f26", "--ink": "#e9e9ec", "--mute": "#959aa5", "--line": "#2e333d",
    "--soft": "#22262e", "--em": "#e8702a", "--em2": "#ff8a3d", "--red": "#ef5b55", "--gold": "#e0b84a",
    "--blue": "#6b9cf2", "--bar": "#0f1115",
}


class Stats:
    """The data API, usable without the server."""

    def __init__(self, log_path=logdata.DEFAULT_LOG, state_path=logdata.DEFAULT_STATE, theme_path=logdata.DEFAULT_THEME,
                 event_paths=None, resolve_profile=None, session_path=logdata.DEFAULT_SESSION):
        self.log = logdata.AttemptLog(log_path)
        # the trackers' event logs, for replays; resolve_profile: the launcher's attempts.resolve_profile, if given
        self.events = _events.EventLog(event_paths, resolve_profile or _events.resolve_profile)
        self.state_path = state_path
        self.theme_path = theme_path
        self.session_path = session_path
        self.live = None
        self._lock = threading.Lock()

    def rows(self):
        """The log's rows, with deaths the log lost put back from the event logs (events.reconcile)."""
        with self._lock:
            rows = list(self.log.load())
        try:
            return _events.reconcile(rows, self.events.by_attempt())
        except Exception:      # the event logs are extra: never lose the stats over them
            return rows

    def dashboard(self, **filters):
        return compute.dashboard(self.rows(), **filters)

    def current(self):
        rows = self.rows()
        cur = compute.current(rows, logdata.read_json(self.state_path), self.live)
        run = next((r for r in rows if cur["run"] and r.get("id") == cur["run"].get("id")), None)
        if run and self.live:
            run = {**run, **{k: v for k, v in cur["run"].items() if k in ("level", "badges", "playtime", "status")}}
        cur["newAchievements"] = _ach.new_for(rows, run) if run else []
        return cur

    def achievements(self):
        return _ach.achievements(self.rows())

    def fresh_rows(self):
        """rows(), with the run going now brought up to date from the pushed live values like current()."""
        rows, live = self.rows(), self.live or {}
        if live.get("profile") and live.get("n") is not None:
            fresh = {k: live[k] for k in ("level", "badges", "playtime", "status") if live.get(k) is not None}
            rows = [{**r, **fresh} if r.get("status") == "Running" and r.get("profile") == live["profile"]
                    and r.get("n") == live["n"] else r for r in rows]
        return rows

    def session(self):
        """The latest stretch of play for the overlay's Stream recap card (compute.stream_session)."""
        return compute.stream_session(self.fresh_rows())

    def live_session(self, now=None):
        """The overlay's Session card (?show=live): the stream session going now (the launcher's Start session), or
        the last one once it's ended, from the launcher's livesession.json (compute.live_session). None before the
        first session. {"state": "live" | "over", "session": ...}"""
        d = logdata.read_json(self.session_path)
        d = d if isinstance(d, dict) else {}
        cur = d.get("current") if isinstance(d.get("current"), dict) else None
        hist = [h for h in d.get("history") or [] if isinstance(h, dict)]
        sess = cur or (hist[-1] if hist else None)
        if not sess or not isinstance(sess.get("start"), (int, float)):
            return None
        return {"state": "live" if cur else "over", "session": compute.live_session(self.fresh_rows(), sess, now)}

    def pb_card(self, tag=None, game=None, ruleset=None):
        """The overlay's Personal bests card (compute.pb_card): the game and mode the overlay follows (current()'s
        run) unless game/ruleset pin one, only the attempts tagged `tag` when given."""
        rows = self.fresh_rows()
        run, _ = compute.pick_run(rows, logdata.read_json(self.state_path), self.live)
        return compute.pb_card(rows, run, tag=tag, game=game, ruleset=ruleset)

    def splits_card(self, game=None, ruleset=None):
        """The overlay's Splits card (compute.splits_card): the run the overlay follows against your PB run, best
        splits, sum of best and median, in the game and mode it's played in (game/ruleset pin one)."""
        rows = self.fresh_rows()
        run, _ = compute.pick_run(rows, logdata.read_json(self.state_path), self.live)
        return compute.splits_card(rows, run, game=game, ruleset=ruleset)

    def replay(self, rec_id=None):
        """The replay of an attempt; no id: the latest one. None for an unknown id."""
        rows = self.rows()
        if rec_id:
            rec = next((r for r in rows if r.get("id") == rec_id), None)
        else:
            rec = max(rows, key=lambda r: (r.get("lastSeen") or r.get("started") or 0, r.get("n") or 0), default=None)
        return _replay.replay(rec, self.events.for_attempt(rec["id"])) if rec else None

    def records(self, game=None, ruleset=None):
        return compute.records(self.rows(), game, ruleset)

    def recap(self, rec_id=None):
        return compute.recap(self.rows(), rec_id)

    CHARTS = {"deathsByLocation": "Deaths by location", "deathsByBadge": "Deaths by badge",
              "endedAfter": "Last big fight beaten"}

    def chart_svg(self, name, width=None, titled=True, **filters):
        """One of compute.charts() as an SVG bar chart; None for an unknown chart name. width: see svgchart.bars.
        titled=False: no title drawn in the picture (the launcher's Stats tab captions each chart itself)."""
        if name not in self.CHARTS:
            return None
        rows = compute.filter_rows(self.rows(), **filters)
        return svgchart.bars(compute.charts(rows)[name], self.CHARTS[name], width=width, show_title=titled)

    def set_live(self, data):
        self.live = dict(data) if data else None

    def theme(self):
        css = dict(THEME_DEFAULTS)
        t = logdata.read_json(self.theme_path) or {}
        for k, v in (t.get("css") or {}).items():
            if isinstance(k, str) and k.startswith("--") and isinstance(v, str):
                css[k] = v
        return {"css": css, "t": t.get("t")}


MAX_BODY = 64 * 1024          # live values are a few hundred bytes
PB_ARG_MAX = 60               # /api/pbcard's tag, game and ruleset (a tag is at most 24, a Custom setup's ruleset ~45)


def _filters(q):
    def one(k):
        v = q.get(k, [None])[0]
        return v or None
    f = {"game": one("game"), "ruleset": one("ruleset"), "profile": one("profile")}
    for k in ("gen", "since"):
        v = one(k)
        if v is not None:
            try:
                f[k] = int(v)
            except ValueError:
                pass
    return f


def make_handler(stats):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype="application/json"):
            if not isinstance(body, (bytes, bytearray)):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            u = urlparse(self.path)
            try:
                if u.path in ("/", "/overlay", "/overlay.html"):
                    with open(PAGE, "rb") as f:
                        return self.send(200, f.read(), "text/html")
                if u.path == "/api/current":
                    return self.send(200, stats.current())
                if u.path == "/api/stats":
                    return self.send(200, stats.dashboard(**_filters(parse_qs(u.query))))
                if u.path == "/api/records":
                    f = _filters(parse_qs(u.query))
                    return self.send(200, stats.records(f["game"], f["ruleset"]))
                if u.path == "/api/recap":
                    card = stats.recap(parse_qs(u.query).get("id", [None])[0])
                    return self.send(200, card) if card else self.send(404, {"error": "no such attempt"})
                if u.path.startswith("/api/chart/") and u.path.endswith(".svg"):
                    q = parse_qs(u.query)
                    w = (q.get("w") or [""])[0]   # a narrower layout, e.g. 320 for a phone (svgchart.bars)
                    width = int(w) if w.isdigit() and 260 <= int(w) <= 1200 else None
                    titled = (q.get("title") or ["1"])[0] != "0"   # ?title=0: the page captions it itself
                    svg = stats.chart_svg(u.path[len("/api/chart/"):-4], width=width, titled=titled, **_filters(q))
                    if svg is None:
                        return self.send(404, {"error": "unknown chart"})
                    return self.send(200, svg.encode("utf-8"), "image/svg+xml")
                if u.path == "/api/achievements":
                    return self.send(200, stats.achievements())
                if u.path == "/api/replay":
                    rp = stats.replay(parse_qs(u.query).get("id", [None])[0])
                    return self.send(200, rp) if rp else self.send(404, {"error": "no such attempt"})
                if u.path == "/api/theme":
                    return self.send(200, stats.theme())
                if u.path == "/api/session":
                    return self.send(200, stats.session())
                if u.path == "/api/livesession":
                    return self.send(200, stats.live_session() or {"state": "none", "session": None})
                if u.path == "/api/pbcard":
                    q = parse_qs(u.query)
                    tag, game, rs = (q.get(k, [""])[0].strip() or None for k in ("tag", "game", "ruleset"))
                    if any(v and (len(v) > PB_ARG_MAX or not v.isprintable()) for v in (tag, game, rs)):
                        return self.send(400, {"error": f"tag, game and ruleset are at most {PB_ARG_MAX} characters"})
                    if rs and not game:
                        return self.send(400, {"error": "ruleset needs a game"})
                    return self.send(200, stats.pb_card(tag, game, rs))
                if u.path == "/api/splits":
                    q = parse_qs(u.query)
                    game, rs = (q.get(k, [""])[0].strip() or None for k in ("game", "ruleset"))
                    if any(v and (len(v) > PB_ARG_MAX or not v.isprintable()) for v in (game, rs)):
                        return self.send(400, {"error": f"game and ruleset are at most {PB_ARG_MAX} characters"})
                    if rs and not game:
                        return self.send(400, {"error": "ruleset needs a game"})
                    return self.send(200, stats.splits_card(game, rs))
                return self.send(404, {"error": "not found"})
            except Exception as e:  # never kill the server over one bad request
                return self.send(500, {"error": str(e)})

        def drain(self):
            """Reads a refused request's body (up to MAX_BODY): answering over unread data makes Windows reset the
            connection, so the caller sees a dropped connection instead of the answer."""
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if 0 < n <= MAX_BODY:
                    self.rfile.read(n)
            except (ValueError, OSError):
                pass

        def do_POST(self):
            if urlparse(self.path).path != "/api/live":
                self.drain()
                return self.send(404, {"error": "not found"})
            # Requiring a JSON content type means a web page can't post here without a CORS preflight,
            # which this server never approves, so only local programs can push values.
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                self.drain()
                return self.send(415, {"error": "send Content-Type: application/json"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 <= n <= MAX_BODY:     # a negative length would block read() until the client hangs up
                    return self.send(413, {"error": f"body must be 0 to {MAX_BODY} bytes"})
                data = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(data, dict):
                    raise ValueError("expected a JSON object")
            except ValueError as e:
                return self.send(400, {"error": str(e)})
            stats.set_live(data)
            return self.send(200, {"ok": True})

        def do_DELETE(self):
            if urlparse(self.path).path != "/api/live":
                return self.send(404, {"error": "not found"})
            stats.set_live(None)
            return self.send(200, {"ok": True})

    return H


class OverlayHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows "reuse" lets two programs hold one port at once and either may get OBS's request: there a taken port is
    # refused, as it is everywhere else.
    allow_reuse_address = os.name != "nt"


class OverlayServer:
    """server = OverlayServer(); url = server.start(); ...; server.stop()"""

    def __init__(self, stats=None, port=DEFAULT_PORT, host="127.0.0.1"):
        self.stats = stats or Stats()
        self.host, self.port = host, port
        self.httpd = None
        self.thread = None

    def start(self):
        self.httpd = OverlayHTTPServer((self.host, self.port), make_handler(self.stats))
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="stats-overlay", daemon=True)
        self.thread.start()
        return self.url

    @property
    def url(self):
        return f"http://{self.host}:{self.port}/"

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
