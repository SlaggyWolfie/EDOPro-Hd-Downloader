from edopro_hd_downloader.command_handler import CommandHandler
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args, get_first_word
from edopro_hd_downloader.console import activity, enable_silent
from edopro_hd_downloader.input_handler import handle_input


DOWNLOAD_COMMANDS = {
    "all", "allbase", "allcards", "allfields", "allnoprerelease", "alltokens",
    "altarts", "alt", "altart", "prerelease", "sync",
}


def silent(user_input):
    target = get_args(user_input)
    command = target
    while get_first_word(command) in ("/force", "/silent"):
        command = get_args(command)
    if not command or (
        command.startswith("/") and (
            (action := CommandHandler.find_command(command)) is None
            or action.name not in DOWNLOAD_COMMANDS
        )
    ):
        print("Use /silent <deck or download command> (example: /silent /all).")
        return []
    enable_silent()
    if get_first_word(command) not in ("/all", "/allnoprerelease"):
        activity({
            "/alt": "Looking for missing alternate artwork...",
            "/altart": "Looking for missing alternate artwork...",
            "/altarts": "Looking for missing alternate artwork...",
            "/prerelease": "Processing prerelease artwork...",
            "/sync": "Checking for artwork updates...",
        }.get(get_first_word(command), "Downloading artwork..."))
    return handle_input(target)


COMMAND_SILENT = DownloaderCommand(
    "silent", "shows compact progress for a deck or download command", silent, "silent <input>",
)
