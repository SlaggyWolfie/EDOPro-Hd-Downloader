from pathlib import Path, PurePosixPath
from functools import lru_cache
import re
import subprocess
from zipfile import BadZipFile, ZipFile

from PIL import Image

from edopro_hd_downloader import config
from edopro_hd_downloader.web_access.yugipedia import card_scan


IMAGE_NAME = re.compile(r"[0-9]{1,9}\.(?:jpe?g|png|webp)", re.IGNORECASE)
ARCHIVE_SUFFIXES = (".zip", ".rar", ".7z", ".tar", ".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".txz")


def member_code(member):
    path = PurePosixPath(member)
    if path.is_absolute() or ".." in path.parts or not IMAGE_NAME.fullmatch(path.name):
        return None
    if any(part.casefold() in {"field", "177x254", "322x470"} for part in path.parts[:-1]):
        return None
    return int(path.stem)


def source_order(path):
    return len(path.parts), str(path).casefold(), str(path)


@lru_cache(maxsize=None)
def directory_index(root):
    images = {}
    archives = []
    for directory, subdirectories, files in root.walk():
        subdirectories[:] = [
            name for name in subdirectories
            if name.casefold() not in {"field", "177x254", "322x470"}
            and not (directory / name).is_symlink() and not (directory / name).is_junction()
        ]
        for name in files:
            path = directory / name
            if IMAGE_NAME.fullmatch(name) and not path.is_symlink() and path.is_file():
                images.setdefault(int(path.stem), []).append(path)
            elif name.casefold().endswith(ARCHIVE_SUFFIXES) and not path.is_symlink() and path.is_file():
                archives.append(path)
    return images, sorted(archives, key=source_order)



def tar_output(*args):
    return subprocess.run(
        ("tar", *args), check=True, capture_output=True, timeout=60,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout


@lru_cache(maxsize=16)
def archive_index(path, modified, size):
    if path.suffix.casefold() == ".zip":
        with ZipFile(path) as archive:
            names = archive.namelist()
    else:
        names = tar_output("-tf", str(path)).decode("utf-8", errors="replace").splitlines()
    members = {}
    for member in sorted(names, key=lambda name: ("484x700" not in PurePosixPath(name).parts, source_order(PurePosixPath(name)))):
        code = member_code(member)
        if code is not None:
            members.setdefault(code, []).append(member)
    return members


def read_archive_scan(source, code):
    stat = source.stat()
    for member in archive_index(source, stat.st_mtime_ns, stat.st_size).get(code, ()):
        try:
            if source.suffix.casefold() == ".zip":
                with ZipFile(source) as archive:
                    data = archive.read(member)
            else:
                data = tar_output("-xOf", str(source), member)
            return f"{source}!{member}", card_scan(data)
        except (OSError, ValueError, BadZipFile, subprocess.SubprocessError, Image.DecompressionBombError):
            continue
    return None


def archive_scan(code):
    for source in config.ARTWORK_SOURCES:
        archives = (source,)
        if source.is_dir():
            images, archives = directory_index(source)
            for path in sorted(images.get(code, ()), key=source_order):
                try:
                    return str(path), card_scan(path.read_bytes())
                except (OSError, ValueError, Image.DecompressionBombError):
                    continue
        for archive in archives:
            try:
                result = read_archive_scan(archive, code)
                if result is not None:
                    return result
            except (OSError, ValueError, BadZipFile, subprocess.SubprocessError):
                continue
    return None


def is_archive_source(source, code):
    location, separator, member = source.rpartition("!")
    path = Path(location if separator else source)
    if member_code(member if separator else path.name) != code:
        return False
    return any(path == root or (root.is_dir() and path.is_relative_to(root)) for root in config.ARTWORK_SOURCES)
