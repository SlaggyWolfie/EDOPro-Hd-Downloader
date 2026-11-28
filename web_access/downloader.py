from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from PIL import Image

from id_conversor import convert_id
from tracker import image_path, image_record, image_url
from web_access.request_helper import make_request


def check_jpeg(data):
    with Image.open(BytesIO(data)) as image:
        if image.format != "JPEG":
            raise ValueError("Expected a JPEG image")
        image.load()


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


def fetch_image(db, path, source, *, refresh=False, force=False):
    previous = image_record(db, path)
    local = path.read_bytes() if path.is_file() else None
    digest = sha256(local).hexdigest() if local is not None else None
    same_file = previous and previous["url"] == source and local is not None
    if same_file and previous["digest"] is None:
        try:
            check_jpeg(local)
        except (OSError, ValueError):
            same_file = False
    elif same_file:
        same_file = digest == previous["digest"]

    if same_file and not (refresh or force):
        if previous["digest"] is None:
            db.execute("UPDATE images SET digest = ? WHERE path = ?", (digest, path.as_posix()))
        return False

    etag = modified = None
    if urlsplit(source).scheme == "https":
        headers = {}
        if same_file and not force:
            if previous["etag"]:
                headers["If-None-Match"] = previous["etag"]
            elif previous["modified"]:
                headers["If-Modified-Since"] = previous["modified"]
        response = make_request(source, headers=headers, image=True)
        if response.status_code == 304:
            if not headers:
                raise ValueError("Received HTTP 304 without a cached validator")
            return False
        data = response.content
        etag = response.headers.get("ETag") or None
        modified = response.headers.get("Last-Modified") or None
    else:
        data = Path(source).read_bytes()

    check_jpeg(data)
    new_digest = sha256(data).hexdigest()
    if new_digest != digest:
        replace_image(path, data)
    db.execute(
        "INSERT OR REPLACE INTO images VALUES (?, ?, ?, ?, ?)",
        (path.as_posix(), source, etag, modified, new_digest),
    )
    return new_digest != digest


def download_image(db, card, *, source=None, refresh=False):
    source = source or image_url(card)
    if not card.artwork:
        override = db.execute(
            "SELECT source FROM overrides WHERE passcode = ?", (convert_id(card.card_id),)
        ).fetchone()
        if override:
            source = override["source"]
            refresh = False
    return fetch_image(db, image_path(card), source, refresh=refresh, force=card.force)
