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
