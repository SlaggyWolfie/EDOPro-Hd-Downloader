from contextlib import closing
from time import time

import requests

from edopro_hd_downloader.commands.cmd_altarts import run_altarts
from edopro_hd_downloader.commands.cmd_prerelease import download_prerelease
from edopro_hd_downloader.commands.typing import DownloadCard, DownloaderCommand
from edopro_hd_downloader.console import activity
from edopro_hd_downloader.sync import cards_for, read_catalogue, run_sync, update_catalogue
from edopro_hd_downloader.tracker import open_manifest
from edopro_hd_downloader.web_access.ygoprodeck_api import get_all_cards_and_fields


def bulk_cards(_):
    cards, fields = get_all_cards_and_fields()
    return [
        *(DownloadCard(card_id, False) for card_id in cards),
        *(DownloadCard(card_id, True) for card_id in fields),
    ]


def all_stages(user_input, *, include_prerelease=True):
    with closing(open_manifest()) as db:
        has_baseline = db.execute(
            "SELECT 1 FROM settings WHERE key = 'catalogue_version'"
        ).fetchone()
    if not has_baseline:
        activity("Initializing the sync catalogue...", live="YGOPRODeck: initializing sync catalogue")
        run_sync("sync")

    if has_baseline:
        activity("Checking the sync catalogue for updates...", live="YGOPRODeck: checking catalogue updates")
    with closing(open_manifest()) as db:
        if has_baseline:
            try:
                update_catalogue(db, int(time()), check_now=True)
            except (OSError, ValueError, KeyError, IndexError, requests.RequestException) as error:
                print(f"Could not refresh the catalogue. Using saved data if available. {error}")
        catalogue = read_catalogue(db)

    activity("Downloading card and Field Spell images...")
    if catalogue:
        yield sorted((card for record in catalogue for card in cards_for(record)), key=lambda card: card.artwork)
    else:
        yield bulk_cards(user_input)

    if include_prerelease:
        activity("Processing prerelease artwork...", live="EDOPro: reading prerelease databases")
        yield download_prerelease("prerelease")
        activity("Looking for alternate and extended artwork...")
        yield from run_altarts("alt")


def all_without_prerelease(user_input):
    return all_stages(user_input, include_prerelease=False)


COMMAND_ALL = DownloaderCommand(
    "all", "initializes sync if needed, downloads cards, fields, prerelease art, and alternate art",
    all_stages,
)
COMMAND_ALLNOPRERELEASE = DownloaderCommand(
    "allnoprerelease", "initializes sync if needed and downloads cards and fields", all_without_prerelease,
)
COMMAND_ALLBASE = DownloaderCommand(
    "allbase", "downloads all cards and fields with no sync initialization or follow-up scan", bulk_cards,
)
