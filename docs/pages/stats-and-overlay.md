# Attempt log, stats and the stream overlay

## How attempts are logged

You don't need to write anything down while you play. The tracker reports your starter, your lead Pokemon and its level, your badges, your location, the trainers you beat and how the run ended. The app turns this into one record per attempt.

| Status | Meaning |
| --- | --- |
| **Running** | The attempt in progress. |
| **Died** | The run ended in a loss. The app records the trainer or wild Pokemon that ended it. |
| **Won** | You reached the win condition. |
| **Reset** | You started a new attempt before this one ended. |

Gym Leaders, the Elite Four, your rival and other bosses you beat are listed as milestones. The furthest one becomes the run's **Furthest** entry.

## Attempt log tab

- **Filters:** the chips at the top show one game and mode, or all of them. **Archived** shows attempts set aside with **Reset attempts**.
- **Summary:** total attempts, wins, best run, most badges, average level at death and average run time, plus a chart of deaths by badge count.
- **Recap:** a short written summary of an attempt, including the milestones and what ended it.
- **Edit** or **Add cause:** record why a run ended. The choices are Crit, Bad RNG / miss, Misplay, Status (sleep, para, burn, poison), Underleveled, Unknown moveset / ability, Wild Pokemon, Softlock / reset, or Other. You can also add notes, or correct a level, badge count, Pokemon or location the tracker got wrong. Your edits sit on top of the tracker's values, so clearing a field brings the tracker's value back.
- **Files:** the edit window shows the screenshot taken when the run ended and the seed log for that attempt.
- **Log an attempt by hand:** add a run you played without the app.
- **Find attempts:** the search box under the chips finds attempts by any word in them: starter or lead Pokémon, the trainer or Pokémon that ended the run, a boss you beat on the way, the place, the cause, your notes, the seed or the run's name. Every word has to match; `#12` means attempt 12 and `"two words"` must appear together. Press **/** to jump to the box and **Esc** to clear it. The **Any result / Died / Won / Reset / Playing** buttons next to it narrow it further.
- **Click a bar** under *What ends runs*, *Deadliest trainers* or *Deadliest Pokemon* to see only the runs it ended (click it again, or the chip's ×, to stop). The numbers, the charts and Export CSV all follow what's shown, and "3 of 48 attempts" says how much is hidden.
- **Click a starter** in the *Starter* column to see only the runs that started with it, as a **Starter: Mudkip ×** chip (click it again, or the chip's ×, to stop). It matches the starter itself, so unlike typing "mudkip" in the search box it doesn't also find a run a Mudkip ended. It works with the search, the result buttons, an *Ended by* chip and Sort, and Export CSV saves just those runs (`ironmon-attempts-starter-mudkip.csv`). A starter in the Stats tab's *Starters* panel does the same.
- **Tags:** your own labels on an attempt, like *race*, *seed of the week*, *practice* or *bad seed*. Add them in **Edit** (the *Tags* box, commas between, up to 8 per attempt, a click on a suggestion adds one), on the Play tab while a run is going, or on the Run over card when it ends (see *Today and the Day recap*). A row of **Tags** chips over the log lists the tags on the attempts shown with how many each is on; click one, or a tag in an attempt's *Notes* cell, to see only those attempts (again, or the chip itself, to stop). The numbers and charts follow, so tagging your race runs shows how your races go. It matches the whole tag in any case ("Race" and "race" are one tag), works with the search, the result buttons, a starter or *Ended by* chip and Sort, and Export CSV saves just those runs (`ironmon-attempts-tag-race.csv`, with a *tags* column). The search box finds tags too, and the run recap lists them.
- **Sort:** next to the *Attempts* heading. **Newest first** (the usual), **Furthest first** (a win, then badges, then big fights beaten, then level: the same order that picks your best run), **Longest first** (in-game time), **Highest level** or **Oldest first**. Each game and mode keeps its own group, and the choice is remembered.
- **Export CSV:** download the attempts as a spreadsheet. With a filter chip picked it saves just the attempts shown ("Export 24 shown"), and the file is named after the filter, for example `ironmon-attempts-emerald-kaizo.csv`. Besides the usual columns it lists the run's name, the big fights beaten and the in-game time as h:mm:ss.

### Backups

The attempt log is copied to `OneDrive\Desktop\Ironmon\Attempt log backup` about 20 seconds after each change, and a dated copy is kept for each of the last 30 days. The latest in-game save of every game goes there too, in `saves\`. With no OneDrive on this PC the copies go to `Launcher\data\backup` instead, and the line at the bottom of the log says "on this PC only". **Open backup folder** at the bottom of the log goes there.

**Backups…** next to it lists every copy of your log with its date and attempt count: **Put back** makes one your log again (the log as it was is kept, so you can undo it), **Download a backup (.zip)** saves everything as one zip to keep somewhere else, and **Restore from a backup zip…** brings such a zip back (on a new PC, say): it shows what's in it first, and what it writes over is kept so you can undo it. See [Getting the attempt log back](troubleshooting.md#getting-the-attempt-log-back) and [Moving to a new PC](troubleshooting.md#moving-to-a-new-pc-or-restoring-a-backup-zip).

## Today and the Day recap

The **Today** strip on the Play tab counts the time a game has been open today, this session and this week, and the attempts you started today. You can set one goal for the day ("Reach 3 badges", "Beat Roxanne", "Play 10 attempts"); it's ticked off from the attempt log on its own.

While a run is going, the strip also has a **Note** box (stamped with the in-game time and place) and **Tags** for that attempt: the tags you use most and a few to start with (*practice*, *on stream*, *race*, *seed of the week*, *new strat*) are one click each, **New tag** takes any other (press Enter), and a tag's × takes it off. The **Run over** card has the same Tags row, for a quick *bad seed* or *race* as the run ends. The Attempt log's Tags chips find them again.

**Day recap** opens a summary of the day: attempts, deaths and wins, the time played, your best run, any **New PB** you set (against your best before that day, per game and mode; the first day you play a mode sets none), the bosses you beat for the first time, what ended your runs and the starters you picked, plus today's goal. **◀** and **▶** go to the days you played before and after (with no attempts yet today it opens your last day of play). **Copy** puts it on the clipboard as plain text, ready to paste in a chat or under a stream:

```
Ironmon day recap · Sat, Dec 12
8 attempts (Emerald Kaizo 6, FireRed Standard 2) · 2h 14m played
7 deaths · 0 wins · 1 reset
Best: Emerald Kaizo #18 · Torchic · 5 badges · Leader Norman · Lv 44
New PB (Emerald Kaizo): furthest run 5 badges · Leader Norman · Lv 44 (was 4 badges · Leader Flannery · Lv 36)
First time beating: Leader Norman, Leader Brock
```

A day runs from midnight to midnight, so a session past midnight is split over two days. Archived attempts aren't counted.

### Stream sessions

The **Stream session** panel on the Play tab times a stream from the moment you go live to the moment you stop. Give it a title if you like ("Road to 4 badges"), pick a **break reminder** (every 30, 45, 60, 90 or 120 minutes of play, or off) and press **Start session**. While it's going the panel shows:

- the session's **clock** (time since you pressed Start), and four tiles: **attempts**, **deaths**, **wins** (or the big fights won before your first win) and the time **played** (breaks left out);
- your **best run** this session, any **New PB** it set, **what ended your runs** as a bar (big fights red, other trainers orange, wild Pokémon blue, deaths the log doesn't explain grey), who **ended** the most, and the session's attempts as a strip (gold: the session's best, outlined: the run going now).

An attempt you were already playing when you pressed Start counts as the session's. A run that goes on after End session counts as still going in its recap.

- **Take a break** when you step away: the clock keeps going but the time doesn't count as play, and the overlay's **Session card** says **Be right back** with the break's own clock. **I'm back** ends it.
- **Break reminder:** after the minutes you picked (counted from the start or your last break), a bar over every tab says it's time for a break, with **Take a break** and **Snooze 10 min**. Change or turn off the reminder from the panel any time.
- **Recap** shows the session so far; **End session** (click twice) ends it and opens its recap: the counts, time played and breaks, the best run, new PBs, first-time wins, what ended your runs and who, the session's attempts, and your past sessions (**◀** **▶** or click one). **Copy** gives it as text for a chat:

```
Ironmon session · Fri, Dec 18 · 19:02 to 21:40 (2h 38m, 2h 20m played, 2 breaks)
Road to 4 badges
14 attempts (Emerald Kaizo) · 11 deaths · 0 wins · 9 big fights won
Best: Emerald Kaizo #41 · Mudkip · 3 badges · Leader Wattson · Lv 28
New PB (Emerald Kaizo): furthest run 3 badges · Leader Wattson · Lv 28 (was 2 badges · Leader Brawly · Lv 22)
Deaths: Big fights 5, Trainers 4, Wild Pokemon 2
Ended by: Leader Wattson (3), Wild Geodude (2)
```

**VOD chapters…** in the recap writes the session's YouTube chapters (see [VOD timestamps](stats-and-overlay#vod-timestamps)) timed from when you pressed **Start session**, so they match your VOD without setting a time, up to when you pressed **End session**, with a **Break** and a **Back from the break** chapter for each break. A session with no attempts isn't kept. The sessions live in `data\livesession.json` (the last 200).

### Splits while you play

While a run is going, the scoreboard has **Splits** under Pace: every badge with the run's **segment** (in-game time from the badge before), its **time** to the badge and **+/−**, how far ahead (green, −) or behind (red, +) it is. A segment faster than any before is **gold**. The badge you're playing for now is highlighted with your time on it so far (red +time once you're past the comparison), and the badges after it show the time to beat. **Compare with** picks what you race: your **PB run** (the fastest of your runs to your most badges), your **best splits** (your fastest to each badge, like Pace), the **sum of best** segments, or a **median run** (a typical run: the median segment of each badge added up). The pick is remembered; click **Splits** to fold it away. The run's own times never count as something to beat. The overlay's **Splits card** shows the same on stream.

### Month and Year

**Month** and **Year** at the top of the Day recap zoom out to a whole month or year. On top of the day's counts they show the days you played, a column for each day (or month) with how many attempts you started (gold: your most badges that month or year; green: a win; click a column for that day's or month's recap), your **longest streak** of days in a row, your **busiest day** (click it to open that day), the big fights won and badges earned, your **nemesis** (the trainer who ended the most runs, once they've ended two), the best run, the best run of each game and mode, any **New PB** against your best before the month or year, the bosses you beat for the first time, what ended your runs and the starters you picked. **◀** and **▶** go to the months or years you played before and after, and **Copy** gives it as text:

```
Ironmon 2026 in review
147 attempts (Emerald Kaizo 115, FireRed Standard 32) over 47 days · 61h 15m played
131 deaths · 1 win · 15 resets · 140 big fights won
Best: FireRed Standard #28 · Mudkip · Won!
Longest streak: 3 days in a row (Wed, Apr 22 to Fri, Apr 24)
Busiest day: Mon, Dec 14 (6 attempts)
Nemesis: Leader Roxanne (25 runs ended)
```

From December 1 to January 15 the Today strip also has a **Your 2026** button that opens the year (in January, the year just over). Switching between Day, Month and Year stays near what you were looking at: the month of the day shown, or the last day or month you played in it. Time played counts the launcher's timer, which keeps the last 400 days.

### VOD timestamps

**VOD timestamps…** at the bottom of the Day recap writes chapters for your stream's video, ready to paste in the YouTube description: one for each attempt, titled with how it went, one for each big fight you won and one for each death.

```
0:00:00 Stream start
0:04:10 #41 Mudkip · 2 badges · died to Leader Wattson
0:18:40 #41 Badge 1: Leader Roxanne
0:33:00 #41 Badge 2: Leader Brawly (first time ever!)
0:51:20 #41 dies to Leader Wattson
0:53:00 #42 Torchic · reset
```

- **A stream** is everything you played with no break over 2 hours (like the Stream recap), so a stream past midnight is one stream. **◀** and **▶** go to the streams before and after.
- **Went live at:** the times count from when you went live. The launcher goes by when you turned on **Stream mode** (if that was within 3 hours before your first attempt), or else your first attempt's start. Set the time your stream really started and every chapter moves with it; it's remembered for that stream.
- **Fight chapters start:** the log knows when a big fight was won, not when it began, so a fight's chapter starts 1 minute before the win. Pick at the win, 30 seconds, or 2 or 3 minutes before.
- YouTube only makes chapters when the first is at 0:00, there are at least 3 and each is at least 10 seconds long. The list keeps to that: an attempt that lasted seconds gives its place to the next one, and things closer than 10 seconds share a line. A long stream is kept under YouTube's 5000 characters by leaving out the attempts that ended before a badge first, then the death lines (each attempt's own line still says how it ended); the dialog says what was left out.
- **Copy** puts the list on the clipboard. Archived attempts aren't counted.

While a run is going, the scoreboard on the Play tab shows **Up next**: the leader of the next badge (then, with every badge, the next Elite Four member or the champion this run hasn't beaten) and your record against them in this game and mode, such as **11–5 · 69%**, green from 50%, yellow from 25%, red under. "First time" means no run of yours has fought them yet. It updates every few seconds as you play.

Under it, **Pace** compares the run with your badge times: when you earn a badge it says how far **ahead** (green) or **behind** (red) you are of your fastest time to that badge in this game and mode ("▲ 3:22 ahead · Badge 3 at 0:32:20 · best 0:35:42 #22"), and the time to beat for the next one ("Badge 4 to beat: 0:53:57 #22"). It's in-game time, so pausing or a break between sessions doesn't count against you. Beating your fastest time to a badge shows as a **New PB** on the run card, the Day recap and the stream overlay (the furthest badge only, so one run doesn't fill the line with eight of them).

## Stats tab

- **Best runs:** your furthest attempts. A win ranks first, then the most badges, then the most big fights beaten, then level.
- **Streaks:** days played in a row, wins in a row, runs in a row that reached the first badge, and attempts since your best run, each with your record.
- **How far runs get:** of your finished runs (deaths and wins), the share that earned each badge, named by its Gym Leader, plus a last **Won the game** row once a run has every badge. The badge that stops the biggest share of the runs that reach it is marked as **your wall** (only once at least 3 runs have got that far). Badges only line up within one game, so with all games shown it uses your most played game and mode.
- **Progress:** every attempt that's over (a death, a reset or a win), oldest on the left, as a column of how far it got. A **gold** column (with a dot above it) is a new best: further than every attempt before it, the same order as Best runs. A win is green and a reset grey. The **blue line** is the average of your last 5 attempts, so you can see whether you're trending up even between new bests. **Badges** and **Level** switch what the columns measure; with no pick it shows badges once a quarter of your runs have earned one, and level before that (most early Kaizo runs end with no badge, where level says more). Hover a column for its attempt, starter, badges, furthest fight and level; click it for its run card. It shows the latest 60 attempts and says how long ago your last new best was. Like How far runs get, it's one game at a time (your most played with all games shown).
- **Boss record:** your wins and losses against every big fight (gym leaders, rivals, the Elite Four, the champion and the like), in the order you usually meet them, with a win-rate bar coloured like an HP bar. Every fight counts, so a rival you beat three times in one run counts three wins; a loss is a run that boss ended. **Your toughest fight** is the one with the lowest win rate (once you've fought it 3 times and lost to it at least once). Click a boss to open the Attempt log on the deaths it caused. Bosses differ by game, so with all games shown it uses your most played game and mode.
- **Recent form:** whether your latest finished runs (up to 10) get further than the ones before: average badges and level, side by side. When badges barely moved it goes by level instead. It shows after 6 finished runs of one game.
- **What ends my runs:** for one game and mode at a time (chips at the top pick another; your most played first):
  - **Tips** at the top, taken only from your own log: a trainer or Pokemon that ended several of your last 10 runs ("4 of your last 10 runs ended at Leader Brawly. Your record against them: 4–4"), and when your lead was clearly lower level at those deaths, the levels and a nudge to arrive higher; runs ending before the first badge, and where; something that used to end runs and has stopped (in green); being out-levelled at most deaths; a place where several runs ended; and deaths with no cause picked. A tip needs at least 3 of a thing, and there are at most 4. **See runs** opens the Attempt log on them.
  - **Trainers** and **Pokémon** that ended runs, most first, with a small tag for a gym leader, rival or Elite Four member (or *wild*). **All** counts every death; **Last 10** counts the deaths among your latest 10 attempts that are over, red when it's more than in the 10 before them and green when fewer. Click a name to see those runs in the Attempt log.
  - **Situations:** big fights, other trainers, wild Pokemon, before badge 1, and out-levelled (the Pokemon that ended the run was 5 or more levels above your lead, among deaths with both levels logged).
  - **Your last 20 attempts** as a strip, oldest first, coloured by what ended each (a big fight, a trainer, a wild Pokemon, a win, a reset), with the badges it earned. Click one for its run card. Under it, the last 10 against the 10 before.
- **Deaths by badges:** where runs tend to end.
- **Starters:** every starter you've picked, the most picked first: its runs, wins and average badges (deaths and wins only; a reset or a run still going doesn't count), and on the right its furthest run. A ★ marks the starter of your furthest run of all. The same starter counts once across games, so pick a game at the top to see one game alone. Click a starter to open the Attempt log on just its runs (in the game picked here, or every game).
- **Deaths by level:** how many runs ended in each band of 10 levels, and the average level at a death.
- **Personal bests:** your record in each category for every game and mode: furthest run, most badges, highest level, most trainers beaten, longest run and fastest win, each with the attempt that set it. Under each game, **Fastest to each badge** gives the quickest in-game time to badge 1, 2, 3 and on (B1 0:10:34 #20), counted from the start of the attempt, like splits in a speedrun. A record set in the last 7 days is gold with a **New** tag, and the record it beat is under it ("was Lv 32 #1"). Parallel runs of a game and mode share their records; each Custom setup has its own. Badge times are kept from the tracker's events, so runs played before this was added get theirs too, as long as their events are still on this PC.
- **Splits:** your badge times LiveSplit style, for one game and mode at a time (chips pick another). A **segment** is the in-game time from one badge to the next (badge 1: from the start), so a pause or a break never counts. At the top: your **sum of best** (the fastest segment of every badge added up: the best time that's possible from your own runs), your **fastest** to that badge, the time **to gain** between them, and your **PB run** (the fastest of your runs to your most badges). A tip names the segment your PB run loses the most time in ("Your PB run loses the most time on Badge 3 (Wattson): 30:12 from the badge before, against your best of 20:00 (#25)"). Two strips show your PB run and the sum of best segment by segment on one scale, gold where the segment is your best ever. Then a row per badge: its leader, **Make it** (of your runs that got the badge before, deaths and wins, how many earned this one), the **best segment** (gold), the **median** segment, your PB run's segment, the **fastest to** the badge and the sum of best up to it. Click a #number for that attempt's run card. On a phone each badge is a small card with the same numbers.
- **Runs:** every run you have going, grouped by game and mode, with its attempt number, when you last played it and a **Continue** button. **Show archived runs** lists the ones you archived, each with **Restore**.
- **Every game and mode:** attempts, wins and best run for each game and ruleset. Extra runs are listed by name ("Kaizo · Run 4K2Q").

The row under the filters jumps to a part of the page (**Best runs**, **Progress**, **Bosses**, **Personal bests**, **Overlay**...). It stays at the top while you scroll and lights the part you're at.

Use the filters at the top to look at one game, mode or run (each Custom setup has its own). The Stats tab counts the same attempts as the Attempt log: archived ones (**Reset attempts**, an archived run) leave the totals, and a line under the numbers says how many it leaves out, with a link to them under **Archived** on the Attempt log. A starter, a cause or a trainer typed in another case or with accents ("mudkip", "Flabébé") counts as one, the way the log's filters match it, so clicking one always shows as many runs as the panel says.

## Stream overlay

The overlay is a small web page that shows the current run, the attempt number and your best run. While a run is going it also shows **Up next**: the next gym leader (then the Elite Four and the champion) and your record against them, like "Leader Brawly 13–5 · 72%", or "First time". Under your best run, **Progress** shows your last 30 attempts of that game and mode as columns of how far each got, like the Progress chart on the Stats tab: gold for a new best, green for a win, grey for a reset, red for a death, an outlined column at the right end for the run you're playing now (gold-edged while it's your best), and a blue line for the average of your last 5. The caption says how many new bests you've set and how many runs ago the newest was, so viewers can see the grind paying off. It shows once an attempt is over. It's made for OBS and uses the palette you picked under **Look ▾**.

When the run beats a big fight (a gym leader, an Elite Four member, the champion or a rival), the card **celebrates** for a few seconds: the badge (or Elite Four, Champion, Rival) in big gold letters, who you beat, and what makes it special: **First time ever** when no attempt of this game and mode had beaten them before, **Furthest ever** when this run has now beaten more big fights than any run before it, and your record against them now. The card flashes, and Up next, Where and Progress step aside while it shows so the card stays the same size in OBS. On the bar it's one line after the attempt number. Nothing shows once the run is over: the recap card takes it from there.

1. On the **Stats** tab, click **Turn on the overlay**.
2. Pick what it shows with the switches next to the live preview: **Card** or **Bar**, a **transparent background**, **Up next**, **Pace** (off by default), **Progress** (and whether it counts badges or level), the **size**, how long the **recap card** stays up when a run ends, and how long the card **celebrates a big win** (or Off). The preview is the real overlay with your current run, and your picks are remembered. **Show a win** puts a celebration in the preview (your run's latest big win, or a made-up one marked Preview before your first gym), so you can see it without beating a gym; it never goes into the address.
3. Click **Copy address** and paste it into a **Browser Source** in OBS. The panel says what size to make the source, for example 560 × 440 for the card with every line showing. **Make an OBS scene** does this for you, with the card set up the way you picked.

You never need to type an address by hand, but these are the options the switches put in it:

| Option | Effect |
| --- | --- |
| `bg=transparent` | No background around the card, for laying over the game |
| `layout=bar` | One thin strip instead of a card |
| `scale=1.5` | Bigger text (any number) |
| `next=0` | No Up next row |
| `pace=1` | A **Pace** row: how far ahead (green) or behind (red) you are of your fastest time to the badge you just earned in this game and mode, or the time to beat for the next badge before there's one to compare. Off by default: Ironmon is about surviving, and not every streamer wants a clock on screen |
| `progress=0` | No Progress strip (`progress=level` or `progress=badges` picks what its columns measure; by default badges once a quarter of the runs drawn earned one, level before that) |
| `recap=0` | No recap card when a run ends (`recap=40` shows it for 40 seconds instead of 25) |
| `cheer=0` | No celebration when the run beats a big fight (`cheer=20` shows it for 20 seconds instead of 12; `cheer=show` keeps it up, to place the card in OBS) |
| `show=stream` | The **Stream recap** card instead of the run (see below) |
| `show=pb` | The **Personal bests** card instead of the run (see below); add `tag=race` for only the attempts with that tag, `game=emerald&ruleset=kaizo` for one game and mode instead of the one you're playing |
| `show=splits` | The **Splits** card instead of the run (see below); `vs=best`, `vs=sob` or `vs=median` compares with your best splits, the sum of best or a median run instead of your PB run; `game=` and `ruleset=` pin one game and mode |
| `show=live` | The **Session** card instead of the run (see below): the stream session you started on the Play tab |

Combine them with `&`, for example `http://127.0.0.1:47920/?bg=transparent&layout=bar`.

The card keeps to its 560 × 440 Browser Source with every line showing: a **New PB** line stops at two lines and an achievement line at one, and if a long line still doesn't fit (a Custom run's setup under the title, say) the card leaves out **Where**, then the second PB line, then Progress's caption, then Pace. Pace doesn't make the card any taller in OBS: with every line showing, it takes Where's place.

### Stream recap

A second card for the end of a stream (or a "last time" card at the start of the next one): **This stream** with your attempts, deaths, the big fights you beat and how long you played, your **best run**, any **New PB** you set, the bosses you beat for the **first time ever**, the trainers that ended the most runs, and the stream's attempts as a Progress strip. A stream is everything since your last break of 2 hours or more, so a stream past midnight is one stream. Once you've stopped for 2 hours it says **Last stream** with the date and times.

In the Stream overlay panel, **Show the recap** puts it in the preview, and its own address is under the overlay's, with a **Copy** button: add it as a second **Browser Source** (560 × 440, bigger with Size) in your ending scene. **Make an OBS scene** adds it to the Ironmon scene, hidden in the middle of the screen: tick it on when you wrap up.

### Personal bests card

A card of your records for a "my PBs" moment on stream: **Personal bests** for the game and mode you're playing, with your **furthest run**, your **longest run** (in-game time), your **fastest win** once you have one, your **fastest time to each badge**, and four numbers: attempts, deaths (or wins once you've won), your **day streak** (days played in a row) and attempts **since your best**. Each record says which attempt set it (#132).

When the run going now beats a record, a **New PB!** banner pops in at the top of the card with sparks: the record ("Furthest run 5 badges · Leader Norman"), what it beat ("was 4 badges · Leader Flannery (#39)") and the other records it set as chips, and the card flashes. The banner stays for as long as **Celebrate a big win** says (12 seconds by default; Off never shows it), then the records the run set stay gold with **NEW** until it's over (and for 5 minutes after). A first attempt of a game and mode never calls everything a new PB.

- **Only attempts tagged** (a tag from the Attempt log): your race PBs, your seed-of-the-week PBs. The run going now counts only if it has the tag.
- **PBs for**: the game you're playing (it follows you when you switch), or one game and mode you pick.

In the Stream overlay panel, **Show PBs** puts it in the preview (**Show a new PB** then shows the banner, marked Preview if your run hasn't set one), and its own address is under the Stream recap's with a **Copy** button: add it as another **Browser Source** (560 × 440, bigger with Size). With Gold, Silver or Crystal's 16 badges the card keeps the latest 8 badge times when space runs out, so it never grows past its Browser Source. **Make an OBS scene** adds it to the Ironmon scene, hidden at the top left.

### Splits card

Your splits on stream, LiveSplit style: a row for every badge of the game (Gold, Silver and Crystal show 8 at a time around the one you're playing for), each with its leader, the run's **segment**, its **time** to the badge and **+/−** against the comparison (green ahead, red behind), and a segment faster than you've ever done it in **gold**. The badge you're playing for now is highlighted with your time on it so far; the ones after it show the time to beat. Under the rows: your **sum of best** and the best segment of the badge you're playing for. With no run going (5 minutes after one ends) it shows your PB run's times and the best segment of each badge, and how much time there is to gain.

In the Stream overlay panel, **Show splits** puts it in the preview and **Splits compare with** picks your PB run (the default), your best splits, the sum of best or a median run. Its own address is under the Personal bests card's with a **Copy** button: add it as another **Browser Source** (560 × 440, bigger with Size). It follows the game and mode you play. **Make an OBS scene** adds it to the Ironmon scene, hidden at the top left.

### Session card

The stream session you started on the Play tab ([Stream sessions](stats-and-overlay#stream-sessions)) as a card: **This session** with its clock (counting every second), the title, attempts, deaths, wins (or big fights won) and best badges, your best run, any **New PB**, what ended your runs as a bar with its key, who ended the most, the bosses beaten for the first time ever, the session's attempts as a strip, and the time played, breaks and attempts an hour. On a break it says **On a break** and **Be right back** with the break's clock, so it works as your BRB scene. Once you end the session it shows that session's recap as **Last session**, for an ending scene, until you start the next one.

In the Stream overlay panel, **Show session** puts it in the preview, and its own address is under the Splits card's with a **Copy** button: add it as another **Browser Source** (560 × 440, bigger with Size). If a long title or many lines don't fit, it leaves out the first-time wins, then Ended by, then the bar's key, then the strip. **Make an OBS scene** adds it to the Ironmon scene, hidden at the top right.

### Text sources

Stream mode keeps a few one-line text files up to date in `data\stream\` for OBS **Text** sources ("Read from file"): `attempt.txt`, `deaths.txt`, `best.txt`, `run.txt`, `next.txt` (who's up next and your record), `pace.txt` ("Pace: 8:30 ahead at badge 2 (0:30:20, best 0:38:50) - badge 3 to beat: 1:03:23", empty with no run going) `cheer.txt`, which holds the celebration for about 20 seconds after a big win ("Badge 3: Leader Wattson defeated! First time ever, furthest ever") and is empty the rest of the time, and `pb.txt`, your furthest run in this game and mode ("PB: 5 badges, Leader Norman, Lv 38 (#132)"), or "NEW PB! Furthest run: 6 badges, Leader Winona, Lv 41 (was 5 badges, Leader Norman, Lv 38)" from the moment your run breaks a record until the next attempt starts, and `session.txt`, the stream session going now ("Session 1h 23m - 12 attempts, 9 deaths - Best: 3 badges", "On a break - ..." on a break, empty with no session). **Make an OBS scene** adds them as hidden Text sources.

The overlay only works on this PC, and only while it's turned on. Turn it off from the same panel. It updates whenever the tracker logs something, such as a level-up, a badge or a battle.
