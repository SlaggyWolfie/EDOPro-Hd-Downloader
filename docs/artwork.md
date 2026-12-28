# Card artwork

## How a download finds an image

| Situation | Lookup order |
| --- | --- |
| Ordinary cards and Field Spells | Selected `art` override where applicable, then YGOPRODeck, then a suitable Yugipedia scan if the primary image is unavailable. |
| Alternate and extended art | Exact YGOPRODeck image IDs, then confirmed extended printings, then Yugipedia scans verified against stock artwork for unresolved aliases. |
| Prerelease IDs | Usable released artwork already on disk where there is a retirement match, then YGOPRODeck ID or name matching, then Yugipedia name or Japanese set-number lookup. |
| Historical text | Reviewed Yugipedia scans first, then ranked English printing candidates for `errata`. |

A usable YGOPRODeck image wins regardless of its language, including over an English Yugipedia scan. For ordinary Yugipedia fallback, English and Asian-English scans rank ahead of Japanese scans, then other candidates. The downloader searches both the card gallery and the main article, follows redirects, deduplicates file titles, and checks file metadata before fetching candidates. The main article can expose scans omitted from the gallery API. A missing URL or invalid scan advances the search to the next candidate.

Full-card fallback screens filenames, dimensions and aspect ratio. It accepts JPEG, PNG and WebP scans and converts suitable non-JPEG scans to JPEG. Japanese scans and prerelease searches permit smaller scans than the ordinary default. Field Spell fallback prefers a separate artwork-only file meeting the crop size and shape checks. The verified manifest also supplies native-resolution crop coordinates for Endless Darkness and Satisfaction Pride when no standalone crop is available.

Known card backs are recognized with a coarse color signature that also works for resized or recompressed copies. A missing URL, placeholder or unusable file can be recorded as unavailable in SQLite. The CLI reports the path, name and ID where available, and includes the YGOPRODeck card-page link when the catalogue identifies the card. Ordinary runs avoid retrying the same unavailable image URL for a day; a forced refresh can retry sooner. Rush Duel and TBR IDs are excluded.

## Alternate images

`alt` discovers local artwork aliases from the EDOPro databases, even when neither image is installed. It also checks YGOPRODeck catalogue families with multiple image IDs and uses existing numeric image files to find additional families and avoid repeat downloads. `alt 1861629` does the same for a specific card. A single card record can contain several `card_images` entries. For example, Decode Talker has images `1861629` and `1861630`. The downloader saves missing entries using their own image IDs, so the base image and its alternate can coexist.

