from edopro_hd_downloader.command_handler import CommandHandler
from edopro_hd_downloader.commands.typing import CommandReturn, DownloaderCommand


def show_help(_: str) -> CommandReturn:
    print("Enter a deck name without .ydk to download that deck's card images.")
    print("For a first-time bulk setup, run /all. Later, run /sync to check for changes.\n")
    commands = sorted(CommandHandler.commands.values(), key=lambda cmd: cmd.name)
    width = max(len(cmd.get_shown_name()) for cmd in commands)
    for command in commands:
        print(f"/{command.get_shown_name().ljust(width)} - {command.help_text}")

    print("""
Examples
  /sync; /errata                  run commands in sequence
  /silent /all                    show compact progress for bulk setup
  /altarts 1861629                 find missing Decode Talker artwork
  /sync card 1861629                revalidate Decode Talker images
  /sync set BLGG-EN137              revalidate images for a printing
  /art list                         list configurable printing overrides
  /art use BLGG-EN137 TCG-EN         install a matching verified JPEG from art_variants.json
  /art reset 12381100               restore the default image for that passcode
""".rstrip())
    return []


COMMAND_HELP = DownloaderCommand("help", "show commands and examples", show_help)
HELP_ALIASES = tuple(
    COMMAND_HELP._replace(name=name, help_text="same as /help")
    for name in ("man", "manual")
)
