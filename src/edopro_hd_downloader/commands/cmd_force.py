from edopro_hd_downloader.commands.typing import CommandReturn, DownloaderCommand, download_stages
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.input_handler import handle_input


def __cmd_force_action(user_input: str) -> CommandReturn:
    result = handle_input(get_args(user_input))
    if result is None:
        return None

    return (
        [card._replace(force=True) for card in cards]
        for cards in download_stages(result)
    )


COMMAND_FORCE = DownloaderCommand(
    name="force",
    shown_name="force <input>",
    help_text="refreshes a deck or download command unconditionally (example: /force /allbase)",
    action=__cmd_force_action,
)
