# Ironmon packaging: integration guide

Makes a clean, portable copy of the app that can be shared. By default it is the **full build**: Python, Java,
BizHawk, the Ironmon Tracker, the randomizer and the Visual C++ runtime are inside it, so the person receiving it
installs nothing (zero dependencies beyond Windows 10/11). `--slim` makes the small build instead, whose first-run
setup fetches the third-party tools from their official release pages. Standard library only (Python 3.11+). It only **reads** the live install.

```
modules/packaging/
  pin.py                    pins tool versions: downloads once, records size + SHA-256 in deps.json
  deps.json                 the pinned BizHawk 2.10, Ironmon Tracker 9.4.0, Randomizer ZX 4.6.1, Temurin JRE 21,
                            and for the full build Python 3.14.6 (bundle_only) and Temurin JDK 21 (build_tool)
  bundle.py                 the full build's runtimes (see below)
  build.py                  makes the distributable (folder, optional zip)
  payload/                  files that go into every build as they are
    setup/first_run.py      the first-run setup (download, hash check, unpack); skips bundle_only/build_tool entries
    setup/shortcuts.py      Start menu (and --desktop) shortcut with AppUserModelID Ironmon.Launcher + the app icon
    Setup.bat               finds Python 3.11+ (offers winget if missing), runs first_run.py
    Start Ironmon.bat       runs setup if it never ran, then starts Launcher\ironmon_launcher.pyw with pythonw
    README.txt              for the person receiving the app
    LICENSES/               BizHawk (MIT + cores note), Ironmon Tracker (MIT), Randomizer ZX (GPL-3.0)
  cache/                    downloaded archives (pin.py; the tests install from here offline). Not shipped.
  tests/test_packaging.py   python -m unittest discover -s tests
```

## Making a build

```
python build.py                          -> modules/packaging/dist/Ironmon
python build.py --out D:\share\Ironmon --zip
python build.py --scrub "Real Name"      also fail if this text appears anywhere
python build.py --slim                   the small build (setup downloads the tools on first start)
```

