"""One-click OBS scene (autopilot, 2026-12-04): writes an OBS scene collection you import once (OBS: Scene Collection,
Import), holding an "Ironmon" scene with:
  - the game: a Window Capture of BizHawk (matched by EmuHawk.exe, so a new game or a new attempt keeps working),
    which shows the tracker beside the game;
  - the stream overlay card (a Browser Source on modules/stats' overlay, which stream mode starts);
  - Text sources reading the counters stream mode keeps (attempt, deaths, best, up next, a big win, pace), off at first:
    tick them on;
  - the Stream recap card (the overlay's ?show=stream: the latest stretch of play), hidden in the middle of the screen
    for an ending scene: tick it on when you wrap up;
  - the Personal bests card (?show=pb, with the tag and game the builder picked), hidden at the top left: tick it on
    for a "my PBs" moment;
  - the Splits card (?show=splits, compared with what the builder picked), hidden at the top left under it: tick it on
    for a scene that races the clock;
  - the Session card (?show=live: the stream session going now, "Be right back" on a break, its recap once it's
    ended), hidden at the top right: tick it on for a BRB or ending scene.
No obs-websocket: that needs OBS's own password, which the launcher never asks for. Nothing is sent anywhere.
"""
import json
import os
import re
import uuid
from urllib.parse import parse_qsl, quote

from . import core

CANVAS = (1920, 1080)
# The card's Browser Source. 240 tall cut off its footer once the HP row (or Up next, or a New PB line) showed:
# the card is about 260 tall in a run with HP and Up next, and up to about 340 with a New PB and an achievement line.
# The Progress strip (2026-12-14) adds about 80: up to about 420 with every line showing. A Pace line (?pace=1,
# 2026-12-15) doesn't grow it: the overlay's fitCard leaves Where out first, and Pace itself last.
CARD = (560, 440)
FILE_NAME = "Ironmon OBS scene.json"
# What the Stats tab's overlay builder picked (2026-12-14), as the overlay's own query: only these pass, each name once,
# and layout never does (the scene's source is the card).
_OPTION = re.compile(r"bg=transparent|next=0|pace=1|progress=(?:0|badges|level)|scale=(?:0\.75|1\.25|1\.5|2)"
                     r"|recap=(?:0|10|40|60)|cheer=(?:0|8|20|30)")


def _esc(s):
    """OBS window strings escape ':' and '#' (title:class:exe)."""
    return str(s).replace("#", "#22").replace(":", "#3A")


def _source(kind, name, settings):
    return {"id": kind, "versioned_id": kind, "name": name, "uuid": str(uuid.uuid4()), "settings": settings,
            "enabled": True, "flags": 0, "mixers": 0, "muted": False, "volume": 1.0, "balance": 0.5,
            "sync": 0, "monitoring_type": 0, "deinterlace_mode": 0, "deinterlace_field_order": 0,
            "private_settings": {}, "filters": [], "hotkeys": {}}


def _item(src, n, x, y, w, h, visible=True):
    return {"name": src["name"], "source_uuid": src["uuid"], "visible": visible, "locked": False, "rot": 0.0,
            "pos": {"x": float(x), "y": float(y)}, "scale": {"x": 1.0, "y": 1.0}, "align": 5,
            "bounds_type": 2, "bounds_align": 0, "bounds": {"x": float(w), "y": float(h)},
            "crop_left": 0, "crop_top": 0, "crop_right": 0, "crop_bottom": 0, "id": n, "group_item_backup": False,
            "scale_filter": "disable", "blend_method": "default", "blend_type": "normal",
            "show_transition": {"duration": 0}, "hide_transition": {"duration": 0}, "private_settings": {}}


def card_query(query):
    """The overlay options the scene's card keeps from the builder's query ("bg=transparent&next=0"): known ones only."""
    seen, keep = set(), []
    for part in str(query or "").lstrip("?").split("&"):
        name = part.split("=")[0]
        if _OPTION.fullmatch(part) and name not in seen:
            seen.add(name)
            keep.append(part)
    return "&".join(keep)


def card_size(query):
    """The card's Browser Source for these options: CARD grown by scale=, 80 shorter with no Progress strip."""
    opts = dict(p.split("=", 1) for p in card_query(query).split("&") if p)
    k = float(opts.get("scale", 1))
    return round(CARD[0] * k), round((CARD[1] - (80 if opts.get("progress") == "0" else 0)) * k)


