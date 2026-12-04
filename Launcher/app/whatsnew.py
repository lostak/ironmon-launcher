"""'What's new' card: shown once on the Play tab after an update or restart brings new things (the owner, 2026-12-04).

Each entry is one batch, newest first. The page asks for the entries the player hasn't seen (GET /api/whatsnew)
and marks them seen when the card is closed (POST /api/whatsnew/seen). A fresh install sees only the newest entry,
never the whole history. Add a new entry at the top of ENTRIES for each batch worth telling the player about:
plain words, what it does for them, and the tab where it lives.
"""
from . import core

ENTRIES = [
    {"id": "2026-12-04-night", "title": "New since you last played", "items": [
        {"title": "A recap when a run ends",
         "text": "What ended it, your team, badges, time, your notes and any new personal best. It opens once by "
                 "itself; every attempt in the log has a Recap button too.", "tab": "log"},
        {"title": "Personal bests and charts",
         "text": "Your best runs sit under the Play scoreboard. The Stats tab has the full table and charts of where "
                 "runs end: by place, by badge, and the last big fight.", "tab": "stats"},
        {"title": "Today: play time and a daily goal",
         "text": "Time played today, this session and this week, attempts today, and a goal (beat a leader, reach N "
                 "badges, play N attempts) that ticks itself off. There's a Note box for the current run too.",
         "tab": "play"},
        {"title": "Share a seed",
         "text": "Share… beside the runs list. A code gives a friend the same rules; a seed file gives them your exact "
                 "seed, rebuilt on their own ROM, so no ROM is ever shared.", "tab": "play"},
        {"title": "Stream mode",
         "text": "One button at the top right: the OBS overlay starts, folder paths are hidden, and text files for "
                 "attempts, deaths and best are kept for OBS.", "tab": "stats"},
        {"title": "Mod presets",
         "text": "One click on the Mods tab turns on a ready-made set: Fast start, Know your lead, Battle math, Just "
                 "for fun or Streaming. Anything not downloaded yet gets a download button.", "tab": "mods"},
        {"title": "Custom runs keep their setup",
         "text": "A Custom run keeps the picks it started with, and its attempts and stats are grouped by that setup. "
                 "A different setup is a new run.", "tab": "play"},
        {"title": "Quieter and safer",
         "text": "Nothing pops up when a game starts: the Game tab shows LOADING until the game is drawing, then it "
                 "appears in its frame. BizHawk's Lua Console and on-screen messages never show. A nightly "
                 "snapshot of your log, settings and saves goes to "
                 "the OneDrive backup folder. The F11 and Rules keys work again from the first second. The top bar "
                 "is just the lens, the lights and IRONMON now."},
    ]},
]


def unseen():
    """The entries this player hasn't closed yet, newest first (a new install gets only the newest)."""
    seen = core.state().get("whatsnewSeen")
    if seen is None:
        return ENTRIES[:1]
    out = []
    for e in ENTRIES:
        if e["id"] == seen:
            break
        out.append(e)
    return out


def mark_seen(entry_id=None):
    s = core.state()
    s["whatsnewSeen"] = entry_id if any(e["id"] == entry_id for e in ENTRIES) else ENTRIES[0]["id"]
    core.save_state(s)
    return {"seen": s["whatsnewSeen"]}
