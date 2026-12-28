# Changelog

This changelog covers the Silly fork from [NiiMiyo v2.3](https://github.com/NiiMiyo/EDOPro-Hd-Downloader/releases/tag/2.3). The numbered entries between tags document the changes that went into the next release.

## 3.11.1

- Add five verified Yugipedia scans and five official Konami previews for alternate artwork slots. These include the Calbee alternate printings, the World Championship Dark Magician Girl, and stock upgrades for Blue-Eyes Alternative White Dragon and Effect Veiler.

## 3.11.0

- Recognize prerelease artwork variants offset by 100 alongside the existing nearby ID checks.
- Use verified Konami extended-art previews for Ka Diabound and Burn Stream of Destruction when higher-resolution exact artwork is unavailable. Preserve custom artwork and printing overrides.
- Support the English Black Luster Soldier Normal Monster scan at EDOPro ID 10000100.
- Retire ten full-card fallbacks now covered by YGOPRODeck. Keep the Field Spell crop fallbacks and update the Pinya Planet scan URL.
- Exclude nine special-purpose token slots while keeping summoned tokens eligible.

[Changes since 3.10.0](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/3.10.0...3.11.0)

## 3.10.5

- Add a verified English Black Luster Soldier Normal Monster scan at EDOPro ID 10000100, separate from the Ritual Monster.

## 3.10.4

- Add verified Konami extended-art previews for prerelease Ka Diabound and Burn Stream of Destruction. Prefer exact HD artwork and preserve custom art.

## 3.10.3

- Retire ten verified full-card fallbacks after confirming exact YGOPRODeck coverage. Keep the Field Spell crop sources and update the Pinya Planet scan URL.

## 3.10.2

- Recognize prerelease alternate and extended artwork IDs offset by 100 alongside the existing nearby ID checks.

## 3.10.1

- Exclude nine special-purpose token IDs used for name changes, announcements, or the generic placeholder. Keep summoned tokens eligible, including Happiña Token and Alchemy Beast Token.

## 3.10.0

- Complete the token artwork workflow with local aliases, exact source matching, optional live Yugipedia discovery, stock upgrades, and a missing-art report with known generating cards.
- Skip Command Duel, Boss Duel, and draft mode artwork. Preserve existing files, custom artwork, and printing overrides.
- Add direct artwork file links, card-page links, card-site searches by name, and the cross-platform `reveal` command.
- Reuse scan and stock-reference transfers during each command. Document configuration, artwork decisions, and release verification.

[Changes since 3.9.0](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/3.9.0...3.10.0)

## 3.9.9

- Exclude Command Duel, Boss Duel, and draft mode entries from artwork processing.

## 3.9.8

- Allow bundled scans for the exact token ID to upgrade EDOPro stock images with a different illustration. Bundle the English Primal Being Token scan.

## 3.9.7

- Enable exact token-art discovery through the Yugipedia setting or the one-run `alltokens --yugipedia` flag.

## 3.9.6

- Upgrade low-resolution EDOPro stock token images with matching HD illustrations from exact artwork sources.

## 3.9.5

- Add `reveal` for opening installed artwork and Field Spell crops in the file manager by ID or card name.
- Link artwork paths directly to files.

## 3.9.4

- List token artwork still missing after `alltokens`, with generating cards where local card text identifies them.
- Link card names in CLI output and logs using known YGOPRODeck identities or a Yugipedia title lookup.
- Bundle six verified scans for promotional tokens and Command Duel entries.

## 3.9.3

- Discover token aliases in local EDOPro databases and fill missing token slots only from exact artwork sources.

## 3.9.2

- Share candidate scans and stock reference downloads across artwork IDs during each command.
- Preserve installed exact verified scans during extended-art discovery.

## 3.9.1

- Add verified Ultimate Sky alternate artwork and a Piña Planet Field Spell crop.
- Link reported image paths to their containing folders and show card names when available.
- Hide zero-count skip reasons in download summaries.
- Open browser searches from card names passed to `ygoprodeck` or `yugipedia`.

## 3.9.0

Adds configurable artwork providers, bundled verified scans, more alternate and prerelease art, and a complete `all` workflow. [Release and downloads](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/releases/tag/3.9.0) · [Changes since 3.8.0](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/3.8.0...3.9.0)

### 3.8.6

- Generate a documented `[artwork_sources]` table and migrate legacy artwork settings while preserving provider order and effective access.
- Control verified Yugipedia scans and gallery discovery independently. Use `artsources <provider>` to manage any provider flag. Store local paths in `local_artwork_source_paths`.

### 3.8.5

- Add verified alternate and Pride and Soul prerelease scans.
- Derive a Satisfaction Pride Field Spell crop from its verified full-card scan when a standalone crop is unavailable.

### 3.8.4

- Bundle verified Yugipedia scan mappings and crop metadata as a package manifest.

### 3.8.3

- Configure image source priority and enable or disable curated Yugipedia files separately from live discovery.

### 3.8.2

- Ignore the nine YGOPRODeck tournament deck-list placeholders.
- Use verified Yugipedia scans for selected prerelease and alternate artwork and for Fireworks Celebration under its released name.
- Crop Endless Darkness from the verified full-card scan when a standalone crop is unavailable.

### 3.8.1

- Run alternate artwork discovery at the end of `all`.
- Add `bye` as an alias for `exit`.

### Windows release workflow

- Move checkout, Python setup, and artifact actions to Node.js 24.
- Add a validation-only mode that builds and transfers artifacts without staging a release.

## 3.8.0

Adds bare CLI commands, unattended execution and JSON output, preview options, per-session logs, incremental local artwork refresh, and faster repeat cache checks. [Release and downloads](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/releases/tag/3.8.0) · [Changes since 3.7.0](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/3.7.0...3.8.0)

### 3.7.8

- Save a timestamped text transcript for each session under the downloader data directory. Logging is on by default and configurable with the new Boolean settings command.

### 3.7.7

- Fast-path verified cached images using file metadata. Existing cache entries learn their metadata after one byte-level check.

### 3.7.6

- Add JSON image results and exit status handling for unattended runs.
- Add incremental refresh of installed artwork from changed local sources with `artsources sync`.
- Add a Windows release workflow that builds from a tag, tests the package, and stages the executable and SHA-256 checksum.

### 3.7.5

- Add `--preview`, `--dry-run`, and `-dry` to deck, bulk, alternate, prerelease, purge, and historical artwork workflows.

### 3.7.4

- Run a command or command chain from executable arguments without entering the interactive prompt.

### 3.7.3

- Accept relative and absolute YDK paths in the `deck` command.

### 3.7.2

- Use bare command names and run deck downloads explicitly with `deck <name>`.

### 3.7.1

- Add offline artwork diagnostics with `/why` and local source checks with `/artsources check`.
- Track historical verification and add `/errata preview`, `pin`, and `unpin`.
- Report time by step for bulk commands.

## 3.7.0

Adds recursive local artwork sources for regular downloads and alternate art, verifies English historical scans against EDOPro card text, and improves the interactive CLI with Tab completion and source-aware progress. [Release and downloads](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/releases/tag/3.7.0) · [Changes since 3.6](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/3.6...3.7.0)

### 3.6.17

- Add `/errata --yugipedia` to enable Yugipedia for a single historical artwork lookup.

### 3.6.16

- Use registered local artwork for bulk downloads, decks, Field Spell crops, and prerelease lookups when YGOPRODeck cannot supply a usable image.
- Bulk commands temporarily unpack each needed archive once. Targeted requests read only matching members.

### 3.6.15

- Recursively discover local artwork and supported archives in registered source folders.

### 3.6.14

- Show the active artwork source and download step in live progress, including the catalogue, card, crop, and prerelease stages of `/all`.

### 3.6.13

- Show minutes and hours in progress timers and elapsed-time summaries.

### 3.6.12

- Add Tab completion for canonical commands, modifiers, and supported arguments in the interactive prompt. Piped input continues to work.

### 3.6.11

- Make `/alt` the canonical command and let `--yugipedia` override the saved setting for that run.

### 3.6.10

- Make Yugipedia opt-in for `/altarts`, add CLI settings for source paths and Yugipedia access, and hide command aliases from the main help list.

### 3.6.9

- Use validated exact-ID JPEGs from the optional local artwork archive for missing or stock EDOPro alternate artwork.

### 3.6.8

- Show elapsed time on live progress, compact batch summaries, and at the end of each command.

### 3.6.7

- Match English Yugipedia errata entries against historical EDOPro text before ranking scans. Revisit previously installed images when a verified replacement is available.

### 3.6.6

- Exclude anime and video-game cards and their local artwork aliases from download and cleanup commands.

### 3.6.5

- Discover alternate and extended artwork from local EDOPro databases and YGOPRODeck even when neither image exists in `pics`. Explicit passcodes keep the scan targeted.

### 3.6.4

- Check untracked alternate images against the official EDOPro image for the exact ID before attempting an HD replacement. Preserve unverified images and selected overrides.

### 3.6.3

- Add `/help <command>` and card lookup links via `/ygoprodeck <ID> [more IDs]` and `/yugipedia <ID> [more IDs]`.

### 3.6.2

- Run alternate and extended artwork discovery separately via `/altarts` to keep slow Yugipedia scans out of `/all` and `/allnoprerelease`.

### 3.6.1

- Cache Yugipedia file metadata and use RecentChanges to expire changed artwork lookup entries ahead of their 30-day expiry.

## 3.6.0

Adds verified Yugipedia artwork fallbacks for EDOPro aliases, broader prerelease matching, and concurrent YGOPRODeck downloads. The artwork guide documents the lookup order and verification checks. [Release and downloads](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/releases/tag/3.6) · [Changes since 3.5.0](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/3.5.0...3.6)

### 3.5.6

- Handle palette transparency explicitly when converting artwork for matching or JPEG output.

### 3.5.5

- Use existing EDOPro alias mappings and stock illustrations to verify Yugipedia scans from the parent card page or gallery when YGOPRODeck has no exact artwork match.

### 3.5.4

- Search Yugipedia card pages alongside galleries. Use confirmed extended scans under their variant IDs and keep Field Spell crops separate from full-card scans.

### 3.5.3

- Kept YGOPRODeck artwork first regardless of language. Yugipedia can use Japanese prints when suitable English artwork is unavailable.
- Added prerelease gallery lookup by Japanese set number when local and published card names differ. Confirmed extended printings stay separate from base artwork.
- `/altarts` checks for known missing extended variants before reporting misses and leaves historical IDs to `/errata`.

### 3.5.2

- Raised the experimental YGOPRODeck image rate to 20 starts per rolling second with up to 32 overlapping transfer jobs. Card data and other image hosts retain separate pacing and cooldowns.

### 3.5.1

- Parallelized independent YGOPRODeck alternate-art lookups with up to eight workers under a shared 20-request-per-second card-data limit.
- Reused the sync catalogue in `/all` and `/allnoprerelease`. The bulk-only fallback derives card and crop lists from one catalogue request.

## 3.5.0

Adds prerelease, historical, and extended artwork workflows, Yugipedia fallback, separate purge modes, and live command progress. [Release and downloads](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/releases/tag/3.5.0) · [Changes since 3.4.0](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/3.4.0...3.5.0)

### 3.4.20

- Added `/clear` to reset the downloader database, including sync history, caches, and saved artwork selections. Existing images and configuration files stay in place.

### 3.4.19

- Moved Over Frame and Extended Art downloads into `/altarts` and retired `/overframe` and `/extendedart`.

### 3.4.18

- Added `/overframe` and `/extendedart` for confirmed Yugipedia extended artwork under existing EDOPro alternate passcodes. The bulk setup also runs this check after alternate artwork.

### 3.4.17

- Excluded EDOPro entries marked TBR from artwork lookups, downloads, sync, and cleanup, including mixed labels such as Anime/TBR.

### 3.4.16

- Moved the full stock EDOPro scan to `/purgeheavy` and restored `/purge` to obsolete prerelease copies. Both support preview mode and preserve custom or unverified files.

### 3.4.15

- Added semicolon chaining for commands and deck names entered at the CLI prompt.

### 3.4.14

- Added a live terminal status line to commands. Download and artwork batches show their counters, and commands without a known total show elapsed time. Regular logs stay visible.

### 3.4.13

- `/purge` shows live counters and caches stock EDOPro hashes before checking removal candidates. Comparison images stay in memory. Other providers use existing download records or on-demand comparison for obsolete prereleases.

### 3.4.12

- Purge removes confirmed stock EDOPro images and obsolete provider-sourced prerelease copies with usable replacements. It preserves custom or unverified images and caches confirmed Project Ignis file hashes.

### 3.4.11

- Yugipedia downloads continue through ranked candidates when an image is missing.

- `/errata` installs ranked English scans for pre-errata entries. Common and Rare tie, and recent sets rank first within a rarity tier. Installation messages show the set code, with separate Pre-Errata and GOAT groups.
- Added a Yugipedia fallback for unavailable YGOPRODeck images with matching gallery files and suitable dimensions.

### 3.4.10

- `/errata` prioritizes Common, Rare, Super Rare, then Ultra Rare English printing scans. It can install a scan from a GOAT-era North American set automatically. Pre-errata downloads without documented matching text still require review.

### 3.4.9

- `/errata` now searches Yugipedia galleries in batches and caches results for 30 days. It reports candidate scans or a base-card link when a gallery is unavailable.

### 3.4.8

- Extended `/errata` to local `(GOAT)` entries and verified the Yugipedia `LON-063` scan for Summoner of Illusions.

### 3.4.7

- Switched `/errata` to verified Yugipedia printing scans, using the shared image pacing, a descriptive user agent, and the local image cache.

### 3.4.6

- Renamed `/pre-errata` to `/errata`.
- Added YGOPRODeck card-page links to unavailable artwork messages when the catalogue entry can be identified.

### 3.4.5

- Added `/pre-errata [ID ...]` for verified historical YGOPRODeck images, starting with Elder Entity Norden and Mind Master. The command skips images that have changed since verification.

### 3.4.4

- Added `/silent` for compact download progress with a spinner, counter, and current activity. The modifier can be combined with `/force`.
- Added blank lines between download stages, image details, progress updates, batch summaries, and the next command prompt.

### 3.4.3

- Added prerelease artwork processing to `/all`, after bulk cards and Field Spell crops and before the alternate-art scan. Added `/allnoprerelease` for the previous workflow and kept standalone `/prerelease`.

### 3.4.2

- Prerelease downloads now use the same released artwork identified by `/purge preview` to refresh existing obsolete copies. Purged copies stay absent while the released image is usable.

### 3.4.1

[Release and downloads](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/releases/tag/3.4.1) · [Changes since 3.4.0](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/3.4.0...3.4.1)

- Added `/prerelease [ID ...]` and automatic prerelease artwork mapping for deck downloads using the local `repositories/delta-bagooska` databases. The downloader uses explicit YGOPRODeck passcodes first and falls back to unambiguous exact names. Card-back placeholders are still rejected.

## 3.4.0

Includes the source layout changes, improved crop diagnostics, `/purge`, and `/checkupdate` from the entries below. [Release and downloads](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/releases/tag/3.4.0) · [Changes since 3.3.0](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/3.3.0...3.4.0)

### 3.3.4

- Added `/checkupdate` to compare the running version with the latest published GitHub release and link to an available update.

### 3.3.3

- Added `/purge` to remove obsolete prerelease image files with usable replacements under their released passcodes. `/purge preview` lists the candidates.
- Preserved prerelease IDs used in decks, known artwork aliases, and entries without a confirmed TCG or OCG release. Retired images are recorded in the manifest.

### 3.3.2

- Improved `/cleanexif` diagnostics for invalid crops and HTTP error pages saved as JPEGs.
- Extended `/auditpics` to remove HTML files saved as images and record the affected IDs as unavailable.

### 3.3.1

- Moved the Python package and its tests under `src/edopro_hd_downloader/` and `tests/`. The source launcher is now `python -m edopro_hd_downloader` after an editable install.
- Updated PyInstaller and the build guide for the new paths.

## 3.3.0

The first GitHub release of the fork includes a Windows x64 executable, the license, and the executable's SHA-256 checksum in the release notes. [Release and downloads](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/releases/tag/3.3.0) · [Changes since 3.2.0](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/3.2.0...3.3.0) · [Full diff from upstream 2.3](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/2.3...3.3.0)

### 3.2.7

- Added progress updates and elapsed time to download and sync batches. The final summary separates new files, replacements, cache hits, revalidations with unchanged files, unavailable images, skips, and failures.
- Paused batches print partial totals so the last reported count shows how far the batch got.

### 3.2.6

- Excluded Rush Duel from regular downloads, sync, and alternate-art discovery using YGOPRODeck format metadata and Project Ignis passcodes. Existing Rush Duel artwork stays in place.
- Added detection for recognized card-back placeholders, including resized or recompressed copies of the known variants. Missing URLs and unusable image responses are recorded as unavailable in SQLite.
- Added `/auditpics` to remove recognized placeholders from local card and Field Spell images and correct their database status.
- Added CLI details for unavailable images, including the filename, passcode, card name when available, and reason. A failed refresh preserves a usable local picture. Ordinary downloads skip a recently unavailable URL for a day.

### 3.2.5

- Fixed alternate-art scans that stopped when YGOPRODeck returned a JSON HTTP 400 response for a batch with no catalogue matches.
- Lookup batches affected by transient failures remain eligible for retry. The scan continues with subsequent batches.
- Field Spell crop URLs that return HTTP 404 are reported as unavailable while the rest of the bulk download continues.

### 3.2.4

- Separated the EDOPro root from the downloader state folder. The default layout writes card images to the top-level `pics/` and Field Spell artwork to `pics/field/`. Decks, local card databases, and legacy trackers are read from the EDOPro root.
- Added `edopro_directory` to the TOML config. It defaults to `"."`, the directory containing the config. The SQLite database and optional artwork override manifest stay under the configured `working_directory`.

### 3.2.3

- Introduced `edopro-hd-downloader-config.toml`, created beside the executable or source launcher on first run. Relative paths resolve from the config file, and absolute paths are also supported.
- Set the initial state directory name to `edopro-hd-downloader` and standardized the packaged Windows executable name as `edopro-hd-downloader.exe`.

### 3.2.2

- Added the checked-in PyInstaller spec so Windows builds embed the icon automatically. The documented command and the Makefile use the same build recipe.

### 3.2.1

- Added the cropped **Conduction Warrior Plasma Magnum** artwork as the Windows executable icon. The build guide credits the image source.

## 3.2.0

[Changes since 3.1.0](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/3.1.0...3.2.0)

- Updated `/help` with guidance for first-time downloads and examples for sync and artwork commands. Added `/man` and `/manual` as aliases.
- Documented native PyInstaller builds for Windows, macOS, and Linux, including how to distribute the executable with its license and checksum.
- Added CLI regression tests for staged downloads, force behavior, cooldowns, and help aliases.

### 3.1.1

- Changed `/all` to initialize the sync catalogue when needed, download card images and Field Spell crops, then scan for missing alternate artwork.
- Added `/allbase` for the original bulk-only workflow. `/force` works with both single downloads and staged commands.

## 3.1.0

[Changes since 3.0](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/3.0...3.1.0)

- Expanded alternate-art discovery with fallbacks for image IDs and card families absent from the cached catalogue. Lookup results are cached against the catalogue version.
- Split the detailed [usage](docs/usage.md) and [artwork](docs/artwork.md) guides out of the README and added a quick usage section.

### 3.0.3

- Added `/altarts [ID ...]` to find missing artwork from YGOPRODeck image lists, existing numeric filenames in `pics/`, and alternate passcode relationships in local EDOPro card databases. Existing images are preserved.

### 3.0.2

- Added lossless EXIF removal for Field Spell crops and `/cleanexif` for existing crops. The image data is kept intact and other JPEG metadata such as XMP is preserved.

### 3.0.1

- Added concurrent image transfers for ordinary downloads and sync. Up to four jobs overlap while all image request starts share the same pacing.

## 3.0.0

First version of the Silly fork, tagged `3.0`. [Changes from NiiMiyo 2.3](https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/compare/2.3...3.0)

- Replaced the text trackers with SQLite and added one-time import of v2.x tracker entries. Cached images are checked before imported entries are trusted.
- Added `/sync` to cache the YGOPRODeck catalogue, detect new or changed images and card localization, and persist targeted refresh and follow-up work. Added refresh commands for a card or set and support for HTTP conditional requests when the server supplies validators.
- Added JPEG validation, hashing, atomic image writes, timeouts, request pacing, and server cooldown handling.
- Added `/art` and an example manifest for persistent printing-specific overrides. A verified local or HTTPS JPEG can be selected for a card passcode, including an Extended Art or Over Frame printing whose image is available separately.
- Refreshed and pinned runtime and build dependencies separately. Added regression coverage for legacy migration, sync, and artwork selection. Fixed `/exit` for PyInstaller builds.
