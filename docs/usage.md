# Downloader usage

## Local files and configuration

Place `edopro-hd-downloader.exe` beside `EDOPro.exe`. On first launch the downloader creates `edopro-hd-downloader-config.toml` beside itself, or at the repository root when running from an editable source checkout.

```toml
working_directory = "edopro-hd-downloader"
edopro_directory = "."
```

Both values are relative to the config file. With the default settings, a copy of the downloader in `C:/ProjectIgnis` writes card images to `C:/ProjectIgnis/pics/` and Field Spell artwork to `C:/ProjectIgnis/pics/field/`. It looks for decks, expansions, and legacy trackers in the same EDOPro root. Downloader state, including `hd_downloader.sqlite3` and the optional `art_variants.json`, lives under `C:/ProjectIgnis/edopro-hd-downloader/`.

Set `edopro_directory` if the launcher is stored elsewhere. You can use a relative path or an absolute path like `"C:/ProjectIgnis"`. Use forward slashes in Windows TOML paths. Restart to apply the change. Configs from 3.2.3 that omit `edopro_directory` use `"."`. Pictures previously downloaded to a nested data folder stay where they are. Run one downloader instance per EDOPro installation.

## Session logs

Each session writes a UTF-8 transcript of entered commands and normal console output to `logs/edopro-hd-downloader-log-YYYY-MM-DD_HH-MM-SS-ffffff.txt` under `working_directory`, alongside the downloader database. The timestamp is the local session start time. The name follows the executable if you rename it. Live spinner redraws stay on screen. The text log keeps ordinary progress messages, errors, and summaries.