def recap_url(overlay_url):
    """The Stream recap card's address from the card's: the same background and size, show=stream."""
    base, _, query = str(overlay_url).partition("?")
    keep = [p for p in card_query(query).split("&") if p.startswith(("bg=", "scale="))]
    return base + "?" + "&".join(keep + ["show=stream"])


# The Personal bests card's own picks (the builder's "PBs for" and "Only attempts tagged"): a tag as the launcher keeps
# them (attempts.clean_tags: at most 24 characters), a game id, a ruleset (a Custom setup's "custom:<id>")
_PB_PICK = {"tag": re.compile(r"[^\x00-\x1f\x7f]{1,24}"), "game": re.compile(r"[a-z0-9]{1,24}"),
            "ruleset": re.compile(r"[A-Za-z0-9:_.-]{1,60}")}


def pb_query(query):
    """The PB card's picks the scene keeps ("tag=race&game=emerald&ruleset=kaizo"): known names whose values look
    right, each once, URL-encoded again; a ruleset only with its game."""
    keep = {}
    for k, v in parse_qsl(str(query or "").lstrip("?"), keep_blank_values=False):
        v = " ".join(v.split())
        if k in _PB_PICK and k not in keep and _PB_PICK[k].fullmatch(v):
            keep[k] = v
    if "game" not in keep:
        keep.pop("ruleset", None)
    return "&".join(f"{k}={quote(keep[k], safe=':')}" for k in ("tag", "game", "ruleset") if k in keep)


def pb_url(overlay_url, pb=""):
    """The Personal bests card's address from the card's: the same background and size, show=pb and its picks."""
    base, _, query = str(overlay_url).partition("?")
    keep = [p for p in card_query(query).split("&") if p.startswith(("bg=", "scale=", "cheer="))]
    picks = pb_query(pb)
    return base + "?" + "&".join(keep + ["show=pb"] + ([picks] if picks else []))


SPLIT_VS = ("pb", "best", "sob", "median")   # what the Splits card compares with (?vs=; pb, the default, is left out)


def splits_url(overlay_url, vs="pb"):
    """The Splits card's address from the card's: the same background and size, show=splits and what it compares with
    (an unknown comparison is the default, your PB run)."""
    base, _, query = str(overlay_url).partition("?")
    keep = [p for p in card_query(query).split("&") if p.startswith(("bg=", "scale="))]
    vs = str(vs or "").strip().lower()
    return base + "?" + "&".join(keep + ["show=splits"] + ([f"vs={vs}"] if vs in SPLIT_VS and vs != "pb" else []))


def session_url(overlay_url):
    """The Session card's address from the card's: the same background and size, show=live."""
    base, _, query = str(overlay_url).partition("?")
    keep = [p for p in card_query(query).split("&") if p.startswith(("bg=", "scale="))]
    return base + "?" + "&".join(keep + ["show=live"])


