from contextlib import closing
from datetime import date
from pathlib import Path
import sqlite3
from time import time

import requests

from edopro_hd_downloader.commands.typing import DownloadCard, DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.prerelease_retirement import picture_index, released_image, retirement_mappings
from edopro_hd_downloader.sync import read_catalogue, update_catalogue
from edopro_hd_downloader.tracker import RETIRED_REASON, image_url, mark_unavailable, open_manifest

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
