from contextlib import closing
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image

from collections import defaultdict
import subprocess
from pathlib import PurePosixPath
from shutil import which
from zipfile import BadZipFile

from edopro_hd_downloader.card_identity import card_label
from edopro_hd_downloader.session_log import file_link, source_link
from edopro_hd_downloader import config
from edopro_hd_downloader.archive_art import archive_index, archive_revision, archive_scan, archive_session, directory_index, field_archive, field_location, is_archive_source, source_order
from edopro_hd_downloader.console import progress_iter
from edopro_hd_downloader.commands.cmd_config import BOOLEAN_ACTIONS, show_boolean_setting
from edopro_hd_downloader.commands.typing import DownloaderCommand


from edopro_hd_downloader.card_identity import is_ignored_id, is_rush_id
from edopro_hd_downloader.tracker import open_manifest
from edopro_hd_downloader.web_access.downloader import ImageRequest, save_image
from edopro_hd_downloader.web_access.jpeg_metadata import strip_exif


ARTWORK_SOURCE_HELP = (
    "Use artsources providers to list the provider order and artsources <provider> [status|enable|disable|toggle] to change a flag.\n"
    "Use artsources sync [ID ...], artsources check [ID], artsources list, artsources add <path>, or artsources remove <number or path>.\n"
    "Folders are searched recursively for images and archives.\n"
    "One possible source for Japanese artwork is Duelists Unite's Japanese Card Pics thread.\n"
    "Download the archive separately, then add its local path.\n"
    "https://duelistsunite.org/t/japanese-card-pics/115"
)


def check_sources(sources, value):
    if value and (not value.isascii() or not value.isdecimal() or len(value) > 9):
        print("Use artsources check [ID].")
        return []
    if not sources:
        print("No local artwork sources configured.")
        return []
    indexed = defaultdict(list)
    for source in progress_iter(sources, "Checking local artwork sources"):
        try:
            if source.is_dir():
                next(iter(source.iterdir()), None)
                images, archives = directory_index(source)
                print(f"{source} - {sum(map(len, images.values()))} loose images, {len(archives)} archives.")
                for code, paths in images.items():
                    for path in sorted(paths, key=source_order):
                        field = field_location((source.name, *path.relative_to(source).parts[:-1]))
                        indexed[code, field].append(str(path))
            else:
                archives = (source,)
        except OSError as error:
            print(f"{source} - unreadable: {error}")
            continue
        for archive in archives:
            try:
                status = archive.stat()
                if archive.suffix.casefold() != ".zip" and which("tar") is None:
                    print(f"{archive} - unreadable: a compatible tar command is required.")
                    continue
                entries = archive_index(archive, status.st_mtime_ns, status.st_size)
                print(f"{archive} - {sum(map(len, entries.values()))} image members.")
                for code, members in entries.items():
                    for member in members:
                        field = field_archive(archive) or field_location(PurePosixPath(member).parts[:-1])
                        indexed[code, field].append(f"{archive}!{member}")
            except (OSError, ValueError, BadZipFile, subprocess.SubprocessError) as error:
                print(f"{archive} - unreadable: {error}")
    if value:
        code = int(value)
        with closing(open_manifest()) as db:
            label = card_label(db, code)
        for field in (False, True):
            kind = "Field Spell crop" if field else "full card"
            found = archive_scan(code, field=field)
            print(f"{code} {kind} - {label}: {len(indexed[code, field])} candidates. "
                  f"{'Selected ' + source_link(found[0]) if found else 'No usable local image.'}")
    else:
        duplicates = [(key, paths) for key, paths in sorted(indexed.items()) if len(paths) > 1]
        print(f"{len(duplicates):,} IDs and image types have multiple candidates.")
        for (code, field), paths in duplicates[:10]:
            print(f"  {code}{' crop' if field else ''}: {len(paths)} candidates; first indexed: {source_link(paths[0])}")
        if duplicates:
            print("Use artsources check <ID> to validate the winning image for a specific ID.")
    return []


