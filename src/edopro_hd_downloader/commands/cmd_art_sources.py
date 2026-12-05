from collections import defaultdict
import subprocess
from pathlib import PurePosixPath
from shutil import which
from zipfile import BadZipFile

from edopro_hd_downloader import config
from edopro_hd_downloader.archive_art import archive_index, archive_scan, directory_index, field_archive, field_location, source_order
from edopro_hd_downloader.console import progress_iter
from edopro_hd_downloader.commands.typing import DownloaderCommand


ARTWORK_SOURCE_HELP = (
    "Use /artsources check [ID], /artsources list, /artsources add <path>, or /artsources remove <number or path>.\n"
    "Folders are searched recursively for images and archives.\n"
    "One possible source for Japanese artwork is Duelists Unite's Japanese Card Pics thread.\n"
    "Download the archive separately, then add its local path.\n"
    "https://duelistsunite.org/t/japanese-card-pics/115"
)


def check_sources(sources, value):
    if value and (not value.isascii() or not value.isdecimal() or len(value) > 9):
        print("Use /artsources check [ID].")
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
        for field in (False, True):
            code = int(value)
            kind = "Field Spell crop" if field else "full card"
            found = archive_scan(code, field=field)
            print(f"{code} {kind}: {len(indexed[code, field])} candidates. "
                  f"{'Selected ' + found[0] if found else 'No usable local image.'}")
    else:
        duplicates = [(key, paths) for key, paths in sorted(indexed.items()) if len(paths) > 1]
        print(f"{len(duplicates):,} IDs and image types have multiple candidates.")
        for (code, field), paths in duplicates[:10]:
            print(f"  {code}{' crop' if field else ''}: {len(paths)} candidates; first indexed: {paths[0]}")
        if duplicates:
            print("Use /artsources check <ID> to validate the winning image for a specific ID.")
    return []


def artwork_sources(user_input):
    _, _, args = user_input.partition(" ")
    args = args.lstrip()
    action, _, value = args.partition(" ")
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        value = value[1:-1]
    sources = list(config.ARTWORK_SOURCES)
    if action in ("", "list") and not value:
        if not sources:
            print("No local artwork sources configured.")
        for index, source in enumerate(sources, 1):
            print(f"{index}. {source}")
        return []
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
                raise ValueError("Choose a source number from /artsources list.")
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
        config.write_setting("artwork_sources", [str(path) for path in sources])
        config.ARTWORK_SOURCES = tuple(sources)
        print(f"{'Added' if action == 'add' else 'Removed'} artwork source {source}")
    except (OSError, ValueError) as error:
        print(error)
    return []


COMMAND_ART_SOURCES = DownloaderCommand(
    "artsources", "checks, lists, adds, or removes local artwork folders and archives", artwork_sources,
    "artsources [list|add|remove|check]",
)
