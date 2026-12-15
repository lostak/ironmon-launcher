# Launcher test suite

From `C:\Users\<you>\Ironmon`:

```
python tests\run_tests.py            # everything, about 15 s (runs the real randomizer)
python tests\run_tests.py --fast     # skip the randomizer runs, about 1 s
python tests\run_tests.py server     # only test files whose name contains "server"
python tests\run_tests.py -v         # list every test
```

The exit code is 0 when every test passes or fails as expected. Python standard library only.

After the launcher's tests it also runs the stats module's own tests (`modules\stats\tests`: the math behind the
Log tab, the Stats tab and the overlay) in a separate Python, and the exit code covers both. A pattern applies to
them too (`run_tests.py ironstats`).

## Safe by design

Each run copies the launcher's code, `modules\`, the randomizer jar and the Emerald ROM into a new
temp folder (`%TEMP%\ironmon-tests-*`). It imports the launcher from that copy, so `core.ROOT`
points there. The real `attempts.json`, `state.json`, Ironmon Tracker folder and OneDrive backup are
never opened.

The server tests replace `os.startfile`, `subprocess.Popen` and `core.launch` with recorders, so
nothing is opened or launched. The temp folder is deleted afterwards. To keep it, set
`IRONMON_KEEP_SANDBOX=1`.

## What's covered

