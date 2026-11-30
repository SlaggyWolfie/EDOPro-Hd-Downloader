from contextlib import closing
from datetime import date
from hashlib import sha256
from pathlib import Path
import sqlite3
from time import time
from urllib.parse import urlsplit

from PIL import Image
import requests

from edopro_hd_downloader.card_identity import card_name
from edopro_hd_downloader.commands.typing import DownloadCard, DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.prerelease_retirement import picture_index, released_image, retirement_mappings
from edopro_hd_downloader.sync import read_catalogue, update_catalogue
from edopro_hd_downloader.tracker import RETIRED_REASON, image_record, image_url, mark_unavailable, open_manifest
from edopro_hd_downloader.web_access.jpeg_metadata import strip_exif
from edopro_hd_downloader.web_access.request_helper import DownloadPaused, make_request
from edopro_hd_downloader.web_access.yugipedia import find_card_scan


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
    if replacement.read_bytes() == data:
        known = recorded_provider(db, replacement, digest)
        if known:
            return known

    official = (EDOPRO_FIELDS if artwork else EDOPRO_PICS).format(card_id)
    for source, provider in ((official, "EDOPro"), (image_url(DownloadCard(card_id, artwork)), "YGOPRODeck")):
        try:
            remote = make_request(source, image=True).content
            if remote == data or (artwork and provider == "YGOPRODeck" and strip_exif(remote) == data):
                return provider
        except DownloadPaused:
            return None
        except (OSError, ValueError, requests.RequestException):
            continue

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
        print("Use /purge to delete obsolete prerelease images or /purge preview to list them.")
        return []
    preview = args == "preview"
    count = 0
    try:
        with closing(open_manifest()) as db:
            update_catalogue(db, int(time()), check_now=True)
            selected = {row["passcode"] for row in db.execute("SELECT passcode FROM overrides")}
            candidates = purge_candidates(read_catalogue(db), date.today().isoformat(), selected=selected)
            for old, replacement, old_id, artwork, name in candidates:
                label = f"{old.as_posix()} - {name} (ID {old_id})"
                try:
                    data = old.read_bytes()
                    origin = image_origin(db, old, replacement, old_id, artwork, data)
                except OSError as error:
                    print(f"{label} - could not verify source. Kept. {error}")
                    continue
                if not origin:
                    print(f"{label} - custom or unverified source. Skipped.")
                    continue
                if preview:
                    print(f"{label} - {origin} image, replaced by {replacement.as_posix()}.")
                else:
                    try:
                        if old.read_bytes() != data:
                            print(f"{label} - file changed during source check. Skipped.")
                            continue
                        with db:
                            mark_unavailable(
                                db, old, old_id,
                                f"{RETIRED_REASON}, {origin} source, replacement {replacement.as_posix()}",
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
