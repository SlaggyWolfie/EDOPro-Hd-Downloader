from contextlib import closing
from datetime import date
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sqlite3
import sys
from time import monotonic, time
from urllib.parse import urlsplit

from PIL import Image
import requests

from edopro_hd_downloader.session_log import file_link
from edopro_hd_downloader.card_identity import card_label, card_name, is_rush_id, is_ignored_id
from edopro_hd_downloader.commands.typing import DownloadCard, DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.console import format_elapsed, spinner
from edopro_hd_downloader.constants import EDOPRO_PICS
from edopro_hd_downloader.prerelease_retirement import picture_index, released_image, retirement_mappings
from edopro_hd_downloader.sync import read_catalogue, update_catalogue
from edopro_hd_downloader.tracker import RETIRED_REASON, image_record, image_url, mark_unavailable, open_manifest
from edopro_hd_downloader.web_access.jpeg_metadata import strip_exif
from edopro_hd_downloader.web_access.yugipedia import find_card_scan
from edopro_hd_downloader.web_access.request_helper import DownloadPaused, make_request


# Defaults compiled into Project Ignis's EDOPro build. Custom configured mirrors
# are deliberately excluded because they may serve user artwork.
EDOPRO_FIELDS = "https://pics.projectignis.org:2096/field/{}.png"
PROVIDERS = {
    "images.ygoprodeck.com": "YGOPRODeck",
    "img.yugipedia.com": "Yugipedia",
    "img.yugioh-card.com": "Konami",
    "pics.projectignis.org": "EDOPro",
}


def recorded_provider(db, path, digest):
    record = image_record(db, path)
    if record and record["digest"] == digest:
        url = urlsplit(record["url"])
        if url.scheme == "https":
            return PROVIDERS.get(url.hostname)
    return None


def stock_image_url(card_id, artwork):
    return (EDOPRO_FIELDS if artwork else EDOPRO_PICS).format(card_id)


def counted(items, label):
    total = len(items)
    if not total:
        return
    completed = 0
    start = last_update = monotonic()

    def status():
        return f"{label} {completed:,}/{total:,}"

    print(status(), flush=True)
    try:
        with spinner(status):
            for item in items:
                yield item
                completed += 1
                if not sys.stdout.isatty() and monotonic() - last_update >= 10:
                    print(f"{status()}  {format_elapsed(monotonic() - start)} elapsed", flush=True)
                    last_update = monotonic()
    finally:
        print(f"{status()} in {format_elapsed(monotonic() - start)}.", flush=True)


def cache_stock_hashes(db, urls, hashes):
    pending = sorted(urls - hashes.keys())
    if not pending:
        return
    with closing(counted(pending, "Caching stock EDOPro hashes")) as checks:
        for url in checks:
            try:
                data = make_request(url, image=True).content
                with Image.open(BytesIO(data)) as image:
                    if image.format not in {"JPEG", "PNG", "WEBP"}:
                        continue
                    image.verify()
                digest = sha256(data).hexdigest()
            except DownloadPaused:
                break
            except requests.HTTPError as error:
                if error.response is None or error.response.status_code not in (404, 410):
                    continue
                digest = ""
            except (OSError, ValueError, requests.RequestException, Image.DecompressionBombError):
                continue
            with db:
                db.execute("INSERT OR REPLACE INTO purge_stock_hashes VALUES (?, ?, ?)",
                           (url, digest, int(time())))
            hashes[url] = digest


def other_provider(db, card_id, artwork, data):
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


