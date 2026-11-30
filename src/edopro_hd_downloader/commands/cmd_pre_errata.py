from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3

import requests

from edopro_hd_downloader.card_identity import install_databases
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.constants import IMAGES_BASE_URL
from edopro_hd_downloader.tracker import open_manifest
from edopro_hd_downloader.web_access.downloader import fetch_image


# These YGOPRODeck renders were checked against the EDOPro pre-errata text.
# The image provider can update a render in place, so pin the reviewed bytes.
VERIFIED_IMAGES = {
    (17412731, 17412721): "902ef8c07f82125569238d1ad1ad605f1be987a4af864965cd29935152b829d1",
    (96782896, 96782886): "fe392eb43f6380edef49c870ab02c73a717af697e4ef457132f5c0844b416c9b",
}


def read_pre_errata_cards():
    cards = {}
    for path in install_databases():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as cdb:
                for code, alias, name in cdb.execute("""
                    SELECT datas.id, datas.alias, texts.name
                    FROM datas JOIN texts USING (id)
                    WHERE datas.alias > 0 AND datas.alias <> datas.id
                      AND lower(rtrim(texts.name)) LIKE '% (pre-errata)'
                """):
                    cards.setdefault(code, set()).add((alias, name.strip()))
        except sqlite3.Error as error:
            print(f"Could not read pre-errata cards from {path}: {error}")
    return cards


def run_pre_errata(user_input):
    args = get_args(user_input).split()
    if any(not code.isascii() or not code.isdecimal() or len(code) > 9 for code in args):
        print("Use /pre-errata [ID ...] with EDOPro pre-errata passcodes.")
        return []

    cards = read_pre_errata_cards()
    requested = {int(code) for code in args} if args else cards.keys()
    for code in sorted(requested - cards.keys()):
        print(f"ID {code} is absent from the local pre-errata entries.")
    if not cards:
        print("No aliased pre-errata entries found in the local EDOPro databases.")
        return []

    saved = current = unverified = failed = 0
    with closing(open_manifest()) as db:
        for code in sorted(requested & cards.keys()):
            entries = cards[code]
            if len(entries) != 1:
                unverified += 1
                print(f"ID {code} has conflicting local pre-errata entries. Image kept.")
                continue
            alias, name = next(iter(entries))
            path = Path("pics") / f"{code}.jpg"
            label = f"{path.as_posix()} - {name} (ID {code})"
            digest = VERIFIED_IMAGES.get((code, alias))
            if digest is None:
                unverified += 1
                if args:
                    print(f"{label} - no verified pre-errata image.")
                continue
            try:
                if path.is_file() and sha256(path.read_bytes()).hexdigest() == digest:
                    current += 1
                    print(f"{label} - verified image already present.")
                    continue
                with db:
                    fetch_image(
                        db, path, f"{IMAGES_BASE_URL}/{alias}.jpg",
                        force=True, expected_sha256=digest,
                    )
                saved += 1
                print(f"{label} - installed verified pre-errata image.")
            except (OSError, ValueError, requests.RequestException) as error:
                failed += 1
                print(f"{label} - {error}")
    print(f"Pre-errata artwork: {saved} installed, {current} already present, "
          f"{unverified} unverified, {failed} failed.")
    return []


COMMAND_PRE_ERRATA = DownloaderCommand(
    "pre-errata", "installs verified pre-errata images for local EDOPro entries",
    run_pre_errata, "pre-errata [ID ...]",
)
