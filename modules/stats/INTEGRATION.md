# Ironmon stats module: integration guide

Package `ironstats` (Python 3.10+, standard library only). It **reads** the launcher's attempts log and never
writes to it. It gives you:

1. a stats data API for a dashboard: best runs, death causes, killer trainers and Pokemon, per game and mode,
   streaks, personal-best timeline, time played;
2. an optional stream overlay: a local web page (127.0.0.1 only) showing the current run, attempt number and best,
   in the launcher's colours. Add it to OBS as a Browser Source.

```
modules/stats/
  ironstats/logdata.py    reads Launcher/data/attempts.json (+ state.json, ui_theme.json), applies the user's edits
  ironstats/compute.py    pure functions: summarize, dashboard, current, streaks, personal_bests
  ironstats/events.py     reads Launcher/data/events/{tracker,gb}.jsonl (read-only), grouped by attempt id
  ironstats/replay.py     run replays: one attempt as a timeline of moments
  ironstats/achievements.py  achievements worked out from the attempts log
  ironstats/server.py     Stats (data API object) and OverlayServer (HTTP)
  ironstats/overlay.html  the overlay page
  tests/                  python -m unittest discover -s tests
  docs/overlay-*.png      what the overlay looks like
```

## Using it from the launcher

```python
import sys; sys.path.insert(0, r"C:\Users\<you>\Ironmon\modules\stats")
import ironstats

stats = ironstats.Stats()                          # default paths: Launcher/data/attempts.json, state.json, ui_theme.json
stats.dashboard()                                  # all games
stats.dashboard(game="emerald", ruleset="kaizo")   # filters: game, ruleset, gen, profile ("emerald-kaizo"), since (unix time)
stats.current()                                    # the run on screen right now
stats.records(game="emerald", ruleset="kaizo")     # personal bests per game and ruleset (both optional)
stats.splits_card()                                # the Splits card: the run going now against your PB run, best
                                                   # splits, sum of best and median, badge by badge (game=, ruleset=)
stats.live_session()                               # the Session card: the launcher's stream session going now (or the
                                                   # last one ended) from Launcher/data/livesession.json, or None
stats.recap("emerald-kaizo#12")                    # end-of-run card; no id: the latest finished attempt
stats.chart_svg("deathsByLocation", game="emerald")  # an SVG bar chart (deathsByLocation | deathsByBadge | endedAfter)
stats.chart_svg("deathsByLocation", width=320)       # the same, laid out for a phone-sized panel
stats.achievements()                               # every achievement, unlocked or not, with progress
stats.replay("leafgreen-custom#1")                 # a run's timeline; no id: the latest attempt
# Stats(..., event_paths=[...], resolve_profile=attempts.resolve_profile) to point at other event logs or reuse
# the launcher's own profile matching (the default copies its rules: legacy "RSE Kaizo", "X run-abc" -> x@abc)

from ironstats import compute                      # pure functions over view()ed rows, for the launcher's own code
compute.new_pbs(rows, rec)                         # the records rec breaks, vs earlier attempts of its game+ruleset
compute.splits(rows, run)                          # badge splits: segments, best/median/PB run/sum of best per badge,
                                                   # and run's deltas against each (its own times never count)
compute.splits_table(rows)                         # splits() for every game and mode with a badge time (dashboard's "splits")
compute.live_session(rows, sess)                   # a stream session (start, end, breaks): its attempts, deaths, best,
                                                   # what ended the runs, new PBs, time played without the breaks
compute.add_note(rec["notes"], "Brock has Mega Punch", playtime=3725, location="Pewter Gym")
                                                   # -> notes + "
[1:02:05 · Pewter Gym] Brock has Mega Punch"
compute.parse_notes(rec["notes"])                  # [{"time": "1:02:05", "where": "Pewter Gym", "text": ...}]

srv = ironstats.OverlayServer(stats)               # port 47920 by default; port=0 picks a free one
url = srv.start()                                  # background thread; srv.stop() on exit
```

The log is re-read only when the file changes. It updates when the launcher calls `attempts.ingest()`, which
happens whenever its UI asks for attempts data. For an overlay that keeps up during play, either keep calling
`ingest()` every few seconds while a game is running, or push live values (below).

### Live values (optional)

The log only changes at tracker events. To show HP and the latest level on the overlay, post a small JSON
object whenever you have fresher data, e.g. from the Gen 3 bridge or the gen12 module's `state.json`:

