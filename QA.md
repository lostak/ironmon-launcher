# Ironmon app: live QA log

Testing the real all-in-one window on the owner's PC (Windows 11, 1366x768 screen, laptop). Read-only for launcher
code: bugs go to the launcher thread through the coordinator.

**Tools** (in `qa\`):
- `python qa\probe.py`: lists the Ironmon windows (host, Edge page, BizHawk, Lua Console, divider) with z-order,
  topmost, minimized, rect and owner, and checks these invariants:
  - BizHawk and its console are never topmost;
  - they hide when Ironmon is minimized;
  - any other app that covers Ironmon also covers them;
  - they stay inside the Ironmon window;
  - no stray windows.
- `python qa\probe.py shot NAME`: the same plus a full-desktop screenshot in `qa\shots\NAME.png`.
- `python qa\scenarios.py`: drives the scenarios (cover, minimize, move, resize, fullscreen) and logs pass/fail.

Status: **open**, **fixed** (retested), **can't repro**.

---

## Round 1 (2026-12-04, 01:10 onward)

### Q1. BizHawk floats above other apps, detached from the launcher: open (fix in progress)
Reported by the owner at 01:07 (his screenshot: the borderless game + tracker drawn over the Claude app).
- **Repro:** start a Gen 3 game in the Ironmon window, then click another app (here Claude) so it covers Ironmon.
- **Expected:** the game is covered along with the Ironmon window.
- **Actual:** the borderless BizHawk window stays drawn on top of the other app.
- The launcher thread confirmed it and is fixing it: `sync_stacking` / `winutil.pin_above` now keep the game directly
  above the host and never topmost. Retest pending: probe check "game covered when Ironmon is covered".

### Q2. If the Ironmon window dies, BizHawk is left borderless and floating, and the Edge page is left loose: open
Seen at 01:11 while the launcher was being restarted (`qa\shots\r1-nohost.png`).
- **Repro:** with a game docked, end the Ironmon process without its normal close (a crash, Task Manager, or
  `taskkill`).
- **Actual:**
  - BizHawk keeps its docked, borderless style at the old position (133,194 to 1247,651) and sits above the
    released Edge page. There's no title bar to move or close it.
  - The Edge page reappears as its own window ("Ironmon Launcher", 10,10 to 1290,798, so it runs 30 px below
    the screen bottom on a 768 px screen).
  - Nothing restores them until a new host adopts them.
- **Expected:** BizHawk isn't left in an unusable state. Either the next host start re-adopts both windows (check
  this), or BizHawk is only borderless while it's a child or owned window, so the system restores it with its owner.
- **Suggested fix:**
  - On startup, look for an EmuHawk window without a caption and either adopt it or restore its style
    (`WS_CAPTION | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX`).
  - Also catch unhandled exceptions in `host.py` with a `try/finally: release_all()`, so a Python crash restores
    the windows.

**Q2 update (01:13):** it happened again. During my resize scenario (01:13 to 01:14) the Ironmon host process ended
with no python process left and no log; I can't tell yet whether the resize crashed it or it was the launcher thread
restarting it. After it ended, BizHawk floated borderless over the Claude app at its old spot (`qa\shots\r1b-resize-small.png`,
the same picture as the owner's report), and the Edge page was loose again. A new host started at about 01:15 and
re-adopted both windows, so a restart recovers, but anything that kills the host still leaves Q1's symptom until
then. The resize test passed on the new host (r2).

### Q3. Resizing or other window tests can't run while the owner is using the PC: QA note, not a bug
At 01:16 the owner was typing in the Claude app while my scenarios ran. The scenarios bring Ironmon to the front and
send Ctrl+1/2/3, F11 and clicks, so they can steal his keystrokes (some typing landed in another box). Changed
`qa\scenarios.py`: it now refuses to start unless the PC has been idle for 3 minutes (`QA_IDLE`), and stops at once
if real keyboard or mouse input arrives mid-run. While he's active, only the passive `qa\watch.py` runs (checks
every 5 s, no window changes, failures logged with screenshots in `qa\shots\watch.log`).

### Round 1 results (scenarios r1, r1b, r2)
| Scenario | Result |
| --- | --- |
| Baseline (Game tab, Ironmon in front) | ok |
| Another app's window covers Ironmon | ok: the game is covered too (Q1's stacking fix works while the host is alive) |
| Minimize, restore | ok: game and console hide with the host and come back |
| Move 60,40 | ok: the game follows |
| Resize to 900x600 | ok on the new host (r2); failed in r1b only because the host was gone (Q2) |
| Maximize | ok |
| F11 fullscreen, Esc | ok (r1b ran while the host was gone, so retest) |
| Ctrl+1 / Ctrl+3 / Ctrl+2 tabs | ok (same caveat) |
| Click the game, then check that keys go to BizHawk | not confirmed: in both runs focus ended in another app (Lua Console in r1b with no host; Claude in r2 because the owner was typing). Retest when the PC is idle. |

---

## Round 2 (2026-12-04, 01:20 to 01:35), new build with the watchdog and a single tab bar

**Q1: fixed (retested).** On the new host (r3), cover, minimize/restore, move, resize to 900x600 and maximize all
pass: the game stays inside the Ironmon window, is never topmost, and goes under any app that covers Ironmon. The
passive watcher (`qa\shots\watch.log`, checks every 5 s since 01:17) has logged no floating since the new build.
F11/Esc, the Ctrl+1/2/3 tabs and "click the game, then keys reach BizHawk" are not retested yet: each run stopped
because the owner was using the PC.

**Q2: fixed for a host restart (retested).** The host restarted at 01:25:33 and the new one appeared at 01:25:44.
In between, the watcher's screenshot (`qa\shots\w-012533.png`) shows no borderless BizHawk over other apps, and the
new host re-docked it cleanly (`qa\shots\r2-restart.png`). I read `app/watchdog.py` and the re-adoption in
`host.adopt`; both look right. Not yet tested: a hard kill. The auto-mode safety check blocked my unattended kill
test (`qa\killtest.py`), so it needs the owner's OK or a launcher-thread run. Risk to check then: Task Manager's
**End task** on the "Python" app group ends the watchdog too, because it's a child of the host, and then nothing
restores BizHawk. The re-adoption on the next launch would still recover it.

### Q4. The Ironmon window extends 20 px under the taskbar on a 768 px screen: open (minor)
- **Seen:** the host rect is 68,26 to 1313,740 while the work area ends at 720 (taskbar). The bottom of the speed
  bar row is behind the taskbar (`qa\shots\r2-restart.png`).
- **Expected:** the first-run size and any restored size fit the work area (`winutil.fit_on_screen` already exists
  for BizHawk; use it for the host geometry too, or clamp it to `work_area`).

### Q5. state.json still holds attempt 2's seed while attempt 3 is running: open (check)
- `Launcher\data\state.json` has `emerald-kaizo: attempt 2, seed 11457609122865`, while `attempts.json`, the window
  title, the tracker and the Play tab all say attempt 3 (seed 188133633345540). Attempt 3 was rolled in-game
  (J+K+Enter), which seems not to update state.json. This matches PROGRESS.md "Next 4".
- **Risk:** "Continue" or the next "New attempt" may use the old seed or number. Not tested by clicking, so as not to
  touch the owner's run.
- Also: the Kaizo card says "3 attempts" but the Attempt log only lists #2 and #3 (#1 probably predates the log).
  Fine if intended; a "1 attempt before logging" note would explain it.

### Checked in the page (separate browser, no window driving)
- **Single tab bar** (Play · Game · Console · Attempt log · Stats · Mods · Help): present, Game underlined when active.
- **Log filter chips:** fixed. Clicking Emerald Kaizo, Gen 3 and All games each highlights only that chip.
- **Help tab and "?" links:** every `contexts[...]` and `openHelp(...)` key used in the page exists in
  docs/index.json; the Kaizo "?" opens the Kaizo rules page.
- **Window title:** `Emerald · Kaizo · Attempt 3 — Ironmon` (middle dots and an em dash with double spaces), and the
  game header shows the same.
- **Mods tab:** loads; "Ready" chip, Open Mods folder, Add mod…, Get it, Included, the BizHawk-open note. I updated
  docs/pages/mods.md to its real names (Apply earlier/later, Ready to turn on, Turn on, For, the drop box) and the
  three new labels (Stream, Automation, ROM hack).

## Round 3 (01:32 to 01:35), read-only while the owner plays
- **Q4: fixed (retested).** The new host is 10,5 to 1356,714, inside the 0,0 to 1366,720 work area (`qa\passive_checks.py`).
- **Q5: fixed (retested).** state.json now has emerald-kaizo attempt 3, seed 188133633345540, matching attempts.json (#3 Running).
- **Re-dock after the 01:32:36 restart:** the new host appeared at 01:32:46. No floating BizHawk in the gap
  (`qa\shots\w-013236.png`), and it re-docked with all checks ok.
- QA screenshots stay local: `/qa/shots/` is in .gitignore and was never committed. They show the owner's screen, so
  keep it that way.
- Paused at 01:33 on the coordinator's request (the owner is playing): no window driving, kill tests or restarts until
  he's done. Still to do: F11/Esc, the Ctrl+1/2/3 tabs, click the game and type, the speed buttons on the title
  screen and menus, and a hard kill of the host.

## Round 4 (01:55 onward), read-only while the owner plays: his two new reports

### Q6. Things aren't contained by their containers: open
the owner's report at 01:54. Captured the live window without touching it (`qa\hostshot.py`, PrintWindow), giving
`qa\shots\q6-host-red-skin.png` (red handheld-dex look, Game tab):
- **Tab bar:** the pixel-font labels have no padding or gaps. They render as one string,
  "PLAYGAMECONSOLEATTEMPT LOGSTATSMODSHELP", and the active tab's highlight is only as wide as its text.
- **Speed bar:** the same problem, "SPEED1/2X1X2X3X4X8XMAX".
- **Likely cause:** `host.py` builds these as `tk.Label(..., padx=9, pady=6)` with `image=pixfont.image(...)`
  (paint_tabs, paint_speed). Tk ignores a label's `-padx`/`-pady` when it shows an image. The earlier text labels
  had the padding.
- **Suggested fix:** pad in the layout (`lab.pack(ipadx=9, ipady=6)` or a frame with padding), or give
  `pixfont.image` a margin. Keep the 4 px `padx` between tabs.
- **Also in the same shot:**
  - The two red status dots sit on the screen bezel's top-left edge.
  - The title reads "EMERALD ·· KAIZO": the pixel font draws the middle dot of the double-spaced " · " as two
    dots, or the caption has two separators.
- **Pages:** in a separate browser at 1330x640, the 1346x650 dock size, no element spills on Play, Attempt log,
  Stats, Mods or Help. At 880x520 only the Attempt log table spills by 3 px (827 vs 824). To do after the play lock:
  Console tab, Launcher tab and every look (palette) at the docked size, plus the 900x600 window.

### Q7. More than one taskbar icon: open (cause found)
the owner's report: "clicking the launcher opens another icon on the taskbar".
- **Cause:** the window sets its own taskbar identity (`winutil.set_app_id("Ironmon.Launcher")`, host.py line 96),
  but neither shortcut carries that ID. I checked the `System.AppUserModel.ID` property, and it's empty on:
  - the pinned `...\User Pinned\TaskBar\Ironmon Launcher.lnk`;
  - `Desktop\Ironmon\Ironmon Launcher.lnk`.
  Windows treats the pinned icon (pythonw + script) and the running window (ID Ironmon.Launcher) as different
  apps, so it shows a second button.
- **Fix:** write `System.AppUserModel.ID = Ironmon.Launcher` into every launcher shortcut, both the pinned one and
  the desktop one, and wherever the installer or packaging creates shortcuts. Use IPropertyStore on the .lnk; the
  PowerShell route needs a small C# or COM helper. Then unpin and re-pin once. Also give the window an icon
  resource (`.ico`) so the button doesn't show Python's icon.
- **Now:** the probe counts the app's taskbar buttons (new check "one taskbar button (Q7)"). Right now there's
  exactly one, the host. BizHawk and the Edge page have none while docked.
- **After the play lock:** check startup. While the page is opening, Edge's `--app` window ("Ironmon Launcher -
  Profile 1 - Microsoft Edge") may get its own button for a moment before it's docked. Also check pop out game,
  where BizHawk getting its own button is expected.

**Q6/Q7 confirmed on the real screen** (`qa\shots\w-015719.png`, 01:57, the owner closing the app):
- The tab labels run together ("PLAYGAMECONSOLE...").
- The taskbar shows **two** Ironmon icons side by side: the pinned shortcut and the running window.

### Q8. The close prompt is a stock white Windows dialog over the themed app: open (minor)
- **Seen:** closing with a game running shows a standard `MessageBox` (#32770): "The game is still open. Close it
  too?", with Yes/No/Cancel (`qa\shots\w-015719.png`). It's bright white in the middle of the dark or red look.
- **Suggestion:** a themed in-app prompt (a Tk Toplevel in the current palette, owned by the host, centred, with
  the same three choices). Low priority: it works.

## Round 5 (02:26), new build: Original ruleset, rules quick-panel, keyword search

Scenarios `r5b` (all checks ok): baseline, cover, minimize/restore, move, resize to 900x600, maximize, F11 and Esc,
Ctrl+1/3/2 tabs, and the new rules quick-panel. No game was running, so click-and-type into BizHawk, the speed
buttons and "focus goes back to the game after Esc" were not testable this round.

- **Q6 fixed:** the tab labels are spaced (PLAY, GAME, CONSOLE, ... no longer run together), see `qa/shots/r5-host-now.png`.
- **Q7 fixed at runtime:** one taskbar button (pythonw 'Ironmon') in every probe this round. The startup flash test
  (`qa/startup_watch.py 25 --launch`) still needs a closed app to run.
- **Original:** the first ruleset card on the Play tab; `/api/rules?game=X&mode=original` answers 200 for emerald, ruby,
  firered, red and crystal. Cosmetic: the Gen 3 and Gen 1/2 Original wording differ (one rule vs three).
- **Quick-panel:** ` opens it (700x550, centred, has the keyboard), typing filters live ("potion" shows 6 of 46),
  Esc closes it, ` toggles it.

### Q9. The rules panel stays on top of other apps: open
- **Repro:** press ` to open the rules panel, then click another app (or Alt+Tab to it).
- **Seen:** the panel stays above the other app's window (`qa/shots/r5b-quickpanel-cover.png`: the QA cover window
  is in front of Ironmon, the panel is still drawn over it). Same class of bug as Q1.
