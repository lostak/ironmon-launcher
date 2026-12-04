"""Locations, and the romtools import (a sibling module in modules\\romtools)."""
import os
import sys

PKG = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(PKG)                      # modules\mods
ROOT = os.path.normpath(os.path.join(MODULE, "..", ".."))   # C:\Users\<you>\Ironmon
DATA = os.path.join(MODULE, "data")
BUNDLED = os.path.join(MODULE, "bundled")
CATALOG = os.path.join(DATA, "catalog.json")

_ROMTOOLS = os.path.join(ROOT, "modules", "romtools")
if _ROMTOOLS not in sys.path:
    sys.path.insert(0, _ROMTOOLS)

import romtools  # noqa: E402
import romtools.patching  # noqa: E402,F401
import romtools.roms  # noqa: E402,F401


def user_paths(root):
    """Where a library rooted at `root` keeps its files."""
    mods = os.path.join(root, "Mods")
    tracker = os.path.join(root, "Ironmon-Tracker")
    return {
        "root": root,
        "mods": mods,                                   # drop zone + library
        "patches": os.path.join(mods, "patches"),
        "extensions": os.path.join(mods, "extensions"),
        "built": os.path.join(mods, "built"),
        "removed": os.path.join(mods, "removed"),
        "state": os.path.join(mods, "mods.json"),
        "rom": os.path.join(root, "ROM"),
        "tracker": tracker,
        "tracker_ext": os.path.join(tracker, "extensions"),
        "tracker_ini": os.path.join(tracker, "Settings.ini"),
    }
