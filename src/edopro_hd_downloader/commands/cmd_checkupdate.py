import re

import requests

from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.constants import DOWNLOADER_VERSION, REQUEST_HEADERS

REPOSITORY = "SlaggyWolfie/EDOPro-Hd-Downloader"
LATEST_RELEASE_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
RELEASES_URL = f"https://github.com/{REPOSITORY}/releases"


def version_parts(tag):
    if not isinstance(tag, str) or not re.fullmatch(r"v?[0-9]+\.[0-9]+(?:\.[0-9]+)?", tag):
        raise ValueError("GitHub returned an unrecognized release version.")
    parts = tuple(map(int, tag.removeprefix("v").split(".")))
    return (*parts, 0) if len(parts) == 2 else parts


def check_update(_):
    try:
        response = requests.get(
            LATEST_RELEASE_URL,
            headers={**REQUEST_HEADERS, "Accept": "application/vnd.github+json"},
            timeout=(5, 10),
        )
        if response.status_code == 404:
            print("GitHub did not return a published release.")
            return []
        response.raise_for_status()
        release = response.json()
        latest_tag = release.get("tag_name") if isinstance(release, dict) else None
        latest = version_parts(latest_tag)
        current = version_parts(DOWNLOADER_VERSION)
    except (ValueError, requests.RequestException) as error:
        print(f"Could not check for updates. {error}")
        return []

    print(f"Running {DOWNLOADER_VERSION}. Latest published version is {latest_tag.removeprefix('v')}.")
    if latest > current:
        print(f"An update is available. {RELEASES_URL}/tag/{latest_tag}")
    elif latest < current:
        print("This build is newer than the latest published release.")
    else:
        print("You're up to date.")
    return []


COMMAND_CHECKUPDATE = DownloaderCommand(
    "checkupdate", "checks GitHub for a newer published downloader version", check_update
)
