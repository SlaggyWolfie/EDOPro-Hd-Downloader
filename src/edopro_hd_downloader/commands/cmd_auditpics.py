from contextlib import closing
from pathlib import Path

from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.tracker import mark_unavailable, open_manifest
from edopro_hd_downloader.web_access.placeholders import is_card_back


def audit_pictures(_):
    removed = 0
    with closing(open_manifest()) as db:
        for directory in (Path("pics"), Path("pics/field")):
            for path in directory.iterdir():
                if (
                    not path.is_file() or path.is_symlink()
                    or not path.stem.isascii() or not path.stem.isdecimal()
                    or path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp")
                ):
                    continue
                try:
                    if not is_card_back(path.read_bytes()):
                        continue
                    with db:
                        mark_unavailable(db, path, int(path.stem), "card-back placeholder", remove=True)
                    removed += 1
                except OSError as error:
                    print(f"Could not audit {path}: {error}")
    print(f"Removed {removed} card-back placeholder files.")
    return []


COMMAND_AUDITPICS = DownloaderCommand(
    "auditpics", "checks local pictures and removes recognized card-back placeholders", audit_pictures
)