What goes in: `Launcher\` code (app, ui, lua, assets, tools, CHANGELOG), every folder under `modules\` except
`packaging` (it ships only its payload), the app's own `LICENSE` (MIT, copied from the install root; the build
fails without it), the payload, `setup\deps.json`, a generated `THIRD_PARTY_NOTICES.md` (opens with the app's
license and copyright line, then each third-party tool),
`ROM\README.txt`, `BUILD_INFO.json` and `MANIFEST.sha256` (hash of every file).

What never goes in:
- `ROM\`, `BizHawk\`, `Ironmon-Tracker\`, `Randomizer\`, `Settings\`, `Java\`, `Play Ironmon.bat`, `REVIEW.md`;
- `Launcher\data\` (attempt log, state, seeds, settings, events, theme, Edge window profile, backups);
- module working folders `runtime`, `_src`, `sources`, `validation`, `cache`, `dist`, `__pycache__`;
  `PROGRESS.md`, `REQUESTS.md`, `gen12_bridge_config.lua`;
- by extension: ROMs, saves, savestates, patches (`.gba .gb .gbc .nds .sav .srm .state .bps .ips .ups`), logs,
  archives and binaries (`.zip .7z .exe .dll .jar`), `.pyc`;
- by name: `attempts.json`, `state.json`, `ui_theme.json`, `events.jsonl`, `Settings.ini`, `launcher.log`.

Every text file has this PC's install path replaced with `<install folder>` and the home folder with
`%USERPROFILE%` (any slash style, any case). Then the finished build is scanned, and the build **fails** on any
forbidden file, any file whose bytes start like a Game Boy or GBA/NDS ROM (header check, whatever its name), or
the Windows user name / home path anywhere in a file (UTF-8 or UTF-16). `--out` must be outside the live install
(or under `modules/packaging/dist`), and an existing folder is replaced only if an earlier build made it.

A new module folder under `modules\` ships automatically. Put anything personal or bulky in one of the skipped
folder names above (or tell the packaging thread to add a rule).

## Full build (default): what's inside and how it's checked

`python pin.py` once (fills `cache/`), then `python build.py [--zip]`. About 3 minutes; 241 MB unpacked, 145 MB zipped.
Every archive is size- and SHA-256-checked against deps.json before use (all hashes are the publisher's own except
BizHawk's and the randomizer's, which publish none and are pinned at build and cross-checked byte-for-byte against the
live install).

| Folder | What | From | Checks at build time |
|---|---|---|---|
| `Python\` | CPython 3.14.6 with tkinter and Tcl/Tk 8.6.15, minus Doc, tests, IDLE, pip, headers, venv (18 parts) | python.org's full Windows package `python-3.14.6-amd64.zip` (the one the Python install manager uses; SHA-256 from python.org's index). Not the embeddable zip, which has no tkinter. | Every standard-library module the app's code imports (29, found by parsing all of Launcher\ and modules\) imports in the bundled Python, Tk starts, `sys.prefix` is its own folder, no `__pycache__` left. `python314.dll` and `_tkinter.pyd` are byte-identical to the C:\Python314 the launcher is used with. |
| `Java\` | A 49 MB runtime (the JRE is 152 MB) made with `jlink`: java.base, java.desktop, java.logging, jdk.crypto.ec, jdk.charsets, jdk.localedata (English) | Temurin JDK 21.0.13.1+2 from Adoptium (build tool only, never shipped) | `jdeps` on PokeRandoZX.jar must need nothing outside that list; `java -version`; the randomizer's CLI starts on it. By hand and in the tests: a real Emerald Kaizo seed randomizes on it. |
| `BizHawk\`, `Ironmon-Tracker\`, `Randomizer\` | The pinned official releases, unpacked exactly as first-run setup does | GitHub releases | Same code path as setup (zip-slip guarded). |
| `BizHawk\` and `BizHawk\dll\` | `msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll` | Copied from the Temurin runtime, which ships them | Found by reading the PE import tables of every BizHawk DLL: only these three VC++ files are needed (the `api-ms-win-crt-*` ones are the Universal CRT, part of Windows 10/11). |
| `setup\installed.json` | Marks setup as done (`"bundled": true`) | | `Start Ironmon.bat` never runs setup on a full build; running Setup.bat anyway changes nothing. |

The build's scan still runs over everything: the bundled binaries are allowed only if their SHA-256 is exactly what
the bundle step wrote; any other `.exe/.dll/.zip/.jar`, any ROM header, the user name or home path anywhere fails it.

`Start Ironmon.bat` and `Setup.bat` use `Python\pythonw.exe` / `python.exe` first. On first start of a full build
`Start Ironmon.bat` makes a Start menu shortcut ("Ironmon Launcher") with `System.AppUserModel.ID = Ironmon.Launcher`
(the ID the launcher's window sets in `app\host.py`) and `Launcherssets\icon.ico`, so a pinned shortcut and the
running window are one taskbar icon. Setup (slim build) asks before making it (`--no-shortcut` to skip). Shortcuts
are written with ctypes COM (IShellLinkW + IPropertyStore), no PowerShell or pywin32.

### What still isn't bundled, and why

| Thing | Why it stays outside |
|---|---|
| Microsoft Edge | The launcher page opens in Edge's app mode. Edge is part of Windows 10/11 and can't be redistributed; if it's missing the page opens in the default browser. |
| .NET Framework 4.8 | BizHawk needs it; it is part of Windows 10 (1903+) and 11 and isn't redistributable as files. |
| Universal C runtime (`api-ms-win-crt-*`, `ucrtbase.dll`) | Part of Windows 10/11. |
| ROMs | Never included or downloaded; the user supplies their own. |

Nothing else is left to download: every bundled component's license allows redistribution (BizHawk MIT, its cores
under their own open licenses as BizHawk itself distributes them; Tracker MIT; Randomizer ZX GPL-3.0; Temurin GPL-2.0
with Classpath Exception; Python PSF; the three VC++ files as redistributed with the Temurin runtime under Microsoft's
Visual C++ redistribution terms). THIRD_PARTY_NOTICES.md lists each with its license, archive hash and a link to the
exact source code (the GPL parts need that). If the app is shared widely, keep those source links valid (or keep
copies of the tagged sources).

Tk note: Python 3.14.7+ packages ship Tk 9.0. The full build stays on 3.14.6 (Tk 8.6, what the launcher is tested
on) until the launcher is tested on Tk 9.

## First-run setup (slim build)

`Setup.bat` (or `python setup\first_run.py`) installs into the build's own folder:

| component | from | check | to |
|---|---|---|---|
| BizHawk 2.10 | github.com/TASEmulators/BizHawk release asset | SHA-256 pinned at build (GitHub states none for this release) | `BizHawk\` |
| Ironmon Tracker 9.4.0 | github.com/besteon/Ironmon-Tracker release asset | SHA-256 = GitHub's published digest | `Ironmon-Tracker\` |
| Randomizer ZX 4.6.1 | github.com/Ajarmar/universal-pokemon-randomizer-zx release asset | SHA-256 pinned at build | `Randomizer\` |
| Temurin JRE 21.0.13.1+2 | api.adoptium.net | SHA-256 = Adoptium's published checksum | `Java\` (only if no Java 17+ is found) |

Each archive must match its size and SHA-256 exactly or it is refused before anything is unpacked. Unpacking
refuses absolute and `..` paths. A component whose marker file exists is skipped (`--repair` reinstalls,
merging so the tracker's settings survive). If Java had to be downloaded, setup offers to add `Java\bin` to the
user PATH (HKCU only) and `Start Ironmon.bat` also puts it on PATH for the launcher. If the Visual C++ runtime is
missing it offers Microsoft's installer (aka.ms link) and runs it only if Windows reports a valid Authenticode
signature from Microsoft Corporation. Options: `--yes`, `--from DIR` (use local archives, still hash-checked),
`--only bizhawk,tracker,randomizer,java`, `--repair`, `--no-path`, `--skip-java`, `--skip-vcredist`,
`--keep-downloads`, `--root`. It writes `setup\installed.json`. No ROMs are ever downloaded.

Moving to new tool versions: edit `COMPONENTS` in pin.py, run it (it re-checks publisher hashes and compares the
files with the installed copies), run the tests, rebuild.

## Verified

26 tests (`python -m unittest discover -s tests`, about 5 minutes; they build a slim and a full build in a temp
folder). Full build: contents and pruning, no `__pycache__`, `installed.json` marks it bundled; Java under 90 MB,
holds exactly the jlinked modules and no jlink; the VC++ DLLs next to BizHawk are the Temurin ones and Setup.bat on
a full build changes nothing; manifest hashes; the scan accepts the bundled binaries only while their hashes match;
notices list Python, the jlink origin, the VC++ files and the source links; **the launcher imports, starts Tk 8.6
and serves `/`, `/api/ping`, `/api/games` on the bundled Python with PATH cut to Windows only**, and `java_path()`
is the bundled Java; **a real Emerald Kaizo seed randomizes on the bundled Java** (the user's ROM is only read; the
seed stays in temp); the start scripts prefer the bundled Python; a shortcut made by `setup\shortcuts.py` reads
back (also through Windows' shell) with AppUserModelID `Ironmon.Launcher`, the app icon and the bundled pythonw.
Slim build (the earlier 17 checks):
17 tests: ROM-header, exclusion and path-scrub rules; a planted ROM (odd file name), save, attempt log and home
path are all caught; refuses to overwrite a folder it didn't make or to build inside the live install; zip-slip
refused; PATH editing; build contents, manifest hashes and zip; notices and deps; the app's LICENSE is in the build, the zip and the manifest, and the notices quote its copyright line. Then, in a temp folder: setup
from the cached official archives (all four hashes OK, portable Java runs, second run skips), a one-byte-corrupted
archive is refused with nothing unpacked; the built launcher imports with ROOT = the temp build, starts its
server, and answers `/`, `/api/ping`, `/api/theme`, `/api/games`, `/api/log` with paths inside the build; the
gen12, stats and romtools test suites pass inside the build (gen12's Lua test runs in the downloaded BizHawk's
Lua). Child processes run with USERPROFILE, HOME, OneDrive, APPDATA and LOCALAPPDATA pointed at the temp folder.
The last test checks (by content hash) that the live attempt log, seeds, settings, events, BizHawk config, Tracker
settings, ROM folder, the OneDrive attempt backup and the user PATH are unchanged.

Also done by hand: `Setup.bat` run from cmd in a scratch build, and a real (online) download of the randomizer
by first_run.py. Not exercised: the Visual C++ installer and the PATH write (both need a real user's consent),
and `Start Ironmon.bat` opening the window.

## Notes for the launcher thread (not changed here)

- `core.java_path()` now prefers `ROOT\Java` (done by the launcher thread), which the full build relies on.
- `Play Ironmon.bat` prefers `Ironmon\Python\pythonw.exe` (it isn't shipped; `Start Ironmon.bat` replaces it).
- `core.py` line 19 has this PC's path in a comment (the build scrubs it).
- `/api/games` said `bizhawkRunning: true` in the scratch build because this PC's own BizHawk was open: it seems to
  look for any EmuHawk, not only the one in its ROOT.
