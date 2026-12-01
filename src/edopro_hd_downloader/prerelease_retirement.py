from collections import Counter
from contextlib import closing
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sqlite3

from PIL import Image

from edopro_hd_downloader.web_access.image_colors import to_rgb
from edopro_hd_downloader.card_identity import install_databases, is_ignored_id
from edopro_hd_downloader.commands.typing import DownloadCard
from edopro_hd_downloader.tracker import image_path
from edopro_hd_downloader.web_access.downloader import ImageRequest, save_image
from edopro_hd_downloader.web_access.jpeg_metadata import strip_exif
from edopro_hd_downloader.web_access.placeholders import is_card_back

# The Project Ignis prerelease namespace for regular TCG/OCG cards starts with 10.
PRERELEASE_MIN = 100_000_000
PRERELEASE_MAX = 109_999_999
PRERELEASE_FORMATS = {256, 257, 258, 259}  # Prerelease, optionally with TCG/OCG flags.
IMAGE_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}


def protected_local_ids(candidates):
    protected = set()
    for path in Path("deck").rglob("*.ydk"):
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        for line in lines:
            value = line.strip()
            if value.isascii() and value.isdecimal() and len(value) <= 9:
                card_id = int(value)
                if card_id in candidates:
                    protected.add(card_id)

    for path in install_databases():
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as cards:
            rows = cards.execute(
                "SELECT id, alias, ot FROM datas WHERE id BETWEEN ? AND ? OR alias BETWEEN ? AND ?",
                (PRERELEASE_MIN, PRERELEASE_MAX, PRERELEASE_MIN, PRERELEASE_MAX),
            )
            for card_id, alias, flags in rows:
                if card_id in candidates and (flags not in PRERELEASE_FORMATS or alias):
                    protected.add(card_id)
                if alias in candidates:
                    protected.add(alias)
    return protected


def released_replacements(catalogue, today):
    active_ids = {card["id"] for card in catalogue}
    active_ids.update(image["id"] for card in catalogue for image in card["images"])
    beta_counts = Counter(card.get("beta_id") for card in catalogue)

    for card in catalogue:
        beta_id = card.get("beta_id")
        if not isinstance(beta_id, int) or not PRERELEASE_MIN <= beta_id <= PRERELEASE_MAX:
            continue
        if beta_counts[beta_id] != 1 or beta_id in active_ids or not 0 < card["id"] < PRERELEASE_MIN:
            continue
        formats = {value.casefold() for value in card["formats"]}
        if "speed duel" in formats:
            continue
        dates = (card.get("tcg_date"), card.get("ocg_date"))
        if formats & {"tcg", "ocg"} and any(released and released <= today for released in dates):
            yield beta_id, card


def usable_replacement(paths):
    for path in paths:
        try:
            data = path.read_bytes()
            with Image.open(BytesIO(data)) as image:
                if image.format not in {"JPEG", "PNG", "WEBP"}:
                    continue
                image.load()
            if not is_card_back(data):
                return path
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
    return None


def retirement_mappings(catalogue, today, *, requested=None, selected=()):
    candidates = {
        beta_id: record for beta_id, record in released_replacements(catalogue, today)
        if not (is_ignored_id(beta_id) or is_ignored_id(record['id']))
        and beta_id not in selected and (requested is None or beta_id in requested)
    }
    if not candidates:
        return candidates
    protected = protected_local_ids(candidates.keys())
    return {beta_id: record for beta_id, record in candidates.items() if beta_id not in protected}


def picture_index(directory):
    root = Path("pics")
    if root.is_symlink() or root.is_junction() or directory.is_symlink() or directory.is_junction():
        return {}
    pictures = {}
    if directory.is_dir():
        for path in directory.iterdir():
            if (
                path.suffix.lower() in IMAGE_FORMATS and path.stem.isascii() and path.stem.isdecimal()
                and len(path.stem) <= 9 and path.is_file() and not path.is_symlink()
            ):
                pictures.setdefault(int(path.stem), []).append(path)
    return pictures


def released_image(record, artwork, pictures):
    if artwork and not record["field"]:
        return None
    current = image_path(DownloadCard(record["id"], artwork))
    paths = pictures.get(int(current.stem), ())
    return usable_replacement(sorted(paths, key=lambda path: (path != current, path.name)))


def refresh_prerelease_image(db, old, released):
    original = old.read_bytes()
    data = released.read_bytes()
    if is_card_back(data):
        raise ValueError("Released artwork is a card-back placeholder.")
    output_format = IMAGE_FORMATS[old.suffix.lower()]
    with Image.open(BytesIO(data)) as image:
        image.load()
        if image.format not in IMAGE_FORMATS.values():
            raise ValueError("Released artwork is not a supported image.")
        if image.format != output_format:
            encoded = BytesIO()
            options = {}
            if output_format == "JPEG":
                image = to_rgb(image)
                options = {"quality": 95, "subsampling": 0}
            elif output_format == "WEBP":
                options = {"lossless": True}
            image.save(encoded, format=output_format, **options)
            data = encoded.getvalue()
    if old.parent == Path("pics/field") and output_format == "JPEG":
        data = strip_exif(data)
    local_source = released.as_posix()
    job = ImageRequest(old, local_source, sha256(original).hexdigest(), {})
    return save_image(db, job, (data, None, None))
