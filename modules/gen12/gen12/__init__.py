"""Ironmon tracking for Pokemon Red, Blue, Yellow, Gold, Silver and Crystal.

Main entry points (see INTEGRATION.md):
    Tracker(game, memory, ruleset)    events from any memory source
    Session(runtime_dir, ruleset)     same, fed by the BizHawk bridge's files
    detect / detect_file              which game a ROM is
    rules.ruleset(gen, mode)          rule text
    settings.recipe(game, mode)       randomizer settings and steps to make a seed
    manifest()                        the module's manifest.json as a dict
"""
import json, os

from . import games, memory, rules, settings
from .games import detect, detect_file, GAMES
from .memory import WramImage, DumpFile, CallableMemory
from .tracker import Tracker
from .session import Session

__version__ = "1.0.0"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def manifest():
    with open(os.path.join(ROOT, "manifest.json"), encoding="utf-8") as f:
        return json.load(f)
