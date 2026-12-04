# Mods module: integration guide

Optional mods for Ironmon runs, in two kinds:

- **ROM patches** (`.ips`, `.bps`, `.ups`) applied when a seed's source ROM is built, after the
  ruleset's own patches (Smart AI...) and before the 60% prereq / randomizer.
- **Ironmon Tracker extensions** (`.lua`, or an extension's release `.zip`) installed into
  `Ironmon-Tracker\extensions` and switched on in the tracker's `Settings.ini`.

Python 3 stdlib only, uses `modules\romtools` for ROM identification and IPS/BPS. Never downloads
anything at run time and never touches ROMs except to write the modded copy. Built 2026-12-04.

## Files

| Path | What |
| --- | --- |
| `ironmods/` | The package. `library.py` (list/add/enable/order/check/tracker sync), `build.py` (seed-build step), `formats.py` (UPS, patch effects, overlap detection), `tracker.py` (extensions folder, Settings.ini), `catalog.py`. |
| `data/catalog.json` | 37 known mods: 15 ROM patches (3 of them follower ROM hacks) and 22 tracker extensions (the Tracker wiki's verified list plus Roguemon/NatDex/Archipelago). Links, sha1 of the official release files, Ironmon category, ruleset fit, conflicts. |
| `bundled/tracker/<id>/` | 9 MIT-licensed extensions shipped ready to install (`files/` + `LICENSE`). `bundled/index.json` = sha256 of every file, checked before install. |
| `THIRD_PARTY.md` | Attribution for the bundled extensions and why the rest aren't bundled. |
| `tools/index_bundled.py` | Rebuilds `bundled/index.json` after updating a bundled mod. |
| `tests/test_mods.py` | 47 tests (one runs the Lua follower spec). |

User data (created on first use) lives in `C:\Users\<you>\Ironmon\Mods\`:

```
Mods\                 drop zone: any .ips/.bps/.ups/.lua/.zip put here is imported by lib.scan()
Mods\patches\         ROM patches the user added (renamed <sha1-8>_<name>)
Mods\extensions\<id>\ tracker extensions the user added (unzipped)
Mods\built\<Game>\    modded ROMs (cache; rebuilt on demand; clean_built() trims it)
Mods\removed\         replaced or removed mod files (moved, never deleted)
Mods\mods.json        state: enabled, order, user files, what was installed into the tracker
```

## API

```python
import sys
sys.path.insert(0, r"C:\Users\<you>\Ironmon\modules\mods")
import ironmods

lib = ironmods.Library()        # keep one per process: it caches patch analysis (1-2 s per 16 MB ROM)
```

| Call | Returns / does |
| --- | --- |
| `lib.list(kind=None, game=None)` | List of mod dicts (below). ROM patches first in apply order, enabled ones numbered. |
| `lib.get(id)` | One mod dict. |
| `lib.scan()` | Imports files dropped in `Mods\`. `{"added": [mod], "errors": [{"file","error"}]}`. Call when the tab opens. |
| `lib.add_file(path)` / `lib.add_bytes(name, data)` | Add a picked / uploaded file. `{"added": [mod, ...]}` (a zip can hold an extension and a patch). |
| `lib.set_enabled(id, on)` / `lib.set_enabled_many({id: bool})` | Turn mods on/off together. Extensions are installed/enabled in the tracker at once if BizHawk is closed; otherwise `result["tracker"]["pending"]` is true and they go in on the next `sync_tracker()`. |
| `lib.move(id, index)` / `lib.set_order([ids])` | ROM patch order (index 0 = applied first). |
| `lib.set_target(id, game, version=None)` | For a user patch whose game couldn't be detected (plain IPS with no game in its name). |
| `lib.remove(id)` | Removes a user-added mod (file moved to `Mods\removed`). Bundled/catalog mods can only be turned off. |
| `lib.check(game, mode=None, rom=None)` | Fit report (below). Pass `rom` to also check the ROM version and byte-level overlaps. |
| `lib.sync_tracker()` | Pushes extension changes. `{"ok","pending","installed","enabled","disabled","errors","message"}`. |
| `lib.uninstall_extension(id)` | Removes an extension's files from the tracker (only files still identical to what was installed). |
| `ironmods.build_rom(lib, game, mode, rom)` | Seed-build step. `{"rom", "changed", "cached", "applied", "skipped", "issues", "skip_ruleset_patches"}`. Raises `ModsError` on conflicts. |
| `ironmods.prepare_launch(game, mode, rom, lib=lib)` | `sync_tracker()` + `build_rom()` in one call: `{"rom", "build", "tracker"}`. |

`ModsError` messages are written for the user: show them as they are.

### Mod dict (what a row in the tab shows)

`id`, `kind` (`rom_patch` / `tracker_extension`), `name`, `author`, `version`, `description`,
`homepage`, `info_url` ("More info" link: the mod's official page, usually its GitHub README;
for our own mods the absolute path of a local doc such as `docs/LeadFollower.md`, so open it
as a file; `""` if unknown), `download` (official page to get it), `license`, `source` (`bundled`, `catalog` = link
only, `user`, `tracker` = installed in the tracker by hand), `available` (file present: only
available mods can be enabled), `enabled`, `order` (1-based among enabled patches), `games`
(empty = all Gen 3), `category`, `category_label`, `legal` (`yes`, `personal`, `no`,
`separate`), `category_text`, `rulesets` (`"all"` or mode ids), `ironmon_note`, `problems`
(sentences to show), `not_bundled_why`, `requires_rom_hack`.
Patches add `file`, `format`, `sha1`, `match` (`sha1` = the official release, `name`, `name_only`),
`target` (`{"game","version"}`), `target_how`, `files_expected` (catalog names, when not downloaded).
Extensions add `keys` (Lua file names) and `tracker` (`installed`, `enabled`, `pending`,
`installed_by_hand`).

### Check report

```json
{"ok": false, "game": "emerald", "mode": "kaizo",
 "patches": [{"id": "faster_emerald", "name": "...", "order": 1, "status": "apply", "reason": ""}],
 "extensions": [{"id": "calc_atk", "name": "...", "enabled": true, "tracker": {...}}],
 "issues": [{"level": "error", "mods": ["faster_emerald", "faster_emerald_121"],
             "text": "Faster Emerald ... can't be used with Faster Emerald 1.2.1 .... Turn one off."}],
 "skip_ruleset_patches": []}
```

Patch `status`: `apply`, `skip` (for another game: not an error, a mod list can serve several
games), `missing`, `error`. Issue `level`: `error` blocks the build; `warn` (wrong ruleset,
casual mod, separate challenge, apply order) and `info` are shown. What's checked: declared
conflicts and "already includes", the author's apply order, ROM version (FireRed v1.1 patches on a
v1.0 ROM), patches that write the same bytes differently (also against the ruleset patch already
in the ROM), two extensions with the same Lua file, mods meant for other rulesets, and the
category's Ironmon status.

`skip_ruleset_patches` lists ruleset patch ids (romtools ids) an enabled mod already contains:
today only Faster FireRed Super Kaizo, which includes `smart_ai_frlg`.

`skip_prereq` (also in `build_rom`'s result) is true when an enabled patch already contains the
60% prereq randomizer pass and the ruleset runs that pass: **the launcher must then skip the
prereq step**. Today that's Faster Emerald 1.3.2 and Faster Emerald 1.2.1 "with 6 Percent
Increase" (catalog field `contains_prereq`). Measured 2026-12-04 on the owner's Emerald:

| ROM | Roxanne | Sidney's ace | trainer / wild levels vs clean |
| --- | --- | --- | --- |
| clean | 12, 12, 15 | 58 | 1.00 |
| clean + prereq (what Kaizo uses) | 13, 13, 16 | 61 | 1.06 |
| Faster Emerald 1.3.2 | 13, 13, 16 | 61 | 1.06 |
| Faster Emerald 1.3.2 + prereq | 14, 14, 17 | 65 | 1.125 (double) |

The patch reproduces 7,208 of the 7,212 bytes the prereq run changes (every trainer and wild
level, plus the base stat and move updates), so it *is* the prereq output with Maple's QoL on
top; the "6% level increase" in its README is the prereq's `trainersLevelModifier = 6` /
`wildLevelModifier = 6`. After the Kaizo string's +50%, the double-applied ROM had Roxanne's ace at
26 instead of 24. On Standard/Ultimate/Doubles (no prereq) `check()` warns that these patches add
levels those rulesets don't use, and points to Faster Emerald 1.2.1 (no level changes, fine for
every ruleset because the prereq still runs on top of it). Two prereq-containing patches at once
is an error.

## Following Pokemon

the owner asked for follower mods (lead Pokemon walks behind you). Researched 2026-12-04: no follower
patch exists for an unmodified Emerald, FireRed or LeafGreen that keeps the game readable by the
Ironmon randomizer. Every implementation (aarant's `followers-legacy`, pokeemerald-expansion,
CFRU's follow-me for FireRed) needs the game rebuilt from the decompilation or an expanded ROM.
The catalog lists the three maintained Emerald hacks with followers, tagged `followers`, category
`rom_hack`, link-only (none has a license): Gunk's Emerald, Emerald Legacy Enhanced and Emerald NB.
Checked: Gunk's Emerald v1.1 changes 13.5 MB of the ROM and Randomizer ZX 4.6.1 fails on it. So
`check()` reports any mod with `randomizer.works == false` as an error ("can't be used for a seed"),
and an `exclusive` hack with any other patch as an error. The UI can still show them, with the
note, for playing outside Ironmon.

So we wrote our own: **Lead Follower** (`lead_follower`, tracker key `LeadFollower`, bundled, MIT,
`"original": true` in the catalog, category `display`, all rulesets). It's the one follower option
that works with randomized seeds, and the one to recommend in the Mods tab.

- Reads the player's object event, avatar flags, sprite and camera offset from RAM every frame (pret
  symbols for US Emerald and FireRed/LeafGreen v1.0/v1.1) and never writes memory. A test greps the
  source for write calls.
- Draws the lead (`Tracker.getPokemon(1, true)`) one tile behind the player with the Tracker's own
  Walking Pals sheets (walk while moving, idle when standing, facing the way it walks), or the classic
  icon if that set is missing. No images ship with it; `FEET_DATA` is a table of foot heights measured
  from those sheets so each species stands on the ground.
- Hidden while surfing or diving, in battle, in the start menu, off the overworld (bag, summary, etc.),
  and after a warp until the player takes a step. Ruby/Sapphire and non-English ROMs: does nothing.
- BizHawk keeps Lua drawings up until the Tracker repaints, so it asks for a repaint
  (`Program.Frames.waitToDraw = 0`) when the follower changes, at most every 2 frames. Tune with
  `[extconfig] Lead_Follower_RedrawEvery=1..10` in Settings.ini.
- Tests: `tests/lua/lead_follower_spec.lua` runs the extension in BizHawk's own lua54.dll against a fake
  overworld (walking, corners, reversing, ledges, warps, surfing, battle, menus, FRLG v1.0/v1.1, no writes).

## Wiring it into the launcher

### 1. Seed build (`core.source_rom`)

Insert the mods step after the ruleset patches and before the 60% prereq, and let mods replace a
ruleset patch they include:

```python
mods = ironmods_lib()                                    # one Library per process
report = mods.check(game_id, rs_id)                      # cheap: no ROM analysis
skip = set(report["skip_ruleset_patches"])               # e.g. {"smart_ai_frlg"}
# when looking for each ruleset patch: if its romtools id is in `skip`, don't apply it

# ... after the ruleset patch loop, before `if r["prereq"]:`
res = ironmods.build_rom(mods, game_id, rs_id, path, out_dir=os.path.join(CACHE, "mods"))
if res["changed"]:
    progress("Applied mods: " + ", ".join(m["name"] for m in res["applied"]))
    path, data, label = res["rom"], open(res["rom"], "rb").read(), f"{label} mods"
if r["prereq"] and res["skip_prereq"]:
    return path          # the patch already holds the 60% prereq: running it again doubles the level boost
```

Also change the early `if not r["patches"] and not r["prereq"]: return path` so it doesn't return
before the mods step when mods are enabled. The 60% prereq cache key already uses the ROM bytes, so
a modded ROM gets its own prereq output. `build_rom` needs its input to be a clean ROM or a
romtools-patched one (with its `.romtools.json` sidecar): the launcher's romtools path already
writes those; its fallback `patcher.py` path doesn't, so mods should require romtools.
Turn `ModsError` into a `LaunchError` with the same text.

The modded ROM verifies as `patched` with `romtools.identify`, and the Gen 3 settings were checked
end to end: the owner's Emerald + Ironmon QoL + Faster Emerald 1.3.2 went through the 60% prereq and
the Kaizo settings with Randomizer ZX 4.6.1 ("Randomized successfully").

### 2. Tracker extensions

Before starting BizHawk, call `mods.sync_tracker()` (or use `prepare_launch`). It is a no-op when
nothing changed. It only edits `[extensions]` keys of mods it manages (and sets
`Enable_custom_extensions=true` if an extension is turned on), keeps the file's CRLF line
endings, and never touches `LauncherBridge`. It refuses while EmuHawk.exe runs, because the
tracker rewrites Settings.ini on exit. The tracker's own Extensions screen can still toggle them;
`list()` reads the real state back from Settings.ini.

Gen 1/2 games have no tracker extensions; ROM patches with a Gen 1/2 target work the same way
(call `build_rom` before the randomizer passes).

### 3. Mods tab (arcade theme)

Add `<button id="tabMods">Mods</button>` to the `nav` after Stats, and reuse the theme variables
already in `ui/index.html` (`--panel`, `--line`, `--ink`, `--mute`, `--gold`, `--blue`,
`--goodbg/--goodline`, `--warnbg/--warnline`, `--badbg/--badline`). Suggested layout:

- **Header:** game + ruleset pickers (default: the Play tab's current choice) and one status chip
  from `check(game, mode)`: green "Ready", gold "N warnings", red "Conflict". Errors listed under it.
- **ROM patches** panel: enabled patches as a numbered "setlist" with up/down (or drag) buttons
  calling `move`, each row with the category badge (`category_label`, colored by `legal`: yes =
  good, personal = blue, separate = warn, no = bad), the version, and `problems`. Below: available
  but off, then "Get it" cards for catalog entries (`download` link opens the official page with
  the existing `/api/open`), filtered to the selected game.
- Every row and card has a small "More info" link that opens `info_url` with `/api/open` (a web
  page in the browser, or the local doc file for our own mods). Hide it when `info_url` is empty.
- **Tracker extensions** panel: a toggle grid of cards (bundled ones marked "Included"), each
  showing `tracker.pending` as "applies when BizHawk closes".
- **Add mod**: a drop area plus a file picker that POSTs the file (`add_bytes`), and an "Open Mods
  folder" button (`/api/open` on `C:\Users\<you>\Ironmon\Mods`), then `scan()`.
- Multi-select: checkboxes + "Turn on" / "Turn off" call `set_enabled_many` once.

Suggested endpoints, following the existing `server.py` JSON + Origin checks:
`GET /api/mods?game=&mode=` -> `{"mods": lib.list(), "check": lib.check(game, mode), "scan": lib.scan()}`;
`POST /api/mods/enable` `{changes: {id: bool}}`; `POST /api/mods/order` `{ids: [...]}`;
`POST /api/mods/add` (body = file bytes, `?name=`); `POST /api/mods/target` `{id, game, version}`;
`POST /api/mods/remove` `{id}`; `POST /api/mods/sync`.

## Command line

```
cd C:\Users\<you>\Ironmon\modules\mods
python -m ironmods list [game]
python -m ironmods add <file>
python -m ironmods on faster_emerald calc_atk
python -m ironmods order majora_emerald_qol faster_emerald
python -m ironmods check emerald kaizo "C:\Users\<you>\Ironmon\ROM\Emerald\Emerald.gba"
python -m ironmods build emerald kaizo "C:\Users\<you>\Ironmon\ROM\Emerald\Emerald.gba"
python -m ironmods sync
```

## Tests

```
cd C:\Users\<you>\Ironmon\modules\mods
python -m unittest discover -s tests
```

47 tests, about 6 seconds, all in a temp folder with a fake tracker (BizHawk detection stubbed):
UPS/BPS/IPS application and damage checks, effects and overlaps, catalog integrity (only MIT
bundled, LICENSE present, index current, attribution present), adding files (checksum and
file-name game detection, catalog matching, ROM/zip-slip/damaged-file rejection, nested extension
zips, drop-zone scan), enable/order/move, the checks above, building (IPS+BPS+UPS stacked, cache,
on top of a ruleset-patched ROM, conflict with the ruleset patch, modified ROM refused), and
tracker sync (install, CRLF and LauncherBridge preserved, pending while BizHawk runs, clashes with
hand-installed files, user edits kept on uninstall, tampered bundle refused).

## Maintaining the catalog

- Add an entry to `data/catalog.json` with an `info_url` (official page; check it opens). The tests
  require one on every entry: `https://...`, or a module-relative doc path for `"original": true` mods.
  For a patch, record the release file's name, size and sha1
  (download it to a scratch folder and hash it; don't keep it unless its license allows).
- Only bundle a mod whose license clearly allows redistribution: put its install files in
  `bundled/tracker/<id>/files/`, its license in `LICENSE`, add a row to `THIRD_PARTY.md`, set
  `"bundled": true, "bundle_dir"`, then run `python tools\index_bundled.py`. The tests fail if the
  index or attribution is stale.
- Checked 2026-12-04: Faster FireRed 1.3.2, Faster Emerald 1.3.2, Faster FireRed Super Kaizo 1.0.2,
  NatDex 1.2.2 were the latest releases.
