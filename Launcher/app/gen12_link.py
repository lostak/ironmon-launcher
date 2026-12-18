"""Gen 1/2 tracking through modules/gen12.

BizHawk runs lua/gen12_launcher.lua, which adds the launcher's speed/screenshot commands and then runs the
module's gen12_bridge.lua (it dumps Game Boy RAM a few times a second). A thread here polls a gen12.Session,
turns its events into the same shape the Gen 3 tracker bridge writes, and appends them to the Gen 1/2 events
file that attempts.ingest() already reads. J+K+Enter makes the next seed here and loads it into BizHawk.
"""
import json
import os
import sys
import threading
import time

from . import catalog, core

GEN12_DIR = os.path.join(core.ROOT, "modules", "gen12")
RUNTIME = os.path.join(core.DATA, "gen12")
BRIDGE = os.path.join(GEN12_DIR, "lua", "gen12_bridge.lua")
WRAPPER = os.path.join(core.LAUNCHER, "lua", "gen12_launcher.lua")
WRAPPER_CONFIG = os.path.join(core.LAUNCHER, "lua", "gen12_launcher_config.lua")

_thread = None
_stop = threading.Event()


def available():
    return os.path.exists(BRIDGE) and os.path.isdir(os.path.join(GEN12_DIR, "gen12"))


def _import():
    if GEN12_DIR not in sys.path:
        sys.path.insert(0, GEN12_DIR)
    import gen12  # noqa: E402
    return gen12


def _q(p):
    return '"' + str(p).replace("\\", "/").replace('"', '\\"') + '"'


def write_wrapper_config():
    with open(WRAPPER_CONFIG, "w", encoding="utf-8") as f:
        f.write("return {\n  bridge = %s,\n  commands = %s,\n  runs = %s,\n}\n" % (_q(BRIDGE), _q(core.COMMANDS_FILE), _q(core.RUNS)))


# Gen 1/2 trainer classes that count as milestones in the log, by the group the Gen 3 bridge uses.
# Red/Blue/Yellow name a gym leader's class after the leader ("Brock", "Lt.Surge"); Gen 2 calls them all "Leader".
# Koga is a gym leader in Gen 1 (his Gen 2 class is "Elite Four").
GEN1_LEADERS = ("brock", "misty", "lt.surge", "erika", "koga", "sabrina", "blaine", "giovanni")


def _group(cls):
    c = (cls or "").lower()
    if "leader" in c or c in GEN1_LEADERS:
        return "Gym"
    if "elite" in c or c in ("lorelei", "bruno", "agatha", "lance", "will", "karen"):
        return "Elite 4"
    if "rival" in c:
        return "Rival"
    if "champion" in c or c in ("red", "pkmn trainer"):
        return "Boss"
    return "Other"


def _lead(snap):
    party = (snap or {}).get("party") or []
    if not party:
        return None
    m = party[0]
    return {"species": (m.get("species") or {}).get("name"), "level": m.get("level"), "hp": m.get("hp"), "maxhp": m.get("max_hp")}


def _battle(b):
    if not b:
        return None
    out = {"wild": b.get("kind") != "trainer"}
    tr = b.get("trainer") or {}
    if tr:
        name = tr.get("class") or "Trainer"
        if tr.get("name"):
            name = f"{name} {tr['name']}"
        out["trainer"] = name
        out["group"] = _group(tr.get("class"))
    enemy = b.get("enemy_mon") or {}
    if enemy:
        out["enemy"] = {"species": (enemy.get("species") or {}).get("name"), "level": enemy.get("level")}
    return out


