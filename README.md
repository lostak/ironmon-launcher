# Ironmon Launcher

An all-in-one launcher and tracker for Pokémon Ironmon challenge runs on Gen 1, 2 and 3. It makes randomized seeds
with the official Ironmon settings, opens them in BizHawk with the right tracker, applies the patches each
ruleset needs, and logs every attempt with stats and a stream overlay.

- **Every ruleset:** Standard, Ultimate, Kaizo, Survival, Super Kaizo, Kaizo Doubles and Original (the unrandomized game,
  logged to the final boss), on Red, Blue, Yellow, Gold, Silver, Crystal, Ruby, Sapphire, Emerald, FireRed and LeafGreen.
- **Several runs at once:** any number of runs in progress, of the same game and ruleset or different ones, each with its
  own seed, save and attempt count.
- **Safe saves:** every new seed starts blank, no save is ever deleted (old ones are kept with a date stamp), in-game
  saves are written to disk as you play so a crash can't lose them, and the latest saves are backed up to OneDrive.
- **Rules panel:** the full rules of the game and mode you're playing, searchable with everyday words and boss names.
- **Mods:** optional ROM patches, 14 Ironmon Tracker extensions (including this project's own Lead Follower, Boss Level
  Check, Level Planner, Run Timeline and Coverage) and a Lead Follower add-on for Game Boy games.

> **No ROMs are included, and the app never downloads any.** You supply your own legally obtained game files.
>
> This is an unofficial fan project. It is not affiliated with, endorsed by or sponsored by Nintendo,
> Game Freak, Creatures Inc. or The Pokémon Company. Pokémon and all related names are trademarks of their
> respective owners.

## What's in the repo

| Folder | What it is |
| --- | --- |
| `Launcher/` | The desktop app (Python + a web UI), the BizHawk Lua bridge and the Gen 1/2 tracker |
| `modules/rulesets/` | Gen 3 rulesets: official randomizer settings strings, rules text, decoder and checks |
| `modules/gen12/` | Gen 1/2 support: memory maps, rules, settings and seed recipes |
| `modules/romtools/` | ROM identification (by hash), IPS/UPS/BPS patching and readiness checks |
| `modules/mods/` | Optional ROM patch mods and Ironmon Tracker extensions |
| `modules/stats/` | Attempt statistics and the OBS overlay |
| `modules/packaging/` | Builds a shareable, ready-to-run copy (full build: nothing to install; slim build: setup fetches the tools) |
| `docs/` | In-app help pages |
| `tests/`, `qa/` | Test suite and QA scripts |
| `ROM/<Game>/` | Empty drop folders for your own ROMs (every ROM file is git-ignored) |

BizHawk, the Ironmon Tracker, the randomizer and Java are **not** stored in the repo. The build unpacks them from
their official release archives, each checked against a pinned SHA-256.

## Setup

Requirements: Windows 10 or 11 (64-bit). Building needs Python 3.11+ with tkinter (the python.org installer includes it); the full build it makes needs nothing installed.

