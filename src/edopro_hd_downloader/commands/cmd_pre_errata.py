from contextlib import closing
from hashlib import sha256
from html import unescape
from io import BytesIO
import json
from pathlib import Path
from datetime import date
import re
import sqlite3
from time import time
import unicodedata
from urllib.parse import quote, unquote, urlsplit

from PIL import Image, UnidentifiedImageError
import requests

from edopro_hd_downloader.session_log import file_link
from edopro_hd_downloader import config
from edopro_hd_downloader.web_access.image_colors import to_rgb
from edopro_hd_downloader.console import progress_iter
from edopro_hd_downloader.card_identity import card_label, card_page, install_databases, is_ignored_id
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.tracker import image_record, open_manifest, record_artwork_attempt
from edopro_hd_downloader.web_access.downloader import ImageRequest, UnavailableImage, save_image
from edopro_hd_downloader.web_access.placeholders import is_card_back
from edopro_hd_downloader.web_access.request_helper import DownloadPaused, make_request
from edopro_hd_downloader.web_access.scan_cache import scan_bytes
from edopro_hd_downloader.web_access.yugipedia import YUGIPEDIA_HEADERS, look_up_galleries, resolve_file_info


RARITIES = {"C": 0, "R": 1, "SR": 2, "UR": 3}
# Sets legal at SJC Indianapolis. Mixed-era JMP and SP1 promos need individual review.
GOAT_SETS = set(
    "LOB SDY SDK MRD MRL SRL PSV SDJ SDP LON LOD PGD MFC DCR SYE SKE IOC AST "
    "SOD DB1 RDS FET DR1 TLM SD1 SD2 SD3 SD4 DB2 BPT CMC CT1 DBT DDS DMG DL1 "
    "DL2 DL3 DL4 DL5 DL6 DL7 DL8 DOD DOR EDS EP1 FMR MC1 MOV MP1 PCJ PCK "
    "PCY ROD SDD TFK TP1 TP2 TP3 TP4 TP5 TP6 TSC WC4 WC5".split()
)
PRINTING = re.compile(
    r"-(?P<set>[A-Z0-9]+)-(?P<region>EN|NA|EU|AU|AE)-(?P<rarity>C|R|SR|UR)"
    r"(?:-(?P<edition>1E|LE|UE))?(?:-Reprint)?[.](?:jpe?g|png|webp)$"
)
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


def fetch_scan(db, path, source, expected_digest=None, *, require_larger=False):
    previous = image_record(db, path)
    local_digest = sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    if previous and previous["url"] == source and local_digest and previous["digest"] == local_digest:
        return False

    # Image requests use the shared one-per-second gate and server backoff.
    data = scan_bytes(source, make_request, headers=YUGIPEDIA_HEADERS)
    if is_card_back(data):
        raise UnidentifiedImageError("Card-back placeholder. Skipped.")
    with Image.open(BytesIO(data)) as image:
        if expected_digest is not None and sha256(data).hexdigest() != expected_digest:
            raise UnavailableImage("The Yugipedia scan changed since verification. Skipped.")
        if image.format not in {"JPEG", "PNG", "WEBP"}:
            raise UnidentifiedImageError("Unsupported scan format.")
        if require_larger:
            with Image.open(path) as local:
                if image.width <= local.width or image.height <= local.height:
                    raise UnavailableImage("The scan has no resolution improvement.")
        target = "PNG" if path.suffix.lower() == ".png" else "JPEG"
        image.load()
        if image.format != target:
            output = BytesIO()
            if target == "JPEG":
                to_rgb(image).save(output, format="JPEG", quality=95, subsampling=0)
            else:
                image.save(output, format="PNG")
            data = output.getvalue()
    with db:
        save_image(db, ImageRequest(path, source, local_digest, {}), (data, None, None))
    return True


def read_errata_cards(*, include_text=False):
    cards = {}
    for path in install_databases():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as cdb:
                text_column = ", texts.desc" if include_text else ""
                for code, alias, name, *description in cdb.execute(f"""
                    SELECT datas.id, datas.alias, texts.name{text_column}
                    FROM datas JOIN texts USING (id)
                    WHERE datas.alias > 0 AND datas.alias <> datas.id
                      AND (lower(rtrim(texts.name)) LIKE '% (pre-errata)'
                           OR lower(rtrim(texts.name)) LIKE '% (goat)')
                """):
                    if not (is_ignored_id(code) or is_ignored_id(alias)):
                        cards.setdefault(code, set()).add((alias, name.strip(), *description))
        except sqlite3.Error as error:
            print(f"Could not read pre-errata cards from {path}: {error}")
    return cards


def wiki_page(title):
    return "https://yugipedia.com/wiki/" + quote(title.replace(" ", "_"), safe=":")


