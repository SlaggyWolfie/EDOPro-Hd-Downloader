from contextlib import closing

from edopro_hd_downloader.commands.cmd_altarts import run_altarts
from edopro_hd_downloader.commands.typing import DownloadCard, DownloaderCommand
from edopro_hd_downloader.sync import run_sync
from edopro_hd_downloader.tracker import open_manifest
from edopro_hd_downloader.web_access.ygoprodeck_api import get_all_cards, get_all_fields


def bulk_cards(_):
    return [
        *(DownloadCard(card_id, False) for card_id in get_all_cards()),
        *(DownloadCard(card_id, True) for card_id in get_all_fields()),
    ]


def all_stages(user_input):
    with closing(open_manifest()) as db:
        has_baseline = db.execute(
            "SELECT 1 FROM settings WHERE key = 'catalogue_version'"
        ).fetchone()
    if not has_baseline:
        print("Initializing the sync catalogue...")
        run_sync("/sync")

    print("Downloading card and Field Spell images...")
    yield bulk_cards(user_input)

    print("Looking for missing alternate artwork...")
    yield run_altarts("/altarts")


COMMAND_ALL = DownloaderCommand(
    "all", "initializes sync if needed, downloads all cards and fields, then checks for missing alternate art",
    all_stages,
)
COMMAND_ALLBASE = DownloaderCommand(
    "allbase", "downloads all cards and fields with no sync initialization or follow-up scan", bulk_cards,
)