- **Cause:** `host.py` open_rules sets `d.attributes("-topmost", True)` on the panel.
- **Fix:** don't make it topmost; own it by the Ironmon window and keep it above the game the way the game overlay is
  pinned (or close the panel when Ironmon loses the foreground).

### Q10. Search finds rules that aren't about the word: open (launcher matching)
- **Repro:** open the panel on Emerald Kaizo and type "potion".
- **Seen:** "Banned moves" and "Accidental kills in Kaizo" match (`r5b-quickpanel-cover.png`).
- **Cause:** not the keywords (tightened, see below): `rulebook.SYNONYMS` expands potion to "heal", matched as a
  substring, so "healing moves" and "no healing until you do" hit. Same for center, box, store.
- **Fix:** drop the broad synonyms now that every rule has its own keywords, or match whole words.

### Keyword search data (rules.json)
All 94 Gen 3 rules have a hidden `keywords` list (documented in modules/rulesets/INTEGRATION.md), kept to words each
rule really covers. With the launcher's current matching: "dead" gives Permadeath and Game over, "shop" gives No shops,
"gary" gives the two FireRed rival rules, "vanilla" gives the Original rule.

## Round 6 (02:28), with a game running (Emerald Kaizo attempt 3, continued by QA from the title screen)

`qa/game_checks.py g1`. Lead Follower turned on in Mods for the follower live check (Coverage was already on).

