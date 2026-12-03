from contextlib import closing
from urllib.parse import urlencode

from edopro_hd_downloader import config
from edopro_hd_downloader.card_identity import api_identity, card_page, is_ignored_id, local_card_name
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.tracker import open_manifest


def show_card_links(user_input, *, yugipedia=False):
    args = get_args(user_input).split()
    if not args or any(not value.isascii() or not value.isdecimal() or len(value) > 9 or int(value) == 0
                       for value in args):
        command = "yugipedia" if yugipedia else "ygoprodeck"
        print(f"Use /{command} <ID> [more IDs].")
        return []

    with closing(open_manifest()) as db:
        for card_id in dict.fromkeys(map(int, args)):
            if is_ignored_id(card_id):
                continue
            identity = api_identity(db, card_id)
            if yugipedia:
                name = identity[0] if identity else local_card_name(card_id)
                query = urlencode({"search": name if name != "name unavailable" else str(card_id)})
                url = f"https://yugipedia.com/wiki/Special:Search?{query}"
            else:
                url = card_page(identity[1] if identity else card_id)
            print(f"{card_id} - {url}")
    return []


def show_yugipedia_links(user_input):
    action = get_args(user_input).casefold()
    if action not in {"enable", "disable", "toggle", "status"}:
        return show_card_links(user_input, yugipedia=True)
    if action != "status":
        enabled = not config.YUGIPEDIA_ENABLED if action == "toggle" else action == "enable"
        try:
            config.write_setting("yugipedia_enabled", enabled)
        except (OSError, ValueError) as error:
            print(error)
            return []
        config.YUGIPEDIA_ENABLED = enabled
    print(f"Yugipedia artwork requests are {'enabled' if config.YUGIPEDIA_ENABLED else 'disabled'}.")
    return []


COMMAND_YGOPRODECK = DownloaderCommand(
    "ygoprodeck", "prints YGOPRODeck card links for the given IDs", show_card_links, "ygoprodeck <ID> [more IDs]",
)
COMMAND_YUGIPEDIA = DownloaderCommand(
    "yugipedia", "prints Yugipedia card links or manages artwork access", show_yugipedia_links, "yugipedia <ID> [more IDs]",
)