def sync_sources(value):
    args = value.split()
    if any(not arg.isascii() or not arg.isdecimal() or len(arg) > 9 for arg in args):
        print("Use artsources sync [ID ...].")
        return None
    ids = set(map(int, args))
    updated = current = kept = failed = 0
    with closing(open_manifest()) as db, archive_session(bulk=not ids):
        rows = db.execute("""
            SELECT i.path, i.url, i.digest, r.revision
            FROM images i LEFT JOIN artwork_revisions r ON r.path = i.path AND r.source = i.url
        """).fetchall()
        pending = []
        revisions = {}
        for row in rows:
            path = Path(row["path"])
            if path.parent not in (Path("pics"), Path("pics/field")) or not path.stem.isdecimal():
                continue
            code = int(path.stem)
            if (ids and code not in ids) or is_ignored_id(code) or is_rush_id(code) or not is_archive_source(row["url"], code):
                continue
            container = row["url"].rsplit("!", 1)[0]
            if container not in revisions:
                revisions[container] = archive_revision(row["url"])
            revision = revisions[container]
            if revision != row["revision"] or revision is None:
                pending.append((path, code, row))
            else:
                current += 1
        for path, code, row in progress_iter(pending, "Rechecking changed local artwork"):
            try:
                if not path.is_file() or path.is_symlink() or sha256(path.read_bytes()).hexdigest() != row["digest"]:
                    kept += 1
                    continue
                field = path.parent == Path("pics/field")
                scan = archive_scan(code, field=field)
                if scan is None:
                    kept += 1
                    continue
                source, data = scan
                if field:
                    data = strip_exif(data)
                if path.suffix.casefold() == ".png":
                    output = BytesIO()
                    with Image.open(BytesIO(data)) as image:
                        image.save(output, format="PNG")
                    data = output.getvalue()
                if not path.is_file() or sha256(path.read_bytes()).hexdigest() != row["digest"]:
                    kept += 1
                    continue
                with db:
                    changed = save_image(db, ImageRequest(path, source, row["digest"], {}), (data, None, None))
                if changed:
                    print(f"{file_link(path)} - {card_label(db, code)} (ID {code}) - updated local artwork. {source_link(source)}")
                updated += changed
                current += not changed
            except (OSError, ValueError) as error:
                failed += 1
                print(f"{file_link(path)} - {card_label(db, code)} (ID {code}) - {error}")
    print(f"Local artwork sync: {updated} updated, {current} unchanged, {kept} kept without replacement, {failed} failed.")
    return None if failed else []


def artwork_sources(user_input):
    _, _, args = user_input.partition(" ")
    args = args.lstrip()
    action, _, value = args.partition(" ")
    action = action.casefold()
    value = value.strip()
    if action == "providers" and not value:
        for provider, enabled in config.ARTWORK_PRIORITY.items():
            print(f"{provider} = {str(enabled).lower()}")
        return []
    if action in config.ARTWORK_PRIORITY:
        operation = value.casefold() or "status"
        if operation in BOOLEAN_ACTIONS:
            return show_boolean_setting(config.ARTWORK_SETTING_PREFIX + action, operation)
        print("Use artsources <provider> [status|enable|disable|toggle].")
        return None
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        value = value[1:-1]
    sources = list(config.LOCAL_ARTWORK_SOURCES)
    if action in ("", "list") and not value:
        if not sources:
            print("No local artwork sources configured.")
        for index, source in enumerate(sources, 1):
            print(f"{index}. {source}")
        return []
    if action == "sync":
        return sync_sources(value)
    if action == "check":
        return check_sources(sources, value)
    if action not in ("add", "remove") or not value:
        print(ARTWORK_SOURCE_HELP)
        return []
    try:
        if config.CONFIG_PATH is None:
            raise ValueError("No downloader config file is loaded.")
        if action == "remove" and value.isascii() and value.isdecimal():
            index = int(value) - 1
            if not 0 <= index < len(sources):
                raise ValueError("Choose a source number from artsources list.")
            source = sources[index]
        else:
            source = config.configured_path({"source": value}, config.CONFIG_PATH, "source")
        if action == "add":
            if source in sources:
                raise ValueError("That source is already configured.")
            if not source.exists():
                raise ValueError(f"Source does not exist: {source}")
            sources.append(source)
        else:
            if source not in sources:
                raise ValueError("That source is not configured.")
            sources.remove(source)
        config.write_setting("local_artwork_source_paths", [str(path) for path in sources])
        config.LOCAL_ARTWORK_SOURCES = tuple(sources)
        print(f"{'Added' if action == 'add' else 'Removed'} artwork source {source}")
    except (OSError, ValueError) as error:
        print(error)
    return []


COMMAND_ART_SOURCES = DownloaderCommand(
    "artsources", "manages artwork providers, folders, and archives", artwork_sources,
    "artsources [providers|provider|list|add|remove|check|sync]",
)