def purge(user_input, *, heavy=False):
    args = get_args(user_input)
    if args not in ("", "preview"):
        command = "purgeheavy" if heavy else "purge"
        print(f"Use {command} or {command} --preview.")
        return []
    preview = args == "preview"
    retired = stock = skipped = 0
    try:
        with closing(open_manifest()) as db:
            update_catalogue(db, int(time()), check_now=True)
            with db:
                db.execute("""CREATE TABLE IF NOT EXISTS purge_stock_hashes (
                    url TEXT PRIMARY KEY, digest TEXT NOT NULL, checked_at INTEGER NOT NULL DEFAULT 0
                )""")
                columns = {row["name"] for row in db.execute("PRAGMA table_info(purge_stock_hashes)")}
                if "checked_at" not in columns:
                    db.execute("ALTER TABLE purge_stock_hashes ADD COLUMN checked_at INTEGER NOT NULL DEFAULT 0")
            hashes = {
                row["url"]: row["digest"] for row in db.execute(
                    "SELECT url, digest FROM purge_stock_hashes WHERE digest <> '' OR checked_at > ?",
                    (int(time()) - 30 * 86400,),
                )
            }
            selected = {row["passcode"] for row in db.execute("SELECT passcode FROM overrides")}
            obsolete = list(purge_candidates(read_catalogue(db), date.today().isoformat(), selected=selected))
            replacements = {old: (replacement, name) for old, replacement, _, _, name in obsolete}
            if heavy:
                files = [
                    (path, card_id, artwork)
                    for artwork, root in ((False, Path("pics")), (True, Path("pics/field")))
                    for card_id, paths in sorted(picture_index(root).items())
                    if card_id not in selected and not (is_rush_id(card_id) or is_ignored_id(card_id))
                    for path in sorted(paths)
                ]
            else:
                files = [(old, card_id, artwork) for old, _, card_id, artwork, _ in obsolete]
            classified = []
            stock_urls = set()
            messages = []
            with closing(counted(files, "Checking local image hashes")) as checks:
                for path, card_id, artwork in checks:
                    replacement, name = replacements.get(path, (None, None))
                    try:
                        digest = sha256(path.read_bytes()).hexdigest()
                        origin = recorded_provider(db, path, digest)
                        if not origin and replacement is not None:
                            origin = recorded_provider(db, replacement, digest)
                    except OSError as error:
                        messages.append(f"{file_link(path)} - {card_label(db, card_id)} (ID {card_id}) - could not read image. Kept. {error}")
                        continue
                    url = stock_image_url(card_id, artwork)
                    if origin is None:
                        stock_urls.add(url)
                    classified.append((path, replacement, card_id, artwork, name, origin, digest, url))

            cache_stock_hashes(db, stock_urls, hashes)
            candidates = []
            with closing(counted(classified, "Checking artwork sources")) as checks:
                for path, replacement, card_id, artwork, name, origin, digest, url in checks:
                    if hashes.get(url) == digest:
                        origin = "EDOPro"
                    if origin is None and replacement is not None:
                        try:
                            data = path.read_bytes()
                            if sha256(data).hexdigest() == digest:
                                origin = other_provider(db, card_id, artwork, data)
                        except OSError:
                            pass
                    if origin is None:
                        skipped += 1
                        if replacement is not None:
                            messages.append(f"{file_link(path)} - {card_label(db, card_id, name)} (ID {card_id}) - custom or unverified source. Skipped.")
                    elif replacement is not None or origin == "EDOPro":
                        candidates.append((path, replacement, card_id, artwork, name, origin, digest))

            for message in messages:
                print(message)
            for path, replacement, card_id, artwork, name, origin, digest in candidates:
                label = f"{file_link(path)} - {card_label(db, card_id, name or None)} (ID {card_id})"
                reason = f"{origin} image, replaced by {file_link(replacement)}" if replacement else "stock EDOPro image"
                if preview:
                    print(f"{label} - {reason}.")
                else:
                    try:
                        if sha256(path.read_bytes()).hexdigest() != digest:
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
                        print(f"Could not remove {label}: {error}")
                        continue
                if replacement:
                    retired += 1
                else:
                    stock += 1
    except (OSError, ValueError, IndexError, KeyError, sqlite3.Error, requests.RequestException) as error:
        print(f"Purge could not finish: {error}")
    action = "Would remove" if preview else "Removed"
    print(f"{action} {retired} obsolete prerelease image files.")
    if heavy:
        print(f"{action} {stock} other stock EDOPro image files.")
    if skipped:
        print(f"Skipped {skipped} custom or unverified image files.")
    return []


COMMAND_PURGE = DownloaderCommand(
    "purge", "deletes obsolete prerelease images with usable replacements, or previews them",
    purge, "purge [--preview]",
)
COMMAND_PURGEHEAVY = DownloaderCommand(
    "purgeheavy", "also scans for and removes stock EDOPro images, or previews them",
    lambda user_input: purge(user_input, heavy=True), "purgeheavy [--preview]",
)
