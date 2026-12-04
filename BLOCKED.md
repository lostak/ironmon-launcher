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