def printing_set(file):
    match = PRINTING.search(file)
    return match["set"] if match else "unknown"


def load_set_dates(db):
    row = db.execute("SELECT value FROM settings WHERE key = 'errata_set_dates'").fetchone()
    timestamp, dates = json.loads(row[0]) if row else (0, {})
    now = int(time())
    if now - timestamp < 30 * 86400:
        return dates
    try:
        result = make_request("https://db.ygoprodeck.com/api/v7/cardsets.php").json()
        fresh = {}
        for entry in result:
            if entry.get("set_code") and entry.get("tcg_date"):
                code = entry["set_code"].upper()
                ordinal = date.fromisoformat(entry["tcg_date"]).toordinal()
                fresh[code] = max(fresh.get(code, 0), ordinal)
        if fresh:
            with db:
                db.execute("INSERT OR REPLACE INTO settings VALUES ('errata_set_dates', ?)",
                           (json.dumps((now, fresh)),))
            return fresh
    except (DownloadPaused, ValueError, KeyError, TypeError, requests.RequestException) as error:
        print(f"Set release dates unavailable. {error}")
    return dates


def ranked_printings(files, *, goat, dates=None):
    eligible = []
    for file in files:
        match = PRINTING.search(file)
        if match is None:
            continue
        region = match["region"]
        if goat and (match["set"] not in GOAT_SETS or region not in {"NA", "EN"}):
            continue
        rarity = RARITIES[match["rarity"]]
        date_rank = -(dates or {}).get(match["set"], 0)
        priority = (rarity if goat else max(0, rarity - 1), date_rank,
                    match["edition"] == "UE", region != "NA", file)
        eligible.append((priority, file))
    return [file for _, file in sorted(eligible)]


def historical_status(db, path, description):
    row = db.execute("SELECT * FROM historical_verification WHERE path = ?", (path.as_posix(),)).fetchone()
    if (row and path.is_file() and row["digest"] == sha256(path.read_bytes()).hexdigest()
            and row["lore_digest"] == sha256(normalized_lore(description).encode()).hexdigest()):
        return row["method"]
    return None


def verify_historical(db, path, description, method):
    with db:
        db.execute("INSERT OR REPLACE INTO historical_verification VALUES (?, ?, ?, ?)", (
            path.as_posix(), sha256(path.read_bytes()).hexdigest(),
            sha256(normalized_lore(description).encode()).hexdigest(), method,
        ))


def install_printings(db, selections, descriptions):
    if not selections:
        return 0, 0, 0
    urls = {}
    for path, _, files, _ in selections:
        file = files[0]
        previous = image_record(db, path)
        if previous:
            url = urlsplit(previous["url"])
            basename = unquote(url.path.rsplit("/", 1)[-1]).replace("_", " ")
            if url.scheme == "https" and url.netloc == "img.yugipedia.com" and f"File:{basename}" == file:
                urls[file] = previous["url"]
    saved = current = failed = 0
    try:
        first_files = {files[0] for _, _, files, _ in selections} - urls.keys()
        try:
            found = resolve_file_info(db, first_files)
            urls.update({file: found.get(file, (None,))[0] for file in first_files})
        except (ValueError, KeyError, requests.RequestException):
            # Retry individual filenames when a batched lookup fails.
            pass
        for path, label, files, goat in progress_iter(selections, "Installing Yugipedia scans"):
            kind = "text-matched GOAT-era printing" if goat else "text-matched pre-errata printing"
            last_error = None
            for file in files:
                try:
                    if file not in urls:
                        urls[file] = resolve_file_info(db, {file}).get(file, (None,))[0]
                    source = urls.get(file)
                    if not source:
                        raise UnavailableImage(f"No Yugipedia image URL for {file}.")
                    set_code = printing_set(file)
                    changed = fetch_scan(db, path, source)
                    verify_historical(db, path, descriptions[path], kind)
                    if changed:
                        saved += 1
                        print(f"{label} - installed {kind} from set {set_code}. {source}")
                    else:
                        current += 1
                        print(f"{label} - {kind} from set {set_code} already present.")
                    break
                except (OSError, ValueError, KeyError, requests.RequestException, Image.DecompressionBombError) as error:
                    last_error = error
            else:
                failed += 1
                print(f"{label} - no usable ranked scan. {last_error}")
    except (DownloadPaused, ValueError, KeyError, requests.RequestException) as error:
        print(f"Yugipedia selection stopped. {error}")
    return saved, current, failed


def normalized_lore(text):
    text = unicodedata.normalize("NFKC", unescape(text or ""))
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"</?(?:del|ins|b|i)(?:\s[^>]*)?>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\[\[(?:[^|\]]+\|)?([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"'{2,5}", "", text)
    return " ".join(text.translate(str.maketrans("\u2019\u2018\u201c\u201d\u2013\u2014", "\x27\x27\x22\x22--")).casefold().split())


