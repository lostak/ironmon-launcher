# Releases and the update format

`python release\make_release.py` builds the app with `modules/packaging/build.py` and publishes a GitHub release on
`lostak/ironmon-launcher` (private). `--dry-run` builds and checks everything without publishing.

## What a release holds

| Asset | What it is |
| --- | --- |
| `Ironmon-<version>-full.zip` | Everything needed to run: Python, Java, BizHawk, Tracker, randomizer (~145 MB). For new installs. |
| `Ironmon-<version>-slim.zip` | The app only, no runtimes (~2 MB). **This is the one the updater downloads.** |
| `release.json` | The manifest below. Read this first. |

Neither zip contains a ROM, a save, a savestate, the attempt log or anything from `Launcher/data`. `build.py` refuses
them, and `make_release.py` checks every zip entry again before publishing.
Each zip has one top folder, `Ironmon/`, with the same layout as an install.

## Versions

- The version is `YYYY.M.D.N`, where N counts that day's releases starting from 1, for example `2026.12.4.1`.
- The tag is `v` plus the version.
- To compare versions, split on `.` and compare as a tuple of ints.
- An installed copy knows its own version from `BUILD_INFO.json` at the install root, which has
  `version`, `tag`, `commit`, `channel` (`full` or `slim`), `repo`, `components` and `built`.
  A copy run straight from the git folder has no `BUILD_INFO.json`, so it should never auto-update.

## release.json (schema 1)

```json
{
 "schema": 1,
 "version": "2026.12.4.1",
 "tag": "v2026.12.4.1",
 "commit": "<full sha>",
 "dirty": false,
 "built": "2026-12-04T16:29:52+00:00",
 "repo": "lostak/ironmon-launcher",
 "previous": "v2026.12.3.2",
 "components": {"bizhawk": "2.10", "tracker": "9.4.0", "randomizer": "4.6.1", "java": "21.0.13.1+2", "python": "3.14.6"},
 "assets": {
  "full": {"name": "Ironmon-2026.12.4.1-full.zip", "size": 145123333, "sha256": "...", "files": 6262, "unpacked_bytes": 241610350},
  "slim": {"name": "Ironmon-2026.12.4.1-slim.zip", "size": 1791047, "sha256": "...", "files": 220, "unpacked_bytes": 3271169}
 }
}
```

If `components` differs from the installed `BUILD_INFO.json`, a runtime changed (for example a new BizHawk). The slim
zip can't carry that, so tell the user to download the full zip, or run `setup\first_run.py --repair` if setup is present.

## Reaching a private repo

The repo is private, so anonymous requests get 404. On this PC, `gh` is signed in as the owner, which gives two
working routes:

- **gh CLI (simplest):** `gh release view --repo lostak/ironmon-launcher --json tagName,assets`, then
  `gh release download <tag> --repo lostak/ironmon-launcher --pattern release.json --dir <tmp>` and the slim zip the same way.
- **REST with gh's token:** get the token from `gh auth token`, never store it, and send it only to `api.github.com`:
  - `GET https://api.github.com/repos/lostak/ironmon-launcher/releases/latest` with `Authorization: Bearer <token>`.
  - Then download each asset from its API `url`, with header `Accept: application/octet-stream`. The asset's
    `browser_download_url` does not work for private repos without a browser session.

If `gh` is missing or signed out, treat updates as unavailable and say so. Don't prompt for a token.
A PC without access to the repo, like a friend's, can't update until the releases live somewhere public.

## Applying an update (suggested)

1. Download `release.json` and the slim zip, then check the zip's size and SHA-256 against the manifest.
2. Extract it to a temp folder next to the install, not into the install.
3. Replace only the app's own code: `Launcher/` (but never `Launcher/data/`), `modules/`, `docs/`, `setup/`, `LICENSE`,
   `THIRD_PARTY_NOTICES.md`, `README.txt`, the `.bat` files and `BUILD_INFO.json`.
   Never touch `ROM/`, `Launcher/data/`, `Mods/`, saves, `BizHawk/` config or the bundled runtimes.
4. Keep the replaced files in `Launcher/data/backup/update-<old version>/` so the update can be rolled back.
5. Restart the launcher.
