from contextlib import closing
from datetime import date
import json
from time import time
from urllib.parse import urlsplit

import requests

from edopro_hd_downloader.card_identity import card_label
from edopro_hd_downloader.session_log import file_link
from edopro_hd_downloader.card_identity import is_rush_id, is_rush_record, is_ignored_id
from edopro_hd_downloader.commands.typing import DownloadCard, DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.constants import YGOPRODECK_CARDS_URL
from edopro_hd_downloader.console import detail
from edopro_hd_downloader.download_progress import report_downloads
from edopro_hd_downloader.tracker import image_path, open_manifest
from edopro_hd_downloader.web_access.downloader import Outcome, download_batch
from edopro_hd_downloader.web_access.request_helper import make_request

VERSION_URL = "https://db.ygoprodeck.com/api/v7/checkDBVer.php"
DAY = 86400
FOLLOWUP_DELAY = 7 * DAY


def normalize(card):
    misc = next(iter(card.get("misc_info", [])), {})
    return {
        "id": card["id"],
        "konami_id": misc.get("konami_id"),
        "name": card["name"],
        "beta_name": misc.get("beta_name"),
        "beta_id": misc.get("beta_id"),
        "text": card.get("desc"),
        "tcg_date": misc.get("tcg_date"),
        "ocg_date": misc.get("ocg_date"),
        "formats": sorted(misc.get("formats", [])),
        "field": card.get("type") == "Spell Card" and card.get("race") == "Field",
        "sets": [list(pair) for pair in sorted({(entry["set_code"], entry["set_name"]) for entry in card.get("card_sets", [])})],
        "images": sorted(card["card_images"], key=lambda item: item["id"]),
    }


def read_catalogue(db):
    return [
        record for row in db.execute("SELECT record FROM catalogue")
        if not is_rush_record(record := json.loads(row["record"]))
    ]


def cards_for(record):
    for image in record["images"]:
        if is_rush_id(image["id"]) or is_ignored_id(image["id"]):
            continue
        yield DownloadCard(image["id"], False)
        if record["field"]:
            yield DownloadCard(image["id"], True)


def enqueue(db, cards, now):
    db.executemany(
        """INSERT INTO pending VALUES (?, ?, 0, ?)
           ON CONFLICT (id, artwork) DO UPDATE SET followup = 0, due = excluded.due""",
        ((card.card_id, card.artwork, now) for card in set(cards)),
    )


def appearance_changed(old, new, previous_check, today):
    fields = ("name", "beta_name", "text", "tcg_date", "formats", "field", "sets", "images")
    crossed_release = previous_check < (new["tcg_date"] or "") <= today
    return crossed_release or any(old[key] != new[key] for key in fields)


def update_catalogue(db, now, *, check_now=False):
    settings = dict(db.execute("SELECT key, value FROM settings").fetchall())
    if not check_now and now - int(settings.get("checked_at", 0)) < DAY:
        return

    version = str(make_request(VERSION_URL).json()[0]["database_version"])
    previous_version = settings.get("catalogue_version")
    old = read_catalogue(db)
    current = old
    if version != previous_version or not old or not {"beta_id", "ocg_date"}.issubset(old[0]):
        payload = make_request(YGOPRODECK_CARDS_URL, {"misc": "yes"}).json()
        current = [normalize(card) for card in payload["data"] if not is_rush_record(card)]
        if not current:
            raise ValueError("YGOPRODeck returned an empty card catalogue")

    today = date.today().isoformat()
    previous_day = settings.get("checked_day", today)
    by_id = {card["id"]: card for card in old}
    by_konami = {}
    for card in old:
        konami_id = card["konami_id"]
        if konami_id:
            by_konami[konami_id] = card if konami_id not in by_konami else None

    queued = []
    if old:
        for card in current:
            previous = by_id.get(card["id"]) or by_konami.get(card["konami_id"])
            if not previous or appearance_changed(previous, card, previous_day, today):
                if previous:
                    old_images = set(cards_for(previous))
                    queued.extend(c for c in cards_for(card) if c not in old_images or image_path(c).is_file())
                else:
                    queued.extend(cards_for(card))

    with db:
        if current is not old:
            db.execute("DELETE FROM catalogue")
            db.executemany(
                "INSERT INTO catalogue VALUES (?, ?)",
                ((card["id"], json.dumps(card, ensure_ascii=False)) for card in current),
            )
        enqueue(db, queued, now)
        db.executemany(
            "INSERT OR REPLACE INTO settings VALUES (?, ?)",
            (("catalogue_version", version), ("checked_at", str(now)), ("checked_day", today)),
        )
    if not previous_version:
        print(f"Saved baseline for {len(current)} cards.")


