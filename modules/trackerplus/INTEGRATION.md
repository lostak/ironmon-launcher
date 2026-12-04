# Tracker Plus: integration guide

Four original Ironmon Tracker extensions, in pure Lua using only the Tracker's own API (Tracker 9.4.0). They need no
libraries, other files or network access. Each one fills a gap the Tracker doesn't cover. Built 2026-12-04.

| Extension (file) | Where it shows | What it shows |
| --- | --- | --- |
| **Boss Level Check** (`TPBossCheck.lua`) | A new slot in the tracker's rotating info box, outside battle only | The next gym leader, Elite Four member or champion you haven't beaten, and their estimated ace level under your ruleset compared with your lead's level. Example: "Next: Leader Wattson" / "Ace ~Lv 38, you 30 (-8)". |
| **Level Planner** (`TPLevelPlanner.lua`) | Info-box slot, outside battle | Your lead's exp to the next level, its evolution level or method, and the next level at which it learns a move. Example: "Lv 18: 342 exp to Lv 19" / "Evolves Lv 20, move Lv 21". |
| **Run Timeline** (`TPTimeline.lua`) | Info-box slot showing the newest event for 12 s, plus a full "RUN TIMELINE" screen (opened from the extension's Options button) | A timestamped log of the run: badges, boss wins, evolutions, levels, faints (with the opponent's name) and lead changes. Badges are read from game memory and only count on a map where a badge can be earned, so loading a save never logs one. |
| **Coverage** (`TPCoverage.lua`) | Info-box slot (in and out of battle), plus a full "LEAD COVERAGE" table (Options button, 2 pages) | Type by type, the best multiplier your lead's damaging moves reach and the move that does it. Summary: "Coverage: 2x 9, 1x 6, 0.5x 1, 0x 1" / "Can't hit: GHO  Res: STE". Fixed-damage, OHKO and typeless moves don't count; Hidden Power counts once its type is marked. Best move = highest multiplier, then power x STAB. |
| **Lead Details** (`TPLeadDetails.lua`) | Info-box slot, in and out of battle, while you look at your own Pokemon; two pages, 4 s each | Page 1: nature with its raised and lowered stat, and what the ability does ("Adamant: +Atk -SpA" / "Intimidate: foe Atk -1 on entry"). Page 2: exp to the next level with %, evolution and next move level (left out when Level Planner is on, since it shows the same). On its first run it also turns on two Tracker options that are off out of the box (the exp bar, and stat numbers coloured by nature), once; the player can turn them off again. On by default. |

## Ironmon-fair

- **Boss Level Check** never reads the boss's party from the ROM or from memory. It uses the vanilla ace levels from
  the public pret decompilations, plus the level modifier that the ruleset itself publishes
  (`modules/rulesets/manifest.json` key_settings.trainersLevelModifier, applied once per randomizer pass, the way the
  randomizer does it). For "Next boss" it uses the Tracker's own defeated-trainer flags. The result is labelled "~",
  because the randomizer can still vary levels.
- **Level Planner** shows exp to the next level, which the in-game summary also shows. The evolution and move levels
  are ones the Tracker already displays. It never names an upcoming move.
- **Run Timeline** records only what already happened to the player.
- **Coverage** reads only your own Pokemon's moves and the type chart (the Tracker's own Gen 3 chart, with an
  identical built-in copy as fallback; a test checks they match). It never looks at the enemy.

## Not duplicated (the Tracker or an existing extension already does these)

- Move contact, priority and summary
- Type effectiveness
- The catch-rate screen
- Battle details (weather, screens)
- Damage calcs (CalcAtk, HP Ruler and the variable-damage extensions)
- The Tracker's Coverage Calculator counts Pokemon (dual types included) for move types you pick, on its own
  screen. Coverage here is per defending type, for the lead's real moves, always in the info box, and names the
  best move, so the two complement each other.
- Badge display

For that reason I left out "damage ranges" and "catch odds" from the original idea list.

## Mode detection (Boss Level Check)

The extension guesses the ruleset (kaizo, survival, superkaizo, ultimate, doubles or standard) from the file name of
the Tracker's randomizer settings file. It can be overridden in its Options form, which also offers "vanilla". When
the mode is unknown, it shows "Vanilla ace Lv N".

