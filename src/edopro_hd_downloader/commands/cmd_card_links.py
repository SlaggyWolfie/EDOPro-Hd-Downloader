from contextlib import closing
from urllib.parse import urlencode
import webbrowser

from edopro_hd_downloader.card_identity import card_label, api_identity, card_page, is_ignored_id, local_card_name
from edopro_hd_downloader.commands.cmd_altarts import is_passcode
from edopro_hd_downloader.commands.cmd_config import BOOLEAN_ACTIONS, show_boolean_setting
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.tracker import open_manifest


def show_card_links(user_input, *, yugipedia=False):
    query = get_args(user_input).strip()
    if not query:
        command = "yugipedia" if yugipedia else "ygoprodeck"
        print(f"Use {command} <card name or ID> [more IDs].")
        return []

    args = query.split()
    if not all(is_passcode(value) for value in args):
        if all(value.isdecimal() for value in args):
            print("Supply valid numeric card IDs or a card name.")
            return []
        if len(query) >= 2 and query[0] == query[-1] and query[0] in ('"', "'"):
            query = query[1:-1].strip()
        if not query:
            return []
        if yugipedia:
            url = "https://yugipedia.com/wiki/Special:Search?" + urlencode({"search": query})
        else:
            url = "https://ygoprodeck.com/card-database/?" + urlencode({"name": query})
        print(f"{query} - {url}")
        try:
            webbrowser.open(url)
        except (OSError, webbrowser.Error):
            pass
        return []

    with closing(open_manifest()) as db:
        for card_id in dict.fromkeys(map(int, args)):
            if is_ignored_id(card_id):
                continue
            identity = api_identity(db, card_id)
            name = identity[0] if identity else local_card_name(card_id)
            if yugipedia:
                query = urlencode({"search": name if name != "name unavailable" else str(card_id)})
                url = f"https://yugipedia.com/wiki/Special:Search?{query}"
            else:
                url = card_page(identity[1] if identity else card_id)
            label = str(card_id) if name == "name unavailable" else f"{card_label(db, card_id, name, identity=identity)} (ID {card_id})"
            print(f"{label} - {url}")
    return []


def show_yugipedia_links(user_input):
    action = get_args(user_input).casefold()
    if action in BOOLEAN_ACTIONS:
        return show_boolean_setting("artwork_sources.yugipedia", action)
    return show_card_links(user_input, yugipedia=True)


COMMAND_YGOPRODECK = DownloaderCommand(
    "ygoprodeck", "opens a named YGOPRODeck search or prints card links for IDs", show_card_links, "ygoprodeck <name or ID ...>",
)
COMMAND_YUGIPEDIA = DownloaderCommand(
    "yugipedia", "opens a named Yugipedia search, prints ID links, or manages artwork access", show_yugipedia_links, "yugipedia <name or ID ...>",
)
