from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.deckread import get_deck


def download_deck(user_input):
    args = user_input.split(maxsplit=1)
    if len(args) == 1:
        print('Use deck <name or path> (example: deck "My Deck").')
        return []
    name = args[1].strip()
    if len(name) >= 2 and name[0] == name[-1] and name[0] in ('"', "'"):
        name = name[1:-1]
    try:
        cards = get_deck(name) if name else None
    except (OSError, UnicodeError, ValueError) as error:
        print(f"Could not read deck: {error}")
        return None
    if cards is None:
        print(f"Deck not found: {name}")
    return cards


COMMAND_DECK = DownloaderCommand(
    "deck", "downloads artwork for an EDOPro deck by name or file path", download_deck, "deck <name or path>",
)
