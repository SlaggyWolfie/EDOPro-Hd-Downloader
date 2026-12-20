# EDOPro HD Downloader 3.9.8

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
- Run `all` for first-time setup, including Field Spell crops, prerelease artwork, and alternate and extended artwork discovery. Use `allnoprerelease` to skip the dedicated prerelease and alternate artwork scans, `allbase` for the bulk-only workflow or `sync` for later updates.
- Run `alt` to find missing variants for cards in `pics`, or `alt <ID>` for a specific card. Add `--yugipedia` for one run or use `yugipedia enable` to turn on gallery discovery in the config.
- One possible source for Japanese artwork is Duelists Unite. Download the archive separately, then register the archive or its containing folder with `artsources add "<local path>"`. Registered folders are searched recursively. [Japanese Card Pics](https://duelistsunite.org/t/japanese-card-pics/115)
- Run `prerelease` to find HD images for cards in EDOPro's local prerelease databases.
- Run `reveal <ID or card name>` to select installed artwork in your file manager. Add `--field` before the ID or name for crops only.
- Run `checkupdate` to check for a newer published version.
- Run `cleanexif` to strip EXIF from existing Field Spell crops, or `help`, `man`, or `manual` for all commands.

- [Commands, sync, and download behavior](docs/usage.md)
- [Alternate art, Extended Art, and crop metadata](docs/artwork.md)

Use `all --preview` or `deck "My Deck" --dry-run` to see an artwork plan before downloading.

For unattended use, pass a command to the executable, for example `edopro-hd-downloader.exe deck "My Deck"`. It exits when the command completes. Add `--json` before the command to collect results in scripts.

The generated TOML includes an ordered `[artwork_sources]` table. By default, new and refreshed images try YGOPRODeck, your `local_artwork_source_paths`, bundled verified Yugipedia scans, then general Yugipedia discovery. Move a provider earlier to give it priority and set its value to `false` to skip it. Both Yugipedia providers start disabled and can be enabled independently with `artsources <provider> enable`. [Artwork settings](docs/artwork.md#local-archive-artwork)

## What changed in the Silly fork

- Faster bulk downloads with shared request pacing, plus incremental sync and clearer progress reports.
- Alternate-art discovery and printing overrides, with cleanup for card-back placeholders and Field Spell EXIF.
- Portable configuration, existing EDOPro folder support, and a standalone Windows build.

### Changes since 3.8.0

- `all` includes alternate and extended artwork discovery. `bye` exits the downloader.
- Configure artwork source order and availability in TOML or toggle individual providers with `artsources`. Older configs migrate on startup.
- Use bundled verified Yugipedia scans independently of general discovery. The bundle includes more alternate and prerelease scans and crop fallbacks for Endless Darkness and Satisfaction Pride.
- Skip the nine YGOPRODeck tournament deck placeholders.

[3.9.0 release and Windows download](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/releases/tag/3.9.0)

[Read the full changelog since NiiMiyo v2.3](CHANGELOG.md).

## License and upstream

[MIT](LICENSE). This repository is a fork of [NiiMiyo’s EDOPro HD Downloader](https://github.com/NiiMiyo/EDOPro-Hd-Downloader). See the license for terms on reuse and redistribution.
