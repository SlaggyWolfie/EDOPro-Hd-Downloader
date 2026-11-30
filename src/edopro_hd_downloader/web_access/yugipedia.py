from io import BytesIO
from itertools import batched
import json
import re
from time import time
from urllib.parse import urlsplit

from PIL import Image
import requests

from edopro_hd_downloader.web_access.image_colors import to_rgb

from edopro_hd_downloader.console import progress_iter
from edopro_hd_downloader.constants import DOWNLOADER_VERSION
from edopro_hd_downloader.web_access.placeholders import is_card_back
from edopro_hd_downloader.web_access.request_helper import DownloadPaused, make_request


YUGIPEDIA_API = "https://yugipedia.com/api.php"
GALLERY_CACHE_SECONDS = 30 * 86400
EXTENDED_FILE = re.compile(r"-EA(?:-|[.])", re.IGNORECASE)
YUGIPEDIA_HEADERS = {
    "User-Agent": f"EDOPro-HD-Downloader-Silly/{DOWNLOADER_VERSION} "
                  "(https://github.com/SlaggyWolfie/EDOPro-Hd-Downloader/issues)",
}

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


def look_up_galleries(db, titles, *, announce=True):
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
    if pending and announce:
        print(f"Searching Yugipedia for {len(pending):,} card galleries...")
    for batch in progress_iter(list(batched(pending, 25)), "Looking up Yugipedia gallery batches"):
        try:
            found = request_galleries(batch)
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


def resolve_file_info(files):
    urls = {}
    for batch in batched(sorted(files), 25):
        response = make_request(
            YUGIPEDIA_API, headers=YUGIPEDIA_HEADERS, image=True,
            params={
                "action": "query", "format": "json", "formatversion": 2,
                "titles": "|".join(batch), "prop": "imageinfo", "iiprop": "url|size", "maxlag": 5,
            },
        ).json()
        if "error" in response:
            raise ValueError(response["error"]["info"])
        for page in response["query"]["pages"]:
            if page.get("imageinfo"):
                url = page["imageinfo"][0]["url"]
                if urlsplit(url).scheme == "https" and urlsplit(url).netloc == "img.yugipedia.com":
                    urls[page["title"]] = (url, page["imageinfo"][0].get("width", 0), page["imageinfo"][0].get("height", 0))
    return urls


def resolve_wiki_title(db, title):
    key = f"yugipedia-title:{title}"
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    now = int(time())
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


def find_card_scan(db, name, *, field=False, expected=None, allow_small=False,
                   preferred_set=None, required_file=None, excluded_file=None, extended=False, matches_artwork=None):
    if not name or name == "name unavailable" or "|" in name or not any(char.isalnum() for char in name):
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
    info = resolve_file_info(matching)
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
    for _, url, _, _, small in progress_iter(eligible, "Checking Yugipedia scans"):
        try:
            response = make_request(url, headers=YUGIPEDIA_HEADERS, image=True)
            data = card_scan(response.content, field=field, allow_small=small)
            if matches_artwork is not None and not matches_artwork(data):
                continue
            if expected is None or expected in (response.content, data):
                return url, data
        except (OSError, ValueError, requests.RequestException, Image.DecompressionBombError):
            continue
    return None
