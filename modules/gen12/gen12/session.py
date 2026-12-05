"""File-based glue for apps that run the BizHawk bridge script (lua/gen12_bridge.lua).

    s = Session(runtime_dir, ruleset="kaizo", attempt=12)
    while True:
        events = s.poll()          # decoded game events since the last poll
        reqs = s.requests()        # e.g. [{"type": "roll"}] when the player held J+K+Enter
        s.set_overlay("Attempt 12 - Crystal Kaizo")
        ...

poll() also keeps <runtime_dir>/state.json (latest snapshot + run summary) and appends every event to
<runtime_dir>/events.jsonl, so a UI in another process can just read those files.
"""
import json, os

import time

from . import games, memory, panel, romdata
from .tracker import Tracker


def _title_game(title):
    for prefix, gid in games.TITLES:
        if (title or "").startswith(prefix):
            return gid
    return None


class Session:
    def __init__(self, runtime_dir, ruleset="kaizo", attempt=None, game=None, write_files=True, run_ends=None,
                 show_panel=True, tracker_settings=None):
        self.dir = runtime_dir
        os.makedirs(runtime_dir, exist_ok=True)
        self.dump = memory.DumpFile(os.path.join(runtime_dir, "wram.bin"))
        self.events_path = os.path.join(runtime_dir, "events.jsonl")
        self.state_path = os.path.join(runtime_dir, "state.json")
        self.requests_path = os.path.join(runtime_dir, "requests.jsonl")
        self.overlay_path = os.path.join(runtime_dir, "overlay.txt")
        self.load_path = os.path.join(runtime_dir, "load_rom.txt")
        self.ruleset, self.attempt, self.forced_game = ruleset, attempt, game
        self.write_files = write_files
        self.run_ends = run_ends
        self.tracker = None
        # the info panel beside the game (panel.py): drawn by the bridge from panel.txt
        self.show_panel = show_panel
        self.panel_path = os.path.join(runtime_dir, "panel.txt")
        self.rom = romdata.RomFile(os.path.join(runtime_dir, "romdata.bin"))
        self.tracker_settings = tracker_settings or panel.TRACKER_SETTINGS
        self._theme, self._theme_at, self._panel_text = None, 0, None
        self._req_offset = os.path.getsize(self.requests_path) if os.path.exists(self.requests_path) else 0

    # -- events --------------------------------------------------------------
    def _sink(self, ev):
        if self.write_files:
            with open(self.events_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(ev, ensure_ascii=False) + "\n")

    def poll(self):
        if not self.dump.refresh():
            return []
        game = self.forced_game or _title_game(self.dump.title)
        if game is None:
            return []
        events = []
        if self.tracker is None or self.tracker.game.id != game:
            self.tracker = Tracker(game, self.dump, self.ruleset, self.attempt, sink=self._sink)
            if self.run_ends:
                self.tracker.rules["run_ends"] = self.run_ends
            events.extend(self.tracker._out)
        events.extend(self.tracker.update())
        if self.write_files:
            tmp = self.state_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.tracker.state(), f, ensure_ascii=False)
            os.replace(tmp, self.state_path)
            if self.show_panel:
                try:
                    self.write_panel()
                except Exception:      # the panel is extra: never let it stop tracking
                    pass
        return events

    def write_panel(self):
        """Writes panel.txt for the bridge from the latest snapshot (only when it changed)."""
        if not self.tracker or not self.tracker.last:
            return None
        if self._theme is None or time.monotonic() - self._theme_at > 10:
            self._theme, self._theme_at = panel.theme(self.tracker_settings), time.monotonic()
        rom = self.rom.data(self.tracker.game.id)
        text = panel.render(panel.build(self.tracker.last, rom, self._theme, self.tracker.run.get("encounters")), self._theme)
        if text != self._panel_text:
            tmp = self.panel_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(tmp, self.panel_path)
            self._panel_text = text
        return text

    def new_attempt(self, attempt=None, ruleset=None):
        """Call after loading a new seed. Returns the events that reset produced."""
        self.attempt = attempt
        if ruleset:
            self.ruleset = ruleset
        if self.tracker is None:
            return []
        if ruleset:
            self.tracker = None
            return []
        return self.tracker.reset(attempt)

    def state(self):
        return self.tracker.state() if self.tracker else None

    # -- bridge requests and overlay -------------------------------------------
    def requests(self):
        """New lines from requests.jsonl since the last call ("roll", "bridge_started", "bridge_stopped")."""
        if not os.path.exists(self.requests_path):
            return []
        size = os.path.getsize(self.requests_path)
        if size < self._req_offset:
            self._req_offset = 0
        if size == self._req_offset:
            return []
        with open(self.requests_path, "rb") as f:
            f.seek(self._req_offset)
            data = f.read()
        end = data.rfind(b"\n") + 1
        self._req_offset += end
        out = []
        for line in data[:end].splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
        return out

    def set_overlay(self, text):
        with open(self.overlay_path, "w", encoding="utf-8") as f:
            f.write((text or "").replace("\n", " "))

    def load_rom(self, rom_path, keep_save=False):
        """Asks the running bridge to open a ROM in BizHawk (picked up within about a second).

        By default the ROM opens with a blank save: the bridge closes the old ROM (so BizHawk writes its save),
        moves <rom>.SaveRAM aside to .previous (an older .previous keeps a date stamp; nothing is deleted)
        and then opens it. A new seed reuses the old file name, so without this it would load the last
        attempt's save. keep_save=True opens it with its save, e.g. to continue a run."""
        tmp = self.load_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(os.path.abspath(rom_path).replace("\\", "/") + "\n" + ("keep\n" if keep_save else ""))
        os.replace(tmp, self.load_path)

    def bridge_config(self, script_dir=None, every=15, roll_command=None, saveram_dir=None, bindings=None, combo=None):
        """Writes gen12_bridge_config.lua so the bridge uses this session's runtime folder.
        saveram_dir: BizHawk's Game Boy save folder (BizHawk/Gameboy/SaveRAM). Left out, the bridge uses the
        one in the usual Ironmon layout (modules/gen12/lua/../../../BizHawk/Gameboy/SaveRAM).
        bindings: the launcher's bindings.json, whose "combo" is the new-seed combo (default: Launcher/data/bindings.json
        in the usual layout). combo: a fixed list of buttons instead, e.g. ["A", "B", "Select"]."""
        script_dir = script_dir or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lua")

        def q(p):
            return '"' + p.replace("\\", "/").replace('"', '\\"') + '"'
        lines = [
            "return {",
            f"  dump = {q(self.dump.path)},",
            f"  requests = {q(self.requests_path)},",
            f"  overlay = {q(self.overlay_path)},",
            f"  load = {q(self.load_path)},",
            f"  every = {int(every)},",
        ]
        if roll_command:
            lines.append(f"  roll_command = {q(roll_command)},")
        if saveram_dir:
            lines.append(f"  saveram_dir = {q(saveram_dir)},")
        if bindings:
            lines.append(f"  bindings = {q(bindings)},")
        if combo:
            lines.append("  combo = { " + ", ".join(q(str(b)) for b in combo) + " },")
        lines.append("}")
        path = os.path.join(script_dir, "gen12_bridge_config.lua")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return path