The downloader reads nearby alias relationships from local EDOPro `.cdb` files in read-only mode. It also checks prerelease IDs offset by 100 when both rows share a name and a set, even if the variant aliases a released passcode. For IDs it cannot resolve from the catalogue, it sends numeric passcodes in small batches to YGOPRODeck. It caches matches and misses until the catalogue version changes. For existing untracked aliases, the downloader compares the local bytes with the official EDOPro image for that exact ID. If they match, it can replace the stock file with a higher-resolution scan from YGOPRODeck or a verified Yugipedia scan. Custom artwork, unverified files, and selected overrides are kept. The stock file stays in place if there is no verified replacement. EDOPro can offer alternate art when its own database recognizes the corresponding passcode. [YGOPRODeck API guide](https://ygoprodeck.com/api-guide/) · [Project Ignis alias conventions](https://github.com/ProjectIgnis/BabelCDB)

### Token artwork

`alltokens` combines token IDs from EDOPro's local CDBs and YGOPRODeck's token catalogue. CDB aliases identify separate image slots, including IDs far from the base passcode. Artwork processing skips Command Duel, Boss Duel, and Battle Pack or Booster Draft mode entries. Existing mode artwork stays in place. Token scanning also skips the Generic Token placeholder, the Legendary Dragon and other name codes, and the ZEXAL shout selections. Summoned tokens such as Happiña Token and Alchemy Beast Token remain eligible. For an existing low-resolution JPEG, the command verifies that its bytes match stock EDOPro art before trying sources for a larger scan. Bundled scans verified for that exact token ID may use a different illustration. Other stock upgrades require the same illustration. Custom images and printing overrides are preserved. For empty slots, the command uses an explicit YGOPRODeck image ID, a local artwork file indexed under that exact ID, or a bundled verified scan. It follows the configured provider order for stock upgrades. For missing slots, live Yugipedia discovery runs after the exact sources. Enable it in the config or use `alltokens --yugipedia` for one run. Live scans must match the illustration in the stock EDOPro image for that exact slot. If a stock reference or an HD match is unavailable, the slot stays empty. Afterward, it lists the missing image slots and includes generating cards where the local CDB text identifies them. Card names in the terminal and session logs link to known YGOPRODeck entries or a Yugipedia title lookup.

```text
alltokens
alltokens --yugipedia
reveal "Primal Being Token"
```

The missing-token list includes the local ID and known generating cards. An entry can remain missing even if a related card has a scan. Live discovery needs artwork evidence for that token slot. A stock image kept for lack of an eligible upgrade is already installed and does not appear in the missing list.


### Local archive artwork

Add paths to `local_artwork_source_paths` in `edopro-hd-downloader-config.toml`. Relative paths are resolved beside the config file. Paths are tried in list order within the `local_artwork_sources` provider.

```toml
local_artwork_source_paths = ['D:\Card Art\RV02.rar', 'D:\Card Art\484x700.rar', 'D:\Extra Artwork']

# Providers are tried from top to bottom. Set one to false to skip it.
[artwork_sources]
ygoprodeck = true
local_artwork_sources = true
yugipedia_verified = false
yugipedia = false
```

The example shows the default provider order. Move a key earlier to try it sooner and set it to `false` to skip that provider. Omitted keys are appended in default order. Place this table after top-level settings. Run `config` to see the configured order. Use `artsources providers` to list the order and `artsources <provider> enable|disable|toggle` to change one provider without moving it. To use only verified Yugipedia scans, set `yugipedia_verified = true` and `yugipedia = false`.

The verified provider uses exact image mappings shipped as the bundled `verified-scans.toml` package resource. It fetches the listed image directly. Installations need only the executable and their regular config.

The order applies when choosing new or refreshed artwork. Existing cached files can be reused. YGOPRODeck card catalogue lookups still supply metadata and IDs, even when its image provider is disabled. Explicit printing overrides and the historical printing workflow retain their own selection rules. A crop derived from the verified manifest is used when a standalone crop is unavailable from the applicable sources.

The default source list is empty. Use `artsources add <path>`, `artsources list`, and `artsources remove <number or path>` to edit the list from the CLI. Both Yugipedia sources are off by default. `yugipedia enable` sets the general discovery entry in the table. Use `alt --yugipedia` or `errata --yugipedia` to allow general discovery for one run. These controls leave the verified provider's setting in place. Registered folders are searched recursively for images named by EDOPro ID and for supported archives. Within one folder, loose images are tried first, then archives. Each group is searched shallowest first, then by path name. Archives can contain images at the root or in subfolders. `484x700/` is preferred. ZIP works directly. RAR and other archive formats require a compatible `tar` command, such as Windows' built-in BSD tar. Register a newer archive explicitly before its containing folder to give it priority. Place Field Spell crops under a `field` folder, under `field/` inside an archive, or in a dedicated archive such as `Field.rar`.

`alt` uses the priority map for known YGOPRODeck image IDs and eligible CDB aliases. Archive entries must decode as suitable full-card scans and pass the card-back check. The local pack supplies the exact-ID mapping, so verify your source before importing. Existing custom files and overrides are preserved. An exact stock EDOPro file can be replaced when the archive scan has higher resolution.

Regular deck downloads, `all`, and the bulk card and Field Spell commands also use registered artwork sources. The default order tries YGOPRODeck before exact local EDOPro IDs and Yugipedia. Image requests with a recent YGOPRODeck failure can check the local sources immediately.

Bulk commands unpack the image members of an archive into a temporary directory the first time they need one of its images. The unpacked files are reused within that command and cleaned up when it exits. Targeted commands such as `alt 47910941` read only matching archive members.

### Matching EDOPro artwork aliases visually

When a distinct alias has no exact YGOPRODeck artwork ID and no confirmed extended scan was installed, the downloader queries the parent card's Yugipedia article and gallery. It fetches the official Project Ignis images for the alias and its parent as temporary references. It compares a downsampled central illustration region so printing text and borders have less effect. A candidate must closely match the alias and be sufficiently different from the parent. Missing references, card backs and inconclusive comparisons leave the alias unresolved. Only the matching Yugipedia scan is installed in this fallback. Within a command, candidate scans and stock references are downloaded once per URL and reused from a temporary cache. Each alias still gets its own comparison. The cache is removed when the command ends.

For example, Hiita the Fire Charmer `759394` and `759395` both point to `759393` in EDOPro. The shared name alone gives no way to assign the scans. The Japanese `CH02` scan was verified for `759395`, and Decode Talker's Japanese `CCC2` scan was verified for `1861631`. The console reports an unresolved ID when it cannot verify a scan, even if the card has other images online. [Hiita scan](https://yugipedia.com/wiki/File:HiitatheFireCharmer-CH02-JP-OP.png) · [Decode Talker scan](https://yugipedia.com/wiki/File:DecodeTalker-CCC2-JP-OP.png)

## Over Frame and Extended Art

`alt` also checks existing extended-art variant files and can install a confirmed missing variant even when neither image is in `pics/`. Pass a base or variant ID to target a card, for example `alt 24203749` or `alt 24203750`. With `--yugipedia`, it looks for a same-name EDOPro alias at the base passcode plus one and verifies the extended printing against Yugipedia’s card pages and card and set galleries. It preserves a usable YGOPRODeck image already tracked for that exact variant and explicit artwork overrides. For Yugipedia scans it tries English TCG prints first, then Japanese prints. It writes the extended image under the variant’s passcode and refreshes an existing PNG in place. `all` runs `alt` after the bulk and prerelease stages. Run `alt` directly to scan for alternate artwork on its own. When Yugipedia access is enabled, verified files can fill known missing image IDs. The manifest includes native-resolution crop bounds for the Japanese Endless Darkness and Satisfaction Pride scans. [Yugipedia extended art index](https://yugipedia.com/wiki/Extended_art)


An `-EA` filename marker is direct evidence of extended art. The extended-art lookup can also recognize labelled printings in set galleries when the filename has no such marker. For Blue-Eyes Chaos MAXIMUM Dragon, the main article exposes both Japanese scans. The ordinary passcode is `101404027`, and the `-EA` scan belongs under the paired prerelease ID `101404127`. [Blue-Eyes Chaos MAXIMUM Dragon card page](https://yugipedia.com/wiki/Blue-Eyes_Chaos_MAXIMUM_Dragon)

YGOPRODeck exposes alternate image IDs when it has them. Its API can list a printing without supplying that printing’s image or a set-code-to-image mapping. The downloader supports a local list of verified variant images. Copy `art_variants.example.json` to `art_variants.json` inside the configured downloader state directory and add entries shaped like this illustrative example:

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

Provide the verified JPEG yourself as a local path or a direct HTTPS URL. Relative paths resolve from the folder containing `art_variants.json`. Regions are your own labels for distinguishing printings. The sample does not include an image. Select the entry with `art use BLGG-EN137 TCG-EN`. The choice is saved in SQLite and applied to the corresponding `pics/<passcode>.jpg` during later downloads. Back up any custom file you want to keep before using art selection on its passcode. [Konami’s Extended Art announcement](https://www.yugioh-card.com/eu/the-yu-gi-oh-trading-card-game-launches-even-more-extended-art-cards-in-battles-of-legend-glorious-gallery/) · [Project Ignis FAQ](https://projectignis.github.io/faq.html)

## Prerelease artwork

Run `prerelease` to scan local regular prerelease cards or `prerelease <ID ...>` to target specific ones. Deck downloads use the same mapping for known local prerelease IDs. The downloader reads `.cdb` files under `repositories/delta-bagooska` in read-only mode.

A matching YGOPRODeck card or image passcode takes priority, followed by its explicit prerelease passcode and then a unique exact match on a current or former card name. It saves the image under the local prerelease passcode so EDOPro can find it. Field Spell crops are included in `prerelease` when available. If YGOPRODeck cannot provide a usable image, the downloader can use the Japanese set number from compatible EDOPro prerelease IDs to find the current Yugipedia card page and gallery. It tries English scans first within Yugipedia, then Japanese scans. Unmatched IDs, card backs, and other invalid responses are reported without saving a placeholder.

The name lookup compares Unicode-normalized, case-insensitive names with collapsed whitespace. It uses both the current name and the beta name when YGOPRODeck supplies one. A name match must identify a single record, and a distinct alias cannot inherit its parent's scan solely through that match. An exact artwork ID takes priority over the record's primary image.

When a database filename supplies a pack prefix, such as `prerelease-paso.cdb`, the downloader can derive a Japanese printing code from the local prerelease ID and resolve the Yugipedia redirect. This helps when EDOPro's temporary translation differs from the published name. A same-name entry 100 IDs below the variant in the same pack identifies the prerelease pairing. The variant lookup restricts the scan to that pack and looks for the extended marker. Two explicitly confirmed `IMPH` scans use filenames without the usual marker, so the variant lookup allows those exact files and the base lookup excludes them.

Where `purge --preview` identifies usable released artwork, `prerelease` refreshes any existing obsolete copies from that local file. When the old file is absent, the released copy is used as the reason to skip the prerelease download. The old ID stays absent. `purge` remains the command that removes obsolete images. [YGOPRODeck API guide](https://ygoprodeck.com/api-guide/) · [Project Ignis passcode conventions](https://github.com/ProjectIgnis/BabelCDB#guidelines-for-passcodes)

## Pre-errata images

Use `errata` to scan local EDOPro databases for entries marked `(Pre-Errata)` or `(GOAT)`, or `errata 17412731 96782896` to target Elder Entity Norden and Mind Master. The verified scans are from `CT12-EN003` and `TDGS-EN016` respectively. For Summoner of Illusions (GOAT), `errata 504700184` installs the verified `LON-063` scan. Images are saved as JPEGs under the EDOPro pre-errata IDs in `pics/`.

The downloader tries checksum-pinned reviewed scans first. For other cards, it retrieves Yugipedia's English errata table and compares each text version with the historical description in EDOPro. It normalizes typography and wiki markup while preserving the words and rules punctuation. Only scans linked to a matching text version are ranked. GOAT scans must also be from an eligible North American set available by SJC Indianapolis in August 2005. For Pre-Errata entries, Common and Rare share the first tier, followed by Super Rare and Ultra Rare, with newer known set dates preferred within each tier.

A verified scan can replace an older selection, and unavailable files fall through to the next text-matched candidate. If none qualifies, the downloader keeps any existing image and reports the ID as unverified. A differently worded CDB description or an incomplete errata table can leave a card unresolved. Install messages show the set code. [GOAT card pool](https://www.goatformat.com/cardpool.html)

Yugipedia gallery lists, title redirects, parsed set pages, and file URLs and dimensions are cached for 30 days. While artwork lookups are active, the downloader checks RecentChanges at most once a day and expires matching cache entries. It refreshes those entries the next time it needs them. Installed scans are kept in place. Gallery and image requests share a one-request-per-second limit and send a contact link in the user agent. [Yugipedia API policy](https://yugipedia.com/wiki/Yugipedia:API)

## Keeping artwork current

`sync` refreshes the catalogue and queues image checks for cards whose tracked data or release timing changed. Image checks can reuse HTTP validators and compare the resulting bytes before writing. A targeted `sync card <ID>` or `sync set <name or code>` lets you refresh a card or printing when its localization or art changes. A server-side image replacement without a corresponding catalogue change may require that targeted check. SQLite also records successful image sources and digests, so a valid cached Yugipedia fallback can be reused.

The YGOPRODeck card-data API and image CDN have separate limits. Image transfers can overlap up to 32 jobs, with at most 20 YGOPRODeck image starts in a rolling second. Yugipedia and stock reference fetches use the slower shared request gate. The downloader honors server cooldowns and caches Yugipedia page lookups to limit repeat requests.

## Obsolete prerelease images

Run `purge --preview` to list the files `purge` would delete. The command uses YGOPRODeck's prerelease-to-release mappings for regular TCG and OCG cards. It requires a usable local image for the released passcode and checks card images and Field Spell crops separately.

Obsolete prerelease files qualify when they can be attributed to YGOPRODeck, Yugipedia, or EDOPro. Use `purgeheavy` to also scan the card and Field Spell folders for stock Project Ignis images. These can be removed even without a released replacement. Its preview command is `purgeheavy --preview`. The command shows counters as it hashes local files, caches missing stock hashes, and checks sources. Stock comparison images are fetched into memory and discarded. Their verified hashes are cached even when the local file differs. Existing YGOPRODeck and Yugipedia records are reused, and only obsolete prereleases need additional probes of those providers. Custom and unverified files are kept. [EDOPro image downloader](https://github.com/edo9300/edopro/blob/master/gframe/image_downloader.cpp)

It preserves IDs used in your decks, IDs still referenced by catalogue cards or images, and local alternate or special-format IDs. Files with incomplete or ambiguous mappings stay in place. Retired files are removed from the download manifest and skipped by ordinary downloads. [Project Ignis passcode conventions](https://github.com/ProjectIgnis/BabelCDB#guidelines-for-passcodes)

## EXIF in Field Spell crops

The downloader removes EXIF from newly fetched Field Spell JPEGs in `pics/field` without recompressing the image. Run `cleanexif` to apply that to existing Field Spell JPEGs without making any network requests. The command reports the bytes saved, skips unreadable or invalid images, and preserves HTTP validators for tracked files. XMP and other non-EXIF segments are kept. Removing EXIF also removes any EXIF orientation tag and embedded thumbnail.

In the sample checked for this project, full-card JPEGs contained no EXIF. Some crops had only a tiny block, while crops with embedded thumbnails saved several KiB each. Full-card JPEGs keep their original bytes.

Verified Konami previews for Ka Diabound (`100466101`) and Burn Stream of Destruction (`101404169`) use the bundled verified-scans setting. The official previews are 240 × 350. The downloader tries exact artwork sources first and can use a preview to fill an empty slot or upgrade a smaller, byte-verified stock file. `alt` can upgrade an installed preview when a larger exact image becomes available. Custom images and printing overrides stay in place.

Use `alt 10000100` to get the verified English Black Luster Soldier Normal Monster scan. EDOPro assigns this card an internal ID because the printing has no official password. The verified source can fill an empty slot or upgrade an exact stock image. The Ritual Monster has its own artwork slot.
