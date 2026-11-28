from collections import Counter
from contextlib import closing
from datetime import date
from io import BytesIO
from pathlib import Path
import sqlite3
from time import time

from PIL import Image
import requests

from edopro_hd_downloader.card_identity import install_databases
from edopro_hd_downloader.commands.typing import DownloadCard, DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.sync import read_catalogue, update_catalogue
from edopro_hd_downloader.tracker import RETIRED_REASON, image_path, image_url, mark_unavailable, open_manifest
from edopro_hd_downloader.web_access.placeholders import is_card_back

# The Project Ignis prerelease namespace for regular TCG/OCG cards starts with 10.
PRERELEASE_MIN = 100_000_000
PRERELEASE_MAX = 109_999_999
PRERELEASE_FORMATS = {256, 257, 258, 259}  # Prerelease, optionally with TCG/OCG flags.
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def protected_local_ids(candidates):
    protected = set()
    for path in Path("deck").rglob("*.ydk"):
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        for line in lines:
            value = line.strip()
            if value.isascii() and value.isdecimal() and len(value) <= 9:
                card_id = int(value)
                if card_id in candidates:
                    protected.add(card_id)

    for path in install_databases():
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as cards:
            rows = cards.execute(
                "SELECT id, alias, ot FROM datas WHERE id BETWEEN ? AND ? OR alias BETWEEN ? AND ?",
                (PRERELEASE_MIN, PRERELEASE_MAX, PRERELEASE_MIN, PRERELEASE_MAX),
            )
            for card_id, alias, flags in rows:
                if card_id in candidates and (flags not in PRERELEASE_FORMATS or alias):
                    protected.add(card_id)
                if alias in candidates:
                    protected.add(alias)
    return protected


def released_replacements(catalogue, today):
    active_ids = {card["id"] for card in catalogue}
    active_ids.update(image["id"] for card in catalogue for image in card["images"])
    beta_counts = Counter(card.get("beta_id") for card in catalogue)

    for card in catalogue:
        beta_id = card.get("beta_id")
        if not isinstance(beta_id, int) or not PRERELEASE_MIN <= beta_id <= PRERELEASE_MAX:
            continue
        if beta_counts[beta_id] != 1 or beta_id in active_ids or not 0 < card["id"] < PRERELEASE_MIN:
            continue
        formats = {value.casefold() for value in card["formats"]}
        if "speed duel" in formats:
            continue
        dates = (card.get("tcg_date"), card.get("ocg_date"))
        if formats & {"tcg", "ocg"} and any(released and released <= today for released in dates):
            yield beta_id, card


def usable_replacement(paths):
    for path in paths:
        try:
            data = path.read_bytes()
            with Image.open(BytesIO(data)) as image:
                if image.format not in {"JPEG", "PNG", "WEBP"}:
                    continue
                image.load()
            if not is_card_back(data):
                return path
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
    return None


def purge_candidates(catalogue, today):
    picture_root = Path("pics")
    if picture_root.is_symlink() or picture_root.is_junction():
        return
    replacements = dict(released_replacements(catalogue, today))
    if not replacements:
        return
    protected = protected_local_ids(replacements.keys())
    for artwork, directory in ((False, Path("pics")), (True, Path("pics/field"))):
        if directory.is_symlink() or directory.is_junction() or not directory.is_dir():
            continue
        pictures = {}
        for path in directory.iterdir():
            if (
                path.suffix.lower() in IMAGE_EXTENSIONS and path.stem.isascii() and path.stem.isdecimal()
                and len(path.stem) <= 9 and path.is_file() and not path.is_symlink()
            ):
                pictures.setdefault(int(path.stem), []).append(path)
        for old_id, card in sorted(replacements.items()):
            if old_id in protected or old_id not in pictures or (artwork and not card["field"]):
                continue
            current = image_path(DownloadCard(card["id"], artwork))
            replacement = usable_replacement(pictures.get(int(current.stem), ()))
            if replacement:
                for old in sorted(pictures[old_id]):
                    yield old, replacement, old_id, artwork, card["name"]


def purge(user_input):
    args = get_args(user_input)
    if args not in ("", "preview"):
        print("Use /purge to delete obsolete prerelease images or /purge preview to list them.")
        return []
    preview = args == "preview"
    count = 0
    try:
        with closing(open_manifest()) as db:
            update_catalogue(db, int(time()), check_now=True)
            for old, replacement, old_id, artwork, name in purge_candidates(read_catalogue(db), date.today().isoformat()):
                if preview:
                    print(f"{old.as_posix()} - {name} (ID {old_id}) - replaced by {replacement.as_posix()}.")
                else:
                    try:
                        with db:
                            mark_unavailable(
                                db, old, old_id,
                                f"{RETIRED_REASON}, replacement {replacement.as_posix()}",
                                image_url(DownloadCard(old_id, artwork)), remove=True,
                            )
                    except OSError as error:
                        print(f"Could not remove {old.as_posix()}: {error}")
                        continue
                count += 1
    except (OSError, ValueError, IndexError, KeyError, sqlite3.Error, requests.RequestException) as error:
        print(f"Purge could not finish: {error}")
    action = "Would remove" if preview else "Removed"
    print(f"{action} {count} obsolete prerelease image files.")
    return []


COMMAND_PURGE = DownloaderCommand(
    "purge", "deletes obsolete prerelease images with valid replacements, or lists them in preview mode",
    purge, "purge [preview]",
)
