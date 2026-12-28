import re
from collections import Counter
from pathlib import Path

from edopro_hd_downloader.card_identity import card_label
from edopro_hd_downloader.session_log import file_link
from edopro_hd_downloader import config
from edopro_hd_downloader.card_identity import is_ignored_id, is_rush_id
from edopro_hd_downloader.web_access.yugipedia import VERIFIED_STANDALONE_IDS
from edopro_hd_downloader.commands.cmd_altarts import is_passcode, local_aliases, picture_ids
from edopro_hd_downloader.commands.cmd_deck import download_deck
from edopro_hd_downloader.commands.cmd_pre_errata import read_errata_cards
from edopro_hd_downloader.commands.cmd_prerelease import download_prerelease
from edopro_hd_downloader.commands.typing import DownloadCard
from edopro_hd_downloader.prerelease_retirement import picture_index
from edopro_hd_downloader.sync import cards_for, read_catalogue
from edopro_hd_downloader.tracker import image_path


PREVIEW_FLAGS = ("--preview", "--dry-run", "-dry", "-preview")
NATIVE_PREVIEWS = {"purge", "purgeheavy", "errata"}
BULK_PREVIEWS = {"all", "allbase", "allcards", "allfields", "allnoprerelease"}
PLANNED_PREVIEWS = BULK_PREVIEWS | {"deck", "alt", "altart", "altarts", "prerelease"}


def preview_input(user_input):
    tokens = list(re.finditer(r"""(?:"[^"]*"|'[^']*'|[^\s"'])+""", user_input))
    options = [token for token in tokens if token[0] in PREVIEW_FLAGS]
    if not options:
        return None
    cleaned = user_input
    for option in reversed(options):
        cleaned = cleaned[:option.start()] + cleaned[option.end():]
    words = cleaned.split()
    force = False
    while words and words[0].casefold() in {"force", "silent"}:
        force |= words.pop(0).casefold() == "force"
        cleaned = cleaned.strip().split(maxsplit=1)[1] if len(cleaned.split(maxsplit=1)) > 1 else ""
    if not words:
        return "", "", force
    command = words[0].casefold()
    args = cleaned.strip().split(maxsplit=1)
    return command, args[1] if len(args) > 1 else "", force


def alternate_candidates(catalogue, args):
    ids = args.split()
    ids = [value for value in ids if value != "--yugipedia"]
    if any(not is_passcode(value) for value in ids):
        print("Use alt --preview [--yugipedia] [ID ...].")
        return None
    aliases = local_aliases()
    historical = read_errata_cards()
    installed = picture_ids()
    if ids:
        seeds = set(map(int, ids)) - historical.keys()
    else:
        seeds = installed | {
            code for code, parent in aliases.items()
            if code not in historical and parent not in historical
            and not any(is_rush_id(value) or is_ignored_id(value) for value in (code, parent))
        }
    seeds |= {aliases[code] for code in seeds if code in aliases}
    codes = seeds.copy() if ids else {code for code in VERIFIED_STANDALONE_IDS if not is_ignored_id(code)}
    codes |= {code for code, parent in aliases.items() if parent in seeds}
    for record in catalogue:
        images = {image["id"] for image in record["images"]}
        if seeds.intersection(images | {record["id"]}) or (not ids and len(images) > 1):
            codes.update(images)
    print("Alternate artwork candidates are based on local CDBs and the saved catalogue.")
    return [DownloadCard(code, False) for code in sorted(codes - historical.keys())]


def report_plan(db, command, args, force):
    catalogue = read_catalogue(db) if command in BULK_PREVIEWS or command in {"alt", "altart", "altarts"} else ()
    if command == "deck":
        cards = download_deck(f"deck {args}")
    elif command == "prerelease":
        cards = download_prerelease(f"prerelease {args}")
    elif command in {"alt", "altart", "altarts"}:
        cards = alternate_candidates(catalogue, args)
    else:
        if args.strip():
            print(f"Use {command} --preview without additional arguments.")
            return False
        if not catalogue:
            print("No saved catalogue. Card and crop counts require a live catalogue lookup.")
        cards = [
            card for entry in catalogue for card in cards_for(entry)
            if (command != "allcards" or not card.artwork) and (command != "allfields" or card.artwork)
        ]
        if command == "all":
            cards.extend(download_prerelease("prerelease"))
            cards.extend(alternate_candidates(catalogue, ""))
    if cards is None:
        return False

    indexed = {False: picture_index(Path("pics")), True: picture_index(Path("pics/field"))}
    tracked = {row[0] for row in db.execute("SELECT path FROM images WHERE digest IS NOT NULL")}
    counts = Counter()
    checks = []
    seen = set()
    for card in cards:
        path = image_path(card)
        if path in seen or any(is_rush_id(code) or is_ignored_id(code) for code in (card.card_id, int(path.stem))):
            continue
        seen.add(path)
        existing = indexed[card.artwork].get(int(path.stem), ())
        if not existing:
            counts["missing"] += 1
            if len(checks) < 11:
                checks.append(f"{file_link(path)} - {card_label(db, card.card_id)} (ID {card.card_id})")
        elif force:
            counts["refresh"] += 1
            if len(checks) < 11:
                checks.append(f"{file_link(path)} - {card_label(db, card.card_id)} (ID {card.card_id})")
        else:
            counts["present"] += 1
            if any(file.as_posix() in tracked for file in existing):
                counts["tracked"] += 1
    print(f"Preview for {command}: {len(seen):,} image paths, {counts['present']:,} present ({counts['tracked']:,} tracked), "
          f"{counts['missing']:,} missing, {counts['refresh']:,} selected for forced refresh.")
    if checks:
        print("  " + ", ".join(checks[:10]) + (" and more" if len(checks) > 10 else ""))
    if config.LOCAL_ARTWORK_SOURCES:
        print("Local artwork sources may be checked if the primary image is unavailable:")
        for source in config.LOCAL_ARTWORK_SOURCES:
            print(f"  {source}")
    print("Image availability, cache validity, and archive selection are confirmed during the download.")
    return True
