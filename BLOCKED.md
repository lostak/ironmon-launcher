# Blocked steps (for the morning)

Steps skipped overnight because they need a decision or a permission. Nothing here is urgent.

## QA: hard-kill watchdog test (from "Test the Ironmon app for bugs")
- **What:** `python qa\killtest.py` force-ends the Ironmon window's process (`taskkill /F`), checks that
  `app\watchdog.py` gives BizHawk its title bar back and closes the loose Edge page, then starts the launcher again
  and checks that it re-docks BizHawk.
- **Why blocked:** auto mode's safety check refused to let me kill the app unattended, and you were playing.
- **To run it:** with no game you care about open, run the command below and read its output, or ask the QA thread
  to run it.
  ```powershell
  python C:\Users\<you>\Ironmon\qa\killtest.py morning
  ```
- **What to look for:** "after-kill problems: none" and all checks "ok" after the restart. Also try ending the
  "Python" app in Task Manager (End task): it probably ends the watchdog too, which would leave BizHawk
  borderless until the next launch re-docks it.

## Restart the launcher while a game is open (2026-12-04, 02:33)
Auto mode blocks me from ending the launcher process and from clicking its "Keep game" button, so I can't restart
onto a new build while BizHawk is open. Right now the "Close Ironmon?" prompt is on screen: click **Keep game**,
then start "Ironmon Launcher" again (it picks the running game back up). To let me do this myself next time, allow
`Stop-Process` for pythonw / ironmon_launcher.pyw in Claude Code's permission settings.

## QA: Lead Follower and Coverage on screen (DONE 02:53 in a separate QA run, see QA.md round 8)
- **What:** watch the lead Pokemon walk behind you (Lead Follower) and the Coverage line in the tracker's info box.
- **Why blocked:** both are installed and load without errors, but attempt 3 has no in-game save yet (the title
  screen offers only NEW GAME), so there's no lead Pokemon to show. Starting a new game for the test would write
  starter events into your attempt log.
- **To check:** next time you play past picking your starter, glance behind your character and at the tracker's info
  box. Or tell the QA thread it may start a throwaway game.

## Doc mentions of deleted launcher files in other modules (2026-12-04, 14:30)
- **What:** after the launcher deleted gb_tracker.lua, gbdata.json and patcher.py, four doc lines in other owners'
  modules still mention them:
  - `modules\mods\ironmods\library.py:728` docstring: "the gen12 bridge or the launcher's gb_tracker.lua" should become
    "the launcher's gen12 wrapper around the gen12 bridge".
  - `modules\mods\INTEGRATION.md:252`: drop "its fallback `patcher.py` path doesn't"; romtools is the only patcher.
  - `modules\mods\INTEGRATION.md:275`: drop "or `lua = GB_LUA`".
  - `modules\romtools\INTEGRATION.md:117`: `patcher.py` is gone; the launcher patches only through romtools.
- **Why blocked:** auto mode refused my edit to modules owned by other threads. These are comments only; nothing breaks.
- **To fix:** ask the mods and romtools threads to make these edits, or approve me doing it.

## 2026-12-04 — small fixes for other owners (found by the warnings sweep)
- Launcher\app\server.py:334 — `"...Details are in data\launcher.log."` has an invalid escape (`\l`); Python 3.14 warns (SyntaxWarning), a later Python will refuse it. Fix: double the backslash. Launcher owner.
- modules\rulesets\tools\zxsettings.py — opens zx_fields.json without closing it (ResourceWarning in -X dev). Fix: `with open(...) as f`. Rulesets owner.

## Mods: live recheck of Lead Follower 1.1 (start menu + player in front)
- **What:** check in BizHawk that the follower hides while the start menu is open and no longer covers your head or back (QA Q15).
- **Why blocked:** starting BizHawk from the mods thread was refused by the automatic permission check, so the check wasn't run. The fix is covered by 20 Lua tests against a mock game, not a live game.
- **To check:** turn Lead Follower on in the Mods tab, play a few steps, open the start menu, and walk down and left. Or let the QA thread recheck Q15 (it drives the launcher itself).

## 2026-12-04 11:15 (stats/gen12/trackerplus thread): restore 2 small Tracker files after my live check
My live check ran in a separate copy (C:\Users\<you>\IronmonLiveCheck), but the Tracker copy followed its
`ironmon_tracker\knownworkingdir.txt` back to the real `C:\Users\<you>\Ironmon\Ironmon-Tracker` and saved there
(fixed in the copy now). Auto mode blocked me from copying the originals back. Nothing in the launcher, attempts or
events changed; Settings.ini only got its keys reordered (same values).
- `Ironmon-Tracker\tracker_notes\LeafGreen Custom.tdat`: it now holds notes for the PREVIOUS LeafGreen Custom seed.
  The Tracker resets notes when the ROM hash differs, so the current run should be unaffected; the original was empty
  (no hash). Original: `C:\Users\<you>\IronmonLiveCheck\Ironmon-Tracker\tracker_notes\LeafGreen Custom.tdat`.
- `gachamon\LeafGreen Custom RecentGachaMons.gccg` (was 0 bytes), plus Tracker log files (errorlog, crashreport,
  network\Requests.json): originals are in the same place under the copy.
To restore all of them: copy each file from `C:\Users\<you>\IronmonLiveCheck\Ironmon-Tracker\...` back over the
matching file in `C:\Users\<you>\Ironmon\Ironmon-Tracker\...` while BizHawk is closed.

## 2026-12-07: Faster Ruby not placed in the Mods folder (mods thread)
Writing the generated "Faster Ruby (port of Faster Sapphire 1.0).ips" into C:\Users\<you>\Ironmon\Mods was refused by the permission check. the owner makes it himself (two commands, in modules/mods/docs/GAME_PARITY.md and the thread). The build itself is verified in a sandbox: patched ROM sha1 60a750c421ba11d5114e542df06c6987533fc8b7.
