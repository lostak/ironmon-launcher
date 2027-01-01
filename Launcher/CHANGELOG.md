# Changelog

## 2027-01-01: speed keys that really arrive

- **The Controls panel says when a key combo belongs to something else.** Alt+Tab and Alt+F4 are Windows' own and Ctrl+1 to Ctrl+8 switch the launcher's tabs, so they can't be a speed key. Ctrl+Alt+Space (the Claude app) and the NVIDIA app's Alt+Z, Alt+R, Alt+F1, Alt+F9 and Alt+F10 can, with a warning.
- Tests: test_bindings (1 new), and the page's own check in the keys sweep.

## 2026-12-27: help tables keep words whole

- **The tables in Help no longer break words in two** ("Sapphir / e", "LeafGr / een"). 11 pages had it, worst in a narrow window. A column now makes room for its longest word.
- Tests: the layout sweep reads every table on every tab and all help pages at 1280 and 390 px.

## 2026-12-27: picking favorites says what to do

- **Pick them (favorites and nemesis) opens with what to do** instead of a line that read like a refusal ("... can't be a favorite"). When a pick breaks a rule, the message names the Pokemon and says what to change. (Found by the app testers, pc-setup #273.)

## 2026-12-27: jumps on the Stats tab

- **A row of jumps on the Stats tab.** The page grew to five screens (thirteen on a phone). Its 13 parts are now a row of chips under the filters: one press goes there, the row sticks to the top, and the part you're at is lit. A part that isn't on the page gets no chip.
- **Boss record's rows are evenly spaced.** The rows you can click (a boss that ended a run) sat closer to the next one than the others, so the two columns didn't line up.
- **Day recap and Your 2026 stay side by side** on the Play tab; the second fell onto a line of its own.
- Tests: the layout sweep presses every jump at 1280 and 390 px and compares the row gaps. The live session sweep waits for the tracker's event instead of a fixed 0.4 s (it failed on a busy PC), and `run_tests.py <name>` takes a file's whole name and fails when nothing matches (it said "OK: 0 tests").

## 2026-12-27: presets under "Your seed" leave the mods alone

- **Pressing a preset under Your seed** ("Nothing random") also went looking for a mod preset: an error behind the page, and a mod preset of the same name would have been switched on or off. Each page now hears only its own presets.
- Tests: test_two_presets (2, new), with the page's own code.

## 2026-12-26: a damaged file no longer costs you your setups

- **Favorites and nemesis, controls, custom setups, friends, variants, ROM hacks, stream sessions, Discord, your runs and the attempt counters come back by themselves** when their file is damaged (a power cut, a bad spot on the drive). The attempt log already did. The others were read as empty, and the next save wrote that over them. Now the damaged file is kept as `<name>.broken-<time>.json`, what it held at the last good nightly snapshot takes its place, and `launcher.log` says so.
- Saving waits up to half a second for a file that antivirus or a backup program holds open, and every one of these files is flushed to disk before it replaces the old one.
- Tests: test_log_safety (4 new): all 11 files, damaged four ways each, with and without a snapshot.

## 2026-12-26: the overlay's address taken by another program

- **Stream mode and Turn on the overlay say what is wrong** when another program (or a second launcher) holds port 47920. It said "Something went wrong" while stream mode was saved as on, and the Stats tab then offered the other program's address for OBS. Now stream mode still hides your paths and writes the text files, says why there is no overlay, and the Stats tab has **Try again**. On Windows two programs could hold the port at once without a word; the overlay now takes it alone or not at all.
- Tests: test_overlay_port_taken (3, new), with real sockets and the real server.

## 2026-12-18: stream sessions

- **A session for each stream.** The Day recap, the overlay's Stream recap card and VOD timestamps all guess a stream from the log (play with no gap over 2 hours). A streamer knows when they went live: **Start session** on the Play tab (a title if you like, and a break reminder every 30-120 minutes or off) and the launcher counts from that moment, an attempt still going at Start included. `app/livesession.py` keeps the session going and the last 200 ended ones in `data/livesession.json` (nightly backups and Settings backups keep it); `compute.live_session` works out the numbers in one place for the page, the recap, the overlay and session.txt.
  - **Play tab: a Session panel** above Today: the clock since Start (LIVE, or BRB on a break), this session's attempts, deaths, wins (or big fights won) and time played (breaks don't count), the best run, a new PB, what ended runs (big fights, trainers, wild Pokemon, in the Stats tab's colours) and who, and a strip of the session's attempts by badges. **Take a break** / **I'm back**, the reminder (change it any time), **Recap** and **End session** (press twice).
  - **The break reminder:** after that much play since the start or the last break, a bar over every tab says *Time for a break* with **Take a break** and **Snooze 10 min**. No reminder while you're on a break, and it counts again from when you're back.
  - **End session** opens the session's recap: the numbers, the best run, new PBs, first-time boss wins, what ended runs, the attempts strip and your sessions before it (◀ ▶ and a list), **Copy** (text for a chat) and **VOD chapters…**, timed from when you pressed Start, with the breaks as chapters. A session with no attempts isn't kept. `/api/livesession` (GET, POST start/update/break/back/snooze/end/discard), `/api/livesession/recap?id=`, `/api/vod?session=`.
  - **Stream overlay: a Session card** (`?show=live`): the clock, the counts, the best run, a death bar and who ended runs, a Be right back box on a break, and once ended the last session's totals. The overlay builder has **Show session** and the card's own address with **Copy**; **Make an OBS scene** adds it hidden at the top right; stream mode writes **session.txt** ("Session 1h 23m - 12 attempts, 9 deaths - Best: 3 badges").
- Help (Stats and overlay: *Stream sessions*, *Session card*, `show=live`, session.txt), What's new, the stats module's INTEGRATION.md. Tests: test_live_session (30, new: the store with a fixed clock; tracker events through the real server to the recap, history, the panel's API and VOD chapters, every chapter worked out by hand; session.txt, the OBS scene and backups; the panel, break bar, recap and overlay card rendered in node, and an answer older than a button press dropped; and `tests/live_sweep.js` with IRONMON_BROWSER=1 at 1280, 412 and 390 px: Start with Enter, cut and paste in the title, the clock ticking, F5, a break, an attempt played by the tracker, long content and the reminder bar, Snooze, End twice, Copy to the clipboard, Esc, the sessions list one row height, VOD chapters, and the card inside its Browser Source going, on a break and ended), stats module test_live_session (12, new).

## 2026-12-18: Gen 1 gym leaders count as gyms

- **Red, Blue and Yellow gym leaders are milestones again.** Gen 1 names a gym leader's trainer class after the leader ("Brock", "Lt.Surge"), and the Gen 1/2 link only knew Gen 2's "Leader": a beaten Brock went into the log as an ordinary trainer win (counted twice, no Gym milestone, not in Furthest run or Bosses), and Koga was filed under the Elite Four. They are gyms now, and Lt. Surge is "Lt.Surge", not "Lt.Surge Lt Surge". Tests: test_gen12_link (every boss of all six Gen 1/2 games lands in a milestone group; gen12 events through the link's thread into the attempt log), test_hacks_build (a UPS patch worked out byte by byte, building and launching a hack on a made-up ROM), test_helpers_accuracy (Pokédex gender ratios, evolution methods and links; the Game tab look's colour maths; run names on stats answers).

## 2026-12-18: splits, every gym against your PB

- **Splits, LiveSplit style.** The launcher kept each badge's in-game time (#23) but only ever compared one number: your fastest to the badge you just earned (Pace). A runner racing a seed wants what a speedrunner gets from LiveSplit: every gym as a segment, ahead or behind a comparison, gold for a best segment, the sum of best. `compute.segment_time` (in-game seconds from the badge before; a badge it jumped to or a time going backwards gives none), `split_pb_run` (the fastest of your runs to your most badges), `splits` (per badge: the best, median and PB run segment, fastest to it, sum of best and median so far, the share of finished runs that get past it, and a run's deltas against all four comparisons; the run's own times never count), `splits_card` and `splits_table`.
  - **Play tab, while a run is going:** a **Splits** table under Pace: each badge's segment, time and +/− (green ahead, red behind), gold for a segment faster than ever, the badge you're playing for highlighted with your time on it so far (red once past the comparison), the times to beat after it, and the sum of best. **Compare with** picks your PB run, best splits, sum of best or a median run (`ironmon.splitVs`); a click on Splits folds it away (`ironmon.splitsOpen`). From `/api/now`'s `splits`.
  - **Stats tab: Splits panel** (after Personal bests), one game and mode at a time with chips: tiles for the sum of best, your fastest to that badge, the time **to gain** and your PB run; a tip naming the segment your PB run loses the most time in (30 s or more); the PB run and the sum of best as two strips of segments on one scale; and a row per badge with Make it (e.g. 67% 2/3), best segment, median, PB run, fastest to and sum of best. A #number opens that attempt's run card. A small card per badge on a phone, every number kept. From `/api/stats`'s `splits`.
  - **Stream overlay: a Splits card** (`?show=splits`, `&vs=best|sob|median`, `/api/splits` with `game=`/`ruleset=` like `/api/pbcard`): every badge of the game as a row (Gold, Silver and Crystal: 8 around the one being played for), the run's segment, time and +/−, gold best segments, the badge being played for, the times to beat, the sum of best and a key. With no run going (5 minutes after one ends) it shows your PB run with the best segment of each badge and the time to gain. It fits the 560 × 440 Browser Source (the key goes first if not). The overlay builder has **Show splits**, **Splits compare with** and the card's own address with **Copy**; **Make an OBS scene** adds it hidden at the top left (`obs.splits_url`).
- **Personal bests rows one height again.** With one game's badge times listed under it and another's not, the row above the times lost its bottom border and was 1 px shorter than the rest (the layout sweep's catch once its made-up log had badge times).
- Help (Today: *Splits while you play*; Stats tab: *Splits*; Stream overlay: `show=splits`, *Splits card*), What's new, the stats module's INTEGRATION.md. Checked in Playwright at 1280, 412 and 390 px and the card at 560 × 440. Tests: test_splits_ui (16, new: tracker events to `/api/stats` and `/api/now` with every number worked out by hand; the page's panel and table and the overlay card rendered in node against each comparison; the builder's address; the OBS scene; and `tests/splits_sweep.js` with IRONMON_BROWSER=1: one row height, nothing past the window or the panel, the comparison kept through F5 and a reload, folding remembered, #3 opening its run card, the card inside its Browser Source), stats module test_splits (31, new); the layout sweep's log has badge times and checks the Splits rows' height.

## 2026-12-18: standard keys, right-click menus, one row height, and tests that run the same everywhere

- **Ctrl+R and F5 refresh the tab where you are.** They used to reload the whole page, back to the Play tab with your search and scroll gone. Now they fetch the open tab's data again and keep the tab, the filters, the search text, the scroll and the box you were in (Ctrl+Shift+R still reloads the page).
- **Ctrl+F** goes to the open tab's search box (Attempt log, Pokédex, Help); **Esc** closes the open dialog or the message bar; **Enter** in a one-line box saves the form (the attempt you're editing) or presses its button (a friend's code: Add; a seed code: Make the run).
- **Typing is never a shortcut.** While a box on the page has the keyboard, the window's own keys stand down: typing a ` (or a letter you bound to the Rules panel) in the log's search no longer opens the Rules over it. F5 and Ctrl+R leave a box you're typing in alone.
- **Right-click Cut, Copy, Paste and Select all** in the window's own boxes too: the Rules panel's search and rules, and the Console's line and output, greyed out when there's nothing to do, with Ctrl+Z / Ctrl+Y undo and redo even in one-line boxes. The pages keep the browser's own menu (nothing blocks it).
- **One row height per list.** Every attempt in the log is as tall as the others (table and cards): a long furthest run, cause, killer or note is cut with "…" after two lines, the whole text on hover. The same for Stats' Best runs, Streaks, Starters, Personal bests and the friends board, the Help tab's page list, VOD timestamps and Backups.
- **A "Beat …" goal no longer breaks the Today strip.** Once a run that day had beaten any gym leader, rival or boss, the Play tab's Today strip and the Day recap stopped loading while a "Beat Roxanne" style goal was set. They load again, and the goal ticks off when the run beats that trainer.
- **The tests run the same on every PC** (the release builder skipped the Dec 16 build): no test can reach the internet any more (and the test server no longer checks for updates in the background), refused requests are answered after their body is read (Windows reset the connection otherwise), and every file and program output is read as UTF-8 or the system code page on purpose, so a "·" reads back as "·" on a cp1252 console.

## 2026-12-15: a quality pass

Not a new feature: every tab (Play, Attempt log, Stats, Pokédex, Mods, Help), every dialog and the stream overlay's cards were driven in Playwright at 1280 and 390 px in three states (a busy made-up log of 186 attempts with tags, notes, a run going and a best run with a very long name; a brand-new install with nothing set up; and errors: no BizHawk, Tracker, randomizer or ROM, and the update server down), and every screenshot was looked at. What it found and fixed:

- **The Attempt log's Best run tile was a dotted line.** It drew "Champion Wallace's … · Lv 58" in the pixel face and shrank it to fit the tile, so any longer name (even "Tate & Liza · Lv 41" at 1280 px) became unreadable. Now the tile says **8 badges** (or **Won!**) in the pixel face and the place and level on a line of their own under it; a long name ends in "…" and the level always shows (the whole thing, with the attempt number, on hover).
- **The Personal bests card on stream cut the level first** (the known nit): "8 badges · Elite Four Champio…" with Lv 58 gone. Now the place's name gives way and the badges and the grey "· Lv 58" stay whole.
- **Stats, Best runs and Starters:** a long furthest run took the whole row and piled the left side into one word a line (Emerald / Kaizo / #137 / Mudkip / Lv / 58) or ran past the panel. The furthest run now takes at most about half the row and wraps there.
- **Stats, Where runs end:** each chart had two titles (the page's and one inside the picture). The picture's is gone there (`/api/chart/<name>.svg?title=0`; it keeps its name for screen readers, and the overlay server's charts are unchanged without it).
- **The keys under the game** were four fixed columns: "hold Tab fast forward" split over two lines at 1280 px and a phone got one word a line. Each group now stays whole and they wrap.
- **The Run over card** labelled New personal best, Notes and Tags three different ways; they now share the facts' small-caps label.
- **Dialog buttons** broke their labels over two lines ("Open in the log", "VOD timestamps…"); a label now stays on one line and the row wraps instead.
- **Share:** the code's **Copy** button was pushed past the dialog's right edge, and the two ways to share had no space between them. On a phone the long code scrolls in its box, which takes the keyboard focus so it can be scrolled (the axe sweep's catch).
- **Controls on a phone:** the controller column ran off the dialog ("LeftShoulde"); the boxes now give way to fit.
- **A brand-new player** got "New since you last played" over the Getting started card they need, before ever playing. Nothing pops up now until there's an attempt in the log; everything up to then counts as seen, so their first update shows only what's new after it.
- **VOD timestamps with nothing played:** the Day recap's button was on and opened a red "No attempts yet: play a stream first." It's off until there's something to make chapters for, and the dialog shows a calm empty line instead of an error.
- **Update server down:** the line under the log said "up to date · updates unavailable" at once. Now it says "couldn't check for updates: Couldn't reach GitHub (timed out)" (the whole reason on hover) with **try again**, and **check now** can't stay stuck on "checking…".
- **The Pokédex without a ROM** said to put one in its folder but had no button: it now has **Add a ROM…**, and the Pokédex opens on the game as soon as its ROM is added.
- **Add a ROM…** sat inside a line of text and pulled that line away from the ones around it (Getting started and the Play tab's ROM note); it's on its own line under the text now.
- Checked too, with nothing to fix: no console errors, no page scrolling sideways on any tab at 1280 or 390 px, first paint in 100 to 250 ms, every control reachable by keyboard with a visible focus ring, and the axe sweep (`IRONMON_AXE=1`) clean on every tab and dialog in every palette.
- Tests: test_quality_pass (22, new), one or more per fix, among them `tests/layout_sweep.js` in headless Chromium (with `IRONMON_AXE=1` or `IRONMON_BROWSER=1`: no sideways scrolling, the Best run tile readable with its level, Stats rows within two lines, nothing past a dialog's edge, button labels on one line; it fails on the old page); the stats module's test_runs_features checks `show_title`. test_overlay_pb, test_narrow_log_stats, test_stats_starters and test_whatsnew follow the changes.

## 2026-12-15: your personal bests on stream

- **A Personal bests card for OBS** (the overlay's `?show=pb`; Stats tab, Stream overlay: **Show PBs**, then **Copy** its own address). Your records were on the Stats tab and the Play tab, but on stream only as a one-off "New PB!" line on the run card; a streamer who wanted a "my PBs" scene had to type them into a text source by hand. Now one card shows, for the game and mode you're playing (it follows you when you switch), from `compute.pb_card` over `/api/pbcard`:
  - **Furthest run** and **longest run** (in-game time), **fastest win** once you have one, and your **fastest time to each badge** (B1 0:10:10 …), each with the attempt that set it (#132); **attempts**, **deaths** (wins once you've won), your **day streak** and attempts **since your best**.
  - **"New PB!"** When the run going now beats a record, a gold banner pops in with sparks (the celebration's look): the record ("Furthest run 5 badges · Leader Norman · Lv 38"), what it beat ("was 4 badges · Leader Flannery · Lv 34 (#39)") and the other records it set as chips, and the card flashes. It shows for **Celebrate a big win**'s seconds (12; Off never), each record once, and a new one while you watch pops it again; after that the records the run set stay gold with **NEW** until it's over and for 5 minutes after (`PB_RECENT`). A first attempt of a game and mode calls nothing a new PB, and with a new furthest run the banner doesn't also list most badges, highest level and most trainers (they're part of it). `cheer=show` keeps the banner up (made up and marked Preview with none) to place the card; the builder's **Show a new PB** does that in the preview.
  - **Only attempts tagged** (`&tag=race`, from #31's tags, any case, `#` or accents): your race PBs, your seed-of-the-week PBs; the run going now counts only with the tag, and its records are compared with the tagged attempts only. **PBs for** pins one game and mode (`&game=emerald&ruleset=kaizo`, a Custom setup by its `custom:<id>`); parallel runs count with their ruleset, like every other record. A tag no attempt has yet says so on the card.
  - **It keeps the overlay's rules:** the 560 × 440 Browser Source (bigger with Size), the launcher's palette, `bg=transparent`; with Gold, Silver or Crystal's 16 badges, a banner and every row, `fitCard` leaves out the first 8 badge times (the latest 8 stay), the splits' caption, Fastest win, the banner's chips, its "was" line and then Longest, in that order. A card only: `layout=bar` doesn't apply to it. `/api/pbcard` refuses a tag, game or ruleset over 60 characters or with control characters, and a ruleset without its game (400).
- **pb.txt** for an OBS Text source (stream mode): "PB: 5 badges, Leader Norman, Lv 38 (#132)", "PB: Won! (#77)", or "NEW PB! Furthest run: 6 badges, Leader Winona, Lv 41 (was 5 badges, Leader Norman, Lv 38)" from the moment the latest run breaks a record until the next attempt starts (`stream.pb_line`).
- **Make an OBS scene** adds the Personal bests card (with the tag and game picked, `obs.pb_query` keeps only good values) hidden at the top left, and pb.txt as a hidden Text source. `/api/tags` lists every tag in use with its count (`used`) for the builder's picker.
- `compute.pick_run` (the run the overlay is about) is shared by `current()` and the PB card, so both follow the same game.
- Help (Stream overlay: *Personal bests card*, `show=pb`, `pb.txt`), What's new, the stats module's INTEGRATION.md. Checked in Playwright: the card at 560 × 440 with 41 made-up Emerald Kaizo attempts (a run going with a new furthest run and faster badges 1–4, the banner and after it), Crystal's 16 badges with a banner (the first 8 step aside), a race-only card, a tag with no attempts, `cheer=show` and at 1.5× (840 × 660); the Stats tab's builder at 1280 and 390 px with Show PBs and a tag picked (no sideways scrolling, no console errors). Tests: test_overlay_pb (19, new), stats module test_pb_card (23, new); test_overlay_builder follows the new defaults, the preview address and the scene call.

## 2026-12-15: tags on your attempts

- **Tags** (`attempts.clean_tags`, `retag`, `has_tag`, `tag_counts`). The log knew the game, mode, starter and what ended a run, but not *why* you played it: a race, the community's seed of the week, a practice run, a new strategy. Notes are free text, so "every race I've run" meant reading every note. Now an attempt can carry up to 8 short labels of your own (24 characters each; spaces tidied, a leading `#` dropped, "Race" and "race" one tag, the first spelling kept), stored on the record like notes and cause, so a rebuild from the tracker's events never touches them.
  - **Edit attempt** has a *Tags* box (commas between) with one-click suggestions: the tags you use most, then *practice*, *on stream*, *race*, *seed of the week*, *new strat*. Too many or too long a tag is refused with a reason and nothing is saved (`POST /api/attempt/<id> {tags}`, a list or a comma string).
  - **Play tab, while a run is going:** a Tags row under the Note box, the run's tags with × and the ones to offer as `+ race` chips, plus **New tag** (Enter). **The Run over card** has the same row, for tagging a run as it ends. `GET /api/tags?id=` (its tags and up to 10 to offer), `POST /api/tag {id?, add | remove}` (no id: the run going now, like `/api/note`). `/api/now`'s run carries `tags` (`compute.brief`).
  - **Attempt log:** a **Tags** chip row over the log for the tags on the attempts of the picked game, mode or run, most used first with their counts (the busiest 10 and "+ N more"); each attempt's tags as small buttons in its Notes cell. A click on either shows just the attempts with that tag (`/api/log?tag=`, the whole tag in any case or accents), and the numbers, charts, Sort and Export CSV follow ("Export 7 shown", `ironmon-attempts-tag-race.csv`). The search box finds tags too. The CSV has a `tags` column at the end (`; ` between) and the run recap a "Tags:" line. `summary()` carries `tags` (the chips, not narrowed by the tag picked), `allTags` and `tagSuggestions`.
- **Two small fixes on the Play tab and the Run over card:** the "Last time (#n)" line could show twice when the Today strip redrew while the previous notes were on their way; on a phone the Run over card's note squeezed its buttons ("Repla") and now has a line of its own with the buttons wrapping under it.
- Help (Attempt log tab: *Tags*; Today and the Day recap) and What's new. Checked in Playwright at 1280 and 390 px with 29 made-up Emerald Kaizo and FireRed Standard attempts and one going: a tag added from the Play tab with Enter, the chips (race 7), a tag in the Notes cell, the Edit dialog's suggestions, adding and removing on the Run over card; no sideways scrolling, no console errors. The axe sweep (`IRONMON_AXE=1`) is clean. Tests: test_tags (18, new); test_starter_filter and test_ends_panel follow the search row's new `tag` key.

## 2026-12-15: Restart now; what's in an update

- **Restart now.** After **Update now** the note used to say "Restart the launcher to finish", and you had to close it and find it again yourself. Now it has **Restart now** (and **Later**); so do "An update is ready" at the top of the page and going back to the previous version. The window closes as on a normal close (BizHawk's windows given back), runs its exit backup, frees its port and starts the version on disk, which waits for the port and opens again (`app/restart.py`, standard library only; `POST /api/update/restart`). It's refused while a game is open or a launch or update is running. In separate-window mode the page stays and reloads itself when the new copy answers.
- **The trial stays intact.** The new copy is an ordinary start, so bootguard counts it as a start of the version on trial; only its own page loading passes the trial. `/api/ping` now confirms only for a page of the build being served (`?build=`), so the old page still open after a restart can't pass a new version whose page doesn't load.
- **What's new in … before you update.** The "Version … is out" note folds out the change list from the release's notes (`updater.release_notes`, `latest.notes`) and links the release page (only this repo's own).
- Help (*Updating the launcher*), What's new, release/README; tests: test_restart_now (18, new), among them a real hand-off of `ironmon_launcher.pyw` to a second process that is counted as the first start on trial.

## 2026-12-15: safe updates

- **Update now shows how far it is.** The download used to say only "Downloading 2026.x.y.z" until it was done. Now the banner has a bar with the percent and the megabytes (`updater.http_get(progress=)`, `download_progress`; the job carries `pct`, `GET /api/job`).
- **Installing is all or nothing.** On Windows a file the update replaces can be held open (an editor, a backup or antivirus scan). Before, the install stopped there and left half of the new version over half of the old one. Now each replace is retried for a moment, and if one still can't be replaced every file already replaced is put back and the note names the file. A kept copy that can't be written (a full drive) stops it before anything changes.
- **A new version that doesn't start goes back by itself** (`app/bootguard.py`, standard library only). After an update the new version is on trial until its page loads once (`/api/ping` confirms it). If its code won't even import, or it starts twice without its window loading, the launcher puts the previous version back, says so in a message box, starts the old version again, and doesn't offer that version again (`skip`; the next one is offered). A note at the top of the page says what happened (`autoRolledBack`, `POST /api/update/dismiss`). A crash in the old copy still running after **Update now** never undoes an update it hasn't tried. Going back by hand ends the trial too.
- Help: *Updating the launcher* in Troubleshooting (and the **?** on the update notes). What's new.
- Tests: test_safe_update (20, new), among them a real start of `ironmon_launcher.pyw` on an update whose code won't import, which goes back and starts the old version; test_updater checks the progress steps and that an applied update is on trial.

## 2026-12-15: easier to read, easier by keyboard

- **An accessibility pass over the launcher page**, checked with axe-core in headless Chromium on every tab (Play, Attempt log, Stats, Pokédex, Mods, Help) and every dialog (Edit attempt, Run recap, Run over, Day recap, VOD timestamps, Setup check, Backups, Controls, Share a seed, What's new) at 1280 and 390 px, in all nine palettes. It found 14 kinds of serious or critical problems; none are left.
  - **Readable in every palette.** White on the red buttons was 4.2:1 (WCAG AA asks 4.5:1): the buttons are a shade darker red now. Red text (your wall, a tough boss, errors) uses a lighter red on dark panels. `app/skins.page_css` now checks every text colour it hands the page (ink, grey notes, accent, status colours, the top bar) against the surfaces it sits on and nudges it just enough to pass, so a hand-picked custom colour stays readable too. The Dex look is unchanged.
  - **Pocket grey is a light page.** Its dark ink sat on the palette's dark background everywhere outside a panel (1.2:1), and its inputs were dark too: the page and the inputs are now light, the top bar stays dark.
  - **Locked achievements** are dashed and grey instead of faded (faded text was too faint), and a Custom setup's attempt count in the log's chips is no longer see-through.
  - **The keyboard focus stays put.** The page redraws parts of itself every 5 to 30 s (the log, Today, Getting started, Discord). With the focus on one of those controls it fell back to the top of the page, so tabbing through the log started over every 5 s. Now the focus goes back to the same control, with any half-typed text (`keepFocus`).
  - **Names:** the Edit attempt and Run recap dialogs are named by their titles, the recap text and the Help search have labels, empty table headers are named for screen readers, and the ruleset cards are named by their own text (their spoken name didn't match what's on screen, which breaks voice control).
  - Checked by keyboard too: every tab reachable and every control focusable with a visible focus ring, every dialog takes the focus, keeps Tab inside, closes on Esc and gives the focus back; at 200% zoom (640 px) and 320 px nothing scrolls sideways or is cut off.
- Tests: test_accessibility (15, new): every field and dialog named, dialogs modal, focus never hidden, every refresh timer through keepFocus (and keepFocus itself in node), every palette and 300 random custom colour sets at 4.5:1. The axe sweep (`tests/axe_sweep.js`) runs with `IRONMON_AXE=1` where playwright and axe-core are installed.

## 2026-12-15: your month and your year

- **Month and Year in the Day recap** (Play tab: Day recap, then **Month** or **Year** under the title). The Day recap only ever showed one day, and the Stats tab has every attempt but no "how did this month go?" or "what was my 2026?". Now the same window zooms out (`session.period_recap`, `GET /api/session/recap?period=month&key=YYYY-MM` or `period=year&key=YYYY`; a bad period or key is a 400; no key: this month or year, or the last one with attempts):
  - **The counts** (attempts, deaths, wins, time played from the launcher's timer, days played) and **a column for each day** of the month (or each month of the year) with the attempts started; gold where you got your most badges, green for a win, a hover with deaths, best badges and time played. **A column opens its recap**: a day from the Month view, a month from the Year view.
  - **Highlights:** your **longest streak** of days in a row (across a month's end too), your **busiest day** (click it to open that day), the big fights won and badges earned, and your **nemesis**, the trainer who ended the most runs (once they've ended two).
  - **Best run** of the period and **the best of each game and mode** when you played more than one; **New PB** against your best before the month or year (the period a mode was first played sets none, like the Day recap); **First time beating**, grouped by game when there's more than one (the same leader in Emerald and FireRed is a first in each), 12 shown per game and "+ N more"; what ended runs and the starters.
  - **◀ ▶** go to the months or years you played before and after; switching Day / Month / Year stays near what you were looking at (the month of the day shown, the last day or month you played in it). VOD timestamps stays a Day thing.
  - **Copy** gives it as text ("Ironmon 2026 in review", "Ironmon · December 2026"), ready for a year-in-review post.
- **Your 2026** on the Today strip from December 1 to January 15 (in January it's the year just over) opens the Year view.
- Help (*Month and Year* under Today and the Day recap) and What's new. Checked in Playwright at 1280 and 390 px with 147 made-up Emerald Kaizo and FireRed Standard attempts from March to December: the Year view, a column to November, ◀, Day and Month again, Copy; no sideways scrolling, no console errors. Tests: test_period_recap (18, new).

## 2026-12-15: Add a ROM

- **Add a ROM…** (Play tab, next to a game that needs one; the Getting started card's ROM step; the Setup check's ROM list) and **drag a file onto the window**. Until now a first-time player had to find `ROM\<Game>` and drop the file there by hand, and a file dropped on the window opened it in place of the launcher. Now the ROM is picked from wherever it is (Downloads, a zip) and sent to `core.add_rom` (`POST /api/roms/add {file: data URL, name}`):
  - It's checked by hash (`romtools.roms.identify_bytes`). A **clean** ROM is copied into its game's folder under its own file name (the game's extension, no folders, no characters Windows refuses), written to `.part` first then renamed, never over a file (`name (2).gba`), and the game is picked on the Play tab. The picked file isn't moved or changed.
  - **A zip** is opened in memory: each ROM in it is checked (up to 12), so a zip of two games adds both. A zip with no ROM, a damaged or encrypted zip, and a `.7z` or `.rar` (extract it first) each say so.
  - **The same ROM already there** isn't added twice ("ROM\Emerald already has this exact ROM").
  - **Anything else is refused with a reason and what works:** another region, already patched or randomized or a hack (hacks go in `ROM\Hacks`), damaged (trimmed, overdumped, bad checksum), not a Pokémon ROM, each with the versions that work from `known_roms.json`; a patch, save, savestate or Lua script says it isn't a ROM and where it goes.
  - The Mods tab's own drop zone keeps its files; a drop on the Mods tab isn't taken as a ROM.
- **A closed dialog never shows.** The Run over card's `card` class (`display:flex`) beat the browser's hidden style for a closed `<dialog>`, so every Play tab had an empty "Run over" card with Copy / Replay / Close under the controls bar, the first thing a new player scrolls to.
- Help (Getting started: Add your ROMs; Troubleshooting: Setup check) and What's new. Checked in Playwright at 1280 and 390 px (the Play tab line, the Getting started card, the Setup check, the drop overlay; a clean, a Japanese and a randomized made-up Emerald file; no sideways scrolling, no console errors). Tests: test_add_rom (17, new), including one that runs `node --check` on the page's scripts.

## 2026-12-15: VOD timestamps for YouTube

- **VOD timestamps** (Play tab: Day recap, **VOD timestamps…**). A streamer who uploads the VOD had to scrub hours of video to write chapters. The log already knows when every attempt started and ended and when each big fight was won, so the launcher writes them (`app/vod.py`, `GET /api/vod?stream=&live=&lead=`):
  - **One chapter per attempt**, titled with how it went ("#41 Mudkip · 2 badges · died to Leader Wattson", "#44 Torchic · WON!", "#42 Treecko · reset", "#45 Mudkip · still going"), **one per big fight won** ("#41 Badge 2: Leader Brawly", the badge number from the badge splits; "#44 beats Rival May"; "(first time ever!)" for a boss no attempt of that game and mode had beaten, from `compute.firsts_between`) and **one per death** ("#41 dies to Leader Wattson", "dies to a wild Geodude (Lv 9)") when it's at least 2 minutes after the attempt's last chapter. With more than one game and mode in a stream, each line names its game.
  - **A stream** is a stretch with no break over 2 hours (the Stream recap's rule), newest first; ◀ ▶ go between them.
  - **Timed from when you went live:** the latest time stream mode came on within 3 hours before the first attempt (`stream.on_times`: turning it on, or the launcher starting with it on, the last 50 kept in `stream.json`), else the first attempt's start. **Went live at** sets it by hand (a time of day, put on the stream's date within 12 hours of it; remembered per stream in `ironmon.vodLive`). An attempt still going when you went live starts at 0:00; fights won before then are left out.
  - **Fight chapters start** 1 minute before the win by default (the log only has the win): at the win, 30 s, 1, 2 or 3 minutes before (`ironmon.vodLead`).
  - **YouTube's rules kept:** the first at 0:00 ("Stream start" when nothing happens in the first 10 s), at least 3 (the dialog says so when there are fewer), ascending, each at least 10 s: an attempt that lasted seconds gives its place to the next, anything else that close shares a line. M:SS, or H:MM:SS for a VOD of an hour or more. A long stream stays under 4500 characters (YouTube's description holds 5000) by leaving out the attempts that ended before a badge, then the death lines, and says what it left out. A line break typed in a name can't make a fake chapter.
  - **Copy** puts the list on the clipboard.
- Help (*VOD timestamps* under Today and the Day recap) and What's new. Checked in Playwright at 1280 and 390 px with 22 made-up Emerald Kaizo attempts in one stream and 4 in an older one: the list, Went live at, Fight chapters start, ◀ to the older stream; no sideways scrolling, no console errors. Tests: test_vod_timestamps (20, new).

## 2026-12-15: what ends my runs; pace on stream

- **What ends my runs** (Stats tab, after Boss record; it replaces "Who ends runs", which only listed trainers). One game and mode at a time, chips to pick another (your most played first), from `compute.death_insights` (in every `summarize()` as `insights`, per game and mode in `byProfile`):
  - **Trainers** and **Pokémon** that ended runs (the top 6, with a Gym / Rival / Elite 4 tag or *wild*), and **Situations**: big fights, other trainers, wild Pokémon, before badge 1, and out-levelled (the killer 5+ levels above your lead, among deaths with both levels). **All** counts every death; **Last 10** the deaths among your latest 10 attempts that are over, red when it's more than in the 10 before and green when fewer. A name opens the Attempt log on those deaths (Died + Ended by), like Boss record.
  - **Your last 20 attempts** as a strip, oldest first, coloured by what ended each (a big fight, a trainer, a wild Pokémon, a win, a reset) with the badges it earned; a block opens its run card. Under it, the last 10 against the 10 before for each situation.
  - **Tips taken only from the log**, at most 4, each needing a thing to have happened 3 times: a trainer ending several recent runs ("4 of your last 10 runs ended at Leader Brawly. Your record against them: 4–4. At those deaths your lead averaged Lv 15 and theirs Lv 19: consider arriving a few levels higher." The nudge only when your lead averaged 3+ levels lower at those deaths; otherwise the Pokémon that landed the final hit), a Pokémon ending several (wild or from which trainers, and where), runs ending before the first badge (against the 10 before, and where), something that stopped ending runs (green), being out-levelled at most deaths, a place, and deaths with no cause picked or a cause that stands out. The same deaths are never told twice (a trainer's tip covers their Pokémon and place). No game strategy: only counts, levels, places and your record. **See runs** opens the Attempt log on them (a place through the search box, in quotes).
  - Deaths by badges and Deaths by level now share a panel next to Starters.
- **Pace on the stream overlay** (`?pace=1`, the **Pace** switch in the Stream overlay panel, under Up next). The Play tab's Pace line from #23 as an overlay row: "Badge 2 **0:30:20** best 0:38:50" with **▲ 8:30** in green or **▼** in red, or "Badge 1 to beat **0:19:07** #20" before there's a time to compare; only while a run is going. **Off by default**: Ironmon is about surviving, a clock isn't every streamer's story, and it leaves every card people already have in OBS exactly as it is. It doesn't grow the 560 × 440 Browser Source: with every line showing the card's `fitCard` leaves out Where first (as before), and Pace itself last; it stays during a celebration (that's when the badge time is new). On the bar it's the second thing dropped, after Progress. The OBS scene keeps `pace=1` (`obs.card_query`).
- **pace.txt** for an OBS Text source (stream mode): "Pace: 8:30 ahead at badge 2 (0:30:20, best 0:38:50) - badge 3 to beat: 1:03:23", "Pace: badge 1 to beat: 0:19:07", empty with no run going or nothing to compare (`stream.pace_line`, plain ASCII). **Make an OBS scene** adds it as a hidden Text source.
- Help (Stats tab: What ends my runs; Stream overlay: `pace=1`, `pace.txt`), What's new, the stats module's INTEGRATION.md. Checked in Playwright at 1280 and 390 px with 30 made-up Emerald Kaizo attempts and 6 FireRed Standard ones (tips, columns, strip, chips; no sideways scrolling, no console errors) and the overlay at 560 × 440 with every line showing, ahead, behind, the time to beat, a celebration and at 1.5×: the card stays inside its Browser Source. Tests: test_overlay_pace (15, new), test_ends_panel (9, new), stats module test_death_insights (21, new); the overlay tests that pin the fit steps and the builder's defaults follow Pace.

## 2026-12-14: fastest to each badge; records you just broke; pace while you play

- **Personal bests: Fastest to each badge** (Stats tab). Personal bests had the furthest run, the most badges, level, trainers, the longest run and the fastest win, but nothing on how quickly you get anywhere, which is what a run that dies at badge 3 a lot is really racing. Under each game and mode it now lists your quickest in-game time to badge 1, 2, 3 and on, each with the attempt that set it (`B3 0:32:20 #24`), like speedrun splits. Records `split1` ... `split16` ("Fastest to badge 3") in `compute.records`, read with `compute.split_time`.
  - **Where the times come from.** The log only kept a run's highest badge count. `attempts.note_split` now stamps each badge with its in-game time and the moment (`splits: {"3": {"pt": 1940, "t": ...}}`) when the tracker's badge count goes up by exactly one; a jump (an attempt first seen mid-run with 3 badges) or an event without in-game time stamps nothing, so no badge gets a later time than it was earned, and a badge keeps its first time.
  - **Runs you already played count.** `attempts.backfill_splits` works the times out from the tracker's event files (never trimmed) once per log (`splitsFilled`), the next time the log is read; a badge that already has a time keeps it, and a new log built from the events needs no pass.
- **Records you just broke stand out.** A record set in the last 7 days is gold with a **New** tag and the record it beat under it ("was Lv 32 #1"); hovering any record says which attempt set it, when, and what it beat. `records()` carries `set` (when) and `previous` ({text, n}) for every category. The phone layout keeps one card per game, with the badge times under it.
- **Pace on the Play tab.** Under Up next, while a run is going: **▲ 3:22 ahead** (green) or **▼ behind** (red) against your fastest time to the badge you just earned in this game and mode, "Badge 3 at 0:32:20 · best 0:35:42 #22", and "Badge 4 to beat: 0:53:57 #22". In-game time, so a pause or a break doesn't count against you. Parallel runs of a game and mode share their times; other modes don't. `compute.pace`, in `current()` as `pace` (`/api/now`).
- **A faster badge is a New PB.** Beating your time to a badge shows on the run card, the Day recap, the Stream recap and the overlay's New PB line like any record, against an earlier time to the same badge only (the first run to reach it is "Most badges"), and only the furthest badge, so one quick run doesn't fill the line with eight.
- `/api/records` reads new tracker events first, so a badge earned a moment ago is in the Play tab's Personal bests.
- Help (Stats tab: Personal bests; Today: Pace), What's new, the stats module's INTEGRATION.md. Checked in Playwright at 1280 and 390 px with 24 made-up Emerald Kaizo attempts and 5 FireRed Standard ones: Personal bests with this week's records in gold and what they beat, the badge times as chips, the Play tab's Pace line 3:22 ahead; no sideways scrolling, no console errors. Tests: test_badge_splits (9, new), stats module test_badge_splits (15, new).

## 2026-12-14: restore from a backup zip; randomizer errors that say what to do

- **Restore from a backup zip** (Attempt log tab: **Backups…**, then **Restore from a backup zip…**; the Setup check offers **Restore a backup…** while the log is empty). Download a backup made a zip, but bringing it into a new PC or a fresh copy meant unzipping it into the right folders by hand. Now:
  - **Check first, change nothing.** The zip goes to `POST /api/backup/import/inspect` (a data URL, like seed files), is kept as `Launcher\data\import\pending.zip` and previewed (`backup.inspect_upload`, `backup.preview`): the attempts in its log, the last one played and each game and mode with its count, the settings by name (your runs, controls, Custom setups...), the saves and savestates by system, when it was made (its README line, else its newest file) and, per part, whether it replaces files of yours. A token (part of the zip's SHA-256) ties the restore to the zip that was checked; closing the dialog forgets it (`/api/backup/import/cancel`).
  - **Refused, nothing changed:** not a zip or a damaged one (every file's CRC is checked), password-protected, more files or bytes than a backup ever holds, a file name that could land outside its folder (`..`, absolute, a drive, a backslash, a name Windows can't hold, `CON`), no log, setting or save in it, or a log that can't be read. Files that aren't part of a backup (`Launcher\app\...`, `data\launcher.log`, anything that isn't a `.SaveRAM` or `.State`) are left out and counted. A zip that was unzipped and zipped again (everything in one folder) works.
  - **Pick the parts** (attempt log with its events, settings, in-game saves and savestates) and press **Restore** (`POST /api/backup/import`, `backup.import_pending`). Refused while BizHawk is open (it keeps writing its save and the tracker's events).
  - **Never written over without a copy.** Every file the restore writes over is first kept in `Launcher\data\before-import-<time>.zip` (same names inside, so it's a backup zip too) with a note of the files it adds; Backups lists it as **Before you restored *name*** with its file count, and **Undo it** puts every file back and takes the added ones away (`backup.undo_import`, through `backup.restore`). An undo is kept the same way, so it can be redone. A write that fails half way puts back what was written. The last 10 are kept.
  - **The log fits this PC.** Its event offsets pointed at the old PC's paths (`C:\Users\<old>\...`); they now point at this PC's event files, so the events that came with it aren't read twice (and without events in the zip, this PC's events stay with the log they belong to). The Log tab says it was restored, from what and how to undo it, for a week.
- **Randomizer errors that say what to do** (`core.run_randomizer`). A failed seed showed "The randomizer failed." and Java's last six lines. Now the first line says what went wrong and what to do (`core.explain_randomizer`): Java couldn't reserve its memory (a 32-bit Java or a PC short of RAM), out of memory, Java too old, the randomizer's jar missing or damaged, a full disk, a file held by OneDrive or an antivirus, a Java crash, settings or a ROM the randomizer refused. The output sits under **Details** on the Play tab's banner, folded away, with **Copy**. The ? link opens the Troubleshooting section, which lists them all.
  - **Less memory when 4.5 GB can't be had:** the randomizer asked Java for `-Xmx4608M` every time, so on such a PC no seed could ever be made. It now tries 2 GB and then 1 GB (plenty for a seed) and notes it in `launcher.log`.
  - **A hung randomizer is stopped** after 10 minutes (`RANDOMIZER_TIMEOUT`) with a message, instead of the launch waiting forever. A Java that can't start, or a seed file another program holds open, gets a message too instead of "Unexpected error".
- Help (Troubleshooting: *Moving to a new PC, or restoring a backup zip* and a rewritten *The randomizer failed*; Stats and the overlay: Backups) and What's new. Checked in Playwright at 1280 and 390 px with a made-up 42-attempt Emerald Kaizo and FireRed backup on an empty copy: the Setup check's Restore a backup… opens Backups on the button, a file that isn't a zip says so, the preview (nothing replaced, then everything replaced), Restore with Settings unticked, Undo it, and a randomizer error banner with its Details open; no sideways scrolling, no console errors. Tests: test_backup_import (16, new), test_randomizer_errors (11, new); test_backups follows the dialog's two kinds of Put back.

## 2026-12-14: a Setup check you can open any time; put your attempt log back, or take a backup with you

- **Setup check** (Play tab: **Check setup…** under the game picker, **Check everything** on the Getting started card, and "Not sure what's missing? Run the Setup check" under a game that can't start). The Getting started card only showed until the first attempt and lumped Java in with the randomizer; this looks at everything, any time (a game that stopped starting after an update, a new ROM that isn't found), and says what's wrong and what to do:
  - **Tools:** BizHawk, the Ironmon Tracker, Randomizer ZX and Java on lines of their own, with where each was found. A missing one says what it's needed for ("Every ruleset but Original needs it"). **Run Setup** opens the slim build's `Setup.bat` in its own window (only when the copy has one; it asks before each download, and the click is asked again first). With no Java and no Setup.bat, **Get Java** opens the Temurin 21 JRE page.
  - **Your ROMs:** each game with a clean ROM (its file and version), a ROM that isn't clean (and why: patched, wrong region, trimmed), problems first, and one line for the games with no ROM yet. **A ROM in the wrong folder is found** (an Emerald in `ROM\FireRed`, a FireRed straight in `ROM\`): the launcher only ever looked in a game's own folder, so these were invisible. **Move it** moves clean ones into their game's folder (`core.sort_roms`): only clean ROMs, only inside `ROM\`, never over a file of the same name, never deleting; `ROM\Hacks` is left alone.
  - **Your data:** the attempts in your log and where the backups go (a warning when they're on this PC only).
  - A one-line verdict on top ("Ready to play Emerald and FireRed.", "Only Original runs can start (Emerald): the randomizer and Java are missing.", "BizHawk and the Ironmon Tracker are missing, so no game can start yet."), **Check again**, and **Copy report** (the check as text, the home folder as `%USERPROFILE%`). In stream mode the paths are hidden like everywhere else. `core.setup_report` (`GET /api/setup/check`), `POST /api/setup/sort-roms`, `POST /api/setup/run` (404 without a Setup.bat).
- **Backups** (Attempt log tab: **Backups…** next to "back up now"; the Setup check's Backups line). Putting an earlier copy of the log back meant closing the app and copying files by hand (the Help page said so). Now:
  - **Every copy that can be put back**, newest first: the latest copy, the daily snapshots, the nightly zips, a downloaded backup zip dropped in the backup folder, and the log as it was before an earlier restore. Each shows its date and attempt count against now ("21 attempts, −3 vs now"); archived attempts aren't counted, like the log. A copy that can't be read isn't listed. `backup.restore_points` (counts remembered by path, size and time).
  - **Put back** (asks again first) keeps the log as it is now as `Launcher\data\attempts.before-restore-<time>.json`, itself listed so a restore can be undone (last 10 kept), then puts the copy in place. Attempts played after the copy come back from the tracker's events at once; the Log tab says what happened for a week ("put back from the backup of Dec 13 22:16, as you asked..."). The page only sends a point's id, never a path: anything else is a 404 and nothing changes. `backup.restore`, `POST /api/backup/restore`.
  - **Download a backup (.zip)**: the nightly snapshot's files (the log, its events, the launcher's settings, every in-game save and savestate) made now, with a README.txt saying where each goes on a new PC. `GET /api/backup/download`.
  - **No OneDrive: backups still happen.** `backup.run` stopped at once without a OneDrive folder, though the backup folder already fell back to `Launcher\data\backup`; so a PC without OneDrive got no live copy and no daily snapshots (only the nightly zip). It now copies there, and the line under the log says "Backed up on this PC only" instead of "Backed up to OneDrive". `backup.status` has `onedrive`.
- The line under the log only redraws when it changes, so keyboard focus stays on its links while the log refreshes. The Getting started card's buttons wrap as a pair on a phone.
- Help (Troubleshooting: *Something's missing or a game won't start* and a rewritten *Getting the attempt log back*; Getting started; Stats and the overlay: Backups) and What's new. Checked in Playwright at 1280 and 390 px with made-up attempts and ROM files (BizHawk and the Tracker there, no randomizer or Java, a clean Emerald, a patched Ruby, a FireRed straight in `ROM\`): Move it moved the FireRed and the verdict became "Emerald and FireRed"; Put back from a daily snapshot and then from "Your log before a restore" (undo); no sideways scrolling, no console errors, keyboard open and Escape on Backups returns focus to the link. Tests: test_setup_check (12, new), test_backups (12, new).

## 2026-12-14: a Stream recap card; cheer.txt; the card always fits its Browser Source

- **Stream overlay: Stream recap** (`?show=stream`). A card for an ending scene (or a "last time" card at the start of the next stream): **This stream** with the attempts, deaths (wins once you have one), big fights won and the time played, the **best run** (#, badges, furthest fight, level, starter; a Live or Champion tag when it's the run going now or a win), **New PB!** (the first record of each game and mode in full with what it was, the rest by name), **First time beating** (bosses no attempt of that game and mode had beaten), **Ended by** (the two trainers that ended the most runs) and the stream's attempts as a Progress strip (new bests gold against every attempt before, not only the stream's; the run going now outlined at the end, gold-edged once it's the furthest ever, and counted in "12 runs over + 1 going · 2 new bests"). A stream is every attempt since the last break of more than 2 hours (between one attempt's last moment and the next one's start), every game and mode, so a stream past midnight is one stream; after a 2-hour break it says **Last stream** with the date and times. The bar layout puts the title, the four numbers, the best run and the strip on one line. `/api/session` (`compute.stream_session`, `Stats.session` with the pushed live values), null with no attempts.
- **Overlay builder:** **Show the recap** puts the recap in the live preview (one preview at a time with Show a win), and its own address sits under the overlay's with a **Copy** button and its Browser Source size (560 × 440, grown by Size; it follows Transparent background and Size, never Layout or the run's options). **Make an OBS scene** adds it as **Ironmon stream recap**, hidden in the middle of the screen (`obs.recap_url`).
- **cheer.txt.** Stream mode writes the celebration of a big win to `data/stream/cheer.txt` for about 20 seconds after it (`stream.cheer`, `CHEER_SECONDS`: a little over the card's 12, as the files are rewritten every few seconds): "Badge 3: Leader Wattson defeated! First time ever, furthest ever", "Elite Four Sidney defeated! Record 4-2", empty the rest of the time. Plain ASCII. Make an OBS scene adds it as a hidden Text source with the other counters.
- **The card fits its 560 × 440 Browser Source with every line.** With HP, Up next, Where, a New PB line, an achievement line and Progress it needed 442 px plus its 6 px stepped border (448), because a run that breaks four records at once wrapped the New PB line to three lines. The New PB line now stops at two lines and an achievement line at one (432 px in Chromium with the same made-up run, 8 to spare), and `fitCard` leaves out Where, then the second PB line, then Progress's caption if a long line still runs past the bottom (a Custom run's setup under the title takes Where). The bar is unchanged. Scenes made before keep working: the size is the same.
- Help (Stream recap, Text sources, the new option), What's new, INTEGRATION.md. Checked in Playwright with made-up Emerald Kaizo attempts: the card with every line at 560 × 440 and 840 × 660 (`scale=1.5`) and a Custom run, the recap live and from yesterday at 560 × 440 and 840 × 660 and as a bar at 1920 and 1280, no console errors; the Stats tab's builder at 1280 and 390 px with no sideways scrolling, focus kept on Show the recap, Copy giving the recap's address. Tests: test_stream_recap (16, new), stats module test_runs_features StreamSession (7, new); test_overlay_builder and test_overlay_progress follow the new option and progHtml's caption.

## 2026-12-14: the stream overlay celebrates a big win

- **Stream overlay: a celebration when the run beats a big fight.** A gym leader, an Elite Four member, the champion or a rival: for 12 seconds after the tracker sees the win, the card shows the badge ("Badge 3"; or Elite Four, Champion, Rival, Boss) in big gold letters with twinkling stars and pixel sparks, "**Leader Wattson** defeated", and chips for what makes it special: **First time ever** (no attempt of this game and mode, parallel runs included, had beaten them before, by the time of the win; a rival beaten twice in one run is a first once), **Furthest ever** (this run has now beaten more big fights than any earlier attempt; never on the first attempt) and **Record 6–1** against them now, coloured like Up next's record. It pops in and the card flashes once per win (not on every 2-second redraw), and nothing shows once the run is over: the recap card takes it from there.
- **The card keeps its OBS size.** While it shows, Up next (the next fight is seconds away), Where and Progress step aside, so the 560 × 440 Browser Source still fits with a New PB and an achievement line (403 px with every chip, made-up attempts). **The bar** puts it on one line after the attempt number and, when it would run past the Browser Source, drops Progress, Up next, the Best line and then the chips, in that order: a 1280-wide bar keeps the badge and who fell, 1920 keeps all of it.
- `?cheer=0` turns it off, `?cheer=20` shows it for 20 seconds (120 at most), `?cheer=show` keeps the run's latest big win up, or with none yet a made-up one from Up next marked **Preview**, to place the card in OBS. `/api/current` carries `milestone` (`compute.milestone`: id, name, group, label, badge, t, count, first, furthest, won, lost), null with no run going or no big fight beaten yet.
- **Overlay builder:** a **Celebrate a big win** picker (Off, 8, 12, 20 or 30 seconds; only a change from 12 goes in the address) and a **Show a win** button that puts `cheer=show` in the live preview only, never in Copy address. Make an OBS scene keeps the pick (`obs.card_query`).
- Help (Stream overlay: what it shows, the picker, Show a win, `cheer=` in the options table) and What's new. Checked in Playwright with made-up Emerald Kaizo attempts: the card at 560 × 440 (a first and furthest win, a win seen before, the Preview, `cheer=0`, `scale=1.5`) and the bar at 1920 and 1280, no console errors; the Stats tab's builder at 1280 and 390 px with no sideways scrolling, focus kept on the picker and the button, and Copy address giving the address without `cheer=show`. Tests: test_overlay_cheer (16, new), stats module test_runs_features (7 new); test_overlay_builder and test_overlay_progress follow the new option and the bar's steps.

## 2026-12-14: set up the stream overlay with switches and a live preview

- **Stats tab: overlay builder.** Once the overlay is on (or stream mode), the Stream overlay panel has switches for everything the overlay page reads from its address: Layout (Card or Bar), Transparent background, Up next, Progress and what it counts (Auto, Badges, Level), Size (`scale` 0.75 to 2) and the recap card when a run ends (off, 10, 25, 40 seconds or a minute). Only options that differ from the overlay's defaults go in the address, in a fixed order, so the plain one is still `?bg=transparent`. The picks are remembered (`ironmon.overlayOpts`).
- **Live preview.** The real overlay in a frame at the Browser Source size it needs (560 × 440 for the card, 360 tall without Progress, 1920 × 80 for the bar, all grown by Size), shrunk to fit the panel, over a checkerboard while the background is transparent. Changing a switch only points the frame at the new address; reloading the Stats tab (a filter click) keeps it as it is.
- **Copy address** (one click) and the size to give the source in OBS under it. Stream mode shows the same builder in place of the separate Card and Bar addresses.
- **Make an OBS scene** uses your picks for its card (`obs.card_query` keeps only the known options, never `layout`) and sizes the source for them (`obs.card_size`).
- The Stream overlay panel has the Stats tab's full width now (Discord moved next to Every game and mode). Help explains the switches; What's new.
- `modules/stats/docs/overlay-card.png` and `overlay-bar.png` show the overlay as it is now (HP, Up next, Progress), drawn from made-up Emerald Kaizo attempts.
- Checked in Playwright with made-up attempts at 1280 and 390 px: no sideways scrolling, no console errors, Copy puts the address on the clipboard, keyboard focus stays on the switch you toggled. Tests: test_overlay_builder (new).

## 2026-12-14: Progress on the stream overlay; a really transparent background

- **Stream overlay: Progress.** Under the best line the card draws the latest 30 attempts of the run's game and mode that are over, oldest on the left, as columns of how far each got, like the Stats tab's Progress chart (#16) cut down for stream size: a new best is gold with a dot over it, a win green, a reset grey, a death red, and the run going now is an outlined column at the right end (orange, gold-edged while it's your best) that grows as you play. A blue line is the average of the last 5. Above it: "Last 30 · 8 new bests · newest 3 runs ago" ("newest: last run" when the latest set one). It's 50 px tall, a column is never wider than 18 px (a few attempts sit at the right, next to the run going now), and the caption is 12.5 px, so it reads in a 560-wide Browser Source. Badges or level like the Stats tab with no pick: badges once a quarter of the runs drawn earned one. `?progress=0` leaves it out; `?progress=badges` or `=level` picks the measure.
- **The bar** shows the latest 20 as a 120 × 28 strip with no caption or line, and drops it first (then Up next) when the strip would run past the edge of the Browser Source: a 1920-wide bar keeps both, 1280 keeps Up next.
- `/api/current` carries `progress` (`compute.overlay_progress`: only the fields a column needs, plus `by`), null until an attempt is over. The OBS scene's card is now 560 × 440 so every line still fits with the strip (about 420 with HP, Up next, a New PB and an achievement line).
- **`?bg=transparent` is see-through.** It cleared only the body's background, and the page's own (html) background still painted the whole Browser Source dark around the card; now both are clear (checked with a screenshot's alpha), and the OBS scene's custom CSS clears both too.
- Help, the overlay panel's note on the Stats tab, What's new, INTEGRATION.md. Checked with made-up Emerald Kaizo attempts (74 with a win, 5 early ones by level) at 560 × 440 and as a bar at 1920 and 1280: no console errors. Tests: test_overlay_progress (new), stats module test_runs_features (6 new).

## 2026-12-12: a Progress chart on the Stats tab

- **Stats: Progress.** Every attempt that's over (a death, a reset or a win), oldest on the left, as a column of how far it got, so a long grind reads at a glance. A **new best** (further than every attempt before it, ranked like the best run: `compute.progress_key`) is a gold column with a dot over it, a win is green, a reset grey, a death red. A blue line is the moving average of the last 5 attempts, which shows the trend between new bests. Above the chart: "the latest 60 of 74 attempts, oldest on the left · 10 new bests"; under it, "Your last new best was attempt #68, 6 attempts ago" (or "Your latest attempt set it").
- **Badges or Level.** Two chips switch what the columns measure, and the pick is remembered (`ironmon.progBy`). With no pick it shows badges once a quarter of the attempts drawn earned one, and level before that: most early Kaizo runs end with no badge, where badges would draw a row of stubs. Badges run from 0 to one past the most earned (a win gets a row of its own at the top); level to the next 10 up.
- **Hover a column** for its attempt, result, starter, badges, furthest fight, level and whether it was a new best; **click it** for its run card (the same card the Play tab shows when a run ends). With only a few attempts the columns stop at 30 px wide instead of stretching across the panel.
- One game at a time, like How far runs get (your most played with all games shown). New bests count every attempt, also the ones older than the 60 drawn. `compute.progress`, in `summarize` as `progress` (null for several games or nothing over yet); the line lines up with the columns by drawing column *i*'s point at *i* + 0.5 in an SVG stretched over them.
- Help (Stats tab) and What's new cover it. Checked with made-up Emerald Kaizo attempts (74 with a win, 30 early ones that pick Level, 9 that stop at 30 px a column) at 390 and 1280 px: no sideways scrolling, no console errors, and clicking the gold column of the win opens its run card. Tests: test_stats_progress (7, new), stats module test_runs_features (7 new).

## 2026-12-12: Up next on the stream overlay; copy the OBS address

- **Stream overlay: Up next.** While a run is going, the card shows an *Up next* row under the badges: the next badge's leader (then the Elite Four and the champion), which badge it is, and your record against them in this game and mode as a tag coloured like an HP bar ("13–5 · 72%" green from 50%, gold from 25%, red under) or "First time". The bar layout shows it too, and leaves it out when it would push the strip past the edge of the Browser Source (a 1280-wide bar has no room; 1920 does). Nothing shows with no run going, a run that ended, or no boss left to name. `?next=0` (or `off`) turns it off. It reads `nextBoss` from `/api/current` (`compute.next_boss`, #14).
- **next.txt for an OBS Text source.** Stream mode keeps `data/stream/next.txt` up to date ("Up next: Leader Brawly, 13-5 (72%)", "Up next: Tate & Liza, first time", empty with no run going), and **Make an OBS scene** adds it as a hidden Text source next to the other counters.
- **The OBS scene's card is no longer cut off.** Its Browser Source was 560 × 240, which cut the footer off once the HP row showed (and more with a New PB line). It's 560 × 360 now: make the scene again to pick it up, or set the source's height in OBS.
- **Copy buttons** next to each overlay address on the Stats tab (Card, Bar, or the plain overlay address), plus a line on Up next and `&next=0`. The Help page's options table lists `next=0` and `recap=0` too.
- Checked with made-up Emerald Kaizo attempts in Playwright: the card at 560 × 360 (13–5 against Brawly, first time against Tate & Liza, a run that ended, `?next=0`, `scale=1.5`) and the bar at 1280 and 1920 px, no console errors; the Stats panel at 390 and 1280 px with no sideways scrolling, and Copy puts the address on the clipboard. Tests: test_overlay_up_next (10, new), stats module test_runs_features (1 new).

## 2026-12-12: your record against every boss; who's up next

- **Stats: Boss record.** Every big fight (gym leaders, rivals, the Elite Four, the champion and the like) in the order you usually meet it, with your wins and losses against it and a win-rate bar coloured like an HP bar (green from 50%, yellow from 25%, red under). Every fight counts, so a rival beaten three times in one run is three wins; a loss is a run that boss ended. **Your toughest fight** is marked (the lowest win rate once you've fought it 3 times and lost at least once). Two columns on a wide panel, one on a phone. A boss that ended runs is a button: it opens the Attempt log on those deaths (the *Died* result and an *Ended by* chip), and that count is the "lost" number (checked for every boss in the test). Bosses differ by game, so with all games shown it uses the most played game and mode, like How far runs get. `compute.bosses`, in `summarize` as `bosses`.
- **A boss you've never beaten still counts.** The log only listed big fights a run won (milestones); a death to one was just a trainer name. A death now records the tracker's group for its trainer (`killerGroup`: Gym, Elite 4, Rival or Boss), and older deaths count when the name was beaten as a big fight in another run or starts with Leader, Elite Four, Champion or Rival. A killer edited by hand doesn't keep the old group.
- **Play tab: Up next.** While a run is going, the scoreboard shows the next badge's leader (then, with every badge, the next Elite Four member or champion the run hasn't beaten) and your record against them in this game and mode: "Badge 2: Leader Brawly · 11–5 · 69%", or "first time". It follows the live badge count from `/api/now` (every 10 s) and shows only for the run picked on the Play tab. `compute.next_boss`, in `current()` as `nextBoss`.
- Help (Stats tab; Today), What's new and the stats module's INTEGRATION.md cover both. Checked with 24 made-up Emerald Kaizo attempts at 390 and 1280 px: no sideways scrolling, no console errors, and clicking Leader Brawly (11–5) opens "5 of 24 attempts". Tests: test_boss_record (10, new), stats module test_runs_features (10 new).

## 2026-12-12: the Stats tab and the log agree; a recap of the day

- **Do the Stats tab and the Attempt log count the same runs? Archived ones: yes; three other things: no, fixed.** The question from #12 was whether the Stats tab counts archived attempts while the log leaves them out. In the launcher it doesn't (statslink already read the log without them since QA Q18), but checking every count against what a click finds turned up three real mismatches:
  - **Names in another case or with accents.** The Starters panel, "What ends runs", "Deadliest trainers" and "Deadliest Pokemon" counted "Mudkip", "mudkip " and "MUDKIP" (or "Flabébé" and "Flabebe") as different names, while the log's starter and Ended by filters match any case or accents: "Mudkip · 2 runs" opened 3. `ironstats.compute` now counts by the same key (`compute.fold`: no accents, any case, no spaces at the ends) and shows the spelling used most (then the latest). The page's highlight of the picked starter or bar folds accents too.
  - **Custom setups.** The Stats tab has a chip per Custom setup (`emerald-custom:<setup>`); a starter clicked there opened the log on that "profile", which matched nothing: "0 of 3 attempts". `attempts.filtered` takes a setup's key too (`attempts.group`, the same key as `compute.group_key`), the log's chips are per setup like the Stats tab's (each with its own name, not the first setup's name and every setup's count), and each setup gets its own group heading.
  - **`python -m ironstats` (and any other reader of the log outside the launcher) counted archived attempts.** Leaving them out is now `logdata.AttemptLog`'s own default (`include_archived=True` reads them), so the launcher no longer needs its own reader for it.
- **The Stats tab says what it leaves out:** "Counts your current attempts, like the Attempt log. 4 archived attempts are left out (Reset attempts or an archived run): see them in the Attempt log", for the game picked (or every game). The link opens the log's Archived chip on the same game and mode. `/api/stats` returns `archivedCount`.
- **Day recap** (Play tab, a button in the Today strip): one day's play. Attempts, deaths, wins and the time played (the launcher's timer, or the in-game time), your best run of the day, **New PB** per game and mode against your best before that day (`compute.pbs_between`; the first day of a mode sets none, like the run-over card), the bosses beaten for the first time (`compute.firsts_between`), what ended the runs, the starters picked and today's goal. ◀ ▶ go to the days played before and after; with no attempts yet today it opens the last day you played. **Copy** gives it as text to paste in a chat. `/api/session/recap?day=YYYY-MM-DD` (`session.day_recap`; a bad date is a 400). Archived attempts aren't counted. Checked with made-up attempts at 390 and 1280 px: no sideways scrolling, no console errors.
- Help (a new *Today and the Day recap* section; the Stats tab's note on archived attempts and names) and What's new cover both. Tests: test_stats_log_agree (6, new), test_day_recap (11, new), stats module test_runs_features (5 new); test_log_sort, test_narrow_log_stats and test_starter_filter follow the group key and the new link.

## 2026-12-12: see every run with one starter

- **Click a starter to filter the attempt log.** The Starter cell of each attempt (the table and both card layouts) and each row of the Stats tab's *Starters* panel is now a button. It shows just the runs that started with that Pokémon, as a **Starter: Mudkip ×** chip next to the result buttons, like the *Ended by* chip; click the starter again or the chip's × to stop. From the Stats tab it opens the Attempt log on the same game and mode the Stats tab shows (or every game), with the search, result and Ended by filters cleared so the count matches the panel ("9 of 24 attempts" for a starter with 9 runs); Sort is kept.
- **It matches the starter itself, not the search box.** Typing "mudkip" in the search also finds a run a Mudkip ended (the reason #11 left the panel unclickable). `/api/log` and `/api/export.csv` take `starter=`: the whole name, any case or accents ("Mud" finds nothing), checked on the server like `status`, `q` and `ended` (over 100 characters is a 400). It combines with the search, the result buttons, the Ended by chip and Sort. Export CSV saves just those runs and names the file after it (`ironmon-attempts-starter-mudkip.csv`, `...-emerald-kaizo-died-starter-mudkip-crit.csv`).
- The starter cell looks like the text it replaces (a dotted underline; gold while its filter is on), so the table doesn't move: with 24 made-up attempts every cell of the attempt table is in the same place and size before and after at 390, 800, 959, 960, 1100, 1279, 1280, 1440 and 1920 px. The Starters rows get 3 px more room above and below, for a hover highlight. Help (Attempt log and Stats) and What's new cover it. Tests: test_starter_filter (10, new).

## 2026-12-12 (late night): names stay whole on a wide window; how your starters do

- **Attempt table at 1280 px and up: no names or times broken mid-word.** The wide table still broke a long starter at the column edge ("Poochye / na", "Zigzagoo / n", "Bulbasa / ur") and the start time as "Dec 8, 6:46 / AM". The two word-boundary rules from 960-1279 px now apply from 960 px up: Starter, Furthest and Ended by break only between words, and the start time breaks after the date ("Dec 8, / 6:46 AM") or not at all. The Game column, the table's minimum width and the cause box are unchanged from 1280 px. With 24 made-up attempts a script that measures every word found 10 names and 11 times split across lines at 1440 and 1920 px before, and none at 1280, 1440 or 1920 px after. Under 1280 px nothing moved: screenshots at 390, 800, 959, 960, 1100 and 1279 px are pixel-identical before and after (only the backup time in the footer differs).
- **Stats: Starters.** Every starter you've picked, the most picked first: its runs, wins and average badges (finished runs only), with its furthest run on the right ("Bug Catcher Rick · Lv 28"; hover for the game and attempt number). A ★ marks the starter of your furthest run of all, ranked the way the best run is picked. In a narrow panel (a phone, or two panels side by side) the counts go under the name. `compute.starters` (it was worked out before but never shown; now it also has the furthest run and the average).
- **Stats: Deaths by level**, next to Starters: deaths in bands of 10 levels and the average level at a death (also worked out before but never shown).
- Help (Stats tab) and What's new cover both changes. Tests: test_narrow_log_stats (23, 2 new, 3 changed; the guard now allows exactly the word-boundary block from 960 px and still fails on any other rule or query that reaches 1280 px), test_stats_starters (5, new), stats module test_runs_features (4 new).

## 2026-12-12 (night): the attempt table between 960 and 1280 px; sort the attempt log

- **Attempt table between 960 and 1279 px: no sideways scrolling, no names broken mid-word.** With these attempts the table needed about 1060 px, so up to about 1100 px it sat in a box that scrolled sideways with **Recap** and **Edit** cut off at the right edge, and squeezed columns broke names anywhere ("Wingul / l", "Cyndaq / uil", "Petalbu / rg"). In this range the **Game** column goes (each group's heading already says "Crystal Survival 6 attempts"), a long cause like "Status (sleep, para, burn, poison)" wraps inside its box instead of taking 260 px on one line, Starter, Furthest and Ended by break only between words, and the start time breaks after the date ("Dec 7, / 6:46 AM", never "Dec 7, 6:46 / AM"). The table is 916 px at 960 and can go down to about 820 px with these attempts, so a window with a classic scrollbar fits too. Hovering a cause still shows all of it.
- **From 1280 px the page is unchanged, and under 960 px the cards are too:** screenshots of the Log and Stats tabs at 390, 800, 959, 1280, 1440 and 1920 px are pixel-identical before and after (made-up attempts and friends; only the backup time in the Log tab's footer differs). The start time is written twice in the row, the plain text everywhere and a version that keeps the time whole shown only in this range, because wrapping the plain text in a span moved the wide table's columns by 0.02 px.
- **Sort the attempt log:** a **Sort** menu next to the *Attempts* heading: Newest first (as before), **Furthest first**, Longest first (in-game time), Highest level, Oldest first. Furthest ranks the way the best run is picked (`ironstats.compute.progress_key`: a win, then badges, then big fights beaten, then level, then trainers beaten), so the gold "best" run tops its group. Each game, mode and run keeps its own group (two runs that share a name no longer interleave under one heading), the search and filters still apply, and the choice is remembered in the page (`ironmon.logSort`). Works in the cards too. Export CSV keeps its order. Help (Attempt log tab) and What's new cover both changes.
- Still to do at 1280 px and up (left alone on purpose, so the desktop stays pixel-identical): the wide table can still break a long starter at the column edge ("Zigzagoo / n", "Cyndaqui / l") and the start time as "Dec 7, 6:46 / AM". The 960-1279 px rules for names and the start time would fix it there if a small change at 1280 px is fine. Tests: test_narrow_log_stats (18, 4 new, 1 extended), test_log_sort (5, new).

## 2026-12-12 (evening): a mid-size window, and two small fixes on a phone

- **Attempt log between 720 and 960 px: a card per attempt, no sideways scrolling.** The table needs about 1060 px, so at 800 px it sat in a box that scrolled sideways and broke starters mid-word ("Wingu / l"). From 959 px down each attempt is now a wide card: number, result and date down the left; starter, level, badges and time across the top; furthest (with the place) and what ended it below; notes and seed last; **Recap** and **Edit** down the right, in a column of the same width in every card so the cards line up. The best run keeps its gold border and "★ best". Under 720 px it's the phone card from before.
- **What ended a run is shown whole in the cards:** a long cause like "Status (sleep, para, burn, poison)" wraps instead of being cut to "Status (sleep, para, burn, …", and on the desktop table hovering the cut-off cause shows all of it.
- **Stats, Every game and mode:** under 960 px each row is the game and mode with your best on the right, and the attempt count (and wins) on a line of its own under it. Before, a row broke wherever it ran out of room ("Emerald Kaizo · 6 / attempts").
- **Stats, Friends leaderboard on a phone:** your name and **Copy my code** share a row, the friend's code box gets a whole row so "Paste a friend's IRONPB1- code" isn't cut off, and **Add** sits under it on the right.
- From 960 px the page is unchanged: screenshots at 960, 1100 and 1280 px are pixel-identical before and after (made-up attempts and friends; only the backup time in the Log tab's footer differs). Between 960 and about 1100 px the table can still scroll sideways (with these attempts it needs about 1060 px); that range was left alone so the desktop stays exactly as it was. Tests: test_narrow_log_stats (17, 7 new or extended).

## 2026-12-12 (later): the Attempt log and Stats in a narrow window

- **Attempt log: each attempt is a card under 720 px.** At 390 px the table was 900 px wide in a box that scrolled sideways, with the starter broken mid-word ("Wing / l"). Now each attempt is a card: number, result and date on top; starter, level, badges and time in a row; furthest (with the place), what ended it (cause and who), notes and seed; then **Recap** and **Edit** as full-size buttons. The best run has a gold border and "★ best". The game is in the group heading above the cards. Wide windows keep the table (between 720 and 940 px it still scrolls sideways, as before).
- **Log tab on a phone-sized window:** the **Best run** figure gets a whole row (it was shrunk to tiny text in half a row), and the What ends runs / Deadliest bars all start at the same place, so a long cause like "Status (sleep, para, burn, poison)" no longer squeezes its bar to nothing.
- **Stats: Personal bests is a card per game under 720 px** (it squeezed the game names one letter per line and ran past its panel). **Where runs end** fits the panel, and under 560 px the page asks for the same charts laid out 320 wide (`/api/chart/<name>.svg?w=320`, 260-1200; `svgchart.bars(width=)` gives the labels a smaller share and clips them sooner, with the full name on hover), so the text stays readable instead of shrinking to 8 px.
- The What's new card puts its tab button under the text on a narrow window. A What's new entry covers the narrow top bar (previous change) and this one.
- Desktop is unchanged: screenshots at 800 and 1280 px are pixel-identical before and after. Tests: test_narrow_log_stats (10), stats module test_runs_features (1 new, 1 extended).

## 2026-12-12: the top bar on a narrow window; Help in the test copy

- **Top bar on a narrow window or a phone-sized browser.** At 390 px the seven buttons were squeezed to 28 px each, their labels ran into one another and the whole page scrolled sideways. Under 940 px the name and **Stream mode** now share the first row and the tabs get their own full-width row that scrolls sideways, fades at the edge that has more tabs past it, and keeps the open tab in view when you switch. The page no longer scrolls sideways at 390 px. Wide windows look the same as before (Stream mode still sits right after the tabs). The open tab is marked `aria-current="page"`.
- **Help on a narrow window:** under 720 px the page list sits above the page (in a short scrolling box) instead of squeezing the page into a one-word-wide column.
- **`/api/help` was 404 in the test copy, not in the app.** The app, the full and slim builds and the updater all ship `docs/`; the test sandbox didn't copy it, so the Help tab was never covered. The sandbox copies `docs/` now. Tests: test_help (6), test_narrow_header (3).

## 2026-12-11 (evening): find attempts in the log

- **Attempt log: search box.** Finds attempts by any word in them (starter, lead, furthest, place, who and what ended the run, cause, notes, seed, run name, bosses beaten on the way). Every word must match, case and accents don't matter ("pokemon" finds "Pokémon"), `#12` is attempt 12 and `"two words"` must appear together. **/** jumps to the box, **Esc** clears it. `attempts.matches`.
- **Result buttons:** Any result / Died / Won / Reset / Playing next to the box.
- **The "What ends runs", "Deadliest trainers" and "Deadliest Pokemon" bars are buttons:** a click shows only the runs that cause, trainer or Pokémon (any level) ended, as an "Ended by Leader Brawly ×" chip; a run that beat Brawly and died later isn't counted. `attempts.ended_by`.
- The search row stays when another game chip is picked. KPIs, charts and Export CSV follow it ("Export 3 shown (CSV)", `ironmon-attempts-emerald-kaizo-died-leader-brawly.csv`), "3 of 48 attempts" says how many are hidden, and a search that finds nothing says so with a Clear search button. Typing fast never shows an older answer last.
- `/api/log` and `/api/export.csv` take `status`, `q` and `ended`; a bad status or a search over 100 characters is a 400. `/api/log` also returns `total` (before the search row). Tests: test_attempt_log (4 new), test_server_security (1 new).

## 2026-12-11 (later): how far runs get, filtered CSV export

- **Stats tab: How far runs get.** The share of finished runs (deaths and wins) that earned each badge, by Gym Leader ("Badge 3 (Wattson) 13%"), one badge past your best so the next one to beat shows at 0%, and a **Won the game** row once a run has every badge. The badge that stops the biggest share of the runs that reach it is marked as your wall (needs 3 runs there). `compute.funnel` / `compute.wall`, in `summarize` as `funnel` and `wall`. One game at a time: with all games shown the panel uses the most played game and mode.
- **Stats tab: Recent form.** Your last finished runs (up to 10, never more than half) against every earlier one: average badges, average level, wins, and a trend (getting further / ending earlier / holding steady; by level when badges barely moved). `compute.form`, in `summarize` as `form`.
- **Export CSV follows the Log tab's filter.** With a chip picked the button reads "Export 24 shown (CSV)" and saves just those attempts, named after the filter (`ironmon-attempts-emerald-kaizo.csv`). `/api/export.csv` takes the same `game`, `ruleset`, `gen`, `profile` and `archived` as `/api/log`; a bad value is a 400. New columns at the end (old ones keep their place): `runName`, `milestones`, `playtimeText` (h:mm:ss) and `id`.
- `python tests\run_tests.py` also runs the stats module's own tests (`modules\stats\tests`, in a separate Python), so CI covers them. One of them failed on Linux: a run replay's death screenshot is now named with `ntpath.basename`, which splits the tracker's Windows paths on any OS. Tests: test_ironstats (11 new), test_attempt_log (3 new), test_server_security (1 new).

## 2026-12-11: the attempt log can't be wiped by a damaged file; edits are checked

- **A damaged attempts.json no longer empties the log.** Before, a file that didn't read as JSON (cut off by a crash or power cut, or a bad hand edit) was read as an empty log and the next save wrote over it, losing every note, cause and edit. Now `core.load_json` keeps a damaged launcher data file as `<name>.broken-<time>.json` (noted in launcher.log) instead of overwriting it, and `attempts.load` puts back the newest good backup (`backup.latest_log`: the latest OneDrive copy, then the daily snapshots, then the nightly zips). Events logged since that backup are read again from the tracker's event file. The Log tab says what happened for a week. The same safeguard covers state.json and runs.json. With no backup, the log is rebuilt from the events as before.
- The backup no longer copies a damaged attempts.json over the good OneDrive copy and today's snapshot.
- `core.save_json` flushes the file to disk before swapping it in, so a power cut can't leave an empty file.
- **Edits are checked before they're saved.** Editing an attempt with a bad value used to do nothing without saying so (a level of "abc" was dropped) or save it (level 500, 12 badges in Emerald, any Result). Now Result must be Died/Won/Reset/Running, Level 1-100, Badges 0-8 (0-16 in Gold/Silver/Crystal), and text fields have length limits. A bad value is refused with a message in the window, the dialog stays open, and nothing is half-saved. Logging an attempt by hand uses the same checks. Tests: test_log_safety (14).

## 2026-12-08: one tab bar again

- **No Edge sign-in card on a fresh install:** a new window profile showed Edge's "We are now syncing your browsing data" card over the launcher. The page now opens with `--disable-sync` and the implicit sign-in features off (checked with a brand-new profile: no card).
- **Pokédex: sort** by Dex no., Total, any base stat or name; the list shows the value it's sorted by.
- Title bar checked live on a sandbox copy at 1100, 1280 and 1366 px: all eight tabs fit.
- **The window's tabs stopped working and the page showed its own tab row.** Starting the launcher while it was still opening found the port in use but no window yet, so it opened a plain page (no `?embedded`), and the window docked that page and closed the real one. Now a second start waits up to 30 s for the window and opens a page only when the running copy has none (`hosted` from `/api/nav?seq=-1`). The page also asks the server and follows the window's tab bar whenever the window is running, with or without `?embedded`. Tests: test_one_tab_bar (3).
- The title bar switches to short labels below 1400 px (was 1240): with the Dex tab, "Game running" was clipped at 1330.
- Mods: the Faster Ruby card's Make it / Get Faster Sapphire part sits on its own row instead of squeezing the card into a narrow column; the source mod (another game's) is sent along so its download buttons show.

## 2026-12-07: Ruby fix, Pokédex, no popups

- **Pokédex tab** (`app/dex.py`, `/api/dex`): species, moves, abilities, types, evolutions, learnsets and the type chart read from the player's own Gen 3 ROM by byte signatures, cached in data/cache. A missing ROM falls back to its sibling (Sapphire from Ruby, FireRed from LeafGreen) with a note. Links out to Bulbapedia, Serebii and PokémonDB. Proper-case move and ability names from the Tracker's data files (`tools/make_dexnames.py`). Tests: test_dex (5).
- **No popups:** `alert()` shows in a message bar at the bottom of the window (top layer, above open dialogs); every `confirm()` is now click-again-to-go-ahead; Save as preset asks for its name inline instead of `prompt()`.
- **Faster Ruby:** the Mods tab shows a made-on-this-computer mod's note and a **Make it** button (`POST /api/mods/make`, which unzips the Ruby ROM first), or the source mod's download buttons while it's missing.
- **Ruby showed the Tracker's "This game is unsupported" popup with white panes.** The launcher had adopted `Pokemon - Ruby Version (U) (V1.1).zip` from the OneDrive drop folder and an Original run copied the zip itself as `Ruby Original AutoRandomized.gba`, so BizHawk loaded nothing. Now: ROMs adopted from a zip are stored unzipped, a .gba is taken before a .zip, `core.raw_rom` unpacks any zipped ROM into the cache before it's used, a run file that is still a zip is swapped for the real ROM (same attempt, same save), and `core.tracker_check` asks `modules/trackerplus/support.py` whether the installed Tracker reads the ROM before BizHawk opens. A ROM it can't read stops with a message in the launcher instead of the Tracker's popup. Tests: test_zipped_rom (4).

## 2026-12-05: ROM hacks, layout polish

- **ROM hacks** (`app/hacks.py`, Play tab under "ROM hacks"): Gen 3 .gba hacks played from the launcher. `ROM\Hacks`
  has a folder and README for Unbound, Radical Red (both FireRed 1.0), Emerald Rogue, Inclement Emerald and Glazed
  (Emerald); any other folder made there counts too. the owner puts the hack's own patch in its folder (the launcher
  never downloads ROMs or patches). A .ups/.bps patch names its base ROM by checksum, so the launcher finds it among
  his clean ROMs and patches a copy into `data\hacks\<Name>.gba` (rebuilt only when the patch changes; the clean
  ROM is never touched). UPS is applied in `hacks.py` (source, target and patch CRC32s all checked); BPS/IPS go
  through romtools. An .ips patch goes on the hack's known base, or he can drop a patched .gba instead.
  Hacks open in BizHawk with no Lua: **not randomized, not tracked**, said on the card. Randomizer ZX can't
  handle CFRU/decomp hacks, and the Ironmon Tracker only reads vanilla R/S/E/FR/LG memory (confirmed with the
  tracker thread). New attempt sets the save aside (kept) and counts (`data/hacks.json`, nightly backup).
  `core.open_bizhawk(rom, lua=None)` is the shared BizHawk start. Test: `tests/test_hacks.py`.
- **Updates without signing in**: the repo is public, so `updater.py` reads the latest release from GitHub's API
  anonymously and downloads `release.json` and the slim zip from their `browser_download_url` (only this repo's
  release links; HTTPS; size + SHA-256 still checked). The gh CLI is now only a fallback; no token is ever asked for
  or kept. Checked live: it sees v2026.12.5.1. Tests: `tests/test_updater.py` (anonymous path, foreign links).
- **Attempt log fits a 1024 px window**: the Game column wraps instead of widening the table, Recap/Edit stack,
  and the run filter chips fold past the 8 busiest runs ("+ N more" / "Fewer").
- Attempts of a Kaizo Ironmon+ variant are listed under the variant's name ("Ironmon+ Touring").

## 2026-12-04 (midday): hotkeys fixed, what's new card

- **Kaizo Ironmon+ variants** (Emerald, FireRed, LeafGreen): a Variant picker in the Kaizo Ironmon+ card offers
  Ironmon+ Touring (same seed, its own rules) and Kaizo Ironmon- (its own settings, from the next new attempt), per
  run like a Custom setup. A run keeps the variant it was first launched with; "+ New run" for another
  (`app/variants.py`, `data/variants.json`, `/api/variants`). The seed recipe (`catalog.ruleset`), the Rules panel
  (`rulebook.rules` maps the run to `kaizoplus_touring` / `kaizoplus_minus`) and each attempt's `variant` follow
  the run. Game over stays LeadPokemonFaints. Also fixed on the way: an extra run's Rules panel showed "no written
  rules" (`kaizo@r4k2q` wasn't mapped to `kaizo`), and the Rules panel now follows the picked run, not only the
  ruleset. Test: `tests/test_variants.py`.
- **Deaths no longer turn into resets.** Picking Continue on the Tracker's game-over screen set the attempt Running
  again, and starting the next attempt then marked it Reset. Now `attempts._close` keeps it Died, at the faint's time
  and place with its killer, unless you played on for 30+ in-game seconds after Continue (`statusFrom: "events"`,
  the same rule as stats' "Deaths the log lost"). A status you set by hand still wins. `restore_lost_deaths` put back
  the 8 deaths the log had lost (Emerald Kaizo #4-#7, LeafGreen Standard #2-#3, LeafGreen Custom #2-#3), once;
  the log before it is `data/attempts.before-lost-deaths-20261204.json`. Test: `tests/test_lost_deaths.py`.
- **Getting started card** (Play tab) for a first-time player: BizHawk, Tracker, randomizer + Java, a ROM of your
  own (with a link to the ROM folder; the launcher never downloads ROMs) and the first attempt, each done or with
  what to do. It goes once the first attempt is played, or with Hide (`core.setup_checks`, `/api/setup`).
- **Accessibility:** the page honours "reduce motion" (no flashes or animations), and the setup steps read as
  done / to do to a screen reader. Test: `tests/test_setup_card.py`.

- **F11, Rules (`), Esc and Ctrl+1..7 work again.** Since the Controls change, the key poll hit an UnboundLocalError
  (`server` imported only inside one branch of `host.poll_keys`) every 80 ms whenever the game or the launcher had
  focus, so those keys did nothing unless the Rules panel had been opened first. New test
  `tests/test_local_imports.py` walks every app module for that pattern; it also caught a latent one in
  `check_for_win`.
- **"New since you last played"** card: once, on the first page load after an update or restart brings something
  new, with a button to the tab each feature lives on (`app/whatsnew.py`, `/api/whatsnew`). Add an entry there for
  each batch. Test: `tests/test_whatsnew.py`.
- Custom attempts played before setups existed are stamped with the run's setup when it's next launched, so they
  stay with the run in the log and stats instead of a separate "Custom" group.
- **Mod presets** on the Mods tab: a chip row for the mods module's one-click sets (Fast start, Know your lead,
  Battle math, Just for fun, Streaming), lit when all its mods are on. Anything not downloaded yet is listed with
  "Download in a terminal". `/api/mods` returns `presets`; `POST /api/mods/preset`. Test: `test_mods_presets`.
- **Nothing pops up when a game starts** (checked live with QA's flash_watch on Emerald Kaizo and LeafGreen
  Custom). BizHawk starts hidden (STARTUPINFO SW_HIDE) at the dock spot (`core.park_main_window`, `GAME_SPOT`)
  and is first shown already docked; before, its own window showed for 0.3 to 1 s where it last was. The Lua
  Console hook now runs on its own thread (it waited behind the busy Tk loop, ~2 s live) and also catches the
  console being named after it's shown; its saved spot keeps its visible frame past the screen edge for the ~40 ms
  until it's hidden. If the launcher dies before docking, the watchdog shows BizHawk on screen.
- QA C1: Crystal Custom has the Move tutors card, and an option a game doesn't show is forced off instead of
  inheriting "random" from Standard. QA C2: "Like Ironmon Standard (main pass only)" for Gen 1 and Crystal, whose
  Standard adds a second pass or a patch. A `.ironseed` member over 16 MB is refused before it's unpacked.
- Mods: what a mod needs outside the app (OBS, Streamer.bot, a Twitch account) shows on its card and in Details.
- A page that closes mid-reply no longer writes a traceback to launcher.log, and a wrong-typed field is a 400.
- **No white window while a game loads** (QA W1). For ~6 s after a launch the dock showed BizHawk's blank window
  with "Rewind started", and the launcher's own window froze on PLAY: it was calling into BizHawk while BizHawk's
  thread was busy loading the tracker. Now the Game tab switches at once and shows a LOADING card in the frame;
  BizHawk stays hidden and untouched until its Lua first reports its speed (it does that from its frame event, so
  real frames are on screen), then it's docked and shown in one go (`Host.check_ready`; shown anyway after 15 s if
  the Lua never reports). BizHawk's on-screen messages are off (`DisplayMessages`), since the launcher shows the
  speed itself. Tests: `GameReady` in `test_lua_console_hidden`.
- The top edge of the window resizes above the minimise, maximise and close buttons too (QA T1); maximised, the
  buttons still reach the top of the screen.
- Found in the live check: the tracker's "Refocus emulator after load" runs `os.execute("AppActivate(...)")`,
  which isn't a command, so a console window with an error showed for ~0.5 s at every game start. It's off
  (`core.TRACKER_QUIET`, and LauncherBridge.lua makes `Program.focusBizhawkWindow` a no-op); the launcher hands the
  game the keyboard itself.
- Found in the live check: after its hidden start BizHawk could draw nothing (black, then grey) when docking didn't
  resize it. Its first showing gets a 1-pixel resize nudge (`Host.nudge_game`). The Game tab is painted before it's
  revealed, so second and later launches no longer show a white body for 0.2-0.4 s.
- **Ctrl+1..7, F11 and the Rules key work while the launcher page has the keyboard** (the docked page can hold the
  foreground itself; the key poll ignored it). A quick Ctrl+digit tap counts too.
- **Clicking the title bar or Alt+Tabbing back on the Game tab gives the keyboard to the game** (QA F1): WASD and
  -/= work without clicking the game first. A click on a button or menu keeps it.
- Controls: a key that BizHawk uses to load or save a state can't be given to a button or the launcher (QA K2: Rules
  on F2 also loaded state 2). Any other BizHawk hotkey on one of your keys is taken off it when a game starts.
- The Game tab's bottom bar shows your own Rules, fast-forward and speed keys (QA K1).
- **Replay share card**: Share card under the Replay draws a 1200x630 picture (title, headline, timeline markers,
  key moments) in the page, copies it to the clipboard and saves it as `data/runs/<run> #<n> replay.png`
  (`POST /api/replay/card`, PNG data URL checked).
- **When you play** (Stats): attempts started by weekday and hour, with deaths and average badges per cell
  (`attempts.heatmap`, `/api/heatmap`).
- **Notes carry over**: the latest earlier attempt's notes (same run) show under the Play tab's Note box
  (`attempts.previous_notes`, `/api/notes/previous?id=`). Test: `tests/test_heat_notes_card.py`.
- **Friends leaderboard** (`app/board.py`, `/api/board`, Stats tab): "IRONPB1-" codes hold your name and your best
  run per game and ruleset (modules/stats records; Custom setups left out, they aren't comparable); paste a
  friend's and the board ranks everyone, per game and ruleset. A newer code replaces an older one, never the reverse.
  Local only (`data/friends.json`, in the nightly backup). Test: `tests/test_board.py`.
- **OBS scene in one click** (`app/obs.py`, `POST /api/obs/scene`, Stats tab): writes `data/stream/Ironmon OBS
  scene.json`, a scene collection to Import: Window Capture of BizHawk matched by EmuHawk.exe (game + tracker),
  the overlay card as a Browser Source, and the counter text files (hidden at first). No obs-websocket: it needs
  OBS's password, which the launcher never asks for. Not import-tested (no OBS on this PC). Test: `tests/test_obs.py`.
- **Discord Rich Presence** (`app/discord.py`, `/api/discord`, Stats tab): opt-in; game + ruleset, attempt, badges
  and elapsed time over Discord's local IPC pipe, cleared when the game closes, 30 s back-off when Discord is
  closed. Needs the player's own Application ID (the launcher can't make one). Test: `tests/test_discord.py`.
- **Favorites and nemesis** (autopilot): pick 3 favorites and 1 nemesis on the Play tab (`app/picks.py`,
  `/api/picks`, stored in `data/picks.json`, in the nightly backup). Checked against the rules: Gen 1-3 names only,
  at most one legendary favorite and it must be under 600 BST, the nemesis can't be a favorite. The Rules panel
  (`) shows them. Species list `app/species.json` (386, BST, legendary flag) made from the tracker's PokemonData.lua.
  Test: `tests/test_picks.py`.
- **Achievements and run replays** (modules/stats): an Achievements panel on Stats (26, by category, progress bars,
  `/api/achievements`), a gold "Unlocked" banner when the run on screen earns one (`newAchievements`), and a
  Replay button on the recap card: markers along the run plus the moments in order (`/api/replay?id=`).
- **Original runs log events again**: BizHawk names a clean ROM after its database entry, so the bridge never saw
  "AutoRandomized" and logged nothing (emerald-original#1 had no lead, place or timeline), and the tracker's
  settings file was another mode's. `configure_tracker` now passes `LauncherBridge_Profile`/`_Attempt` for Original
  (cleared for seeded modes) and the bridge uses them.
- **Mods integration**: Recommended preset chip first, and a "Turn on Recommended" banner when no mods are on; a mods
  line under Start (`/api/mods/summary`, modules/mods `summary()`), red/amber with the first problem; each mod's
  screenshot (`screenshot_url`, hotlinked, lazy, no referrer, removed on error) in its Details.
- **QA round 18**: each ROM README names that game's real patches (Smart AI files for Emerald/FRLG, the
  pseudo-fluctuating .bps for Crystal, "none" elsewhere); `.ips/.bps/.ups` dropped in the OneDrive `ROM\<Game>`
  folder are copied over (`adopt_dropped_patches`, never overwrites); the focus handover to BizHawk is decided by a
  hit test (`Host.focus_from_outside`), so a quick click on Look or a bar button no longer loses its menu.
- **Server**: a refused POST drains its body before the 403/415, so Windows doesn't reset the connection (a flaky
  test_server_security failure).
- **The "frozen" game was BizHawk's Pause** (the owner, Emerald Original, 2:2x PM): nothing hung. BizHawk's own Frame
  Advance hotkey sat on bare `F`, next to D, and one press pauses emulation, which looks exactly like a freeze.
  `P` (Quick Load, loads a state over the run) and `I` (Quick Save) sat next to O and U as well. Now
  `bindings.apply_to_bizhawk` takes any bare letter or digit off BizHawk hotkeys the launcher doesn't own (Shift+F
  etc. stay), and `BIZHAWK_LOOK` turns off `PauseWhenMenuActivated`, because with the menu hidden an Alt press
  would pause behind an invisible menu. Rescue: a savestate from the moment it froze (slot 10) and a copy of every
  SaveRAM in `data
escue-20261204-142231`. Test: `test_bare_letter_hotkeys_are_taken_off`.
- **A folder for every game** (the owner): `ROM\<Game>` for all 11 supported games, and the same 11 in the
  OneDrive drop folder (`OneDrive\Desktop\Ironmon\ROM`) the launcher copies clean ROMs from. Each has a
  README.txt naming the clean versions that work (from romtools' known_roms.json, with SHA-1) and what doesn't.
  `core.ensure_rom_folders` makes any that are missing at every start; it never touches a ROM, keeps a README
  you wrote yourself, and replaces the old PUT_ROM_HERE notes. The repo keeps the folders through the READMEs
  (`.gitignore`). Test: `tests/test_rom_folders.py`.
- Custom presets can be deleted by the id the list gives ("user:<name>"); the Stats chart caption matches the chart.

## 2026-12-04 (night): ideas 1-9, no more console flash

- **No MON logo on the top bar** (the owner): the lid keeps the lens, the lights and IRONMON; the taskbar and window
  icons are unchanged.
- **No Lua Console flash** (the owner: nothing else may pop up). BizHawk opens its Lua Console as its own window and the
  launcher used to hide it a moment later. Now BizHawk's config parks it at the screen's last pixel (it only restores
  a saved position that's on screen) and a WinEvent hook hides it the instant it's shown
  (`winutil.hide_when_shown`; Win32 only, never Tk). Showing BizHawk's own console from the Console tab brings it
  back into view. Tests: `tests/test_lua_console_hidden.py` (a real window is hidden as it appears).
- **Death recap card** (#1): when a run ends, a card shows what ended it, your team, badges, level, time, rank, your
  notes and any new personal bests. It opens once on its own and from every attempt's Recap button. The team comes
  from the tracker bridge (Gen 3) and the Gen 1/2 snapshot and is stored on the attempt.
- **Personal bests** (#2): under the Play scoreboard, and a table on the Stats tab; "New PB!" flashes on the recap.
- **Seed sharing** (#3): Share… beside the runs list. A settings code (IRON1-…) gives a friend the same rules on a
  seed of their own; a seed file (.ironseed, ~100 KB) gives them your exact seed: it's a patch from the clean ROM,
  rebuilt on their own ROM (checked by CRC), so no ROM is shared. Importing makes a new run.
- **Today** (#4): play time today, this session and this week (counted while a game is open), attempts today, and a
  daily goal (beat a leader, reach N badges, play N attempts or minutes, or anything) that ticks itself off.
- **Nightly snapshot** (#5): once a day a zip of the attempt log, the launcher's settings and every in-game save goes
  to the OneDrive backup folder (`nightly\`, last 14 kept). "back up now" under the log.
- **Stream mode** (#6): one button at the top right. The OBS overlay starts, your folder paths are hidden on the
  page, and attempt/deaths/best/run text files are kept for OBS Text sources. The addresses are on the Stats tab.
- **Run notes** (#7): a Note box in Today while a run is going, stamped with the in-game time and place.
- **Charts** (#8): deaths by location, by badge and the last big fight before the end, on the Stats tab.
- **Updates** (#9): an installed copy checks GitHub releases (through the gh CLI, no tokens kept), offers "Update
  now", replaces only the app's own files after checking the SHA-256, and keeps the old files to go back. A copy
  run from the git folder never updates itself. A runtime change asks for the full zip instead.
- **Custom runs by setup**: a Custom run keeps the picks it started with; attempts, the log, stats and the runs list
  group by that setup ("Custom · Everything random"). A different setup is a new run.
- **Page and server always match** (QA U1): the server serves the page it started with and stamps it with a build
  id; a page from another build, or an update waiting on disk, gets a calm "reload" or "restart" notice.
- Gen 1/2: the game frame sizes to the Game Boy screen plus the tracker's new 150 px side panel, and follows it
  when it comes or goes (the "hide tracker" option clips it like Gen 3's). Test: `tests/test_gb_panel.py`.
- Gen 1/2 games use the new-seed combo from Change controls too (a combo with L or R falls back to A + B + Start).
- Tests: `test_session_backup`, `test_recap_notes`, `test_share`, `test_stream_mode`, `test_updater`,
  `test_build_id`, `test_lua_console_hidden`; Custom setups in `test_custom_ruleset`.

## 2026-12-04 (evening): Custom ruleset and changeable controls

- **Custom ruleset** (every game, Gen 1/2 too): pick exactly what the randomizer changes, with no Ironmon rules.
  "4. Your seed" on the Play tab has one card per part of the seed (starters, wild Pokemon, trainers, stats, types,
  abilities, evolutions, moves, TMs, tutors, move data, items, static Pokemon), each a dropdown with Details for the
  smaller options, plus "Run ends when" (whole party or lead faints), level changes and extras like running shoes.
  Presets: Everything random, Ironmon-like, Nothing random, and any you save ("Save as preset…", works for every game).
  Picks are saved per run as you change them and the next seed uses them; Custom runs have their own saves and
  attempt counts like any ruleset. The settings string is built over the game's Standard string with the
  randomizer's own byte layout (`app/customrules.py`). Tests: `tests/test_custom_ruleset.py` (encoder round trip of
  every shipped string, every option value, presets for every game, real ZX randomizer runs on the Gen 3 ROMs here).
- **Change controls** (Play tab, under the key list): every GBA/Game Boy button's key and controller button, the
  speed keys (faster, slower, hold to fast forward, with Ctrl/Shift/Alt allowed), the Rules and fullscreen keys (and
  a controller button for each), and the new-seed combo. Click a box and press the key or controller button; Esc
  cancels, Backspace clears. Two things on one key are flagged red and can't be saved; a key BizHawk already uses
  (e.g. F, frame advance) is flagged yellow. Reset to defaults gives back WASD, K=A, J=B, U/O=L/R, Enter=Start,
  Space=Select. Saved in `data/bindings.json`; written into BizHawk's config and the tracker's new-seed buttons when
  a game opens; the launcher's own keys change at once and the top bar's buttons show them. While a box waits for a
  key the launcher's hotkeys stand down, so F11 or ` can be bound. Gen 1/2 games use the same combo (the Gen 1/2 bridge
  reads it), except a combo with L or R, which they can't press: those use A + B + Start, and the panel says so. Tests: `tests/test_bindings.py`.

## 2026-12-04 (late afternoon): the lid is the title bar

- **No native title bar**: the Pokedex lid is the window's top edge (`app/titlebar.py` subclasses the window: no
  caption in `WM_NCCALCSIZE`, `HTCAPTION` on the empty lid in `WM_NCHITTEST`). Drag the lid to move, double-click to
  maximise, drag to a screen edge or Win+arrows to snap, right-click for the system menu, resize from any edge (the top
  edge too). Minimise, maximise/restore and close are drawn as the device's small rounded buttons in the dark notch,
  top right, with the game, mode and attempt beside them. One taskbar button, every palette; game fullscreen (F11)
  turns it all off and back on.
- **Fix: clicking the top bar crashed the launcher** (pythonw fast-fail at 08:43 and 08:44). The title bar's hit
  test asked Tk where the bar was from inside the window procedure; that nested tkinter call clears tkinter's saved
  thread state, and the next Tk callback during the drag aborted the process. The hit test now uses only Win32 and
  cached numbers. Tests: `tests/test_titlebar.py` (hit test answers with Tk made unusable; an opt-in real-mouse run
  of drag, double-click, top-edge and corner resize, drag-to-top snap, max and min buttons:
  `set IRONMON_UI_TESTS=1`).
- **Speed buttons follow the game**: changing speed with - and = (or BizHawk's menu) now lights the right button on
  the Game tab. BizHawk's Lua reports its real speed (`client.getconfig().SpeedPercent`) to `data/bizhawk_speed.txt`
  when it changes (both the Gen 3 bridge and the Gen 1/2 script); the window's tick reads it. A speed between the
  buttons shows as "SPEED 150%". Test: `tests/test_speed_sync.py`.
- `server.py`: an invalid `\l` escape in the 500 message (a SyntaxWarning now, an error in a later Python).
- BizHawk starts outside any job object the launcher is in, so the launcher going down can't take the run with it.
- QA round 16: `/api/launch` checks the game and ruleset before starting anything (an unknown game was a 200 that
  then died); `/api/runs/new` and `/api/attempt` say what's missing ("Pick a game first", "no ruleset called ...").
- **Rules panel follows the Play tab**: the Rules panel (` key) shows the game and mode last clicked on the Play tab,
  or the run being played if that's newer; an open panel switches when the pick changes (`POST /api/selection`).

## 2026-12-04 (afternoon, module swaps): one copy of everything

- **Pokedex top bar**: the bar is drawn as the device lid. A raised left section holds the big blue lens, the three
  lights, the IRONMON wordmark and the MON logo, then an angled step drops to the lower edge the tabs sit on, with
  the device's inset line following the step. Follows every palette; narrow windows put the logo under the lights.
- New ROMs are checked at every startup too (dropped ROMs copied in, every ROM folder rescanned).

- ROMs dropped in `OneDrive\Desktop\Ironmon\ROM` (subfolders and zips too) are copied into the launcher's ROM
  folder when that game has none yet: clean ROMs only, nothing moved, overwritten or deleted (LeafGreen didn't show).

- QA round 13: the attempt table scrolls sideways when narrow instead of squeezing names; the six tiles wrap 3+3;
  Ctrl+1..7 work whatever has the keyboard (read in the window's key poll); bad API requests get a friendly 400 and
  are logged; `/api/rules` names an unknown game; ruleset cards carry an aria-label with every badge.

- **One palette** (REVIEW #13): `skins.py` owns every colour. The page's CSS variables (`skins.page_css`) and the
  Ironmon Tracker's theme (`skins.tracker_theme`) are derived from the Game tab look; `core.TRACKER_THEME` is the
  default look run through the same function.
- **One stats engine** (REVIEW #12): the Attempt log's summary comes from `ironstats.compute.summarize` when the stats
  module is installed, so the Log tab, the Stats tab and the overlay agree (the launcher's own sums remain only as the
  fallback without the module). Each record is viewed once per request instead of twice.
- **ROMs and patches only through romtools** (REVIEW #8): the launcher's header check, patch finder and its own
  IPS/BPS code (`patcher.py`) are gone. A missing romtools module now says so instead of silently using weaker checks.
  `java_path` uses romtools' search after the portable Java.
- **Gen 1/2 only through gen12** (REVIEW #9/#10): the built-in Gen 1/2 tracker (`gb_tracker.lua`), its name tables
  (`gbdata.json`, `tools/build_gbdata.py`) and `write_gb_session` are removed. A missing gen12 module is a clear
  launch error. Old raw-id events (none exist on this PC) still count, unnamed.

## 2026-12-04 (afternoon, later): rough edges

- Unexpected errors in the window's loops are written to `data/launcher.log` (once a minute per place, rotating at
  1 MB) instead of vanishing (REVIEW #14). The page checks the look you picked when it comes back into view rather
  than every 3 s.
- Play tab: a ruleset card says "Needs setup" (not "Needs patch") when BizHawk or the tracker is what's missing.
  Arrow keys move between cards in a row, Enter or Space picks one, and the focus stays on the picked card; every
  control shows a focus outline when you use the keyboard.
- Mods tab opened directly no longer sticks on "Loading mods…", and says mods are optional when the module is missing.
  Attempt log: "Deadliest Pokemon" has a proper empty message. Launch error messages end cleanly and say where to
  put files.
- Help: Stats → Runs, archived runs and the rules key are covered.

## 2026-12-04 (afternoon): Runs view, safer files

- **Stats → Runs**: every run of every game and mode in one list, grouped by game and mode (main run first), with its
  attempt, when it was last played and a Continue/Start button. Archived runs can be shown and put back with Restore
  (`POST /api/runs/restore`, `core.restore_run`).
- Every small settings file the launcher writes (tracker profiles, Gen 1/2 session, theme, BizHawk ini, seed-pass
  ROMs) now goes through a temp file and a rename, so a crash can't leave one half written. The BizHawk commands file
  stays an in-place write on purpose (the Lua side may hold it open).
- Files are read with their handles closed straight away (`core.read_bytes`), so Windows never blocks a rename.
- Folder links on the Play tab carry their path in `data-folder` instead of inline script text; `lua_str` escapes
  every control character.
- Rules panel (QA Q16): a rule with `replaces` takes the replaced rule's place, so Survival, Doubles and Super Kaizo
  no longer show a rule next to the one it overrides. Search matches whole words or word starts ("red" no longer
  finds "required").
- Archiving a run (QA Q18, Q19): its attempts leave the log and stats (kept under Archived; one still Running ends as
  Reset), and Restore brings them back. "Last played" falls back to the run played most recently, not the archived
  run's mode. Runs archived earlier are tidied at startup. Extra runs are labelled by name in the log and stats
  ("Kaizo · Run 4K2Q"), and the log's game chips filter by run.
- Runs list dates follow Continue too (`state.played`), a failed start leaves the Play tab on the run that failed, and
  a finished launch message no longer follows you to other tabs (QA round 11).
- Rules search reads `keywords_by_game` (gym leader names searched only on their own game). Close BizHawk asks
  again every 2 s for up to 20 s, so a BizHawk that's still loading closes too.
- Cleanup: unused colour constants, `winutil.undock/focus`, and docstrings that described the window strategy wrong.

## 2026-12-04 (morning, later): saves you can't lose, parallel runs

- **Parallel runs**: any number of runs in progress at once (other games, other rulesets, or the same game and
  ruleset again). Play tab: a "Runs" row under the start buttons (Main, each extra run, "+ New run", "Archive this
  run") and "Also in progress" chips in the Last played banner to jump straight back into any run. Each extra run has
  its own seed ROM, save, attempt counter, tracker profile and notes (`<Game> <Ruleset> run-<id>`); the main run keeps
  every name it had. One BizHawk at a time. API: `GET /api/runs`, `POST /api/runs/new|archive|rename`, `run` on
  `/api/launch` and `/api/reset-attempts`; `core.new_run/list_runs/launch_run/roll_run/archive_run`.
- **Saves are never deleted**: a new seed moves the old save to `.previous`, and an older `.previous` is kept under a
  date stamp (launcher and the Gen 3 bridge's J+K+Enter). Old savestates are set aside too.
- **Crash-safe Gen 3 saves**: the bridge writes the save to disk about a second after the game finishes saving, so a
  crash or power cut no longer loses in-game saves.
- Backup copies in-game saves (`Attempt log backup\saves`). Attempt counters are written atomically.
- Rules panel: no longer above other apps, takes the keyboard from the game, closes when another window takes over;
  search uses each rule's curated keywords only. Game toolbar hint is shorter and can't run under the buttons.
- After launch, the keyboard goes to the game, not BizHawk's hidden Lua Console.

## 2026-12-04 (morning): rules panel, Original, terminal downloads

- **Rules quick-panel**: press ` (the key left of 1) or click "Rules `" in the top bar or the Game toolbar. A searchable
  list of the current game and mode's rules (the mode, every mode it builds on, and the game's own rules), drawn over
  the docked game. Esc or ` closes it and gives the keyboard back to the game. Also `GET /api/rules?game=&mode=`
  (`app/rulebook.py`, read from the modules' rules.json files).
- **Original ruleset** on every game, shown first: the ROM exactly as it is. No randomizer, no ruleset patches, no ROM
  mods. Each new attempt is a fresh copy with a blank save; Gen 3's tracker has quickload off and only ends the run when
  the whole party faints; Gen 1/2 passes "original" to the gen12 tracker (ends only at the final boss).
- **Mods: "Download in a terminal"** next to "Get it" for GitHub-hosted mods. Opens PowerShell with the curl.exe
  command shown; Enter runs it, closing the window cancels. The file lands in the Mods folder; before the tab imports
  it, it's checked against the official release, and a mismatch is set aside in Mods
emoved.
- Selected-card arrow no longer overlaps long names (title keeps room for it and scales down if needed).
- Wider borders: red frame round each tab 4 → 7 px, card borders 3 → 4 px, game frame 2 → 4 px.

## 2026-12-04 (early morning): the Dex look

- New default look "Dex" (the owner picked the arcade cabinet mockup and asked for a Pokedex feel): red device shell for
  the window bars and a thin red frame round every tab, dark screen, the launcher's own 5x7 pixel font
  (`assets/pixfont.json`, drawn as SVG in the page and as Tk images in the window), HP-bar green/yellow/red for status,
  chunky square panels with hard shadows, scanlines. "Capsule" (black cabinet, red trim) is the alternative palette.
- Play tab: picks on the left, a scoreboard (attempt, deaths, best badges, badge pips, recent attempts) and the
  start buttons on the right.
- New logo and icon: the Iron Dex, with MON on its screen (`tools/make_logo.py`; 16-256 px). Shortcuts use it and
  carry the window's AppUserModelID (`tools/shortcut_appid.ps1`), so the pinned icon and the running app are one icon.
- Mods: Details dropdown on every card (legality, games, rulesets, conflicts, credits, the bundled notes inline);
  web links open in the default browser (`POST /api/open-url`), never in Edge.
- Console tab is a plain dark screen; themed close prompt; Windows 11 title bar in the shell colour.
- Rules generic for every game: win conditions come from the manifests; Mods tab defaults to the picked game.
- Gen 1/2 BizHawk add-ons: `core.launch` wraps the Lua via `Library.launch_lua`.
- QA hook: `POST /api/nav {"pick": "<tab>"}` switches the window's tab.

## 2026-12-04 (late night)
- **One tab bar**: Play · Game · Console · Attempt log · Stats · Mods · Help. The page's own header is hidden inside the window, so the branding and navigation aren't shown twice.
- **Title**: while a game runs, the window title and the arcade marquee show the game and mode ("Emerald · Kaizo · Attempt 3").
- **Console tab**: the launcher's own themed console replaces BizHawk's Lua Console window. It shows the tracker's messages, highlights errors, shows a red count on the tab when errors arrive, and has a line to run Lua. *Decision:* BizHawk's console still runs (closing it stops the tracker), it's just hidden. "BizHawk's console" brings the original back.
- **Game no longer floats over other apps.** Cause: the divider strip raised itself above every window on each redraw. The game is now kept directly above the launcher window and is never "always on top". *Decision:* BizHawk stays a separate (not owned) window, so a launcher crash can't take the emulator down with it.
- **Crash safety**: if the launcher is killed, a small watchdog gives BizHawk its title bar back on screen, and leftover copies of the launcher page are closed at the next start.
- **Help tab**: the user guide with search and section navigation. "?" links next to readiness messages, ROM problems, ruleset names, the "BizHawk is open" banner and launch errors open the right section.
- **Mods tab**: turn ROM patch mods and tracker extensions on or off, set patch order, add files (drop, picker, or the `Ironmon\Mods` folder), and use "Get it" links to the official pages. Mods are applied to a copy of the ROM when a seed is built. With no mods on, nothing changes for your current seeds.
- Attempt log: the "All games" chip no longer stays highlighted when a game is picked. Manual entries are checked (unknown game, bad numbers), and CSV export can't run spreadsheet formulas.
- One malformed line in the tracker's event file can no longer break the Attempt log.
- Stats and the stream overlay leave out attempts archived by "Reset attempts".
- Ruleset settings now come only from the verified module manifests (no second copy in the launcher). All recipes were checked to be identical to before.
- Portability: uses a portable `Ironmon\Java` if present; the backup falls back to `Launcher\data\backup` on PCs without OneDrive; `Play Ironmon.bat` finds Python itself.
- Decisions to revisit if you want: neon arcade is the default look; BizHawk's speed is reset to 100% at each launch (it had been stuck at 25%); BizHawk's menu bar is hidden (right-click the game for it); the tracker's colours follow the chosen palette.

## 2026-12-04
- All-in-one window: the launcher and the game (BizHawk + tracker) now live in one "Ironmon" window with Launcher and Game tabs. `--separate` keeps the old two-window mode.
- BizHawk is brought to the front when it opens on its own (it used to open behind the launcher).
- New attempts start from a blank save (the old save is kept as `.previous`), so Up+B+Select isn't needed.
- Death screenshot and seed log saved with each attempt; Run recap button; automatic OneDrive backup of the attempt log.
- Web log import checked: the web log had no attempts, so there was nothing to bring over.

## Earlier
- Launcher with generation, game and ruleset pickers for every GB/GBA mainline game; seeds built with the randomizer CLI; Ironmon Tracker profiles set up automatically.
- Automatic attempt log grouped by game and mode, with stats, filters, edit, manual add and CSV export.
- Gen 1/2 tracking script (lead, level, badges, location, deaths, J+K+Enter new seed).