def matching_errata_files(wikitext, description):
    expected = normalized_lore(description)
    sections = re.split(r"(?m)^==\s*([^=\n]+?)\s*==\s*$", wikitext)
    files = set()
    for language, section in zip(sections[1::2], sections[2::2]):
        if not expected or language.casefold() != "english":
            continue
        for table in re.findall(r"(?ims)^\{\{Errata table\b(.*?)^\}\}\s*$", section):
            fields = {
                (kind.lower(), index): value.strip()
                for kind, index, value in re.findall(
                    r"(?ims)^\s*\|\s*(lore|image)(\d+)\s*=(.*?)(?=^\s*\|\s*\w+\s*=|\Z)", table
                )
            }
            for (kind, index), value in fields.items():
                filename = fields.get(("image", index), "")
                if kind == "lore" and filename and normalized_lore(value) == expected:
                    files.add("File:" + filename.removeprefix("File:").replace("_", " "))
    return files


def preview_printing(db, path, label, description, candidate, *, source_url=None):
    status = historical_status(db, path, description) or "unverified"
    previous = image_record(db, path)
    existing = path.is_file()
    if not existing:
        action = "would install"
    elif previous and (
        previous["url"] == source_url
        or candidate == "File:" + unquote(urlsplit(previous["url"]).path.rsplit("/", 1)[-1]).replace("_", " ")
    ) and previous["digest"] == sha256(path.read_bytes()).hexdigest():
        action = "would verify existing image"
    else:
        action = "would replace"
    print(f"{label} - {status}. {action.capitalize()} using {candidate}, if available.")


def match_printings(db, unmatched, rejected_files, *, preview=False):
    if not unmatched:
        return 0, 0, 0
    titles = {title for _, _, _, title, _, _ in unmatched}
    found = look_up_galleries(db, titles, revisions=True)
    selections = []
    matches = [
        (path, label, alias, title, goat, matching_errata_files(found[title][1], desc) if found.get(title) else set())
        for path, label, alias, title, goat, desc in unmatched
    ]
    dates = load_set_dates(db) if any(files and not goat for _, _, _, _, goat, files in matches) else {}
    descriptions = {path: desc for path, _, _, _, _, desc in unmatched}
    for path, label, alias, title, goat, files in matches:
        ranked = ranked_printings(files - {rejected_files.get(path)}, goat=goat, dates=dates)
        if ranked:
            selections.append((path, label, ranked, goat))
            if preview:
                preview_printing(db, path, label, descriptions[path], ranked[0])
        else:
            if not preview:
                with db:
                    record_artwork_attempt(db, path, "Yugipedia errata", "no eligible scan matches historical text")
            print(f"{label} - no eligible English scan matches the local historical text. "
                  f"Existing image kept if present. {wiki_page(title)} | {card_page(alias)}")
    if preview:
        print(f"{len(selections)} possible matches, {len(matches) - len(selections)} for manual review.")
        return 0, 0, 0
    return install_printings(db, selections, descriptions)


def run_pre_errata(user_input):
    raw = get_args(user_input)
    action, _, rest = raw.partition(" ")
    if action in {"pin", "unpin"}:
        return change_historical_pin(action, rest)
    args = raw.split()
    preview = bool(args and args[0] == "preview")
    ids = [value for value in (args[1:] if preview else args) if value != "--yugipedia"]
    if any(not code.isascii() or not code.isdecimal() or len(code) > 9 for code in ids):
        print("Use errata [--yugipedia] [ID ...] with EDOPro pre-errata or GOAT passcodes.")
        return []
    if "--yugipedia" in args:
        with config.allow_yugipedia(True):
            return download_errata(ids, preview=True) if preview else download_errata(ids)
    if not config.yugipedia_available():
        print("Yugipedia is disabled. Run errata --yugipedia to enable it for this run.")
        return []
    return download_errata(ids, preview=True) if preview else download_errata(ids)


def change_historical_pin(action, args):
    raw_id, _, filename = args.partition(" ")
    filename = filename.strip().removeprefix("File:").replace("_", " ")
    if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 9:
        print("Use errata pin <ID> <Yugipedia filename> or errata unpin <ID>.")
        return []
    code = int(raw_id)
    if code not in read_errata_cards():
        print(f"ID {code} is absent from the local historical entries.")
        return []
    if action == "pin" and not re.fullmatch(r"[^/\\|:]+\.(?:jpe?g|png|webp)", filename, re.IGNORECASE):
        print("Supply the exact Yugipedia image filename.")
        return []
    with closing(open_manifest()) as db, db:
        if action == "pin":
            db.execute("INSERT OR REPLACE INTO historical_pins VALUES (?, ?)", (code, "File:" + filename))
        else:
            db.execute("DELETE FROM historical_pins WHERE id = ?", (code,))
        db.execute("DELETE FROM historical_verification WHERE path = ?", (f"pics/{code}.jpg",))
    print(f"Historical artwork pin {'saved' if action == 'pin' else 'removed'} for {code}.")
    return []