The generated config includes `[artwork_sources]`. Entries run from top to bottom for new or refreshed artwork. Each Boolean controls one provider. The `local_artwork_sources` provider reads the separate `local_artwork_source_paths` list. Existing configs with `artwork_priority` or `yugipedia_enabled` migrate on launch and retain their effective source order and settings. [Source order and examples](artwork.md#local-archive-artwork)

Logging defaults to on, including when an older config omits the setting. Set `logging_enabled = false` in the TOML file or run `config logging_enabled disable`. Changes apply on the next launch. Run `config` to list Boolean settings or `config <setting> [status|enable|disable|toggle]` to manage one.

## Commands

Press Tab in an interactive terminal to complete commands and supported arguments, such as `help pre` or `alt --yu`. Completion works after a semicolon and inside `force` or `silent`. Hidden aliases are still accepted when typed.

| Input | Action |
| --- | --- |
| `deck <name or path>` | Download images for an EDOPro deck. Names are looked up in `deck/`. Relative file paths start at the configured EDOPro directory. |
| `allcards`, `allfields` | Download card images or cropped Field Spell art. |
| `alltokens [--yugipedia]` | Fill missing token artwork and upgrade matching stock art. The flag enables live Yugipedia discovery for one run. Reads local CDB token IDs and aliases and checks existing images in `pics/`. Reports remaining missing slots and known generating cards. |
| `all` | Initialize sync on first use, download card images and Field Spell art, process local prerelease entries using `prerelease`. Then run `alt` for alternate and extended artwork discovery. |
| `allnoprerelease` | Run the catalogue and bulk download stages of `all`. |
| `allbase` | Download only card images and Field Spell art. |
| `silent <input>` | Show a live counter and activity for a deck or download command. Redirected output uses plain text. Can be combined with `force`. |
| `force <input>` | Refresh a deck or bulk download unconditionally. Selected artwork overrides still apply. |
| `sync`, `sync now` | Process due refreshes. Add `now` to check the catalogue version immediately. |
| `sync card <ID>` | Refresh a catalogue card by card or image ID. |
| `sync set <name or code>` | Refresh cards in an exact set name or printing code. |
| `help [command]` | Show the command list or help for one command, such as `help allcards`. `man` and `manual` also work. |
| `ygoprodeck <name or ID ...>` | Open a named YGOPRODeck search in your browser or print card links. |
| `artsources [list\|add\|remove\|check]` | Manage local artwork paths or check archive readability and duplicate IDs. Use `artsources remove <number>` with the list output. |
| `artsources providers`, `artsources <provider> [status|enable|disable|toggle]` | List or change source flags in priority order. |
| `yugipedia enable`, `disable`, `toggle`, `status` | Manage general Yugipedia discovery. Verified scans have a separate provider flag. |
| `yugipedia <name or ID ...>` | Open a named search in your browser or print links for numeric IDs. |
| `alt [--yugipedia] [ID ...]` | Download missing alternate art and refresh confirmed extended art from local EDOPro databases and YGOPRODeck, or for the specified card and image IDs. |
| `art list`, `art use <set-code> <region>`, `art reset <passcode>` | List, install, or reset a printing-specific override. |
| `prerelease [ID ...]` | Download artwork mapped from EDOPro's local prerelease card databases. |
| `errata [--yugipedia] [ID ...]` | Install verified historical images for local pre-errata and GOAT cards. Add `--yugipedia` to enable Yugipedia for this run. |
| `purge`, `purge --preview` | Remove obsolete provider-sourced prerelease images with usable replacements, or list the candidates. |
| `purgeheavy`, `purgeheavy --preview` | Also scan card and Field Spell folders for confirmed stock EDOPro artwork. |
| `auditpics` | Scan local card and Field Spell images and remove recognized card backs and HTML pages saved as images. |
| `clear` | Reset all downloader database state. Keep image and configuration files. |
| `cleanexif` | Remove EXIF from existing Field Spell JPEGs. |
| `checkupdate` | Compare the running version with the latest published GitHub release and show its link if newer. |
| `exit`, `bye` | Exit. |

Use `why <ID> [more IDs]` to inspect installed artwork, EDOPro aliases, and recorded provider results offline. Per-provider results are recorded as lookups run. Earlier runs may only have a saved source or an unavailable reason.

Use `artsources check <ID>` to validate which local image would win. Without an ID it lists readable indexes, unreadable sources, and duplicate candidates. Use `errata --preview --yugipedia [ID ...]` to review historical candidates without writing images. For a manually verified exception, use `errata pin <ID> <Yugipedia filename>`, then run `errata` with Yugipedia enabled. Use `errata unpin <ID>` to resume automatic selection. Pins are marked as user selections in `why`.

Chain commands with `;`, for example `sync; silent allbase`. Commands run left to right with their own modifiers. A command or deck that the CLI cannot find, a download pause reported by the CLI, or `exit` stops the remaining chain. Use `\;` for a literal semicolon in a name.

Run `clear` to discard catalogue and sync history, download records, cached lookups, and selected artwork overrides. The next `sync` or `all` initializes a new baseline. Existing files in `pics/` and `art_variants.json` stay on disk. A later download command may recheck or replace the images because their saved tracking records are gone.

## Preview a command

Use `--preview`, `--dry-run`, or `-dry` with `deck`, `all`, `allbase`, `allcards`, `allfields`, `allnoprerelease`, `alt`, and `prerelease` to plan without downloading or inspecting remote images. The plan uses local files, CDBs and the saved catalogue. It lists missing paths and possible local sources. It cannot confirm which candidates will download or which archives will be needed. Examples include `force deck "My Deck" --preview` and `alt 47910941 -dry`.

`purge`, `purgeheavy`, and `errata` also accept the same flags and keep their original preview behavior, which can read providers and update lookup caches. Existing scripts using the bare `preview` argument still work for these commands.

## Run without the prompt

Pass a command and its arguments to the executable. It runs the command and exits. In PowerShell, use:

```powershell
.\edopro-hd-downloader.exe deck "D:\Decks\My Deck.ydk"
.\edopro-hd-downloader.exe 'silent all; alt --yugipedia'
.\edopro-hd-downloader.exe help deck ';' why 1861629
```

Quote an entire command chain or pass each separator as a quoted `';'` argument so the shell keeps it. Relative deck paths still resolve from the configured EDOPro directory. Without arguments, the executable reads commands from the prompt or standard input.

Use `--json` before a command or quoted chain for one JSON document on standard output. Human-readable messages go to standard error. The report counts the last recorded outcome for each image path and includes the ID, source, and error where available. Non-interactive commands exit with `0` on success, `1` on command or download failure, `75` when a download pause stops the run, or `130` on Ctrl+C. Expected unavailable artwork does not by itself fail the run.

```powershell
.\edopro-hd-downloader.exe --json 'all; alt' > results.json
```

Run `artsources sync [ID ...]` after replacing a local archive or editing loose images. It rechecks images already tracked as coming from changed registered sources. If an archive changed, its tracked entries are checked individually and only different validated image bytes are written. It keeps existing images when the replacement is unavailable or the local file no longer matches the tracked hash. Run `alt` or the normal download commands to discover new IDs.

## Card formats and unavailable images

Regular commands exclude Rush Duel by YGOPRODeck format metadata and Project Ignis passcodes. Existing Rush Duel images stay in place. Artwork commands skip anime and video-game cards and their local artwork aliases based on EDOPro CDB flags and labels. The downloader also skips local EDOPro IDs marked TBR (To Be Removed), including compound labels, and leaves their existing files alone. [YGOPRODeck API guide](https://ygoprodeck.com/api-guide/) · [Project Ignis passcode conventions](https://github.com/ProjectIgnis/BabelCDB#guidelines-for-passcodes)

The downloader rejects recognized card backs, missing image URLs, and non-JPEG responses. It tries a matching Yugipedia gallery image if YGOPRODeck has no usable image. A usable Japanese YGOPRODeck image still takes priority over an English Yugipedia scan. On Yugipedia it prefers English scans and can use Japanese scans at a minimum of 240 × 340 pixels. The fallback requires suitable proportions and at least 480 × 680 pixels for a full card or 480 pixels on each side for a Field Spell artwork crop. When neither source yields a usable file, the downloader keeps the previous unavailable-art behavior and links to the YGOPRODeck entry when known. It reports the filename, card name when available, and passcode, and records the status in SQLite. If a download fails while a usable local picture already exists, the existing picture stays in place. Run `auditpics` to remove recognized card backs and HTML pages saved as images. Ordinary downloads skip a recently unavailable URL for a day. Use `sync card <ID>` or a targeted forced download to recheck it sooner.

## Incremental sync and localization

The first sync saves a catalogue baseline. Use a deck or bulk command to populate missing art from before that baseline. The downloader imports v2.x tracker entries into `hd_downloader.sqlite3` on first use and checks the corresponding files before trusting those entries. Keep the database with your `pics` directory to retain catalogue state, pending checks, and selected overrides.

Later syncs check YGOPRODeck’s database version at most once per day by default. A new version triggers a catalogue comparison. Relevant differences include names, former names, card text, TCG release details, set membership, and image IDs or URLs. Cards crossing their recorded first TCG release date can also be picked up when the database version stays the same. The queue persists across runs and schedules a follow-up after seven days. Run sync again to process due work. Failed requests stay queued.

For an existing image, the downloader uses its ETag or Last-Modified header when available. A 304 keeps the local file. A fresh response is checked as a JPEG, hashed, and written atomically when its contents differ. An older image replaced at the same URL without a catalogue signal may need a targeted refresh. YGOPRODeck supplies English images and offers translated card data separately. [YGOPRODeck API guide](https://ygoprodeck.com/api-guide/)

## Download progress

Interactive terminals show a live elapsed timer, with a work counter when the total is known. The live line identifies the current source or step, such as YGOPRODeck full cards or Field Spell crops. Bulk commands also show elapsed time for measured steps, including cache checks, transfer waits, archive unpacking, or Yugipedia requests. Each command reports its total elapsed time, including individual commands in a chain. Regular logs stay visible. Image paths in supported terminals link directly to the image files. Use `reveal <ID or card name>` to select installed artwork in Windows Explorer, macOS Finder, or a Linux file manager that supports FileManager1. On Linux, it opens the containing folder when file selection is unavailable. Use `reveal --field <ID or card name>` for Field Spell crops only. If multiple installed IDs match a name, the command lists them so you can choose the desired artwork by ID. Session logs include a plain `file:` URL beside each displayed path so it can also be opened or copied from a text viewer. Redirected output contains the regular plain-text messages.

Download and sync batches report the number of image entries handled and print a final breakdown with elapsed time. Saved and replaced images received new file contents. Cached images already matched the local manifest. Checked and unchanged images were revalidated without changing the file. The summary separates unavailable images, recently unavailable URLs, Rush Duel entries, duplicate destinations, and other failures. A paused batch reports a partial total.

## Download pacing

Up to 32 image jobs can overlap while earlier transfers wait for a response or receive a body. The experimental YGOPRODeck image gate spaces starts by at least 50 ms and caps them at 20 per rolling second per downloader process. Other image sources retain one-second spacing.

YGOPRODeck publishes a 20 requests-per-second limit for card data and a one-hour block if exceeded. This client spaces YGOPRODeck card-data request starts by at least 50 ms and limits them to 20 in a rolling second per downloader process. Up to eight independent alternate-art lookup batches can overlap. Bulk setup reuses the sync catalogue when available. The image host gives no numeric rate limit and asks clients to cache images and avoid high-volume requests. Conditional requests count against their host's rate gate. HTTP 403 and 429 pause the affected queue, as does 503 with Retry-After. The running process observes the supplied delay or waits an hour when no usable delay was given. [YGOPRODeck API guide](https://ygoprodeck.com/api-guide/)

Repeat downloads skip opening verified files when their size and timestamps still match. The first run after upgrading may need to verify existing files and populate the new metadata cache. Use `force all` for an unconditional refresh or `auditpics` to inspect the local image contents.
