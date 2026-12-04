# romtools: integration guide

ROM verification, safe IPS/BPS patching and a "what's missing" check for every Ironmon ruleset.
Python stdlib only, no network, never downloads anything. Built and tested 2026-12-04.

## Use it from the app

```python
import sys
sys.path.insert(0, r"C:\Users\<you>\Ironmon\modules\romtools")
import romtools

romtools.identify(path)                   # what is this file? clean? (dict, never raises)
romtools.find_roms(folder, game=None)     # identify every ROM/.zip in a folder, clean ones first
romtools.classify_patch(path, game=None)  # which known patch is this file, for which game versions
romtools.find_patches(folder)             # classify every .ips/.bps in a folder
romtools.patch_rom(rom, patch, out)       # apply with all checks; raises romtools.PatchError
romtools.readiness(game, mode)            # is <game>-<mode> playable, and what's missing
romtools.all_readiness()                  # the same for all 54 rulesets (30 Gen 3 + 24 Gen 1/2)
```

Game ids and mode ids are the launcher's (`emerald`, `firered`, `crystal`...; `standard`,
`ultimate`, `kaizo`, `survival`, `superkaizo`, `doubles`). The id of a result is `<game>-<mode>`.

### identify(path)

Returns `status`, `ok`, `game`, `platform` (`gb`/`gbc`/`gba`), `region`, `version` (header
version byte), `label` (`1.0`/`1.1`/`1.2`), `name`, `sha1`, `crc32`, `md5`, `size` and `problems`
(plain-language sentences you can show as they are).

| status | meaning | show |
| --- | --- | --- |
| `clean` | SHA-1 matches a known good English dump | ✓ |
| `patched` | a ROM `patch_rom` built from a clean ROM, still intact (checked with its sidecar record) | ✓ |
| `modified` | header is a known game but the hash isn't: patched, randomized, hacked, or a bad dump | ✗ "use an unmodified ROM" |
| `bad_dump` | header checksum wrong, trimmed, overdumped or corrupted | ✗ |
| `unsupported` | the right game, but a Japanese/European-language release | ✗ |
| `unknown` / `unreadable` | not a Pokemon ROM we know / missing, empty, unreadable, or a zip with ≠1 ROM | ✗ |

The known hashes are in `romtools/data/known_roms.json`: 18 clean ROMs (Red, Blue, Yellow, Gold,
Silver, Crystal 1.0/1.1, Ruby 1.0/1.1/1.2, Sapphire 1.0/1.1/1.2, Emerald, FireRed 1.0/1.1,
LeafGreen 1.0/1.1). They come from the pret disassembly projects' `.sha1` files
(`sources/pret_sha1.txt`); the owner's `ROM\Emerald\Emerald.gba` matches. Bad-dump checks:
GBA complement checksum, fixed byte and power-of-two size; GB header checksum, whole-ROM checksum
and declared vs actual size. Results are cached by path, size and mtime.

### patch_rom(rom, patch, out, allow_modified=False)

1. The ROM must be `clean` (or `patched`, to chain patches).
2. The patch must be an intact IPS or BPS file. A recognised IPS patch must target this game and
   version (the FireRed/LeafGreen Smart AI files are all 11,969 bytes, so the version comes from
   the file name). A BPS patch's built-in source CRC must match the ROM.
3. After patching, BPS target CRC and size are checked, and the file is written atomically.
4. `<out>.romtools.json` records the source, patch and output hashes; `identify(out)` uses it to
   report `patched` (and reports `modified` if the file is changed later).

It returns `{"ok", "out", "record", "source", "patch"}`. Errors are `PatchError` with a message
for the user ("This patch is for firered v1.1, but the ROM is firered v1.0.").
Suggested output: `ROM\<Game>\<Game> Smart AI.gba` or `... Pseudo-Fluctuating.gbc`; the scan
treats them as `patched`, and the readiness check still asks for the clean ROM.

Known patches (`romtools/data/patches.json`): Emerald Smart AI (v1 and v2; v2 only adds PRESS SMART to the title screen), FireRed/LeafGreen Smart AI
(4 files), Faster FireRed Super Kaizo (FireRed 1.1, includes Smart AI), Crystal pseudo-fluctuating
(1.0 and 1.1), optional Gen 1 pseudo-fluctuating. Release sizes were checked against GitHub's
release listings; the releases publish no hashes, so IPS patches are checked by name, size and
source ROM.

### readiness(game, mode, root=...)

```json
{"id": "emerald-superkaizo", "ready": false, "summary": "Missing: Smart AI patch.",
 "rom": { ...identify result of the ROM it would use... },
 "items": [{"id": "rom", "label": "Emerald ROM", "state": "ok", "detail": "...", "fix": ""},
           {"id": "patch:smart_ai_emerald", "label": "Smart AI patch", "state": "missing",
            "detail": "No patch file found.", "fix": "Get it from https://... and put the file in ROM\\Emerald\\."}, ...]}
```

`state`: `ok`, `missing` (the owner must act; blocks), `error` (impossible, e.g. Ruby Super Kaizo;
blocks), `auto` (the app builds it: 60% Source ROM, patched ROM), `warn` (shown, doesn't block,
e.g. unofficial or adapted ruleset). Show `summary` next to each ruleset and list the items with
a `fix` when one is opened.

What it checks: a clean ROM of a supported version in `ROM\<Game>\` (any file name, .zip too);
required patches that fit that exact ROM; Gen 3 settings files against their sha256 in
`modules\rulesets\manifest.json`; Java, `Randomizer\PokeRandoZX.jar`, `BizHawk\EmuHawk.exe`, and
for Gen 3 the Ironmon Tracker. Gen 3 recipes come from the rulesets manifest; Gen 1/2 needs are in
`romtools/data/gen12_recipes.json` (patch, 60% prereq modes, unofficial Gold/Silver) until the
Gen 1/2 module publishes its own. It only reads files.

## Command line

Run from `modules\romtools`:

```
python -m romtools identify <file> [...]
python -m romtools scan                      # every ROM and patch under ROM\
python -m romtools patch <rom> <patch> <out>
python -m romtools ready emerald kaizo       # exit code 0 = ready
python -m romtools ready-all
```

## Tests

```
cd C:\Users\<you>\Ironmon\modules\romtools
python -m unittest discover -s tests
```

35 tests, about a second. They use synthetic ROMs and patches in a temp folder (IPS records, RLE,
truncation and damaged files; BPS with all four commands, wrong source, damaged patch, bad target
CRC; header, region, trimmed and overdumped ROMs; zips; sidecar tamper detection; readiness against
a copy of the real rulesets manifest). One test checks the real Emerald ROM and skips if it's absent.
Also checked by hand: patching the real 16 MB Emerald ROM and identifying the result as `patched`.

## Notes for the launcher

- `Launcher\app\patcher.py` is gone: the launcher patches and checks ROMs only through romtools
  (`apply_patch` / `patch_rom`: bounds checks, an IPS truncated-file check, game/version matching and the sidecar).
- Status today: Emerald Standard, Ultimate, Kaizo, Survival and Doubles are ready. Emerald
  Super Kaizo needs the Smart AI patch. All other games need their ROMs, and Crystal also needs
  its patch.
- Adding a newly verified ROM revision means adding one line to `known_roms.json`.