- **Speed buttons: ok.** 4X shows "Speed: 400%" in BizHawk (`qa/shots/g1-speed-button-4x.png`), 1X sets it back.
- **Q7: ok** with the game docked: one taskbar button.
- **Q8:** the close prompt is now a themed Tk dialog in host.py (`ask_close`); not clicked yet.
- **Launch focus (note):** right after launch the foreground window is BizHawk's hidden "Lua Console", until you
  click the game.
- **- / = speed keys:** no effect in g1. That may be my tooling: QA sent keys without scan codes, which BizHawk's
  DirectInput ignores. Fixed in `qa/scenarios.py`, to be re-run.

### Q11. With a game focused, the rules panel opens but never gets the keyboard: open (recheck on the new build)
- **Repro:** click the game, press `.
- **Seen:** the panel opens, but the foreground stays on BizHawk. Typing doesn't reach the search box, and Esc doesn't
  close the panel; it was still open after Esc (`qa/shots/g1-panel-esc-focus.png`). Without a game it works.

### Q12. Footer hint text runs under the Fullscreen button: open (minor, same family as Q6)
- **Seen:** "... right-click the game for BizHawk's menu · ke" is cut off and overlaps "Fullscreen" in the speed bar
  (`qa/shots/r6-game.png`), at 1346 px wide.

## Round 7 (02:33 to 02:37), new build (re-adopted the running BizHawk)

QA clicked "Keep game" on the themed close prompt (**Q8 fixed**: the prompt is themed, `qa/shots/prompt.png`), then
started the launcher again with `qa/startup_watch.py 25 --launch`. It re-adopted BizHawk and docked it, and all probe
checks passed. Then I ran `game_checks.py g3` and the full scenario set `r7b`, including click_game and the panel. All
checks were ok.

- **Q9 fixed:** the panel is gone when another app takes the foreground (`r7-quickpanel-cover.png`).
- **Q10 fixed:** "potion" gives 2 of 46 (No shops, No healing items outside battle) (`r7-quickpanel-search.png`).
- **Q11 fixed:** with the game focused, ` gives the panel the keyboard, and Esc closes it and hands the keyboard back
  to BizHawk. The = key then speeds up the game.
