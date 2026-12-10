from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from hashlib import sha256
from io import BytesIO
from itertools import batched
import json
from pathlib import Path
import sqlite3
from time import time

from PIL import Image
import requests

from edopro_hd_downloader import config
from edopro_hd_downloader.archive_art import archive_scan
from edopro_hd_downloader.alias_art import alias_artwork_matcher, stock_alias_image
from edopro_hd_downloader.console import detail, progress_iter
from edopro_hd_downloader.card_identity import is_rush_id, is_rush_record, is_ignored_id, local_card_name
from edopro_hd_downloader.commands.cmd_pre_errata import read_errata_cards
from edopro_hd_downloader.commands.typing import DownloadCard, DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.constants import ID_CONVERSION, YGOPRODECK_CARDS_URL
from edopro_hd_downloader.extended_art import download_extended_art
from edopro_hd_downloader.prerelease_retirement import picture_index
from edopro_hd_downloader.sync import read_catalogue, update_catalogue
from edopro_hd_downloader.tracker import RETIRED_REASON, image_path, image_url, mark_unavailable, open_manifest, record_artwork_attempt
from edopro_hd_downloader.web_access.downloader import (
    ImageRequest, Outcome, card_request, install_yugipedia_fallback, save_image, transfer_image,
)
from edopro_hd_downloader.web_access.request_helper import DownloadPaused, make_request
from edopro_hd_downloader.web_access.yugipedia import VERIFIED_SCANS, find_card_scan, verified_card_scan

LOOKUP_WORKERS = 8
NO_MATCH = "No card matching your query was found"


def is_passcode(value):
    return value.isascii() and value.isdecimal() and len(value) <= 9 and int(value) > 0


def picture_ids():
    return {
        int(path.stem) for path in Path("pics").iterdir()
        if path.is_file() and path.suffix.lower() in (".jpg", ".jpeg", ".png") and is_passcode(path.stem)
    }


def local_aliases():
    paths = [Path("cards.cdb")]
    paths.extend(Path("expansions").glob("*.cdb"))
    paths.extend(Path("repositories").glob("*/*.cdb"))
    aliases = {}
    for path in paths:
        if not path.is_file():
            continue
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                for code, parent in db.execute(
                    "SELECT id, alias FROM datas WHERE alias > 0 AND ABS(id - alias) BETWEEN 1 AND 10"
                ):
                    aliases.setdefault(code, parent)
        except sqlite3.Error as error:
            print(f"Could not read artwork aliases from {path}: {error}")
    return aliases


def fetch_cards(params):
    try:
        records = make_request(YGOPRODECK_CARDS_URL, params={**params, "misc": "yes"}).json()["data"]
        return [record for record in records if not is_rush_record(record)]
    except requests.HTTPError as error:
        response = error.response
        if response is not None and response.status_code == 400:
            try:
                body = response.json()
            except ValueError:
                body = None
            if isinstance(body, dict) and NO_MATCH in str(body.get("error", "")):
                return []
        raise


def lookup_group(group, catalogue_names):
    try:
        records = fetch_cards({"id": ",".join(map(str, group))})
    except (ValueError, KeyError, requests.RequestException) as error:
        return {}, f"Could not look up {len(group)} passcodes ({error}). They remain eligible for retry."

    matches = {}
    for card in records:
        for code in {card["id"], *(image["id"] for image in card["card_images"])}:
            matches[code] = card
    names = {
        card["name"] for card in records
        if len(card["card_images"]) == 1 and card["name"] not in catalogue_names
        and "|" not in card["name"]
    }
    if names:
        try:
            families = {card["name"]: card for card in fetch_cards({"name": "|".join(sorted(names))})}
        except (ValueError, KeyError, requests.RequestException) as error:
            return matches, f"Could not expand {len(names)} artwork families ({error}). They remain eligible for retry."
        for code, card in matches.items():
            family = families.get(card["name"])
            if family and code in {image["id"] for image in family["card_images"]}:
                matches[code] = family
    return matches, None


