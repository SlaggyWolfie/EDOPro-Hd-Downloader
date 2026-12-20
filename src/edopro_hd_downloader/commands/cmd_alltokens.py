from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import sqlite3

from PIL import Image

from edopro_hd_downloader import config
from edopro_hd_downloader.alias_art import artwork_distance, artwork_sample, stock_alias_image
from edopro_hd_downloader.archive_art import archive_scan
from edopro_hd_downloader.card_identity import card_label, card_name, install_databases, is_ignored_id, is_rush_id
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.constants import EDOPRO_PICS
from edopro_hd_downloader.commands.typing import CommandReturn, DownloadCard, DownloaderCommand
from edopro_hd_downloader.console import detail, progress_iter
from edopro_hd_downloader.id_conversor import convert_id
from edopro_hd_downloader.prerelease_retirement import picture_index
from edopro_hd_downloader.session_log import file_link, source_link
from edopro_hd_downloader.tracker import image_url, open_manifest
from edopro_hd_downloader.web_access.downloader import IMAGE_ERRORS, ImageRequest, save_image, transfer_image
from edopro_hd_downloader.web_access.placeholders import is_card_back
from edopro_hd_downloader.web_access.request_helper import DownloadPaused, make_request
from edopro_hd_downloader.web_access.scan_cache import scan_bytes
from edopro_hd_downloader.web_access.ygoprodeck_api import get_all_tokens
from edopro_hd_downloader.web_access.yugipedia import find_card_scan, verified_card_scan

TOKEN_TYPE = 0x4000
SPECIAL_PURPOSE_TOKEN_IDS = frozenset({
    946,  # Generic Token placeholder
    10000050, 10000060, 10000070,  # Legendary Dragon name codes
    10000110, 10000120,  # Names applied by effects
    200000001, 200000003, 200000005,  # ZEXAL shout selections
})
LOCAL_EXACT_SOURCES = frozenset({"local_artwork_sources", "yugipedia_verified"})
CATALOGUE_EXACT_SOURCES = LOCAL_EXACT_SOURCES | {"ygoprodeck"}


def ignored_token_slot(code):
    return code in SPECIAL_PURPOSE_TOKEN_IDS or is_rush_id(code) or is_ignored_id(code)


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
        if not any(ignored_token_slot(value) for value in (code, parent))
    }


def download_tokens(_: str, *, installed_tokens=None) -> CommandReturn:
    tokens = local_tokens()
    installed = picture_index(Path("pics"))
    # CDB aliases identify distinct slots, never an image URL for the parent.
    catalogue = get_all_tokens() if config.artwork_provider_enabled("ygoprodeck") else []
    by_slot = {}
    for code in sorted(set(catalogue), key=lambda code: (convert_id(code) != code, code)):
        slot = convert_id(code)
        if not (ignored_token_slot(code) or ignored_token_slot(slot)):
            by_slot.setdefault(slot, code)

    slots = {slot for code in tokens if not ignored_token_slot(slot := convert_id(code))} | by_slot.keys()
    if installed_tokens is not None:
        installed_tokens.update((slot, by_slot.get(slot)) for slot in slots & installed.keys())
    cards = [
        DownloadCard(by_slot[slot], False, providers=CATALOGUE_EXACT_SOURCES)
        if slot in by_slot else DownloadCard(slot, False, providers=LOCAL_EXACT_SOURCES)
        for slot in sorted(slots - installed.keys())
        if not (Path("pics") / f"{slot}.jpg").is_symlink()
    ]
    print(f"Token artwork: {len(tokens):,} local CDB IDs ({sum(bool(parent) for parent in tokens.values()):,} aliases), "
          f"{len(slots & installed.keys()):,} installed, {len(cards):,} missing.")
    return cards


def matching_token_art(stock):
    reference = artwork_sample(stock)

    def matches(data):
        with Image.open(BytesIO(data)) as image:
            if image.width < 480 or image.height < 680:
                return False
        return artwork_distance(reference, artwork_sample(data)) <= 10

    return matches


