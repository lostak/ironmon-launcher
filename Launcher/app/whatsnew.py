"""'What's new' card: shown once on the Play tab after an update or restart brings new things (the owner, 2026-12-04).

Each entry is one batch, newest first. The page asks for the entries the player hasn't seen (GET /api/whatsnew)
and marks them seen when the card is closed (POST /api/whatsnew/seen). A fresh install sees only the newest entry,
never the whole history. Add a new entry at the top of ENTRIES for each batch worth telling the player about:
plain words, what it does for them, and the tab where it lives.
"""
from . import core

ENTRIES = [
    {"id": "2026-12-27-stats-jumps", "title": "New since you last played", "items": [
        {"title": "Get around the Stats tab",
         "text": "The Stats tab has a row of its parts at the top: one press takes you to Bosses, What ends runs, "
                 "Personal bests, Splits or the stream overlay. The row stays in view while you scroll and shows "
                 "where you are.",
         "tab": "stats"},
    ]},
    {"id": "2026-12-18-stream-session", "title": "New since you last played", "items": [
        {"title": "Stream sessions",
         "text": "Press Start session on the Play tab when you go live: a clock, this session's attempts, deaths, wins "
                 "and best run, what ended your runs and who, and a break reminder every hour (or when you pick). Take "
                 "a break shows Be right back on stream. End session opens its recap, ready to copy, with VOD chapters "
                 "that start when you went live. For OBS: Stats tab, Stream overlay, Show session, Copy.",
         "tab": "play"},
    ]},
    {"id": "2026-12-18-splits", "title": "New since you last played", "items": [
        {"title": "Splits: every gym against your PB",
         "text": "LiveSplit-style splits for Ironmon. While you play, the scoreboard shows each badge's time, how far "
                 "ahead or behind your PB run (or best splits, sum of best, a median run) you are, and gold for a "
                 "segment faster than ever. The Stats tab's Splits panel shows your sum of best, the time there is to "
                 "gain and where your PB run loses the most. For OBS: Stats tab, Stream overlay, Show splits, Copy.",
         "tab": "play"},
    ]},
    {"id": "2026-12-15-pb-card", "title": "New since you last played", "items": [
        {"title": "Your PBs on stream",
         "text": "A Personal bests card for OBS: your furthest and longest run, fastest win and fastest time to each "
                 "badge, with \"New PB!\" popping in the moment your run beats one. Pick a tag for your race PBs. "
                 "Stats tab, Stream overlay: Show PBs, then Copy. Stream mode also writes pb.txt for a Text source.",
         "tab": "stats"},
    ]},
    {"id": "2026-12-15-tags", "title": "New since you last played", "items": [
        {"title": "Tag your runs",
         "text": "Label an attempt race, seed of the week, practice, bad seed or anything you like: on the Play tab "
                 "while it's going, on the Run over card, or in Edit. The Attempt log has a chip for each tag, so one "
                 "click shows every race you've run, with its own numbers, and Export CSV saves just those.",
         "tab": "log"},
    ]},
    {"id": "2026-12-15-restart-now", "title": "New since you last played", "items": [
        {"title": "Restart now",
         "text": "After Update now, a Restart now button starts the new version for you: the window closes and opens "
                 "again a few seconds later. No more closing the launcher and finding it again yourself. Before you "
                 "update, What's new in … under the note lists what the new version changes.",
         "tab": "log"},
    ]},
    {"id": "2026-12-15-safe-updates", "title": "New since you last played", "items": [
        {"title": "Safer updates",
         "text": "Update now shows a bar with how much is downloaded. If Windows won't let a file be replaced, "
                 "nothing is left half done: every file goes back as it was. And if a new version doesn't start on "
                 "your PC, the launcher goes back to the one you had by itself and skips that version.",
         "tab": "log"},
    ]},
    {"id": "2026-12-15-easier-to-read", "title": "New since you last played", "items": [
        {"title": "Easier to read, easier by keyboard",
         "text": "Every palette now keeps its text readable: the red buttons, red warnings and greyed-out notes are "
                 "a touch stronger, and Pocket grey is a proper light page. Tabbing through the launcher no longer "
                 "jumps back to the top when the page refreshes itself, and a note you're typing is kept.",
         "tab": "play"},
    ]},
    {"id": "2026-12-15-month-year-recap", "title": "New since you last played", "items": [
        {"title": "Your month and your year",
         "text": "The Day recap now has Month and Year: every attempt of the month or year at a glance, a column "
                 "for each day or month, your longest streak, busiest day, nemesis, best run, new PBs and the bosses "
                 "you beat for the first time. Until mid-January the Today strip has a Your 2026 button. Copy it "
                 "for a year-in-review post.",
         "tab": "play"},
    ]},
    {"id": "2026-12-15-add-a-rom", "title": "New since you last played", "items": [
        {"title": "Add a ROM",
         "text": "No more hunting for the right folder: Add a ROM\u2026 on the Play tab (or drag the file onto the "
                 "window) takes a ROM from anywhere, a zip included, checks it and puts a clean copy in its game's "
                 "folder. A file that won't work says why (another region, already patched or randomized, a hack, "
                 "damaged) and which versions do.",
         "tab": "play"},
    ]},
    {"id": "2026-12-15-vod-timestamps", "title": "New since you last played", "items": [
        {"title": "VOD timestamps",
         "text": "Uploading your stream to YouTube? VOD timestamps\u2026 in the Day recap writes the chapters for "
                 "you: every attempt and how it went, each badge and big fight, each death, timed from when you went "
                 "live. Copy, paste in the description, and viewers can jump straight to the good parts.",
         "tab": "play"},
    ]},
    {"id": "2026-12-15-ends-pace-overlay", "title": "New since you last played", "items": [
        {"title": "What ends my runs",
         "text": "A new panel on the Stats tab shows the trainers, Pokemon and situations (big fights, wild Pokemon, "
                 "before the first badge, out-levelled) that end your runs in each game and mode, how many of your "
                 "last 10 they ended, your last 20 attempts as a strip, and a few tips taken straight from your log, "
                 "like \"4 of your last 10 runs ended at Leader Brawly\". Click a name to see those runs.",
         "tab": "stats"},
        {"title": "Pace on stream",
         "text": "Turn on Pace in the Stream overlay panel and the overlay shows how far ahead or behind your fastest "
                 "time to each badge you are. Stream mode also writes it to pace.txt for an OBS Text source.",
         "tab": "stats"},
    ]},
    {"id": "2026-12-14-badge-splits", "title": "New since you last played", "items": [
        {"title": "Fastest to each badge",
         "text": "Personal bests on the Stats tab now keeps your quickest in-game time to every badge for each game "
                 "and mode, like speedrun splits, and marks any record you set this week in gold with what it "
                 "beat. Runs you've already played get their times too.", "tab": "stats"},
        {"title": "Pace while you play",
         "text": "When you earn a badge, the Play tab's scoreboard says how far ahead or behind your fastest time "
                 "to it you are, and the time to beat for the next one. Beating it is a New PB on the run card "
                 "and the stream overlay.", "tab": "play"},
    ]},
    {"id": "2026-12-14-restore-zip-randomizer", "title": "New since you last played", "items": [
        {"title": "Restore from a backup zip",
         "text": "New PC, or a fresh copy of the launcher? Backups\u2026 at the bottom of the Attempt log has Restore "
                 "from a backup zip\u2026: pick the zip Download a backup made and you see what's in it (how many "
                 "attempts, which games, your settings and saves) before anything changes. Untick what you don't "
                 "want, press Restore, and everything it writes over is kept so Undo it puts it all back.",
         "tab": "log"},
        {"title": "Clearer randomizer errors",
         "text": "When a seed can't be made, the message now says what went wrong and what to do (Java short of "
                 "memory, Java too old, a full disk, a file OneDrive or an antivirus is holding), with the technical "
                 "lines under Details. A PC that can't spare 4.5 GB for the randomizer now gets its seed with less, "
                 "and a randomizer that hangs is stopped after 10 minutes.", "tab": "play"},
    ]},
    {"id": "2026-12-14-setup-check-backups", "title": "New since you last played", "items": [
        {"title": "Setup check",
         "text": "Check setup\u2026 under the game picker looks at everything the launcher needs, any time: BizHawk, "
                 "the Tracker, the randomizer, Java, a ROM for each game and your backups. It says exactly what's "
                 "missing and how to fix it, finds a ROM sitting in the wrong folder and moves it for you, and "
                 "Copy report gives you the whole check as text for asking for help.", "tab": "play"},
        {"title": "Put your attempt log back, or take a backup with you",
         "text": "Backups\u2026 at the bottom of the Attempt log lists every copy of your log with its date and "
                 "number of attempts. Put back makes one your log again, and the log you had is kept so you can "
                 "undo it. Download a backup saves your log, settings and saves as one zip to keep somewhere else.",
         "tab": "log"},
    ]},
    {"id": "2026-12-14-stream-recap", "title": "New since you last played", "items": [
        {"title": "Stream recap",
         "text": "A second overlay card for the end of a stream: your attempts, deaths, the big fights you beat and "
                 "how long you played since your last break of 2 hours, your best run, new PBs and the bosses you "
                 "beat for the first time. Press Show the recap in the Stream overlay panel to see it, and copy its "
                 "address into a Browser Source in your ending scene. Make an OBS scene adds it too, hidden.",
         "tab": "stats"},
        {"title": "Big wins as text, and a card that always fits",
         "text": "Stream mode writes a big win to cheer.txt for an OBS Text source (\"Badge 3: Leader Wattson "
                 "defeated! First time ever\") for about 20 seconds. The overlay card no longer gets its bottom edge "
                 "cut off when a run sets several new PBs at once.", "tab": "stats"},
    ]},
    {"id": "2026-12-14-overlay-cheer", "title": "New since you last played", "items": [
        {"title": "Celebrate a big win on stream",
         "text": "When your run beats a gym leader, the Elite Four, the champion or a rival, the stream overlay "
                 "celebrates for a few seconds: the badge in big gold letters, who you beat, and \"First time ever\" "
                 "or \"Furthest ever\" when it's a first for you. Pick how long it shows (or Off) under Celebrate a "
                 "big win in the Stream overlay panel, and press Show a win to see it in the preview.", "tab": "stats"},
    ]},
    {"id": "2026-12-14-overlay-builder", "title": "New since you last played", "items": [
        {"title": "Set up the overlay with switches",
         "text": "The Stream overlay panel on the Stats tab now has switches for what the overlay shows: card or "
                 "bar, a transparent background, Up next, Progress (by badges or level), the size and the recap "
                 "card. A live preview shows the overlay as you change them, and Copy address gives you the address "
                 "for OBS, so you never edit it by hand. Make an OBS scene uses your picks too.", "tab": "stats"},
    ]},
    {"id": "2026-12-14-overlay-progress", "title": "New since you last played", "items": [
        {"title": "Progress on stream",
         "text": "The stream overlay card now shows your last 30 attempts as a small Progress chart under your best run: "
                 "new bests in gold, wins green, the run you're playing now as an outlined column at the end, and a "
                 "line for the average of your last 5. The bar layout shows a smaller strip when there's room. Add "
                 "&progress=0 to the overlay address to leave it out.", "tab": "stats"},
        {"title": "A clear background on stream",
         "text": "The overlay address with bg=transparent is now see-through all around the card, where it used to "
                 "leave a dark box over the game. Make an OBS scene again for a card tall enough for the new chart.",
         "tab": "stats"},
    ]},
    {"id": "2026-12-12-progress", "title": "New since you last played", "items": [
        {"title": "Progress chart",
         "text": "A Progress chart on the Stats tab: every attempt side by side, oldest on the left, as a column of "
                 "how far it got. New bests are gold, wins green, and a line shows the average of your last 5 so you "
                 "can see the trend between bests. Switch between badges and level, hover a column for the run, and "
                 "click it for its run card.", "tab": "stats"},
    ]},
    {"id": "2026-12-12-overlay-up-next", "title": "New since you last played", "items": [
        {"title": "Up next on stream",
         "text": "The stream overlay (card and bar) now shows who you fight next and your record against them, like "
                 "\"Leader Brawly 13\u20135 \u00b7 72%\", or \"First time\". It hides itself when no run is going. "
                 "Add &next=0 to the overlay address to leave it out, and stream mode writes it to next.txt for an "
                 "OBS Text source too.", "tab": "stats"},
        {"title": "Copy the OBS address",
         "text": "Each overlay address on the Stats tab has a Copy button, and Make an OBS scene now sizes the "
                 "overlay card so its last lines are no longer cut off.", "tab": "stats"},
    ]},
    {"id": "2026-12-12-boss-record", "title": "New since you last played", "items": [
        {"title": "Boss record",
         "text": "A Boss record panel on the Stats tab: your wins and losses against every gym leader, rival and "
                 "Elite Four member, in the order you meet them, with your toughest fight marked. Click a boss to "
                 "see the runs it ended.", "tab": "stats"},
        {"title": "Up next",
         "text": "While a run is going, the scoreboard on the Play tab shows who you fight next for a badge (then "
                 "the Elite Four) and your record against them, like \"Badge 3: Leader Wattson 5\u20134 \u00b7 56%\".",
         "tab": "play"},
    ]},
    {"id": "2026-12-12-day-recap", "title": "New since you last played", "items": [
        {"title": "Day recap",
         "text": "A Day recap button in the Today strip: the day's attempts, deaths and wins, time played, your best "
                 "run, any new personal best and the bosses you beat for the first time, what ended your runs and "
                 "the starters you picked. \u25c0 \u25b6 go to other days you played, and Copy gives you the recap "
                 "as text to paste in a chat.", "tab": "play"},
        {"title": "Stats and the log count the same runs",
         "text": "A starter, cause or trainer spelled in another case or with accents counts as one everywhere, so "
                 "clicking it always shows as many runs as the Stats tab says. The Stats tab also says how many "
                 "archived attempts it leaves out, with a link to them, and each Custom setup gets its own chip in "
                 "the Attempt log.", "tab": "stats"},
    ]},
    {"id": "2026-12-12-starter-filter", "title": "New since you last played", "items": [
        {"title": "See every run with one starter",
         "text": "Click a starter in the Attempt log, or in the Starters panel on the Stats tab, to see just the "
                 "runs that started with it. A \"Starter: Mudkip\" chip shows it's on; click its \u00d7 to stop. It "
                 "works with the search, the result buttons and Sort, and Export CSV saves just those runs.",
         "tab": "log"},
    ]},
    {"id": "2026-12-12-starters", "title": "New since you last played", "items": [
        {"title": "How your starters do",
         "text": "A Starters panel on the Stats tab: every starter you've picked, with its runs, wins, average "
                 "badges and its furthest run. A star marks the one your best run started with. Next to it, "
                 "Deaths by level shows the levels your runs end at.", "tab": "stats"},
        {"title": "Names stay whole on a wide window",
         "text": "On a wide window the attempt log no longer breaks a starter like \"Zigzagoo / n\" at the column "
                 "edge, or the start time as \"6:46 / AM\".", "tab": "log"},
    ]},
    {"id": "2026-12-12-sort", "title": "New since you last played", "items": [
        {"title": "Sort your attempt log",
         "text": "A Sort menu next to the Attempts heading: newest first, furthest first (a win, then badges, then "
                 "big fights beaten, then level), longest first, highest level or oldest first. Each game keeps "
                 "its own group and the launcher remembers your pick.", "tab": "log"},
        {"title": "The log fits a mid-size window",
         "text": "Between about 960 and 1280 px wide the attempt table no longer scrolls sideways or breaks names "
                 "mid-word: the Game column (already in each group's heading) makes room and a long cause wraps.",
         "tab": "log"},
    ]},
    {"id": "2026-12-12-narrow", "title": "New since you last played", "items": [
        {"title": "Tabs fit a narrow window",
         "text": "Make the window narrow and the tabs get a row of their own that slides sideways, keeping the one "
                 "you're on in view, with Stream mode up by the name. Help lists its pages above the page instead "
                 "of squeezing it into a thin column.", "tab": "help"},
        {"title": "Attempt log and Stats in a narrow window",
         "text": "Each attempt is a card: result and date on top, then starter, level, badges and time, how far it "
                 "got, what ended it, your notes, and Recap and Edit. On the Stats tab, Personal bests is one card "
                 "per game and the charts are drawn to fit, so nothing scrolls sideways.", "tab": "log"},
    ]},
    {"id": "2026-12-11-find", "title": "New since you last played", "items": [
        {"title": "Find attempts in your log",
         "text": "A search box on the Attempt log finds runs by Pokémon, trainer, place, note or seed (press / to "
                 "jump to it), with Died / Won / Reset / Playing buttons. Click a bar under What ends runs or "
                 "Deadliest trainers to see just the runs it ended. The numbers, charts and CSV export follow.",
         "tab": "log"},
    ]},
    {"id": "2026-12-11", "title": "New since you last played", "items": [
        {"title": "Your attempt log is safer",
         "text": "If the log file is ever damaged (a crash or power cut mid-save), the launcher keeps the damaged "
                 "file and puts back your latest backup, so your notes and causes aren't lost.", "tab": "log"},
        {"title": "Edits are checked",
         "text": "Editing an attempt with a value that can't be right (level 150, 12 badges in Emerald) now says "
                 "what's wrong instead of quietly ignoring it.", "tab": "log"},
    ]},
    {"id": "2026-12-07", "title": "New since you last played", "items": [
        {"title": "Pokédex tab",
         "text": "Every Pokémon, move and type for the game you're playing, read from your own ROM: stats, "
                 "abilities, evolutions, level-up and TM moves, type matchups, with links out to Bulbapedia, "
                 "Serebii and PokémonDB.", "tab": "dex"},
        {"title": "Ruby works",
         "text": "Ruby (and any zipped ROM) starts with the Tracker now. The launcher unzips ROMs itself and checks "
                 "the Tracker can read the game before BizHawk opens.", "tab": "play"},
        {"title": "No more popups",
         "text": "Messages and \"are you sure?\" questions show in a bar at the bottom of the window: click the "
                 "button again to go ahead.", "tab": "play"},
    ]},
    {"id": "2026-12-04-evening", "title": "New since you last played", "items": [
        {"title": "ROM hacks",
         "text": "Unbound, Radical Red, Emerald Rogue and other .gba hacks on the Play tab: put the hack's patch in "
                 "its folder under ROM\\Hacks and the launcher patches your own clean ROM. Played as they are (no "
                 "randomizer, no Tracker).", "tab": "play"},
        {"title": "Kaizo Ironmon+ variants",
         "text": "Kaizo Ironmon+ on Emerald, FireRed and LeafGreen, with a Variant picker in its card: Ironmon+ "
                 "Touring or Kaizo Ironmon-, per run.", "tab": "play"},
        {"title": "Deaths kept",
         "text": "Continue on the Tracker's game-over screen no longer turns a death into a reset in your log. Eight "
                 "earlier deaths that had become resets are back.", "tab": "log"},
        {"title": "Achievements",
         "text": "26 of them on the Stats tab, from First Steps to all three generations, with progress bars. Past "
                 "runs count, and a new one flashes gold the moment you earn it.", "tab": "stats"},
        {"title": "Run replays",
         "text": "Replay on any run's recap: the attempt as a timeline of places, badges, big fights, close calls "
                 "and how it ended.", "tab": "log"},
        {"title": "Favorites and nemesis",
         "text": "Pick your 3 favorites and your nemesis once on the Play tab (it checks the legendary rule). The "
                 "Rules panel shows them, for the starter pick in the lab.", "tab": "play"},
        {"title": "Mods at a glance",
         "text": "Under Start: which mods load with this game, in red if something clashes. The Mods tab suggests "
                 "the Recommended set when nothing is on, and shows a picture of each mod.", "tab": "mods"},
        {"title": "Share a replay",
         "text": "Share card under a run's Replay: a picture of the run's timeline, copied so you can paste it in a "
                 "chat, and saved with the run.", "tab": "log"},
        {"title": "When you play",
         "text": "A heatmap on the Stats tab of when you start attempts, by weekday and hour, with how they went.",
         "tab": "stats"},
        {"title": "Notes carry over",
         "text": "The notes from your last attempt show under the Note box when the next one starts, so what you "
                 "learned is still on screen.", "tab": "play"},
        {"title": "Friends leaderboard",
         "text": "Stats tab: copy your personal-best code, paste a friend's, and see who got furthest in each game "
                 "and ruleset. No account, no server: a code holds just your name and your bests.", "tab": "stats"},
        {"title": "OBS in one click",
         "text": "Make an OBS scene on the Stats tab, then Import it in OBS: BizHawk with the tracker, the overlay "
                 "card and your counters, already laid out.", "tab": "stats"},
        {"title": "Discord",
         "text": "Opt in on the Stats tab and your Discord profile shows the game, ruleset, attempt and badges you're "
                 "on. It needs a free Discord Application ID of your own (the panel says how).", "tab": "stats"},
        {"title": "No more surprise pauses",
         "text": "BizHawk had Frame Advance on F (next to D), which paused the game in one tap and looked like a "
                 "freeze. Single letter and number keys are off BizHawk's own shortcuts now. Original runs now log "
                 "your lead, places and timeline like every other mode."},
    ]},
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


def _never_played():
    """True when the attempt log has no attempt at all (a brand-new player, not one updating)."""
    try:
        from . import attempts
        return not (attempts.load().get("attempts") or {})
    except Exception:
        core.note_error("whatsnew._never_played")
        return False


def unseen():
    """The entries this player hasn't closed yet, newest first (a new install gets only the newest).

    A brand-new player (nothing logged yet) gets none: "New since you last played" means nothing before a first game,
    and it covered the Getting started card they need. Everything up to now counts as seen, so their first update
    shows only what's new after it."""
    seen = core.state().get("whatsnewSeen")
    if seen is None:
        if _never_played():
            mark_seen(ENTRIES[0]["id"])
            return []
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