def lookup_unknown(db, ids, catalogue_names):
    version = db.execute("SELECT value FROM settings WHERE key = 'catalogue_version'").fetchone()["value"]
    with db:
        db.execute("DELETE FROM art_lookups WHERE version != ?", (version,))
    cached = {row["id"]: json.loads(row["record"]) for row in db.execute("SELECT * FROM art_lookups")}
    deferred = set()
    groups = list(batched(sorted(ids - cached.keys()), 50))
    if groups:
        executor = ThreadPoolExecutor(max_workers=LOOKUP_WORKERS)
        try:
            futures = {executor.submit(lookup_group, group, catalogue_names): group for group in groups}
            completed = as_completed(futures)
            # Wait for each result inside the progress context so it animates during network stalls.
            for _ in progress_iter(groups, "YGOPRODeck: looking up alternate artwork"):
                future = next(completed)
                group = futures[future]
                matches, warning = future.result()
                if warning:
                    print(warning)
                    deferred.update(group)
                with db:
                    for code in group:
                        cached[code] = matches.get(code)
                        if code not in deferred:
                            db.execute("INSERT INTO art_lookups VALUES (?, ?, ?)",
                                       (code, version, json.dumps(cached[code])))
        finally:
            executor.shutdown(wait=True, cancel_futures=True)
    return {code: cached[code] for code in ids if cached.get(code) is not None}, deferred


def missing_alternates(db, requested, installed, aliases, historical=()):
    by_code = {}
    by_name = {}
    catalogue_families = set()
    for card in read_catalogue(db):
        by_name.setdefault(card["name"], []).append(card)
        if len(card["images"]) > 1:
            catalogue_families.add(card["id"])
        for code in {card["id"], *(image["id"] for image in card["images"])}:
            by_code[code] = card

    if requested is None:
        requested = installed | {
            code for code, parent in aliases.items()
            if not any(value in historical or is_rush_id(value) or is_ignored_id(value) for value in (code, parent))
        } | catalogue_families
    requested = {code for code in requested if code not in historical and not is_ignored_id(code)}
    reverse_ids = {target: source for source, target in ID_CONVERSION.items()}
    ids = {reverse_ids.get(code, code) for code in requested}
    parents = {reverse_ids.get(aliases[code], aliases[code]) for code in requested if code in aliases}
    ids.update(parents)
    families = ids.copy()
    ids.update(
        reverse_ids.get(code, code) for code, parent in aliases.items()
        if reverse_ids.get(parent, parent) in families and code not in installed
    )
    ids = {code for code in ids if code not in historical and not is_rush_id(code) and not is_ignored_id(code)}
    unknown = ids - by_code.keys()
    recovered, deferred = lookup_unknown(db, unknown, by_name) if unknown else ({}, set())
    unmatched = unknown - recovered.keys() - deferred
    variants = set()
    for code in ids:
        card = by_code.get(code)
        if card:
            variants.update(image["id"] for image in card["images"])
        else:
            found = recovered.get(code)
            if found:
                variants.update(image["id"] for image in found["card_images"])
                matching = by_name.get(found["name"], [])
                if len(matching) == 1:
                    variants.update(image["id"] for image in matching[0]["images"])

    downloads = [
        card for card in (DownloadCard(code, False) for code in sorted(variants))
        if card.card_id not in historical and not (is_rush_id(card.card_id) or is_ignored_id(card.card_id))
        and not is_ignored_id(ID_CONVERSION.get(card.card_id, card.card_id))
        and ID_CONVERSION.get(card.card_id, card.card_id) not in installed
        and not image_path(card).exists()
    ]
    return downloads, unmatched


