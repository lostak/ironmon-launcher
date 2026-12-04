# What the readiness messages mean

Before you start, the app checks everything a ruleset needs: the ROM, any patch, the settings files and the tools. When something is missing, the ruleset panel lists it with the fix. This page explains each message.

## States

| State | Meaning | Blocks play? |
| --- | --- | --- |
| **OK** | Found and checked. | No |
| **Missing** | You need to add something. The message says what and where. | Yes |
| **Auto** | The app builds it for you, for example the 60% Source ROM. | No |
| **Warning** | Worth knowing, such as an unofficial ruleset. | No |
| **Error** | This combination can't be played, for example Super Kaizo on Ruby. | Yes |

When nothing blocks, the summary reads "Ready to play." Otherwise it reads "Missing:" followed by the list.

## The ROM

The app reads every file in `ROM\<Game>\` and compares it with the known clean copies of each English release (Red, Blue, Yellow, Gold, Silver, Crystal 1.0 and 1.1, Ruby and Sapphire 1.0 to 1.2, Emerald, FireRed and LeafGreen 1.0 and 1.1).

| What you see | What it means | What to do |
| --- | --- | --- |
| Verified clean | An exact match for a known good copy. | Nothing. |
| Patched | A copy the app made by applying a patch to your clean ROM. It's still intact. | Nothing. Keep the clean ROM too: new seeds are built from it. |
| Modified | It's the right game, but not a clean copy. It might be patched, already randomized, a ROM hack, or a bad copy. | Use an unmodified ROM. |
| Bad dump | The file is damaged: its built-in checksum is wrong, or it's trimmed or padded. | Get a fresh copy of your game. |
| Unsupported | The right game, but a Japanese or European-language release. | Use the English (USA) version. |
| Unknown | Not a Pokemon game the app knows. | Check you put the right file in the right folder. |
| Unreadable | Empty, unreadable, or a `.zip` holding no ROM or several ROMs. | Put one ROM per `.zip`, or unzip it. |
| No ROM found | The folder is empty. | Add your ROM. |

**Version matters for patches.** FireRed and LeafGreen have separate Smart AI patches for version 1.0 and 1.1, and Crystal has separate growth patches for 1.0 and 1.1. A patch only fits the version it was made for. If your ROM is a version a ruleset doesn't support, the message says so.

## Patches

| Message | Meaning |
| --- | --- |
| *patch name* fits *your ROM* | The patch is right for your game and version. |
| No patch file found | Add the patch file to `ROM\<Game>\`. The message links to the download page. |
| Found *file*, but none fits *your ROM* | The patch is for a different game or a different version, for example a FireRed 1.0 patch with a 1.1 ROM. Get the one for your version. |
| Candidate files found; checked once the ROM is there | Add the ROM first. |

Patch files must be intact `.ips` or `.bps` files. The app never changes your original ROM: it writes the patched game to a separate file.

## Settings files

The ruleset settings come from the official Ironmon settings list. Each file is checked against its fingerprint. "Missing or changed" means a settings file was edited or deleted. Rebuild them by running `modules\rulesets\tools\build.py`.

## The 60% Source ROM (Auto)

Kaizo and Survival in Ruby, Sapphire, Emerald, Gold, Silver and Crystal, plus Emerald Super Kaizo, raise trainer and wild levels by 60% instead of 50%. The randomizer can't do 60% in one step, so the app first makes a "Source ROM" with +6%, then randomizes every seed from it with +50% (1.06 x 1.5 = 1.59). The Source ROM is built once, the first time you play that ruleset. That takes about a minute; after that it's reused.

## Tools

| Item | Fix when missing |
| --- | --- |
| Java | Install a 64-bit Java, such as Temurin. If you just installed it, restart the PC once. |
| Randomizer ZX | Put `PokeRandoZX.jar` (ZX 4.6) in the `Randomizer` folder. |
| BizHawk | Install BizHawk 2.10 in the `BizHawk` folder. |
| Ironmon Tracker (Gen 3) | Install the Ironmon Tracker in the `Ironmon-Tracker` folder. |

## Errors and warnings about the ruleset

- **Super Kaizo on Ruby or Sapphire:** there's no Smart AI patch for those games, so it can't be played.
- **Unofficial:** Super Kaizo is its creator's experimental ruleset. Gold and Silver are unofficial because no growth patch exists for them yet, so seeds may not be fully Ironmon-legal.
- **Adapted:** Ruby and Sapphire use Emerald's settings, since the official list has none of their own.