def collection(overlay_url, text_files, size=CARD, pb="", vs="pb"):
    """The scene collection (a dict). overlay_url: the card's address; text_files: {name: path}; size: the card's.
    The Stream recap and Personal bests cards get the card's background and size, and the height of a card with every
    line; pb: the PB card's picks (pb_query); vs: what the Splits card compares with (splits_url)."""
    W, H = CANVAS
    game = _source("window_capture", "BizHawk (game + tracker)", {
        "window": ":".join([_esc("Pokemon - BizHawk"), "", _esc("EmuHawk.exe")]),
        "priority": 2,            # match by executable: any game, any attempt
        "method": 2,              # Windows 10+ capture: works while other windows overlap it
        "cursor": False, "client_area": True})
    card = _source("browser_source", "Ironmon overlay card", {
        "url": overlay_url, "width": size[0], "height": size[1], "fps": 30, "reroute_audio": False,
        "shutdown": False, "restart_when_active": False, "css": "html, body { background-color: rgba(0,0,0,0); }"})
    k = float(dict(p.split("=", 1) for p in card_query(overlay_url.partition("?")[2]).split("&") if p).get("scale", 1))
    rsize = (round(CARD[0] * k), round(CARD[1] * k))
    recap = _source("browser_source", "Ironmon stream recap", {
        "url": recap_url(overlay_url), "width": rsize[0], "height": rsize[1], "fps": 30, "reroute_audio": False,
        "shutdown": False, "restart_when_active": False, "css": "html, body { background-color: rgba(0,0,0,0); }"})
    pbs = _source("browser_source", "Ironmon personal bests", {
        "url": pb_url(overlay_url, pb), "width": rsize[0], "height": rsize[1], "fps": 30, "reroute_audio": False,
        "shutdown": False, "restart_when_active": False, "css": "html, body { background-color: rgba(0,0,0,0); }"})
    spl = _source("browser_source", "Ironmon splits", {
        "url": splits_url(overlay_url, vs), "width": rsize[0], "height": rsize[1], "fps": 30, "reroute_audio": False,
        "shutdown": False, "restart_when_active": False, "css": "html, body { background-color: rgba(0,0,0,0); }"})
    live = _source("browser_source", "Ironmon session", {
        "url": session_url(overlay_url), "width": rsize[0], "height": rsize[1], "fps": 30, "reroute_audio": False,
        "shutdown": False, "restart_when_active": False, "css": "html, body { background-color: rgba(0,0,0,0); }"})
    texts = []
    for name, path in text_files.items():
        texts.append(_source("text_gdiplus", f"Ironmon {name} (text)", {
            "read_from_file": True, "file": path, "font": {"face": "Consolas", "size": 48, "style": "Bold", "flags": 1},
            "outline": True, "outline_size": 4, "outline_color": 4278190080, "color": 4294967295}))
    items = [_item(game, 1, 0, 0, W, H), _item(card, 2, W - size[0] - 24, 24, *size)]
    for i, t in enumerate(texts):
        items.append(_item(t, 3 + i, 24, H - 80 - 64 * (len(texts) - 1 - i), 700, 60, visible=False))
    items.append(_item(recap, len(items) + 1, (W - rsize[0]) // 2, (H - rsize[1]) // 2, *rsize, visible=False))
    items.append(_item(pbs, len(items) + 1, 24, 24, *rsize, visible=False))
    items.append(_item(spl, len(items) + 1, 24, 24, *rsize, visible=False))
    items.append(_item(live, len(items) + 1, W - rsize[0] - 24, 24, *rsize, visible=False))
    scene = _source("scene", "Ironmon", {"items": items, "id_counter": len(items) + 1, "custom_size": False})
    return {"name": "Ironmon", "current_scene": "Ironmon", "current_program_scene": "Ironmon",
            "scene_order": [{"name": "Ironmon"}], "sources": [scene, game, card] + texts + [recap, pbs, spl, live], "groups": [],
            "transitions": [], "current_transition": "Fade", "transition_duration": 300, "quick_transitions": [],
            "saved_projectors": [], "preview_locked": False, "scaling_enabled": False, "scaling_level": 0,
            "scaling_off_x": 0.0, "scaling_off_y": 0.0, "modules": {}, "resolution": {"x": W, "y": H}}


def write_scene(query=None, pb=None, vs=None):
    """Writes the collection to data/stream and returns {path, folder}. query: the overlay options the Stats tab's
    builder picked (card_query); None keeps the plain ?bg=transparent card. pb: the PB card's picks (pb_query).
    vs: what the Splits card compares with (splits_url)."""
    from . import stream
    st = stream.status()
    files = {k: st["files"][k] for k in ("attempt", "deaths", "best", "next", "cheer", "pace", "pb", "session")
             if k in st["files"]}
    if query is None:
        d = collection(st["urls"]["card"], files, pb=pb or "", vs=vs or "pb")
    else:
        q = card_query(query)
        d = collection(st["urls"]["card"].split("?")[0] + ("?" + q if q else ""), files, card_size(q), pb=pb or "",
                       vs=vs or "pb")
    os.makedirs(stream.FOLDER, exist_ok=True)
    for path in files.values():   # OBS shows an error for a missing file: make them now, stream mode fills them
        if not os.path.exists(path):
            core.write_text_atomic(path, "")
    path = os.path.join(stream.FOLDER, FILE_NAME)
    core.write_text_atomic(path, json.dumps(d, indent=1))
    return {"path": path, "folder": stream.FOLDER}
