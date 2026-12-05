from edopro_hd_downloader.command_handler import CommandHandler
from edopro_hd_downloader.commands.typing import CommandReturn, DownloaderCommand, download_stages
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.input_handler import handle_input


def __cmd_force_action(user_input: str) -> CommandReturn:
    target = get_args(user_input)
    if CommandHandler.find_command(target) is None:
        print("Use force <download command> (example: force allbase).")
        return None
    result = handle_input(target)
    if result is None:
        return None

    return (
        [card._replace(force=True) for card in cards]
        for cards in download_stages(result)
    )


COMMAND_FORCE = DownloaderCommand(
    name="force",
    shown_name="force <input>",
    help_text="refreshes a download command unconditionally (example: force allbase)",
    action=__cmd_force_action,
)
