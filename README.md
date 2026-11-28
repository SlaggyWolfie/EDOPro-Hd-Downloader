# EDOPro HD Downloader 3.0.2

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

## Commands

| Input | Action |
| --- | --- |
| Deck name without `.ydk` | Download images for card IDs in `deck/<name>.ydk`. |
| `/allcards`, `/allfields`, `/alltokens` | Download card images, cropped Field Spell art, or token images. |
| `/all` | Download card images and Field Spell art. |
| `/force <input>` | Refresh a deck or bulk download unconditionally. Selected artwork overrides still apply. |
| `/sync` | Check catalogue changes and process due image refreshes. |
| `/sync now` | Check the database version immediately and process due refreshes. |
| `/sync card <ID>` | Refresh a catalogue card by card or image ID. |
| `/sync set <name or code>` | Refresh cards in an exact set name or printing code. |
| `/art list` | List configured printings and installed overrides. |
| `/art use <set-code> <region>` | Install the selected printing’s image. |
| `/art reset <passcode>` | Restore the default image for that EDOPro passcode. |
| `/help`, `/exit` | Show help or exit. |

## Incremental sync and localization

The first sync saves a catalogue baseline. Use a deck or bulk command to populate missing art from before that baseline. The downloader imports v2.x tracker entries into `hd_downloader.sqlite3` on first use and checks the corresponding files before trusting those entries. Keep the database with your `pics` directory to retain catalogue state, pending checks, and selected overrides.

Later syncs check YGOPRODeck’s database version at most once per day by default. A new version triggers a catalogue comparison. Relevant differences include names, former names, card text, TCG release details, set membership, and image IDs or URLs. Cards crossing their recorded first TCG release date can also be picked up when the database version stays the same. The queue persists across runs and schedules a follow-up after seven days. Run sync again to process due work. Failed requests stay queued.

For an existing image, the downloader uses its ETag or Last-Modified header when available. A 304 keeps the local file. A fresh response is checked as a JPEG, hashed, and written atomically when its contents differ. An older image replaced at the same URL without a catalogue signal may need a targeted refresh. YGOPRODeck supplies English images and offers translated card data separately. [YGOPRODeck API guide](https://ygoprodeck.com/api-guide/)

## Over Frame and Extended Art

YGOPRODeck exposes alternate image IDs when it has them. Its API can list a printing without supplying that printing’s image or a set-code-to-image mapping. The downloader supports a local list of verified variant images. Copy `art_variants.example.json` to `art_variants.json` and add entries shaped like this illustrative example:

```json
[
  {
    "set_code": "BLGG-EN137",
    "region": "TCG-EN",
    "passcode": 12381100,
    "source": "my-art/magia-extended.jpg"
  }
]
```

Provide the verified JPEG yourself as a local path or a direct HTTPS URL. Relative paths are resolved from the working directory. Regions are your own labels for distinguishing printings. The sample does not include an image. Select the entry with `/art use BLGG-EN137 TCG-EN`. The choice is saved in SQLite and applied to the corresponding `pics/<passcode>.jpg` during later downloads. Back up any custom file you want to keep before using art selection on its passcode. [Konami’s Extended Art announcement](https://www.yugioh-card.com/eu/the-yu-gi-oh-trading-card-game-launches-even-more-extended-art-cards-in-battles-of-legend-glorious-gallery/) · [Project Ignis FAQ](https://projectignis.github.io/faq.html)

## Rate limits and image metadata

YGOPRODeck publishes a 20 requests-per-second limit for card data, with a one-hour block when exceeded. It asks clients to cache images locally and avoid high-volume image downloads. The image guide gives no numeric limit. This client spaces card-data requests by at least 100 ms and image requests by at least one second, including conditional requests. It pauses on HTTP 403 or 429, and on 503 with Retry-After. It uses the supplied delay or waits an hour within the running process. Bulk jobs can take hours. [YGOPRODeck API guide](https://ygoprodeck.com/api-guide/)

New Field Spell crops have EXIF removed without recompression. Run `/cleanexif` for existing crops. Full-card JPEGs keep their original bytes. In a small YGOPRODeck sample, full-size images had no EXIF. Some cropped JPEGs carried export metadata or embedded thumbnails. Removing those could save several KiB on individual crops. A JPEG metadata tool can remove the segments without recompression if you choose to do so.

## License

[MIT](LICENSE). Originally created by NiiMiyo.
