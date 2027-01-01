"""Keyboard and controller bindings the player can change (the owner, 2026-12-04).

One place holds every binding, saved in data/bindings.json:
  * buttons  - the Game Boy / GBA buttons. Written into BizHawk's config.ini at every launch, for the GBA,
               Game Boy and Game Boy Color controllers alike, so every game (Gen 1/2 included) uses them.
  * hotkeys  - BizHawk's own speed keys (fast forward, faster, slower): written into its HotkeyBindings.
  * launcher - keys the launcher window reads itself (Rules panel, game fullscreen): see host.poll_keys.
  * combo    - the buttons held for a new seed. The Gen 3 Ironmon Tracker reads it from its Settings.ini
               (Load_next_seed); the Gen 1/2 bridge (modules/gen12) reads it from data/bindings.json, and uses
               A + B + Start when the combo has L or R (a Game Boy has no shoulder buttons).

Keys use BizHawk's key names ("W", "Enter", "Number1", "Backtick", "LeftBracket", "Keypad8"); hotkeys may add
modifiers ("Shift+R"). Controller buttons use BizHawk's XInput names ("X1 A", "X1 DpadUp")."""
import copy
import os
import threading

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
STORE = os.path.join(DATA, "bindings.json")
_lock = threading.RLock()

# id, label, default key, default controller bindings (BizHawk's names; J1 = DirectInput pads, X1 = XInput)
BUTTONS = [
    ("Up", "Up", "W", ["J1 POV1U", "X1 DpadUp", "X1 LStickUp"]),
    ("Down", "Down", "S", ["J1 POV1D", "X1 DpadDown", "X1 LStickDown"]),
    ("Left", "Left", "A", ["J1 POV1L", "X1 DpadLeft", "X1 LStickLeft"]),
    ("Right", "Right", "D", ["J1 POV1R", "X1 DpadRight", "X1 LStickRight"]),
    ("A", "A", "K", ["J1 B2", "X1 A"]),
    ("B", "B", "J", ["J1 B1", "X1 X"]),
    ("L", "L (GBA)", "U", ["J1 B5", "X1 LeftShoulder"]),
    ("R", "R (GBA)", "O", ["J1 B6", "X1 RightShoulder"]),
    ("Start", "Start", "Enter", ["J1 B10", "X1 Start"]),
    ("Select", "Select", "Space", ["J1 B9", "X1 Back"]),
]
# id, label, BizHawk hotkey name, default key
HOTKEYS = [
    ("fastForward", "Fast forward (hold)", "Fast Forward", "Tab"),
    ("speedUp", "Faster", "Increase Speed", "Equals"),
    ("speedDown", "Slower", "Decrease Speed", "Minus"),
]
# id, label, default key: read by the launcher window itself
LAUNCHER = [
    ("rules", "Rules panel", "Backtick"),
    ("fullscreen", "Game fullscreen", "F11"),
]
DEFAULT_COMBO = ["A", "B", "Start"]
GB_BUTTONS = {"Up", "Down", "Left", "Right", "A", "B", "Start", "Select"}

# BizHawk key name -> Windows virtual-key code (for the keys the launcher reads with GetAsyncKeyState)
VK = {"Backtick": 0xC0, "Minus": 0xBD, "Equals": 0xBB, "LeftBracket": 0xDB, "RightBracket": 0xDD, "Backslash": 0xDC,
      "Semicolon": 0xBA, "Apostrophe": 0xDE, "Comma": 0xBC, "Period": 0xBE, "Slash": 0xBF, "Tab": 0x09,
      "Enter": 0x0D, "Space": 0x20, "Backspace": 0x08, "Up": 0x26, "Down": 0x28, "Left": 0x25, "Right": 0x27,
      "Insert": 0x2D, "Delete": 0x2E, "Home": 0x24, "End": 0x23, "PageUp": 0x21, "PageDown": 0x22,
      "CapsLock": 0x14, "Pause": 0x13, "ScrollLock": 0x91, "KeypadEnter": 0x0D, "KeypadAdd": 0x6B,
      "KeypadSubtract": 0x6D, "KeypadMultiply": 0x6A, "KeypadDivide": 0x6F, "KeypadDecimal": 0x6E}
