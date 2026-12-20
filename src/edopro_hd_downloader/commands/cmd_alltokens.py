from contextlib import closing
from pathlib import Path
import sqlite3

from edopro_hd_downloader import config
from edopro_hd_downloader.card_identity import install_databases, is_ignored_id, is_rush_id
from edopro_hd_downloader.commands.typing import CommandReturn, DownloadCard, DownloaderCommand
from edopro_hd_downloader.id_conversor import convert_id
from edopro_hd_downloader.prerelease_retirement import picture_index
from edopro_hd_downloader.web_access.ygoprodeck_api import get_all_tokens


TOKEN_TYPE = 0x4000
LOCAL_EXACT_SOURCES = frozenset({"local_artwork_sources", "yugipedia_verified"})
CATALOGUE_EXACT_SOURCES = LOCAL_EXACT_SOURCES | {"ygoprodeck"}


def local_tokens():
    tokens = {}
    for path in install_databases():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                rows = db.execute("SELECT id, alias FROM datas WHERE (type & ?) != 0", (TOKEN_TYPE,))
                for code, parent in rows:
                    tokens.setdefault(code, parent)
        except sqlite3.Error as error:
            print(f"Could not read token IDs from {path}: {error}")
    return {
        code: parent for code, parent in tokens.items()
        if not any(is_rush_id(value) or is_ignored_id(value) for value in (code, parent))
    }


def download_tokens(_: str) -> CommandReturn:
    tokens = local_tokens()
    installed = picture_index(Path("pics"))
    # CDB aliases identify distinct slots, never an image URL for the parent.
    catalogue = get_all_tokens() if config.artwork_provider_enabled("ygoprodeck") else []
    by_slot = {}
    for code in sorted(set(catalogue), key=lambda code: (convert_id(code) != code, code)):
        slot = convert_id(code)
        if not (is_rush_id(slot) or is_ignored_id(slot)):
            by_slot.setdefault(slot, code)

    slots = {convert_id(code) for code in tokens} | by_slot.keys()
    cards = [
        DownloadCard(by_slot[slot], False, providers=CATALOGUE_EXACT_SOURCES)
        if slot in by_slot else DownloadCard(slot, False, providers=LOCAL_EXACT_SOURCES)
        for slot in sorted(slots - installed.keys())
        if not (Path("pics") / f"{slot}.jpg").is_symlink()
    ]
    print(f"Token artwork: {len(tokens):,} local CDB IDs ({sum(bool(parent) for parent in tokens.values()):,} aliases), "
          f"{len(slots & installed.keys()):,} installed, {len(cards):,} missing.")
    return cards


COMMAND_ALLTOKENS = DownloaderCommand(
    name="alltokens",
    help_text="fills missing token artwork using the local CDBs and exact image sources",
    action=download_tokens,
)
