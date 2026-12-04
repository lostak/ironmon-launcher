# Gen 3 rulesets module: integration guide

Everything the launcher needs to build an Ironmon seed for Ruby, Sapphire, Emerald, FireRed and
LeafGreen under every Gen 3 mode, with verified settings files and the rule text.
Python stdlib only, no network at runtime. Built and checked on 2026-12-04.

## What is here

| Path | What it is |
| --- | --- |
| `manifest.json` | The one file the app reads: games, modes, patches, settings files and 30 rulesets (5 games x 6 modes). |
| `settings/*.rnqs` | 13 Randomizer ZX settings files (RSE x 7 incl. the 60% prereq, FRLG x 6). Load them in ZX, the CLI, or the tracker's New Run tool. |
| `rules/rules.json` | Rule text per mode (paraphrased from the official sources) plus Emerald and FRLG specific rules. |
| `validation/` | `settings_checks.json` (every setting decoded + 264 rule checks), `emerald_seed_test.json` (real seeds), `compat.json` (per ROM version). |
| `sources/` | Verbatim copies of the settings gist, rules gist and Super Kaizo README fetched 2026-12-04, plus the ZX 4.6.1 Java sources the decoder was generated from. |
| `tools/` | `zxsettings.py` (decode/check/write settings), `build.py` (rebuilds everything), `verify.py` (startup self-test), `test_seeds.py`, `compat_check.py`, `extract_gist.py`, `gen_decoder.py`. |

## Reading the manifest

```python
import json
m = json.load(open(r"C:\Users\<you>\Ironmon\modules\rulesets\manifest.json", encoding="utf-8"))
rs = next(r for r in m["rulesets"] if r["id"] == "emerald-kaizo")
```

Each entry in `rulesets` has:

