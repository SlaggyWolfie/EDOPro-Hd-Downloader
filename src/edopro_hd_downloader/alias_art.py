from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageChops, ImageStat
import requests

from edopro_hd_downloader.web_access.image_colors import to_rgb
from edopro_hd_downloader.constants import EDOPRO_PICS
from edopro_hd_downloader.tracker import image_record
from edopro_hd_downloader.web_access.placeholders import is_card_back
from edopro_hd_downloader.web_access.request_helper import DownloadPaused, make_request
from edopro_hd_downloader.web_access.scan_cache import scan_bytes


def artwork_sample(data):
    with Image.open(BytesIO(data)) as image:
        width, height = image.size
        # Sample the illustration, away from printing text, frame and foil borders.
        return to_rgb(image).crop((
            round(width * 0.19), round(height * 0.24),
            round(width * 0.81), round(height * 0.59),
        )).resize((32, 32), Image.Resampling.LANCZOS)


def artwork_distance(first, second):
    return sum(ImageStat.Stat(ImageChops.difference(first, second)).mean) / 3


def stock_alias_image(db, code, path):
    try:
        local = path.read_bytes()
        record = image_record(db, path)
        if record and record["digest"] == sha256(local).hexdigest():
            return None
        if is_card_back(local):
            return None
        stock = scan_bytes(EDOPRO_PICS.format(code), make_request)
        return local if local == stock else None
    except (DownloadPaused, OSError, requests.RequestException):
        return None


def alias_artwork_matcher(code, parent, reference=None):
    try:
        if reference is None:
            reference = scan_bytes(EDOPRO_PICS.format(code), make_request)
        base = scan_bytes(EDOPRO_PICS.format(parent), make_request)
        if is_card_back(reference) or is_card_back(base):
            return None
        reference, base = artwork_sample(reference), artwork_sample(base)
    except (DownloadPaused, OSError, ValueError, requests.RequestException, Image.DecompressionBombError):
        return None
    if artwork_distance(reference, base) < 18:
        return None

    def matches(data):
        candidate = artwork_sample(data)
        distance = artwork_distance(reference, candidate)
        return distance <= 10 and artwork_distance(base, candidate) >= distance + 12

    return matches
