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
| `GET /` | overlay page. Query: `layout=card` (default) or `bar` (one strip), `bg=transparent` (for OBS), `scale=1.5` |
| `GET /api/current` | `current()` below |
| `GET /api/stats?game=&ruleset=&gen=&profile=&since=` | `dashboard()` below |
| `GET /api/theme` | `{"css": {"--bg": ..., "--em": ...}, "t": ...}` from `ui_theme.json`, launcher defaults otherwise |
| `POST /api/live`, `DELETE /api/live` | set or clear live values (JSON content type required, so web pages can't post; body up to 64 KB) |

The server binds to 127.0.0.1 only and sends no CORS headers.

## Data shapes

A *brief* run, used everywhere: `{id, profile, game, gameName, ruleset, rulesetName, gen, n, status, starter, lead,
level, badges, furthest, location, playtime, trainers, killerTrainer, killerMon, cause, started, ended, seed,
milestones: [names]}`. Status is `Running`, `Died`, `Won` or `Reset`, as in the launcher.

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
starters: [{name, count, wins, bestBadges, bestLevel}]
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

## Look

The overlay uses the launcher's palette (`--bg`, `--panel`, `--ink`, `--mute`, `--line`, `--em`, `--em2`, `--gold`, `--red`)
and re-reads `ui_theme.json` every 10 seconds, so changing the look in the launcher changes the overlay too. The arcade
feel comes from a stepped border with an accent glow, faint scanlines, letter-spaced caps labels and monospace numbers.
Badge pips show 8 (or 16 for Gen 2, Kanto ones smaller). Tags: LIVE, NEW BEST (blinks), FAINTED, CHAMPION.

## CLI

From modules/stats: `python -m ironstats serve [--port 47920]`, `python -m ironstats report [--game emerald]`,
`python -m ironstats current`. Each takes `--log`, `--state`, `--theme` to point at other files.

## Verified

12 tests: log reading (edits applied like the launcher's `view()`, missing and half-written files), every stat on a
sample log, streaks and personal bests, filters, the current-run choice (state.json, live values), and the HTTP
server (all routes, theme merge, live push, plain-text POST refused, localhost only). The module also runs against
the real attempts.json, and the overlay was checked in a browser (docs/overlay-card.png, docs/overlay-bar.png).
