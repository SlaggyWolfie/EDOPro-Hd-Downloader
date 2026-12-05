from pathlib import Path

from edopro_hd_downloader.commands.typing import CommandReturn, DownloadCard

DECK_DIRECTORY = Path("deck")


def __filter_card_id(cards: list[str]) -> list[int]:
    """Filters an list with card ids to remove
    repeating ones and non-ids"""

    ids: list[int] = list()
    for c in cards:
        try:
            c = int(c)
            if c not in ids:
                ids.append(int(c))
        except ValueError:
             continue
    return ids


def get_deck(name_or_path: str) -> CommandReturn:
    """Read an explicit YDK path or a name in EDOPro's deck folder."""
    path = Path(name_or_path).expanduser()
    if not path.name:
        return None
    has_extension = path.suffix.casefold() == ".ydk"
    if not has_extension:
        path = path.with_name(path.name + ".ydk")

    if path.is_absolute():
        candidates = (path,)
    elif has_extension or path.parent != Path("."):
        candidates = (path, DECK_DIRECTORY / path)
    else:
        candidates = (DECK_DIRECTORY / path,)

    deck_path = next((candidate for candidate in candidates if candidate.is_file()), None)
    if deck_path is None:
        return None
    with deck_path.open(encoding="utf-8-sig") as deck:
        cards = __filter_card_id([line.strip() for line in deck])
    return [DownloadCard(card_id, False) for card_id in cards]