VK.update({chr(c): c for c in range(ord("A"), ord("Z") + 1)})
VK.update({f"Number{i}": 0x30 + i for i in range(10)})
VK.update({f"Keypad{i}": 0x60 + i for i in range(10)})
VK.update({f"F{i}": 0x6F + i for i in range(1, 25)})
# keys the launcher keeps for itself: Esc leaves fullscreen, Ctrl+1..7 switch tabs
RESERVED = {"Escape"}
# Combos that never reach the game, or do something else as well (Bradley, 2027-01-01: "lets make sure they are actually
# usable and not overridden"). Modifiers in the order the Controls panel writes them: Ctrl, Shift, Alt.
TAKEN = {
    "error": {
        **{k: "Windows" for k in ("Alt+Tab", "Shift+Alt+Tab", "Ctrl+Alt+Tab", "Ctrl+Shift+Alt+Tab", "Alt+F4", "Alt+Space",
                                  "Ctrl+Alt+Delete", "Ctrl+Shift+Alt+Delete")},
        **{f"Ctrl+{'Shift+' if s else ''}{'Alt+' if a else ''}Number{i}": "this launcher (it switches tabs)"
           for i in range(1, 9) for s in (0, 1) for a in (0, 1)},
    },
    "warn": {
        "Ctrl+Alt+Space": "the Claude app",
        **{k: "the NVIDIA app" for k in ("Alt+Z", "Alt+R", "Alt+F1", "Alt+F9", "Alt+F10", "Ctrl+Shift+Alt+F10")},
    },
}


def taken_text(name, who, level):
    """What the player reads beside such a key."""
    return (f"{pretty(name)} belongs to {who}. Pick another key." if level == "error" else
            f"{pretty(name)} is also used by {who}: on a PC that has it, the press may not reach the game.")


def taken(name):
    """(level, who) when another program has this combo first, else None."""
    parts = name.split("+")
    name = "+".join([m for m in ("Ctrl", "Shift", "Alt") if m in parts[:-1]] + parts[-1:])
    for level, keys in TAKEN.items():
        if name in keys:
            return level, keys[name]
    return None


# XInput button masks, for controller bindings of the launcher's own keys
XINPUT = {"X1 DpadUp": 0x1, "X1 DpadDown": 0x2, "X1 DpadLeft": 0x4, "X1 DpadRight": 0x8, "X1 Start": 0x10,
          "X1 Back": 0x20, "X1 LeftThumb": 0x40, "X1 RightThumb": 0x80, "X1 LeftShoulder": 0x100,
          "X1 RightShoulder": 0x200, "X1 A": 0x1000, "X1 B": 0x2000, "X1 X": 0x4000, "X1 Y": 0x8000}
PAD_NAMES = list(XINPUT) + ["X1 LeftTrigger", "X1 RightTrigger", "X1 LStickUp", "X1 LStickDown", "X1 LStickLeft",
                            "X1 LStickRight", "X1 RStickUp", "X1 RStickDown", "X1 RStickLeft", "X1 RStickRight"]


def defaults():
    return {
        "version": 1,
        "buttons": {b: {"key": k, "pad": list(p)} for b, _, k, p in BUTTONS},
        "hotkeys": {h: {"key": k, "pad": []} for h, _, _, k in HOTKEYS},
        "launcher": {h: {"key": k, "pad": []} for h, _, k in LAUNCHER},
        "combo": list(DEFAULT_COMBO),
    }


def valid_key(name, modifiers=False):
    if not isinstance(name, str):
        return False
    if name == "":
        return True  # unbound
    parts = name.split("+")
    mods, key = parts[:-1], parts[-1]
    if mods and (not modifiers or any(m not in ("Ctrl", "Shift", "Alt") for m in mods) or len(set(mods)) != len(mods)):
        return False
    return key in VK and key not in RESERVED


def clean(b):
    """Validated bindings, filled in from the defaults. Raises ValueError with a message for the player."""
    if not isinstance(b, dict):
        raise ValueError("Bindings must be a set of keys.")
    out = defaults()
    for section, mods in (("buttons", False), ("hotkeys", True), ("launcher", False)):
        for k, v in (b.get(section) or {}).items():
            if k not in out[section]:
                continue
            if not isinstance(v, dict):
                raise ValueError(f"{k}: needs a key and a controller button.")
            key = v.get("key", out[section][k]["key"])
            if not valid_key(key, modifiers=mods):
                raise ValueError(f"{label(section, k)}: '{key}' isn't a key the launcher can bind.")
            pad = v.get("pad", out[section][k]["pad"])
            if not isinstance(pad, list) or any(not isinstance(p, str) or not (p.startswith(("X1 ", "J1 "))) for p in pad):
                raise ValueError(f"{label(section, k)}: controller buttons look like 'X1 A'.")
            out[section][k] = {"key": key, "pad": pad[:4]}
    combo = b.get("combo", out["combo"])
    if (not isinstance(combo, list) or not 2 <= len(combo) <= 4 or len(set(combo)) != len(combo)
            or any(c not in out["buttons"] for c in combo)):
        raise ValueError("The new-seed combo is 2 to 4 different buttons.")
    out["combo"] = combo
    return out


