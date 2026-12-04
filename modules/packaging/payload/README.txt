IRONMON
=======

An all-in-one launcher and tracker for Pokemon Ironmon runs (Gen 1, 2 and 3): it makes randomized seeds with the
official Ironmon settings, opens them in BizHawk with the right tracker, and logs every attempt.

What you need
  - Windows 10 or 11 (64-bit)
  - Your own Pokemon ROMs. None are included, and the app never downloads any.
  That's all if you have the full download (it has Python, Java and BizHawk folders): nothing to install.
  The slim download instead needs Python 3.11+ with tkinter (Setup.bat offers to install it) and an internet
  connection on first start.

First start
  1. Unzip this folder somewhere you can write to, for example Documents\Ironmon (not Program Files).
  2. Full download: skip this step. Slim download: double-click Setup.bat. It downloads, from their official
     release pages, BizHawk 2.10 (emulator), Ironmon Tracker 9.4.0, Universal Pokemon Randomizer ZX 4.6.1,
     and Eclipse Temurin Java 21 only if you don't already have Java 17 or newer.
     Every download is checked against the SHA-256 in setup\deps.json and refused if it doesn't match.
     It may also offer Microsoft's Visual C++ runtime, which BizHawk needs (checked for Microsoft's signature).
  3. Put your ROMs in the ROM folder. The launcher shows which file goes where.
  4. Double-click "Start Ironmon.bat".

What setup changes on your PC
  The full download changes nothing outside its own folder. For the slim download: only this folder, plus (if you agree) your user PATH gets the Java folder when Java had to be downloaded,
  and the Visual C++ runtime gets installed when it was missing. Setup.bat --yes accepts the defaults without
  asking; Setup.bat --repair reinstalls the tools; Setup.bat --help lists the other options.

Your data
  Attempts, seeds and settings are kept in Launcher\data. Back that folder up to keep your history.

Licenses
  This app is MIT licensed (see LICENSE). The third-party tools it includes or downloads keep their own licenses:
  see THIRD_PARTY_NOTICES.md and the LICENSES folder.
