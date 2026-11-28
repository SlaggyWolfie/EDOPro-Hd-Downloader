from edopro_hd_downloader.commands.typing import DownloadCard, DownloaderCommand, CommandReturn
from edopro_hd_downloader.web_access.ygoprodeck_api import get_all_tokens

def __cmd_all_tokens_action(_: str) -> CommandReturn:
    return [
        DownloadCard(c, False, False)
        for c in get_all_tokens()
    ]


COMMAND_ALLTOKENS = DownloaderCommand(
    name="alltokens",
    help_text="downloads all tokens",
    action=__cmd_all_tokens_action
)
