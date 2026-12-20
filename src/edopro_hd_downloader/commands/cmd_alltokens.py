from contextlib import closing
from pathlib import Path
import sqlite3
import re
from collections import defaultdict

from edopro_hd_downloader import config
from edopro_hd_downloader.card_identity import card_label, install_databases, is_ignored_id, is_rush_id
from edopro_hd_downloader.commands.typing import CommandReturn, DownloadCard, DownloaderCommand
from edopro_hd_downloader.console import detail
from edopro_hd_downloader.session_log import file_link
from edopro_hd_downloader.tracker import open_manifest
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


def token_generators(slots):
    # CDB aliases describe artwork slots. Summoning relationships are in card text.
    records = {}
    for path in install_databases():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                for code, name, description in db.execute("SELECT id, name, desc FROM texts"):
                    records.setdefault(code, (name, description or ""))
        except sqlite3.Error:
            continue
    by_name = defaultdict(list)
    for code, (name, _) in records.items():
        by_name[name.casefold()].append(code)
    generators = defaultdict(dict)
    targets = defaultdict(set)
    for code in slots:
        name, description = records.get(code, ("", ""))
        if name.casefold().endswith(" token"):
            targets[name.casefold()].add(code)
        stated = re.match(r'^Special Summoned (?:by|with) the effect of "([^"]+)"', description, re.I)
        if stated:
            source = stated[1]
            candidates = by_name[source.casefold()]
            generators[code][source.casefold()] = (candidates[0] if len(candidates) == 1 else None, source)
    for code, (name, description) in records.items():
        if is_ignored_id(code) or is_rush_id(code):
            continue
        for match in re.finditer(r'\bSpecial Summon (?:up to )?(?:\d+|an?)?\s*"([^"]+)"', description, re.I):
            target = match[1].casefold().removesuffix("s")
            for slot in targets.get(target, ()):
                if slot != code:
                    existing = generators[slot].get(name.casefold())
                    if existing is None or existing[0] is None:
                        generators[slot][name.casefold()] = (code, name)
    return generators


def report_tokens(user_input):
    cards = download_tokens(user_input)
    yield cards
    installed = picture_index(Path("pics"))
    missing = {convert_id(card.card_id): card.card_id for card in cards
               if convert_id(card.card_id) not in installed}
    detail(f"Token artwork still missing: {len(missing):,}.")
    if not missing:
        return
    generators = token_generators(missing)
    with closing(open_manifest()) as db:
        for slot, code in sorted(missing.items()):
            label = card_label(db, code)
            sources = [
                card_label(db, source_id, name)
                for source_id, name in sorted(generators[slot].values(), key=lambda item: item[1].casefold())
            ]
            origin = f" Generated by: {', '.join(sources)}." if sources else ""
            detail(f"{file_link(Path('pics') / f'{slot}.jpg')} - {label} (ID {slot}).{origin}")


COMMAND_ALLTOKENS = DownloaderCommand(
    name="alltokens",
    help_text="fills missing token artwork from exact sources and lists missing slots with known generators",
    action=report_tokens,
)
