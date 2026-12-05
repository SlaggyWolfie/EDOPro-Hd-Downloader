from edopro_hd_downloader.command_handler import CommandHandler
from edopro_hd_downloader.commands.typing import CommandReturn


def handle_input(user_input: str) -> CommandReturn:
    command = CommandHandler.find_command(user_input)
    return command.action(user_input) if command else None
