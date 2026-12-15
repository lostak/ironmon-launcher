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

The first line says what went wrong and what to do. **Details** under it shows the randomizer's last lines, and **Copy** copies them for asking for help.

- **Java couldn't set aside enough memory:** the randomizer asks Java for about 4.5 GB. When a PC can't spare that, the launcher tries again with 2 GB and then 1 GB on its own, which is plenty for a seed. If even that fails, close other big programs (a browser with many tabs, OBS). It can also mean your Java is the 32-bit kind: install 64-bit Java 21 (**Check setup…**, then **Get Java**).
- **It ran out of memory:** close other big programs and try again.
- **Your Java is too old:** install Java 21 (**Check setup…**, then **Get Java**).
- **Its file is missing or damaged:** run the Setup check (**Check setup…** on the Play tab) to get the randomizer back.
- **The disk is full:** free some space on the drive the Ironmon folder is on.
- **Windows wouldn't let it write the new ROM:** another program has the file open, often OneDrive syncing or an antivirus scan. Wait a moment and try again. If it keeps happening, pause OneDrive or let your antivirus trust the Ironmon folder.
- **It didn't finish in 10 minutes:** a seed usually takes under a minute, so the launcher stopped it. Close other big programs and try again.
- **Java wasn't found or couldn't be started:** install 64-bit Java 21. If you just installed it, restart the PC once.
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

The log is backed up a few seconds after every change, with a dated copy for each of the last 30 days and a snapshot zip for each of the last 14. The copies go to `OneDrive\Desktop\Ironmon\Attempt log backup` when OneDrive is set up on this PC, and to `Launcher\data\backup` when it isn't (then they're on this PC only, so download a backup now and then and keep it on another drive).

To put an earlier copy back, open the **Attempt log** tab and click **Backups…** at the bottom right (or **Backups…** in the Setup check):

1. Each copy is listed with its date, what kind it is and how many attempts it holds ("21 attempts, −3 vs now").
2. Click **Put back** on the one you want, then click again to go ahead.
3. The log as it was a moment ago is kept and listed at the top as **Your log before a restore**, so you can undo it the same way.

Attempts you played after the copy was made come back from the tracker's event files. Notes and edits made after it don't. The Attempt log says what happened for a week.

**Download a backup (.zip)** saves the log, its events, the launcher's settings and every in-game save and savestate as one zip, to keep on another drive or take to a new PC.

## Moving to a new PC, or restoring a backup zip

On the new PC (or a fresh copy of the launcher), open **Backups…** at the bottom of the **Attempt log** tab and click **Restore from a backup zip…** (the Setup check offers it too while your log is empty). Pick the zip that **Download a backup** made, or a nightly snapshot from the backup folder.

1. The launcher checks the zip and shows what's in it before anything changes: how many attempts the log holds and for which games, the settings (your runs, controls, Custom setups and the like) and the in-game saves and savestates. Each part says whether it replaces something of yours.
2. Untick what you don't want (only the saves, say) and click **Restore**. Close the game first if it's open.
3. Every file the restore writes over is kept first, and the list below shows it as **Before you restored a backup zip**. **Undo it** puts every one of those files back and takes away the ones the restore added. An undo is kept the same way, so it can be redone.

A zip that isn't a launcher backup, is damaged, or has a file that could land outside its folders is refused and nothing changes. Files in it that aren't part of a backup are left out. A zip you unzipped and zipped again (everything inside one folder) works too.

## Something's missing or a game won't start

Click **Check setup…** under the game picker on the Play tab (or **Check everything** on the Getting started card). The Setup check looks at everything the launcher needs, any time, and says what's wrong and how to fix it:

- **Tools:** BizHawk, the Ironmon Tracker, Randomizer ZX and Java, each on its own line. When one is missing and your copy has `Setup.bat`, **Run Setup** opens it in its own window; it asks before each download. With no Java, **Get Java** opens the Temurin download page. Original runs work without the randomizer and Java.
- **Your ROMs:** each game with a clean ROM, a ROM that isn't a clean copy (and why), or none yet. A ROM in the wrong folder (an Emerald ROM in `ROM\FireRed`, or straight in `ROM\`) is found too: **Move it** puts a clean one in its game's folder. Nothing is deleted or written over, and a ROM that isn't clean is left where it is. **Add a ROM…** in the same list picks a ROM from anywhere (Downloads, a zip) and puts a clean one in its folder.
- **Your data:** how many attempts are in your log, and where your backups go.

**Copy report** copies the check as text, with your home folder shown as `%USERPROFILE%`, for asking for help. **Check again** looks again after you've fixed something.

## Updating the launcher

A copy you downloaded checks for a new version a few times a day. When one is out, a note at the top of the page and the line under the **Attempt log** say so. **What's new in …** under the note lists what the new version changes; click **Update now** (close the game first). Only the launcher's own files change: your ROMs, saves, attempt log, mods and BizHawk settings stay as they are.

1. **The download shows how far it is** (a bar with the percent and the megabytes). It's checked against the release's checksum before anything changes; a download that doesn't match changes nothing.
2. **Installing is all or nothing.** Every file it replaces is kept first. If Windows won't let one file be replaced (a program has it open), every file already replaced is put back and the note says which file it was, so you never end up with half of one version and half of the other.
3. **Click Restart now** (or **Later**, and restart when it suits you; the note at the top keeps a **Restart now** button until you do). The window closes and opens again on the new version a few seconds later. It only restarts between runs: with a game open it asks you to close the game first. If the new version doesn't start (an error, or its window doesn't load twice in a row), the launcher **goes back to the version you had by itself** and says so, and it won't offer that version again. The next one is offered as usual.

To go back by hand, click **go back to …** on the line under the Attempt log, then **Restart now**. An update that changes BizHawk, the Tracker or another bundled program can't come through **Update now**: download the full zip from the release page and unzip it over your folder.
