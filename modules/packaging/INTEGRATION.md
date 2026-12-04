# Ironmon packaging: integration guide

Makes a clean, portable copy of the app that can be shared, plus a first-run setup that fetches the third-party
tools from their official release pages. Standard library only (Python 3.11+). It only **reads** the live install.

```
modules/packaging/
  pin.py                    pins tool versions: downloads once, records size + SHA-256 in deps.json
  deps.json                 the pinned BizHawk 2.10, Ironmon Tracker 9.4.0, Randomizer ZX 4.6.1, Temurin JRE 21
  build.py                  makes the distributable (folder, optional zip)
  payload/                  files that go into every build as they are
    setup/first_run.py      the first-run setup (download, hash check, unpack)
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

## First-run setup (in the build)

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

- `core.java_path()` doesn't look in `ROOT\Java`. The build works around it with PATH, but checking
  `os.path.join(ROOT, "Java", "bin", "java.exe")` first would make the portable Java work without PATH.
- `Play Ironmon.bat` hardcodes `C:\Python314\pythonw.exe` (it isn't shipped; `Start Ironmon.bat` replaces it).
- `core.py` line 19 has this PC's path in a comment (the build scrubs it).
- `/api/games` said `bizhawkRunning: true` in the scratch build because this PC's own BizHawk was open: it seems to
  look for any EmuHawk, not only the one in its ROOT.
