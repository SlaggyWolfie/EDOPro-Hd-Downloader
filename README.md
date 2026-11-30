# EDOPro HD Downloader 3.4.20

Silly fork of NiiMiyo’s Python downloader for Project Ignis: EDOPro. It downloads full-card JPEGs and cropped Field Spell artwork from YGOPRODeck.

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

**New in 3.4.20** — `/clear` resets the downloader database and keeps existing images.

**3.4.19** — `/altarts` handles extended artwork alongside other variants. `/all` includes both.

**3.4.18** — `/overframe` and `/extendedart` install Yugipedia scans for existing EDOPro artwork variants. `/all` includes this check.

**3.4.17** — EDOPro entries marked TBR are skipped during artwork downloads and cleanup.

**3.4.16** — `/purge` checks obsolete prerelease images, and `/purgeheavy` also scans for stock EDOPro artwork.

**3.4.15** — Chain commands with a semicolon, for example `/sync; /errata`.

**3.4.14** — Long-running commands show live progress while keeping their regular output.

**3.4.13** — `/purge` shows live counters and caches stock EDOPro hashes before checking what to remove.

**3.4.12** — `/purge` handles stock EDOPro artwork and obsolete prerelease copies separately.

**3.4.11** — Downloads can fall back to Yugipedia, and `/errata` installs ranked English pre-errata candidates and reports the set.

**3.4.10** — `/errata` picks low-rarity English scans from GOAT-era sets when available.

**3.4.9** — `/errata` searches Yugipedia galleries for unverified entries.

**3.4.8** — `/errata` includes GOAT entries and supports the verified Summoner of Illusions scan.

**3.4.7** — `/errata` now installs verified Yugipedia printing scans.

**3.4.6** — unavailable artwork messages link to the matching YGOPRODeck card when known.

**3.4.5** — `/errata` installs verified historical card renders for supported EDOPro entries.

**3.4.4** — `/silent` shows compact download progress, and the standard log groups related output.

**3.4.3** — `/all` now includes prerelease artwork. `/allnoprerelease` keeps the previous bulk setup flow.

**New in 3.4.1** — `/prerelease` and deck downloads can map local EDOPro prerelease passcodes to YGOPRODeck artwork. Card-back placeholders are still skipped.

**New in 3.4.0** — use `/checkupdate` to find new releases and `/purge preview` to review obsolete prerelease images. Crop cleanup now identifies HTML error pages saved as pictures.

[Read the full changelog since NiiMiyo v2.3](CHANGELOG.md).

## License and upstream

[MIT](LICENSE). This repository is a fork of [NiiMiyo’s EDOPro HD Downloader](https://github.com/NiiMiyo/EDOPro-Hd-Downloader). See the license for terms on reuse and redistribution.
