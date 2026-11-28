# EDOPro HD Downloader 3.1.0

Silly fork of NiiMiyo’s Python downloader for Project Ignis: EDOPro. It downloads full-card JPEGs and cropped Field Spell artwork from YGOPRODeck.

## Run from source

Use Python 3.12 or newer. The dependency pins were tested on Windows with Python 3.12.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Start `main.py` using that environment’s Python. Set the working directory to your EDOPro installation if you want to write directly to its `pics` folder. Deck lookup, downloaded images, the SQLite manifest, and the optional art manifest all use paths relative to the working directory. Run one instance per working directory.

To build a Windows executable, install `requirements-build.txt` in the same environment and run:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m PyInstaller --onefile --name EDOPro-HD-Downloader main.py
```

Run the executable from the EDOPro working directory. The original Makefile is also available.

## Quick usage

- Enter a deck name without `.ydk` to download its card images from YGOPRODeck.
- Run `/sync` for incremental updates or `/all` for the full catalogue and Field Spell crops.
- Run `/altarts` to find missing variants for cards in `pics`, or `/altarts <ID>` for a specific card.
- Run `/cleanexif` to strip EXIF from existing Field Spell crops, or `/help` for all commands.

- [Commands, sync, and download behavior](docs/usage.md)
- [Alternate art, Extended Art, and crop metadata](docs/artwork.md)

## License and upstream

[MIT](LICENSE). This repository is a fork of [NiiMiyo’s EDOPro HD Downloader](https://github.com/NiiMiyo/EDOPro-Hd-Downloader). See the license for terms on reuse and redistribution.
