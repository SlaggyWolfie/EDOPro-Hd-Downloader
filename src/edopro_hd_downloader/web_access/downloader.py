from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from enum import Enum, auto
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from stat import S_ISREG
from tempfile import NamedTemporaryFile
from time import time
from typing import NamedTuple
from urllib.parse import urlsplit

from PIL import Image, UnidentifiedImageError
import requests

from edopro_hd_downloader.session_log import file_link, source_link
from edopro_hd_downloader import config
from edopro_hd_downloader.archive_art import archive_revision, archive_scan, is_archive_source
from edopro_hd_downloader.commands.typing import DownloadCard
from edopro_hd_downloader.card_identity import card_label, api_identity, card_name, is_alternate_mode_id, is_anime_or_vg_id, is_ignored_id, is_rush_id, is_tbr_id, is_tournament_placeholder_id
from edopro_hd_downloader.console import detail, measure_step, work_step
from edopro_hd_downloader.id_conversor import convert_id
from edopro_hd_downloader.run_results import image_result
from edopro_hd_downloader.tracker import RETIRED_REASON, image_path, image_record, image_url, mark_unavailable, record_artwork_attempt
from edopro_hd_downloader.web_access.jpeg_metadata import strip_exif
from edopro_hd_downloader.web_access.placeholders import is_card_back
from edopro_hd_downloader.web_access.request_helper import DownloadPaused, make_request
from edopro_hd_downloader.web_access.yugipedia import (
    OFFICIAL_PREVIEWS, VERIFIED_ALIAS_IDS, VERIFIED_FIELD_CROPS, VERIFIED_SCANS, find_card_scan,
    official_preview_scan, verified_card_scan, verified_field_crop,
)

IMAGE_WORKERS = 32
IMAGE_ERRORS = (OSError, ValueError, requests.RequestException)


class UnavailableImage(ValueError):
    """The image URL has no usable card art."""


class Outcome(Enum):
    SAVED = auto()
    REPLACED = auto()
    CACHED = auto()
    UNCHANGED = auto()
    UNAVAILABLE = auto()
    RECENTLY_UNAVAILABLE = auto()
    RUSH = auto()
    TBR = auto()
    TOURNAMENT_PLACEHOLDER = auto()
    ANIME_OR_VG = auto()
    ALTERNATE_MODE = auto()
    RETIRED = auto()
    DUPLICATE = auto()
    FAILED = auto()


class DownloadResult(NamedTuple):
    card: DownloadCard
    outcome: Outcome
    error: Exception | None = None


class ImageRequest(NamedTuple):
    path: Path
    source: str
    digest: str | None
    headers: dict
    stamp: tuple[int, int, int] | None = None


def check_jpeg(data):
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format != "JPEG":
                raise ValueError("Expected a JPEG image")
            image.load()
    except UnidentifiedImageError as error:
        raise ValueError("not a recognizable JPEG image") from error
    except Image.DecompressionBombError as error:
        raise ValueError(str(error)) from error