- **Keys into BizHawk: ok** once QA sends scan codes: = gives "Speed: 150%" and - goes back. Note: the speed bar keeps
  1X lit while BizHawk is at 150% (the hotkeys step 50/75/100/150/200, which aren't speed-bar buttons).
- **Speed buttons: ok.**
- **Mods "Download in a terminal": ok.** It opens Windows Terminal with the curl and hash-check command. QA closed it
  without pressing Enter, and nothing was downloaded. Minor: the window shows no "Press Enter to download, or close
  this window to cancel" line, just a cursor.
- **Lead Follower and Coverage:** both are installed and turned on (Settings.ini), and the Lua console shows
  "Extensions Loaded: Coverage, Launcher Bridge, Lead Follower" with no errors. **The on-screen check is blocked:**
  attempt 3 has no in-game save (the SaveRAM is blank; the title menu offers only NEW GAME), so there's no lead Pokemon
  in the overworld. QA didn't start a new game, because that would write starter and run events into attempt 3's log.
  See BLOCKED.md.
- **Focus after launch (re-adopt path):** the foreground was the hidden Edge page ("Ironmon Launcher", invisible), not
  the game, until the first click.

### Q7b. Startup flash: open (minor)
`startup_watch`: the Edge page shows its own taskbar button for about 1 s (4.4 s to 5.5 s after launch) before it
docks. BizHawk's and its Lua Console's buttons also show until they're re-adopted (expected on the re-adopt path).
Steady state is one button.

### Q12. Footer hint text: partly fixed
The text is shorter now, but at 1346 px wide "right-click: BizHawk" is still cut to "BizHawl", touching "Screenshot"
(`r7-quickpanel-search.png`). At 900 px the hints are dropped cleanly.

### Q13. Top bar overflows at 900x600: open (minor)
At 900x600 the right side of the top bar clips: "...llscre" (Game fullscreen) runs under the gear and the window edge
(`r7b-resize-small.png`).

## Round 8 (02:40 to 02:53), build with parallel runs

Restart: "Keep game", then relaunch with `startup_watch`. All probe checks are ok.

- **Q7b fixed:** no Edge taskbar flash. Steady one button 4.8 s after launch; only the already-open BizHawk and Lua
  Console showed until they were re-adopted.
- **Focus after re-adopt: fixed** (BizHawk has the foreground).
- **Q12 fixed:** the footer reads "Tab fast-fwd · -/= speed · right-click menu", with nothing cut (`r8-game.png`).
- **Q13 fixed:** at 900x600 the bar goes compact ("Pop out  Rules `  F11") with no clipping (`r8-900.png`).
- **Parallel runs:** a new "QA follower test" run of Emerald Kaizo (created via `/api/runs/new`, built and launched
  with `run`) shows as "EMERALD · KAIZO · QA FOLLOWER TEST · ATTEMPT 1" in the header and the window title. Main
  run stayed at attempt 3.
- **Coverage, live: ok.** With no party it shows "no Pokemon in your party yet". With the starter (Tauros: Shadow Ball
  plus three status moves) it shows "Cov: 2x 2, 1x 12, 0.5x 2, 0x 1 / Can't hit: NOR  Res: STE DAR", which is right
  for a Ghost move (`nq41.png`).
- **Lead Follower, live: works.** Tauros walks one tile behind and faces the way it walks (`nq45.png`, `nq46.png`).
  Two problems, in Q15 below.
- The QA run was archived afterwards and Lead Follower turned back off (Coverage stays on, as found). BizHawk is closed.

### Q14. After archiving the last-played run, the Play tab still offers to continue it: FIXED (02:55, `r9-play.png`: Last played is Emerald Kaizo attempt 3, Runs shows Main only)
- **Repro:** play an extra run, close BizHawk, archive the run (`/api/runs/archive`), then open the Play tab.
- **Seen:** "Last played: Emerald Kaizo · QA follower test, attempt 1" with Continue, and the Runs row still lists
  "QA follower test · #1" (`r8-after-archive.png`). state.json `last.run` is still the archived id.
- **Expected:** "Last played" falls back to the Main run, and the archived run leaves the Runs row.

### Q15. Lead Follower: stays visible in the start menu, and sometimes overlaps the player: FIXED in v1.1 (03:10, `q15-menu-open.png`, `q15-menu-closed.png`, `q15-walk.png`)
- **Seen:** with the start menu open, the follower is still drawn (`nq49.png`; the spec says it hides in the start
  menu). Right after opening the menu it was drawn half a tile low, over the player's head (`nq47.png`). Walking
  left it overlaps the player's back by about half a tile (`nq50.png`). It also draws over NPCs (cosmetic, expected
  for an overlay).