def process_pending(db, now):
    rows = [
        row for row in db.execute("SELECT * FROM pending WHERE due <= ? ORDER BY due, id, artwork", (now,))
        if not is_ignored_id(row["id"])
    ]
    sources = {}
    if rows:
        for record in read_catalogue(db):
            for image in record["images"]:
                for artwork, field in ((False, "image_url"), (True, "image_url_cropped")):
                    url = image.get(field) or ""
                    parsed = urlsplit(url)
                    if parsed.scheme == "https" and parsed.netloc == "images.ygoprodeck.com":
                        sources[image["id"], artwork] = url

    cards = {
        DownloadCard(row["id"], bool(row["artwork"])): row["followup"]
        for row in rows
    }
    if not cards:
        print("No queued image checks due.")
        return True
    results = download_batch(db, cards, sources=sources, refresh=True)
    failed = False
    for card, outcome, error in report_downloads(results, len(cards), "Sync image checks", db=db):
        key = (card.card_id, card.artwork)
        with db:
            if error:
                if outcome is Outcome.FAILED:
                    failed = True
                    detail(f"{file_link(image_path(card))} - {card_label(db, card.card_id)} (ID {card.card_id}) - {error}.")
                detail(f"Card {card.card_id} queued for retry.")
                db.execute("UPDATE pending SET due = ? WHERE id = ? AND artwork = ?", (now + DAY, *key))
            elif cards[card]:
                db.execute("DELETE FROM pending WHERE id = ? AND artwork = ?", key)
            else:
                db.execute(
                    "UPDATE pending SET followup = 1, due = ? WHERE id = ? AND artwork = ?",
                    (now + FOLLOWUP_DELAY, *key),
                )

    return not failed


def run_sync(user_input):
    args = get_args(user_input).strip()
    mode, _, value = args.partition(" ")
    value = value.strip()
    if args and args != "now" and (mode not in ("card", "set") or not value):
        print("Use sync, sync now, sync card <ID>, or sync set <name or code>.")
        return []

    try:
        with closing(open_manifest()) as db:
            now = int(time())
            update_catalogue(db, now, check_now=bool(args))
            if mode in ("card", "set"):
                records = read_catalogue(db)
                if mode == "card":
                    if not value.isascii() or not value.isdecimal():
                        print("Enter a numeric card or image ID.")
                        return []
                    card_id = int(value)
                    records = [
                        card for card in records
                        if card["id"] == card_id or any(img["id"] == card_id for img in card["images"])
                    ]
                else:
                    records = [
                        card for card in records
                        if any(value.casefold() in (code.casefold(), name.casefold()) for code, name in card["sets"])
                    ]
                if not records:
                    print("No matching cards found in the catalogue.")
                    return []
                with db:
                    enqueue(db, (card for record in records for card in cards_for(record)), now)
            if not process_pending(db, now):
                return None
    except (OSError, ValueError, KeyError, IndexError, requests.RequestException) as error:
        print(f"Sync failed: {error}")
        return None
    return []


COMMAND_SYNC = DownloaderCommand(
    "sync", "refreshes changed images; optionally specify now, card <ID>, or set <name or code>", run_sync
)
