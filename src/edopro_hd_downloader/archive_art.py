from functools import lru_cache
import re
import subprocess
from zipfile import BadZipFile, ZipFile

from PIL import Image

from edopro_hd_downloader import config
from edopro_hd_downloader.web_access.yugipedia import card_scan


ARCHIVE_MEMBER = re.compile(r"(?:484x700/)?[0-9]{1,9}\.jpg", re.IGNORECASE)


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
    for member in sorted(names, key=lambda name: "/" not in name):
        if ARCHIVE_MEMBER.fullmatch(member):
            members.setdefault(member.rsplit("/", 1)[-1].casefold(), member)
    return members


def archive_scan(code):
    filename = f"{code}.jpg"
    for source in config.ARTWORK_SOURCES:
        try:
            if source.is_dir():
                path = source / filename
                if path.is_file() and not path.is_symlink():
                    return str(path), card_scan(path.read_bytes())
                continue
            stat = source.stat()
            member = archive_index(source, stat.st_mtime_ns, stat.st_size).get(filename)
            if member is None:
                continue
            if source.suffix.casefold() == ".zip":
                with ZipFile(source) as archive:
                    data = archive.read(member)
            else:
                data = tar_output("-xOf", str(source), member)
            return f"{source}!{member}", card_scan(data)
        except (OSError, ValueError, BadZipFile, subprocess.SubprocessError, Image.DecompressionBombError):
            continue
    return None


def is_archive_source(source, code):
    filename = f"{code}.jpg"
    return any(
        source in {str(path / filename), f"{path}!{filename}", f"{path}!484x700/{filename}"}
        for path in config.ARTWORK_SOURCES
    )
