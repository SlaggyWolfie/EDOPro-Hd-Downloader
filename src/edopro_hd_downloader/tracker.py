from pathlib import Path
import sqlite3
from time import time
from urllib.parse import urlsplit

from edopro_hd_downloader.session_log import file_link
from edopro_hd_downloader.console import detail
from edopro_hd_downloader.run_results import image_result
from edopro_hd_downloader.card_identity import card_label, api_identity, card_page, local_card_name

from edopro_hd_downloader.commands.typing import DownloadCard
from edopro_hd_downloader.config import state_path
from edopro_hd_downloader.constants import CARD_CACHE_PATH, FIELD_CACHE_PATH, IMAGES_BASE_URL
from edopro_hd_downloader.id_conversor import convert_id

MANIFEST_PATH = "hd_downloader.sqlite3"
RETIRED_REASON = "retired prerelease image"


def open_manifest():
    db = sqlite3.connect(state_path(MANIFEST_PATH))
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS images (
            path TEXT PRIMARY KEY, url TEXT NOT NULL, etag TEXT,
            modified TEXT, digest TEXT
        );
        CREATE TABLE IF NOT EXISTS image_file_metadata (
            path TEXT PRIMARY KEY, digest TEXT NOT NULL, size INTEGER NOT NULL,
            mtime_ns INTEGER NOT NULL, ctime_ns INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS unavailable_images (
            path TEXT PRIMARY KEY, card_id INTEGER NOT NULL, name TEXT NOT NULL,
            reason TEXT NOT NULL, url TEXT, checked_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY, value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS catalogue (
            id INTEGER PRIMARY KEY, record TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS pending (
            id INTEGER NOT NULL, artwork INTEGER NOT NULL,
            followup INTEGER NOT NULL, due INTEGER NOT NULL,
            PRIMARY KEY (id, artwork)
        );
        CREATE TABLE IF NOT EXISTS art_lookups (
            id INTEGER PRIMARY KEY, version TEXT NOT NULL, record TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS artwork_attempts (
            path TEXT NOT NULL, provider TEXT NOT NULL, result TEXT NOT NULL, checked_at INTEGER NOT NULL,
            PRIMARY KEY (path, provider)
        );
        CREATE TABLE IF NOT EXISTS artwork_revisions (
            path TEXT PRIMARY KEY, source TEXT NOT NULL, revision TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS historical_verification (
            path TEXT PRIMARY KEY, digest TEXT NOT NULL, lore_digest TEXT NOT NULL, method TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS historical_pins (
            id INTEGER PRIMARY KEY, file TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS overrides (
            passcode INTEGER PRIMARY KEY, variant TEXT NOT NULL, source TEXT NOT NULL
        );
    """)
    with db:
        if not db.execute("SELECT 1 FROM settings WHERE key = 'legacy_imported'").fetchone():
            for artwork, filename in enumerate((CARD_CACHE_PATH, FIELD_CACHE_PATH)):
                legacy = Path(filename)
                if legacy.is_file():
                    for raw_id in legacy.read_text(encoding="utf-8").splitlines():
                        if raw_id.strip().isascii() and raw_id.strip().isdigit():
                            card = DownloadCard(int(raw_id), bool(artwork))
                            db.execute(
                                "INSERT OR IGNORE INTO images (path, url) VALUES (?, ?)",
                                (image_path(card).as_posix(), image_url(card)),
                            )
            db.execute("INSERT INTO settings VALUES ('legacy_imported', '1')")
    return db


def clear_manifest(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        tables = db.execute(
            "SELECT name FROM sqlite_schema WHERE type = 'table' AND name NOT GLOB 'sqlite_*'"
        ).fetchall()
        for row in tables:
            name = row["name"].replace('"', '""')
            db.execute(f'DELETE FROM "{name}"')
        # A reset also discards imported history. Leave the legacy files alone
        # and prevent them from repopulating the empty manifest on next open.
        db.execute("INSERT INTO settings VALUES ('legacy_imported', '1')")


def image_path(card):
    directory = Path("pics/field" if card.artwork else "pics")
    return directory / f"{convert_id(card.card_id)}.jpg"


def image_url(card):
    suffix = "_cropped" if card.artwork else ""
    return f"{IMAGES_BASE_URL}{suffix}/{card.card_id}.jpg"


def image_record(db, path):
    return db.execute("""SELECT i.*, m.size, m.mtime_ns, m.ctime_ns
                         FROM images i LEFT JOIN image_file_metadata m
                           ON i.path = m.path AND i.digest = m.digest
                         WHERE i.path = ?""", (path.as_posix(),)).fetchone()


def mark_unavailable(db, path, card_id, reason, source=None, *, remove=False, api_card=None):
    previous = image_record(db, path)
    if source is None and previous:
        source = previous["url"]
    identity = (api_card["name"], api_card["id"]) if api_card else api_identity(db, card_id)
    if identity is None and source and not reason.startswith(RETIRED_REASON):
        url = urlsplit(source)
        image_id = Path(url.path).stem
        if url.hostname == "images.ygoprodeck.com" and image_id.isascii() and image_id.isdecimal():
            source_id = int(image_id)
            if source_id != card_id:
                identity = api_identity(db, source_id)
    name = identity[0] if identity else local_card_name(card_id)
    if remove:
        path.unlink(missing_ok=True)
    existing = path.is_file()
    if not existing:
        db.execute("DELETE FROM images WHERE path = ?", (path.as_posix(),))
        db.execute("DELETE FROM image_file_metadata WHERE path = ?", (path.as_posix(),))
    db.execute(
        "INSERT OR REPLACE INTO unavailable_images VALUES (?, ?, ?, ?, ?, ?)",
        (path.as_posix(), card_id, name, reason, source, int(time())),
    )
    outcome = "Existing image kept." if existing else "Image unavailable."
    if remove and not existing:
        outcome = "Removed local file. Image unavailable."
    link = f" YGOPRODeck: {card_page(identity[1])}" if identity and not reason.startswith(RETIRED_REASON) else ""
    image_result(path, "unavailable", card_id=card_id, source=source, error=reason)
    detail(f"{file_link(path)} - {card_label(db, card_id, name, identity=identity)} (ID {card_id}) - {reason}. {outcome}{link}")


def record_artwork_attempt(db, path, provider, result):
    db.execute("INSERT OR REPLACE INTO artwork_attempts VALUES (?, ?, ?, ?)",
               (path.as_posix(), provider, result, int(time())))