def label(section, key):
    table = {"buttons": {b: l for b, l, _, _ in BUTTONS}, "hotkeys": {h: l for h, l, _, _ in HOTKEYS},
             "launcher": {h: l for h, l, _ in LAUNCHER}}
    return table.get(section, {}).get(key, key)


def load():
    with _lock:
        from . import core
        d = core.load_store(STORE, None)
        return defaults() if d is None else clean(d)


def save(b, bizhawk_hotkeys=None):
    b = clean(b)
    problems = [c for c in conflicts(b, bizhawk_hotkeys) if c["level"] == "error"]
    if problems:
        raise ValueError(problems[0]["text"])
    with _lock:
        os.makedirs(DATA, exist_ok=True)
        from . import core
        core.save_json(STORE, b)
    return b


def reset():
    with _lock:
        try:
            os.remove(STORE)
        except OSError:
            pass
    return defaults()


STATE_HOTKEYS = ("Load State", "Save State", "Load Named State", "Save Named State")


def conflicts(b, bizhawk_hotkeys=None):
    """Two things on one key (or controller button) is an error: one press would do both. A key BizHawk uses for
    loading or saving a state is an error too: while a game runs, one press would also load an old state mid-run (QA
    K2: Rules on F2 also ran Load State 2). Any other BizHawk hotkey on the key (e.g. F for frame advance) is a
    warning: BizHawk's is taken off that key the next time a game starts (apply_to_bizhawk). Holding a modifier
    makes a different key."""
    uses = {}
    for section in ("buttons", "hotkeys", "launcher"):
        for k, v in b[section].items():
            if v["key"]:
                uses.setdefault(("key", v["key"]), []).append(label(section, k))
            for p in v["pad"]:
                # the D-pad's default stick and DirectInput twins are shared on purpose only within one button
                uses.setdefault(("pad", p), []).append(label(section, k))
    out = []
    for (kind, name), who in sorted(uses.items()):
        who = list(dict.fromkeys(who))
        if len(who) > 1:
            what = f"the {pretty(name)} key" if kind == "key" else f"controller {pretty(name)}"
            out.append({"level": "error", "kind": kind, "name": name, "who": who,
                        "text": f"{' and '.join(who)} are both on {what}."})
    for (kind, name), who in sorted(uses.items()):
        t = taken(name) if kind == "key" else None
        if t:
            out.append({"level": t[0], "kind": "key", "name": name, "who": list(dict.fromkeys(who)),
                        "text": taken_text(name, t[1], t[0])})
    ours = {"Fast Forward", "Increase Speed", "Decrease Speed"}
    for hk, key in (bizhawk_hotkeys or {}).items():
        if hk in ours or not key:
            continue
        for one in [x.strip() for x in str(key).split(",")]:
            if ("key", one) not in uses:
                continue
            who = ", ".join(uses[("key", one)])
            if hk.startswith(STATE_HOTKEYS):
                out.append({"level": "error", "kind": "key", "name": one, "who": uses[("key", one)] + [hk],
                            "text": f"{pretty(one)} is BizHawk's '{hk}': pressing it for {who} would also "
                                    f"{'load' if hk.startswith('Load') else 'save'} a state. Pick another key."})
            else:
                out.append({"level": "warn", "kind": "key", "name": one, "who": uses[("key", one)] + [hk],
                            "text": f"{who} shares {pretty(one)} with BizHawk's '{hk}'. BizHawk's is taken off "
                                    f"{pretty(one)} the next time a game starts."})
    return out


def pretty(name):
    if name and "+" in name[1:]:  # a hotkey with modifiers: Ctrl+Equals -> Ctrl+=
        return "+".join(pretty(p) for p in name.split("+"))
    return {"Backtick": "`", "Minus": "-", "Equals": "=", "LeftBracket": "[", "RightBracket": "]", "Backslash": "\\",
            "Semicolon": ";", "Apostrophe": "'", "Comma": ",", "Period": ".", "Slash": "/"}.get(
        name, name.replace("Number", "").replace("X1 ", "").replace("J1 ", "Pad "))


# ---------------------------------------------------------------- writing them where they're read
CONTROLLERS = ("GBA Controller", "Gameboy Controller", "Gameboy Controller H")


def stray_key(key):
    """A bare letter or digit (no Ctrl/Shift/Alt) on a BizHawk hotkey the launcher doesn't own. Those sit among the
    game keys, so one slip does something drastic mid-run: F (Frame Advance) pauses the game, which looks exactly
    like a freeze (the owner, 2026-12-04), P loads a quick state over the run, I saves one. They're taken off."""
    k = str(key).strip()
    return len(k) == 1 and k.isalnum()