- `id` (`<game>-<mode>`, the same ids the launcher's catalog uses), `game`, `mode`, `name`.
- `status`: `official` (gist string for this game), `adapted` (Ruby/Sapphire use the Emerald strings),
  `unofficial` (Super Kaizo: published strings, but the creator calls the ruleset unofficial),
  `unsupported` (Ruby/Sapphire Super Kaizo: no Smart AI patch exists). Unsupported entries have no steps.
- `steps`: run them in order. Each step has `kind` (`patch` or `randomize`), `input` and `output`
  (named slots: `clean_rom`, `patched_rom`, `source_rom`, `attempt_rom`), `settings` for randomize
  steps, and `once_per_rom`. Steps with `once_per_rom: true` give the same result every time
  (patching, and the 60% prereq only changes levels), so do them once and keep the output.
  The last step (`attempt_rom`) is the per-attempt seed.
- `tracker`: what to give the Ironmon Tracker's New Run "generate ROM each time" setup:
  `source_rom` names the slot to use as its Source ROM, `settings_file` its settings file.
- `settings_string`: the exact gist string, for display or for pasting into ZX by hand.
- `notes` and `needs_from_user`: show these in the UI.
- `rules`: `mode`, `inherits` (show those modes' rules first), `game_rule_ids` (ids in
  `rules.json` → `game_rules[family]`, already filtered to this game: a game rule may carry `games`, the game ids it
  applies to, such as the Emerald-only win condition). A rule with `replaces` overrides the inherited rule with that id.
  The mode rules are game-generic; everything tied to one game (places, trainers, win condition) is a game rule.
- Every rule in `rules.json` (mode rules and game rules) has `keywords`: hidden search words and phrases, such as
  synonyms and the everyday words a player would type (dead, potion, box, shop, e4, a leader's or rival's name), even
  when the rule text doesn't use them. Each keyword is only on rules it really relates to. Search them along with
  `title` and `text`, but never show them; the manifest and the docs pages leave them out.
- Shared mode rules about bosses (gyms, Elite Four, champion) also have `keywords_by_game`: `{game id: [names]}`,
  the gym leaders, Elite Four and champion of that game (Roxanne... on Emerald, Brock... on FireRed). Add
  `keywords_by_game[<game>]` to a rule's keywords for the game being shown, so "brock" never finds a rule on
  Emerald. Family game rules (like the win conditions) carry their names in plain `keywords`.
  `python tools\test_keywords.py` checks every name finds its rules in its own games and nowhere else.

Settings file paths are relative to this folder. `randomizer.jar` is relative too
(`../../Randomizer/PokeRandoZX.jar`).

## Running a step without the GUI

```
java -Xmx4096M -jar PokeRandoZX.jar cli -s "<settings.rnqs>" -i "<input.gba>" -o "<output.gba>" -l
```

Run it with the Randomizer folder as the working directory. Exit code 0 and an output file mean
success; `-l` writes `<output>.gba.log` (spoiler log, don't show it to the player). ZX prints a
harmless warning that the settings file is from an older version (the gist strings are version 321,
ZX 4.6.1 is 322); it updates them on load and the log shows the 322 form of the same settings.

## The seed recipes

| Game | Standard / Ultimate | Kaizo / Survival | Super Kaizo | Doubles |
| --- | --- | --- | --- | --- |
| Emerald | 1 step | 60% prereq (once) → mode | Smart AI patch (once) → 60% prereq (once) → mode | 1 step |
| Ruby, Sapphire | 1 step (Emerald string) | 60% prereq → mode (Emerald strings) | unsupported | 1 step (Emerald string) |
| FireRed, LeafGreen | 1 step | 1 step | Smart AI patch (once, version-specific) → mode | 1 step |

Checking a ROM: game code is 4 bytes at 0xAC, version byte at 0xBC. `manifest.games[g].rom_code` and
`rom_versions` list what both ZX and the tracker accept (English ROMs).
`python tools\verify.py --rom <rom> <game>` does it for you.

## What was verified

- **Strings**: all 13 Gen 3 strings were copied by script from the raw gist (not retyped), and each
  passes ZX's CRC check and decodes with a layout generated from ZX 4.6.1's own `Settings.java`.
- **Rules vs settings**: 264 checks that each file does what the rule text requires
  (50% levels, random starters, Lucky Egg ban, Fluctuating/Slow curves from Ultimate, Kaizo's
  forced-fully-evolved at 30, +3 boss Pokemon and no static level boost, Survival's sensible held
  items, Super Kaizo's +5 bosses with consumable items for every trainer, Doubles' double battles,
  +1/+1/+3 and Medium Slow, and the prereq changing only levels by +6%). 0 failures.
- **Real seeds on Emerald** (`ROM\Emerald\Emerald.gba`): all 6 modes generated with the ZX CLI,
  correct header, no errors. The logs confirm the maths, e.g. Roxanne's Nosepass (vanilla Lv15)
  is Lv16 after the prereq and Lv24 after Kaizo (60%), Lv23 in Standard (50%). In the Kaizo, Survival,
  Super Kaizo and Doubles seeds Roxanne has 6 Pokemon; in Survival her team holds items, and in
  Super Kaizo every one of them holds a consumable (berries, herbs). Super Kaizo was tested without the Smart AI patch (not present).
- **Other games**: no ROMs here, so they were checked by parsing. `compat.json` mirrors ZX's
  `tweakForRom` against `gen3_offsets.ini` from the installed jar: on every English Ruby,
  Sapphire, Emerald, FireRed and LeafGreen version, no setting in these files gets dropped.
- The existing `Settings\RSE Kaizo.rnqs` and `Settings\Emerald 60 Percent Prereq.rnqs` are
  byte-identical to the files here, so the current Emerald Kaizo setup is unchanged.

## Differences from the launcher's catalog (`Launcher\app\catalog.py`)

I did not edit the launcher. Its owner should fix these:

1. **`frlg_doubles` is broken.** It has `...BAIyAAUY...` where the gist has `...BAMyAAUY...`.
   ZX rejects it ("Malformed input string": CRC mismatch). Use `settings_files.frlg_doubles.string`.
2. **Emerald Doubles gets the 60% prereq in the catalog.** The gist's 60% rule names Kaizo and
   Survival only, and the Doubles settings section doesn't mention it, so the manifest has
   no prereq for Doubles. (Super Kaizo does get it: the Super Kaizo README says so.)
3. **Super Kaizo order.** The Smart AI patch goes on the clean ROM, then the 60% prereq, then the
   Super Kaizo string. The manifest's steps encode this order.
4. **Ruby/Sapphire Kaizo/Survival** get the 60% prereq in the manifest (the catalog skips it).
   The gist names Emerald only, so this is marked as my inference in the ruleset notes.

## What the owner needs to supply

Nothing is downloaded by this module. ROMs and patches come from the owner.

**Super Kaizo**
- Emerald: `Emerald.US.All.Trainers.Have.Smart.AI.ips` from
  https://github.com/CyanSMP64/Emerald_Smart_AI/releases/tag/smart-ai (put it in `ROM\Emerald\`).
- FireRed/LeafGreen: the `.ips` matching the ROM version (v1.0 or v1.1) from
  https://github.com/tom-overton/pokefirered/releases/tag/smart-ai-v2
  (or Maple's Faster FireRed Super Kaizo patch, FireRed v1.1 only, which includes Smart AI).
- A FireRed or LeafGreen ROM for those games. Ruby/Sapphire cannot do Super Kaizo.
- Note the creator calls Super Kaizo unofficial and the Emerald Safari-pivot rules a work in progress.

**Crystal** (Gen 2, owned by the Gen 1/2 thread; noted here because it was asked for)
- A Pokemon Crystal ROM (1.0 or 1.1, English) in `ROM\Crystal\`.
- The matching pseudo-fluctuating growth patch (`.bps`), required so Pokemon can't evolve into
  legendaries: `pokecrystal_pseudofluctuating.bps` (1.0) or `pokecrystal11_pseudofluctuating.bps`
  (1.1) from https://www.stealmylyrics.com/kaizo/patch/
- Kaizo/Survival also use the Crystal 60% prereq string. The launcher's Gen 1/2 strings all pass
  the CRC check and match the gist.

**Other Gen 3 ROMs**: `ROM\Ruby\Ruby.gba`, `ROM\Sapphire\Sapphire.gba`, `ROM\FireRed\FireRed.gba`,
`ROM\LeafGreen\LeafGreen.gba` (the paths in `manifest.games[g].default_rom`).

## Keeping it current

- The settings gist changes now and then. To refresh: download its raw text to
  `sources\settings_gist.md`, then run
  `python tools\extract_gist.py sources\settings_gist.md > sources\gen3_strings_from_gist.json`
  and `python tools\build.py`. The build fails if a new string breaks a rule check.
- If Randomizer ZX is upgraded, put the new `Settings.java`/`MiscTweak.java` in `sources\` and run
  `gen_decoder.py`. It stops on any layout it doesn't recognise, so a changed format can't be misread.
- `python tools\verify.py` is a quick startup self-test (exit code 0 = all good).
- `python tools\test_seeds.py <game> <clean rom> <scratch dir>` makes a real seed for every mode of
  a game once its ROM exists.

## Not covered

- Other unofficial variants (e.g. Subpar Kaizo) are not included.
- Gen 4+ strings are in `sources\settings_gist.md` but out of scope here.