| file | what it checks |
| --- | --- |
| `test_server_security.py` | The real server on a free port. It accepts the UI's own requests. It refuses `text/plain` and form POSTs, foreign `Origin` and `Host` headers, and `/api/open` outside the root, in a sibling folder, or on a file to run. It also checks `/runs/` and `/assets/` traversal, and that `/api/log` still works with a broken record. |
| `test_seed_pipeline.py` | The real Emerald ROM through `source_rom`/`roll`. Standard is rolled twice: it checks the seed header and size, that romtools sees a randomized Emerald, the attempt counter, `state.json`, the log record, the seed log, PreviousAttempt and Reset. Kaizo builds its 60% Source ROM once and reuses it. A damaged cached ROM is rebuilt. Super Kaizo without a patch names what's missing, and a bogus "smart" .ips is refused. |
| `test_attempt_log.py` | Gen 3 and Gen 1/2 events become records. It covers the legacy `RSE Kaizo` name and attempts that are reset. Unknown profiles, bad attempt numbers, broken JSON, non-object JSON and wrong-typed fields are skipped. Half-written lines are handled, as are event files that shrink. Records with an unknown game, an unknown ruleset or missing fields can't break the summary or the CSV. It also checks manual entry validation and CSV formula escaping. |
| `test_log_safety.py` | A damaged `attempts.json` (cut off, not JSON, wrong shape) is kept as `attempts.broken-*.json` and the newest good backup (latest copy, daily snapshot or nightly zip) is put back, or the log is rebuilt from events. The backup never copies a damaged log. Broken `state.json` is kept aside; Tracker files and caches are never moved. Attempt edits and manual entries with a bad Result, Level, Badges or over-long text are refused with a message and nothing is saved; the server answers 400 with it. |
| `test_help.py` | The Help tab on the real server: `/api/help` answers with `docs/index.json`, every page in it loads from `/api/help/page/<id>`, sections and in-app "?" links point at real pages, unknown or escaping page ids are 404, and a copy without `docs/` says the help isn't installed. The sandbox copies `docs/` like the build and the updater do. |
| `test_narrow_header.py` | The top bar on a narrow window: Stream mode sits outside the tab row, the tabs scroll sideways under 940 px and the open tab is kept in view. |
| `test_narrow_log_stats.py` | The Attempt log and Stats on a narrow window: every attempt cell has a place in both card layouts (mid-size under 960 px, phone under 720 px) and a label, the mid-size card's button column has one fixed width, the card rules apply under 960 px only (the wide table is untouched and no desktop rule touches them), between 960 and 1279 px the table drops the Game column and wraps the cause, and from 960 px up it breaks names only between words and keeps the start time whole (those two are the only rules that reach 1280 px and up; any other media query fails the test), Every game and mode puts the count on its own line and the Friends code box gets a whole row, Personal bests becomes cards, and the charts ask for a 320-wide layout under 560 px. On the real server `/api/chart/<name>.svg?w=320` is 320 wide and a bad `w` gives the usual 500. |
| `test_stats_starters.py` | The Stats tab's Starters and Deaths by level panels: both are on the tab, the page reads the fields `/api/stats` sends (starters with their furthest run, deaths by level, the average death level) and escapes the name, the star ranks like the best run (`ironstats.compute.progress_key`), and a narrow panel puts the counts under the name. |
| `test_starter_filter.py` | The Attempt log's starter filter: `starter=` matches the whole starter name (any case or accents), never a run that Pokémon ended, combines with the search, result and Ended by filters, is refused over 100 characters (400 from `/api/log` and `/api/export.csv`), and the CSV and its file name follow it. The page sends it with the rest of the query and the export link, shows a removable "Starter: ..." chip, makes the Starter cell a button styled like plain text, and the Stats tab's Starters rows open the log in the same game and mode. |
| `test_stats_log_agree.py` | The Stats tab and the Attempt log count the same attempts: every starter's count on `/api/stats` is what `/api/log?starter=` finds (every game, one run, a Custom setup's chip), archived attempts are out of both and `/api/stats` says how many (per game and mode), and a starter, cause or trainer in another case or with accents is one name in the Stats tab and the Log tab's bars, each finding as many attempts as its count. The log has a chip and a group per Custom setup. |
| `test_day_recap.py` | The Play tab's Day recap (`session.day_recap`, `/api/session/recap`): the day's counts, best run, new personal bests against the days before (none on a mode's first day; archived attempts aren't the best to beat), bosses beaten for the first time, the days played before and after, the last day played when today has none, time played and today's goal, the text to copy, a bad date (400), and that the page escapes names. |
| `test_period_recap.py` | The Day recap's Month and Year views (`session.period_recap`, `/api/session/recap?period=month&key=` / `period=year`): the counts, a column per day (28 to 31) or month, time played from the launcher's timer, the longest streak (across a month's end too) and busiest day, the best run of each game and mode, new PBs against before the period, first-time bosses per game, the months and years played before and after, a bad period or key (400), the text to copy, the nemesis only after two deaths, and on the page: the Day / Month / Year tabs, columns that open their recap, escaped names and the Your 2026 button's season (Dec 1 to Jan 15, run in node). |
| `test_vod_timestamps.py` | VOD timestamps (`vod.chapters`, `/api/vod`, the Day recap's VOD timestamps… dialog): streams split on a 2-hour break, one chapter per attempt titled with how it went, per big fight won (Badge *n* from the badge splits, a chosen lead before the win, first-time bosses marked) and per death; timed from the time you set, else stream mode coming on (`stream.on_times`), else the first attempt; an attempt going when you went live starts at 0:00 and earlier fights are left out; YouTube's rules (0:00 first, 3 or more, 10 s apart, ascending) and its 5000 characters (attempts that ended before a badge left out first); a bad stream, live time or lead is a 400; the page escapes chapter titles. |
| `test_setup_check.py` | The Setup check (`core.setup_report`, `/api/setup/check`): a line for each tool (Java apart from the randomizer), each game's ROM and the data, every problem with a fix, the verdict naming what's missing, Run Setup only when the copy has a Setup.bat (and `/api/setup/run` opens nothing without one or from another site), ROMs in the wrong folder found (`ROM\Hacks` left alone) and moved by `core.sort_roms` only when clean and never over a file, the copied report with the home folder as `%USERPROFILE%`, and the page's dialog and ways in. ROM identification is faked. |
| `test_add_rom.py` | Add a ROM (`core.add_rom`, `/api/roms/add`): a clean ROM picked from anywhere goes in its game's folder under a safe file name, written whole or not at all, never over a file and never twice; a zip is opened and every ROM in it checked; empty, damaged and other-archive files, another region, a patched or randomized ROM, a damaged dump, a patch, save, savestate or script are refused with a reason and the versions that work; the endpoint (400/403/415); the page's buttons, drop handling (the Mods tab keeps its own), closed dialogs hidden, and every inline script passing `node --check`. Made-up GBA files with real headers. |
| `test_backups.py` | Backups: every copy of the log that can be put back (latest, daily, nightly zip, a downloaded zip, the log before a restore), newest first with counts, unreadable ones left out; a restore keeps the log first and can be undone (two in one second keep separate files), only listed ids are put back (paths, `..` and unreadable copies are refused and nothing is kept), old kept logs are trimmed, the download zip, backups without OneDrive, and `/api/backups`, `/api/backup/restore` (400/404/403) and `/api/backup/download` on the real server. |
| `test_backup_import.py` | Restore from a backup zip: the preview changes nothing (attempts, games, settings by name, saves and savestates, what each part replaces); a fresh install restored and undone (the added files taken away) and the undo redone; over an install only the picked parts are written and the files they replace are kept in the safety zip; the log's event offsets move from the old PC's path to this PC's; a zip zipped again inside a folder works; files that aren't part of a backup are left out; refused with nothing changed and nothing kept: not a zip, damaged (CRC), too big, `..`/absolute/backslash/`CON`/`:` names, no backup inside, a damaged log; the token works once and only for its zip; not while BizHawk is open; a write that fails puts back what was written; old safety zips trimmed; the Setup check offers it on an empty log; `/api/backup/import/inspect`, `/api/backup/import`, `/cancel` (400/409/403) and the page. |
| `test_randomizer_errors.py` | The randomizer's failures in plain words (faked Java): less memory (2 GB, then 1 GB) when Java can't reserve 4.5 GB and only then, each known failure (memory, old Java, missing jar, full disk, a file in use, a Java crash, settings, ROM) says what to do on the first line with the output under "Details:", an unknown one still shows its output, a hung run is stopped (timeout), a Java that won't start, a seed file held open, and the page folding the details away. |
| `test_badge_splits.py` | Badge splits: each badge's in-game time is kept on a step of one (not on a jump, with no time, or twice), the one-off pass that gives older attempts theirs from the event files (merging, once per log, nothing for a new log), `/api/records` (fastest to each badge with the record it beat) and `/api/now`'s pace, and the page's Personal bests (New tag, was ..., Fastest to each badge) and Play-tab Pace line. The stats module's `test_badge_splits.py` covers the math. |
| `test_overlay_pace.py` | Pace on the stream overlay: `?pace=1` (off by default) adds the row ahead (green) or behind (red), or the time to beat before there's one to compare, only while a run is going; the card keeps to 560 x 440 (fitCard drops Where first, Pace last) and the bar drops it after Progress; the builder's Pace switch and address; the OBS scene keeps `pace=1`; `pace.txt` for an OBS Text source. |
| `test_ends_panel.py` | The Stats tab's What ends my runs: tracker events to `/api/stats`'s `insights` per game and mode (killers, situations, the trainer tip, the strip), the Attempt log finding the runs a tip names, and the page's renderEnds in node (escaped names, See runs, chips, empty states). The stats module's `test_death_insights.py` covers the counting and every tip. |
| `test_log_sort.py` | The Attempt log's Sort picker: it offers exactly the orders the page knows, a remembered choice that isn't one of them falls back to Newest first, sorting stays inside each game's group, Furthest first ranks like the best run (`ironstats.compute.progress_key`, checked against it), and `/api/log` rows carry every field the orders read. |
| `test_catalog_manifests.py` | Every offered ruleset matches `modules\rulesets\manifest.json` (Gen 3) or `modules\gen12\manifest.json` (Gen 1/2): the settings string, the 60% step and the patches. The `.rnqs` files the launcher writes are byte-identical to the module files. Every string passes ZX's CRC, and romtools readiness covers every ruleset. There are also no hard-coded strings and no silent fallback, and the Gen 1/2 script reads the speed and screenshot commands. |

## Known issues (expected failures)

A test marked `@known_issue("#n", "...")` is a REVIEW.md finding that hasn't been fixed yet. It
runs as an expected failure, and the summary lists each one with its REVIEW.md number. When the fix
lands, the test passes and the run reports it under **FIXED** and exits non-zero. Delete the marker
then, so the test guards against the bug coming back.

Open at the first run: #4 (Gen 1/2 commands), #11 (hard-coded strings and fallback), #17 (manual
entry validation, CSV formulas), #21 (non-object event lines).

## Adding a test

Put it in a `test_*.py` file here. Use `box = sandbox.get()` to reach the sandbox modules
(`box.core`, `box.catalog`, `box.attempts`, `box.server`, `box.romtools`), and call
`box.reset_log()` in `setUp` if it touches the attempt log.
