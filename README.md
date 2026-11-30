# EDOPro HD Downloader 3.5.6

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
- Run `/all` for first-time setup, including Field Spell crops, prerelease artwork, and an alternate-art scan. Use `/allnoprerelease` to skip the dedicated prerelease scan, `/allbase` for the bulk-only workflow or `/sync` for later updates.
- Run `/altarts` to find missing variants for cards in `pics`, or `/altarts <ID>` for a specific card.
- Run `/prerelease` to find HD images for cards in EDOPro's local prerelease databases.
- Run `/checkupdate` to check for a newer published version.
- Run `/cleanexif` to strip EXIF from existing Field Spell crops, or `/help`, `/man`, or `/manual` for all commands.

- [Commands, sync, and download behavior](docs/usage.md)
- [Alternate art, Extended Art, and crop metadata](docs/artwork.md)

## What changed in the Silly fork

- Faster bulk downloads with shared request pacing, plus incremental sync and clearer progress reports.
- Alternate-art discovery and printing overrides, with cleanup for card-back placeholders and Field Spell EXIF.
- Portable configuration, existing EDOPro folder support, and a standalone Windows build.

**New in 3.5.6** — Transparent PNG scans no longer interrupt the CLI progress line with a Pillow warning.

**New in 3.5.5** — Alternate artwork can be verified against the stock EDOPro image for an alias before installing a higher-quality Yugipedia scan.

**New in 3.5.4** — Yugipedia scans can now come from the card page as well as the gallery. This includes confirmed extended art such as Blue-Eyes Chaos MAXIMUM Dragon.

**New in 3.5.3** — Improved prerelease and alternate artwork matching. Japanese scans can fill gaps when an English Yugipedia scan is unavailable, with YGOPRODeck preferred first.

**3.5.2** — Experimental faster YGOPRODeck image downloads with separate request pacing and backoff.

**3.5.1** — `/altarts` overlaps card-data requests and `/all` reuses the sync catalogue.

### Changes since 3.4.0

- `/all` covers prerelease, alternate, and extended artwork. `/errata` handles historical Pre-Errata and GOAT printings. Yugipedia can supply missing card images.
- `/purge` handles obsolete prerelease copies. `/purgeheavy` also scans for stock EDOPro images. `/clear` resets the downloader database while keeping image files.
- Long-running commands show live counters. `/silent` gives compact output, and a semicolon chains commands at the same prompt.

[3.5.0 release and Windows download](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/releases/tag/3.5.0)

[Read the full changelog since NiiMiyo v2.3](CHANGELOG.md).

## License and upstream

[MIT](LICENSE). This repository is a fork of [NiiMiyo’s EDOPro HD Downloader](https://github.com/NiiMiyo/EDOPro-Hd-Downloader). See the license for terms on reuse and redistribution.
