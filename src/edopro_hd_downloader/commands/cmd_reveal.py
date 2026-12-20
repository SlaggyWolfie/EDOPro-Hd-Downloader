from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

from edopro_hd_downloader.card_identity import API_IDENTITIES, card_label, install_databases
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.id_conversor import convert_id
from edopro_hd_downloader.prerelease_retirement import picture_index
from edopro_hd_downloader.session_log import file_link
from edopro_hd_downloader.tracker import open_manifest


def matching_names(db, query, installed):
    names = {code: identity[0] for code, identity in API_IDENTITIES.items()}
    for record, in db.execute("SELECT record FROM catalogue"):
        entry = json.loads(record)
        for code in (entry["id"], entry.get("beta_id"), *(img["id"] for img in entry.get("images", []))):
            if code:
                names.setdefault(code, entry["name"])
    local_names = {}
    for path in install_databases():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as cards:
                for code, name in cards.execute("SELECT id, name FROM texts"):
                    local_names.setdefault(code, name)
        except sqlite3.Error:
            continue

    names.update(local_names)

    exact = {}
    partial = {}
    for code, name in names.items():
        name_key = name.casefold()
        if query in name_key:
            slot = code if code in installed else convert_id(code)
            if slot in installed:
                (exact if query == name_key else partial).setdefault(slot, name)
    return exact or partial


def reveal_file(path):
    path = path.absolute()
    if sys.platform == "win32":
        subprocess.Popen(f'explorer.exe /select,"{path}"')
        return True
    if sys.platform == "darwin":
        subprocess.run(["open", "-R", str(path)], check=True)
        return True
    try:
        subprocess.run(
            ["gdbus", "call", "--session", "--dest", "org.freedesktop.FileManager1",
             "--object-path", "/org/freedesktop/FileManager1",
             "--method", "org.freedesktop.FileManager1.ShowItems",
             json.dumps([path.as_uri()]), ""],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
        )
        return True
    except (OSError, subprocess.SubprocessError):
        subprocess.run(["xdg-open", str(path.parent)], check=True)
        return False


def reveal_artwork(user_input):
    query = get_args(user_input).strip()
    parts = query.split(maxsplit=1)
    crop_only = bool(parts and parts[0] == "--field")
    if crop_only:
        query = parts[1] if len(parts) == 2 else ""
    if len(query) >= 2 and query[0] == query[-1] and query[0] in ('"', "'"):
        query = query[1:-1].strip()
    if not query or query.startswith("--"):
        print("Use reveal [--field] <ID or card name>.")
        return None

    folders = [Path("pics/field")] if crop_only else [Path("pics"), Path("pics/field")]
    images = {}
    for folder in folders:
        for code, paths in picture_index(folder).items():
            images.setdefault(code, []).extend(sorted(paths))
    with closing(open_manifest()) as db:
        if query.isascii() and query.isdecimal() and len(query) <= 9:
            code = int(query)
        else:
            matches = matching_names(db, query.casefold(), images)
            if not matches:
                print(f"No installed artwork found for {query}.")
                return None
            if len(matches) > 1:
                print("Multiple installed artwork IDs match. Run reveal with an ID.")
                for code, name in sorted(matches.items())[:20]:
                    print(f"  {code} - {card_label(db, code, name)}")
                if len(matches) > 20:
                    print(f"  {len(matches) - 20} more matches.")
                return None
            code = next(iter(matches))

        if code not in images:
            print(f"No installed artwork found for ID {code}.")
            return None

        label = card_label(db, code)
        failed = False
        for path in images[code]:
            try:
                selected = reveal_file(path)
                action = "Revealed" if selected else "Opened containing folder for"
                print(f"{action} {file_link(path)} - {label} (ID {code}).")
            except (OSError, subprocess.SubprocessError) as error:
                failed = True
                print(f"Could not reveal {file_link(path)} - {error}")
        return None if failed else []


COMMAND_REVEAL = DownloaderCommand(
    "reveal", "selects installed card images or Field Spell crops in the file manager",
    reveal_artwork, "reveal [--field] <ID or card name>",
)
