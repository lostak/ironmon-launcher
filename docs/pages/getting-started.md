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

Not sure everything is there? **Check setup…** under the game picker on the Play tab checks every tool, every game's ROM and your backups, and fixes what it safely can. See [Troubleshooting](troubleshooting.md).

## 1. Add your ROMs

The quickest way: **Add a ROM…** on the Play tab (or in the Getting started card or the Setup check), or drag the file onto the window. Pick it wherever it is, Downloads or a `.zip` included. The app checks it by hash and copies a clean ROM into the right game's folder; your file isn't moved or changed. A file that can't be used gets a sentence saying what it is (another region, already patched or randomized, a ROM hack, damaged, a patch or a save rather than a ROM) and which versions work. It never writes over a file, and a ROM that's already there isn't added twice.

Or put each game in its own folder under `ROM\` yourself:

`ROM\Red`, `ROM\Blue`, `ROM\Yellow`, `ROM\Gold`, `ROM\Silver`, `ROM\Crystal`, `ROM\Ruby`, `ROM\Sapphire`, `ROM\Emerald`, `ROM\FireRed`, `ROM\LeafGreen`

- **File names:** any file name works. A `.zip` holding a single ROM works too.
- **Versions:** use an unmodified English (USA) copy. The app checks each file against the known good copies of every version, so it can tell a clean ROM from a patched, randomized or damaged one. Japanese and European-language versions aren't supported.
- **Ignored files:** files whose names contain "source", "autorandomized", "previousattempt" or "patched" are files the app made, so it skips them.

The **Game** cards on the Play tab tell you when a ROM is found. **ROM ready** means a clean ROM is there. **Wrong ROM?** means a file is there but it isn't a clean copy of that game. **Needs ROM** means the folder is empty. See [What the readiness messages mean](readiness.md).

## 2. Pick a game and a ruleset

On the **Play** tab:

1. **Generation:** Gen 1 (Red, Blue, Yellow), Gen 2 (Gold, Silver, Crystal) or Gen 3 (Ruby, Sapphire, Emerald, FireRed, LeafGreen).
2. **Game:** a game whose ROM is in place.
3. **Ruleset:** Standard, Ultimate, Kaizo, Survival, Super Kaizo, Kaizo Doubles or Original. Gen 1 and 2 offer Standard, Ultimate, Kaizo, Survival and Original. **Original** is the unrandomized game with no Ironmon rules: the run is logged until you beat the final boss or lose to them. See [Rulesets at a glance](rules-overview.md).

Labels on a ruleset card:

- **60% level boost:** this ruleset needs a one-time "Source ROM". The app builds it automatically the first time, which takes a minute.
- **2-pass seed:** each Gen 1 seed is made in two randomizer passes. The app does both.
- **Needs patch:** you need to add a patch file first. The panel below the cards says which one and where to get it.
- **Unofficial / Emerald settings:** the ruleset isn't one of the official ones, or it borrows Emerald's settings. Hover over the label for details.

## 3. Play

- **Start attempt 1** makes the first seed and opens the game.
- **Continue attempt N** reopens your current seed and save.
- **New attempt** makes a fresh seed and counts a new attempt. The new seed starts with a blank save, so you don't need to clear the save on the title screen.
- **Reset attempts** starts counting from 1 again. Past attempts are archived, not deleted.

### Several runs at once

The **Runs** row under the ruleset lets you keep more than one run going. **+ New run** starts another run of the same game and ruleset, with its own seed, save and attempt count. Your other runs stay exactly as they were. You can also have runs of other rulesets and other games going at the same time.

Click a run's chip, then **Continue** to pick up where you left off. Only one game is open at a time, so switch runs by closing the game and continuing another. **Archive this run** takes an extra run off the list without deleting anything. Its seed, save and attempts stay on disk, and the **Archived** list can restore it. The **Main** run of each game and ruleset can't be archived; use **Reset attempts** instead.

### Your saves are safe

- **Every new seed starts blank:** the old save is moved aside as `.previous`, and an older `.previous` gets a date stamp. No save is ever deleted. This matters most for **Original**, where the save is the whole playthrough.
- **Saves are written while you play:** BizHawk normally writes your in-game save only when the game closes. The app writes it as soon as you save in the game, so a crash or a power cut doesn't lose your progress.
- **Backed up:** the OneDrive backup (see [Attempt log, stats and the stream overlay](stats-and-overlay.md)) includes the latest save of every game. **Backups…** on the Attempt log tab downloads all of it as one zip, or puts an earlier copy of your log back (see [Troubleshooting](troubleshooting.md)).

The game opens in the **Game** tab of the Ironmon window. For Gen 3 the Ironmon Tracker sits on the right.

When a run ends, hold **J + K + Enter** (B + A + Start) for about a second to roll the next seed without leaving the game. See [Controls](controls.md).

To check a rule mid-run, open the **Rules** panel in the game window (the **Rules** button or the `` ` `` key). Its search box understands everyday words: "potion", "dead", "box", "e4" or a leader's name such as "Whitney" all find the right rules.

## 4. Your attempts are logged for you

The tracker reports your lead Pokemon, level, badges, location, the trainers you beat and how the run ended. Each attempt shows up on the **Attempt log** tab, and the **Stats** tab sums them up. You only add the cause of death and any notes. See [Attempt log, stats and the stream overlay](stats-and-overlay.md).

## Patches some rulesets need

| Ruleset | Patch | Where it goes |
| --- | --- | --- |
| Super Kaizo (Emerald, FireRed, LeafGreen) | Smart AI patch (`.ips`) for your exact game and version | `ROM\<Game>\` |
| Every Crystal ruleset | Pseudo-fluctuating growth patch (`.bps`) for your Crystal version | `ROM\Crystal\` |

Drop the patch file in the game's folder next to the ROM. The app checks that it fits your ROM, applies it to a copy and leaves your ROM untouched. The ruleset panel links to the official download page.
