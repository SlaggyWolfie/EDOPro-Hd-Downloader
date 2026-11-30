from contextlib import closing
from datetime import date
from hashlib import sha256
from pathlib import Path
import sqlite3
from time import time
from urllib.parse import urlsplit

from PIL import Image
import requests

from edopro_hd_downloader.card_identity import card_name, is_rush_id
from edopro_hd_downloader.commands.typing import DownloadCard, DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.prerelease_retirement import picture_index, released_image, retirement_mappings
from edopro_hd_downloader.sync import read_catalogue, update_catalogue
from edopro_hd_downloader.tracker import RETIRED_REASON, image_record, image_url, mark_unavailable, open_manifest
from edopro_hd_downloader.web_access.jpeg_metadata import strip_exif
from edopro_hd_downloader.web_access.yugipedia import find_card_scan
from edopro_hd_downloader.web_access.request_helper import DownloadPaused, make_request


# Defaults compiled into Project Ignis's EDOPro build. Custom configured mirrors
# are deliberately excluded because they may serve user artwork.
EDOPRO_PICS = "https://pics.projectignis.org:2096/pics/{}.jpg"
EDOPRO_FIELDS = "https://pics.projectignis.org:2096/field/{}.png"
PROVIDERS = {
    "images.ygoprodeck.com": "YGOPRODeck",
    "img.yugipedia.com": "Yugipedia",
    "pics.projectignis.org": "EDOPro",
}


def recorded_provider(db, path, digest):
    record = image_record(db, path)
    if record and record["digest"] == digest:
        url = urlsplit(record["url"])
        if url.scheme == "https":
            return PROVIDERS.get(url.hostname)
    return None


def image_origin(db, old, replacement, card_id, artwork, data):
    digest = sha256(data).hexdigest()
    known = recorded_provider(db, old, digest)
    if known:
        return known
    if replacement is not None and replacement.read_bytes() == data:
        known = recorded_provider(db, replacement, digest)
        if known:
            return known

    official = (EDOPRO_FIELDS if artwork else EDOPRO_PICS).format(card_id)
    row = db.execute("SELECT digest FROM purge_stock_hashes WHERE url = ?", (official,)).fetchone()
    if row and row["digest"] == digest:
        return "EDOPro"
    try:
        if make_request(official, image=True).content == data:
            with db:
                db.execute("INSERT OR REPLACE INTO purge_stock_hashes VALUES (?, ?)", (official, digest))
            return "EDOPro"
    except DownloadPaused:
        return None
    except (OSError, ValueError, requests.RequestException):
        pass
    if replacement is None:
        return None

    try:
        remote = make_request(image_url(DownloadCard(card_id, artwork)), image=True).content
        if remote == data or (artwork and strip_exif(remote) == data):
            return "YGOPRODeck"
    except DownloadPaused:
        return None
    except (OSError, ValueError, requests.RequestException):
        pass
    try:
        if find_card_scan(db, card_name(db, card_id), field=artwork, expected=data):
            return "Yugipedia"
    except (DownloadPaused, OSError, ValueError, KeyError, requests.RequestException, Image.DecompressionBombError):
        pass
    return None


def purge_candidates(catalogue, today, *, selected=()):
    replacements = retirement_mappings(catalogue, today, selected=selected)
    if not replacements:
        return
    for artwork, directory in ((False, Path("pics")), (True, Path("pics/field"))):
        pictures = picture_index(directory)
        for old_id, card in sorted(replacements.items()):
            if old_id not in pictures:
                continue
            replacement = released_image(card, artwork, pictures)
            if replacement:
                for old in sorted(pictures[old_id]):
                    yield old, replacement, old_id, artwork, card["name"]


def purge(user_input):
    args = get_args(user_input)
    if args not in ("", "preview"):
        print("Use /purge to remove stock EDOPro images and obsolete prerelease images, or /purge preview.")
        return []
    preview = args == "preview"
    retired = stock = skipped = 0
    try:
        with closing(open_manifest()) as db:
            update_catalogue(db, int(time()), check_now=True)
            with db:
                db.execute("CREATE TABLE IF NOT EXISTS purge_stock_hashes (url TEXT PRIMARY KEY, digest TEXT NOT NULL)")
            selected = {row["passcode"] for row in db.execute("SELECT passcode FROM overrides")}
            obsolete = {
                old: (replacement, name)
                for old, replacement, _, _, name in purge_candidates(
                    read_catalogue(db), date.today().isoformat(), selected=selected,
                )
            }
            candidates = []
            print("Checking card and Field Spell images for stock EDOPro artwork...")
            for artwork, root in ((False, Path("pics")), (True, Path("pics/field"))):
                for card_id, files in sorted(picture_index(root).items()):
                    if card_id in selected or is_rush_id(card_id):
                        continue
                    for path in sorted(files):
                        replacement, name = obsolete.get(path, (None, None))
                        try:
                            data = path.read_bytes()
                            origin = image_origin(db, path, replacement, card_id, artwork, data)
                        except OSError as error:
                            print(f"{path.as_posix()} (ID {card_id}) - could not verify source. Kept. {error}")
                            continue
                        if not origin:
                            skipped += 1
                            if replacement is not None:
                                print(f"{path.as_posix()} - {name} (ID {card_id}) - custom or unverified source. Skipped.")
                            continue
                        if replacement is not None or origin == "EDOPro":
                            candidates.append((path, replacement, card_id, artwork, name, origin, sha256(data).digest()))

            for path, replacement, card_id, artwork, name, origin, digest in candidates:
                label = f"{path.as_posix()} - {name or card_name(db, card_id)} (ID {card_id})"
                reason = f"{origin} image, replaced by {replacement.as_posix()}" if replacement else "stock EDOPro image"
                if preview:
                    print(f"{label} - {reason}.")
                else:
                    try:
                        if sha256(path.read_bytes()).digest() != digest:
                            print(f"{label} - file changed during source check. Skipped.")
                            continue
                        with db:
                            if replacement:
                                mark_unavailable(
                                    db, path, card_id,
                                    f"{RETIRED_REASON}, {origin} source, replacement {replacement.as_posix()}",
                                    image_url(DownloadCard(card_id, artwork)), remove=True,
                                )
                            else:
                                path.unlink()
                                db.execute("DELETE FROM images WHERE path = ?", (path.as_posix(),))
                                db.execute("DELETE FROM unavailable_images WHERE path = ?", (path.as_posix(),))
                                print(f"{label} - removed stock EDOPro image.")
                    except OSError as error:
                        print(f"Could not remove {path.as_posix()}: {error}")
                        continue
                if replacement:
                    retired += 1
                else:
                    stock += 1
    except (OSError, ValueError, IndexError, KeyError, sqlite3.Error, requests.RequestException) as error:
        print(f"Purge could not finish: {error}")
    action = "Would remove" if preview else "Removed"
    print(f"{action} {retired} obsolete prerelease image files.")
    print(f"{action} {stock} other stock EDOPro image files.")
    if skipped:
        print(f"Skipped {skipped} custom or unverified image files.")
    return []


COMMAND_PURGE = DownloaderCommand(
    "purge", "deletes stock EDOPro images and obsolete prerelease images, or lists them in preview mode",
    purge, "purge [preview]",
)
