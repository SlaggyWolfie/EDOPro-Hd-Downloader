# Card artwork

## Alternate images

`/altarts` reads numeric JPEG and PNG filenames directly under `pics` and finds the corresponding cards in the cached YGOPRODeck catalogue. `/altarts 1861629` does the same for a specific card. A single card record can contain several `card_images` entries. For example, Decode Talker has images `1861629` and `1861630`. The downloader saves missing entries using their own image IDs, so the base image and its alternate can coexist.

The downloader reads nearby alias relationships from local EDOPro `.cdb` files in read-only mode. For IDs it cannot resolve from the catalogue, it sends numeric passcodes in small batches to YGOPRODeck. It caches matches and misses until the catalogue version changes. Existing numeric files, including PNGs, are preserved by this command. EDOPro can offer alternate art when its own database recognizes the corresponding passcode. [YGOPRODeck API guide](https://ygoprodeck.com/api-guide/) · [Project Ignis alias conventions](https://github.com/ProjectIgnis/BabelCDB)

## Over Frame and Extended Art

`/altarts` also checks existing extended-art variant files and can install a confirmed missing variant when its base image is in `pics/` or its variant ID is requested. Pass a base or variant ID to target a card, for example `/altarts 24203749` or `/altarts 24203750`. The command looks for a same-name EDOPro alias at the base passcode plus one and verifies the extended printing against Yugipedia’s card pages and card and set galleries. It preserves a usable YGOPRODeck image already tracked for that exact variant and explicit artwork overrides. For Yugipedia scans it tries English TCG prints first, then Japanese prints. When an EDOPro alias has no exact YGOPRODeck match, Yugipedia scans can also be verified by comparing their illustrations against the stock alias and base images. Only a higher-quality Yugipedia scan that matches the alias is installed. It writes the extended image under the variant’s passcode and refreshes an existing PNG in place. The standard bulk workflow checks this after alternate artwork. [Yugipedia extended art index](https://yugipedia.com/wiki/Extended_art)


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

Provide the verified JPEG yourself as a local path or a direct HTTPS URL. Relative paths resolve from the folder containing `art_variants.json`. Regions are your own labels for distinguishing printings. The sample does not include an image. Select the entry with `/art use BLGG-EN137 TCG-EN`. The choice is saved in SQLite and applied to the corresponding `pics/<passcode>.jpg` during later downloads. Back up any custom file you want to keep before using art selection on its passcode. [Konami’s Extended Art announcement](https://www.yugioh-card.com/eu/the-yu-gi-oh-trading-card-game-launches-even-more-extended-art-cards-in-battles-of-legend-glorious-gallery/) · [Project Ignis FAQ](https://projectignis.github.io/faq.html)

## Prerelease artwork

Run `/prerelease` to scan local regular prerelease cards or `/prerelease <ID ...>` to target specific ones. Deck downloads use the same mapping for known local prerelease IDs. The downloader reads `.cdb` files under `repositories/delta-bagooska` in read-only mode.

A matching YGOPRODeck card or image passcode takes priority, followed by its explicit prerelease passcode and then a unique exact match on a current or former card name. It saves the image under the local prerelease passcode so EDOPro can find it. Field Spell crops are included in `/prerelease` when available. If YGOPRODeck cannot provide a usable image, the downloader can use the Japanese set number from compatible EDOPro prerelease IDs to find the current Yugipedia card page and gallery. It tries English scans first within Yugipedia, then Japanese scans. Unmatched IDs, card backs, and other invalid responses are reported without saving a placeholder.

Where `/purge preview` identifies usable released artwork, `/prerelease` refreshes any existing obsolete copies from that local file. When the old file is absent, the released copy is used as the reason to skip the prerelease download. The old ID stays absent. `/purge` remains the command that removes obsolete images. [YGOPRODeck API guide](https://ygoprodeck.com/api-guide/) · [Project Ignis passcode conventions](https://github.com/ProjectIgnis/BabelCDB#guidelines-for-passcodes)

## Pre-errata images

Use `/errata` to scan local EDOPro databases for entries marked `(Pre-Errata)` or `(GOAT)`, or `/errata 17412731 96782896` to target Elder Entity Norden and Mind Master. The verified scans are from `CT12-EN003` and `TDGS-EN016` respectively. For Summoner of Illusions (GOAT), `/errata 504700184` installs the verified `LON-063` scan. Images are saved as JPEGs under the EDOPro pre-errata IDs in `pics/`.

The downloader uses a list of reviewed scans and checks each file's checksum before installing it. Existing verified copies are reused. For unverified entries, the downloader searches Yugipedia galleries and lists candidate files when you specify an ID. It gives a YGOPRODeck link using the official base passcode when it cannot find gallery images. English printing candidates are ranked Common, Rare, Super Rare, then Ultra Rare. GOAT entries can install a scan automatically from a North American set available at SJC Indianapolis in August 2005. Set eligibility alone does not verify the printed effect. Pre-errata entries use a confirmed scan when available. Otherwise, the downloader tries English candidates ranked by rarity tier and then newest known TCG set date. Common and Rare share the first tier. An automatic selection without confirmed historical text is labeled as such. Install messages show the set code. [GOAT card pool](https://www.goatformat.com/cardpool.html)

Gallery results are cached for 30 days. Gallery and image requests share a one-request-per-second limit and send a contact link in the user agent. [Yugipedia API policy](https://yugipedia.com/wiki/Yugipedia:API)

## Obsolete prerelease images

Run `/purge preview` to list the files `/purge` would delete. The command uses YGOPRODeck's prerelease-to-release mappings for regular TCG and OCG cards. It requires a usable local image for the released passcode and checks card images and Field Spell crops separately.

Obsolete prerelease files qualify when they can be attributed to YGOPRODeck, Yugipedia, or EDOPro. Use `/purgeheavy` to also scan the card and Field Spell folders for stock Project Ignis images. These can be removed even without a released replacement. Its preview command is `/purgeheavy preview`. The command shows counters as it hashes local files, caches missing stock hashes, and checks sources. Stock comparison images are fetched into memory and discarded. Their verified hashes are cached even when the local file differs. Existing YGOPRODeck and Yugipedia records are reused, and only obsolete prereleases need additional probes of those providers. Custom and unverified files are kept. [EDOPro image downloader](https://github.com/edo9300/edopro/blob/master/gframe/image_downloader.cpp)

It preserves IDs used in your decks, IDs still referenced by catalogue cards or images, and local alternate or special-format IDs. Files with incomplete or ambiguous mappings stay in place. Retired files are removed from the download manifest and skipped by ordinary downloads. [Project Ignis passcode conventions](https://github.com/ProjectIgnis/BabelCDB#guidelines-for-passcodes)

## EXIF in Field Spell crops

The downloader removes EXIF from newly fetched Field Spell JPEGs in `pics/field` without recompressing the image. Run `/cleanexif` to apply that to existing Field Spell JPEGs without making any network requests. The command reports the bytes saved, skips unreadable or invalid images, and preserves HTTP validators for tracked files. XMP and other non-EXIF segments are kept. Removing EXIF also removes any EXIF orientation tag and embedded thumbnail.

In the sample checked for this project, full-card JPEGs contained no EXIF. Some crops had only a tiny block, while crops with embedded thumbnails saved several KiB each. Full-card JPEGs keep their original bytes.