def find_alternates(requested):
    try:
        with closing(open_manifest()) as db:
            installed = picture_ids()
            if requested is not None:
                for card_id in sorted(code for code in requested if is_rush_id(code)):
                    print(f"Skipped Rush Duel card {card_id}.")
            historical = read_errata_cards()
            if requested is not None:
                requested = {code for code in requested if code not in historical and not is_ignored_id(code)}
                if not requested:
                    print("No eligible card IDs to scan.")
                    return [], set(), {}
            update_catalogue(db, int(time()))
            aliases = local_aliases()
            cards, unmatched = missing_alternates(db, requested, installed, aliases, historical)
            with db:
                for code in unmatched:
                    record_artwork_attempt(db, image_path(DownloadCard(code, False)), "YGOPRODeck",
                                           "no exact artwork ID in catalogue or passcode lookup")
            print(f"Found {len(cards)} missing YGOPRODeck image IDs for these card families.")
            return cards, unmatched, aliases
    except (OSError, ValueError, KeyError, IndexError, requests.RequestException) as error:
        print(f"Alternate art lookup failed: {error}")
    return [], set(), {}


def finish_unmatched(unmatched, aliases):
    if not unmatched:
        return
    installed = picture_ids()
    remaining = []
    with closing(open_manifest()) as db:
        for code in progress_iter(sorted(unmatched), "Checking alternate artwork sources"):
            card = DownloadCard(code, False)
            path = image_path(card)
            if int(path.stem) in installed or path.exists():
                continue
            parent = aliases.get(code)
            name = local_card_name(parent if parent is not None else code)
            if config.yugipedia_available() and name and name != "name unavailable":
                previous = db.execute(
                    "SELECT reason FROM unavailable_images WHERE path = ?", (path.as_posix(),)
                ).fetchone()
                retry = parent is not None and previous and previous["reason"] == "no safe artwork match for this ID"
                job = card_request(db, card, refresh=bool(retry) or code in VERIFIED_SCANS)
                if job is Outcome.RECENTLY_UNAVAILABLE or job is Outcome.RETIRED:
                    continue
                if isinstance(job, ImageRequest):
                    verified = code in VERIFIED_SCANS
                    matcher = alias_artwork_matcher(code, parent) if parent is not None and not verified else None
                    if parent is not None and matcher is None and not verified:
                        with db:
                            record_artwork_attempt(db, path, "Project Ignis", "missing or inconclusive reference artwork")
                    if verified or parent is None or matcher is not None:
                        if install_yugipedia_fallback(
                            db, card, job, name=name, scan_options={"matches_artwork": matcher}
                        ) is not None:
                            continue
            remaining.append((card, path))
        if remaining:
            print(f"{len(remaining)} missing image IDs have no safe artwork match.")
            with db:
                for card, path in remaining:
                    mark_unavailable(db, path, card.card_id,
                                     "no verified alternate artwork for this ID", image_url(card))


def install_missing_archive_aliases(requested, aliases):
    if not aliases or not config.ARTWORK_SOURCES:
        return
    installed = picture_ids()
    historical = read_errata_cards()
    saved = 0
    with closing(open_manifest()) as db:
        selected = {row["passcode"] for row in db.execute("SELECT passcode FROM overrides")}
        candidates = [
            code for code, parent in sorted(aliases.items())
            if code not in installed and code not in selected and code not in historical
            and not any(is_rush_id(value) or is_ignored_id(value) for value in (code, parent))
            and (requested is None or code in requested or parent in requested)
        ]
        for code in progress_iter(candidates, "Checking local archive alternate artwork"):
            path = Path("pics") / f"{code}.jpg"
            previous = db.execute(
                "SELECT reason FROM unavailable_images WHERE path = ?", (path.as_posix(),),
            ).fetchone()
            if previous and previous["reason"].startswith(RETIRED_REASON):
                continue
            scan = archive_scan(code)
            if scan is None:
                with db:
                    record_artwork_attempt(db, path, "Local artwork", "no usable image for this alternate ID")
                continue
            if path.exists() or path.is_symlink():
                continue
            source, data = scan
            with db:
                save_image(db, ImageRequest(path, source, None, {}), (data, None, None))
            saved += 1
            detail(f"{path.as_posix()} (ID {code}) - installed local archive artwork.")
    if saved:
        print(f"Local archive alternate artwork: {saved:,} installed.")


