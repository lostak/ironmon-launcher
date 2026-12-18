"""Local web server for the launcher window (127.0.0.1 only)."""
import json
import os
import threading
import time
import traceback
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote

from . import attempts, backup, bootguard, catalog, core, statslink

PORT = int(os.environ.get("IRONMON_PORT") or 47913)
UI_DIR = os.path.join(core.LAUNCHER, "ui")


def code_build():
    """A short id of the launcher's code as it is on disk now: the page and every Python file of the app."""
    import hashlib
    h = hashlib.sha1()
    app_dir = os.path.dirname(os.path.abspath(__file__))
    for path in [os.path.join(UI_DIR, "index.html")] + sorted(
            os.path.join(app_dir, f) for f in os.listdir(app_dir) if f.endswith(".py")):
        try:
            st = os.stat(path)
            h.update(f"{os.path.basename(path)}:{st.st_size}:{int(st.st_mtime)};".encode())
        except OSError:
            pass
    return h.hexdigest()[:10]


# QA U1: the page is the one this server started with, not whatever is on disk now. A newer page against an older
# server called routes it didn't have yet (404s, broken charts). BUILD names this pair; /api/ping also says when the
# files on disk have moved on (an update waiting for a restart).
BUILD = code_build()
try:
    UI_HTML = core.read_bytes(os.path.join(UI_DIR, "index.html")).replace(b"__LAUNCHER_BUILD__", BUILD.encode())
except OSError:
    UI_HTML = b"<!DOCTYPE html><p>The launcher's page (ui/index.html) is missing. Reinstall the launcher.</p>"
_disk_build = {"t": 0.0, "id": BUILD}


def disk_build():
    if time.time() - _disk_build["t"] > 20:
        _disk_build.update(t=time.time(), id=code_build())
    return _disk_build["id"]
last_ping = [time.time()]
HTTPD = [None]
job = {"running": False, "message": "", "error": None, "result": None, "pct": None, "id": 0}
job_lock = threading.Lock()



# ---------------------------------------------------------------- one navigation bar
# In the all-in-one window the page's own header is hidden and the window's tab bar has the page's tabs
# (Play, Attempt log, Stats, Mods, Help). The window asks for a tab here; the page waits on /api/nav and
# switches at once, and reports back which tab it shows (it can also change tabs itself, e.g. a ? link).
NAV = {"seq": 0, "want": None, "current": "play", "pick": None}  # pick: a tab for the window to switch to
# The Ironmon window (host.py) is running: a page docked in it follows its tab bar even when it was opened without
# ?embedded (2026-12-08: a second start of the launcher opened a plain page and the window docked that one)
HOSTED = {"on": False}
_nav_cond = threading.Condition()


# What's picked on the Play tab right now (the page reports every change). The Rules panel shows this, unless a game
# was launched after the pick, in which case it shows the game being played (QA R1: "accurate for whatever you click").
SELECTION = {"game": None, "ruleset": None, "t": 0.0}
CAPTURE = {"until": 0.0}  # the Controls panel is waiting for a key: the launcher's own hotkeys stand down


def capturing():
    return time.time() < CAPTURE["until"]


# A text box on the page has the keyboard (the page says so on every focus change, and every 30 s while you type): the
# window's own single keys (the Rules key, fullscreen) stand down so they don't fire while you type (pc-setup#44).
# A page that went away mid-word doesn't silence them for long.
TYPING = {"on": False, "t": 0.0}
TYPING_FOR = 120


def typing(now=None):
    return bool(TYPING["on"]) and (now or time.time()) - TYPING["t"] < TYPING_FOR



def bizhawk_hotkeys():
    """BizHawk's own hotkeys ({name: key}) so the Controls panel can warn about a key both would use."""
    try:
        with open(os.path.join(core.BIZHAWK, "config.ini"), encoding="utf-8-sig") as f:
            return json.load(f).get("HotkeyBindings") or {}
    except (OSError, ValueError):
        return {}


def bindings_view(b=None):
    from . import bindings
    b = b or bindings.load()
    return {"bindings": b, "defaults": bindings.defaults(), "catalog": bindings.catalog_for_ui(),
            "conflicts": bindings.conflicts(b, bizhawk_hotkeys()), "describe": bindings.describe(b)}

def live_rows():
    """The attempts as the stats module (and so the overlay) sees them, the run going now with its live values: the
    Session panel, its recap and the overlay's Session card count the same. The log's views without the module."""
    attempts.ingest()
    s = statslink.stats()
    if s:
        try:
            return s.fresh_rows()
        except Exception:
            core.note_error("server.live_rows")
    return attempts.safe_views(attempts.load())


class BadRequest(ValueError):
    """A request with a clear problem; its message is shown as is (a 400)."""


