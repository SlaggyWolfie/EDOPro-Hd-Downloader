from contextlib import closing

from edopro_hd_downloader.commands.cmd_altarts import run_altarts
from edopro_hd_downloader.commands.cmd_overframe import run_overframe
from edopro_hd_downloader.commands.cmd_prerelease import download_prerelease
from edopro_hd_downloader.commands.typing import DownloadCard, DownloaderCommand
from edopro_hd_downloader.console import activity
from edopro_hd_downloader.sync import run_sync
from edopro_hd_downloader.tracker import open_manifest
from edopro_hd_downloader.web_access.ygoprodeck_api import get_all_cards, get_all_fields


def bulk_cards(_):
    return [
        *(DownloadCard(card_id, False) for card_id in get_all_cards()),
        *(DownloadCard(card_id, True) for card_id in get_all_fields()),
    ]


def all_stages(user_input, *, include_prerelease=True):
    with closing(open_manifest()) as db:
        has_baseline = db.execute(
            "SELECT 1 FROM settings WHERE key = 'catalogue_version'"
        ).fetchone()
    if not has_baseline:
        activity("Initializing the sync catalogue...")
        run_sync("/sync")

    activity("Downloading card and Field Spell images...")
    yield bulk_cards(user_input)

    if include_prerelease:
        activity("Processing prerelease artwork...")
        yield download_prerelease("/prerelease")

    activity("Looking for missing alternate artwork...")
    yield run_altarts("/altarts")

    activity("Looking for extended artwork...")
    run_overframe("/overframe")


def all_without_prerelease(user_input):
    return all_stages(user_input, include_prerelease=False)


COMMAND_ALL = DownloaderCommand(
    "all", "initializes sync if needed, downloads cards, fields, and prerelease art, then checks alternate and extended art",
    all_stages,
)
COMMAND_ALLNOPRERELEASE = DownloaderCommand(
    "allnoprerelease", "runs /all without the dedicated prerelease artwork scan", all_without_prerelease,
)
COMMAND_ALLBASE = DownloaderCommand(
    "allbase", "downloads all cards and fields with no sync initialization or follow-up scan", bulk_cards,
)
