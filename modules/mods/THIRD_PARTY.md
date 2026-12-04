# Third-party mods bundled with the mods module

These Ironmon Tracker extensions ship in `bundled/tracker/<id>/` unchanged, as published at the release tag below
(fetched 2026-12-04). Each is MIT licensed; its full license text is in `bundled/tracker/<id>/LICENSE`, and
`bundled/index.json` records the sha256 of every file. The MIT license requires the copyright notice and
permission notice to travel with the files: keep each LICENSE next to its files if you repackage them.

| Mod | Version | Author (copyright holder) | Source | License |
| --- | --- | --- | --- | --- |
| Smacker Tracker | 1.4 | 2024 WaffleSmacker | https://github.com/WaffleSmacker/SmackerTracker-IronmonExtension | MIT |
| Auto Pokemon Themes | 1.2 | 2023 Fellshadow | https://github.com/Fellshadow/Ironmon-Tracker-AutoPokemonThemes | MIT |
| I'm Attached! | 1.3 | 2023 UTDZac | https://github.com/UTDZac/ImAttached-IronmonExtension | MIT |
| Tourney Point Tracker | 3.3 | 2023 UTDZac | https://github.com/UTDZac/CrozwordsTourney-IronmonExtension | MIT |
| Attacking Damage Calc. | 1.2 | 2023 UTDZac | https://github.com/UTDZac/CalcAtk-IronmonExtension | MIT |
| Death Quotes | 1.1 | 2023 UTDZac | https://github.com/UTDZac/DeathQuotes-IronmonExtension | MIT |
| HP Ruler | 1.63 | 2026 WaffleSmacker | https://github.com/WaffleSmacker/IronmonHpRuler-IronmonExtension | MIT |
| Favorites As Sources | 1.0 | 2026 UTDZac (Zeke) | https://github.com/UTDZac/FavoritesAsSources-IronmonExtension | MIT |
| Pixel Font | 1.4 | 2026 Leopardly | https://github.com/Leopardly/PixelFontExtension | MIT |
| Lab Puddles | 1.1 | 2026 WaffleSmacker | https://github.com/WaffleSmacker/LabPuddles-IronmonExtension | MIT |
| Encounter Details | 2.0 | 2023 Joey Wunderlich (jwunderl) | https://github.com/jwunderl/EncounterDetails-IronmonExtension | MIT |

`bundled/tracker/lead_follower` (Lead Follower), `bundled/bizhawk/lead_follower_gb` (Lead Follower for Game Boy) and `tp_boss_check`, `tp_level_planner`, `tp_timeline` (Boss Level
Check, Level Planner, Run Timeline, exported from `modules/trackerplus`) are our own code, MIT, not third-party.
Lead Follower ships no images: at runtime it
draws the Tracker's own Walking Pals icon set (PMD Sprite Collab, credited in the Tracker) from the
user's Tracker install.

## Not bundled

Everything else in `data/catalog.json` is a link only. ROM patches by DrMaple, FDMajora and DrSeil,
and several extensions, publish no license, so they can't be redistributed; the user downloads them from the
official page and drops them in the Mods folder (they're recognised by sha1). Entries with a license that
still aren't bundled say why in `not_bundled_why`. No ROMs are ever downloaded or bundled.
