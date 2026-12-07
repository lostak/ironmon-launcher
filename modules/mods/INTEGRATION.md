# Mods module: integration guide

Optional mods for Ironmon runs, in three kinds:

- **ROM patches** (`.ips`, `.bps`, `.ups`) applied when a seed's source ROM is built, after the
  ruleset's own patches (Smart AI...) and before the 60% prereq / randomizer.
- **Ironmon Tracker extensions** (`.lua`, or an extension's release `.zip`) installed into
  `Ironmon-Tracker\extensions` and switched on in the tracker's `Settings.ini`.
- **BizHawk add-ons** (`bizhawk_script`, Gen 1/2 only, our own): Lua loaded before the Gen 1/2
  tracker script through a generated launch script (`launch_lua`, section 2b).

Python 3 stdlib only, uses `modules\romtools` for ROM identification and IPS/BPS. Never downloads
anything at run time and never touches ROMs except to write the modded copy. Built 2026-12-04.

## Files

| Path | What |
| --- | --- |
| `ironmods/` | The package. `library.py` (list/add/enable/order/check/tracker sync), `build.py` (seed-build step), `formats.py` (UPS, patch effects, overlap detection), `tracker.py` (extensions folder, Settings.ini), `catalog.py`. |
| `data/catalog.json` | 50 known mods: 23 ROM patches (15 Gen 3, 8 Gen 1/2; the follower and Gen 1/2 hacks are link-only `rom_hack`s), 26 tracker extensions (the Tracker wiki's verified list, Roguemon/NatDex/Archipelago, and our own Lead Follower, Boss Level Check, Level Planner, Run Timeline) and 1 BizHawk add-on (Lead Follower for Game Boy). Links, `info_url`, sha1 of the official release files, Ironmon category, ruleset fit, conflicts. |
| `bundled/tracker/<id>/` | 13 extensions shipped ready to install (`files/` + `LICENSE`): 9 MIT third-party, 4 our own. `bundled/bizhawk/<id>/`: our BizHawk add-ons. `bundled/index.json` = sha256 of every file, checked before install. |
| `docs/` | User-facing help pages that our own mods' `info_url` opens. |
| `THIRD_PARTY.md` | Attribution for the bundled extensions and why the rest aren't bundled. |
| `tools/index_bundled.py` | Rebuilds `bundled/index.json` after updating a bundled mod. |
| `tests/test_mods.py` | 54 tests (two run the Lua follower specs in `tests/lua/` through `tests/lua_runner.py`). |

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
| `lib.scan(settle=1)` | Imports files dropped in `Mods\`. `{"added": [mod], "errors": [{"file","error"}]}`. Call when the tab opens. Leaves files changed in the last `settle` seconds and partial downloads (`.part`, `.crdownload`...) for the next scan; a folder with a `.lua` in it is added as one extension package. |
| `lib.presets(game, mode)` | One-click mod sets from `data/presets.json` (Recommended, Fast start, Know your lead, Battle math, Just for fun, Streaming), resolved for the game and ruleset: only allowed mods for that game, the right Faster patch, never two that conflict. `[{"id","name","description","mods":[{"id","name","enabled","available","get_it"}],"ready","on"}]`. |
| `lib.apply_preset(id, game, mode, on=True)` | Turns a preset's available mods on (or all off with `on=False`). Returns `set_enabled_many`'s result plus `"missing"`: mods that need downloading first, each with its `get_it`. |
| `lib.summary(game, mode)` | One line for the Play tab: `{"count","names","text","errors","warnings","first_problem"}`. `text` is "No mods on.", "Mods on: a, b." or "5 mods on: a, b, c and 2 more."; `first_problem` is the first error (else warning) message from `check()`, or "". |
| `lib.make_port(port_id, rom, source_patch=None)` | Makes a ported patch from the user's own files and adds it: `faster_ruby_port` (Faster Sapphire 1.0 on Ruby v1.1) or `faster_leafgreen_port` (Faster FireRed 1.3.2 on LeafGreen v1.1). Experimental; see docs/GAME_PARITY.md. `rom` is the target game's ROM path (e.g. `ROM\LeafGreen\LeafGreen.gba`). The source patch defaults to the copy already in the library. Returns `add_file`'s result; `ModsError` says what is missing or which file is the wrong version. |
| `lib.make_faster_ruby(rom, sapphire_patch=None)` | Same as `make_port("faster_ruby_port", ...)`. |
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
| `lib.launch_lua(game, base_lua)` / `ironmods.launch_lua(...)` | Gen 1/2: the `--lua` script for EmuHawk. `base_lua` unchanged when no add-on is on for that game; else `Modsuilt\lua\<game>_launch.lua`, which loads the add-ons and then `dofile`s `base_lua`. |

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

### Mod details (the expandable panel)

`default_on` (catalog field, also in the mod dict): the mod counts as enabled until the user makes
a choice for it, so it's installed at the next tracker sync. Coverage (`tp_coverage`) and Lead
Details (`tp_lead_details`), both Gen 3, have it today. An explicit `set_enabled(id, False)` sticks.

Every mod dict also carries what an expandable "details" panel needs, so the tab never has to
link out to explain a mod:

- `details`: 2 to 4 plain sentences on what the mod does (from the official page). Falls back to
  `description` for user files the catalog doesn't know.
- `features`: a list of short items (one line each) to show as bullets. May be empty for user files.
- `screenshot`: absolute path of a bundled screenshot, or `null`. None are bundled today (the
  official pages' images aren't ours to copy), so show the panel without one.
- `screenshot_url`: an https link to the first picture on the mod's official GitHub page (29 mods), or
  `null`. We link to it, we don't copy it: show it with `<img src=... loading="lazy"
  referrerpolicy="no-referrer">` and hide the `<img>` on `onerror` (offline, or the author moved it).
  Prefer `screenshot` when both are set. If the launcher sets a Content-Security-Policy, `img-src`
  needs `https:`.
- `about`: ready-made text rows:
  - `games`: e.g. `"FireRed (v1.1)"`, `"Emerald, FireRed, LeafGreen"`, from `games` and the
    release files' versions; `game_list` is the plain names.
  - `rulesets`: `"All rulesets"` or e.g. `"Kaizo, Survival, Super Kaizo"`.
  - `legality`: one line such as `"Allowed in all rulesets"` or `"Not a counted attempt in Kaizo"`
    (from `legal`), and `legality_why`: the category's explanation plus the mod's own note.
  - `conflicts`: names of mods that can't be on with it (empty list = none known).
  - `author`, and `license`: e.g. `"MIT (included with the app)"`, `"MIT (not included: get it from
    the link)"` or `"No license stated, so it isn't included: get it from the link"`.
  - `requires`: what it needs outside the app to do anything (e.g. `"Streamer.bot running, with the
    author's import and a Discord webhook"`), or `""`. Also on the mod dict itself.

Suggested panel: `details` as a paragraph, `features` as bullets, then a two-column table of the
`about` rows (Games, Rulesets, Legal, Conflicts, Author, License) with `legality_why` under Legal,
and the "More info" link at the bottom.

### Made on this computer (`make`)

Some mods can't be downloaded and are made locally from files the user already has. Today those
are `faster_ruby_port` (Faster Ruby, from Faster Sapphire and the user's Ruby v1.1) and
`faster_leafgreen_port` (Faster LeafGreen, from Faster FireRed and the user's LeafGreen v1.1).
While one isn't made, its dict has `make` = `{"from_mod", "have_source", "rom", "tool", "text"}`
(else `null`), and `get_it` is `null`. In the tab, show `make.text`. When `have_source` is true,
show a **Make it** button that calls `make_port(<mod id>, <the ROM from that game's ROM folder>)`.
Otherwise show the source mod's own download button. `presets()` / `apply_preset()` "missing"
items carry `make` too.

### Get it from a terminal (GitHub downloads)

Every GitHub-hosted mod that isn't bundled has a catalog `download_assets`
(`{"repo", "tag", "checked", "assets": [...]}`), checked 2026-12-04. Each asset has the direct `url`,
the release file `name`, `size`, `sha1` and `sha256`, and `contains` (the catalog `files` it
provides, for zips). Source-archive downloads (repos with no release files) have
`"source_archive": true`; GitHub can rebuild those, so their hash may stop matching even though
the contents are fine. Polished Crystal has none on purpose: its releases are full ROMs.

The mod dict turns that into `get_it` (or `null` when the mod is bundled, already available, or
not on GitHub):

- `assets`: the asset records plus `dest` (the file's path in the Mods drop folder) and a per-file
  `command`.
- `command`: one PowerShell line: `curl.exe -L --fail --create-dirs -o '<dest>' '<url>'`, then
  `Get-FileHash -Algorithm SHA256` against the recorded hash, printing "OK" or "WARNING".
- `terminal`: an argument list for `subprocess.Popen(v["get_it"]["terminal"],
  creationflags=subprocess.CREATE_NEW_CONSOLE)`. It opens a PowerShell window that shows the
  command, waits for Enter (or the user closes it to cancel), runs it and prints the result.
- `repo`, `tag`, `release_page` (the old `download` link, for a "page" button next to it).

After the window closes (or on the tab's next refresh), call `lib.verify_download(id, path)` for
each `dest` (`{"ok", "asset", "text"}`: checks sha256 or sha1 against the release) and then
`lib.scan()`, which adds the files exactly like a drag-and-drop. (An extension released as several
loose files, such as Archipelago Emerald, downloads into `Mods\<id>\`, and scan adds that folder as
one package.) Suggested UI: on a "Get it" card,
a "Download in a terminal" button next to the page link, shown when `get_it` is not null.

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
category's Ironmon status, and (warn) a patch file that was swapped in the Mods folder after it was
added, since its recorded hash and match no longer describe it. For tracker extensions it also warns when the Tracker's "Allow custom
code to run" is off (nothing would run; the next launch sync turns it back on), names what an
extension needs outside the app (`requires`, e.g. Streamer.bot or OBS), and says when a newer
release is out for one you added yourself or installed in the Tracker by hand (its Lua `version`
against the catalog's).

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

(Lead Follower for Game Boy is below, after the Gen 3 version.)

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

**Lead Follower (Game Boy)** (`lead_follower_gb`, `bizhawk_script`, key `LeadFollowerGB`, bundled
in `bundled/bizhawk/`, MIT, original) does the same for Red, Blue, Gold, Silver and Crystal (not
Yellow: it has its own Pikachu). It reads WRAM only (pret symbols; `WRAM` domain, bank 1 at D000):
Gen 1 `wWalkCounter` / step vectors / `wXCoord` (coords change when the counter reaches 0), Gen 2
the player `object_struct` (`MAP_X` = `LAST_MAP_X` + step at the start, `STEP_DURATION` counts
down). Gen 1 party species are converted from the internal index to the Pokedex number. It draws
the Walking Pals sheets at half size (`IRONMODS_CONFIG.scale`) with the Tracker's `SpriteData.lua`
loaded in a sandbox from the Tracker folder, and hides in battle, while surfing, when the player is
invisible, and whenever a menu or text box covers its tile (any tile >= $60 in `wTileMap`, since map
tiles are $00-$5F in all five games). It clears its own drawing with `gui.clearGraphics()` (the
Gen 1/2 bridges only use `gui.text`, which that doesn't clear). Spec: `tests/lua/lead_follower_gb_spec.lua`.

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
romtools-patched one (with its `.romtools.json` sidecar). The launcher patches only through
romtools, which writes those.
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

Gen 1/2 games have no tracker extensions (tracker extensions with no `games` in the catalog are
listed for the Gen 3 games only). ROM patches with a Gen 1/2 target work the same way (call
`build_rom` before the randomizer passes), but none of the popular Gen 1/2 hacks survives Randomizer
ZX (measured, see their `randomizer.evidence`), so for now they're link-only `rom_hack`s.

### 2b. Gen 1/2 BizHawk add-ons

In `core.py`, where the Gen 1/2 Lua is chosen (`lua = gen12_link.start(...)`),
add one line before `subprocess.Popen`:

```python
lua = ironmods.launch_lua(game_id, lua, lib=mods_lib)   # Gen 1/2 only; returns lua unchanged if no add-on is on
```

Each add-on only registers `event.onframeend` callbacks when loaded, then the generated script runs
the tracker bridge exactly as before (the bridges find their own folder with `debug.getinfo`, which
`dofile` keeps). An add-on that fails to load logs to the Lua console and doesn't stop the bridge.
Add-ons are `kind == "bizhawk_script"` in `list()`; show them in the Tracker extensions panel when a
Gen 1/2 game is selected (same toggle cards, no "pending": they apply at the next launch).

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
- **Presets** row at the top: one chip per `presets(game, mode)` entry, lit when `on`. Clicking calls
  `apply_preset` (or `on=False` when lit); if `missing` comes back, offer each one's "Download in a
  terminal" button. Put **Recommended** first and suggest it when nothing is on yet.
- On the **Play** tab, show `summary(game, mode).text` under the Start button, in red/amber with
  `first_problem` when `errors`/`warnings` is non-zero, linking to the Mods tab.

Suggested endpoints, following the existing `server.py` JSON + Origin checks:
`GET /api/mods?game=&mode=` -> `{"mods": lib.list(), "check": lib.check(game, mode), "scan": lib.scan()}`;
`POST /api/mods/enable` `{changes: {id: bool}}`; `POST /api/mods/order` `{ids: [...]}`;
`POST /api/mods/add` (body = file bytes, `?name=`); `POST /api/mods/target` `{id, game, version}`;
`POST /api/mods/remove` `{id}`; `POST /api/mods/sync`.

State file safety: if `Mods\mods.json` is broken JSON (e.g. cut off by a crash), the library copies it
to `mods.json.broken-<time>` and starts clean, once. If it can't be read at all right now (locked),
every call raises `ModsError` instead of resetting it: show the message and let the user retry.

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
python -m ironmods presets emerald kaizo
python -m ironmods preset recommended emerald kaizo      (add "off" to turn it off)
python -m ironmods summary emerald kaizo
python -m ironmods make-faster-ruby "C:\Users\<you>\Ironmon\ROM\Ruby\Ruby.gba"
python -m ironmods make-port faster_leafgreen_port "C:\Users\<you>\Ironmon\ROM\LeafGreen\LeafGreen.gba"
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

- `python tools\check_updates.py` lists catalog mods whose GitHub project has a newer release (or, for
  Kaizo For Busy People, a newer commit) than the catalog records. Read-only; `--json` for scripts.
  Pinned older releases (Faster Emerald 1.2.1, Faster Sapphire) are reported as `pinned`, not newer.
- `python tools\check_links.py` checks that every catalog link still opens (info pages, homepages,
  download pages, release files, screenshots): one HEAD or 1 KB request each, never a full download.
  Exit code 1 if any is broken; `--json` for scripts. 170 of 170 open as of 2026-12-04.

- Give every entry `details` (2 to 4 plain sentences), `features` (short list) and `screenshot`
  (`null`, or a module-relative path to a bundled image we're allowed to ship). The tests check them.
  Set `screenshot_url` to the first real picture in the official README (no badges), checked to load.
- For a GitHub-hosted mod that isn't bundled, add `download_assets` with the release file URLs and
  their size, sha1 and sha256 (the GitHub API's asset `digest` is the sha256). Never record ROMs.
- Add an entry to `data/catalog.json` with an `info_url` (official page; check it opens). The tests
  require one on every entry: `https://...`, or a module-relative doc path for `"original": true` mods.
  For a patch, record the release file's name, size and sha1
  (download it to a scratch folder and hash it; don't keep it unless its license allows).
- Only bundle a mod whose license clearly allows redistribution: put its install files in
  `bundled/tracker/<id>/files/`, its license in `LICENSE`, add a row to `THIRD_PARTY.md`, set
  `"bundled": true, "bundle_dir"`, then run `python tools\index_bundled.py`. The tests fail if the
  index or attribution is stale.
- Community extensions that aren't on the Tracker wiki's add-on list
  (https://github.com/besteon/Ironmon-Tracker/wiki/Tracker-Add-ons) get `"unlisted": true`: their
  details then say nobody reviewed them instead of "Verified by the Tracker team". Found with
  `gh search repos IronmonExtension` on 2026-12-04: Lab Puddles and Encounter Details (bundled, MIT),
  Overworld Items, Auto Nicknamer (writes nicknames into the game), Soullink Tracker, Discord Alerts,
  Ironmon Rivals, Ironmon VS. Skipped: Infinite Repel and IronMob (no description or license),
  Lab Gamba Time and Ironmon Bingo (no release files), jwunderl's HP Ruler (a copy of HP Ruler).
- Checked 2026-12-04: Faster FireRed 1.3.2, Faster Emerald 1.3.2, Faster FireRed Super Kaizo 1.0.2,
  NatDex 1.2.2 were the latest releases.
