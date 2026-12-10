from collections import defaultdict
from contextlib import closing
from datetime import date
from pathlib import Path
import re
import sqlite3
from time import time
from typing import NamedTuple
import unicodedata
from urllib.parse import urlsplit

import requests

from edopro_hd_downloader import config
from edopro_hd_downloader.console import progress_iter
from edopro_hd_downloader.card_identity import is_rush_id, is_ignored_id
from edopro_hd_downloader.commands.typing import DownloadCard
from edopro_hd_downloader.console import detail
from edopro_hd_downloader.prerelease_retirement import (
    picture_index,
    refresh_prerelease_image,
    released_image,
    retirement_mappings,
)
from edopro_hd_downloader.sync import read_catalogue, update_catalogue
from edopro_hd_downloader.tracker import RETIRED_REASON, image_path, image_record, mark_unavailable
from edopro_hd_downloader.web_access.downloader import ImageRequest, Outcome, fallback_after_recent_miss, card_request, install_archive_fallback, install_yugipedia_fallback
from edopro_hd_downloader.web_access.placeholders import is_card_back
from edopro_hd_downloader.web_access.request_helper import DownloadPaused
from edopro_hd_downloader.web_access.yugipedia import VERIFIED_SCANS, resolve_wiki_title

DELTA_DATABASES = Path("repositories/delta-bagooska")
TYPE_FIELD = 0x80000
# These two Japanese scans are explicitly listed as extended printings in IMPH.
# Their gallery filenames do not carry the usual EA marker.
CONFIRMED_EXTENDED = {
    "IMPH-JP030": "File:TheWingedDragonofRaSunGodofDarkness-IMPH-JP-PScR.png",
    "IMPH-JP048": "File:KingofBeastsRisenfromtheValleyofFlames-IMPH-JP-PScR.png",
}


class PrereleaseCard(NamedTuple):
    name: str
    field: bool
    alias: int
    set_code: str | None = None


def read_prerelease_cards():
    cards = defaultdict(set)
    for path in sorted(DELTA_DATABASES.glob("*.cdb")):
        match = re.fullmatch(r"prerelease-([a-z0-9]{3,5})", path.stem, re.IGNORECASE)
        set_code = match[1].upper() if match else None
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                rows = db.execute("""
                    SELECT datas.id, texts.name, datas.type, datas.alias
                    FROM datas JOIN texts ON texts.id = datas.id
                    WHERE datas.ot IN (256, 257, 258, 259)
                """)
                for card_id, name, card_type, alias in rows:
                    if name and not (is_rush_id(card_id) or is_ignored_id(card_id)):
                        cards[card_id].add(PrereleaseCard(name, bool(card_type & TYPE_FIELD), alias, set_code))
        except sqlite3.Error as error:
            print(f"Could not read prerelease card data from {path}: {error}")
    return cards


