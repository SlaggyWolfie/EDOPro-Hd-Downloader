from edopro_hd_downloader.commands.typing import DownloadCard, DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.prerelease import DELTA_DATABASES, read_prerelease_cards


def download_prerelease(user_input):
    args = get_args(user_input).split()
    if any(not value.isascii() or not value.isdecimal() or len(value) > 9 for value in args):
        print("Use /prerelease or /prerelease <ID ...>.")
        return []
    cards = read_prerelease_cards()
    if not cards:
        print(f"No regular prerelease cards found in {DELTA_DATABASES.as_posix()}.")
        return []
    requested = {int(arg) for arg in args} if args else cards.keys()
    for card_id in sorted(requested - cards.keys()):
        print(f"Prerelease ID {card_id} is absent from the local delta databases.")
    return [
        DownloadCard(card_id, artwork)
        for card_id in sorted(requested & cards.keys())
        for artwork in ((False, True) if any(entry.field for entry in cards[card_id]) else (False,))
    ]


COMMAND_PRERELEASE = DownloaderCommand(
    "prerelease", "downloads mapped prerelease artwork from the local delta-bagooska databases",
    download_prerelease, "prerelease [ID ...]",
)
