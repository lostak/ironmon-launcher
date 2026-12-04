"""Ironmon mods: ROM patches applied at seed-build time, and Ironmon Tracker extensions.

    import ironmods
    lib = ironmods.Library()                 # root defaults to C:\\Users\\<you>\\Ironmon
    lib.list()                               # everything to show in a Mods tab
    lib.add_file(path)                       # a picked/dropped .ips/.bps/.ups/.lua/.zip
    lib.set_enabled_many({"faster_emerald": True, "calc_atk": True})
    lib.move("majora_emerald_qol", 0)
    lib.check("emerald", "kaizo", rom=path)  # conflicts + ruleset fit
    ironmods.build_rom(lib, "emerald", "kaizo", rom=path)["rom"]   # the ROM to randomize

See INTEGRATION.md.
"""
from .library import Library, ModsError, GEN3, ALL_GAMES, GAME_NAMES
from .build import build_rom, clean_built
from .tracker import TrackerBusy, bizhawk_running
from . import catalog

__all__ = ["Library", "ModsError", "TrackerBusy", "build_rom", "clean_built", "bizhawk_running",
           "catalog", "prepare_launch", "launch_lua", "GEN3", "ALL_GAMES", "GAME_NAMES"]


def prepare_launch(game, mode, rom, lib=None, clean_rom=None):
    """One call for the launcher before it randomizes/starts a run.

    Pushes pending tracker-extension changes (BizHawk must be closed; otherwise "pending") and
    builds the modded ROM. Returns {"rom", "build": build_rom result, "tracker": sync result}.
    Raises ModsError when enabled mods conflict.
    """
    lib = lib or Library()
    tracker = lib.sync_tracker() if game in GEN3 else None
    build = build_rom(lib, game, mode, rom, clean_rom=clean_rom)
    return {"rom": build["rom"], "build": build, "tracker": tracker}


def launch_lua(game, base_lua, lib=None):
    """Gen 1/2: the --lua script to start BizHawk with. `base_lua` unchanged when no BizHawk add-on
    (such as Lead Follower for Game Boy) is enabled for `game`; otherwise a generated script that loads
    the add-ons and then runs `base_lua`. See Library.launch_lua."""
    return (lib or Library()).launch_lua(game, base_lua)
