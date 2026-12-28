from datetime import datetime, timezone
from importlib.resources import files
from io import BytesIO
from itertools import batched
import json
import re
from time import time
import tomllib
from urllib.parse import urlsplit

from PIL import Image
import requests

from edopro_hd_downloader import config
from edopro_hd_downloader.web_access.image_colors import to_rgb

from edopro_hd_downloader.console import progress_iter
from edopro_hd_downloader.constants import DOWNLOADER_VERSION
from edopro_hd_downloader.web_access.placeholders import is_card_back
from edopro_hd_downloader.web_access.request_helper import DownloadPaused, make_request
from edopro_hd_downloader.web_access.scan_cache import scan_bytes


YUGIPEDIA_API = "https://yugipedia.com/api.php"
GALLERY_CACHE_SECONDS = 30 * 86400
EXTENDED_FILE = re.compile(r"-EA(?:-|[.])", re.IGNORECASE)
YUGIPEDIA_HEADERS = {
    "User-Agent": f"EDOPro-HD-Downloader-Silly/{DOWNLOADER_VERSION} "
                  "(https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/issues)",
}

def request_galleries(titles, *, revisions=False):
    by_title = {}
    redirects = {}
    params = {
        "action": "query", "format": "json", "formatversion": 2,
        "prop": "images", "imlimit": "max", "redirects": 1, "titles": "|".join(titles),
        "maxlag": 5,
    }
    if revisions:
        params.pop("imlimit")
        params.update(prop="revisions", rvprop="content", rvslots="main")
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
                if revisions:
                    current = next(iter(page.get("revisions", ())), {})
                    by_title[page["title"]] = current.get("slots", {}).get("main", {}).get("content", "")
                    continue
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
        result[title] = None
        if canonical in by_title:
            content = by_title[canonical]
            result[title] = (canonical, content if revisions else sorted(content))
    return result