```python
stats.set_live({"profile": "crystal-kaizo", "n": 12, "lead": "Quilava", "level": 17, "hp": 41, "maxHp": 52,
                "badges": 2, "location": "Ecruteak City"})
# or over HTTP: POST http://127.0.0.1:47920/api/live  (Content-Type: application/json)   DELETE /api/live to clear
```

Any key you leave out falls back to the log. `profile` picks which game+mode the overlay follows; otherwise it
follows `state.json`'s `last` (the game the launcher started last), then the most recently active running attempt.

## HTTP API (OverlayServer)

| route | returns |
|---|---|
| `GET /` | overlay page. Query: `layout=card` (default) or `bar` (one strip), `bg=transparent` (for OBS), `scale=1.5`, `next=0`, `pace=1` (the Pace line; off by default), `progress=0` (or `=badges`, `=level`), `recap=0`, `cheer=0` (or `=20` seconds, `=show`), `show=stream` (the Stream recap card), `show=pb`, `show=splits`, `show=live` (the Session card) |
| `GET /api/current` | `current()` below |
| `GET /api/session` | `compute.stream_session()`: the latest stretch of play (no break over 2 hours), for the Stream recap card; `null` with no attempts |
| `GET /api/livesession` | `{"state": "live" \| "over" \| "none", "session": compute.live_session()}`: the launcher's stream session going now, or the last one ended (the Session card, `?show=live`) |
| `GET /api/pbcard` | `compute.pb_card()`: the Personal bests card (`?show=pb`) for the game and mode the overlay follows (`compute.pick_run`), or `?game=` (`&ruleset=`); `?tag=` keeps only attempts with that tag (`compute.has_tag`). 400 for a value over 60 characters or a ruleset without a game |
| `GET /api/stats?game=&ruleset=&gen=&profile=&since=` | `dashboard()` below |
| `GET /api/achievements` | `achievements()` below |
| `GET /api/replay?id=` | `replay()` below; no id: the latest attempt; 404 for an unknown id |
| `GET /api/theme` | `{"css": {"--bg": ..., "--em": ...}, "t": ...}` from `ui_theme.json`, launcher defaults otherwise |
| `GET /api/records?game=&ruleset=` | `records()` below |
| `GET /api/recap?id=` | `recap()` below; 404 for an unknown id |
| `GET /api/chart/<name>.svg?game=&ruleset=&gen=&profile=&since=&w=` | bar chart; names `deathsByLocation`, `deathsByBadge`, `endedAfter`; `w` (260-1200, default 500) is the width; `title=0` leaves the title out of the picture (for a page that captions it) |
| `POST /api/live`, `DELETE /api/live` | set or clear live values (JSON content type required, so web pages can't post; body up to 64 KB) |

The server binds to 127.0.0.1 only and sends no CORS headers.

## Data shapes

A *brief* run, used everywhere: `{id, profile, game, gameName, ruleset, rulesetName, gen, n, status, starter, lead,
level, badges, furthest, location, playtime, trainers, killerTrainer, killerMon, cause, started, ended, seed,
milestones: [names], tags: [the player's own labels]}`. Status is `Running`, `Died`, `Won` or `Reset`, as in the
launcher. Tags are set in the launcher (Edit attempt, the Play tab, the Run over card).

`dashboard()`:
```
{filters, generated,
 overall: SUMMARY,                       # for the filtered rows
 byProfile: [{profile, game, gameName, ruleset, rulesetName, gen, ...SUMMARY}],   # one per game+mode
 byGame: [{game, gameName, attempts, wins, best}],
 options: [{profile, gameName, rulesetName, count}]}       # for filter dropdowns (always unfiltered)
```
SUMMARY:
```
attempts, deaths, wins, resets, running, winRate (wins / (wins + deaths), or null)
time: {playtime (in-game seconds, summed), wallClock (seconds attempts were open), avgRunPlaytime, longestRun}
best: [5 brief runs, furthest first]      # ranked by won, badges, big fights beaten, level, trainers beaten
mostBadges, highestLevel, avgDeathLevel
deathsByBadges: [count with 0 badges, 1, ... 8 or 16]
deathsByLevel: [{range: "10-19", count}]
causes, killerTrainers, killerPokemon, deathLocations, endedAfter (furthest big fight before dying),
milestonesBeaten (how many runs beat each gym/E4/boss), all [{name, count}], most first
starters: [{name, count, wins, bestBadges, bestLevel, finished, avgBadges, best}]   # most picked first (compute.starters); best = brief of its furthest run, avgBadges over deaths and wins (null until one)
bosses: [{name, group, won, lost, fights, runs, winRate, order, toughest}]   # one game only ([] for several); every big fight in the order you meet it (compute.bosses); lost = deaths to it
insights: {deaths, over, window: {recent, earlier}, trainers, pokemon, situations, causes, untagged, timeline, tips}   # one game only (null for several, or nothing over yet): what ends runs (compute.death_insights, below)
progress: {runs: [{id, n, status, badges, level, furthest, starter, started, pb, avgBadges, avgLevel}], total, cap, pbs, since}   # one game only (null for several, or nothing over yet); every died/won/reset attempt in the order played, the latest 60 (compute.progress); pb = further than every attempt before it; avg* = moving average over 5
streaks: {playDays {current, longest, total}, wins {current, longest}, firstBadge {current, longest},
          withoutWin {current, longest}, attemptsSinceBest}
personalBests: [brief runs that set a new record, oldest first]
perDay: [{name: "2026-12-04", count}]
```
Death causes use the cause the user picked in the launcher; deaths without one count as "Not recorded".
Killer Pokemon drop the "(Lv N)" suffix so the same species groups together.

`current()`:
```
{profile, attempt, run: brief (+ hp, maxHp when pushed), best: brief or null, isBest,
 totals: {attempts, wins, deaths}  (this game+mode),  today: {attempts, deaths, best}, generated}
```
`best` is null until some attempt has made progress (a badge, a big fight, a level or a trainer).
`current()` also has `newPbs` (the records the run on screen is breaking, live values included) and `lastEnded`
(`{id, n, status, ended}` of the latest run of that game and ruleset to end, still there after the next attempt starts).
`nextBoss` (compute.next_boss) is the running attempt's next big fight and your record against it in that game and
mode: `{label: "Badge 2" | "Elite Four" | "Champion", name, badge, won, lost, fights, winRate}`, or null.
`progress` (compute.overlay_progress) is the Progress chart cut down for the overlay: `{runs: [{n, status, badges, level,
pb, avgBadges, avgLevel}], total, cap, pbs, since, by}`, the latest 30 attempts of the run's game and mode that are
over (`total` counts them all), `by` `"badges"` once a quarter of those earned one (or won) and `"level"` before; null
until an attempt is over.
`milestone` (compute.milestone) is the latest big fight the running attempt beat, for the overlay's celebration:
`{id: "<attempt id>:<index>", name, group, label: "Badge 3" | "Elite Four" | "Champion" | "Rival" | "Boss", badge, t,
count, first, furthest, won, lost}`; `first`: no attempt of the game and mode (pb_group) beat that trainer before `t`;
`furthest`: the run has beaten more big fights than any earlier attempt; `won`/`lost`: the record like `nextBoss`'s.
Null with no run going or no big fight beaten yet.

### Custom setups

A Custom attempt carries `setup: {id, label}` (the launcher's customrules). `view()` then sets `group` to
`"<game>-custom:<setup id>"` and `rulesetName` to `"Custom · <label>"`, and everything counts per setup, never all
Custom runs together: `dashboard()` blocks and filter options (`profile` is the group), records and PBs (ruleset
`"custom:<setup id>"`), charts, `recap()` and `current()`. A setup's parallel runs count with it. Filters:
`profile="emerald-custom:<id>"` or `ruleset="custom:<id>"` for one setup, `ruleset="custom"` for all of them.
Rows without a setup stay grouped by profile.

### Personal bests: `records()`, `new_pbs()`

Per game and ruleset; parallel runs (`kaizo@4K2Q`) count toward their ruleset. Categories: `furthest` (won, then
badges, big fights, level, trainers), `badges`, `level`, `trainers`, `playtime` (longest run), `fastestWin`
(lowest play time among wins) and `split1` ... `split16`, the fastest to each badge ("Fastest to badge 3").
```
records(): [{game, gameName, ruleset, rulesetName, attempts,
             records: {cat: {label, value, text, attempt: brief, set, previous: {text, n} | null}}}]
new_pbs(): [{id, label, value, text, previous, previousText, previousAttempt}]   strictly better; [] for a first attempt
```
`set` is when the record was set (the moment the badge was earned for a split, else when the attempt ended);
`previous` is the record it beat. **Badge splits** come from the record's `splits`, which the launcher keeps
(`attempts.note_split`): `{"1": {"pt": in-game seconds, "t": unix time}, ...}`, a badge only when the count went up by
one. `compute.split_time(r, badge)` reads one. In `new_pbs()` and `pbs_between()` a split only counts against an
earlier time to the same badge (the first run to get there is "Most badges"), and only the deepest one is listed.

`current()["pace"]` (compute.pace) is the running attempt against those splits: `{badge, time, best, bestAttempt,
delta (seconds, minus is ahead), next: {badge, best, attempt} | null}`, `badge` null before the first badge or when
the run has no time for its latest one; null when the run is over or there's nothing to compare with.

### What ends my runs: `insights` (compute.death_insights)

One game's attempts (the Stats tab shows one game and mode at a time): `trainers` / `pokemon`: `[{name, count, share,
recent, earlier, kind ("boss" | "trainer" | "wild" | null), group ("Gym", "Elite 4", ... for a boss), lead, foe}]`, the
top 6, most first; `recent` / `earlier` count deaths among the latest 10 attempts that are over (died, won or reset) and
the 10 before them; `lead` / `foe` average your lead's level and the killer's ("Makuhita (Lv 24)") where both are
logged. `situations`: `[{id: boss | trainer | wild | early | outlevelled, label, count, of, recent, recentOf, earlier,
earlierOf}]` (out-levelled: the killer 5+ levels above your lead, out of deaths with both levels). `causes`: the causes
picked by hand (`Wild Pokemon`, which the launcher fills in itself, left out), `untagged`: deaths with none. `timeline`:
the latest 20 attempts that are over, oldest first, `{id, n, status, badges, kind, killer, mon}`. `tips`: at most 4
`{id, text, tone: warn | good | info, ended, place}`, each built only from those counts and levels (a thing has to
have happened 3 times): a trainer or Pokemon ending several recent runs (with your record and, when your lead was 3+
levels lower at those deaths, a nudge to arrive higher), runs ending before the first badge, something that stopped
ending runs, being out-levelled at most deaths, a place, and causes. `ended` is a name for the Attempt log's Ended by
filter, `place` a location for its search.

### Death recap: `recap()`

```
{id, attempt, status, headline ("Knocked out by Leader Brawly's Makuhita (Lv 24) at Dewford Gym"), ended,
 game, gameName, ruleset, rulesetName, profile, killer: {trainer, pokemon, cause}, location,
 team: [{name, level}]   (the record's "team" when the launcher stores one, else its lead), starter,
 badges, level, trainers, milestones, furthest, time: {playtime, playtimeText, wallClock, wallClockText},
 rank, of (this run's place among the game+ruleset's attempts), vsAverage: {level, playtime} (vs other deaths),
 newPbs, notes: parse_notes(), lines: [ready-to-show text lines]}
```

### Run notes

Notes stay in the attempt's own `notes` text (the launcher's log), one note a line. `add_note()` stamps a line with
the in-game time and place, `parse_notes()` reads them back; hand-typed lines without a stamp are kept as they are.

### Charts

`summarize()` (so every `dashboard()` block) has `charts`: `deathsByLocation`, `deathsByBadge` (0 up to the most badges
reached, named after the leader when one game is shown: "3 badges (after Wattson)") and `endedAfter` (last big
fight beaten), each `[{label, count}]`. `svgchart.bars(items, title)` draws one as SVG using the launcher's CSS
variables, so it can be inlined in the Stats tab.

### Deaths the log lost

`Stats.rows()` (so every call above) puts back deaths from the event logs: when the player picks Continue on the
Tracker's game-over screen the launcher sets the attempt Running again, and when the next attempt starts it becomes
Reset. If the events show a faint and the player didn't play on after Continue (30 in-game seconds), the row reads
`status: "Died"`, `ended` and `location` at the faint, and `statusFrom: "events"`. A status the user set by hand is
never changed. On the real log this put back 8 deaths (Emerald Kaizo #4-#7, LeafGreen Standard #2-#3, LeafGreen
Custom #2-#3). The launcher's own log keeps them as Reset until its Continue handling changes.

### Achievements: `achievements()`

Worked out from the attempts log every time (nothing is stored, and the user's edits count), so they are the same on
every PC and appear for past runs too. 26 of them in four categories: Attempts (1, 10, 50, 100, 500), Progress (badges
1/4/8 in one run, a win, a badge and a win in a Kaizo-style ruleset, a big fight, lead Lv 25/50, 10/30 trainers, a 1 h
and 3 h run), Personal (a new best after 10+ attempts at a game and ruleset, a run started 2-5 AM, a faint inside 5
minutes, a run note, 10 attempts in a day) and Variety (a Custom setup, 3 games, all three generations).
```
{unlocked, total, recent: [5 newest ITEMs],
 items: [{id, name, description, category, unlocked, unlockedAt, attempt: brief (the run that unlocked it),
          progress: {value, goal}}]}
```
`current()` has `newAchievements`: the ITEMs the run on screen unlocked (live values count). The overlay shows them
in gold under "New PB!" ("Unlocked On the Board · Giant Slayer") and flashes once for each.

### Run replays: `replay()`

One attempt as a timeline, from the trackers' event logs (`events/tracker.jsonl` for Gen 3, `events/gb.jsonl` for Gen
1/2) plus the log's milestones, notes and ending. An attempt with no events still gets one, from the log alone.
```
{id, attempt: brief, source: "events" | "log",
 moments: [{kind, t, playtime, progress (0..1 along the run), title, detail, badges, level, lead, location,
            + per kind: enemy, hp, maxHp (boss, close_call), killer, killerMon, screenshot (death: file name in data/runs)}],
 path:   [{location, from, to}]      every place in order, with play-time spans (rooms included)
 levels: [{playtime, level}]         the lead's level, for a sparkline
 summary: {badges, level, trainers, bosses, closeCalls, places, playtime, events}}
```
Kinds: `start`, `location` (first visit to a town, route, gym or cave; houses, marts, centres, labs and floors stay on
`path` only), `badge` ("Badge 3: Wattson"), `boss` (Gym, Elite 4, Rival, Boss fights won), `close_call` (won with the
lead at 15% HP or less), `level` (every 5 levels), `lead` (a new lead, or the starter), `evolved`, `caught`, `note`,
`continued`, `death` ("Fainted to Leader Brawly", "Fainted to a wild Bagon"), `won`, `reset`. Moments are in play-time
order with `start` first; plot them along `progress`. Status spam (the same place or level again) makes no moment.

## Look

The overlay uses the launcher's palette (`--bg`, `--panel`, `--ink`, `--mute`, `--line`, `--em`, `--em2`, `--gold`, `--red`)
and re-reads `ui_theme.json` every 10 seconds, so changing the look in the launcher changes the overlay too. The arcade
feel comes from a stepped border with an accent glow, faint scanlines, letter-spaced caps labels and monospace numbers.
Badge pips show 8 (or 16 for Gen 2, Kanto ones smaller). Tags: LIVE, NEW BEST (blinks), FAINTED, CHAMPION.
When the run breaks a record a "New PB!" line appears and the card flashes once per record. When a run ends the card
shows its recap for 25 seconds, even if the next attempt has already started (`?recap=40` changes the time, `?recap=0`
turns it off, `?recap=show` keeps the latest finished run's recap up so the card can be sized and placed in OBS).
A Custom run's title reads "<Game> Custom" with the setup's label on one cut-off line below it (on the card and the
recap), and its recap ranks it "for this custom setup".
While a run is going an "Up next" row (`nextBoss` from `/api/current`) names the next badge's leader, then the
Elite Four and the champion, with your record against them in this game and mode ("13–5 · 72%", coloured like
an HP bar) or "First time". It's left out with no run going, no boss left to name, or `?next=0`; the bar layout also
leaves it out when it would push the strip past the edge of the Browser Source.
Under the best line a **Progress** strip (`progress` from `/api/current`) draws those attempts as columns of how far each
got (gold and a dot for a new best, green a win, grey a reset, red a death), the run going now as an outlined column at the
right end (gold-edged while `isBest`), and the average of the last 5 as a line, with "Last 30 · 8 new bests · newest 3
runs ago" above it. 50 px tall and at most 18 px a column, so it reads at stream size. `?progress=0` leaves it out and
`?progress=badges` / `=level` picks the measure. The bar shows the latest 20 as a small strip with no caption and drops
it first (before Up next) when the strip would run past the edge. `?bg=transparent` clears the page's own background
as well as the body's, so only the card covers the game.
When the run beats a big fight (`milestone`), the card celebrates for 12 seconds after `t`: the badge or label in big
gold letters, who fell, and First time ever / Furthest ever / Record chips; Up next, Where and Progress step aside so
the card keeps its size, and the bar drops Progress, Up next, the Best line and then the chips when it runs out of room.
`?cheer=20` sets the seconds (120 at most), `?cheer=0` turns it off and `?cheer=show` keeps the latest one up (or a
made-up one from `nextBoss` marked Preview) to place the card in OBS.
The New PB line stops at two lines and an achievement line at one; when the card still runs past the bottom of its
Browser Source (`innerHeight`), `fitCard` leaves out Where, then the second PB line, then Progress's caption.
`?show=stream` shows the Stream recap card instead (`/api/session`, `compute.stream_session`): the attempts since the
last break over 2 hours (`STREAM_GAP`), every game: attempts, deaths (wins, if any), big fights won and the time
played, the best run, `pbs_between` and `firsts_between` over the stream, the two trainers that ended the most runs and
a Progress strip of the stream's attempts in its most played game and mode (new bests against every attempt before).
"This stream" while it's live, "Last stream" with the date and times after a 2-hour break.
`?show=pb` shows the Personal bests card instead (`/api/pbcard`, `compute.pb_card`; `&tag=`, `&game=`, `&ruleset=`
are passed on): the furthest and longest run, fastest win, fastest to each badge (`records()`), attempts, deaths or
wins, the day streak and attempts since the best. Records the run going now set by beating an earlier one (or that a
run over less than `PB_RECENT` = 5 minutes ago set) carry `new` and are gold with NEW; when one first shows up the
page pops a "New PB!" banner (the celebration's look) for `?cheer=` seconds and flashes the card (`cheer=show` keeps
it, made up and marked Preview with none). `newPbs` names the furthest run first (`PB_NEW_ORDER`) and leaves out most
badges, highest level and most trainers when the furthest run is among them. A card only (`layout=bar` is ignored);
`fitCard` keeps it in 560 x 440 by leaving out, in turn, the first of 16 badge times (the latest 8 stay), the splits'
caption, Fastest win, the banner's chips, its "was" line and the Longest row.
`?show=live` shows the Session card instead (`/api/livesession`, `Stats.live_session`, `compute.live_session`): the
launcher's stream session (Play tab, Start session; `Launcher/data/livesession.json`) going now, or the last one
ended. Its clock counts every second between fetches; attempts, deaths, wins (or big fights won) and best badges this
session, the best run, `pbs_between` and `firsts_between` over the session (an attempt going at the start counts as
the session's), what ended the runs (`_death_kind`: big fights, trainers, wild, not recorded) as a bar, the two
trainers or wild Pokemon that ended the most, the session's attempts as a strip, and the time played without the
breaks. On a break it says "Be right back" with the break's clock. A card only; `fitCard` leaves out the first-time
wins, Ended by, the bar's key and the strip, in turn.

## CLI

From modules/stats: `python -m ironstats serve [--port 47920]`, `python -m ironstats report [--game emerald]`,
`python -m ironstats current`. Each takes `--log`, `--state`, `--theme` to point at other files.

## Verified

46 tests (tests/test_ironstats.py, tests/test_runs_features.py, tests/test_replay_achievements.py): replays from Gen 3
and Gen 1/2 events and from the log alone, event-log reading (half-written lines, rewritten files), profile names,
every kind of achievement and newAchievements, the two new routes, deaths put back from events; personal bests, new-PB detection (ties, fastest
win, parallel runs, live values), recap card and lines, run notes, charts and badge names, SVG escaping, the new routes, Custom setups grouped apart;
log reading (edits applied like the launcher's `view()`, missing and half-written files), every stat on a
sample log, streaks and personal bests, filters, the current-run choice (state.json, live values), and the HTTP
server (all routes, theme merge, live push, plain-text POST refused, localhost only). The module also runs against
the real attempts.json and events/tracker.jsonl (read-only: 18 of the 21 logged attempts have events), and the overlay was checked in a browser (docs/overlay-card.png, docs/overlay-bar.png).
