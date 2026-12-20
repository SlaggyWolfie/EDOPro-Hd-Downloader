from collections import defaultdict
import json
from contextlib import closing
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlencode, urlsplit

from edopro_hd_downloader.session_log import hyperlink

API_IDENTITIES = {}
API_CARD_PAGES = {}
RUSH_IDS = set()
TBR_IDS = set()
ANIME_OR_VG_IDS = set()
ANIME_OR_VG_LABEL = re.compile(r'\(\s*(?:Anime|VG|Video Game)\s*\)', re.IGNORECASE)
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
        url = card.get("ygoprodeck_url") or ""
        if urlsplit(url).hostname == "ygoprodeck.com" and url.startswith("https://"):
            API_CARD_PAGES[card["id"]] = url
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


def refresh_anime_or_vg_ids():
    excluded = set()
    related = defaultdict(set)
    for path in install_databases():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as cards:
                for code, parent, flags, name, base_flags in cards.execute("""
                    SELECT datas.id, datas.alias, datas.ot, texts.name, base.ot
                    FROM datas JOIN texts ON texts.id = datas.id
                    LEFT JOIN datas AS base ON base.id = datas.alias
                    WHERE (datas.ot & 20) <> 0 OR texts.name LIKE '%(%'
                       OR ((datas.ot & 3) = 0 AND ABS(datas.id - datas.alias) BETWEEN 1 AND 10)
                """):
                    if flags & 20 or ANIME_OR_VG_LABEL.search(name):
                        excluded.add(code)
                    if not flags & 3 and base_flags is not None and not base_flags & 3:
                        if 1 <= abs(code - parent) <= 10:
                            related[parent].add(code)
        except sqlite3.Error:
            continue
    # The stock base may carry a different unofficial flag.
    for parent, aliases in related.items():
        if parent in excluded or not aliases.isdisjoint(excluded):
            excluded.update(aliases | {parent})
    ANIME_OR_VG_IDS.clear()
    ANIME_OR_VG_IDS.update(excluded)


def is_anime_or_vg_id(card_id):
    return card_id in ANIME_OR_VG_IDS


def is_tournament_placeholder_id(card_id):
    # YGOPRODeck uses these for unrevealed cards in tournament deck lists.
    return 149694341 <= card_id <= 149694349


def is_alternate_mode_id(card_id):
    # EDOPro's mode-specific entries share these small passcode blocks.
    return (
        95_000_000 <= card_id <= 95_000_042  # Boss Duel
        or 95_200_000 <= card_id <= 95_200_025  # Command Duel
        or card_id in {95_200_101, 95_200_102, 511_005_093}  # Command Duel JP and Booster Draft Duel
        or 511_003_041 <= card_id <= 511_003_044  # Battle Pack draft rules
    )


def is_ignored_id(card_id):
    return (
        is_tbr_id(card_id) or is_anime_or_vg_id(card_id)
        or is_tournament_placeholder_id(card_id) or is_alternate_mode_id(card_id)
    )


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
    return API_CARD_PAGES.get(card_id, f"https://ygoprodeck.com/card/?search={card_id}")


def card_name(db, card_id):
    identity = api_identity(db, card_id)
    return identity[0] if identity else local_card_name(card_id)


def card_label(db, card_id, name=None, *, identity=None):
    """Format a display name without changing names used in lookups or storage."""
    if identity is None and card_id is not None:
        identity = api_identity(db, card_id)
    if name is None:
        name = identity[0] if identity else local_card_name(card_id)
    if identity:
        return hyperlink(name, card_page(identity[1]))
    if name.casefold() in {"name unavailable", "unknown", "???"}:
        return name
    query = urlencode({"search": name, "go": "Go"})
    return hyperlink(name, f"https://yugipedia.com/wiki/Special:Search?{query}")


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