1. Clone the repo, run `python modules\packaging\pin.py` once (it fetches and hash-checks the pinned archives into
   `modules\packaging\cache\`), then build a ready-to-run copy:
   ```powershell
   python modules\packaging\build.py --out "$HOME\Documents\Ironmon"
   ```
   This is the **full build**: it already contains Python with tkinter, a trimmed Java runtime, BizHawk 2.10,
   Ironmon Tracker 9.4.0, Universal Pokémon Randomizer ZX 4.6.1 and the Visual C++ runtime DLLs, so nothing has to be
   installed. Add `--zip` for a zip to share. `--slim` leaves the third-party tools out; its **Setup.bat** then
   downloads them from their official pages instead.
2. Put your ROMs in the `ROM\<Game>\` folders. The launcher shows which file goes where and checks each by hash.
3. Double-click **Start Ironmon.bat**. The first start offers a Start-menu shortcut.

No build ever contains a ROM, a save or savestate, your attempt log or anything else personal.

Run the tests with `python tests\run_tests.py` (add `--fast` to skip the randomizer runs).

## Open-source material and credits

This project stands on the work of the Ironmon community. Thank you to everyone below.

### Tools the build fetches (not stored in this repo; the full build bundles them with their licenses)

| Project | Version | Authors | License |
| --- | --- | --- | --- |
| [BizHawk](https://github.com/TASEmulators/BizHawk) | 2.10 | TASEmulators / TASVideos | MIT (frontend); emulation cores under their own licenses |
| [Ironmon Tracker](https://github.com/besteon/Ironmon-Tracker) | 9.4.0 | besteon and contributors | MIT |
| [Universal Pokémon Randomizer ZX](https://github.com/Ajarmar/universal-pokemon-randomizer-zx) | 4.6.1 | Ajarmar and contributors (based on Dabomstew's Universal Pokémon Randomizer) | GPL-3.0 |
| [Eclipse Temurin JRE](https://adoptium.net/) | 21.0.13.1+2 | Eclipse Adoptium | GPL-2.0 with Classpath Exception |
| [Python](https://www.python.org/) | 3.14.6 | Python Software Foundation | PSF License (Python-2.0), bundled only in the full build |
| [Microsoft Visual C++ Redistributable](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist) | latest x64 | Microsoft | Microsoft software license (installed only if missing, with your OK) |

License texts for BizHawk, the Tracker and the Randomizer are in `modules/packaging/payload/LICENSES/`.

### Tracker extensions bundled in `modules/mods/bundled/tracker/` (unchanged, MIT)

Each folder keeps its original `LICENSE` file. Details and file hashes are in
[`modules/mods/THIRD_PARTY.md`](modules/mods/THIRD_PARTY.md).

| Extension | Version | Author | License |
| --- | --- | --- | --- |
| [Smacker Tracker](https://github.com/WaffleSmacker/SmackerTracker-IronmonExtension) | 1.4 | WaffleSmacker | MIT |
| [Auto Pokemon Themes](https://github.com/Fellshadow/Ironmon-Tracker-AutoPokemonThemes) | 1.2 | Fellshadow | MIT |
| [I'm Attached!](https://github.com/UTDZac/ImAttached-IronmonExtension) | 1.3 | UTDZac | MIT |
| [Tourney Point Tracker](https://github.com/UTDZac/CrozwordsTourney-IronmonExtension) | 3.3 | UTDZac | MIT |
| [Attacking Damage Calc.](https://github.com/UTDZac/CalcAtk-IronmonExtension) | 1.2 | UTDZac | MIT |
| [Death Quotes](https://github.com/UTDZac/DeathQuotes-IronmonExtension) | 1.1 | UTDZac | MIT |
| [HP Ruler](https://github.com/WaffleSmacker/IronmonHpRuler-IronmonExtension) | 1.63 | WaffleSmacker | MIT |
| [Favorites As Sources](https://github.com/UTDZac/FavoritesAsSources-IronmonExtension) | 1.0 | UTDZac (Zeke) | MIT |
| [Pixel Font](https://github.com/Leopardly/PixelFontExtension) | 1.4 | Leopardly | MIT |
| [Lab Puddles](https://github.com/WaffleSmacker/LabPuddles-IronmonExtension) | 1.1 | WaffleSmacker | MIT |
| [Encounter Details](https://github.com/jwunderl/EncounterDetails-IronmonExtension) | 2.0 | Joey Wunderlich (jwunderl) | MIT |

The same folder also holds this project's own extensions (Lead Follower, Boss Level Check, Level Planner,
Run Timeline, Coverage, Lead Details and Encounter Odds, plus the Lead Follower (Game Boy) BizHawk script in `modules/mods/bundled/bizhawk/`), which are MIT like the rest of the repo. Lead Follower ships no images. At runtime it draws the
Ironmon Tracker's Walking Pals icons from your Tracker install. Those icons come from the
[PMD Sprite Collab](https://sprites.pmdcollab.org/) and are credited in the Tracker.

### ROM patches and extensions linked, not bundled

The launcher links to these and recognizes them by hash once you download them yourself from the official page.
Where no license is published, the files can't be redistributed, so they never are.

| Mod | Author | License |
| --- | --- | --- |
| [Faster FireRed](https://github.com/DrMaple/Faster-FireRed), [Faster FireRed Super Kaizo](https://github.com/DrMaple/Faster-FireRed-Super-Kaizo), [Faster Emerald](https://github.com/DrMaple/Faster-Emerald), [Faster Sapphire](https://github.com/DrMaple/ironmon-patches), [Factory Kaizo IronMON](https://github.com/DrMaple/FactoryKaizoIronMON); the experimental Faster Ruby and Faster LeafGreen ports (`modules/mods/data/ports/`) are built on your own PC from your copy of Faster Sapphire or Faster FireRed, using offset maps worked out from pret's symbol files | DrMaple | none published |
| [Ironmon QoL](https://github.com/FDMajora/ironmonqol) (Emerald, FireRed, no Lt. Surge puzzle) | FDMajora | none published |
| [FireRed Intro Patch](https://github.com/DrSeil/FireRed-Intro-Patch) | DrSeil | none published |
| [Kaizo Ironmon (For Busy People)](https://github.com/WaffleSmacker/Ironmon-KaizoForBusyPeoplePatch) | WaffleSmacker | MIT |
| [Gunk's Emerald](https://github.com/OnionGunk/pokemon-gunks-emerald) (following Pokémon) | OnionGunk | none published |
| [Emerald Legacy Enhanced](https://github.com/Exclsior/Pokemon_Emerald_Legacy_Enhanced) (following Pokémon) | Exclsior | none published |
| [Pokémon Emerald NB](https://github.com/voloved/pokeemerald_fork) (following Pokémon) | voloved | none published |
| [Shin Pokémon Red/Blue](https://github.com/jojobear13/shinpokered) (full and LITE) | jojobear13 | none published |
| [PureRed / PureBlue](https://github.com/vortyne/purergb) | Vortyne | none published |
| [Pokémon Yellow Legacy](https://github.com/cRz-Shadows/Pokemon_Yellow_Legacy), [Pokémon Crystal Legacy](https://github.com/cRz-Shadows/Pokemon_Crystal_Legacy) | TheSmithPlays (cRz-Shadows) | none published |
| [Polished Crystal](https://github.com/Rangi42/polishedcrystal) | Rangi42 | none published |
| [Red Speedchoice](https://github.com/Dabomstew/pokered-speedchoice), [Crystal Speedchoice](https://github.com/Dabomstew/pokecrystal-speedchoice) | Dabomstew | none published |
| [Overworld Items](https://github.com/jwunderl/OverworldItems-IronmonExtension) | jwunderl | none published |
| [Auto Nicknamer](https://github.com/Mixone-FinallyHere/AutoNicknamer-IronmonExtension) | Mixone | MIT |
| [Soullink Tracker](https://github.com/stableneo/Soullink-Tracker-IronmonExtension) | stableneo | none published |
| [Discord Alerts](https://github.com/WaffleSmacker/DiscordAlerts-IronmonExtension) | WaffleSmacker | MIT |
| [Ironmon Rivals](https://github.com/WaffleSmacker/IronmonRivals-IronmonExtension) | WaffleSmacker | MIT |
| [Ironmon VS](https://github.com/WaffleSmacker/IronmonVS-IronmonExtension) | WaffleSmacker | MIT |
| [Emerald Smart AI](https://github.com/CyanSMP64/Emerald_Smart_AI/releases/tag/smart-ai) | CyanSMP64 | none published |
| [FireRed Smart AI](https://github.com/tom-overton/pokefirered/releases/tag/smart-ai-v2) | tom-overton | none published |
| [Crystal Kaizo patches](https://www.stealmylyrics.com/kaizo/patch/) | stealmylyrics.com | none published |
| [Super Kaizo IronMON](https://github.com/PyroMikeGit/SuperKaizoIronMON) | PyroMikeGit | see repo |
| [Nat. Dex](https://github.com/CyanSMP64/NatDexExtension) | CyanSMP64 | none published |
| [Roguemon](https://github.com/something-smart/Roguemon-IronmonExtension) | Crozwords & something_smart | none published |
| [Emerald Archipelago](https://github.com/MicheleLeva/ArchipelagoEmeraldExtension) | WollyTD | none published |
| [Ironmon Connect](https://github.com/WaffleSmacker/IronmonConnect-IronmonExtension) | WaffleSmacker | not stated (NOASSERTION) |
| [Pokemon Stadium Brows](https://github.com/jtigues/BrowsTrackerAddOn), [Auto-Pedometer](https://github.com/jtigues/AutoPedometerTrackerExtension) | ninjafriend | none published |
| [Walking Pixel Pokemon](https://github.com/UTDZac/IronmonTracker-WalkingPixelPokemon) | eiphzor | MIT |
| [Pokemon Infinite Fusion](https://github.com/UTDZac/InfiniteFusion-IronmonExtension), [Sprite Is Me](https://github.com/UTDZac/SpriteIsMe-IronmonExtension) | UTDZac | MIT |
| [Name That Pokemon](https://github.com/ratcityretro/NameThatPokemon-IronmonExtension) | ratcityretro | none published |
| [Faster Battle Intro](https://github.com/mdmurphy2/Ironmon-fastforward) | Subwild | none published |
| [Encounter Automation](https://github.com/jciii91/ironmon-encounter-automation) | jciii91 | GPL-3.0 |
| [Safari Info Command](https://github.com/rudypdev/Pivot-IronmonExtension) | rudyp | none published |

### ROM hacks the launcher can play (not included)

`Launcher/app/hacks.py` has a folder and a note for these Gen 3 hacks. You get each hack's patch from its own release
page; the launcher never downloads or ships one, and plays them unrandomized and untracked.

| Hack | Author |
| --- | --- |
| Pokémon Unbound | Skeli |
| Pokémon Radical Red | soupercell |
| [Emerald Rogue](https://github.com/Pokabbie/pokeemerald-rogue) | Pokabbie |
| Inclement Emerald | BLAx501! |
| Pokémon Glazed | its original team |

### Rules and settings sources

The ruleset text and randomizer settings strings follow the community's official sources:

- [Ironmon randomizer settings gist](https://gist.github.com/UTDZac/a147c497424dfbd537d8c4b0c22b5621) (UTDZac): every settings string, copied by script
- [Ironmon rules gist](https://gist.github.com/valiant-code/adb18d248fa0fae7da6b639e2ee8f9c1) (valiant-code): Standard, Ultimate, Kaizo and Survival rules, also published at [ironmon.gg](https://ironmon.gg)
- [Kaizo / Survival / Ultimate ruleset details and banned moves](https://gist.github.com/psydetrack/884443c4c4054decce2804bb513d8d45) (psydetrack)
- [Super Kaizo IronMON](https://github.com/PyroMikeGit/SuperKaizoIronMON) (PyroMikeGit) and [Subpar Kaizo IronMON](https://github.com/arexbold/SubparKaizoIronMON) (arexbold)
- Gen 1 rules pastes (the Kaizo one by Kentacohut): [Kaizo](https://pastebin.com/XgD2iwLc), [Survival](https://pastebin.com/gjTsm2J4), [Super Kaizo](https://pastebin.com/KAn4VdPC)
- [Heart Gold rules gist](https://gist.github.com/piebandit/b58c02bad84f4ba9ac81c229f8f712bc) (piebandit), referenced from the Super Kaizo docs
- [Serebii's legendary list](https://www.serebii.net/pokemon/legendary.shtml), for the legendary bans

### Reverse-engineering references

- The [pret](https://github.com/pret) disassemblies: [pokered](https://github.com/pret/pokered),
  [pokeyellow](https://github.com/pret/pokeyellow), [pokegold](https://github.com/pret/pokegold),
  [pokecrystal](https://github.com/pret/pokecrystal), [pokeemerald](https://github.com/pret/pokeemerald),
  [pokeruby](https://github.com/pret/pokeruby) and [pokefirered](https://github.com/pret/pokefirered).
  The Gen 1/2 memory addresses and struct layouts come from their generated symbol files, and the known-good ROM
  hashes come from their `.sha1` files. The Boss Level Check extension's vanilla boss levels are generated from
  their trainer party headers. Only addresses, names and hashes are used; no disassembly code is copied.
  The pret projects publish no license.
- The randomizer's settings decoder was generated from the Randomizer ZX 4.6.1 sources (GPL-3.0); the sources
  themselves are not stored in this repo.

## License

This project's own code is released under the [MIT License](LICENSE). That covers everything except the
third-party material credited above, which keeps its own license: the bundled tracker extensions in
`modules/mods/bundled/` (MIT, each with its own `LICENSE`) and the license texts in
`modules/packaging/payload/LICENSES/`.
