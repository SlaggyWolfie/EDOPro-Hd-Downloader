from contextlib import closing
import json
from pathlib import Path
from urllib.parse import urlsplit

import requests

from edopro_hd_downloader.card_identity import card_label
from edopro_hd_downloader.session_log import file_link
from edopro_hd_downloader.card_identity import is_ignored_id
from edopro_hd_downloader.commands.typing import DownloadCard, DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.config import state_path
from edopro_hd_downloader.constants import ID_CONVERSION
from edopro_hd_downloader.tracker import image_path, image_url, open_manifest
from edopro_hd_downloader.web_access.downloader import fetch_image

VARIANTS_FILE = "art_variants.json"


def read_variants():
    path = state_path(VARIANTS_FILE)
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def select_variant(db, code, region):
    matches = [
        entry for entry in read_variants()
        if (entry["set_code"].upper(), entry["region"].upper()) == (code, region)
    ]
    if len(matches) != 1:
        print("Expected one verified entry for that set code and region in art_variants.json.")
        return
    entry = matches[0]
    passcode = entry["passcode"]
    if type(passcode) is not int or not 0 < passcode <= 999999999:
        raise ValueError("Invalid EDOPro passcode")
    source = entry["source"]
    parsed = urlsplit(source)
    if parsed.scheme == "https":
        if not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Expected an HTTPS JPEG URL without credentials")
    elif "://" in source or source.startswith(("//", "\\\\")):
        raise ValueError("Expected a local JPEG path or HTTPS URL")
    else:
        source = str((state_path(VARIANTS_FILE).parent / source).resolve())
    path = Path("pics") / f"{passcode}.jpg"
    with db:
        fetch_image(db, path, source, force=True)
        db.execute("INSERT OR REPLACE INTO overrides VALUES (?, ?, ?)", (passcode, f"{code} {region}", source))
    print(f"Selected {code} {region} for {passcode}. {file_link(path)} - {card_label(db, passcode)}")


def reset_variant(db, value):
    if not value.isascii() or not value.isdecimal() or len(value) > 9:
        raise ValueError("Expected a numeric EDOPro passcode")
    passcode = int(value)
    if not db.execute("SELECT 1 FROM overrides WHERE passcode = ?", (passcode,)).fetchone():
        print("No selected artwork for that passcode.")
        return
    source_id = next((source for source, target in ID_CONVERSION.items() if target == passcode), passcode)
    card = DownloadCard(source_id, False)
    with db:
        fetch_image(db, image_path(card), image_url(card), refresh=True)
        db.execute("DELETE FROM overrides WHERE passcode = ?", (passcode,))
    print(f"Restored default art for {passcode}. {file_link(image_path(card))} - {card_label(db, passcode)}")


def run_art(user_input):
    args = get_args(user_input).split()
    try:
        with closing(open_manifest()) as db:
            if args == ["list"]:
                selected = {
                    row["variant"]: row["passcode"] for row in db.execute("SELECT * FROM overrides")
                    if not is_ignored_id(row["passcode"])
                }
                for entry in read_variants():
                    if is_ignored_id(entry['passcode']):
                        continue
                    variant = f"{entry['set_code']} {entry['region']}".upper()
                    status = " (selected)" if variant in selected else ""
                    print(f"{variant}  {entry['passcode']}{status}")
                if selected:
                    print("Installed overrides:")
                    for variant, passcode in sorted(selected.items()):
                        print(f"  {passcode}: {variant}")
                elif not state_path(VARIANTS_FILE).is_file():
                    print("No art_variants.json found.")
            elif len(args) == 3 and args[0] == "use":
                select_variant(db, args[1].upper(), args[2].upper())
            elif len(args) == 2 and args[0] == "reset":
                reset_variant(db, args[1])
            else:
                print("Use art list, art use <set-code> <region>, or art reset <passcode>.")
    except (OSError, KeyError, TypeError, ValueError, requests.RequestException) as error:
        print(f"Artwork command failed: {error}")
    return []


COMMAND_ART = DownloaderCommand("art", "lists, installs, or resets printing-specific artwork", run_art)