def prepare_wiki_cache(db):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS errata_galleries (
            title TEXT PRIMARY KEY, checked_at INTEGER NOT NULL, result TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS yugipedia_files (
            title TEXT PRIMARY KEY, checked_at INTEGER NOT NULL, result TEXT NOT NULL
        )""")


def refresh_wiki_cache(db, now):
    key = "yugipedia:recentchanges"
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    since, until, continuation, last_attempt = json.loads(row[0]) if row else (now, now, {}, 0)
    if now - last_attempt < 86400:
        return
    prepare_wiki_cache(db)
    if not row or now - since >= GALLERY_CACHE_SECONDS:
        since, until, continuation = now, now, {}
    elif not continuation:
        until = now

    def timestamp(value):
        return datetime.fromtimestamp(value, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Commit the attempt first so an outage does not trigger a retry for every card.
    with db:
        db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                   (key, json.dumps((since, until, continuation, now))))
    if since >= until:
        return

    params = {
        "action": "query", "list": "recentchanges", "rcnamespace": "0|6|3004|3010|3024",
        "rcstart": timestamp(since), "rcend": timestamp(until), "rcdir": "newer",
        "rclimit": "max", "rcprop": "title|loginfo", "maxlag": 5,
        "format": "json", "formatversion": 2,
    }
    for _ in range(4):
        try:
            response = make_request(
                YUGIPEDIA_API, params={**params, **continuation}, headers=YUGIPEDIA_HEADERS, image=True,
            ).json()
            changes = response["query"]["recentchanges"]
        except (DownloadPaused, KeyError, ValueError, requests.RequestException):
            return
        titles = {change["title"] for change in changes}
        titles.update(
            target for change in changes
            if (target := change.get("logparams", {}).get("target_title"))
        )
        continuation = response.get("continue", {})
        if not continuation:
            since = until
        with db:
            db.executemany("DELETE FROM yugipedia_files WHERE title = ?", ((title,) for title in titles))
            changed_pages = json.dumps(sorted(title for title in titles if not title.startswith("File:")))
            db.execute(
                """WITH changed AS (SELECT value FROM json_each(?))
                   DELETE FROM errata_galleries
                   WHERE title IN changed OR json_extract(result, '$[0]') IN changed""",
                (changed_pages,),
            )
            db.executemany("DELETE FROM settings WHERE key = ?", (
                (prefix + title,) for title in titles if not title.startswith("File:")
                for prefix in ("yugipedia-title:", "overframe:text:", "overframe:wikitext:")
            ))
            db.execute("UPDATE settings SET value = ? WHERE key = ?",
                       (json.dumps((since, until, continuation, now)), key))
        if not continuation:
            break


def look_up_galleries(db, titles, *, announce=True, revisions=False):
    now = int(time())
    refresh_wiki_cache(db, now)
    cached = {
        title: json.loads(result) for title, result in db.execute(
            "SELECT title, result FROM errata_galleries WHERE checked_at > ?",
            (now - GALLERY_CACHE_SECONDS,),
        ) if title in titles
    }
    pending = sorted(titles - cached.keys())
    resource = "errata pages" if revisions else "card galleries"
    if pending and announce:
        print(f"Searching Yugipedia for {len(pending):,} {resource}...")
    for batch in progress_iter(list(batched(pending, 25)), f"Looking up Yugipedia {resource}"):
        try:
            found = request_galleries(batch, revisions=revisions)
        except (DownloadPaused, ValueError, KeyError, requests.RequestException) as error:
            if announce:
                print(f"Yugipedia gallery lookup stopped. {error}")
            break
        with db:
            db.executemany(
                "INSERT OR REPLACE INTO errata_galleries VALUES (?, ?, ?)",
                ((title, now, json.dumps(result)) for title, result in found.items()),
            )
        cached.update(found)
    return cached


def resolve_file_info(db, files):
    files = set(files)
    if not files:
        return {}
    prepare_wiki_cache(db)
    now = int(time())
    cached = {}
    for batch in batched(sorted(files), 25):
        placeholders = ",".join("?" for _ in batch)
        rows = db.execute(
            f"SELECT title, result FROM yugipedia_files WHERE checked_at > ? AND title IN ({placeholders})",
            (now - GALLERY_CACHE_SECONDS, *batch),
        )
        cached.update((title, json.loads(result)) for title, result in rows)
    urls = {title: tuple(info) for title, info in cached.items() if info is not None}
    for batch in batched(sorted(files - cached.keys()), 25):
        response = make_request(
            YUGIPEDIA_API, headers=YUGIPEDIA_HEADERS, image=True,
            params={
                "action": "query", "format": "json", "formatversion": 2,
                "titles": "|".join(batch), "prop": "imageinfo", "iiprop": "url|size", "maxlag": 5,
            },
        ).json()
        if "error" in response:
            raise ValueError(response["error"]["info"])
        found = {}
        for page in response["query"]["pages"]:
            if page.get("imageinfo"):
                url = page["imageinfo"][0]["url"]
                if urlsplit(url).scheme == "https" and urlsplit(url).netloc == "img.yugipedia.com":
                    found[page["title"]] = (url, page["imageinfo"][0].get("width", 0), page["imageinfo"][0].get("height", 0))
        with db:
            db.executemany(
                "INSERT OR REPLACE INTO yugipedia_files VALUES (?, ?, ?)",
                ((title, now, json.dumps(found.get(title))) for title in batch),
            )
        urls.update(found)
    return urls


def resolve_wiki_title(db, title):
    now = int(time())
    refresh_wiki_cache(db, now)
    key = f"yugipedia-title:{title}"
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if row:
        checked, resolved = json.loads(row["value"])
        if now - checked < GALLERY_CACHE_SECONDS:
            return resolved
    data = make_request(
        YUGIPEDIA_API, headers=YUGIPEDIA_HEADERS, image=True,
        params={"action": "query", "titles": title, "redirects": 1,
                "maxlag": 5, "format": "json", "formatversion": 2},
    ).json()
    if "error" in data:
        raise ValueError(data["error"]["info"])
    pages = data["query"]["pages"]
    resolved = next((page["title"] for page in pages if not page.get("missing") and not page.get("invalid")), None)
    with db:
        db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, json.dumps((now, resolved))))
    return resolved


def card_scan(data, *, field=False, allow_small=False):
    if is_card_back(data):
        raise ValueError("Card-back placeholder")
    with Image.open(BytesIO(data)) as image:
        if image.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("Unsupported scan format")
        width, height = image.size
        if field:
            suitable = min(width, height) >= 480 and 0.8 <= width / height <= 1.25
        else:
            minimum = 240 if allow_small else 480
            suitable = width >= minimum and height >= minimum * 17 / 12 and 0.57 <= width / height <= 0.76
        if not suitable:
            raise ValueError("Scan is too small or has the wrong proportions")
        image.load()
        if image.format == "JPEG":
            return data
        output = BytesIO()
        to_rgb(image).save(output, format="JPEG", quality=95, subsampling=0)
        return output.getvalue()


# Load the same package resource in source, wheel, and frozen builds.
with files("edopro_hd_downloader").joinpath("verified-scans.toml").open("rb") as manifest:
    _verified_manifest = tomllib.load(manifest)
VERIFIED_SCANS = {int(code): scan["path"] for code, scan in _verified_manifest["cards"].items()}
VERIFIED_STANDALONE_IDS = {
    int(code) for code, scan in _verified_manifest["cards"].items() if scan.get("standalone", False)
}
VERIFIED_ALIAS_IDS = {
    int(code) for code, scan in _verified_manifest["cards"].items() if scan.get("alternate", False)
} | VERIFIED_STANDALONE_IDS | {int(code) for code in _verified_manifest.get("official_previews", {})}
CONFIRMED_EXTENDED = {
    scan["extended_printing"]: "File:" + scan["path"].rsplit("/", 1)[-1]
    for scan in _verified_manifest["cards"].values() if "extended_printing" in scan
}
OFFICIAL_PREVIEWS = {int(code): url for code, url in _verified_manifest.get("official_previews", {}).items()}
VERIFIED_FIELD_CROPS = {int(code): crop for code, crop in _verified_manifest["field_crops"].items()}


def verified_scan_url(card_id):
    path = VERIFIED_SCANS.get(card_id)
    return "https://img.yugipedia.com/" + path if path else None


def verified_card_scan(card_id):
    if not config.artwork_provider_enabled("yugipedia_verified") or card_id not in VERIFIED_SCANS:
        return None
    url = verified_scan_url(card_id)
    return url, card_scan(scan_bytes(url, make_request, headers=YUGIPEDIA_HEADERS), allow_small=True)


def official_preview_scan(card_id):
    url = OFFICIAL_PREVIEWS.get(card_id)
    if not url or not config.artwork_provider_enabled("yugipedia_verified"):
        return None
    data = scan_bytes(url, make_request)
    return url, card_scan(data, allow_small=True)


def verified_field_crop(card_id):
    crop_spec = VERIFIED_FIELD_CROPS[card_id]
    url = "https://img.yugipedia.com/" + (crop_spec.get("path") or VERIFIED_SCANS[card_id])
    data = scan_bytes(url, make_request, headers=YUGIPEDIA_HEADERS)
    with Image.open(BytesIO(card_scan(data))) as image:
        if image.size != tuple(crop_spec["size"]):
            raise ValueError("Unexpected dimensions for the verified Field Spell scan")
        crop = image.crop(tuple(crop_spec["crop"]))
        output = BytesIO()
        crop.save(output, format="JPEG", quality=95, subsampling=0)
    return url, output.getvalue()


def find_card_scan(db, name, *, field=False, expected=None, allow_small=False,
                   preferred_set=None, required_file=None, excluded_file=None, extended=False, matches_artwork=None):
    if not config.yugipedia_available() or not name or name == "name unavailable" or "|" in name or not any(char.isalnum() for char in name):
        return None
    gallery_title = "Card Gallery:" + name
    pages = look_up_galleries(db, {gallery_title, name}, announce=False)
    gallery = pages.get(gallery_title)
    article = pages.get(name)
    if not (gallery or article):
        return None
    canonical = (gallery or article)[0].removeprefix("Card Gallery:")
    stem = "".join(char for char in canonical.casefold() if char.isalnum())
    files = set(gallery[1] if gallery else ()) | set(article[1] if article else ())
    matching = []
    for file in files:
        filename = file.removeprefix("File:").rsplit(".", 1)[0]
        normalized = "".join(char for char in filename.casefold() if char.isalnum())
        if not normalized.startswith(stem) or file == excluded_file:
            continue
        if required_file:
            if file != required_file:
                continue
        elif matches_artwork is None and bool(EXTENDED_FILE.search(file)) != extended:
            continue
        if extended and preferred_set and f"-{preferred_set}-" not in file:
            continue
        if filename.lower().endswith("-artwork") == field:
            matching.append(file)
    info = resolve_file_info(db, matching)
    eligible = []
    for file, (url, width, height) in info.items():
        small = allow_small or bool(re.search(r"-JP(?:-|[.])", file))
        minimum = 240 if small else 480
        if not height:
            continue
        if field:
            suitable = min(width, height) >= 480 and 0.8 <= width / height <= 1.25
        else:
            suitable = width >= minimum and height >= minimum * 17 / 12 and 0.57 <= width / height <= 0.76
        if suitable:
            eligible.append((file, url, width, height, small))
    eligible.sort(key=lambda scan: (
        0 if re.search(r"-(?:EN|NA|EU|AU|AE)(?:-|[.])", scan[0])
        else 1 if re.search(r"-JP(?:-|[.])", scan[0]) else 2,
        not (preferred_set and f"-{preferred_set}-" in scan[0]),
        -(scan[2] * scan[3]), scan[0],
    ))
    for _, url, _, _, small in progress_iter(eligible, "Yugipedia: checking scans"):
        try:
            original = scan_bytes(url, make_request, headers=YUGIPEDIA_HEADERS)
            data = card_scan(original, field=field, allow_small=small)
            if matches_artwork is not None and not matches_artwork(data):
                continue
            if expected is None or expected in (original, data):
                return url, data
        except (OSError, ValueError, requests.RequestException, Image.DecompressionBombError):
            continue
    return None
