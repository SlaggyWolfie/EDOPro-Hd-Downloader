import json
from contextlib import closing
from pathlib import Path
import re
import sqlite3

API_IDENTITIES = {}
RUSH_IDS = set()
TBR_IDS = set()
TBR_LABEL = re.compile(r'(?<!\w)tbr(?!\w)', re.IGNORECASE)


def is_rush_id(card_id):
    # Project Ignis reserves the 160ZYYXXX passcode range for Rush Duel.
    return 160_000_000 <= card_id < 161_000_000 or card_id in RUSH_IDS


def is_rush_record(card):
    misc = next(iter(card.get("misc_info", [])), {})
    formats = misc.get("formats", card.get("formats", []))
    return is_rush_id(card["id"]) or any(value.casefold() == "rush duel" for value in formats)


def remember_api_cards(cards):
    for card in cards:
        images = card.get("card_images", [])
        ids = {card["id"], *(image["id"] for image in images)}
        if is_rush_record(card):
            RUSH_IDS.update(ids)
        for card_id in ids:
            if card.get("name"):
                API_IDENTITIES[card_id] = (card["name"], card["id"])


def install_databases():
    yield from sorted(Path("expansions").glob("*.cdb"))
    yield from sorted(Path("repositories").glob("*/*.cdb"))
    if Path("cards.cdb").is_file():
        yield Path("cards.cdb")


def refresh_tbr_ids():
    ids = set()
    for path in install_databases():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as cards:
                ids.update(
                    code for code, name in cards.execute("SELECT id, name FROM texts WHERE name LIKE '%TBR%'")
                    if TBR_LABEL.search(name)
                )
        except sqlite3.Error:
            continue
    TBR_IDS.clear()
    TBR_IDS.update(ids)


def is_tbr_id(card_id):
    return card_id in TBR_IDS


def api_identity(db, card_id):
    if card_id in API_IDENTITIES:
        return API_IDENTITIES[card_id]
    row = db.execute("""
        SELECT record FROM catalogue AS card
        WHERE id = ? OR json_extract(record, '$.beta_id') = ?
        OR EXISTS (
            SELECT 1 FROM json_each(card.record, '$.images')
            WHERE json_extract(value, '$.id') = ?
        )
        ORDER BY id <> ?
        LIMIT 2
    """, (card_id, card_id, card_id, card_id)).fetchall()
    if len(row) == 1 or (row and json.loads(row[0][0])["id"] == card_id):
        record = json.loads(row[0][0])
        return record["name"], record["id"]
    cached = db.execute(
        """SELECT record FROM art_lookups
           WHERE id = ? AND version = (SELECT value FROM settings WHERE key = 'catalogue_version')""",
        (card_id,),
    ).fetchone()
    if cached and (record := json.loads(cached[0])):
        return record["name"], record["id"]
    return None


def card_page(card_id):
    return f"https://ygoprodeck.com/card/?search={card_id}"


def card_name(db, card_id):
    identity = api_identity(db, card_id)
    return identity[0] if identity else local_card_name(card_id)


def local_card_name(card_id):
    for path in install_databases():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as cards:
                row = cards.execute("SELECT name FROM texts WHERE id = ?", (card_id,)).fetchone()
                if row:
                    return row[0]
        except sqlite3.Error:
            continue
    return "name unavailable"
