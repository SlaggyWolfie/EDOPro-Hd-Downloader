from collections import defaultdict
from contextlib import closing
from pathlib import Path
import sqlite3
from time import time
from typing import NamedTuple
import unicodedata
from urllib.parse import urlsplit

import requests

from edopro_hd_downloader.card_identity import is_rush_id
from edopro_hd_downloader.commands.typing import DownloadCard
from edopro_hd_downloader.sync import read_catalogue, update_catalogue
from edopro_hd_downloader.tracker import RETIRED_REASON, image_path, mark_unavailable
from edopro_hd_downloader.web_access.placeholders import is_card_back

DELTA_DATABASES = Path("repositories/delta-bagooska")
TYPE_FIELD = 0x80000


class PrereleaseCard(NamedTuple):
    name: str
    field: bool
    alias: int


def read_prerelease_cards():
    cards = defaultdict(set)
    for path in sorted(DELTA_DATABASES.glob("*.cdb")):
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                rows = db.execute("""
                    SELECT datas.id, texts.name, datas.type, datas.alias
                    FROM datas JOIN texts ON texts.id = datas.id
                    WHERE datas.ot IN (256, 257, 258, 259)
                """)
                for card_id, name, card_type, alias in rows:
                    if name and not is_rush_id(card_id):
                        cards[card_id].add(PrereleaseCard(name, bool(card_type & TYPE_FIELD), alias))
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


def match_source(card, entries, indexes):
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
    record = next(iter(records.values()))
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

    indexes = index_catalogue(read_catalogue(db))
    candidates = []
    sources = {}
    missing = 0
    with db:
        for card in cards:
            entries = prerelease.get(card.card_id)
            if entries is None:
                candidates.append(card)
                continue
            source = match_source(card, entries, indexes)
            if source:
                candidates.append(card)
                sources[card.card_id, card.artwork] = source
                continue

            if not card.artwork and db.execute(
                "SELECT 1 FROM overrides WHERE passcode = ?", (card.card_id,)
            ).fetchone():
                candidates.append(card)
                continue
            missing += 1
            path = image_path(card)
            old = db.execute("SELECT reason FROM unavailable_images WHERE path = ?", (path.as_posix(),)).fetchone()
            if not old or not old["reason"].startswith(RETIRED_REASON):
                placeholder = path.is_file() and is_card_back(path.read_bytes())
                mark_unavailable(
                    db, path, card.card_id, "no unambiguous YGOPRODeck image for this prerelease ID",
                    remove=placeholder,
                )
    print(f"Prerelease artwork: {len(sources):,} image sources matched, {missing:,} without a match.")
    return candidates, sources
