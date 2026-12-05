# EDOPro HD Downloader 3.7.6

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

- Use `deck "My Deck"` or `deck "C:/Decks/My Deck.ydk"` to download images for a deck. Enter command names without a leading slash.
- Run `all` for first-time setup, including Field Spell crops and prerelease artwork. Run `alt` separately to scan for missing alternate and extended artwork. Use `allnoprerelease` to skip the dedicated prerelease scan, `allbase` for the bulk-only workflow or `sync` for later updates.
- Run `alt` to find missing variants for cards in `pics`, or `alt <ID>` for a specific card. Add `--yugipedia` to search Yugipedia for that run. Use `yugipedia enable` to enable it for other artwork commands.
- One possible source for Japanese artwork is Duelists Unite. Download the archive separately, then register the archive or its containing folder with `artsources add "<local path>"`. Registered folders are searched recursively. [Japanese Card Pics](https://duelistsunite.org/t/japanese-card-pics/115)
- Run `prerelease` to find HD images for cards in EDOPro's local prerelease databases.
- Run `checkupdate` to check for a newer published version.
- Run `cleanexif` to strip EXIF from existing Field Spell crops, or `help`, `man`, or `manual` for all commands.

- [Commands, sync, and download behavior](docs/usage.md)
- [Alternate art, Extended Art, and crop metadata](docs/artwork.md)

Use `all --preview` or `deck "My Deck" --dry-run` to see an artwork plan before downloading.

For unattended use, pass a command to the executable, for example `edopro-hd-downloader.exe deck "My Deck"`. It exits when the command completes. Add `--json` before the command to collect results in scripts.

## What changed in the Silly fork

- Faster bulk downloads with shared request pacing, plus incremental sync and clearer progress reports.
- Alternate-art discovery and printing overrides, with cleanup for card-back placeholders and Field Spell EXIF.
- Portable configuration, existing EDOPro folder support, and a standalone Windows build.

**New in 3.7.1** — Inspect artwork decisions with `why`, check local sources, preview historical image changes, and see timed bulk steps.

### Changes since 3.6

- `artsources` manages local folders and archives for bulk, deck, prerelease, and alternate artwork. Bulk commands temporarily unpack needed archives once.
- `alt` discovers missing variants from EDOPro databases and YGOPRODeck. `errata` matches English historical text before selecting a scan. Both accept `--yugipedia` for one run.
- Press Tab to complete commands and options. Live progress shows the current source, workflow step, and elapsed time.

[3.7.0 release and Windows download](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/releases/tag/3.7.0)

[Read the full changelog since NiiMiyo v2.3](CHANGELOG.md).

## License and upstream

[MIT](LICENSE). This repository is a fork of [NiiMiyo’s EDOPro HD Downloader](https://github.com/NiiMiyo/EDOPro-Hd-Downloader). See the license for terms on reuse and redistribution.
