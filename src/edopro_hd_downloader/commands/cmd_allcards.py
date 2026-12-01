from edopro_hd_downloader.commands.typing import CommandReturn, DownloadCard, DownloaderCommand
from edopro_hd_downloader.web_access.ygoprodeck_api import get_all_cards


def __cmd_all_cards_action(_: str) -> CommandReturn:
    return [
        DownloadCard(c, False)
        for c in get_all_cards()
    ]


COMMAND_ALLCARDS = DownloaderCommand(
    name="allcards",
    help_text="downloads full-card images from the YGOPRODeck catalogue",
    action=__cmd_all_cards_action
)
