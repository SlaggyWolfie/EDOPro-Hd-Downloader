from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from pathlib import Path, PurePosixPath
from functools import lru_cache
import re
import subprocess
from zipfile import BadZipFile, ZipFile

from PIL import Image

from edopro_hd_downloader import config
from edopro_hd_downloader.console import measure_step, work_step
from edopro_hd_downloader.web_access.yugipedia import card_scan


IMAGE_NAME = re.compile(r"[0-9]{1,9}\.(?:jpe?g|png|webp)", re.IGNORECASE)
ARCHIVE_SUFFIXES = (".zip", ".rar", ".7z", ".tar", ".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".txz")


def member_code(member):
    path = PurePosixPath(member)
    if (path.is_absolute() or ".." in path.parts or not IMAGE_NAME.fullmatch(path.name)
            or any(char in member for char in "\\:\r\n\0")):
        return None
    if any(part.casefold() in {"177x254", "322x470"} for part in path.parts[:-1]):
        return None
    return int(path.stem)


def field_location(parts):
    return any(part.casefold() == "field" for part in parts)


def field_archive(path):
    return path.name.split(".", 1)[0].casefold() == "field"


def source_order(path):
    return len(path.parts), str(path).casefold(), str(path)


@lru_cache(maxsize=None)
def directory_index(root):
    images = {}
    archives = []
    for directory, subdirectories, files in root.walk():
        subdirectories[:] = [
            name for name in subdirectories
            if name.casefold() not in {"177x254", "322x470"}
            and not (directory / name).is_symlink() and not (directory / name).is_junction()
        ]
        for name in files:
            path = directory / name
            if IMAGE_NAME.fullmatch(name) and not path.is_symlink() and path.is_file():
                images.setdefault(int(path.stem), []).append(path)
            elif name.casefold().endswith(ARCHIVE_SUFFIXES) and not path.is_symlink() and path.is_file():
                archives.append(path)
    return images, sorted(archives, key=source_order)



def tar_output(*args, timeout=60):
    return subprocess.run(
        ("tar", *args), check=True, capture_output=True, timeout=timeout,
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


_bulk_archives = ContextVar("bulk_artwork_archives", default=None)


@contextmanager
def archive_session(*, bulk):
    with ExitStack() as cleanup:
        token = _bulk_archives.set((cleanup, {}) if bulk else None)
        try:
            yield
        finally:
            _bulk_archives.reset(token)


def unpack_archive(source, entries, cleanup):
    root = Path(cleanup.enter_context(TemporaryDirectory(prefix="edopro-artwork-")))
    unpacked = root / "images"
    unpacked.mkdir()
    with work_step(f"Local artwork: unpacking {source.name}"), measure_step("archive unpacking"):
        if source.suffix.casefold() == ".zip":
            with ZipFile(source) as archive:
                for member in entries:
                    target = unpacked / member
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member) as original, target.open("wb") as output:
                        copyfileobj(original, output)
        else:
            listing = root / "members"
            listing.write_bytes(b"".join(member.encode("utf-8") + b"\0" for member in entries))
            tar_output("-xf", str(source), "-C", str(unpacked), "--null", "-T", str(listing), timeout=300)
    return unpacked


def read_archive_scan(source, code, *, field=False):
    stat = source.stat()
    index = archive_index(source, stat.st_mtime_ns, stat.st_size)
    members = [member for member in index.get(code, ())
               if field == (field_archive(source) or field_location(PurePosixPath(member).parts[:-1]))]
    if not members:
        return None
    unpacked = None
    if (session := _bulk_archives.get()) is not None:
        cleanup, archives = session
        if source not in archives:
            try:
                entries = sorted({member for files in index.values() for member in files})
                archives[source] = unpack_archive(source, entries, cleanup)
            except (OSError, ValueError, BadZipFile, subprocess.SubprocessError):
                archives[source] = None
        unpacked = archives[source]
    for member in members:
        try:
            if unpacked is not None:
                path = unpacked / member
                if path.is_symlink() or not path.resolve().is_relative_to(unpacked.resolve()):
                    continue
                data = path.read_bytes()
            elif source.suffix.casefold() == ".zip":
                with ZipFile(source) as archive:
                    data = archive.read(member)
            else:
                data = tar_output("-xOf", str(source), member)
            return f"{source}!{member}", card_scan(data, field=field)
        except (OSError, ValueError, BadZipFile, subprocess.SubprocessError, Image.DecompressionBombError):
            continue
    return None


def archive_scan(code, *, field=False):
    for source in config.LOCAL_ARTWORK_SOURCES:
        archives = (source,)
        if source.is_dir():
            images, archives = directory_index(source)
            for path in sorted(images.get(code, ()), key=source_order):
                if field != field_location((source.name, *path.relative_to(source).parts[:-1])):
                    continue
                try:
                    return str(path), card_scan(path.read_bytes(), field=field)
                except (OSError, ValueError, Image.DecompressionBombError):
                    continue
        for archive in archives:
            try:
                result = read_archive_scan(archive, code, field=field)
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
    return any(path == root or (root.is_dir() and path.is_relative_to(root)) for root in config.LOCAL_ARTWORK_SOURCES)


def archive_revision(source):
    location, separator, _ = source.rpartition("!")
    path = Path(location if separator else source)
    try:
        stat = path.stat()
        return f"{stat.st_size}:{stat.st_mtime_ns}"
    except OSError:
        return None