def save_replay_card(rec_id, png):
    """The replay share card the page drew (a PNG data URL) saved as data/runs/<run> #<n> replay.png."""
    import base64
    db = attempts.load()
    rec = db["attempts"].get(rec_id)
    if not rec:
        raise BadRequest("There's no attempt with that id.")
    head = "data:image/png;base64,"
    if not png.startswith(head) or len(png) > 8_000_000:
        raise BadRequest("That isn't a PNG picture.")
    try:
        data = base64.b64decode(png[len(head):], validate=True)
    except ValueError:
        raise BadRequest("That isn't a PNG picture.")
    if not data.startswith(b"\x89PNG"):
        raise BadRequest("That isn't a PNG picture.")
    stem = catalog.file_stem(*catalog.split_profile(rec["profile"]))
    path = core.run_file(stem, rec["n"], "replay.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "wb") as f:   # not core.write_atomic: that marks a cache file (.ok) too
        f.write(data)
    os.replace(path + ".tmp", path)
    return {"path": path, "folder": os.path.dirname(path)}


def game_and_ruleset(b, run=True):
    """The request's game and ruleset (with its run, "rs@run", when `run`), checked before anything starts
    (QA round 16: an unknown game used to start a launch that then died on a KeyError)."""
    game, rs = b.get("game"), b.get("ruleset")
    if not game:
        raise BadRequest("Pick a game first (the request has no game).")
    if game not in catalog.GAME:
        raise BadRequest(f"There's no game called '{game}'.")
    if not rs:
        raise BadRequest(f"Pick a ruleset for {catalog.GAME[game]['name']} first (the request has no ruleset).")
    base = catalog.base_ruleset(str(rs))
    if not catalog.ruleset(game, base):
        raise BadRequest(f"{catalog.GAME[game]['name']} has no ruleset called '{rs}'.")
    return game, (catalog.with_run(base, b.get("run") or None) if run else base)


def rules_target():
    """(game, ruleset) the Rules panel should show: the newer of the Play tab's pick and the last launch."""
    last = core.state().get("last") or {}
    if SELECTION["game"] and SELECTION["ruleset"] and SELECTION["t"] >= float(last.get("t") or 0):
        return SELECTION["game"], SELECTION["ruleset"]
    # run included ("kaizoplus@r4k2q"): rulebook shows that run's variant's rules
    return last.get("game"), (catalog.with_run(last["ruleset"], last.get("run")) if last.get("ruleset") else None)


def request_tab(name):
    with _nav_cond:
        NAV["seq"] += 1
        NAV["want"] = name
        NAV["current"] = name
        _nav_cond.notify_all()


def current_tab():
    return NAV["current"]


def take_pick():
    """A window tab asked for over HTTP (POST /api/nav {"pick": "game"}): used by QA and screenshot checks."""
    k, NAV["pick"] = NAV["pick"], None
    return k


def wait_nav(seq, timeout=20):
    with _nav_cond:
        _nav_cond.wait_for(lambda: NAV["seq"] != seq, timeout=timeout)
        return {"seq": NAV["seq"], "want": NAV["want"]}


def mods_post(action, b):
    """POST /api/mods/<action>: changes from the Mods tab. Returns (status, body)."""
    lib = core.mods_lib()
    if not lib:
        return 404, {"error": "The mods module isn't installed (modules/mods)."}
    import ironmods
    for key, kind, label in (("changes", dict, "an object of mod id -> on/off"), ("ids", list, "a list of mod ids")):
        if key in b and b[key] is not None and not isinstance(b[key], kind):
            return 400, {"error": f"'{key}' should be {label}."}
    try:
        if action == "enable":
            changes = {str(k): bool(v) for k, v in (b.get("changes") or {}).items()}
            return 200, lib.set_enabled_many(changes)
        if action == "order":
            return 200, {"ok": True, "result": lib.set_order([str(i) for i in b.get("ids") or []])}
        if action == "add":
            import base64
            data = base64.b64decode(b.get("data") or "", validate=True)
            if not data or len(data) > 64 * 1024 * 1024:
                return 400, {"error": "Pick a mod file up to 64 MB."}
            return 200, lib.add_bytes(os.path.basename(str(b.get("name") or "mod")), data)
        if action == "remove":
            return 200, {"ok": True, "result": lib.remove(str(b.get("id")))}
        if action == "target":
            return 200, {"ok": True, "result": lib.set_target(str(b.get("id")), b.get("game"), b.get("version"))}
        if action == "sync":
            return 200, lib.sync_tracker()
        if action == "preset":  # {id, game, mode, on}: turn a preset's mods on (or its mods off)
            if not hasattr(lib, "apply_preset"):
                return 400, {"error": "This mods module has no presets."}
            game = str(b.get("game") or "")
            if game not in catalog.GAME:
                return 400, {"error": "Pick a game first."}
            return 200, lib.apply_preset(str(b["id"]), game, b.get("mode") or None, on=bool(b.get("on", True)))
        if action == "getcmd":
            from . import getmod
            return getmod.open_terminal(b.get("id"))
        if action == "make":  # a mod made on this computer from files the player has (modules/mods INTEGRATION.md)
            if str(b.get("id")) != "faster_ruby_port" or not hasattr(lib, "make_faster_ruby"):
                return 400, {"error": "That mod can't be made here."}
            rom = core.find_rom("ruby")
            if not rom or not rom["ok"]:
                return 400, {"error": f"Put your clean Ruby v1.1 ROM in {core.game_folder('ruby')} first."}
            res = lib.make_faster_ruby(core.raw_rom(rom["path"], "Ruby"))
            return 200, {"ok": True, "result": res}
    except ironmods.ModsError as e:
        return 400, {"error": str(e)}
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        core.note_error(f"server mods {action}")
        return 400, {"error": f"That didn't work: {e}"}
    return 404, {"error": "unknown action"}


DOCS_DIR = os.path.join(core.ROOT, "docs")


def help_page(page_id):
    """Markdown of one help page, by its id in docs/index.json (nothing outside docs/pages is reachable)."""
    try:
        with open(os.path.join(DOCS_DIR, "index.json"), encoding="utf-8") as f:
            pages = json.load(f).get("pages") or {}
    except (OSError, ValueError):
        return None
    info = pages.get(page_id)
    if not info:
        return None
    root = os.path.realpath(os.path.join(DOCS_DIR, "pages"))
    path = os.path.realpath(os.path.join(DOCS_DIR, info.get("file") or ""))
    if os.path.commonpath([root, path]) != root or not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return f.read()

def apply_update(progress):
    from . import updater
    try:
        return updater.apply(progress)
    except updater.UpdateError as e:
        raise core.LaunchError(str(e))


def start_job(fn, *args):
    with job_lock:
        if job["running"]:
            return False
        job.update(running=True, message="Starting", error=None, result=None, pct=None, id=job["id"] + 1)

    def progress(msg, pct=None):   # pct: 0-100 when the job knows how far it is (an update's download)
        job["message"] = msg
        job["pct"] = pct

    def run():
        try:
            job["result"] = fn(*args, progress=progress)
        except core.LaunchError as e:
            job["error"] = str(e)
        except Exception as e:  # show anything unexpected instead of failing silently
            job["error"] = f"Unexpected error: {e}"
            traceback.print_exc()
        finally:
            job["running"] = False
    threading.Thread(target=run, daemon=True).start()
    return True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        if not isinstance(body, (bytes, str)):
            body = json.dumps(body)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def host_ok(self):
        """Blocks DNS-rebinding: only answer requests addressed to this machine's loopback."""
        host = (self.headers.get("Host") or "").lower()
        return host in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def drain(self, limit=1 << 20):
        try:
            n = min(int(self.headers.get("Content-Length") or 0), limit)
            if n > 0:
                self.rfile.read(n)
        except (ValueError, OSError):
            pass

    def post_ok(self):
        """Blocks other websites from driving the launcher: JSON only, and from our own page."""
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        origin = self.headers.get("Origin")
        if ctype != "application/json":
            return 415
        if origin and origin not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return 403
        return None

    def do_GET(self):
        if not self.host_ok():
            return self.send(403, {"error": "forbidden"})
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        last_ping[0] = time.time()
        try:
            if u.path in ("/", "/index.html"):
                return self.send(200, UI_HTML, "text/html; charset=utf-8")
            if u.path == "/api/stats":
                db = attempts.ingest()
                d = statslink.dashboard(q)
                if d is not None:  # the Stats tab says how many archived attempts it leaves out, like the log does
                    try:
                        d["archivedCount"] = attempts.archived_count(db, *(q.get(k) for k in ("game", "ruleset",
                                                                                            "gen", "profile")))
                    except ValueError:
                        d["archivedCount"] = 0
                return self.send(200 if d is not None else 404, d or {"error": "stats module not found"})
            if u.path == "/api/stream":
                from . import stream
                return self.send(200, stream.status())
            if u.path == "/api/update":  # installed version, the newest release, and whether it can be applied
                from . import updater
                return self.send(200, updater.status())
            if u.path == "/api/share/code":  # the settings code for a game + ruleset (+ run)
                from . import share
                game, rs = game_and_ruleset(q)
                return self.send(200, {"code": share.make_code(game, rs)})
            if u.path == "/api/now":  # the run on screen, its new PBs, and the last run to end (for the recap card)
                attempts.ingest()
                cur = statslink.current()
                return self.send(200 if cur is not None else 404, cur or {"error": "stats module not found"})
            if u.path == "/api/achievements":  # modules/stats: every achievement, with progress
                attempts.ingest()
                d = statslink.achievements()
                return self.send(200 if d is not None else 404, d or {"error": "stats module not found"})
            if u.path == "/api/replay":  # ?id= one attempt as a timeline (modules/stats); no id: the latest
                attempts.ingest()
                d = statslink.replay(q.get("id"))
                return self.send(200 if d else 404, d or {"error": "No replay for that attempt."})
            if u.path == "/api/records":
                attempts.ingest()   # a badge earned a moment ago counts (the Play tab asks as a run's line redraws)
                d = statslink.records(q.get("game"), q.get("ruleset"))
                if d is None:
                    return self.send(404, {"error": "stats module not found"})
                return self.send(200, {"records": d})
            if u.path == "/api/recap":  # the death recap card's data; ?id= or the latest finished attempt
                d = statslink.recap(q.get("id"))
                return self.send(200 if d else 404, d or {"error": "No finished attempt with that id."})
            if u.path.startswith("/api/chart/") and u.path.endswith(".svg"):
                svg = statslink.chart_svg(u.path[len("/api/chart/"):-4], q)
                if svg is None:
                    return self.send(404, {"error": "no such chart"})
                return self.send(200, svg, "image/svg+xml; charset=utf-8")
            if u.path == "/api/overlay":
                return self.send(200, statslink.overlay_status())
            if u.path == "/api/theme":
                return self.send(200, core.ui_theme() or {})
            if u.path == "/api/ping":
                # the page loaded: a just-installed update works (cheap after the first time). Only a page of this
                # build counts: after Restart now the old page (separate window) keeps pinging until it reloads, and
                # that mustn't pass the new version's trial for it.
                if q.get("build") == BUILD:
                    bootguard.confirm()
                return self.send(200, {"ok": True, "build": BUILD, "updateWaiting": disk_build() != BUILD})
            if u.path == "/api/games":
                core.fix_last_run()
                return self.send(200, {
                    "games": core.game_status(), "generations": catalog.GENERATIONS,
                    "last": core.state().get("last"), "bizhawkRunning": core.bizhawk_running(),
                    "runs": core.list_runs(),
                    "romsFolder": core.ROMS, "backup": backup.status(), "links": {"gist": catalog.GIST_URL, "rules": catalog.RULES_URL,
                                                        "superKaizo": catalog.SUPER_KAIZO_URL},
                })
            if u.path == "/api/setup":  # the Getting started card (core.setup_checks)
                return self.send(200, core.setup_checks())
            if u.path == "/api/setup/check":  # the Setup check dialog: every tool, ROM and data item (core.setup_report)
                return self.send(200, core.setup_report())
            if u.path == "/api/backups":  # the Backups dialog: where they go and every copy of the log to put back
                points = [{k: v for k, v in p.items() if k != "_path"} for p in backup.restore_points()]  # ids, no paths
                return self.send(200, dict(backup.status(), current=backup.count(attempts.load()), points=points))
            if u.path == "/api/backup/download":  # a backup zip made now, to keep somewhere else
                data = backup.download_zip()
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition",
                                 f'attachment; filename="ironmon-backup-{time.strftime("%Y-%m-%d")}.zip"')
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return self.wfile.write(data)
            if u.path == "/api/runs":
                return self.send(200, {"runs": core.list_runs(q.get("game") or None, q.get("ruleset") or None,
                                                              q.get("archived") == "1")})
            if u.path == "/api/log":
                return self.send(200, attempts.summary(q.get("game"), q.get("ruleset"), q.get("gen"), q.get("archived") == "1",
                                                            q.get("profile") or None, q.get("status") or None,
                                                            q.get("q") or None, q.get("ended") or None,
                                                            q.get("starter") or None, q.get("tag") or None))
            if u.path == "/api/nav":
                try:
                    seq = int(q.get("seq", "-1"))
                except ValueError:
                    seq = -1
                return self.send(200, wait_nav(seq) if seq >= 0 else {"seq": NAV["seq"], "want": None,
                                                                         "hosted": HOSTED["on"]})
            if u.path == "/api/mods/doc":
                # a bundled mod's own notes (a local .md listed as its info_url), shown inside its details dropdown
                lib = core.mods_lib()
                m = next((x for x in (lib.list() if lib else []) if x.get("id") == q.get("id")), None)
                path = os.path.realpath(str((m or {}).get("info_url") or ""))
                root = os.path.realpath(core.ROOT)
                try:
                    inside = os.path.commonpath([path.lower(), root.lower()]) == root.lower()
                except ValueError:
                    inside = False
                if not m or not inside or not path.lower().endswith(".md") or not os.path.isfile(path):
                    return self.send(404, {"error": "no notes"})
                with open(path, encoding="utf-8", errors="replace") as f:
                    return self.send(200, {"text": f.read(200000)})
            if u.path == "/api/mods/summary":  # the line under Start on the Play tab: "5 mods on: a, b, c and 2 more."
                lib = core.mods_lib()
                if not lib or not hasattr(lib, "summary") or q.get("game") not in catalog.GAME:
                    return self.send(200, {"text": "", "errors": 0, "warnings": 0, "first_problem": ""})
                try:
                    return self.send(200, lib.summary(q["game"], q.get("mode") or None))
                except Exception:
                    core.note_error("server mods summary")
                    return self.send(200, {"text": "", "errors": 0, "warnings": 0, "first_problem": ""})
            if u.path == "/api/mods":
                lib = core.mods_lib()
                if not lib:
                    return self.send(404, {"error": "The mods module isn't installed (modules/mods)."})
                game, mode = q.get("game") or (core.state().get("last") or {}).get("game"), q.get("mode") or None
                if game not in catalog.GAME:  # no game picked yet: the first one with a ROM
                    game = next((g["id"] for g in catalog.GAMES if core.find_rom(g["id"])), catalog.GAMES[0]["id"])
                from . import getmod
                try:
                    dl_notes = getmod.check_downloads(lib, lib.list())
                except Exception as e:
                    dl_notes = [{"file": "downloads", "error": f"couldn't be checked: {e}"}]
                scan = lib.scan()
                if dl_notes:
                    scan.setdefault("errors", []).extend(dl_notes)
                try:  # one-click mod sets (modules/mods data/presets.json); an older mods module has none
                    presets = lib.presets(game, mode) if hasattr(lib, "presets") else []
                except Exception:
                    core.note_error("server mods presets")
                    presets = []
                mods = lib.list(game=game)
                ids = {m.get("id") for m in mods}
                need = {(m.get("make") or {}).get("from_mod") for m in mods} - ids - {None}
                if need:  # a mod made here from another game's mod (Faster Ruby from Faster Sapphire): send that one too,
                    # so its card can offer the source's download buttons
                    for m in lib.list():
                        if m.get("id") in need:
                            m["only_as_source"] = True
                            mods.append(m)
                return self.send(200, {"mods": mods, "check": lib.check(game, mode), "scan": scan,
                                       "presets": presets, "game": game, "mode": mode,
                                       "folder": os.path.join(core.ROOT, "Mods"), "bizhawkRunning": core.bizhawk_running()})
            if u.path == "/api/whatsnew":  # the "New since you last played" card (app/whatsnew.py)
                from . import whatsnew
                return self.send(200, {"entries": whatsnew.unseen()})
            if u.path == "/api/session":  # the play timer and today's goal
                from . import session
                return self.send(200, session.status(attempts.safe_views(attempts.load())))
            if u.path == "/api/session/recap":  # ?day=YYYY-MM-DD: one day's play (Play tab, Day recap); default today
                from . import session   # ?period=month&key=YYYY-MM or ?period=year&key=YYYY: the Month and Year views
                try:
                    if (q.get("period") or "day") != "day":
                        return self.send(200, session.period_recap(attempts.safe_views(attempts.ingest()), q["period"],
                                                                   q.get("key") or None, compute=statslink.compute()))
                    return self.send(200, session.day_recap(attempts.safe_views(attempts.ingest()), q.get("day") or None,
                                                            compute=statslink.compute()))
                except ValueError as e:
                    raise BadRequest(str(e))
            if u.path == "/api/livesession":  # the stream session going now and the kept ones (Play tab, Session)
                from . import livesession
                return self.send(200, livesession.status(live_rows(), statslink.compute()))
            if u.path == "/api/livesession/recap":  # ?id= a session's recap (default: the latest kept one)
                from . import livesession
                try:
                    return self.send(200, livesession.recap(live_rows(), q.get("id") or None, statslink.compute()))
                except ValueError as e:
                    raise BadRequest(str(e))
            if u.path == "/api/vod" and q.get("session"):  # ?session=&lead=: chapters for a stream session
                from . import livesession, vod
                sess = livesession.find(q["session"])
                if not sess:
                    raise BadRequest("There's no session with that id.")
                lead = q.get("lead") or vod.DEFAULT_LEAD
                try:
                    if int(lead) not in vod.LEADS:
                        raise ValueError
                except (TypeError, ValueError):
                    raise BadRequest(f"lead must be one of {', '.join(map(str, vod.LEADS))} seconds.")
                return self.send(200, vod.session_chapters(attempts.safe_views(attempts.ingest()), sess, lead,
                                                           statslink.compute()))
            if u.path == "/api/vod":  # ?stream=&live=&lead=: YouTube chapters for a stream (Day recap, VOD timestamps)
                from . import stream, vod
                try:
                    return self.send(200, vod.chapters(attempts.safe_views(attempts.ingest()), q.get("stream"),
                                                       q.get("live"), q.get("lead") or vod.DEFAULT_LEAD,
                                                       stream.on_times(), statslink.compute()))
                except ValueError as e:
                    raise BadRequest(str(e))
            if u.path == "/api/bindings":  # the Controls panel: the player's keys and controller buttons
                return self.send(200, bindings_view())
            if u.path == "/api/tags":  # ?id= an attempt's tags and the tags to offer (Play tab, Run over card)
                return self.send(200, attempts.tags_info(q.get("id") or None))
            if u.path == "/api/notes/previous":  # ?id= the notes of the last attempt before it, for the Play tab
                return self.send(200, attempts.previous_notes(q.get("id") or "") or {})
            if u.path == "/api/heatmap":  # attempts by weekday and hour (Stats tab)
                attempts.ingest()
                return self.send(200, attempts.heatmap())
            if u.path == "/api/board":  # the friend leaderboard (app/board.py): everyone's best per game and ruleset
                from . import board
                attempts.ingest()
                return self.send(200, board.board())
            if u.path == "/api/discord":  # Discord Rich Presence: on/off, the Application ID, connected or not
                from . import discord
                return self.send(200, discord.status())
            if u.path == "/api/picks":  # the player's 3 favorites and 1 nemesis, and the Gen 1-3 species for the picker
                from . import picks as favpicks
                return self.send(200, favpicks.status())
            if u.path == "/api/dex/current":  # the game the Pokedex opens on (the one being played or last played)
                from . import dex
                return self.send(200, {"game": dex.current_game()})
            if u.path == "/api/dex":  # one Gen 3 game's original data, read from the player's own clean ROM (dex.py)
                from . import dex
                return self.send(200, dex.data(q.get("game") or dex.current_game()))
            if u.path == "/api/hacks":  # ROM hacks (Unbound, Radical Red...): folders, what each needs, attempts
                from . import hacks
                return self.send(200, hacks.status())
            if u.path == "/api/variants":  # a ruleset's variants (Kaizo Ironmon+ Touring / Minus) and this run's pick
                from . import variants
                game, rs = q.get("game"), q.get("ruleset") or ""
                if game not in catalog.GAME or catalog.base_ruleset(rs) not in catalog.RULESET_INFO:
                    raise BadRequest("Pick a game and ruleset first.")
                return self.send(200, variants.status(game, catalog.with_run(rs, q.get("run") or None)))
            if u.path == "/api/custom":  # the Custom ruleset's options, this run's picks and the presets
                from . import customrules
                game = q.get("game")
                if game not in catalog.GAME:
                    raise BadRequest(f"There's no game called '{game}'." if game else "Pick a game first.")
                rs = catalog.with_run("custom", q.get("run") or None)
                picks = customrules.picks_for(game, rs)
                return self.send(200, {"options": customrules.options(game), "picks": picks,
                                       "summary": customrules.summary(game, picks),
                                       "setup": customrules.setup_for(game, rs),
                                       "presets": customrules.presets(game)})
            if u.path == "/api/rules":
                from . import rulebook
                cur_game, cur_mode = rules_target()
                game, mode = q.get("game") or cur_game, q.get("mode") or cur_mode
                if q.get("game") and q["game"] not in catalog.GAME:
                    return self.send(404, {"rules": [], "error": f"There's no game called {q['game']!r}."})
                if game not in catalog.GAME or not mode:
                    return self.send(200, {"rules": [], "error": "Pick a game and ruleset first."})
                return self.send(200, rulebook.rules(game, mode))
            if u.path == "/api/help":
                path = os.path.join(DOCS_DIR, "index.json")
                if not os.path.isfile(path):
                    return self.send(404, {"error": "help not installed"})
                return self.send(200, core.read_bytes(path), "application/json; charset=utf-8")
            if u.path.startswith("/api/help/page/"):
                text = help_page(unquote(u.path[len("/api/help/page/"):]))
                return self.send(200 if text is not None else 404, {"text": text})
            if u.path.startswith("/assets/"):
                name = os.path.basename(unquote(u.path[len("/assets/"):]))
                path = os.path.join(core.LAUNCHER, "assets", name)
                if not os.path.isfile(path):
                    return self.send(404, {"error": "not found"})
                ctype = {"png": "image/png", "ico": "image/x-icon", "svg": "image/svg+xml"}.get(name.rsplit(".", 1)[-1].lower(), "application/octet-stream")
                return self.send(200, core.read_bytes(path), ctype)
            if u.path.startswith("/runs/"):
                name = os.path.basename(unquote(u.path[len("/runs/"):]))
                path = os.path.join(core.RUNS, name)
                if not os.path.isfile(path):
                    return self.send(404, {"error": "not found"})
                ctype = "image/png" if name.lower().endswith(".png") else "text/plain; charset=utf-8"
                return self.send(200, core.read_bytes(path), ctype)
            if u.path.startswith("/api/recap/"):
                text = attempts.recap(unquote(u.path[len("/api/recap/"):]))
                return self.send(200 if text else 404, {"text": text})
            if u.path == "/api/job":
                return self.send(200, {**job, "bizhawkRunning": core.bizhawk_running()})
            if u.path == "/api/export.csv":  # the Log tab's filters (game, ruleset, gen, profile, archived, status,
                # the search box q, ended, starter and tag) apply
                f = {k: q.get(k) or None for k in ("game", "ruleset", "gen", "profile", "status", "q", "ended",
                                                   "starter", "tag")}
                f["archived"] = q.get("archived") == "1"
                data = attempts.export_csv(**f).encode("utf-8-sig")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", f'attachment; filename="{attempts.export_name(**f)}"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                return self.wfile.write(data)
            self.send(404, {"error": "not found"})
        except Exception as e:
            self.fail(e)

    def fail(self, e):
        """A request that broke: bad input (a missing or wrong-typed field) is a friendly 400, anything else a 500.
        Both are logged to data/launcher.log, never shown as raw Python text (QA round 13)."""
        bad_input = isinstance(e, (KeyError, ValueError, TypeError, AttributeError, json.JSONDecodeError))
        if isinstance(e, ConnectionError):
            return  # the page closed or reloaded mid-reply: nothing broke, nothing to log
        if isinstance(e, BadRequest):
            try:
                return self.send(400, {"error": str(e)})
            except OSError:
                return
        core.note_error(f"server {self.command} {urlparse(self.path).path}")
        try:
            if bad_input:
                what = f" (missing {e.args[0]!r})" if isinstance(e, KeyError) and e.args else ""
                return self.send(400, {"error": f"That request is missing something or has a wrong value{what}."})
            return self.send(500, {"error": "Something went wrong in the launcher. Details are in data\\launcher.log."})
        except OSError:
            pass  # the page went away mid-reply

    def do_POST(self):
        # every refusal reads the body first: replying over unread data makes Windows reset the connection (#25)
        if not self.host_ok():
            self.drain()
            return self.send(403, {"error": "forbidden"})
        bad = self.post_ok()
        if bad:
            self.drain()
            return self.send(bad, {"error": "forbidden"})
        u = urlparse(self.path)
        last_ping[0] = time.time()
        try:
            b = self.body()
            if u.path == "/api/hacks/launch":  # {id, new}: a ROM hack, played as it is (no randomizer, no Tracker)
                from . import hacks
                if not isinstance(b.get("id"), str) or not b["id"]:
                    return self.send(400, {"error": "Which hack?"})
                ok = start_job(hacks.launch, b["id"], bool(b.get("new")))
                return self.send(200 if ok else 409, {"started": ok})
            if u.path == "/api/launch":
                game, rs = game_and_ruleset(b)  # an extra run: "<ruleset>@<run id>"
                ok = start_job(core.launch, game, rs, bool(b.get("newSeed")))
                return self.send(200 if ok else 409, {"started": ok})
            if u.path in ("/api/runs/new", "/api/runs/archive", "/api/runs/restore", "/api/runs/rename"):
                try:
                    if u.path.endswith("/new"):
                        game, rs = game_and_ruleset(b, run=False)
                        return self.send(200, core.new_run(game, rs, b.get("name")))
                    if u.path.endswith("/archive"):
                        res = core.archive_run(str(b["id"]))
                        attempts.archive_run_attempts(core.run_profile(str(b["id"])))
                        return self.send(200, res)
                    if u.path.endswith("/restore"):
                        res = core.restore_run(str(b["id"]))
                        attempts.restore_run_attempts(core.run_profile(str(b["id"])))
                        return self.send(200, res)
                    return self.send(200, core.rename_run(str(b["id"]), b.get("name")))
                except core.LaunchError as e:
                    return self.send(409, {"error": str(e)})
                except KeyError as e:
                    return self.send(400, {"error": f"The request has no {e.args[0] if e.args else 'value'}."})
            if u.path == "/api/reset-attempts":
                try:
                    return self.send(200, core.reset_attempts(*game_and_ruleset(b)))
                except core.LaunchError as e:
                    return self.send(409, {"error": str(e)})
            if u.path == "/api/overlay":
                return self.send(200, statslink.set_overlay(bool(b.get("on"))))
            if u.path == "/api/close-bizhawk":
                return self.send(200, {"closed": core.close_bizhawk()})
            if u.path == "/api/open":
                path = os.path.realpath(b.get("path") or "")

                def inside(root):
                    root = os.path.realpath(root)
                    try:
                        return os.path.commonpath([path.lower(), root.lower()]) == root.lower()
                    except ValueError:
                        return False
                if not any(inside(r) for r in (core.ROOT, backup.DEST)) or not os.path.exists(path):
                    return self.send(400, {"error": "Can only open folders inside the Ironmon folder"})
                if os.path.isdir(path):
                    os.startfile(path)
                else:  # never run a file: show it in Explorer instead
                    import subprocess
                    subprocess.Popen(["explorer", "/select,", path])
                return self.send(200, {"ok": True})
            if u.path == "/api/open-url":
                # Web links open in the owner's default browser (ShellExecute), never in the docked Edge page.
                # post_ok() already limits this to the launcher's own page.
                url = str(b.get("url") or "")
                p = urlparse(url)
                if p.scheme not in ("http", "https") or not p.netloc or len(url) > 2048 or any(ord(c) < 33 for c in url) or '"' in url:
                    return self.send(400, {"error": "Not a web link"})
                os.startfile(url)
                return self.send(200, {"ok": True})
            if u.path in ("/api/share/seed", "/api/share/inspect", "/api/share/import"):
                import base64
                from . import share
                data = None
                if b.get("file"):
                    try:
                        data = base64.b64decode(str(b["file"]).split(",")[-1])
                    except ValueError:
                        raise BadRequest("That file couldn't be read.")
                try:
                    if u.path.endswith("/seed"):
                        game, rs = game_and_ruleset(b)
                        out = share.export_seed(game, rs)
                        return self.send(200, dict(out, folder=os.path.dirname(out["path"])))
                    if u.path.endswith("/inspect"):
                        return self.send(200, share.inspect(b.get("code"), data))
                    return self.send(200, share.import_share(b.get("code"), data))
                except (share.ShareError, core.LaunchError) as e:
                    raise BadRequest(str(e))
            if u.path == "/api/update/restart":   # Restart now: hand off to the version on disk (app/restart.py)
                from . import restart
                why = restart.why_not(core.bizhawk_running(), job["running"])
                if why:
                    return self.send(409, {"error": why})
                restart.request()
                return self.send(200, {"restarting": True, "hosted": HOSTED["on"]})
            if u.path in ("/api/update/check", "/api/update/apply", "/api/update/rollback", "/api/update/dismiss"):
                from . import updater
                if u.path.endswith("/check"):
                    return self.send(200, updater.check(force=True))
                if u.path.endswith("/dismiss"):   # hide the "went back by itself" note
                    return self.send(200, updater.dismiss())
                if u.path.endswith("/apply"):
                    if not start_job(apply_update):
                        return self.send(409, {"error": "Something else is running. Try again in a moment."})
                    return self.send(200, {"ok": True})
                try:
                    return self.send(200, dict(updater.rollback(), status=updater.status()))
                except updater.UpdateError as e:
                    raise BadRequest(str(e))
            if u.path == "/api/stream":  # {on}: stream mode (overlay, hidden paths, OBS text files)
                from . import stream
                return self.send(200, stream.set_on(bool(b.get("on"))))
            if u.path == "/api/note":  # a quick note on the attempt being played (or {id})
                rec_id = b.get("id") or attempts.running_attempt()
                if not rec_id:
                    raise BadRequest("There's no run going to add a note to.")
                try:
                    rec = attempts.add_note(rec_id, b.get("text"))
                except ValueError as e:
                    raise BadRequest(str(e))
                if not rec:
                    raise BadRequest("That attempt isn't in the log.")
                return self.send(200, {"ok": True, "attempt": rec["id"], "notes": rec["notes"]})
            if u.path == "/api/tag":  # {add} and/or {remove}: a tag on the attempt being played (or {id})
                rec_id = b.get("id") or attempts.running_attempt()
                if not rec_id:
                    raise BadRequest("There's no run going to tag.")
                try:
                    rec = attempts.retag(rec_id, b.get("add"), b.get("remove"))
                except ValueError as e:
                    raise BadRequest(str(e))
                if not rec:
                    raise BadRequest("That attempt isn't in the log.")
                return self.send(200, {"ok": True, "attempt": rec["id"], "tags": rec["tags"]})
            if u.path == "/api/whatsnew/seen":  # {id}: the card was closed
                from . import whatsnew
                return self.send(200, whatsnew.mark_seen(str(b.get("id") or "")))
            if u.path == "/api/livesession":  # {action: start|end|discard|break|back|snooze|update, title, every, minutes}
                from . import livesession, stream
                act = b.get("action")
                try:
                    if act == "start":
                        livesession.start(b.get("title") or "", b.get("every", livesession.DEFAULT_BREAK))
                    elif act == "update":
                        livesession.update(b.get("title"), b.get("every"))
                    elif act == "break":
                        livesession.take_break()
                    elif act == "back":
                        livesession.back()
                    elif act == "snooze":
                        livesession.snooze(b.get("minutes", 10))
                    elif act == "discard":
                        livesession.discard()
                    elif act == "end":
                        out = livesession.end(live_rows(), statslink.compute())
                        stream.tick()
                        return self.send(200, {"ended": out, **livesession.status(live_rows(), statslink.compute())})
                    else:
                        raise ValueError("Unknown action: start, end, discard, break, back, snooze or update.")
                except ValueError as e:
                    raise BadRequest(str(e))
                stream.tick()
                return self.send(200, livesession.status(live_rows(), statslink.compute()))
            if u.path == "/api/session/goal":  # {goal: {kind, target}} sets today's goal; {clear} / {done} end it
                from . import session
                if b.get("clear") or b.get("done"):
                    session.clear_goal(done_by_hand=bool(b.get("done")))
                else:
                    try:
                        session.set_goal(b.get("goal"))
                    except ValueError as e:
                        raise BadRequest(str(e))
                return self.send(200, session.status(attempts.safe_views(attempts.load())))
            if u.path == "/api/replay/card":  # {id, png: data URL} saves the replay card next to the run's files
                return self.send(200, save_replay_card(str(b.get("id") or ""), str(b.get("png") or "")))
            if u.path == "/api/obs/scene":  # writes an OBS scene collection to import (app/obs.py)
                from . import obs
                q = b.get("query")   # the Stats tab's overlay picks; obs.card_query keeps only known options
                pb = b.get("pb")     # the Personal bests card's tag and game (obs.pb_query)
                vs = b.get("vs")     # what the Splits card compares with (obs.splits_url)
                return self.send(200, obs.write_scene(q if isinstance(q, str) else None, pb if isinstance(pb, str) else None,
                                                      vs if isinstance(vs, str) else None))
            if u.path == "/api/board":  # {action: "code", name} | {action: "add", code} | {action: "remove", name}
                from . import board
                try:
                    act = b.get("action")
                    if act == "code":
                        attempts.ingest()
                        return self.send(200, {"code": board.make_code(b.get("name")), "board": board.board()})
                    if act == "add":
                        return self.send(200, board.add_friend(b.get("code")))
                    if act == "remove":
                        return self.send(200, board.remove_friend(b.get("name")))
                except board.BoardError as e:
                    raise BadRequest(str(e))
                raise BadRequest("Unknown leaderboard action.")
            if u.path == "/api/discord":  # {on, client_id}
                from . import discord
                try:
                    return self.send(200, discord.save(b.get("on"), b.get("client_id")))
                except ValueError as e:
                    raise BadRequest(str(e))
            if u.path == "/api/picks":  # {favorites: [names], nemesis: name}; refused (400) if it breaks the rules
                from . import picks as favpicks
                try:
                    favpicks.save(b.get("favorites") or [], b.get("nemesis") or "")
                except ValueError as e:
                    raise BadRequest(str(e))
                return self.send(200, favpicks.status())
            if u.path == "/api/setup/sort-roms":  # the Setup check's one-click fix: misplaced clean ROMs to their folder
                return self.send(200, core.sort_roms())
            if u.path == "/api/roms/add":  # {file: data URL, name}: Add a ROM (picked or dropped), checked by hash
                import base64
                try:
                    data = base64.b64decode(str(b.get("file") or "").split(",")[-1], validate=True)
                except ValueError:
                    raise BadRequest("That file couldn't be read.")
                return self.send(200, core.add_rom(data, b.get("name")))
            if u.path == "/api/setup/run":  # the Setup check: open the slim build's Setup.bat (it asks before each step)
                ok = core.run_setup()
                return self.send(200 if ok else 404, {"ok": ok} if ok else {"error": "There's no Setup.bat in this copy."})
            if u.path == "/api/backup/restore":  # {id}: put the attempt log back from one of /api/backups' points
                pid = b.get("id")
                if not isinstance(pid, str) or not pid or len(pid) > 200:
                    return self.send(400, {"error": "Which backup?"})
                try:
                    res = backup.restore(pid)
                except ValueError as e:
                    return self.send(404, {"error": str(e)})
                attempts.ingest()  # attempts played since the copy come back from the tracker's events now
                res["now"] = backup.count(attempts.load())
                return self.send(200, res)
            if u.path == "/api/backup/import/inspect":  # {file: data URL, name}: check a backup zip, change nothing
                import base64
                try:
                    data = base64.b64decode(str(b.get("file") or "").split(",")[-1], validate=True)
                except ValueError:
                    raise BadRequest("That file couldn't be read.")
                try:
                    return self.send(200, backup.inspect_upload(data, b.get("name")))
                except backup.ImportProblem as e:
                    raise BadRequest(str(e))
            if u.path == "/api/backup/import":  # {token, parts}: restore what /inspect checked (the files it changes kept)
                try:
                    res = backup.import_pending(b.get("token"), [p for p in (b.get("parts") or []) if isinstance(p, str)])
                except backup.ImportProblem as e:
                    return self.send(409, {"error": str(e)})
                attempts.ingest()
                res["now"] = backup.count(attempts.load())
                backup.soon()   # the restored log and saves go to the backup folder too
                return self.send(200, res)
            if u.path == "/api/backup/import/cancel":  # the dialog was closed: forget the zip that was checked
                backup.discard_pending()
                return self.send(200, {"ok": True})
            if u.path == "/api/backup/now":  # the log, the saves and today's snapshot zip, right away
                backup.run()
                path = backup.nightly(force=True)
                return self.send(200, {"ok": bool(path), "backup": backup.status()})
            if u.path == "/api/typing":
                TYPING.update(on=b.get("on") is True, t=time.time())
                return self.send(200, {"ok": True, "typing": typing()})
            if u.path == "/api/bindings/capture":
                CAPTURE["until"] = time.time() + 20 if b.get("on") else 0.0
                return self.send(200, {"ok": True})
            if u.path in ("/api/bindings", "/api/bindings/reset"):
                from . import bindings
                if u.path.endswith("/reset"):
                    bindings.reset()
                else:
                    try:
                        bindings.save(b.get("bindings"), bizhawk_hotkeys())
                    except ValueError as e:
                        raise BadRequest(str(e))
                # BizHawk reads its config when it opens: the new keys apply from the next game launch
                return self.send(200, dict(bindings_view(), bizhawkRunning=core.bizhawk_running()))
            if u.path == "/api/variants":  # {game, ruleset, run?, id}: this run's variant ("" = the ruleset itself)
                from . import variants
                game, rs = b.get("game"), b.get("ruleset") or ""
                if game not in catalog.GAME or catalog.base_ruleset(rs) not in catalog.RULESET_INFO:
                    raise BadRequest("Pick a game and ruleset first.")
                rs = catalog.with_run(rs, b.get("run") or None)
                try:
                    variants.choose(game, rs, b.get("id"))
                except ValueError as e:
                    raise BadRequest(str(e))
                return self.send(200, variants.status(game, rs))
            if u.path in ("/api/custom", "/api/custom/preset"):
                from . import customrules
                game = b.get("game")
                if game not in catalog.GAME:
                    raise BadRequest(f"There's no game called '{game}'." if game else "Pick a game first.")
                try:
                    if u.path.endswith("/preset"):
                        if b.get("delete"):
                            customrules.delete_preset(b["delete"])
                        else:
                            customrules.save_preset(b.get("name"), b.get("picks"), game)
                        return self.send(200, {"presets": customrules.presets(game)})
                    rs = catalog.with_run("custom", b.get("run") or None)
                    picks = customrules.save_picks(game, rs, b.get("picks"))
                except ValueError as e:
                    raise BadRequest(str(e))
                try:  # the tracker's New Run (J+K+Enter) reads this file: new picks apply to the next seed
                    core.settings_files(game, rs)
                except Exception:
                    core.note_error("server custom settings")
                return self.send(200, {"picks": picks, "summary": customrules.summary(game, picks)})
            if u.path == "/api/selection":
                game, rs = b.get("game"), catalog.base_ruleset(str(b.get("ruleset") or ""))
                if game not in catalog.GAME or not catalog.ruleset(game, rs):
                    return self.send(400, {"error": "Unknown game or ruleset."})
                run = b.get("run")
                run = run if isinstance(run, str) and run.isalnum() and len(run) <= 16 else None
                SELECTION.update(game=game, ruleset=catalog.with_run(rs, run), t=time.time())
                return self.send(200, {"ok": True})
            if u.path == "/api/nav":
                if b.get("current") in ("play", "log", "stats", "dex", "mods", "help"):
                    NAV["current"] = b["current"]
                if b.get("pick") in ("play", "game", "console", "log", "stats", "dex", "mods", "help"):
                    NAV["pick"] = b["pick"]
                return self.send(200, {"ok": True})
            if u.path.startswith("/api/mods/"):
                return self.send(*mods_post(u.path[len("/api/mods/"):], b))
            if u.path == "/api/attempt":
                try:
                    game_and_ruleset(b, run=False)
                    return self.send(200, attempts.add_manual(b))
                except ValueError as e:
                    return self.send(400, {"error": str(e)})
            if u.path.startswith("/api/attempt/"):
                rec_id = unquote(u.path[len("/api/attempt/"):])
                if b.get("delete"):
                    attempts.delete(rec_id)
                    return self.send(200, {"deleted": True})
                try:
                    rec = attempts.update(rec_id, b)
                except ValueError as e:  # a bad value: the player's own message, nothing saved
                    return self.send(400, {"error": str(e)})
                return self.send(200 if rec else 404, rec or {"error": "That attempt isn't in the log any more."})
            self.send(404, {"error": "not found"})
        except Exception as e:
            self.fail(e)


def serve():
    try:  # new ROMs at every startup: copy clean ones dropped on the OneDrive desktop, then rescan every game folder
        added = core.adopt_dropped_roms()
        if added:
            core._log("startup: added ROMs for " + ", ".join(added))
        for g in catalog.GAMES:
            core.find_rom(g["id"])  # romtools identifies (and caches) whatever is in each ROM folder now
    except Exception:
        core.note_error("server.startup_roms")
    try:  # runs archived by an older launcher: their attempts leave the log and stats too (QA Q18)
        attempts.sync_archived_runs(core.archived_run_profiles())
    except Exception:
        traceback.print_exc()
    httpd = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    HTTPD[0] = httpd   # so a start that bootguard undoes can free the port for the old version
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:  # stream mode left on: the overlay comes back with it
        from . import stream
        stream.restore()
    except Exception:
        core.note_error("server.stream")
    if not os.environ.get("IRONMON_NO_UPDATE_CHECK"):
        from . import updater
        updater.start_checks()
    if not os.environ.get("IRONMON_NO_NIGHTLY"):
        backup.start_nightly()
    return httpd
