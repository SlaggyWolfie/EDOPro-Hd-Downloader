# EDOPro HD Downloader 3.6.15

Silly fork of NiiMiyo’s Python downloader for Project Ignis: EDOPro. It downloads full-card JPEGs and cropped Field Spell artwork from YGOPRODeck and Yugipedia.

## Run from source

Use Python 3.12 or newer. The dependency pins were tested on Windows with Python 3.12.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e .
```

Start the downloader with `.\.venv\Scripts\python.exe -m edopro_hd_downloader`. The packaged executable is designed to sit beside `EDOPro.exe`, where it can use the existing `pics/` and `deck/` folders. The config lives beside the launcher and supports pointing a source checkout or packaged executable at a separate EDOPro folder. [Local files and configuration](docs/usage.md#local-files-and-configuration)

The Python package lives in `src/edopro_hd_downloader/` and tests live in `tests/`. For build and test commands, see [Build and distribution](docs/build.md).

## Quick usage

- Enter a deck name without `.ydk` to download its card images from YGOPRODeck.
- Run `/all` for first-time setup, including Field Spell crops and prerelease artwork. Run `/alt` separately to scan for missing alternate and extended artwork. Use `/allnoprerelease` to skip the dedicated prerelease scan, `/allbase` for the bulk-only workflow or `/sync` for later updates.
- Run `/alt` to find missing variants for cards in `pics`, or `/alt <ID>` for a specific card. Add `--yugipedia` to search Yugipedia for that run. Use `/yugipedia enable` to enable it for other artwork commands.
- One possible source for Japanese artwork is Duelists Unite. Download the archive separately, then register the archive or its containing folder with `/artsources add "<local path>"`. Registered folders are searched recursively. [Japanese Card Pics](https://duelistsunite.org/t/japanese-card-pics/115)
- Run `/prerelease` to find HD images for cards in EDOPro's local prerelease databases.
- Run `/checkupdate` to check for a newer published version.
- Run `/cleanexif` to strip EXIF from existing Field Spell crops, or `/help`, `/man`, or `/manual` for all commands.

- [Commands, sync, and download behavior](docs/usage.md)
- [Alternate art, Extended Art, and crop metadata](docs/artwork.md)

## What changed in the Silly fork

- Faster bulk downloads with shared request pacing, plus incremental sync and clearer progress reports.
- Alternate-art discovery and printing overrides, with cleanup for card-back placeholders and Field Spell EXIF.
- Portable configuration, existing EDOPro folder support, and a standalone Windows build.

**New in 3.6.12** — Press Tab in the interactive prompt to complete commands and supported arguments.

**New in 3.6.11** — `/alt` is the canonical command. Its `--yugipedia` option overrides the saved setting for that run.

**New in 3.6.10** — Manage local artwork sources and Yugipedia access from the CLI. Use `/alt --yugipedia` for an alternate-art scan with Yugipedia.

**New in 3.6.9** — `/altarts` can use locally imported Japanese artwork before Yugipedia.

**New in 3.6.8** — Live progress, batch summaries, and command totals show elapsed time.

**New in 3.6.7** — `/errata` matches English scans against the historical text in EDOPro before installing them.

**New in 3.6.6** — Artwork commands skip anime and video-game cards identified by the local EDOPro databases.

**New in 3.6.5** — `/altarts` discovers artwork families on an empty or partial `pics` folder.

**New in 3.6.4** — `/altarts` can upgrade existing stock EDOPro artwork for alternate IDs.

**New in 3.6.3** — Get command-specific help and print card links for YGOPRODeck and Yugipedia.

**New in 3.6.2** — The bulk setup commands leave alternate-art discovery to `/altarts`.

**New in 3.6.1** — Yugipedia file metadata is cached and refreshed on demand when the change feed identifies an update.

### Changes since 3.5.0

- Finds missing alternate scans in Yugipedia card pages and galleries and verifies them against Project Ignis artwork for the exact EDOPro alias.
- Matches prerelease artwork by Japanese printing code when names have changed and finds confirmed extended scans under their variant IDs.
- Overlaps independent YGOPRODeck requests and reuses the sync catalogue during bulk runs.

[3.6.2 release and Windows download](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/releases/tag/3.6.2)

[Read the full changelog since NiiMiyo v2.3](CHANGELOG.md).

## License and upstream

[MIT](LICENSE). This repository is a fork of [NiiMiyo’s EDOPro HD Downloader](https://github.com/NiiMiyo/EDOPro-Hd-Downloader). See the license for terms on reuse and redistribution.
