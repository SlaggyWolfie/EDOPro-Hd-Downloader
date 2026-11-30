from contextlib import closing
from hashlib import sha256
from io import BytesIO
from itertools import batched
import json
from pathlib import Path
import sqlite3
from time import time
from urllib.parse import quote

from PIL import Image
import requests

from edopro_hd_downloader.card_identity import card_page, install_databases
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.constants import DOWNLOADER_VERSION
from edopro_hd_downloader.tracker import image_record, open_manifest
from edopro_hd_downloader.web_access.downloader import ImageRequest, UnavailableImage, check_jpeg, save_image
from edopro_hd_downloader.web_access.placeholders import is_card_back
from edopro_hd_downloader.web_access.request_helper import DownloadPaused, make_request


YUGIPEDIA_API = "https://yugipedia.com/api.php"
GALLERY_CACHE_SECONDS = 30 * 86400
YUGIPEDIA_HEADERS = {
    "User-Agent": f"EDOPro-HD-Downloader-Silly/{DOWNLOADER_VERSION} "
                  "(https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/issues)",
}

# Verified against the historical effects in EDOPro. Pin the original file
# bytes in case Yugipedia replaces a scan under the same filename.
VERIFIED_IMAGES = {
    (504700184, 14644902): (
        "https://img.yugipedia.com/2/26/SummonerofIllusions-LON-NA-C-1E.jpg",
        "a762d9f8c33d08ab3bb5c5245ab2665cb55163b2602cdd7768747eac7d400b7c",
    ),
    (17412731, 17412721): (
        "https://img.yugipedia.com/f/f1/ElderEntityNorden-CT12-EN-SR-LE.png",
        "ab5a403ca9c85f63ce13d67a7d035a84c5c0edaf6f31eb46b881b794f43e2a7f",
    ),
    (96782896, 96782886): (
        "https://img.yugipedia.com/e/ef/MindMaster-TDGS-EN-R-1E.jpg",
        "5e57ae0c125eff62643f927916ea0b16076b4e2c9848e354d27be3ff21084dec",
    ),
}


def fetch_verified_scan(db, path, source, expected_digest):
    previous = image_record(db, path)
    local_digest = sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    if previous and previous["url"] == source and local_digest and previous["digest"] == local_digest:
        return False

    # Image requests use the shared one-per-second gate and server backoff.
    response = make_request(source, headers=YUGIPEDIA_HEADERS, image=True)
    data = response.content
    if sha256(data).hexdigest() != expected_digest:
        raise UnavailableImage("The Yugipedia scan changed since verification. Skipped.")
    if is_card_back(data):
        raise UnavailableImage("Card-back placeholder. Skipped.")
    with Image.open(BytesIO(data)) as image:
        if image.format == "PNG":
            output = BytesIO()
            image.convert("RGB").save(output, format="JPEG", quality=95, subsampling=0)
            data = output.getvalue()
    check_jpeg(data)
    with db:
        save_image(db, ImageRequest(path, source, local_digest, {}), (data, None, None))
    return True


def read_errata_cards():
    cards = {}
    for path in install_databases():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as cdb:
                for code, alias, name in cdb.execute("""
                    SELECT datas.id, datas.alias, texts.name
                    FROM datas JOIN texts USING (id)
                    WHERE datas.alias > 0 AND datas.alias <> datas.id
                      AND (lower(rtrim(texts.name)) LIKE '% (pre-errata)'
                           OR lower(rtrim(texts.name)) LIKE '% (goat)')
                """):
                    cards.setdefault(code, set()).add((alias, name.strip()))
        except sqlite3.Error as error:
            print(f"Could not read pre-errata cards from {path}: {error}")
    return cards


def wiki_page(title):
    return "https://yugipedia.com/wiki/" + quote(title.replace(" ", "_"), safe=":")


def request_galleries(titles):
    by_title = {}
    redirects = {}
    params = {
        "action": "query", "format": "json", "formatversion": 2,
        "prop": "images", "imlimit": "max", "redirects": 1, "titles": "|".join(titles),
        "maxlag": 5,
    }
    continuation = {}
    while True:
        data = make_request(
            YUGIPEDIA_API, params={**params, **continuation}, headers=YUGIPEDIA_HEADERS, image=True,
        ).json()
        if "error" in data:
            raise ValueError(data["error"]["info"])
        query = data["query"]
        for change in (*query.get("normalized", ()), *query.get("redirects", ())):
            redirects[change["from"]] = change["to"]
        for page in query["pages"]:
            if not page.get("missing") and not page.get("invalid"):
                files = by_title.setdefault(page["title"], set())
                files.update(
                    entry["title"] for entry in page.get("images", ())
                    if entry["title"].lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
                )
        continuation = data.get("continue")
        if not continuation:
            break

    result = {}
    for title in titles:
        canonical = title
        visited = set()
        while canonical in redirects and canonical not in visited:
            visited.add(canonical)
            canonical = redirects[canonical]
        result[title] = (canonical, sorted(by_title[canonical])) if canonical in by_title else None
    return result