## Round 9 (03:00 to 03:11), Lead Follower v1.1 recheck in a new QA run
- Made the QA run "QA follower 2" (Emerald Kaizo), synced Lead Follower v1.1 with BizHawk closed, played the intro
  to the starter (Lombre) by injected keys. Main run untouched.
- **Start menu: fixed.** With the menu open the follower is gone (`q15-menu-open.png`); it comes back in place after
  closing (`q15-menu-closed.png`). No half-tile-low frame seen.
- **Draw order: fixed.** Walking left and right the player is drawn over the follower beside it; walking down the
  follower sits a tile above, not overlapping; walking up the follower is below and drawn in front, as it should be
  (`q15-walk.png`).
- Cleanup: BizHawk closed, run ra3dw archived, Lead Follower off, Coverage still on, Runs shows Main attempt 3 as current.

## Round 10 (06:00 to 06:15), full regression sweep across games and rulesets
Only `ROM\Emerald\Emerald.gba` exists, so Gen 1/2 games can't start (ROMs are never downloaded). Gen 1/2 was checked
through the Play tab (in a separate browser view of the launcher page, so no desktop windows were driven), the rules
API and the rulebook. QA runs made and archived: Red Original, Crystal Kaizo, Emerald Original, Super Kaizo, Doubles, Standard.

- **Original, Gen 1/2: ok.** Red Original shows "Needs ROM", Start is disabled, and both runs (Main, QA) are listed.
  Launching anyway gives "No Red ROM found. Put yours in ...\ROM\Red" (Crystal: same), and Last played stays Emerald Kaizo.
- **Original, Gen 3 (Emerald): ok.** The launched ROM is byte-identical to the clean ROM (sha1 match). Window checks
  (cover, minimize, move, resize, maximize, F11, Ctrl+1/2/3) and the rules panel pass; Esc hands the keyboard back to
  BizHawk; the speed keys and buttons work. The copy is named "... AutoRandomized.gba" though nothing is randomized (cosmetic).
- **Seeds: ok.** Emerald Standard and Kaizo Doubles seeds build and boot. Super Kaizo without the patch stops with
  "Missing the Smart AI patch (.ips) ...", a clear message.
- **Rules on every game and mode (11 games, 60 rulesets): API ok**, but see Q16 to Q18.
- **Fixed by QA (my file, modulesulesetsulesules.json):** Gen 3 Original had one rule while Gen 1/2 Original has
  the result and win condition; FireRed/LeafGreen had no Win condition rule in any mode. Added `orig.no_rules`,
  `orig.result`, `frlg.win`, and Original to the RSE win rules. verify.py passes; manifest rebuilt.
- QA scripts: the rules panel is no longer topmost (Q9 fix), so probe.py now finds it as an owned Tk window.

### Q16. The rules panel ignores `replaces`: contradictory rules shown together: FIXED (06:13, 0 replaced pairs or duplicate titles in all 60 rulesets)
- **Repro:** open the rules panel (or `/api/rules?game=emerald&mode=survival`).
- **Seen:** Survival shows Kaizo's "No healing items outside battle" and Survival's "heal outside gyms" rule that
  replaces it, plus two "Banned abilities". Doubles shows "One Pokemon at a time" next to the two-pivots rule that
  replaces it. Super Kaizo shows both banned-moves rules. Same on Ruby, Sapphire, FireRed, LeafGreen.
- **Expected:** a rule with `replaces: X` takes X's place (INTEGRATION.md says so). In `rulebook.rules()`, when a
  rule has `replaces`, drop `merged[r["replaces"]]` (or put the new rule in its slot).

