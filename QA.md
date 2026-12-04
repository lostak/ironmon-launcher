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
