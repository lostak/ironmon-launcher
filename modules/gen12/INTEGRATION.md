# Gen 1/2 Ironmon module: integration guide

Tracking, rules and randomizer settings for **Red, Blue, Yellow, Gold, Silver and Crystal** (English/US ROMs).
Self-contained: Python 3.10+ standard library only, plus one BizHawk Lua script. Nothing is downloaded at runtime.

```
modules/gen12/
  gen12/              Python package (import from modules/gen12 on sys.path)
    tracker.py        Tracker: memory -> events
    session.py        Session: file glue for the BizHawk bridge
    decode.py         raw WRAM -> snapshot dict
    games.py          game detection, addresses, names
    settings.py       randomizer strings, seed recipes, make_seed()
    rules.py          rule text per gen + ruleset
    panel.py          the info panel beside the game (your Pokemon's moves, stats, exp, evolution)
    romdata.py        move / base-stat / evolution / type-chart tables read from the running seed's ROM
    data/             symbols.json (addresses), names.json (species, moves, items, maps, classes)
  lua/gen12_bridge.lua  BizHawk script: dumps WRAM, roll combo, on-screen text, ROM loading
  settings/*.rnqs     Randomizer ZX settings files (from the official gist)
  rules/rules.json    rule text
  manifest.json       games, rulesets, settings files and seed steps, in the same style as modules/rulesets
  tests/              python -m unittest discover -s tests   (or: python -m gen12 selftest)
  tools/              build_data.py, build_manifest.py (regenerate data from _src/)
  _src/               pret symbol files and asm tables the data was built from (provenance only)
```

## 1. Tracking with BizHawk (the usual setup)

The bridge script does no game logic. Four times a second it writes Game Boy work RAM to a snapshot file;
Python decodes it. Your app owns a *runtime folder* (any folder you like, e.g. `Launcher/data/gen12`).

```python
import sys; sys.path.insert(0, r"C:\Users\<you>\Ironmon\modules\gen12")
import gen12

s = gen12.Session(runtime_dir, ruleset="kaizo", attempt=12)   # ruleset: standard|ultimate|kaizo|survival
s.bridge_config()                 # writes lua/gen12_bridge_config.lua pointing the bridge at runtime_dir
# start BizHawk:  EmuHawk.exe --lua="C:\...\modules\gen12\lua\gen12_bridge.lua" "<seed.gbc>"

while app_running:                # e.g. every 250 ms on a background thread
    for ev in s.poll():           # new events; also keeps runtime_dir/state.json and events.jsonl current
        handle(ev)
    for req in s.requests():      # {"type": "roll"} when the player holds the new-seed combo ~1 s
        if req["type"] == "roll":
            new_rom = make_next_seed()                 # your pipeline, or gen12.settings.make_seed(...)
            s.new_attempt(attempt=13)
            s.load_rom(new_rom)   # the bridge opens it in BizHawk within ~1 s (client.openrom)
    s.set_overlay("Attempt 12 - Crystal Kaizo")       # one line drawn top-left in the emulator
```

The game is detected from the ROM header the bridge writes into each snapshot, so one Session handles any
of the six games. Pass `game="crystal"` to force it.

Files in the runtime folder:

| file | written by | content |
|---|---|---|
| `wram.bin` | bridge | snapshot: `G12W`, format 1, u32 frame, 16-byte ROM title, 8 KB WRAM (C000-DFFF) |
| `requests.jsonl` | bridge | `{"type": "bridge_started" | "bridge_stopped" | "roll" | "loading" | "saved", "t", "title"}` |
| `overlay.txt` | app | one line of text to show on screen; delete or empty to hide |
| `load_rom.txt` | app | a ROM path, and `keep` on a second line to keep its save; the bridge opens it and deletes the file |
| `state.json` | Session | `{"snapshot", "summary", "over"}` (see below), rewritten atomically each poll |
| `events.jsonl` | Session | every event, one JSON object per line |
| `romdata.bin` | bridge | the ROM banks holding the move, base-stat, evolution and type tables, once per loaded ROM (`romdata` setting) |
| `panel.txt` | Session | the info panel's draw list (`panel` setting; `panel = false` turns the panel off) |

