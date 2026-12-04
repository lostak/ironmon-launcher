# Rulesets at a glance

Every ruleset shares the core Ironmon idea: a randomized game, one catch or kill per route, no shops, and permadeath. The harder rulesets add rules on top. Each one includes all the rules of the rulesets before it.

| Ruleset | In short | Gen 3 | Gen 1 and 2 |
| --- | --- | --- | --- |
| [Standard](rules-standard.md) | The base Ironmon rules: one catch or kill per route, permadeath, no shops. | All five | All six |
| [Ultimate](rules-ultimate.md) | Standard plus no-escape gyms, one-shot dungeons and a 6 Pokemon cap. | All five | All six |
| [Kaizo](rules-kaizo.md) | One Pokemon at a time, catch only, no healing items outside battle. | All five | All six |
| [Survival](rules-survival.md) | Kaizo with 10 Pokecenter heals, held items on boss trainers and a few loosened rules. | All five | All six |
| [Super Kaizo](rules-superkaizo.md) | Kaizo with Smart AI trainers, 6-Pokemon gym leaders and a forced pivot to a new Pokemon mid-game. | Emerald, FireRed and LeafGreen | Not offered |
| [Kaizo Doubles](rules-doubles.md) | Kaizo where every trainer battle is a 2v2 double battle. | All five | Not offered |
| [Original](rules-original.md) | The unmodified game: no randomizer, no patches, no Ironmon rules. | All five | All six |

## Which one to play

- **New to Ironmon:** start with **Standard**, which gives you the most room for mistakes.
- **The classic challenge:** **Kaizo**: one Pokemon at a time, catch only, and no healing items outside battle.
- **Kaizo with some help:** **Survival** gives you 10 Pokemon Center heals, but boss trainers hold items.
- **For experts:** **Super Kaizo** (smarter trainers, bigger gym teams) and **Kaizo Doubles** (every trainer battle is 2v2).
- **Just the game:** **Original** plays your ROM unmodified, with no Ironmon rules.

For Gen 1, the official list recommends **Yellow** over Red and Blue.

## How seeds are made

- **One pass:** most rulesets randomize your clean ROM once per attempt.
- **60% level boost:** Kaizo and Survival in Ruby, Sapphire, Emerald, Gold, Silver and Crystal, and Emerald Super Kaizo, raise levels by 60%. The app builds a Source ROM once with +6%, then randomizes each seed from it with +50% (1.06 x 1.5 = 1.59).
- **Two passes (Gen 1):** Red, Blue and Yellow have no suitable growth rate, so each seed is randomized twice with two settings files. The app does both.
- **Patches:** Super Kaizo needs a Smart AI patch, and Crystal needs a growth patch. You add the file, and the app applies it to a copy. See [Getting started](getting-started.md#patches-some-rulesets-need).

## Sources

- [ironmon.gg: the official IronMon rules (the primary source)](https://ironmon.gg)
- [IronMon rules gist (where ironmon.gg leads)](https://gist.github.com/valiant-code/adb18d248fa0fae7da6b639e2ee8f9c1)
- [Ironmon randomizer settings](https://gist.github.com/UTDZac/a147c497424dfbd537d8c4b0c22b5621)
- [Super Kaizo IronMON](https://github.com/PyroMikeGit/SuperKaizoIronMON)
- [Banned moves list](https://gist.github.com/psydetrack/884443c4c4054decce2804bb513d8d45)
- [Legendary Pokemon list](https://www.serebii.net/pokemon/legendary.shtml)
- [Gen 1 Kaizo ruleset](https://pastebin.com/XgD2iwLc)
- [Gen 1 Survival ruleset](https://pastebin.com/gjTsm2J4)
- [Gen 1 Super Kaizo ruleset](https://pastebin.com/KAn4VdPC)

The rule text in this help is a plain-language summary. If something here disagrees with the official rules, the official rules win.
