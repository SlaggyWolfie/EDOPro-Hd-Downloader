# EDOPro HD Downloader 3.2.1

Silly fork of NiiMiyo’s Python downloader for Project Ignis: EDOPro. It downloads full-card JPEGs and cropped Field Spell artwork from YGOPRODeck.

## Run from source

Use Python 3.12 or newer. The dependency pins were tested on Windows with Python 3.12.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Start `main.py` using that environment’s Python. Set the working directory to your EDOPro installation if you want to write directly to its `pics` folder. Deck lookup, downloaded images, the SQLite manifest, and the optional art manifest all use paths relative to the working directory. Run one instance per working directory.

For Windows, macOS, and Linux packages, see [Build and distribution](docs/build.md).

## Quick usage

- Enter a deck name without `.ydk` to download its card images from YGOPRODeck.
- Run `/all` for first-time setup, including Field Spell crops and an alternate-art scan. Use `/allbase` for the bulk-only workflow or `/sync` for later updates.
- Run `/altarts` to find missing variants for cards in `pics`, or `/altarts <ID>` for a specific card.
- Run `/cleanexif` to strip EXIF from existing Field Spell crops, or `/help`, `/man`, or `/manual` for all commands.

- [Commands, sync, and download behavior](docs/usage.md)
- [Alternate art, Extended Art, and crop metadata](docs/artwork.md)

## License and upstream

[MIT](LICENSE). This repository is a fork of [NiiMiyo’s EDOPro HD Downloader](https://github.com/NiiMiyo/EDOPro-Hd-Downloader). See the license for terms on reuse and redistribution.
