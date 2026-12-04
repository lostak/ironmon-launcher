# Mods

Mods change the game or add features to the tracker. They're optional, and you can turn each one on or off. There are two kinds: ROM patches and tracker extensions.

## ROM patch mods

These are `.ips`, `.bps` or `.ups` files that change the game itself, such as Faster Emerald, Faster FireRed or the QoL patches.

There's no following-Pokemon patch for an unmodified Emerald or FireRed that the randomizer can still read. The following-Pokemon games in the list are full ROM hacks: see the labels below. When a seed is built, the app makes a copy of your ROM, adds the ruleset's own patches, then adds your enabled mods in order, then randomizes. Your original ROM is never changed.

- **Order:** enabled patches are numbered. Patch 1 is applied first. Use the **Apply earlier** and **Apply later** arrows to change the order. Some patch authors say which order to use, and the app warns you if yours is different.
- **One game at a time:** a patch for another game is skipped, not counted as an error, so one mod list can cover several games.
- **Built copies** are kept in `Ironmon\Mods\built\` so the next seed starts faster. They're rebuilt whenever your mods change.

## Tracker extensions (Gen 3)

The Ironmon Tracker has an official extensions system that adds panels and features. The app installs the ones you turn on into `Ironmon-Tracker\extensions\` and switches them on in the tracker's settings.

- **BizHawk must be closed** for changes to go in, because the tracker rewrites its settings when it exits. If BizHawk is open, the card says **applies when BizHawk closes**, and the change is made before the next launch.
- You can still turn extensions on or off from the tracker's own Extensions screen. The Mods tab reads back what's really set.
- **LauncherBridge** is the app's own extension. It sends your progress to the attempt log. It isn't listed as a mod, and the app turns it back on at every launch.

Gen 1 and Gen 2 games don't use the Ironmon Tracker, so they have no tracker extensions. Instead the Mods tab lists **BizHawk add-ons** for them, such as **Lead Follower (Game Boy)**, which run alongside the app's own Gen 1/2 tracking. ROM patches for them work the same way as for Gen 3.

## Is it Ironmon-legal?

Each mod has a coloured label:

| Label | Meaning |
| --- | --- |
| **QoL**, **Display**, **Info aid**, **Stream**, **Ruleset patch** (green) | Fine for an Ironmon run. A ruleset patch only counts for the rulesets it belongs to. |
| **House rule**, **Automation** (blue) | Changes difficulty or a rule, or plays part of the game for you. Fine for your own runs, but check your ruleset and say so if you share the run. |
| **Separate challenge**, **ROM hack** (gold) | A different game with its own rules and setup, such as NatDex, Archipelago or a following-Pokemon ROM hack. The Ironmon randomizer and tracker can't use a full ROM hack: play it on its own. |
| **Casual** (red) | Makes the challenge much easier. It isn't an Ironmon attempt by the official rules. |

A mod meant for other rulesets shows a warning, but you can still use it.

## The status chip

The top of the Mods tab checks your enabled mods against the selected game and ruleset:

- **Ready** (green): nothing to fix.
- **N warnings** (gold): for example a mod meant for another ruleset, a casual mod, or a different apply order from the author's. You can still play.
- **Conflict** (red): the seed can't be built until you turn one of the clashing mods off. For example, two versions of Faster Emerald, two patches that change the same part of the ROM in different ways, a patch made for a different ROM version, or two extensions that use the same file.

Some mods already include a step the ruleset needs, so the app doesn't do it twice. Faster FireRed Super Kaizo contains the Smart AI patch. Faster Emerald 1.3.2 and Faster Emerald 1.2.1 with the 6% level increase already contain the Kaizo, Survival and Super Kaizo 60% level boost, so the app skips its own. For Standard and Ultimate, use Faster Emerald 1.2.1.

## Where mods come from

- **Included:** 14 tracker extensions and 1 BizHawk add-on come with the app.
  - From the community, with credit to their authors (their MIT licences allow it): Smacker Tracker, Auto Pokemon Themes, I'm Attached!, Tourney Point Tracker, Attacking Damage Calc., Death Quotes, HP Ruler, Favorites As Sources and Pixel Font.
  - Made for this app: **Lead Follower** (your lead walks behind you, for Gen 3; **Lead Follower (Game Boy)** does the same in Red, Blue, Gold, Silver and Crystal), **Boss Level Check** (the next leader, Elite Four member or champion and their ace's level for your ruleset), **Level Planner** (exp to the next level, evolution level and next move), **Run Timeline** (badges, bosses, level-ups, evolutions and faints with play time) and **Coverage** (what your lead's moves hit super effectively, neutrally, resisted or not at all, type by type). They only show what the game has already shown you, so they're fair for Ironmon.
- **Get it from the author:** the rest are listed with a **Get it** button that opens the mod's official page. Download the file there, then add it to the app. The app never downloads anything itself, and never downloads ROMs.

## Adding a mod

1. Drop the file on the box at the bottom of the Mods tab, click **Add mod…**, or put the file in `Ironmon\Mods\` (**Open Mods folder** opens it). An extension's release `.zip` works as it is.
2. The app checks the file. It recognises official releases by their checksum, and other files by their name. It refuses ROMs, damaged files and unsafe zips.
3. If the app can't tell which game a patch is for, pick the game in the **For** box on its card.
4. It appears under **Ready to turn on**. Click **Turn on**.

**Remove** moves a mod you added to `Ironmon\Mods\removed\`. Nothing is deleted. Included and listed mods can only be turned off.

## Patches some rulesets require

These aren't optional mods: the ruleset needs them. See [Getting started](getting-started.md#patches-some-rulesets-need).

- **Smart AI patch:** needed for Super Kaizo on Emerald, FireRed and LeafGreen.
- **Pseudo-fluctuating growth patch:** needed for every Crystal ruleset.

## Problems

- **"Conflict" won't go away:** read the red message under the chip. It names both mods, so turn one of them off.
- **An extension doesn't show in the tracker:** close BizHawk, then start the game again from the app. Check that **Enable custom extensions** is on in the tracker's Extensions screen.
- **A patch says it's for another version:** FireRed and LeafGreen have v1.0 and v1.1 ROMs, and many patches only fit one of them. Check [Readiness](readiness.md) to see which version you have.