The new-seed combo is the one picked in the launcher: the bridge reads `"combo"` from `Launcher/data/bindings.json`
(the `bindings` setting) every ~5 seconds, so a rebind applies without restarting BizHawk. It falls back to A + B + Start
when there's no file, or the combo isn't 2 to 4 different Game Boy buttons (L and R are GBA-only).
`bridge_config(combo=["A", "B", "Select"])` fixes the combo instead; `bridge_config(bindings=...)` points at another file.

`bridge_config(roll_command=...)` can also make the bridge run a shell command itself on the combo,
if you prefer that to polling `requests()`. The launcher polls `requests()` (Launcher/app/gen12_link.py).

### Info panel

Like the Gen 3 Ironmon Tracker, the bridge widens BizHawk's screen by 150 pixels and draws a panel to the right of
the game, with no clicks needed. It shows the Pokemon you're using (your lead, or the one out in battle):

- name, level, types, HP with a bar coloured by how much is left, status, held item (Gen 2)
- exp to the next level with a bar, the level it evolves at (or the item, trade or happiness it needs) and the next
  level it learns a move (never which move)
- its stats, and in battle its stat stages ("Atk+1 Spe-2", green up, red down)
- each move's type, PP left / max (PP Ups counted), power and accuracy. In battle the power is green when the move is
  super effective against the opponent's types, red when resisted and grey when it has no effect.

Move, growth-rate, evolution and type-chart data are read from the seed's own ROM (the randomizer rewrites those
tables in place), so they're the seed's real values. The bridge copies the three ROM banks that hold them to
`romdata.bin` when a ROM loads; `Session.poll()` builds the panel (`gen12/panel.py`) and writes `panel.txt`, which the
bridge reads every 10 frames. Colours come from the Ironmon Tracker's `[theme]` in its `Settings.ini`, which the
launcher keeps in step with its look, so Gen 1/2 matches Gen 3. `Session(..., show_panel=False)` stops writing it.
Ironmon-fair: only your own Pokemon and the opponent's types the battle shows; never an enemy party or a trainer's team.

Encounter odds: outside trainer battles, when there's room above the moves, the panel adds a line for the map you're
on, such as "7 met: Pidgey 57% Rattata 29% +1": how many wild Pokemon you've met here this run, and each species'
share. The tracker counts each wild battle once, when it ends (at the start the enemy slot can still hold the last
Pokemon), in `Tracker.run["encounters"]` = `{map name: {species: count}}`, which is also in `summary()` and so in
`state.json`. `gen12/encounters.py` has `odds()` (with a Good-Turing "next is new" %) for the launcher. Ironmon-fair:
only encounters you've had are counted; the seed's encounter tables are never read. The line is fitted in pixels with
the panel font's width table (`panel.text_width`, checked against the font in tests).

`python tools/preview_panel.py [panel.txt] --out preview.png` draws the panel the way BizHawk does (9 px Franklin
Gothic Medium, whose widths match a live BizHawk screenshot) and lists any text that runs into its neighbour or past
the panel. With no file it draws sample states, including the widest values (Lv 100, 999 stats, 12-letter moves,
7 stat stages). `tests/test_panel.py` runs the same check, so a layout change that overlaps fails the tests.

### Saves

BizHawk keeps a Game Boy game's in-game save in `BizHawk\Gameboy\SaveRAM\<ROM name>.SaveRAM` and normally
writes it only when the ROM closes. The bridge handles saves so a run never loses or inherits one:

- **New seed, blank save.** `s.load_rom(path)` closes the current ROM, moves any existing save for `path` aside as
  `<ROM name>.SaveRAM.previous` (an older `.previous` is renamed with a date stamp; nothing is deleted), then opens it.
- **Continue.** `s.load_rom(path, keep_save=True)` opens the ROM with its save as it is.
- **Written while you play.** Every `flush_every` frames (60) the bridge hashes cartridge RAM. Once it has changed and
  then held still for one check (the game finished saving), it calls `client.saveram()` and adds `{"type": "saved"}`
  to `requests.jsonl`. Where the core has no `CartRAM` memory domain it flushes every `flush_fallback` frames (1800).
- **Where.** `bridge_config(saveram_dir=...)` points the bridge at another SaveRAM folder; the default is
  `BizHawk/Gameboy/SaveRAM/` beside the module folder.

## 2. Tracking with an embedded emulator

If the app runs its own Game Boy core, skip the bridge and give the tracker a memory reader:

