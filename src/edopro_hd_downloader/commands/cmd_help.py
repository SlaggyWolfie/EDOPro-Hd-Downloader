from edopro_hd_downloader.command_handler import CommandHandler
from edopro_hd_downloader.commands.cmd_art_sources import ARTWORK_SOURCE_HELP
from edopro_hd_downloader.commands.typing import CommandReturn, DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args, get_first_word


ALIASES = {"altart": "alt", "altarts": "alt", "man": "help", "manual": "help"}


DETAILS = {
    "all": "Initializes or refreshes the sync catalogue, then downloads full cards, Field Spell crops, and local prerelease artwork. It then runs alt.",
    "alltokens": "Use alltokens --yugipedia for a one-run search, or enable Yugipedia in the config. Live scans must match the artwork of the exact EDOPro token slot.",
    "allcards": "Downloads full-card images, including artwork IDs listed by YGOPRODeck. For crops, run allfields. For local prerelease IDs, run prerelease.",
    "allnoprerelease": "Runs the catalogue and bulk image stages of all. Use prerelease or alt to run either follow-up scan separately.",
    "allbase": "Downloads full-card images and Field Spell crops directly from the bulk catalogue.",
    "art": "Usage: art list, art use <set code> <region>, or art reset <ID>.",
    "sync": "Usage: sync, sync now, sync card <ID>, or sync set <name or code>.",
    "purge": "Use purge --preview to list obsolete files before deleting them.",
    "purgeheavy": "Use purgeheavy --preview to list obsolete and stock EDOPro images before deleting them.",
    "artsources": ARTWORK_SOURCE_HELP,
    "errata": "Use errata --preview [--yugipedia] [ID ...] to review candidates, errata pin <ID> <Yugipedia filename> to select a printing, or errata unpin <ID> to restore automatic selection.",
    "yugipedia": "Use yugipedia <ID> [more IDs] for links. Use yugipedia enable, disable, toggle, or status for artwork access.",
    "config": "Use config to list Boolean settings. Use config artwork_sources.yugipedia disable to turn off gallery scans while keeping verified files eligible. Logging changes apply the next time the downloader starts.",
    "reveal": "Use reveal <ID or card name> for installed card images and crops. Add --field before the ID or name to select crops only.",
    "clear": "Clears the downloader database, including sync history and artwork selections. Files in pics stay in place.",
}


def show_help(user_input: str) -> CommandReturn:
    args = get_args(user_input)
    if args:
        name = get_first_word(args).casefold()
        command = CommandHandler.find_command(ALIASES.get(name, name))
        if command is None:
            print(f"Unknown command {name}. Use help to list commands.")
            return []
        print(f"{command.get_shown_name()} - {command.help_text}")
        if detail := DETAILS.get(command.name):
            print(detail)
        return []

    print("Use deck <name or path> to download the images for an EDOPro deck.")
    print("For a first-time bulk setup, run all. Later, run sync to check for changes.\n")
    commands = sorted((cmd for cmd in CommandHandler.commands.values() if cmd.name not in ALIASES),
                      key=lambda cmd: cmd.name)
    width = max(len(cmd.get_shown_name()) for cmd in commands)
    for command in commands:
        print(f"{command.get_shown_name().ljust(width)} - {command.help_text}")

    print("Use --preview (also --dry-run or -dry) to plan supported commands without changing images.")
    print("""
Examples
  deck "My Deck"                  download images for a deck
  help sync                     show help for a command
  sync; errata                  run commands in sequence
  silent all                    show compact progress for bulk setup
  alt 1861629                 find missing Decode Talker artwork
  sync card 1861629                revalidate Decode Talker images
  sync set BLGG-EN137              revalidate images for a printing
  art list                         list configurable printing overrides
  art use BLGG-EN137 TCG-EN         install a matching verified JPEG from art_variants.json
  art reset 12381100               restore the default image for that passcode
""".rstrip())
    return []


COMMAND_HELP = DownloaderCommand("help", "show all commands or help for one command", show_help, "help [command]")
HELP_ALIASES = tuple(
    COMMAND_HELP._replace(name=name, help_text="same as help", shown_name=f"{name} [command]")
    for name in ("man", "manual")
)
