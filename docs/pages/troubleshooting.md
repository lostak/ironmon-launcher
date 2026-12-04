# Troubleshooting

## BizHawk says "Not Responding" when a game starts

Usually it's busy, not broken. Give it up to a minute before you do anything.

- **The tracker is loading.** When a Gen 3 game opens, the Ironmon Tracker loads its data. BizHawk can freeze for several seconds while it does, and Windows may add "(Not Responding)" to the title.
- **A new seed is being built.** After **J + K + Enter**, the randomizer runs inside BizHawk (Gen 3). That takes a few seconds to half a minute, and BizHawk looks frozen until it's done.
- **The first game of a 60% ruleset.** The first time you play Kaizo or Survival (and Emerald Super Kaizo), the app builds the 60% Source ROM before BizHawk opens. The launcher shows "Building the 60% level boost Source ROM (one time only)". That takes about a minute, once.

Don't click the frozen window or press keys, because Windows may offer to close it. If it's still frozen after a couple of minutes:

1. Close BizHawk, using **Close BizHawk** on the Play tab or the X on the window.
2. Press **Continue** to reopen the same seed. Your save is kept when BizHawk closes normally.
3. If it keeps happening, open the **Console** tab (Ctrl + 3) and look for a red error message.

## The tracker disappeared

- **It's hidden.** Look at the toolbar under the game: if it says **Tracker: off**, click it to turn the tracker back on.
- **The Lua Console was closed.** The tracker runs in BizHawk's Lua Console. In the Ironmon window the console lives in the **Console** tab. If you ran BizHawk on its own, the console is a separate window. Closing that window stops the tracker, and attempts stop being logged. Leave it open (minimize it if it's in the way). To get the tracker back, close BizHawk and press **Continue**.
- **The tracker hit an error.** Open the **Console** tab. A red error message there means the tracker stopped. Close BizHawk and press **Continue**. If the same error comes back, note it down for a fix.
- **It's showing the other side.** **Start** (Enter) switches the tracker between your Pokemon and the enemy's. That's normal, not a fault.

## The game doesn't react to my keys

The game only takes keyboard input when its window has focus. Click once on the game picture, then try again. While you're on the Launcher tab, keys go to the launcher, not the game.

If the keys are still wrong, see [Controls](controls.md). For Game Boy games the app resets the keys each time it opens one, so closing BizHawk and pressing **Continue** puts them back.

## The game runs too slow or too fast

Check the speed buttons under the game: the highlighted one is the current speed. Click **1×** for normal speed. If you're holding **Tab**, you're fast-forwarding.

## "BizHawk is open"

The app won't start another game while BizHawk is running. Click **Close BizHawk** in the banner. Closing it normally keeps your save. **Reset attempts** also needs BizHawk closed, because the tracker keeps its own count while it's open.

## "The randomizer failed"

The message shows the randomizer's last lines.

- **Java wasn't found:** install 64-bit Java. If you just installed it, restart the PC once.
- **Out of memory:** the randomizer reserves about 4.5 GB. Close other big programs and try again.
- **A settings or ROM problem:** check the ruleset's readiness messages. See [What the readiness messages mean](readiness.md).

## "doesn't look like Pokemon ..." or "Wrong ROM?"

The file in that game's folder isn't a clean copy of the game: it might be patched, randomized, or a different region. See [What the readiness messages mean](readiness.md#the-rom).

## A patch "is for a different revision of your ROM"

Patches only fit the version they were made for (1.0 or 1.1). Get the patch for your version from the link in the ruleset panel and remove the wrong one.

## An attempt is missing from the log

- The log updates when you open the **Attempt log** tab, and every few seconds while it's open.
- For Gen 3, the tracker extension **LauncherBridge** has to be enabled. The app installs it and switches it on each time it opens a game, so if it was turned off, closing BizHawk and pressing **Continue** fixes it.
- If the Lua Console was closed during the run, nothing was recorded. Use **Log an attempt by hand**.

## My tracker settings were undone

The tracker saves its settings when BizHawk closes, and that overwrites `Settings.ini`. Change tracker settings inside the tracker, or edit `Settings.ini` only while BizHawk is closed.

## The stream overlay is blank

- Check that it's turned on: on the **Stats** tab it should say "The overlay is on".
- Use the exact address shown there. It only works on this PC.
- In OBS, refresh the Browser Source after turning the overlay on.

## Getting the attempt log back

The log is backed up to `OneDrive\Desktop\Ironmon\Attempt log backup`, with a dated copy for each of the last 30 days in `daily\`. To restore:

1. Close the Ironmon window.
2. Copy `attempts.json`, or a dated copy renamed to `attempts.json`, into `C:\Users\<you>\Ironmon\Launcher\data\`.
3. Start the app again.