```python
tr = gen12.Tracker("crystal", gen12.CallableMemory(lambda addr, n: core_read(addr, n)), ruleset="kaizo", attempt=12,
                   sink=lambda ev: log(ev))
events = tr.update()          # call a few times per second
tr.state(); tr.summary()      # same shapes as state.json
tr.reset(attempt=13)          # after loading a new seed
```

`core_read(addr, n)` must return bytes for Game Boy addresses C000-DFFF with **WRAM bank 1** at D000
(on GBC, read the WRAM array at offset `addr - 0xC000`, not the CPU bus, so bank switches can't confuse it).
`gen12.WramImage(bytes)` wraps a raw 8 KB or 32 KB WRAM dump.

## 3. Events

Every event has `type`, `t` (unix time), `game`, `gen`, `ruleset`, `attempt`.

| type | extra fields | when |
|---|---|---|
| `session` | | tracking (re)started |
| `new_game` | `player` | trainer ID changed or play time went backwards (new save / new seed) |
| `starter` | `mon` | first Pokemon received |
| `caught` | `mon` | a new Pokemon joined the party |
| `level_up` | `slot, species, from, to` | |
| `evolved` | `slot, from, to` | species changed (same DVs and OT) |
| `moves` | `slot, species, moves, learned, forgot` | moveset changed |
| `badge` | `badge, count` | |
| `location` | `location {group, id, name}` | map changed |
| `battle_start` | `battle` | |
| `battle_end` | `battle, outcome` | outcome: `won`, `lost` (trainer); `caught`, `defeated`, `fled`, `lost` (wild) |
| `boss_defeated` | `trainer {class_id, class, const, id}` | gym leader, Elite Four, rival, champion, Red |
| `faint` | `slot, species, level, location, playtime, battle` | a party Pokemon hit 0 HP (seen twice in a row) |
| `game_over` | `result: lost/won, reason, summary` | run ended; nothing more is emitted until `new_game`/`reset` |

When the run ends depends on the ruleset (`rules/rules.json` `run_ends`): Standard/Ultimate end when the
whole party has fainted (or the player blacks out); Kaizo/Survival end on the first faint. Override with
`Session(..., run_ends="party_wipe")` or `tracker.rules["run_ends"] = ...`.

Wins: Gen 1, beating the Champion (RIVAL3 in the Champion's Room) or entering the Hall of Fame;
Gen 2, beating Red (Mt. Silver).

### Snapshot (`state.json` → `snapshot`, `tracker.last`)

```json
{"game": "crystal", "gen": 2,
 "player": {"name": "ASH", "id": 12345, "money": 3000},
 "playtime": 3723, "badges": {"count": 2, "names": ["Zephyr", "Plain"], "bits": 5},
 "location": {"group": 2, "id": 5, "name": "..."},
 "party": [{"slot": 1, "species": {"id": 4, "name": "Charmander", "dex": 4}, "nickname": "CHARMANDER",
            "level": 5, "hp": 20, "max_hp": 20, "status": null,
            "stats": {"atk": 50, "def": 51, "spe": 52, "spa": 53, "spd": 54},
            "moves": [{"id": 10, "name": "Scratch", "pp": 35, "pp_ups": 0}],
            "dvs": {"hp": 6, "atk": 10, "def": 5, "spe": 3, "spc": 12}, "ot_id": 12345, "exp": 135,
            "held_item": null, "happiness": 70, "shiny": false}],
 "battle": {"kind": "trainer", "player_slot": 1, "enemy_slot": 1, "player_mon": {...}, "enemy_mon": {...},
            "trainer": {"class_id": 1, "class": "Leader", "const": "FALKNER", "id": 1},
            "enemy_party": [{"slot": 1, "species": {...}, "level": 12, "hp": 30, "max_hp": 30, "moves": [...], "held_item": null}]},
 "bag": [{"id": 1, "name": "Master Ball", "qty": 3}]}
```

Gen 1 differences: stats are `atk, def, spe, spc`; mons also have `types`; no `held_item`, `happiness`, `shiny`.
`battle.kind` is `none`, `wild`, `trainer` (or `lost` for a Gen 1 blackout). Party HP of the Pokemon in battle
is taken from the battle struct, so it is live.

`summary`: `{game, ruleset, attempt, started, ended, starter, max_level, deaths: [{species, level, location, opponent}],
bosses, trainers_beaten, result, badges, playtime, location, party}` — enough for an attempts log row.

## 4. Rulesets and seeds

`manifest.json` lists, per game and ruleset, the patches the ROM needs, an optional one-time "source ROM"
settings file, and the settings files to run in order for every seed. Paths are relative to modules/gen12.

| | Standard / Ultimate | Kaizo | Survival |
|---|---|---|---|
| Red / Blue / Yellow | PART 1, then PART 2 | PART 1, then PART 2 | PART 1 (Survival), then PART 2 |
| Crystal | patch, then Std/Ult string | patch, 60% source (once), then Kaizo | patch, 60% source (once), then Survival |
| Gold / Silver | Std/Ult string (unofficial) | 60% source (once), then Kaizo (unofficial) | 60% source (once), then Survival (unofficial) |

- PART 2 only changes the EXP curve (Medium Slow → Slow); Gen 1 has no fluctuating curve. With the optional
  Gen 1 pseudo-fluctuating patch, PART 1 alone is enough (`with_growth_patch` in the manifest).
- The 60% source ROM is the gist's workaround for Kaizo/Survival's 60% level boost: +6% then +50%.
- **Original** (all six games): the vanilla ROM, no randomizer and no patches (not even Crystal's growth patch).
  Its recipe has no steps; `make_seed` just copies the ROM to the seed path, never touching the original.
  `run_ends` is `final_boss`: faints and blackouts are logged, and the run ends only by beating the Champion (Gen 1)
  or Red (Gen 2), or by losing that fight. Launcher: add `original` to `catalog.RULESET_INFO` for Gen 1/2 and treat
  an empty `steps` list as "play the ROM as is". Original saves must persist across sessions (see SAVES.md).
- Super Kaizo exists only for Gen 1, is marked untested by its author and needs a mid-run re-randomize,
  so the module has its rules (`rules.ruleset(1, "superkaizo")`) but no seed recipe.

Python:

```python
gen12.settings.recipe("crystal", "kaizo")      # {'patches', 'source', 'steps', 'official', 'notes'}
gen12.settings.make_seed("yellow", "kaizo", rom, out_gbc, java, jar, work_dir)   # runs the ZX CLI passes
gen12.rules.ruleset(2, "kaizo")                # {'name', 'summary', 'run_ends', 'rules': [{id, title, text, keywords, from}]}
gen12.detect_file(rom_path)                    # 'red' ... 'crystal' or None
```

`make_seed` caches the Gen 2 60% source ROM in `work_dir` and keeps the Gen 1 PART 1 log as `<seed>.part1.log`
(the PART 1 log is the one listing randomized species and moves). It is tested with the randomizer mocked;
it has not run against a real ROM yet.

CLI (from modules/gen12): `python -m gen12 watch <runtime_dir>`, `rules 2 kaizo`, `recipe crystal kaizo`,
`make-seed ...`, `detect <rom>`, `selftest`.

## 5. What the owner needs to provide

- ROMs, placed by the launcher's conventions (manifest `default_rom`: `ROM/Yellow/Yellow.gb`, `ROM/Crystal/Crystal.gbc`, ...).
  English (US) versions only: Japanese and European versions use different RAM addresses.
- **Crystal:** the pseudo-fluctuating growth patch (`.bps`) for his Crystal version, from the links in
  manifest `patches.pseudo_fluct_crystal`, applied before randomizing. Without it, Pokemon can evolve into legendaries.
- Gen 1: nothing extra (the two-pass method needs no patch).

## 6. How it was verified, and limits

- Addresses come from pret's generated symbol files (`symbols` branches of pokered, pokeyellow, pokegold,
  pokecrystal); Crystal 1.0 and 1.1 have identical WRAM, which the build checks. Struct field offsets in
  decode.py are tested against pret's per-field labels for every game.
- The bridge script is run in tests inside BizHawk's own `lua54.dll` with the BizHawk API mocked, and its
  snapshot is decoded by Python.
- Event logic is tested on synthetic memory laid out per pret's structs (starter → level up → badge → boss
  win → faint → game over, wipe rules, evolution, catches, Gen 1 and Gen 2 wins, new-game detection).
- All 7 settings strings pass ZX's CRC check, match the launcher's catalog, and decode to the expected
  settings (50% levels, Slow-curve PART 2, +6% prereq, Force Change off in Gen 1, Keep Field Move TMs in Gen 2).
- Not yet run against a real game: there are no Gen 1/2 ROMs on the PC. The first real session is the test;
  `python -m gen12 watch <runtime_dir>` shows events live while playing.