## Files

| Path | What |
| --- | --- |
| `extensions/*.lua` | The five extensions, each self-contained. |
| `data/bosses.json` | Generated boss table (id, name, location, vanilla ace level) for emerald, rs and frlg. |
| `tools/build_data.py` | Rebuilds `bosses.json` and the generated block in `TPBossCheck.lua` (between `-- BEGIN GENERATED` and `-- END GENERATED`) from `_src/` and the rulesets manifest. Use `--fetch` to re-download the pret headers. |
| `_src/` | pret `trainer_parties.h`, `opponents.h` and `trainers.h` for the three games (source data, not shipped). |
| `catalog_entries.json` | Entries for `mods/data/catalog.json`, in its schema. |
| `tools/export_for_mods.py <dest>` | Writes `<dest>/<id>/files/<Key>.lua` and `LICENSE` (the app's MIT license) for each entry. |
| `tools/live_check.py` | Live check in a private copy of BizHawk + Tracker (see "Live check" below). |
| `tests/` | `test_trackerplus.py` (32 tests), `mock_tracker.lua` and `lua_run.py`. |

## Tests

```
python -m unittest discover -s modules\trackerplus\tests
```

The extensions run in BizHawk's own `BizHawk\dll\lua54.dll` (loaded with ctypes) against a mock Tracker, so the tests
need no Lua install. They skip if BizHawk isn't there. They cover:

- the boss math and ordering, mode detection and the options form
- the planner's lines
- the timeline's diffing, persistence and paging
- line widths, so every line fits the 2-line info box
- carousel lifecycle: the slot is appended, and on unload it is removed, or replaced with a stub so the list stays
  contiguous
- the catalog and export
- an API-compatibility check that every Tracker global and function the extensions call exists in the installed
  Tracker source

**Not yet done: a live check in BizHawk.** It is waiting until BizHawk is free.

## For the mods owner (modules/mods)

1. Add the four items in `catalog_entries.json` to `mods/data/catalog.json`.
2. Run `python modules\trackerplus\tools\export_for_mods.py modules\mods\bundled\tracker`. It refuses to overwrite a
   folder that contains files it didn't write.
3. Run `python modules\mods\tools\index_bundled.py` to refresh the sha256 index.
4. Add a line to `THIRD_PARTY.md`: these are the app's own MIT extensions, not third-party.

The extensions use `TrackerAPI.getExtensionSetting` and `saveExtensionSetting` under their own names. They don't need
`requiredExtKeys`. No `Settings.ini` changes are needed beyond the normal enable flag.

## Run Timeline file (for the launcher and stats)

The timeline is saved to `Ironmon-Tracker\extensions\TPTimeline.txt`, as UTF-8 text:

```
run\t<romHash>-<trainerID>
<playtime seconds>\t<lead level>\t<kind>\t<text>
```

- `kind` is one of: badge, boss, evolve, level, faint, lead, start.
- When a new run is detected, the old file is moved to `TPTimeline_previous.txt`.
- Stats could read it to build per-run timelines. Nothing does yet.

## Live check (2026-12-04)

All five extensions were run in BizHawk 2.10 + Tracker 9.4.0 on a LeafGreen save, in a separate copy of BizHawk and the Tracker
(C:\Users\<you>\IronmonLiveCheck). Two fixes came out of it: Lead Details no longer repeats Level Planner's exp page, and the
Timeline no longer logs "Badge 1 earned" each time a save loads (FRLG's intro shows the party before the save's badges load).
For a copy that doesn't write into the real install, point `ironmon_tracker\knownworkingdir.txt` and the paths in
`ironmon_tracker\NewRunProfiles.json` at the copy, and clear `Active_Profile` in its Settings.ini.

`tools/live_check.py --rom <rom.gba> --save <file.SaveRAM> [--seconds 90]` does all of that: it builds or reuses the
private copy, puts the current extensions in, loads the save, grabs the BizHawk window every 2 s, writes
`shots\<time>\infobox.png` (each distinct info-box state) and checks that nothing in the real Tracker, `Launcher\data`
(apart from the launcher's browser profile) or BizHawk changed. It refuses to start while any BizHawk is running,
because the launcher can take over a new BizHawk window as the game. Run it only with the launcher and BizHawk closed.
