# Ironmon help: guide for the Help tab

The user guide for the Ironmon app is Markdown pages plus an index the launcher can render in a Help tab. Nothing here runs at play time, and nothing is downloaded.

```
docs/
  index.json          sections, pages, headings, search keywords and context links
  pages/*.md          the pages (rules-*.md are generated)
  build_docs.py       regenerates the rules pages and index.json, and checks every link
```

## Pages

| Section | Page | Notes |
| --- | --- | --- |
| Basics | getting-started, readiness, controls, speed-and-fullscreen | Hand-written from the launcher code |
| Rulesets | rules-overview, rules-standard ... rules-doubles | Generated from `modules\rulesets` and `modules\gen12` (manifests and rule files) |
| Log, stats and mods | stats-and-overlay, mods | All pages are `ready` (mods went final on 2026-12-04) |
| Troubleshooting | troubleshooting | |

## Rebuilding

```
python docs\build_docs.py
```

Run it from `C:\Users\<you>\Ironmon` after a module's rules or manifest change, or after editing a page. It rewrites the `rules-*.md` pages and `index.json`, checks every link between pages and every context target, and exits 1 if one is broken. Don't hand-edit `rules-*.md`: change the module's `rules\rules.json` or the script instead.

## index.json

```json
{
  "schema": 1,
  "title": "Ironmon help",
  "start": "getting-started",
  "sections": [{"id": "basics", "title": "Basics", "pages": ["getting-started", "readiness", ...]}, ...],
  "pages": {
    "readiness": {
      "title": "What the readiness messages mean",
      "section": "basics",
      "file": "pages/readiness.md",
      "summary": "First paragraph, for search results and tooltips.",
      "keywords": ["ready", "missing", "rom", ...],
      "headings": [{"id": "the-rom", "title": "The ROM", "level": 2}, ...],
      "status": "ready"
    }
  },
  "contexts": {"play.rom": "readiness#the-rom", "error.bizhawk_running": "troubleshooting#bizhawk-is-open", ...}
}
```

- **sections** give the sidebar order.
- **status** is `ready` or `preview`. Show a "Coming soon" badge for `preview`.
- **headings** are `##` and `###` headings. `id` is the GitHub-style anchor: lowercase, punctuation removed, spaces turned into `-`, so doubled `-` can appear. Use them for an in-page contents list and for `#anchor` links.
- **contexts** map places in the app to a page or `page#anchor`. Use them for "?" buttons and error banners. They include:
  - every readiness state (`readiness.state.missing`) and item kind (`readiness.item.java`, `readiness.item.patch` for any `patch:*` id, `readiness.item.settings` for any `settings:*` id);
  - launch errors (`error.bizhawk_running`, `error.randomizer_failed`, `error.wrong_rom`, `error.wrong_patch`, `error.java`);
  - Game tab controls (`game.speed`, `game.fullscreen`, `game.tracker_toggle`, `game.not_responding`, `game.tracker_missing`);
  - `ruleset.<mode>` for each ruleset card.
  - `ruleset.<mode>.<game id>` for that game's **Game notes** on the ruleset page (win condition, places and
    trainers only that game has). Prefer it when a game is selected, so the player sees their game's notes.

## Rendering

The pages use a small Markdown subset: `#`/`##`/`###` headings, paragraphs, `**bold**`, `*italic*`, `` `code` ``, links, `-` lists, `1.` lists, pipe tables (header row plus `| --- |`) and `>` notes.

- **Links between pages** look like `readiness.md` or `readiness.md#the-rom`. Turn them into in-app navigation: the page id is the file name without `.md`.
- **Outside links** (`https://...`) should open in the user's browser.
- **Serving the files:** the launcher's server can serve `docs/index.json` and `docs/pages/<id>.md` read-only (a plain file route like `/assets/`, using `basename` so nothing outside `docs` is reachable). Alternatively, read them in Python and send the page text through an API route.
- **Search:** match the query against `title`, `keywords`, `summary` and heading titles.

## Accuracy

Facts were checked against the code on 2026-12-04:
- **Keys:** `core.GB_KEYS`, BizHawk's `config.ini` and the tracker's `Settings.ini [controls]`.
- **Speed buttons and the toolbar:** `host.py`.
- **Palettes and frames:** `skins.py`.
- **Log, stats and overlay:** `attempts.py`, `backup.py`, `index.html` and `modules\stats`.
- **ROM and patch messages:** `modules\romtools\romtools\ready.py` and `roms.py`.
- **60% rulesets:** the manifests.

If the launcher changes any of these, update the matching page. The rules pages update themselves on a rebuild.