def download_errata(args, *, preview=False):
    cards = read_errata_cards(include_text=True)
    requested = {int(code) for code in args} if args else cards.keys()
    for code in sorted(requested - cards.keys()):
        print(f"ID {code} is absent from the local pre-errata and GOAT entries.")
    if not cards:
        print("No aliased pre-errata or GOAT entries found in the local EDOPro databases.")
        return []

    saved = current = unverified = failed = 0
    groups = {False: [], True: []}
    for code in sorted(requested & cards.keys()):
        entries = cards[code]
        goat = all(name.casefold().endswith(" (goat)") for _, name, _ in entries)
        groups[goat].append((code, entries))

    with closing(open_manifest()) as db:
        for goat, group in groups.items():
            if not group:
                continue
            if goat and groups[False]:
                print()
            print("GOAT artwork" if goat else "Pre-Errata artwork")
            unmatched = []
            rejected_files = {}
            for code, entries in progress_iter(group, "Checking GOAT artwork" if goat else "Checking Pre-Errata artwork"):
                if len(entries) != 1:
                    unverified += 1
                    print(f"ID {code} has conflicting local historical entries. Image kept.")
                    continue
                alias, name, description = next(iter(entries))
                path = Path("pics") / f"{code}.jpg"
                label = f"{file_link(path)} - {card_label(db, alias or code, name)} (ID {code})"
                pinned = db.execute("SELECT file FROM historical_pins WHERE id = ?", (code,)).fetchone()
                if pinned:
                    file = pinned["file"]
                    if preview:
                        preview_printing(db, path, label, description, file)
                        continue
                    try:
                        source = resolve_file_info(db, {file}).get(file, (None,))[0]
                        if not source:
                            raise UnavailableImage(f"No Yugipedia image URL for {file}.")
                        changed = fetch_scan(db, path, source)
                        verify_historical(db, path, description, "user-pinned printing")
                        saved += changed
                        current += not changed
                        print(f"{label} - user-pinned printing {'installed' if changed else 'already present'}. {source}")
                    except (DownloadPaused, OSError, ValueError, KeyError, requests.RequestException) as error:
                        failed += 1
                        print(f"{label} - pinned scan unavailable. {error}")
                    continue
                verified = VERIFIED_IMAGES.get((code, alias))
                if verified and preview:
                    preview_printing(db, path, label, description, verified[0], source_url=verified[0])
                    continue
                if verified is None:
                    unverified += 1
                    title = "Card Errata:" + name.rsplit(" (", 1)[0]
                    unmatched.append((path, label, alias, title, goat, description))
                    continue
                try:
                    source, digest = verified
                    changed = fetch_scan(db, path, source, digest)
                    verify_historical(db, path, description, "checksum-reviewed printing")
                    if changed:
                        saved += 1
                        set_code = printing_set(urlsplit(source).path)
                        print(f"{label} - installed verified Yugipedia scan from set {set_code}. {source}")
                    else:
                        current += 1
                        print(f"{label} - verified Yugipedia scan already present.")
                except (requests.HTTPError, UnidentifiedImageError) as error:
                    if isinstance(error, requests.HTTPError) and (
                        error.response is None or error.response.status_code not in (404, 410)
                    ):
                        failed += 1
                        print(f"{label} - {error}")
                        continue
                    print(f"{label} - verified scan unavailable. Trying ranked alternatives.")
                    file = unquote(urlsplit(source).path.rsplit("/", 1)[-1]).replace("_", " ")
                    rejected_files[path] = f"File:{file}"
                    unmatched.append((path, label, alias, "Card Errata:" + name.rsplit(" (", 1)[0], goat, description))
                    unverified += 1
                except (OSError, ValueError, requests.RequestException) as error:
                    failed += 1
                    print(f"{label} - {error}")
            ranked_saved, ranked_current, ranked_failed = match_printings(db, unmatched, rejected_files, preview=preview)
            saved += ranked_saved
            current += ranked_current
            failed += ranked_failed
            unverified -= ranked_saved + ranked_current + ranked_failed
    if preview:
        return []
    print(f"Errata artwork: {saved} installed, {current} already present, "
          f"{unverified} unverified, {failed} failed.")
    return None if failed else []


COMMAND_PRE_ERRATA = DownloaderCommand(
    "errata", "finds Yugipedia scans and installs verified pre-errata and GOAT images",
    run_pre_errata, "errata [--preview] [--yugipedia] [ID ...]",
)
