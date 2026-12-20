from contextlib import closing
from pathlib import Path

from edopro_hd_downloader.session_log import file_link
from edopro_hd_downloader.card_identity import card_label, is_ignored_id
from edopro_hd_downloader.console import progress_iter
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.tracker import mark_unavailable, open_manifest
from edopro_hd_downloader.web_access.placeholders import is_card_back, is_html_response


def audit_pictures(_):
    card_backs = html_files = 0
    with closing(open_manifest()) as db:
        paths = [path for directory in (Path("pics"), Path("pics/field")) for path in directory.iterdir()]
        for path in progress_iter(paths, "Auditing local images"):
            if (
                not path.is_file() or path.is_symlink()
                or not path.stem.isascii() or not path.stem.isdecimal()
                or path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp")
                or is_ignored_id(int(path.stem))
            ):
                continue
            try:
                data = path.read_bytes()
                html = is_html_response(data)
                if not html and not is_card_back(data):
                    continue
                reason = "HTML page saved as an image" if html else "card-back placeholder"
                with db:
                    mark_unavailable(db, path, int(path.stem), reason, remove=True)
                html_files += int(html)
                card_backs += int(not html)
            except OSError as error:
                print(f"Could not audit {file_link(path)} - {card_label(db, int(path.stem))} (ID {path.stem}): {error}")
    print(f"Removed {card_backs} card-back placeholders and {html_files} HTML files saved as images.")
    return []


COMMAND_AUDITPICS = DownloaderCommand(
    "auditpics", "removes recognized card backs and HTML pages saved as images", audit_pictures
)
