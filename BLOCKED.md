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
