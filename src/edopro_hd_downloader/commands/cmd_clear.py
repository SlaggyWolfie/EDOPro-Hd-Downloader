from contextlib import closing
import sqlite3

from edopro_hd_downloader.card_identity import API_IDENTITIES, RUSH_IDS
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.tracker import clear_manifest, open_manifest


def clear(user_input):
    if get_args(user_input):
        print("Use /clear to reset downloader data and keep image files.")
        return []
    try:
        with closing(open_manifest()) as db:
            clear_manifest(db)
    except (OSError, sqlite3.Error) as error:
        print(f"Could not reset the downloader database. {error}")
        return []
    API_IDENTITIES.clear()
    RUSH_IDS.clear()
    print("Downloader database reset. Existing image files were kept.")
    return []


COMMAND_CLEAR = DownloaderCommand(
    "clear", "resets the downloader database and keeps all image files", clear,
)