def apply_to_bizhawk(cfg, b):
    """Writes the buttons and speed hotkeys into a loaded BizHawk config (dict). Returns True if anything changed."""
    changed = False
    trollers = cfg.setdefault("AllTrollers", {})
    for ctrl in CONTROLLERS:
        binds = trollers.get(ctrl)
        if binds is None:
            continue
        for btn, v in b["buttons"].items():
            if ctrl != "GBA Controller" and btn not in GB_BUTTONS:
                continue
            value = ", ".join([x for x in [v["key"]] + v["pad"] if x])
            names = [n for n in (btn, f"P1 {btn}") if n in binds] or [btn]  # GB controllers have both spellings
            for name in names:
                if binds.get(name) != value:
                    binds[name] = value
                    changed = True
    hk = cfg.setdefault("HotkeyBindings", {})
    ours = set()
    for hid, _, biz, _ in HOTKEYS:
        v = b["hotkeys"][hid]
        ours.add(biz)
        value = ", ".join([x for x in [v["key"]] + v["pad"] if x])
        if hk.get(biz) != value:
            hk[biz] = value
            changed = True
    # a key the player gave the game, the speed keys or the launcher is taken off any other BizHawk hotkey, so one
    # press never does two things (QA K2)
    taken = {v["key"] for section in ("buttons", "hotkeys", "launcher") for v in b[section].values() if v["key"]}
    for name, value in list(hk.items()):
        if name in ours or not value:
            continue
        parts = [x.strip() for x in str(value).split(",")]
        keep = [x for x in parts if x and x not in taken and not stray_key(x)]
        if len(keep) != len([x for x in parts if x]):
            hk[name] = ", ".join(keep)
            changed = True
    return changed


def tracker_combo(b):
    """The Ironmon Tracker's Settings.ini value for Load_next_seed, e.g. 'A, B, Start'."""
    return ", ".join(b["combo"])


# Keys that type, delete or move the caret in a text box. While a box on the launcher page has the keyboard, the
# launcher's own keys bound to one of these (the Rules key ` by default) stand down (pc-setup#44); F-keys, Pause and
# controller buttons still work.
EDIT_VKS = frozenset([0x08, 0x09, 0x0D, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E,
                      *range(0x30, 0x3A), *range(0x41, 0x5B), *range(0x60, 0x70), *range(0xBA, 0xC1),
                      *range(0xDB, 0xE0), 0xE2])


def types_text(vk):
    """True for a key that a text box uses (letters, digits, punctuation, Space, Enter, Backspace, arrows...)."""
    return vk in EDIT_VKS


def launcher_keys(b=None):
    """{id: (vk or None, xinput mask or 0)} for the launcher's own keys (host.poll_keys)."""
    b = b or load()
    out = {}
    for hid, v in b["launcher"].items():
        mask = 0
        for p in v["pad"]:
            mask |= XINPUT.get(p, 0)
        out[hid] = (VK.get(v["key"]), mask)
    return out


def describe(b=None):
    """What the Play tab's key hint row shows: [(keys text, what)]."""
    b = b or load()
    k = {x: pretty(v["key"]) or "—" for x, v in b["buttons"].items()}
    return {"move": " ".join(k[x] for x in ("Up", "Left", "Down", "Right")), "a": k["A"], "b": k["B"],
            "l": k["L"], "r": k["R"], "start": k["Start"], "select": k["Select"],
            "newSeed": " + ".join(k[x] for x in b["combo"]),
            "rules": pretty(b["launcher"]["rules"]["key"]), "fullscreen": pretty(b["launcher"]["fullscreen"]["key"]),
            "speedUp": pretty(b["hotkeys"]["speedUp"]["key"]), "speedDown": pretty(b["hotkeys"]["speedDown"]["key"]),
            "fastForward": pretty(b["hotkeys"]["fastForward"]["key"])}


def catalog_for_ui():
    return {"buttons": [{"id": i, "label": l} for i, l, _, _ in BUTTONS],
            "hotkeys": [{"id": i, "label": l} for i, l, _, _ in HOTKEYS],
            "launcher": [{"id": i, "label": l} for i, l, _ in LAUNCHER],
            "pad": PAD_NAMES, "keys": sorted(VK, key=lambda k: (len(k) > 1, k)),
            # combo -> {level, text}: the page says it the moment the key is pressed
            "taken": {k: {"level": level, "text": taken_text(k, who, level)}
                      for level, keys in TAKEN.items() for k, who in keys.items()}}


def copy_of(b):
    return copy.deepcopy(b)
