from contextlib import closing
from hashlib import sha256
from pathlib import Path

from edopro_hd_downloader.card_identity import card_label
from edopro_hd_downloader.session_log import file_link
from edopro_hd_downloader.card_identity import is_ignored_id
from edopro_hd_downloader.console import progress_iter
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.tracker import image_record, open_manifest
from edopro_hd_downloader.web_access.downloader import check_jpeg, replace_image
from edopro_hd_downloader.web_access.jpeg_metadata import strip_exif
from edopro_hd_downloader.web_access.placeholders import is_html_response


def clean_crops(_):
    count = saved = skipped = html_files = 0
    with closing(open_manifest()) as db:
        for path in progress_iter(list(Path("pics/field").iterdir()), "Checking Field Spell crops"):
            if path.suffix.lower() not in (".jpg", ".jpeg") or path.is_symlink() or not path.is_file():
                continue
            if path.stem.isascii() and path.stem.isdecimal() and is_ignored_id(int(path.stem)):
                continue
            try:
                original = path.read_bytes()
                if is_html_response(original):
                    html_files += 1
                    raise ValueError("contains an HTML page saved as an image")
                check_jpeg(original)
                cleaned = strip_exif(original)
                if cleaned == original:
                    continue
                record = image_record(db, path)
                with db:
                    replace_image(path, cleaned)
                    if record and record["digest"] in (None, sha256(original).hexdigest()):
                        db.execute(
                            "UPDATE images SET digest = ? WHERE path = ?",
                            (sha256(cleaned).hexdigest(), path.as_posix()),
                        )
                count += 1
                saved += len(original) - len(cleaned)
            except (OSError, ValueError) as error:
                skipped += 1
                identity = ""
                if path.stem.isascii() and path.stem.isdecimal():
                    code = int(path.stem)
                    identity = f" - {card_label(db, code)} (ID {code})"
                print(f"{file_link(path)}{identity} - skipped: {error}.")
    print(f"Removed EXIF from {count} crops, saving {saved:,} bytes.")
    if skipped:
        print(f"Skipped {skipped} unreadable or invalid crop files.")
    if html_files:
        print("Run auditpics to remove recognized card backs and HTML files saved as images.")
    return []


COMMAND_CLEANEXIF = DownloaderCommand("cleanexif", "removes EXIF from existing Field Spell JPEGs", clean_crops)
