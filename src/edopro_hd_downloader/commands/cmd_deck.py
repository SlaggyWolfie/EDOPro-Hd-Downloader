from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.deckread import get_deck


def download_deck(user_input):
    args = user_input.split(maxsplit=1)
    if len(args) == 1:
        print('Use deck <name> (example: deck "My Deck").')
        return []
    name = args[1].strip()
    if len(name) >= 2 and name[0] == name[-1] and name[0] in ('"', "'"):
        name = name[1:-1]
    if name.casefold().endswith(".ydk"):
        name = name[:-4]
    cards = get_deck(name) if name else None
    if cards is None:
        print(f"Deck not found: {name}")
    return cards


COMMAND_DECK = DownloaderCommand(
    "deck", "downloads artwork for a named EDOPro deck", download_deck, "deck <name>",
)