def name_key(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def index_catalogue(catalogue):
    direct, beta, names = defaultdict(dict), defaultdict(dict), defaultdict(dict)
    for record in catalogue:
        card_id = record["id"]
        for image_id in {card_id, *(image["id"] for image in record["images"])}:
            direct[image_id][card_id] = record
        if record.get("beta_id"):
            beta[record["beta_id"]][card_id] = record
        for name in (record["name"], record.get("beta_name")):
            if name:
                names[name_key(name)][card_id] = record
    return direct, beta, names


def match_record(card, entries, indexes):
    direct, beta, names = indexes
    records = direct.get(card.card_id) or beta.get(card.card_id)
    if not records:
        records = {}
        for entry in entries:
            # A named alternate must not silently inherit the image of its base card.
            for card_id, record in names.get(name_key(entry.name), {}).items():
                if entry.alias and (card_id == entry.alias or any(
                    image["id"] == entry.alias for image in record["images"]
                )):
                    continue
                records[card_id] = record
    if len(records) != 1:
        return None
    return next(iter(records.values()))


def match_source(card, record):
    if not record:
        return None
    if card.artwork and not record["field"]:
        return None
    images = record["images"]
    specific = next((image for image in images if image["id"] == card.card_id), None)
    primary = next((image for image in images if image["id"] == record["id"]), None)
    image = specific or primary or (images[0] if len(images) == 1 else None)
    field = "image_url_cropped" if card.artwork else "image_url"
    source = image.get(field) if image else None
    if source:
        url = urlsplit(source)
        if url.scheme == "https" and url.netloc == "images.ygoprodeck.com":
            return source
    return None


def prerelease_gallery(db, card, entries, prerelease, matched_card):
    names = {entry.name for entry in entries}
    name = matched_card["name"] if matched_card else next(iter(names)) if len(names) == 1 else None
    sets = {entry.set_code for entry in entries}
    prefix = next(iter(sets)) if len(sets) == 1 else None
    options = {"allow_small": True}
    number = card.card_id % 1000
    if not prefix or not 1 <= number <= 199:
        return name, options
    variant = number > 100 and any(
        entry.set_code == prefix and entry.name in names
        for entry in prerelease.get(card.card_id - 100, ())
    )
    if number > 100 and not variant:
        return name, options
    printing = f"{prefix}-JP{number % 100:03}"
    confirmed = CONFIRMED_EXTENDED.get(printing)
    if variant:
        options["extended"] = True
        if confirmed:
            options["required_file"] = confirmed
    elif confirmed:
        options["excluded_file"] = confirmed
    options["preferred_set"] = prefix
    if not matched_card and config.yugipedia_available():
        try:
            name = resolve_wiki_title(db, printing) or name
        except (DownloadPaused, OSError, ValueError, KeyError, requests.RequestException):
            pass
    return name, options


def resolve_prerelease_batch(db, cards):
    if not cards:
        return cards, {}
    prerelease = read_prerelease_cards()
    if not any(card.card_id in prerelease for card in cards):
        return cards, {}
    try:
        update_catalogue(db, int(time()))
    except (OSError, ValueError, KeyError, IndexError, requests.RequestException) as error:
        print(f"Could not refresh the YGOPRODeck catalogue. Using saved data if available. {error}")

    catalogue = read_catalogue(db)
    indexes = index_catalogue(catalogue)
    selected = {row["passcode"] for row in db.execute("SELECT passcode FROM overrides")}
    requested = {card.card_id for card in cards if card.card_id in prerelease}
    try:
        replacements = retirement_mappings(catalogue, date.today().isoformat(), requested=requested, selected=selected)
    except (OSError, sqlite3.Error) as error:
        print(f"Could not check local prerelease protections. {error}")
        replacements = {}
    pictures = {}
    candidates = []
    sources = {}
    missing = superseded = refreshed = unchanged = failed = yugipedia = archived = 0
    with db:
        for card in progress_iter(cards, "Prerelease: matching YGOPRODeck and local IDs"):
            entries = prerelease.get(card.card_id)
            if entries is None:
                candidates.append(card)
                continue
            record = replacements.get(card.card_id)
            if record:
                if card.artwork not in pictures:
                    pictures[card.artwork] = picture_index(Path("pics/field" if card.artwork else "pics"))
                indexed = pictures[card.artwork]
                replacement = released_image(record, card.artwork, indexed)
                if replacement:
                    old_files = indexed.get(card.card_id, ())
                    if not old_files:
                        superseded += 1
                    for old in sorted(old_files):
                        try:
                            if refresh_prerelease_image(db, old, replacement):
                                refreshed += 1
                                detail(f"{old.as_posix()} - {record['name']} - refreshed from {replacement.as_posix()}.")
                            else:
                                unchanged += 1
                        except (OSError, ValueError) as error:
                            failed += 1
                            detail(f"Could not refresh {old.as_posix()} from {replacement.as_posix()}. {error}")
                    continue

            matched_card = match_record(card, entries, indexes)
            source = match_source(card, matched_card)
            if source:
                candidates.append(card)
                sources[card.card_id, card.artwork] = source
                continue

            if not card.artwork and card.card_id in selected:
                candidates.append(card)
                continue
            job = card_request(db, card)
            if job is Outcome.CACHED:
                continue
            archive_outcome = (
                install_archive_fallback(db, card, job) if isinstance(job, ImageRequest)
                else fallback_after_recent_miss(db, card, None) if job is Outcome.RECENTLY_UNAVAILABLE
                else None
            )
            if archive_outcome is not None:
                installed = image_record(db, image_path(card))
                if installed and installed["url"].startswith("https://img.yugipedia.com/"):
                    yugipedia += 1
                else:
                    archived += 1
                continue
            if isinstance(job, ImageRequest):
                if not card.artwork and card.card_id in VERIFIED_SCANS and config.yugipedia_available():
                    name, options = None, {}
                else:
                    name, options = prerelease_gallery(db, card, entries, prerelease, matched_card)
                if (name or card.card_id in VERIFIED_SCANS) and install_yugipedia_fallback(
                    db, card, job, name=name, scan_options=options
                ) is not None:
                    yugipedia += 1
                    continue

            missing += 1
            path = image_path(card)
            old = db.execute("SELECT reason FROM unavailable_images WHERE path = ?", (path.as_posix(),)).fetchone()
            if not old or not old["reason"].startswith(RETIRED_REASON):
                placeholder = path.is_file() and is_card_back(path.read_bytes())
                mark_unavailable(
                    db, path, card.card_id, "no usable prerelease image matched from configured artwork sources",
                    remove=placeholder, api_card=matched_card,
                )
    print(
        f"Prerelease artwork: {len(sources):,} YGOPRODeck sources matched, {yugipedia:,} from Yugipedia, "
        f"{archived:,} from local artwork sources, {missing:,} without a match, "
        f"{superseded:,} skipped because the released artwork is already present."
    )
    if refreshed or unchanged or failed:
        print(
            f"Released artwork used for prerelease copies. {refreshed:,} refreshed, "
            f"{unchanged:,} unchanged, {failed:,} failed."
        )
    return candidates, sources
