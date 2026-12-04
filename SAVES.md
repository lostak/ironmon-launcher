# Saves audit: in-game saves across every game, ruleset and launch path

Date: 2026-12-04. Scope: BizHawk 2.10 as configured here, the launcher (read only), modules/gen12, packaging, backup, git.
Tests: `tests/test_saves.py` (19 tests, run by `python tests/run_tests.py`). Items marked **known issue** have a test
that fails until the fix lands. When a fix lands, its test reports "newly fixed": then delete its `@known_issue` line.

## How saves work today

| What | Where |
|---|---|
| GBA save (Gen 3) | `BizHawk/GBA/SaveRAM/<ROM name without extension>.SaveRAM` |
| GB / GBC save (Gen 1/2) | `BizHawk/Gameboy/SaveRAM/<ROM name>.SaveRAM` (BizHawk system `GB_GBC_SGB`) |
| Backup BizHawk keeps | `<name>.SaveRAM.bak` (`BackupSaveram: true`) |
| Savestates | `BizHawk/<system>/State/<name>.<core>.QuickSave<n>.State` |
| ROM name, Gen 3 | `Ironmon-Tracker/<stem> AutoRandomized.gba` |
| ROM name, Gen 1/2 | `Launcher/data/seeds/<stem> AutoRandomized.gb(c)` |
| `<stem>` | `"<Game> <Ruleset>"` (Emerald Kaizo keeps the legacy `RSE Kaizo`) |

The save name depends only on the ROM file name, so **one save per game and ruleset**. Every combination has its own
file (tested across all of them). Every new seed reuses that name, so the launcher has to move the old save away.

BizHawk writes SaveRAM to disk **only when the ROM closes** or BizHawk exits cleanly. Here `AutosaveSaveRAM` is false
and `FlushSaveRamFrames` is 0. The Lua call `client.saveram()` writes it on demand.

## Scenario by scenario

