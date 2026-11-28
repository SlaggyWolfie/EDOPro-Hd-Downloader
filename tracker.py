from pathlib import Path
import sqlite3

from commands.typing import DownloadCard
from config import state_path
from constants import CARD_CACHE_PATH, FIELD_CACHE_PATH, IMAGES_BASE_URL
from id_conversor import convert_id

MANIFEST_PATH = "hd_downloader.sqlite3"


def open_manifest():
    db = sqlite3.connect(state_path(MANIFEST_PATH))
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS images (
            path TEXT PRIMARY KEY, url TEXT NOT NULL, etag TEXT,
            modified TEXT, digest TEXT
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


def image_path(card):
    directory = Path("pics/field" if card.artwork else "pics")
    return directory / f"{convert_id(card.card_id)}.jpg"


def image_url(card):
    suffix = "_cropped" if card.artwork else ""
    return f"{IMAGES_BASE_URL}{suffix}/{card.card_id}.jpg"


def image_record(db, path):
    return db.execute("SELECT * FROM images WHERE path = ?", (path.as_posix(),)).fetchone()
