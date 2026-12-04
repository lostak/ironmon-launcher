"""Local HTTP server: the stream overlay page plus a small JSON API. Binds to 127.0.0.1 only.

GET  /                 overlay page (options: ?layout=card|bar  &bg=transparent  &scale=1.25)
GET  /api/current      current run, attempt number, best for that game+mode, today's tally
GET  /api/stats        dashboard data (?game= &ruleset= &gen= &profile= &since=<unix>)
GET  /api/records      personal bests per game and ruleset (?game= &ruleset=)
GET  /api/recap        end-of-run card for an attempt (?id=<attempt id>; default: the latest finished attempt)
GET  /api/chart/<name>.svg   deathsByLocation | deathsByBadge | endedAfter as an SVG bar chart (same filters as /api/stats)
GET  /api/theme        {"css": {"--bg": ..., ...}} the launcher's colours, defaults if it has none
POST /api/live         JSON with fresher values for the current run (profile, n, lead, level, hp, maxHp, badges, location)
DELETE /api/live       forget pushed values
"""
import json, os, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

from . import compute, logdata, svgchart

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

    def __init__(self, log_path=logdata.DEFAULT_LOG, state_path=logdata.DEFAULT_STATE, theme_path=logdata.DEFAULT_THEME):
        self.log = logdata.AttemptLog(log_path)
        self.state_path = state_path
        self.theme_path = theme_path
        self.live = None
        self._lock = threading.Lock()

    def rows(self):
        with self._lock:
            return list(self.log.load())

    def dashboard(self, **filters):
        return compute.dashboard(self.rows(), **filters)

    def current(self):
        return compute.current(self.rows(), logdata.read_json(self.state_path), self.live)

    def records(self, game=None, ruleset=None):
        return compute.records(self.rows(), game, ruleset)

    def recap(self, rec_id=None):
        return compute.recap(self.rows(), rec_id)

    CHARTS = {"deathsByLocation": "Deaths by location", "deathsByBadge": "Deaths by badge",
              "endedAfter": "Last big fight beaten"}

    def chart_svg(self, name, **filters):
        """One of compute.charts() as an SVG bar chart; None for an unknown chart name."""
        if name not in self.CHARTS:
            return None
        rows = compute.filter_rows(self.rows(), **filters)
        return svgchart.bars(compute.charts(rows)[name], self.CHARTS[name])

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
                    svg = stats.chart_svg(u.path[len("/api/chart/"):-4], **_filters(parse_qs(u.query)))
                    if svg is None:
                        return self.send(404, {"error": "unknown chart"})
                    return self.send(200, svg.encode("utf-8"), "image/svg+xml")
                if u.path == "/api/theme":
                    return self.send(200, stats.theme())
                return self.send(404, {"error": "not found"})
            except Exception as e:  # never kill the server over one bad request
                return self.send(500, {"error": str(e)})

        def do_POST(self):
            if urlparse(self.path).path != "/api/live":
                return self.send(404, {"error": "not found"})
            # Requiring a JSON content type means a web page can't post here without a CORS preflight,
            # which this server never approves, so only local programs can push values.
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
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


class OverlayServer:
    """server = OverlayServer(); url = server.start(); ...; server.stop()"""

    def __init__(self, stats=None, port=DEFAULT_PORT, host="127.0.0.1"):
        self.stats = stats or Stats()
        self.host, self.port = host, port
        self.httpd = None
        self.thread = None

    def start(self):
        self.httpd = ThreadingHTTPServer((self.host, self.port), make_handler(self.stats))
        self.httpd.daemon_threads = True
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
