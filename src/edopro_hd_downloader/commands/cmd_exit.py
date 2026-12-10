from edopro_hd_downloader.commands.typing import CommandReturn, DownloaderCommand


def __cmd_exit_action(_: str) -> CommandReturn:
    print("Bye bye <3")
    raise SystemExit(0)


COMMAND_EXIT = DownloaderCommand(
    name="exit",
    help_text="closes the program",
    action=__cmd_exit_action
)

COMMAND_BYE = COMMAND_EXIT._replace(name="bye", help_text="same as exit")