def look_up_galleries(db, titles):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS errata_galleries (
            title TEXT PRIMARY KEY, checked_at INTEGER NOT NULL, result TEXT NOT NULL
        )""")
    now = int(time())
    cached = {
        title: json.loads(result) for title, result in db.execute(
            "SELECT title, result FROM errata_galleries WHERE checked_at > ?",
            (now - GALLERY_CACHE_SECONDS,),
        ) if title in titles
    }
    pending = sorted(titles - cached.keys())
    if pending:
        print(f"Searching Yugipedia for {len(pending):,} card galleries...")
    for batch in batched(pending, 25):
        try:
            found = request_galleries(batch)
        except (DownloadPaused, ValueError, KeyError, requests.RequestException) as error:
            print(f"Yugipedia gallery lookup stopped. {error}")
            break
        with db:
            db.executemany(
                "INSERT OR REPLACE INTO errata_galleries VALUES (?, ?, ?)",
                ((title, now, json.dumps(result)) for title, result in found.items()),
            )
        cached.update(found)
    return cached


def report_galleries(db, unmatched, targeted):
    if not unmatched:
        return
    titles = {title for _, _, title in unmatched}
    found = look_up_galleries(db, titles)
    with_images = 0
    for label, alias, title in unmatched:
        result = found.get(title)
        if result and result[1]:
            canonical, files = result
            with_images += 1
            print(f"{label} - {len(files)} gallery images to review. {wiki_page(canonical)}")
            if targeted:
                for file in files:
                    print(f"  {file.removeprefix('File:')}  {wiki_page(file)}")
        else:
            reason = "no images found in the gallery" if title in found else "Yugipedia lookup incomplete"
            print(f"{label} - {reason}. YGOPRODeck base passcode: {card_page(alias)}")
    print(f"Yugipedia found gallery images for {with_images:,}/{len(unmatched):,} unverified entries.")


def run_pre_errata(user_input):
    args = get_args(user_input).split()
    if any(not code.isascii() or not code.isdecimal() or len(code) > 9 for code in args):
        print("Use /errata [ID ...] with EDOPro pre-errata or GOAT passcodes.")
        return []

    cards = read_errata_cards()
    requested = {int(code) for code in args} if args else cards.keys()
    for code in sorted(requested - cards.keys()):
        print(f"ID {code} is absent from the local pre-errata and GOAT entries.")
    if not cards:
        print("No aliased pre-errata or GOAT entries found in the local EDOPro databases.")
        return []

    saved = current = unverified = failed = 0
    unmatched = []
    with closing(open_manifest()) as db:
        for code in sorted(requested & cards.keys()):
            entries = cards[code]
            if len(entries) != 1:
                unverified += 1
                print(f"ID {code} has conflicting local historical entries. Image kept.")
                continue
            alias, name = next(iter(entries))
            path = Path("pics") / f"{code}.jpg"
            label = f"{path.as_posix()} - {name} (ID {code})"
            verified = VERIFIED_IMAGES.get((code, alias))
            if verified is None:
                unverified += 1
                title = "Card Gallery:" + name.rsplit(" (", 1)[0]
                unmatched.append((label, alias, title))
                continue
            try:
                source, digest = verified
                if fetch_verified_scan(db, path, source, digest):
                    saved += 1
                    print(f"{label} - installed verified Yugipedia scan. {source}")
                else:
                    current += 1
                    print(f"{label} - verified Yugipedia scan already present.")
            except (OSError, ValueError, requests.RequestException) as error:
                failed += 1
                print(f"{label} - {error}")
        report_galleries(db, unmatched, targeted=bool(args))
    print(f"Errata artwork: {saved} installed, {current} already present, "
          f"{unverified} unverified, {failed} failed.")
    return []


COMMAND_PRE_ERRATA = DownloaderCommand(
    "errata", "finds Yugipedia scans and installs verified pre-errata and GOAT images",
    run_pre_errata, "errata [ID ...]",
)
