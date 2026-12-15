# Releases and the update format

`python release\make_release.py` builds the app with `modules/packaging/build.py` and publishes a GitHub release on
`lostak/ironmon-launcher` (public). `--dry-run` builds and checks everything without publishing.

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

The release notes start with a `Changes:` list, one `- ` line per change (`make_release.py` writes it from the commit
subjects). The launcher shows that list under its "Version … is out" note as *What's new in …*
(`updater.release_notes`), so keep the heading and the one-line-per-change form.

## Reaching the releases

The repo is public (since 2026-12-05), so no sign-in is needed:

- `GET https://api.github.com/repos/lostak/ironmon-launcher/releases/latest` (unauthenticated, 60 requests an hour
  per IP, so check at most a few times a day), then download `release.json` and the slim zip from each asset's
  `browser_download_url` (it redirects to GitHub's file host).
- Fallback, when the anonymous call fails or is rate-limited: `gh release view` / `gh release download --repo
  lostak/ironmon-launcher` if `gh` is installed. Never prompt for or store a token.

## Applying an update (suggested)

1. Download `release.json` and the slim zip, then check the zip's size and SHA-256 against the manifest.
2. Extract it to a temp folder next to the install, not into the install.
3. Replace only the app's own code: `Launcher/` (but never `Launcher/data/`), `modules/`, `docs/`, `setup/`, `LICENSE`,
   `THIRD_PARTY_NOTICES.md`, `README.txt`, the `.bat` files and `BUILD_INFO.json`.
   Never touch `ROM/`, `Launcher/data/`, `Mods/`, saves, `BizHawk/` config or the bundled runtimes.
4. Keep the replaced files in `Launcher/data/backup/update-<old version>/` so the update can be rolled back.
5. Restart the launcher (the page's **Restart now**: `POST /api/update/restart`, `Launcher/app/restart.py`).

The launcher does this in `Launcher/app/updater.py`: a file that can't be replaced puts every replaced file back (all or
nothing), and the new version is on trial (`trial` in `Launcher/data/update.json`) until its page loads. If it won't
import, or starts twice without its page loading, `Launcher/app/bootguard.py` puts the kept files back, skips that
version and starts the old one. So `bootguard.py` must stay standard-library only.
