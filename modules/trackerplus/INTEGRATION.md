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
| **Encounter Odds** (`TPEncounterOdds.lua`) | Info-box slot when the route you're on has wild encounters counted (outside trainer battles), plus a full "ODDS: <ROUTE>" screen (Options button) | Counts every wild Pokemon you meet, per route and per area (walking, surfing, each rod, rock smash), for this seed only. Box: "Route 102 Walking: 14 met" / "Zubat 57% Geodude 29% +1". Screen: each area with every species, its count and share, "Next is new: ~7%" and "up to N more" species (slots minus species met). Each wild Pokemon counts once (by its personality), only after the Tracker has worked out where it came from; trainer and static battles never count. |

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
- **Encounter Odds** counts only wild Pokemon you have met. It never reads the seed's encounter tables (and never the
  Tracker's vanilla route data, which a randomized seed doesn't follow). Its only game fact is the number of encounter
  slots each kind of area has (12 walking, 5 surfing, 2/3/5 for the rods, 5 rock smash), the same in every seed. "Next
  is new" is the Good-Turing estimate: the share of encounters on that route that were a species met only once.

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
| `extensions/*.lua` | The six extensions, each self-contained. |
| `data/bosses.json` | Generated boss table (id, name, location, vanilla ace level) for emerald, rs and frlg. |
| `tools/build_data.py` | Rebuilds `bosses.json` and the generated block in `TPBossCheck.lua` (between `-- BEGIN GENERATED` and `-- END GENERATED`) from `_src/` and the rulesets manifest. Use `--fetch` to re-download the pret headers. |
| `_src/` | pret `trainer_parties.h`, `opponents.h` and `trainers.h` for the three games (source data, not shipped). |
| `catalog_entries.json` | Entries for `mods/data/catalog.json`, in its schema. |
| `tools/export_for_mods.py <dest>` | Writes `<dest>/<id>/files/<Key>.lua` and `LICENSE` (the app's MIT license) for each entry. |
| `tools/live_check.py` | Live check in a private copy of BizHawk + Tracker (see "Live check" below). |
| `tests/` | `test_trackerplus.py` (36 tests), `mock_tracker.lua` and `lua_run.py`. |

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

## Which ROMs a tracker can read (`support.py`)

`support.check(path_or_bytes)` (a .zip holding one ROM works too) returns `{tracker: "ironmon-tracker" | "gen12" |
None, supported, verified, game, version, reason}`, so the launcher can start a game the tracker can't read without the
Lua instead of getting the Tracker's "This game is unsupported" popup. Gen 3 reads the installed Tracker's own
`GameSettings.RomVersions` each time (game code at 0xAC plus the word at 0xBC, exactly as the Tracker matches), so a
Tracker update is picked up. Gen 1/2 goes to `modules/gen12/gen12/support.py` (pret SHA-1s of the English carts are
"verified"; Japanese carts are unsupported; other files of a known title are supported but unverified).

Audit (2026-12-07), Tracker v9.4.0: every English release the launcher offers is supported in full: Ruby and
Sapphire 1.0/1.1/1.2, Emerald, FireRed 1.0/1.1 (plus its Spanish, Italian, French, German and Japanese releases) and
LeafGreen 1.0/1.1; the owner's Ruby (U) 1.1, Emerald and LeafGreen 1.1 all check as supported. Not supported by the
Tracker: non-English Ruby, Sapphire, Emerald and LeafGreen. Gen 1/2: the English Red, Blue, Yellow, Gold, Silver and
Crystal (1.0, 1.1, Australia). All Tracker Plus extensions cover Ruby/Sapphire, Emerald and FireRed/LeafGreen.

## Encounter Odds file

Saved to `Ironmon-Tracker\extensions\TPEncounterOdds.txt` (UTF-8), started over for each new seed:

```
run\t<romHash>-<trainerID>
<mapId>\t<area>\t<pokemonID>\t<count>
```

`area` is the Tracker's `RouteData.EncounterArea` value (Walking, Surfing, Underwater, RockSmash, Old Rod, Good Rod,
Super Rod). Encounter Odds hasn't been live-checked in BizHawk yet: the launcher was in use, so it was tested against
the mock only.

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