| Scenario | Gen 3 | Gen 1/2 | Test |
|---|---|---|---|
| New seed from the launcher | OK: `clear_save` moves the save to `.previous` | OK (same) | `test_new_seed_starts_blank_*` |
| Continue | OK: save kept | OK | `test_continue_keeps_the_save` |
| J+K+Enter in game | OK, but deletes the older `.previous` (#2) | **Fixed today** in modules/gen12 (was: the new seed opened with the old save) | `test_gen12_roll_*`, `test_gen3_roll_never_deletes_a_save` |
| Second and later new seeds | **Older save lost** (#2) | Fixed for J+K+Enter; launcher path still #2 | `test_two_new_seeds_keep_both_old_saves` |
| Original ruleset | **Older playthrough lost** after two new attempts (#2) | same | `test_original_never_loses_a_save` |
| Crash, hard kill, power cut | **In-game saves since the game opened are lost** (#1) | **Fixed today**: the bridge flushes | `test_gen3_saves_are_flushed_while_playing`, `test_gen12_bridge_flushes_in_game_saves` |
| Reset or archive attempts | OK: saves untouched | OK | `test_resetting_attempts_leaves_saves_alone` |
| Mods that patch the ROM | OK: patches go into the source ROM; the seed name, and so the save name, doesn't change | OK | (name tests) |
| Savestates on a new seed | Old seed's states stay loadable on the new seed (#5) | same | `test_new_seed_moves_savestates_aside` |
| OneDrive backup | Attempt log only, no saves (#6) | same | `test_backup_includes_saves` |
| Git | OK: `/BizHawk/` and `/Launcher/data/` are ignored | OK | `test_git_never_tracks_saves` |
| Packaging | **Fixed today**: every save name is excluded (`.SaveRAM`, `.previous[-date]`, `.bak`, `AutoSaveRAM`, `.State`) | same | `test_packaging.test_excluded` |
| Second BizHawk | `launch()` refuses while one is open | same | `test_launch_refuses_a_second_bizhawk` |
| Two runs of the same game + ruleset | **Not possible**: one ROM, save and counter (#8) | same | `ParallelRuns` |

## Findings and fixes

### #1 Hard kill loses Gen 3 in-game saves (high)
Nothing writes SaveRAM until the ROM closes, so a BizHawk crash, a Task Manager kill or a power cut loses every in-game
save since launch. Original playthroughs lose the most.
**Fix (launcher, LauncherBridge.lua):** do what the Gen 1/2 bridge now does. Every 60 frames, hash cart RAM
(`memory.getmemorydomainlist()` gives `SRAM` or `Flash` on mGBA). When the hash has changed and then held still for one
check, call `client.saveram()`. Without such a domain, flush every 30 s. Don't use BizHawk's own `AutosaveSaveRAM`:
it writes a separate `.AutoSaveRAM.SaveRAM` and asks a question on the next load.

### #2 A save is deleted on the second new seed (high for Original)
`core.clear_save` does `os.replace(save, save + ".previous")`, and `LauncherBridge.lua` does `os.remove(p..".previous")`
then a rename. Either way, only one old save survives. For Original, where the save *is* the run, the second new
attempt destroys the first playthrough.
**Fix:** before moving, if `.previous` exists, rename it to `.previous-YYYYmmdd-HHMMSS` (add `-2`, `-3` if taken).
Never delete. `gen12_bridge.lua` `moveSaveAside` is the reference. Optional: prune date-stamped copies past 20 per stem,
oldest first, but never for Original.

### #3 Gen 1/2 J+K+Enter kept the old save (fixed in modules/gen12)
`gen12_link` reacts to a roll by calling `core.roll` and `session.load_rom`, which never cleared the save. BizHawk would
open the new seed with the last attempt's save (Original is worse: every attempt uses the same file).
**Fixed:** `Session.load_rom(rom)` now means "open with a blank save". The bridge closes the old ROM, which makes BizHawk
write its save, then moves `<name>.SaveRAM` aside (date-stamping an older `.previous`) and opens the new seed.
`load_rom(rom, keep_save=True)` keeps the save. No launcher change is needed. Optionally, the launcher can pass
`session.bridge_config(saveram_dir=os.path.join(core.BIZHAWK, "Gameboy", "SaveRAM"))`; the default is the same folder,
found from the module's location.

### #4 Gen 1/2 crash safety (fixed in modules/gen12)
`gen12_bridge.lua` now watches cart RAM (`CartRAM` on Gambatte, SameBoy and GBHawk) and calls `client.saveram()` once
an in-game save has settled. That's one write per save, none while nothing changes, and a 30 s fallback without the
domain. Each flush adds a `{"type":"saved"}` line to the requests file. `gen12_link` ignores types it doesn't know.

### #5 Savestates survive a new seed (low)
`BizHawk/GBA/State/<stem>…State` from the old seed can be loaded on the new one. It's harmless for fairness, since
savestates aren't Ironmon-legal anyway, but confusing.
**Fix:** in `clear_save`, also move `State/<name>.*.State` aside the same way.

### #6 Backup has no saves (medium, for Original)
`backup.py` copies the attempt log only. A disk failure loses an Original playthrough.
**Fix:** copy `BizHawk/*/SaveRAM/*.SaveRAM` into `Attempt log backup/saves/`, using `_copy_if_newer`. They're 32–128 KB
each. Leave the `.previous` copies out, or keep the newest 5 per stem.

### #7 Write safety
OK. `clear_save` and the bridges use `os.replace` / `os.rename`, which are atomic on the same volume, and `state.json`
is written through `save_json` (`.tmp` then `os.replace`), so a crash can't leave half a file. One gap: `roll()` writes
the Gen 3 `Attempts.txt` with a plain `open(..., "w")`; use `write_atomic` there too.

## Part 2: parallel runs (#8)

the owner wants several runs at once: the same game and ruleset twice, the same game in different rulesets, and
different games. Different games or rulesets already have separate ROMs, saves, attempt files and state slots, so
switching between them with Continue works today (tested). The **same game and ruleset twice** is impossible, because
the ROM name, save, `Attempts.txt`, Tracker notes (`.tdat`), `state.json` profile and NewRunProfiles entry are all keyed
by game + ruleset.

### Design: everything keyed by a run ID
- `Launcher/data/runs/<run_id>/run.json`: `{id, game, ruleset, created, attempt, status, last_played}`. `run_id` is
  short and unique (e.g. `r7k2q`). Written with `write_atomic`.
- Stem per run: `"<Game> <Ruleset> run-<run_id>"`. It gives:
  - Gen 3: settings file `Settings/<stem>.rnqs`, so the Tracker names the ROM `<stem> AutoRandomized.gba`. Save,
    `Attempts.txt` and `.tdat` all follow from that name.
  - Gen 1/2: seed `data/seeds/<stem> AutoRandomized.gbc`, so the save is unique.
- Tracker profile: one NewRunProfiles entry per run (GUID `launcher-<run_id>`). Point `Settings.ini` at it on launch.
- Attempt numbering: one counter per run. Attempt log ids become `<game>-<ruleset>#<n>` for the default run (so
  history doesn't change) and `<game>-<ruleset>@<run_id>#<n>` for the others. Stats group by game + ruleset and can
  filter by run.
- J+K+Enter applies to the run that is open in BizHawk: the bridge config carries the run ID, and `roll` takes it.
- The default run is the current single slot, migrated as run `main` with the legacy stem, so nothing is renamed.
- API the tests expect: `new_run(game, rs)`, `list_runs()`, `run_rom(id)`, `run_attempts_file(id)`,
  `run_attempts(id)`, `roll_run(id)`, `launch_run(id, new_seed=False)`.
- UI: the Play card shows the runs for the chosen game + ruleset (Continue each, New run, Archive run).

### Two BizHawk windows at once (stretch goal: not recommended yet)
`launch()` refuses a second BizHawk, which is the safe default. Running two would need:
- `--config=<run folder>/config.ini` per instance, because both would otherwise write BizHawk's `config.ini` on exit
  and the last one wins.
- Separate Tracker `Settings.ini` and NewRunProfiles. The Tracker reads them from its own folder, so this needs a second
  Tracker copy per instance.
- Per-instance command, overlay and event files, plus a run ID in every event.
- Window docking for two windows.

The risks are config clobbering and mixed-up events, which would put attempts in the wrong run. Run switching (one
BizHawk, many runs) gives nearly all the benefit; do that first.

## Fixed today in my modules
- `modules/gen12/lua/gen12_bridge.lua`: blank save on every new seed it loads, never deletes a save, crash-safe flush.
- `modules/gen12/gen12/session.py`: `load_rom(rom, keep_save=False)`, `bridge_config(saveram_dir=…)`.
- `modules/gen12/tests`: 5 new tests (blank save and rotation, keep, flush once settled, timed fallback, config).
- `modules/packaging/build.py`: `SAVE_RE` excludes every save and savestate name.
- `tests/test_saves.py`: 19 tests. 11 pass and 8 are known issues (#1, #2 ×3, #5, #6, #8 ×2).
- `tests/test_catalog_manifests.py`: the "known" set counts the gen12 Original rulesets.

## Status (later on 2026-12-04)
The launcher has landed #1 (settle-then-flush loop in LauncherBridge.lua), #2 (`set_aside`: date-stamped, never
deletes, also in the Gen 3 bridge), #5 (savestates set aside) and #6 (backup copies `saves\<system>\`). Their
`@known_issue` markers are gone and the tests pass.

#8 parallel runs has also landed. Extra runs are registered in `Launcher/data/runs.json` and use the ruleset id
`<ruleset>@<run id>`. The default run keeps its old names. The API is `new_run`, `list_runs`, `run_info`, `run_rom`,
`run_attempts_file`, `run_attempts`, `roll_run`, `launch_run`, `archive_run` and `rename_run`. One BizHawk at a time:
to switch runs, Continue another run. `tests/test_saves.py` `ParallelRuns` now covers:
- two runs of the same game and ruleset (emerald-original): separate ROM, save and counter; rolling run a leaves run b
  and the main run at their counts; a new seed in run a sets aside only run a's save
- runs across rulesets and games (Gen 3, 1 and 2, with two extra runs plus the main run of each): nothing shared,
  `list_runs` filters by game
- Continue opens the chosen run's ROM with its save
- `archive_run` hides the run but deletes nothing, refuses the main run, and refuses the run open in BizHawk
- `rename_run`: trims, caps at 40 characters, and refuses the main run

No known issues are left: the suite is 74 OK.

## For the launcher owner, in order (original list)
1. #2: rotate `.previous` with a date stamp, in `core.clear_save` and `LauncherBridge.lua` `moveSaveAside`.
2. #1: settle-then-flush loop in `LauncherBridge.lua`.
3. #6: back up SaveRAM.
4. #8: runs registry (above).
5. #5: savestates.
