# Getting started

Ironmon is a hard Pokemon challenge. You play a randomized game with one Pokemon, and when it faints the run is over. This app builds each randomized game (a "seed") for you, opens it in the BizHawk emulator with a tracker beside it, and logs every attempt automatically.

## What's already installed

Everything the app needs lives in the Ironmon folder (`C:\Users\<you>\Ironmon`):

| Folder | What it is |
| --- | --- |
| `BizHawk\` | The emulator that runs the game. |
| `Ironmon-Tracker\` | The Gen 3 tracker shown beside the game. |
| `Randomizer\` | Randomizer ZX, which makes each seed. It needs Java. |
| `ROM\` | Your games go here, one folder per game. |
| `Launcher\` | This app. Your attempt log is in `Launcher\data\`. |

The app never downloads games. You supply your own.

## 1. Add your ROMs

Put each game in its own folder under `ROM\`:

`ROM\Red`, `ROM\Blue`, `ROM\Yellow`, `ROM\Gold`, `ROM\Silver`, `ROM\Crystal`, `ROM\Ruby`, `ROM\Sapphire`, `ROM\Emerald`, `ROM\FireRed`, `ROM\LeafGreen`

- **File names:** any file name works. A `.zip` holding a single ROM works too.
- **Versions:** use an unmodified English (USA) copy. The app checks each file against the known good copies of every version, so it can tell a clean ROM from a patched, randomized or damaged one. Japanese and European-language versions aren't supported.
- **Ignored files:** files whose names contain "source", "autorandomized", "previousattempt" or "patched" are files the app made, so it skips them.

The **Game** cards on the Play tab tell you when a ROM is found. **ROM ready** means a clean ROM is there. **Wrong ROM?** means a file is there but it isn't a clean copy of that game. **Needs ROM** means the folder is empty. See [What the readiness messages mean](readiness.md).

## 2. Pick a game and a ruleset

On the **Play** tab:

1. **Generation:** Gen 1 (Red, Blue, Yellow), Gen 2 (Gold, Silver, Crystal) or Gen 3 (Ruby, Sapphire, Emerald, FireRed, LeafGreen).
2. **Game:** a game whose ROM is in place.
3. **Ruleset:** Standard, Ultimate, Kaizo, Survival, Super Kaizo or Kaizo Doubles. Gen 1 and 2 offer the first four. See [Rulesets at a glance](rules-overview.md).

Labels on a ruleset card:

- **60% level boost:** this ruleset needs a one-time "Source ROM". The app builds it automatically the first time, which takes a minute.
- **2-pass seed:** each Gen 1 seed is made in two randomizer passes. The app does both.
- **Needs patch:** you need to add a patch file first. The panel below the cards says which one and where to get it.
- **Unofficial / Emerald settings:** the ruleset isn't one of the official ones, or it borrows Emerald's settings. Hover over the label for details.

## 3. Play

- **Start attempt 1** makes the first seed and opens the game.
- **Continue attempt N** reopens your current seed and save.
- **New attempt** makes a fresh seed and counts a new attempt. Your old save is kept next to it as `.previous`, so you don't need to clear the save on the title screen.
- **Reset attempts** starts counting from 1 again. Past attempts are archived, not deleted.

The game opens in the **Game** tab of the Ironmon window. For Gen 3 the Ironmon Tracker sits on the right.

When a run ends, hold **J + K + Enter** (B + A + Start) for about a second to roll the next seed without leaving the game. See [Controls](controls.md).

## 4. Your attempts are logged for you

The tracker reports your lead Pokemon, level, badges, location, the trainers you beat and how the run ended. Each attempt shows up on the **Attempt log** tab, and the **Stats** tab sums them up. You only add the cause of death and any notes. See [Attempt log, stats and the stream overlay](stats-and-overlay.md).

## Patches some rulesets need

| Ruleset | Patch | Where it goes |
| --- | --- | --- |
| Super Kaizo (Emerald, FireRed, LeafGreen) | Smart AI patch (`.ips`) for your exact game and version | `ROM\<Game>\` |
| Every Crystal ruleset | Pseudo-fluctuating growth patch (`.bps`) for your Crystal version | `ROM\Crystal\` |

Drop the patch file in the game's folder next to the ROM. The app checks that it fits your ROM, applies it to a copy and leaves your ROM untouched. The ruleset panel links to the official download page.
