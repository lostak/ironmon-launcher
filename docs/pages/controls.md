# Controls

The keys below are the defaults. To change any of them (keyboard or controller), press **Change controls…** under the key list on the Play tab: click a box, press the new key or controller button, and Save. Esc cancels, Backspace clears, and Reset to defaults puts these back. Clashes are flagged before you can save. BizHawk picks up new game keys the next time a game opens.

BizHawk is set up for keyboard play, and an Xbox-style controller works too. For Game Boy games the app checks the keys each time it opens a game.

## Game buttons

| Game Boy / GBA button | Keyboard | Controller |
| --- | --- | --- |
| D-pad | **W A S D** | D-pad or left stick |
| A | **K** | A |
| B | **J** | X |
| L (GBA only) | **U** | Left bumper |
| R (GBA only) | **O** | Right bumper |
| Start | **Enter** | Start |
| Select | **Space** | Back |

For Game Boy games, turbo (auto-fire) on A and B is switched off, so a held button doesn't repeat.

## New seed: J + K + Enter

When a run ends, hold **J + K + Enter** (B + A + Start) for about a second. The next seed is built, it counts as a new attempt, and it loads in place.

- **Gen 3:** the Ironmon Tracker does this with its own "Load next seed" combo. BizHawk freezes for a few seconds to half a minute while the randomizer runs. Wait for it, and don't click the window while it's frozen.
- **Gen 1 and 2:** the app's Gen 1/2 tracking does the same and loads the new seed into BizHawk when it's ready.

Each new attempt starts from a blank save. The old save is kept as `.previous`, so you never need Up + B + Select on the title screen.

You can also press **New attempt** on the Play tab.

J + K + Enter only rolls the run that's open in the game. Your other runs (see [Several runs at once](getting-started.md#several-runs-at-once)) keep their seeds, saves and attempt counts.

## Rules panel: `

Press **`** (the key left of 1) or the **Rules** button to open the rules for the game and ruleset you're playing, over the game. Type in its search box to filter: everyday words work too, such as "potion", "dead", "box", "e4", "champion" or a leader's name. Press **`** or **Esc** again to close it and go back to the game.

## Ironmon Tracker (Gen 3)

The tracker reads the same buttons you play with:

| Button | Keyboard | What it does |
| --- | --- | --- |
| Start | Enter | Switch between your Pokemon and the enemy's |
| L | U | Cycle through stats, or go to the previous page |
| R | O | Next page, mark a stat, or the info shortcut |

You can change these in the tracker's own settings.

## Speed and window keys

| Key | What it does |
| --- | --- |
| **Tab** (hold) | Fast-forward while held |
| **=** / **-** | Speed up / slow down one step |
| **Shift + =** | Back to normal speed |
| **F11** | Game fullscreen on or off (works while you play) |
| **Esc** | Leave game fullscreen |
| **Ctrl + 1 / 2 / 3** | Launcher, Game or Console tab |
| **F12** | BizHawk screenshot |
| **`** (left of 1) | Open or close the rules list for the game you're playing (searchable; Esc closes it too) |
| Right-click the game | BizHawk's menu |

See [Speed and fullscreen](speed-and-fullscreen.md) for the speed buttons under the game.

## Keys in the launcher's pages

These work on the Play, Attempt log, Stats, Pokédex, Mods and Help tabs:

| Key | What it does |
| --- | --- |
| **Ctrl + R** or **F5** | Refresh the tab's data where you are: your filters, search, scroll and the box you were in stay |
| **Ctrl + F** | Go to the tab's search box (Attempt log, Pokédex, Help) |
| **Esc** | Close the open dialog or message |
| **Enter** | Save a one-line form, such as an attempt you're editing (in Notes it starts a new line) |
| **/** | Go to the Attempt log's search box |
| **Ctrl + C / X / V / A / Z / Y** | Copy, cut, paste, select all, undo, redo in any box |
| Right-click a box or selected text | Cut, Copy, Paste and Select all (greyed out when there's nothing to do) |

While you're typing in a box, the window's own keys (the Rules key **`** and any letter you bound) type into the box instead. The Rules panel's search box and the Console's line have the same right-click menu and keys.

## Keys to leave alone

BizHawk has save states (**F1** to **F10** load, **Shift + F1** to **F10** save, **I** quick save, **P** quick load) and rewind (**Shift + R**). Ironmon doesn't allow save states or rewinding, so don't use them during a run. Watch out for **I** and **P**: they sit right next to U and O (L and R). Pressing I by mistake only saves a state, which does no harm if you never load it, but P loads one.
