from typing import Optional
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.commands.utils import get_first_word


class CommandHandler:
    """Class to manage the use of commands"""

    commands: dict[str, DownloaderCommand] = dict()
    """Dict of all available commands (maps command name to command).

    If you add a command you should put it here using
    `CommandHandler.add_command` and adding the import on `commands/setup.py`.
    """

    @staticmethod
    def find_command(user_input: str) -> Optional[DownloaderCommand]:
        """Find the command named by the first word of the input."""
        return CommandHandler.commands.get(get_first_word(user_input).casefold())

    @staticmethod
    def add_command(command: DownloaderCommand):
        """Adds a DownloaderCommand to be available to use on user input"""

        CommandHandler.commands[command.name] = command