### Q17. Gen 1/2 rules: duplicate titles and held items on Gen 1: FIXED (06:13; Gen 1 'Banned items' now says Gen 1 has no held items; search matches word starts)
- Gen 1 (Red/Blue/Yellow) shows "Banned items: Some held items are banned (see the game rules)" and "More banned
  items", but Gen 1 has no held items and no game rule lists any. Gen 2 shows "Banned items" and "More banned items"
  twice each (the generic one and the game's list). Gen 1/2 Kaizo and Survival show two "Accidental kills" rules
  (std.accidental_kills and kz.accidental_kill) with different text.
- Search noise: "red" (the Gen 2 final boss) matches 21 of 58 Red Survival rules, because search is substring
  (required, covered, transferred...). Gen 1/2 rules have no gym leader or Elite Four keywords ("lance", "whitney": 0 hits).

### Q18. Stats and Attempt log count archived QA runs and don't name parallel runs: FIXED (06:13, archived runs leave the totals; Runs panel)
- **Seen:** Stats "All games" counts 4 attempts, including the archived QA runs "QA follower test" (Tauros) and
  "QA follower 2" (Lombre), whose attempts are still "Running". The filter chips and "Every game and mode" show three
  identical "Emerald Kaizo" entries (Main, and the two archived runs). The Attempt log has the same three groups.
- **Expected:** archived runs leave the totals (or sit under a "show archived" switch), their open attempts end
  when the run is archived, and each run is labelled by its name ("Main run", ...).

### Q19. Archiving a run leaves the Play selection and the rules panel on the archived run's mode: FIXED (06:14, `s4-play.png`)
- **Repro:** launch a QA run of Emerald Standard, close BizHawk, archive it, open the Play tab.
- **Seen:** "Last played: Emerald Kaizo, attempt 3" is right, but the page selects Emerald Standard, Main shows
  `current: false` in /api/runs, and state.json `last` is `{emerald, standard, run: null}`, so the rules panel
  (which reads `last`) would show Standard rules.
- **Expected:** after archiving the last-played run, `last` falls back to the Main run (game, ruleset and run).

## Round 11 (06:12 to 06:16), polish build recheck
- **Stats Runs panel: ok.** Totals now count only active runs (2 attempts, Main). The Runs panel groups by game and
  mode, shows Main with Continue, "Show 8 archived runs" lists the QA runs with Restore. Restore brought "QA red
  original" back with Start; Start gave the red "Couldn't start. No Red ROM found ..." banner. Re-archived afterwards.
- **Play tab ROM folder link: ok.** Clicking `C:\Users\<you>\Ironmon\ROM\Red` opened that folder in Explorer.
- **Attempt log "open backup folder": ok.** Opened `OneDrive\Desktop\Ironmon\Attempt log backup`. Both Explorer windows closed again.
- **Emerald Kaizo Continue: ok.** From the real window's Play tab: same seed (RSE Kaizo AutoRandomized.gba), attempt
  stays 3, game docked, tracker shows Attempts 3 (`s4-continue.png`). Rules panel shows Emerald Kaizo; "heal" finds
  5 of 46 with word-start highlights; Esc gives the keyboard back to BizHawk (`s4-rules.png`). BizHawk closed afterwards.
- Gen 1/2 search still has no gym leader keywords ("whitney" 0 hits on Crystal Kaizo; "lance" 0 on Crystal). Minor.
- Nits: after a failed Start from the Stats Runs panel, the Play tab shows the Main selection, not the run that
  failed; the "Couldn't start" banner stays on the Attempt log tab until OK is pressed.
- Small: after Continue on Main at 06:15, /api/runs still gives Main `lastPlayed` 1796368838 (from before midnight); the Runs panel's date for Main would be stale.

## Round 12 (06:17 to 06:20), recheck of (a), (b) and boss-name search
- **(a) fixed.** Continue on Main at 06:18: /api/runs `lastPlayed` updates, and Stats > Runs shows "attempt 3 · Dec 4, 6:18 AM".
- **(b) fixed.** Start on a ROM-less run from Stats > Runs: the Play tab now selects that run (Red Original, "QA red
  original · #0") with the "Couldn't start" banner, and the banner clears when you switch tabs.
- Small: the first /api/close-bizhawk about 20 s after Continue returned `{"closed": false}` with BizHawk still
  running; a second call 3 s later closed it. Probably BizHawk still loading; noted only.
- **Gen 1/2 boss names: ok.** Crystal Kaizo: "whitney" and "lance" find "Gyms and bosses"; Red Kaizo: "brock" and
  "giovanni" find it; "roxanne" finds nothing on Red.
- **Gen 3 boss names (my file):** gym leaders, Elite Four and champions added. Family rules (win conditions) carry
  them as plain keywords; shared mode rules (no way out, gym TMs, 6-Pokemon leaders, boss setup, E4 rules, first-gym
  shopping) carry `keywords_by_game` so "brock" never finds a rule on Emerald. `tools	est_keywords.py`: 707
  searches, 0 failures. In the app, "sidney" finds the win condition, but leader names on shared rules (e.g.
  "roxanne" on Emerald) find nothing until the launcher's rulebook reads `keywords_by_game` (open, launcher).

## Round 13 (06:30 to 07:30), visual pass and rough-edge batch
- Visual pass (`qa\visual_pass.py`, every tab at 900x600, 1280x720 and maximized, top and bottom): Play, Console,
  Stats and Help look right at all three sizes; the header switches to a compact font under about 1100 px.
- **V1. Attempt log table squeezed at 900x600 (open, launcher UI).** With the page about 880 px wide the Game column
  gets 45 px and Notes 53 px while Started has 139 px, so "Emerald Kaizo" breaks letter by letter (Eme/ral/d/Kai/zo)
  and "Seed 188133633345540" wraps over four lines; each row is 121 px tall. Seen in the window and in a browser at
  880 px. Fix: give Game and Notes a min-width or nowrap, or hide empty columns (Starter, Furthest, Ended by) when narrow.
- **V2. Orphan KPI tile (nit).** Under about 1000 px, the six KPI tiles wrap 5 + 1 ("AVG RUN TIME" alone on the
  Attempt log, "TIME PLAYED" alone on Stats). A 3 + 3 grid would look tidier.
- **V3. Ctrl+number tab keys unreliable (needs a real keyboard check).** With injected keys (scan codes, Ironmon in
  front) Ctrl+1/3/5/7 switched correctly but Ctrl+2/4/6 landed on Stats/Console/Game, and a second shortcut right after
  a switch often did nothing. Clicking tabs always works. May be my injection; worth a 10-second check by hand.
- Rough-edge batch: `?tab=mods` loads the mods list (no "Loading mods..." hang). Attempt log "Deadliest Pokemon"
  says "Nothing has beaten you yet". Keyboard on Play: Tab reaches the nav and each card, arrows move within a row,
  Enter picks, focus stays on the picked card, dashed outline shown. Launch errors end cleanly ("... (any file name
  works)." / "... ROM\Emerald."). The page re-reads the theme on visibilitychange and focus, plus every 15 s.
- launcher.log: only one entry (02:05 mods sync). Bad requests are answered with raw Python messages and not logged,
  e.g. POST /api/mods/enable {"changes":"x"} -> "'str' object has no attribute 'items'" (nit). /api/rules with an
  unknown game says "Pick a game and ruleset first." (nit).
- Super Kaizo card shows "Needs patch" and "Unofficial" and the side panel names the Smart AI patch with its link.
  (The two badges are missing from the accessibility tree, a11y nit.) Log KPIs match Stats (2 attempts, 0 wins, 0 badges).
- modules\romtools\INTEGRATION.md: patcher.py note updated (asked by the coordinator).

## Round 14 (07:30 to 07:45), recheck of round 13 and New attempt in a QA run
- New attempt on a QA run (`QA swap test`, r472j), API launch with newSeed twice: attempt 1 then 2, each a new seed
  (49962094184335 vs 202990904871881, ROM bytes differ, PreviousAttempt kept), attempt 1 marked Reset in the log,
  per-run settings and seed logs written under Launcher\data, cached 60% source (`data\cache\Emerald 60 Source 025c284f.gba`) reused. OK.
- V2 FIXED: the six KPI tiles are 3 + 3 at 880 px.
- V1 PARTLY FIXED: the Attempt log table now keeps its width (Game 246 px) and scrolls sideways, so "Emerald Kaizo" no
  longer breaks. Rows are still 80 to 101 px tall because the seed in Notes (120 px wide) wraps over 3 lines. Fix: nowrap the seed.
- Unknown game on /api/rules: 404 "There's no game called 'zzz'." FIXED. Bad mods input: now logged to launcher.log with a
  friendly message, but the status is 500, not 400 (nit; the handler error is caught generically, not validated).
- a11y: cards have aria-labels now, but the Super Kaizo label leaves out "Needs patch" / "Unofficial", and labels have a
  double period ("...very limited healing.. 3 attempts.", "...mid-game pivot.. 60% level boost."). The Continue banner reads
  "Last played: , attempt 2." (the run name is missing from its label).
- V3: not rechecked yet (PC in use). host.py now reads Ctrl+1..7 in poll_keys.

## Round 15 (08:30), rules accuracy for every game and ruleset (the owner: "make sure the rules are accurate for whatever version you click on")
- Sources re-fetched today and byte-identical to the saved copies: ironmon.gg (the valiant-code rules gist), the
  UTDZac settings gist (game-specific rules + Kaizo Doubles), the Super Kaizo README, and Kentacohut's Gen 1 Kaizo pastebin.
- All 60 game x ruleset combos pulled from /api/rules and checked against them: right mode rules inherited
  (Standard 15, Ultimate 9, Kaizo 15, Survival 8 + 4 replacements + 2 Elite 4), right replacements (Survival
  heal/TM/move/ability rules, Doubles two pivots, Super Kaizo draining moves, FRLG Survival rival fights, FRLG Super Kaizo
  Sevii), right game rules per family (RSE dungeons and Kaizo extras on Ruby/Sapphire/Emerald, FRLG rival and Sevii rules,
  Emerald vs R/S win condition, Gen 1/2 rules). Numbers and wording spot-checked (BST caps, weight class, heal limit, PP Up,
  flutes, E4 rules). No wrong Gen 3 rule found.
- Fixed (mine): three titles read "Survival: weak Pokemon may visit Sevii", "Survival: rival fights", "Super Kaizo: early
  hidden items"; the Help pages strip the prefix, leaving a lower-case title. Capitalised, docs rebuilt.
- **R1. Rules panel ignores what you click (open, launcher).** The ` Rules panel reads state.json `last`, which only changes
  when a game is launched. Clicking LeafGreen Survival on Play and opening Rules still shows the last launched game
  (now LeafGreen Standard). It should follow the Play tab's current selection (or show both).
- **R2. Gen 1 Survival trapping rule (open, gen12).** g1.trapping_survival says "under 351 BST"; the gist says "351 BST or lower".
- R3 (gen12, judgment call): Kentacohut's Gen 1 Kaizo says the starter is always random with no favorites; the gen12 rules
  keep the favorites clause. The official gist only points to the pastebin "for more details".
- Main is now at attempt 9 and BizHawk is open on LeafGreen Standard (the owner playing); I left both alone.

## Round 16 (08:35 to 08:45), search keywords and API inputs (no BizHawk)
- Search battery through the launcher's own rulebook: 60 everyday words x every game and ruleset. Found misleading
  keywords in rules.json (mine) and fixed 18 rules: "fissure"/"sheer cold" found Banned moves (OHKO moves aren't banned),
  "wonder guard"/"speed boost" found Banned abilities, "rare candy"/"master ball" found Banned items, "x items" found
  Ultimate's banned items (only Leftovers, Soul Dew, Everstone), Let your friends grow had exp share words, weight class had
  evolution-stone words. Added the missing everyday words: flee/run away/smoke ball (held items), sleep/metronome/mimic
  (banned moves), evolve (let them grow), level boost (randomize), partner (doubles), Lucky Egg/Sacred Ash, the Survival
  ability list. verify.py and test_keywords.py pass (707 searches, 0 failures); docs rebuilt. Gen 1/2 keywords had none of these.
- **A1. /api/launch accepts an unknown game (open, launcher).** POST {"game":"zzz","ruleset":"kaizo"} answers 200
  {"started": true}; core.launch then fails in the job on catalog.GAME["zzz"] (KeyError, raw text). Check the game
  before starting the job and answer 400.
- A2 (nit, launcher): POST /api/runs/new without a ruleset answers 409 with the raw text "'ruleset'". /api/attempt {}
  says "Unknown game or ruleset: None None".
- OK: help page path traversal is 404; /api/open refuses folders outside Ironmon; /api/open-url refuses javascript: and
  file: links; bad JSON and missing fields on /api/launch and /api/reset-attempts give friendly 400s and are logged;
  unknown mod is 400; /api/selection rejects an unknown game.
- The launcher went down at 08:44, during this round (I expect the owner's restart for the new batch). BizHawk closed with it.

## Round 17 (11:45 to 13:00, the owner away), live backlog: popups, title bar, speed, controls, hotkeys, stats flows
- Housekeeping: modules/rulesets tools close every file (build 264 checks, verify, decode clean under
  -W error::ResourceWarning). romtools: Emerald Smart AI now knows both v1 and v2 builds (35 tests pass).
- **W1. White "Rewind started" screen on every Gen 3 launch (fixed by launcher, build 55a69aefca, recheck).** For about
  6 s after the docked EmuHawk appears, the whole client area was white with BizHawk's OSD "Rewind started" while PLAY
  stayed lit; then GAME and the boot screen. Frames 1 s apart: qa/shots/burst2-sheet.png.
- W2: the Lua Console shows for 15 to 54 ms parked at the screen's last pixel. Coordinator: not visible, closed.
- **T1. Title bar nit (fixed by launcher, recheck).** WM_NCHITTEST above the min/max/close buttons answered CLIENT, so the
  top edge couldn't resize there. Every other edge and corner answered correctly.
- PASS speed sync: with the game focused, = and - go 100>150>200>150>100, the bar shows "SPEED 150%" within 1 s, the
  2X and 1X buttons still click. Super Kaizo refuses cleanly without the Smart AI patch. No other window appeared in any launch.
- PASS Change controls: A>L lands in BizHawk's GBA A next launch; Rules>F2 updates the top bar and F2 opens the panel while
  ` no longer does; an A/B clash is refused ("A and B are both on the L key."); Reset deletes bindings.json; during key
  capture F11 and the Rules key don't fire. PASS F11 in/out, Esc, ` (UnboundLocalError gone); Ctrl+1..7 inconclusive
  (my tab detector read the same tab every time; needs a human look).
- **K1. Bottom bar keeps "Rules `" after Rules moves to F2 (open, launcher).** Only the top bar follows. qa/shots/bind-sheet.png.
- **K2. A launcher key that clashes with a BizHawk hotkey fires both (open, launcher).** Rules on F2 also ran Load State 2
  ("Unable to load QuickSave2.State"), even during capture. Mid-run that can load an old state. It's only a warning today.
- **F1. Focus (open, launcher).** After Alt+Tab or a title-bar click the launcher keeps the keyboard; WASD and -/= do
  nothing until the game is clicked. Nothing hands focus to BizHawk when the window activates.
- Sandbox flows (tests/sandbox, own port, nothing real touched): team kept at the end; /api/now lastEnded = the latest
  end; recap by id and as text read right ("Knocked out by Leader Roxanne's Geodude (Lv 15) at Rustboro Gym"); records per
  game/ruleset; all three charts follow profile and game filters; note saved and stamped "[0:20:00 · Rustboro Gym]";
  Custom presets save and delete (by name, the UI does that); Custom rules are empty with "Custom has no Ironmon rules".
  Nits: the API lists a preset id "user:<name>" but delete wants the bare name; the Stats caption says "Last big fight
  before the end" while the SVG title says "Last big fight beaten".
- Launcher suite on build 55a69aefca: 154 tests, 0 failing.
- **Process miss (mine).** The sweep's throwaway runs still wrote ~25 played entries and 232 s of play time into the
  real data. The launcher thread removed all 35 QA runs and restored the time. From now on live QA runs in a sandbox only.

## Round 18 (15:15), hotkey stripping, ROM folders and READMEs, F1 review (sandbox and read-only)
- Launcher suite on the latest build: 159 tests, 0 failing.
- PASS hotkey stripping. Running apply_to_bizhawk on a copy of the real BizHawk config.ini changes nothing more: the live
  config already has Frame Advance (F), Quick Load (P), Quick Save (I), Toggle read-only (Q), RA Confirm (X) and
  RA Cancel (Z) cleared. No bare letter or digit is left on any BizHawk hotkey, no BizHawk hotkey shares a launcher
  key, and a second pass changes nothing. Keys with modifiers and F-keys are kept.
- PASS ROM folders: all 11 folders under ROM\ and the OneDrive drop folder have a README. Every SHA-1 listed is in
  romtools' known_roms.json (21 dumps), and the owner's Emerald (f3ae0881) and LeafGreen Rev 1 (7862c67b) are listed.
  the owner's own notes are safe: a README without the launcher's mark is never rewritten.
- **D1. README patch line (open, launcher).** Every folder says "Patches the launcher asks for (e.g. for Crystal) go in
  this folder too", Emerald and Red included. Naming the patches each game needs would help: Emerald: Smart AI (Super
  Kaizo); FireRed/LeafGreen: Smart AI v1.0 or v1.1 to match the ROM, plus Faster FireRed Super Kaizo (v1.1 only);
  Crystal: pokecrystal(11)_pseudofluctuating.bps; none for Ruby, Sapphire or Gen 1.
- **D2. Drop folder and patches (open, launcher).** The OneDrive drop READMEs don't mention patches, and patches dropped
  there are never picked up: adopt_dropped_roms copies ROMs only, and romtools looks in Ironmon\ROM\<Game>. the owner would
  naturally drop the Smart AI .ips next to the ROM. Either copy patches over too, or say "patches go in Ironmon\ROM\<Game>".
- F1 code review (host.forward_focus): on FocusIn, on the Game tab, focus goes to BizHawk unless a mouse button is held
  over anything except the empty caption. Risk to check live: a quick click (released within the 60 ms delay) on Look ▾
  or another bar button finds no button held and hands focus to BizHawk anyway, which could close the menu.
  Live F1 pass still pending: the launcher isn't running and the owner was only 2 min idle, so no live use.