def token_upgrade(db, slot, source_id, path, stock):
    with Image.open(BytesIO(stock)) as image:
        width, height = image.size
    same_art = matching_token_art(stock)

    def larger_hd(data):
        with Image.open(BytesIO(data)) as image:
            return image.width >= 480 and image.height >= 680 and image.width > width and image.height > height

    def matches(data):
        return larger_hd(data) and same_art(data)

    for provider in config.artwork_provider_order():
        try:
            if provider == "ygoprodeck" and source_id is not None:
                source = image_url(DownloadCard(source_id, False))
                data, _, _ = transfer_image(ImageRequest(path, source, None, {}))
                scan = source, data
            elif provider == "local_artwork_sources":
                scan = archive_scan(slot)
            elif provider == "yugipedia_verified":
                scan = verified_card_scan(slot)
            elif provider == "yugipedia":
                scan = find_card_scan(db, card_name(db, slot), matches_artwork=matches)
            else:
                continue
            if scan is not None and larger_hd(scan[1]):
                if provider == "yugipedia_verified" or same_art(scan[1]):
                    return scan
        except (*IMAGE_ERRORS, Image.DecompressionBombError):
            continue
    return None


def discover_missing_tokens(db, missing):
    for slot, code in progress_iter(sorted(missing.items()), "Yugipedia: checking missing token artwork"):
        path = Path("pics") / f"{slot}.jpg"
        name = card_name(db, code)
        if name.casefold() in {"name unavailable", "unknown", "???"}:
            continue
        try:
            # The stock image for this exact slot is evidence of its artwork, even
            # when several variants share a name or the slot is a CDB alias.
            stock = scan_bytes(EDOPRO_PICS.format(slot), make_request)
            if is_card_back(stock):
                continue
            scan = find_card_scan(db, name, matches_artwork=matching_token_art(stock))
            if scan is None or slot in picture_index(path.parent):
                continue
            source, data = scan
            if path.is_symlink():
                continue
            with db:
                save_image(db, ImageRequest(path, source, None, {}), (data, None, None))
            del missing[slot]
            detail(f"{file_link(path)} - {card_label(db, code, name)} (ID {slot}) - installed matching Yugipedia token scan. {source_link(source)}")
        except DownloadPaused:
            print("Yugipedia token discovery paused by the artwork provider.")
            break
        except (*IMAGE_ERRORS, Image.DecompressionBombError):
            continue


def upgrade_stock_tokens(db, installed_tokens, installed):
    overrides = {row[0] for row in db.execute("SELECT passcode FROM overrides")}
    candidates = []
    for slot in sorted(installed_tokens.keys() - overrides):
        for path in installed.get(slot, ()):
            if path.suffix.casefold() not in {".jpg", ".jpeg"}:
                continue
            try:
                with Image.open(path) as image:
                    if image.width < 480 or image.height < 680:
                        candidates.append((slot, path))
            except (*IMAGE_ERRORS, Image.DecompressionBombError):
                continue
    for slot, path in progress_iter(candidates, "Checking low-resolution token artwork"):
        try:
            stock = stock_alias_image(db, slot, path)
            if stock is None:
                continue
            label = f"{file_link(path)} - {card_label(db, slot)} (ID {slot})"
            replacement = token_upgrade(db, slot, installed_tokens[slot], path, stock)
            if replacement is None:
                detail(f"{label} - stock EDOPro token image kept. No eligible HD artwork.")
                continue
            source, data = replacement
            if path.is_symlink() or path.read_bytes() != stock:
                continue
            with db:
                save_image(db, ImageRequest(path, source, sha256(stock).hexdigest(), {}), (data, None, None))
            detail(f"{label} - upgraded stock EDOPro token artwork. {source_link(source)}")
        except DownloadPaused:
            print("Token artwork upgrades paused by the artwork provider.")
            break
        except (*IMAGE_ERRORS, Image.DecompressionBombError) as error:
            detail(f"{file_link(path)} - token artwork upgrade skipped. {error}")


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
    args = get_args(user_input).split()
    if args not in ([], ["--yugipedia"]):
        print("Use alltokens [--yugipedia].")
        return None
    return token_stages(bool(args))


def token_stages(use_yugipedia):
    with config.allow_yugipedia(True if use_yugipedia else None):
        yield from process_tokens()


def process_tokens():
    installed_tokens = {}
    cards = download_tokens("alltokens", installed_tokens=installed_tokens)
    yield cards
    installed = picture_index(Path("pics"))
    with closing(open_manifest()) as db:
        upgrade_stock_tokens(db, installed_tokens, installed)
    missing = {convert_id(card.card_id): card.card_id for card in cards
               if convert_id(card.card_id) not in installed}
    if missing and config.yugipedia_available():
        with closing(open_manifest()) as db:
            discover_missing_tokens(db, missing)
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
    help_text="fills missing tokens, upgrades matching stock artwork, and lists missing slots with known generators",
    action=report_tokens,
    shown_name="alltokens [--yugipedia]",
)