def translate(ev, snap, pid, attempt):
    """gen12 event -> launcher event (or None to skip)."""
    typ = ev.get("type")
    base = {"t": ev.get("t") or int(time.time()), "profile": pid, "attempt": attempt, "gen": None, "src": "gen12"}
    if snap:
        base["lead"] = _lead(snap)
        base["team"] = [{"name": (m.get("species") or {}).get("name"), "level": m.get("level")}
                        for m in (snap.get("party") or []) if (m.get("species") or {}).get("name")]
        base["badges"] = (snap.get("badges") or {}).get("count")
        base["location"] = (snap.get("location") or {}).get("name")
        base["playtime"] = snap.get("playtime")
    if typ in ("session", "new_game"):
        return dict(base, type="session")
    if typ in ("starter", "caught", "level_up", "evolved", "badge", "location", "moves"):
        return dict(base, type="status")
    if typ == "boss_defeated":
        tr = ev.get("trainer") or {}
        name = tr.get("class") or "Trainer"
        const = str(tr.get("const") or "")
        letters = lambda x: "".join(ch for ch in x.upper() if ch.isalnum())   # "LT_SURGE" is "Lt.Surge"
        if const and letters(const) not in letters(name):
            name = f"{name} {const.replace('_', ' ').title()}"
        return dict(base, type="battle_end", outcome="won",
                    battle={"wild": False, "trainer": name, "group": _group(tr.get("class"))})
    if typ == "battle_end" and ev.get("outcome") == "won":
        b = _battle(ev.get("battle"))
        if b and not b.get("wild") and b.get("group") == "Other":
            return dict(base, type="battle_end", outcome="won", battle=b)  # bosses come via boss_defeated
        return None
    if typ == "game_over":
        return dict(base, type="game_over", result=ev.get("result") or "lost", battle=_battle((snap or {}).get("battle")),
                    reason=ev.get("reason"))
    return None


def _emit(ev):
    os.makedirs(os.path.dirname(core.GB_EVENTS), exist_ok=True)
    with open(core.GB_EVENTS, "a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")


def start(game_id, rs_id):
    """Sets up the session for a Gen 1/2 launch and starts polling. Returns the Lua script BizHawk should run."""
    global _thread
    stop()
    gen12 = _import()
    attempt = core.attempts_count(game_id, rs_id)
    base = catalog.base_ruleset(rs_id)
    if base == "custom":  # no Ironmon rules: "original" ends the run when the whole party faints
        lead = (catalog.ruleset(game_id, rs_id) or {}).get("gameOver") == "LeadPokemonFaints"
        gen12_rs = "standard" if lead else "original"
    else:
        gen12_rs = base if base in ("standard", "ultimate", "kaizo", "survival", "original") else "kaizo"
    session = gen12.Session(RUNTIME, ruleset=gen12_rs, attempt=attempt, game=game_id)
    session.bridge_config()
    write_wrapper_config()
    pid = catalog.profile_id(game_id, rs_id)
    name = catalog.profile_name(game_id, rs_id)
    session.set_overlay(f"{name}  -  attempt {attempt}")
    _stop.clear()

    def run():
        state = {"attempt": attempt, "seen_bridge": False, "quiet": 0}
        while not _stop.is_set():
            try:
                for ev in session.poll():
                    snap = (session.state() or {}).get("snapshot")
                    out = translate(ev, snap, pid, state["attempt"])
                    if out:
                        _emit(out)
                for req in session.requests():
                    if req.get("type") == "bridge_started":
                        state["seen_bridge"] = True
                    elif req.get("type") == "roll":
                        rom, n = core.roll(game_id, rs_id)
                        state["attempt"] = n
                        session.new_attempt(attempt=n)
                        session.load_rom(rom)
                        session.set_overlay(f"{name}  -  attempt {n}")
                    elif req.get("type") == "bridge_stopped":
                        _stop.set()
                state["tick"] = state.get("tick", 0) + 1
                if state["tick"] % 20 == 0:  # every ~5 s: has BizHawk closed?
                    if not core.bizhawk_running():
                        state["quiet"] += 1
                        if state["quiet"] >= 2:
                            break
                    else:
                        state["quiet"] = 0
            except Exception as e:  # keep tracking through a bad snapshot; note it for troubleshooting
                try:
                    with open(os.path.join(core.DATA, "launcher.log"), "a", encoding="utf-8") as f:
                        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"gen12 link: {e!r}\n")
                except OSError:
                    pass
            time.sleep(0.25)

    _thread = threading.Thread(target=run, daemon=True, name="gen12-link")
    _thread.start()
    return WRAPPER


def stop():
    _stop.set()
    if _thread and _thread.is_alive():
        _thread.join(timeout=2)


def wait():
    """For the command-line 'play' mode: keep the process alive while the game runs."""
    if _thread:
        _thread.join()