def replace_image(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temp_path = Path(temporary.name)
        try:
            temporary.write(data)
            temporary.close()
            temp_path.replace(path)
        finally:
            temporary.close()
            temp_path.unlink(missing_ok=True)


def image_stamp(path):
    try:
        info = path.stat()
    except (FileNotFoundError, NotADirectoryError):
        return None
    if S_ISREG(info.st_mode):
        return info.st_size, info.st_mtime_ns, info.st_ctime_ns
    return None


def remember_image_stamp(db, path, digest, stamp):
    if stamp is not None:
        db.execute("INSERT OR REPLACE INTO image_file_metadata VALUES (?, ?, ?, ?, ?)",
                   (path.as_posix(), digest, *stamp))


def prepare_image(db, path, source, card_id, *, refresh=False, force=False, allow_cached_fallback=False):
    previous = image_record(db, path)
    stamp = image_stamp(path)
    same_source = previous is not None and previous["url"] == source
    cached_fallback = (
        allow_cached_fallback and previous is not None and not same_source and not (refresh or force)
        and urlsplit(source).hostname == "images.ygoprodeck.com"
        and (urlsplit(previous["url"]).hostname == "img.yugipedia.com"
             or previous["url"] == OFFICIAL_PREVIEWS.get(int(path.stem))
             or is_archive_source(previous["url"], int(path.stem)))
    )
    verified_stamp = (
        stamp is not None and previous is not None and previous["digest"]
        and stamp == (previous["size"], previous["mtime_ns"], previous["ctime_ns"])
    )
    local = None
    digest = None
    if verified_stamp and not force:
        digest = previous["digest"]
    elif stamp is not None:
        local = path.read_bytes()
        digest = sha256(local).hexdigest()
        if is_card_back(local):
            mark_unavailable(db, path, card_id, "card-back placeholder", source, remove=True)
            local = digest = previous = stamp = None
        elif stamp != image_stamp(path):
            stamp = None
    if cached_fallback and previous and digest and digest == previous["digest"]:
        if not verified_stamp:
            remember_image_stamp(db, path, digest, stamp)
        return Outcome.CACHED
    unavailable = db.execute(
        "SELECT url, checked_at, reason FROM unavailable_images WHERE path = ?", (path.as_posix(),)
    ).fetchone()
    if unavailable and not (refresh or force):
        if unavailable["reason"].startswith(RETIRED_REASON):
            return Outcome.RETIRED
        if unavailable["url"] == source and time() - unavailable["checked_at"] < 86400:
            return Outcome.RECENTLY_UNAVAILABLE
    same_file = bool(same_source and previous and digest and digest == previous["digest"])
    if same_source and previous and previous["digest"] is None and local is not None:
        try:
            check_jpeg(local)
            same_file = True
        except (OSError, ValueError):
            pass
    if same_file and not (refresh or force):
        if previous["digest"] is None:
            db.execute("UPDATE images SET digest = ? WHERE path = ?", (digest, path.as_posix()))
        if not verified_stamp:
            remember_image_stamp(db, path, digest, stamp)
        return Outcome.CACHED
    headers = {}
    if same_file and not force:
        if previous["etag"]:
            headers["If-None-Match"] = previous["etag"]
        elif previous["modified"]:
            headers["If-Modified-Since"] = previous["modified"]
    return ImageRequest(path, source, digest, headers, stamp)


def transfer_image(job):
    etag = modified = None
    if urlsplit(job.source).scheme == "https":
        try:
            response = make_request(job.source, headers=job.headers, image=True)
        except requests.HTTPError as error:
            if error.response is not None and error.response.status_code == 404:
                raise UnavailableImage("image URL returned HTTP 404") from error
            raise
        if response.status_code == 304:
            if not job.headers:
                raise ValueError("Received HTTP 304 without a cached validator")
            return None
        data = response.content
        etag = response.headers.get("ETag") or None
        modified = response.headers.get("Last-Modified") or None
    else:
        data = Path(job.source).read_bytes()

    try:
        check_jpeg(data)
    except (OSError, ValueError) as error:
        if urlsplit(job.source).scheme != "https":
            raise
        raise UnavailableImage("response did not contain a usable JPEG") from error
    if is_card_back(data):
        raise UnavailableImage("card-back placeholder")
    if job.path.parent == Path("pics/field"):
        data = strip_exif(data)
    return data, etag, modified


def save_image(db, job, result):
    if result is None:
        if job.digest and job.stamp and job.stamp == image_stamp(job.path):
            remember_image_stamp(db, job.path, job.digest, job.stamp)
        return False
    data, etag, modified = result
    digest = sha256(data).hexdigest()
    if digest != job.digest:
        replace_image(job.path, data)
    db.execute(
        "INSERT OR REPLACE INTO images VALUES (?, ?, ?, ?, ?)",
        (job.path.as_posix(), job.source, etag, modified, digest),
    )
    stamp = image_stamp(job.path)
    if digest != job.digest or (job.stamp is not None and stamp == job.stamp):
        remember_image_stamp(db, job.path, digest, stamp)
    db.execute("DELETE FROM unavailable_images WHERE path = ?", (job.path.as_posix(),))
    host = urlsplit(job.source).hostname
    provider = {"images.ygoprodeck.com": "YGOPRODeck", "img.yugipedia.com": "Yugipedia",
                "img.yugioh-card.com": "Konami"}.get(host)
    record_artwork_attempt(db, job.path, provider or host or "Local artwork",
                           "installed" if digest != job.digest else "already present")
    if (job.path.stem.isdecimal() and is_archive_source(job.source, int(job.path.stem))
            and (revision := archive_revision(job.source))):
        db.execute("INSERT OR REPLACE INTO artwork_revisions VALUES (?, ?, ?)",
                   (job.path.as_posix(), job.source, revision))
    else:
        db.execute("DELETE FROM artwork_revisions WHERE path = ?", (job.path.as_posix(),))
    outcome = ("replaced" if job.digest else "saved") if digest != job.digest else "unchanged"
    image_result(job.path, outcome, source=job.source)
    return digest != job.digest


def fetch_image(db, path, source, *, refresh=False, force=False):
    card_id = int(path.stem)
    if is_ignored_id(card_id):
        raise ValueError(f"Card {card_id} is excluded from artwork downloads.")
    if is_rush_id(card_id):
        raise ValueError(f"{file_link(path)} - {card_label(db, card_id)} (ID {card_id}) - Rush Duel skipped.")
    job = prepare_image(db, path, source, card_id, refresh=refresh, force=force)
    return isinstance(job, ImageRequest) and save_image(db, job, transfer_image(job))


def card_request(db, card, *, source=None, refresh=False):
    if is_tournament_placeholder_id(card.card_id):
        return Outcome.TOURNAMENT_PLACEHOLDER
    if is_tbr_id(card.card_id) or is_tbr_id(convert_id(card.card_id)):
        return Outcome.TBR
    if is_anime_or_vg_id(card.card_id) or is_anime_or_vg_id(convert_id(card.card_id)):
        return Outcome.ANIME_OR_VG
    if is_alternate_mode_id(card.card_id) or is_alternate_mode_id(convert_id(card.card_id)):
        return Outcome.ALTERNATE_MODE
    if is_rush_id(card.card_id):
        path = image_path(card)
        detail(f"{file_link(path)} - {card_label(db, card.card_id)} (ID {card.card_id}) - Rush Duel skipped.")
        return Outcome.RUSH
    source = source or image_url(card)
    if not card.artwork:
        override = db.execute(
            "SELECT source FROM overrides WHERE passcode = ?", (convert_id(card.card_id),)
        ).fetchone()
        if override:
            source = override["source"]
            refresh = False
    path = image_path(card)
    return prepare_image(db, path, source, card.card_id, refresh=refresh, force=card.force,
                         allow_cached_fallback=True)


def install_archive_fallback(db, card, job):
    if not config.LOCAL_ARTWORK_SOURCES or urlsplit(job.source).hostname != "images.ygoprodeck.com":
        return None
    local_id = convert_id(card.card_id)
    if db.execute("SELECT 1 FROM overrides WHERE passcode = ?", (local_id,)).fetchone():
        return None
    if job.digest:
        previous = image_record(db, job.path)
        if not previous or previous["digest"] != job.digest:
            return None
    label = "Field Spell crop" if card.artwork else "full card"
    with work_step(f"Local artwork sources: checking {label}"), measure_step("local artwork lookup"):
        scan = archive_scan(local_id, field=card.artwork)
    if scan is None:
        with db:
            record_artwork_attempt(db, job.path, "Local artwork", "no usable image for this ID")
        return None
    source, data = scan
    if card.artwork:
        data = strip_exif(data)
    with db:
        changed = save_image(db, job._replace(source=source), (data, None, None))
    detail(f"{file_link(job.path)} - {card_label(db, card.card_id)} (ID {local_id}) - used local artwork. {source_link(source)}")
    if not changed:
        return Outcome.UNCHANGED
    return Outcome.REPLACED if job.digest else Outcome.SAVED


def artwork_fallback(db, card, job, providers, *, gallery=None, recent=False, allow_preview=None):
    for provider in providers:
        if provider == "local_artwork_sources":
            outcome = install_archive_fallback(db, card, job)
        elif provider == "yugipedia_verified":
            if card.artwork or card.card_id not in VERIFIED_SCANS:
                if not (card.artwork and card.card_id in VERIFIED_FIELD_CROPS
                        and not config.artwork_provider_enabled("yugipedia")):
                    continue
            outcome = install_yugipedia_fallback(db, card, job, provider=provider)
        elif provider == "yugipedia":
            if recent and not (card.artwork and card.card_id in VERIFIED_FIELD_CROPS):
                continue
            lookup = gallery() if gallery else (None, None)
            if lookup is None:
                continue
            name, options = lookup
            outcome = install_yugipedia_fallback(db, card, job, name=name, scan_options=options)
        else:
            continue
        if outcome is not None:
            return outcome
    if allow_preview is None:
        allow_preview = "yugipedia_verified" in providers
    if (
        allow_preview and not card.artwork
        and card.card_id in OFFICIAL_PREVIEWS and not job.path.exists() and not job.path.is_symlink()
    ):
        try:
            scan = official_preview_scan(card.card_id)
            if scan is not None and not job.path.exists() and not job.path.is_symlink():
                source, data = scan
                with db:
                    save_image(db, job._replace(source=source), (data, None, None))
                detail(f"{file_link(job.path)} - {card_label(db, card.card_id)} (ID {card.card_id}) - used verified Konami preview. {source}")
                return Outcome.SAVED
        except (*IMAGE_ERRORS, Image.DecompressionBombError):
            pass
    return None


def download_providers(card):
    return tuple(provider for provider in config.artwork_provider_order()
                 if card.providers is None or provider in card.providers)


def prepare_download(db, card, *, source=None, refresh=False):
    with db, measure_step("local cache checks"):
        job = card_request(db, card, source=source, refresh=refresh)
    providers = download_providers(card)
    if job is Outcome.RECENTLY_UNAVAILABLE:
        if not any(provider != "ygoprodeck" for provider in providers):
            return job
        retry = card_request(db, card, source=source, refresh=True)
        if isinstance(retry, ImageRequest):
            return artwork_fallback(db, card, retry, providers, recent=True) or job
    if isinstance(job, Outcome) or urlsplit(job.source).hostname != "images.ygoprodeck.com":
        return job
    primary = providers.index("ygoprodeck") if "ygoprodeck" in providers else len(providers)
    outcome = artwork_fallback(db, card, job, providers[:primary], allow_preview=primary == len(providers) and "yugipedia_verified" in providers)
    if outcome is not None:
        return outcome
    return job if primary < len(providers) else Outcome.UNAVAILABLE


def install_yugipedia_fallback(db, card, job, *, name=None, scan_options=None, provider="yugipedia"):
    if not config.artwork_provider_enabled(provider) or urlsplit(job.source).hostname != "images.ygoprodeck.com":
        return None
    if provider == "yugipedia":
        if not card.artwork and card.card_id in VERIFIED_ALIAS_IDS and not any(
            (scan_options or {}).get(option) for option in ("required_file", "extended", "matches_artwork")
        ):
            return None
        identity = api_identity(db, card.card_id)
        # An alternate image ID must not silently get the base card's artwork.
        if name is None and identity and identity[1] != card.card_id:
            explicitly_mapped = db.execute(
                "SELECT 1 FROM catalogue WHERE id = ? AND json_extract(record, '$.beta_id') = ?",
                (identity[1], card.card_id),
            ).fetchone()
            if not explicitly_mapped:
                return None
    try:
        with work_step("Yugipedia: looking up Field Spell crop" if card.artwork else "Yugipedia: looking up card scan"):
            cropped = False
            if provider == "yugipedia_verified":
                cropped = card.artwork
                scan = verified_field_crop(card.card_id) if cropped else verified_card_scan(card.card_id)
            else:
                scan = find_card_scan(
                    db, name or (identity[0] if identity else card_name(db, card.card_id)),
                    field=card.artwork, **(scan_options or {}),
                )
                cropped = (scan is None and card.artwork and card.card_id in VERIFIED_FIELD_CROPS
                           and config.artwork_provider_enabled("yugipedia_verified"))
                if cropped:
                    scan = verified_field_crop(card.card_id)
        if scan:
            source, data = scan
            if card.artwork:
                data = strip_exif(data)
            with db:
                changed = save_image(db, job._replace(source=source), (data, None, None))
            action = "cropped Yugipedia full-card scan" if cropped else "used Yugipedia scan"
            detail(f"{file_link(job.path)} - {card_label(db, card.card_id)} (ID {card.card_id}) - {action}. {source_link(source)}")
            if not changed:
                return Outcome.UNCHANGED
            return Outcome.REPLACED if job.digest else Outcome.SAVED
    except (DownloadPaused, KeyError, *IMAGE_ERRORS) as error:
        with db:
            record_artwork_attempt(db, job.path, "Yugipedia", str(error))
        return None
    with db:
        record_artwork_attempt(db, job.path, "Yugipedia",
                               "no usable scan passed the artwork comparison" if scan_options and scan_options.get("matches_artwork")
                               else "no usable scan found")
    return None


def artwork_after_primary_miss(db, card, job):
    if urlsplit(job.source).hostname != "images.ygoprodeck.com":
        return None
    providers = download_providers(card)
    return artwork_fallback(db, card, job, providers[providers.index("ygoprodeck") + 1:],
                            allow_preview="yugipedia_verified" in providers)


def download_image(db, card, *, source=None, refresh=False):
    job = prepare_download(db, card, source=source, refresh=refresh)
    if isinstance(job, Outcome):
        return job in (Outcome.SAVED, Outcome.REPLACED)
    try:
        return save_image(db, job, transfer_image(job))
    except UnavailableImage as error:
        with db:
            record_artwork_attempt(db, job.path, "YGOPRODeck", str(error))
        outcome = artwork_after_primary_miss(db, card, job)
        if outcome is not None:
            return outcome in (Outcome.SAVED, Outcome.REPLACED)
        mark_unavailable(db, job.path, card.card_id, str(error), job.source)
        return False


def download_batch(db, cards, *, sources=None, refresh=False):
    """Yield a result for each entry, with SQLite writes on the caller's thread."""
    sources = sources or {}
    seen_paths = set()
    pending = {}
    with ThreadPoolExecutor(max_workers=IMAGE_WORKERS) as pool:
        try:
            for card in cards:
                path = image_path(card)
                if path in seen_paths:
                    yield DownloadResult(card, Outcome.DUPLICATE)
                    continue
                seen_paths.add(path)
                try:
                    source = sources.get((card.card_id, card.artwork))
                    job = prepare_download(db, card, source=source, refresh=refresh)
                    if isinstance(job, Outcome):
                        yield DownloadResult(card, job)
                        continue
                    pending[pool.submit(transfer_image, job)] = (card, job)
                except IMAGE_ERRORS as error:
                    yield DownloadResult(card, Outcome.FAILED, error)
                if len(pending) >= IMAGE_WORKERS:
                    yield from finish_transfers(db, pending)
            while pending:
                yield from finish_transfers(db, pending)
        finally:
            for future in pending:
                future.cancel()


def transfer_status(pending):
    providers = set()
    artwork_types = set()
    for card, job in pending.values():
        artwork_types.add("Field Spell crops" if card.artwork else "full cards")
        host = urlsplit(job.source).hostname
        if host == "images.ygoprodeck.com":
            providers.add("YGOPRODeck")
        elif host == "img.yugipedia.com":
            providers.add("Yugipedia")
        else:
            providers.add(host or "local files")
    source = " + ".join(sorted(providers))
    artwork = " and ".join(sorted(artwork_types, reverse=True))
    return f"{source}: {artwork}"


def finish_transfers(db, pending):
    status = transfer_status(pending)
    with work_step(status), measure_step(f"{status.split(':', 1)[0]} transfer wait"):
        done, _ = wait(pending, return_when=FIRST_COMPLETED)
    for future in done:
        card, job = pending.pop(future)
        try:
            result = future.result()
            with db:
                changed = save_image(db, job, result)
        except UnavailableImage as error:
            with db:
                record_artwork_attempt(db, job.path, "YGOPRODeck" if urlsplit(job.source).hostname == "images.ygoprodeck.com"
                                       else urlsplit(job.source).hostname or "Local artwork", str(error))
            outcome = artwork_after_primary_miss(db, card, job)
            if outcome is not None:
                yield DownloadResult(card, outcome)
                continue
            with db:
                mark_unavailable(db, job.path, card.card_id, str(error), job.source)
            yield DownloadResult(card, Outcome.UNAVAILABLE, error)
        except IMAGE_ERRORS as error:
            yield DownloadResult(card, Outcome.FAILED, error)
        else:
            outcome = Outcome.UNCHANGED
            if changed:
                outcome = Outcome.SAVED if job.digest is None else Outcome.REPLACED
                action = "saved" if outcome is Outcome.SAVED else "replaced"
                detail(f"{file_link(job.path)} - {card_label(db, card.card_id)} (ID {card.card_id}) - {action}. "
                       f"{source_link(job.source)}")
            yield DownloadResult(card, outcome)