def upgrade_stock_aliases(requested, aliases):
    if not aliases:
        return
    pictures = picture_index(Path("pics"))
    historical = read_errata_cards()
    with closing(open_manifest()) as db:
        selected = {row["passcode"] for row in db.execute("SELECT passcode FROM overrides")}
        candidates = [
            (code, parent, path)
            for code, parent in sorted(aliases.items())
            if code not in historical and code not in selected
            and not any(is_rush_id(value) or is_ignored_id(value) for value in (code, parent))
            and (requested is None or code in requested or parent in requested)
            for path in pictures.get(code, ())
        ]
        for code, parent, path in progress_iter(candidates, "Checking existing alternate artwork"):
            stock = stock_alias_image(db, code, path)
            if stock is None:
                continue
            try:
                replacement = find_stock_upgrade(db, code, parent, path, stock)
                if replacement is None:
                    detail(f"{path.as_posix()} (ID {code}) - stock EDOPro image kept. No verified HD replacement.")
                    continue
                source, data = replacement
                if path.suffix.lower() == ".png":
                    output = BytesIO()
                    with Image.open(BytesIO(data)) as scan:
                        scan.save(output, format="PNG")
                    data = output.getvalue()
                # Preserve edits made while the replacement was downloading.
                if path.is_symlink() or path.read_bytes() != stock:
                    continue
                with db:
                    job = ImageRequest(path, source, sha256(stock).hexdigest(), {})
                    save_image(db, job, (data, None, None))
                detail(f"{path.as_posix()} (ID {code}) - replaced stock EDOPro alternate artwork. {source}")
            except (DownloadPaused, OSError, ValueError, KeyError, requests.RequestException, Image.DecompressionBombError):
                continue


def find_stock_upgrade(db, code, parent, path, stock):
    with Image.open(BytesIO(stock)) as reference:
        stock_width, stock_height = reference.size

    def larger(data):
        with Image.open(BytesIO(data)) as scan:
            return scan.width > stock_width and scan.height > stock_height

    if db.execute("""SELECT 1 FROM catalogue, json_each(catalogue.record, '$.images')
                     WHERE json_extract(value, '$.id') = ? LIMIT 1""", (code,)).fetchone():
        source = image_url(DownloadCard(code, False))
        try:
            data, _, _ = transfer_image(ImageRequest(path, source, None, {}))
            if larger(data):
                return source, data
        except (OSError, ValueError, requests.RequestException):
            pass

    archived = archive_scan(code)
    if archived is not None and larger(archived[1]):
        return archived

    if not config.yugipedia_available():
        return None
    verified = verified_card_scan(code)
    if verified is not None and larger(verified[1]):
        return verified
    matcher = alias_artwork_matcher(code, parent, stock)
    if matcher is not None:
        return find_card_scan(db, local_card_name(parent), matches_artwork=lambda data: larger(data) and matcher(data))
    return None


def run_altarts(user_input):
    args = get_args(user_input).split()
    use_yugipedia = "--yugipedia" in args
    ids = [value for value in args if value != "--yugipedia"]
    if any(not is_passcode(value) for value in ids):
        print("Use alt [--yugipedia] [ID ...].")
        return
    requested = {int(value) for value in ids} if ids else None
    with config.allow_yugipedia(use_yugipedia):
        cards, unmatched, aliases = find_alternates(requested)
        yield cards
        install_missing_archive_aliases(requested, aliases)
        upgrade_stock_aliases(requested, aliases)
        if config.yugipedia_available():
            download_extended_art(requested)
            finish_unmatched(unmatched, aliases)


COMMAND_ALTARTS = DownloaderCommand(
    "alt", "downloads alternate artwork from local sources and YGOPRODeck. Add --yugipedia to search Yugipedia",
    run_altarts, shown_name="alt [--yugipedia] [ID ...]",
)
ALTARTS_ALIASES = tuple(COMMAND_ALTARTS._replace(name=name) for name in ("altart", "altarts"))
