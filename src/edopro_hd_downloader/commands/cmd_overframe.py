from contextlib import closing
from html import unescape
import json
from pathlib import Path
import re
import sqlite3
from time import time
import unicodedata
from urllib.parse import unquote

import requests

from edopro_hd_downloader.card_identity import install_databases, is_rush_id, is_tbr_id
from edopro_hd_downloader.commands.cmd_pre_errata import fetch_scan
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.console import detail, progress_iter
from edopro_hd_downloader.prerelease_retirement import picture_index
from edopro_hd_downloader.tracker import image_record, open_manifest
from edopro_hd_downloader.web_access.request_helper import make_request
from edopro_hd_downloader.web_access.yugipedia import (
    GALLERY_CACHE_SECONDS, YUGIPEDIA_API, YUGIPEDIA_HEADERS, look_up_galleries, resolve_file_info,
)


EXTENDED = re.compile(r"extended[ _-]*art|over[ _-]*frame", re.IGNORECASE)
MARKED_FILE = re.compile(r"-EA(?:-|[.])")
FILE_LINK = re.compile(r'href="/wiki/(File:[^"]+)"')


def name_key(name):
    return "".join(char for char in unicodedata.normalize("NFKC", name).casefold() if char.isalnum())


def local_variants(installed, selected):
    variants = {}
    for path in install_databases():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                rows = db.execute("""
                    SELECT variant.id, base.id, original.name, alternate.name
                    FROM datas AS variant JOIN datas AS base ON base.id = variant.alias
                    JOIN texts AS original ON original.id = base.id
                    JOIN texts AS alternate ON alternate.id = variant.id
                    WHERE variant.id = variant.alias + 1
                      AND variant.ot IN (1, 2, 3, 256, 257, 258, 259)
                      AND base.ot IN (1, 2, 3, 256, 257, 258, 259)
                """)
                for code, base, name, alternate in rows:
                    if (
                        code in installed and code not in selected
                        and not any(is_rush_id(value) or is_tbr_id(value) for value in (code, base))
                        and name_key(name) == name_key(alternate)
                    ):
                        variants.setdefault(code, set()).add(name)
        except sqlite3.Error:
            continue
    return {code: next(iter(names)) for code, names in variants.items() if len(names) == 1}


def wiki_content(db, title, *, prop):
    key = f"overframe:{prop}:{title}"
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    now = int(time())
    if row:
        checked, content = json.loads(row["value"])
        if now - checked < GALLERY_CACHE_SECONDS:
            return content
    result = make_request(
        YUGIPEDIA_API, headers=YUGIPEDIA_HEADERS, image=True,
        params={"action": "parse", "page": title, "prop": prop, "redirects": 1,
                "maxlag": 5, "format": "json", "formatversion": 2},
    ).json()
    if "error" in result and result["error"]["code"] != "missingtitle":
        raise ValueError(result["error"]["info"])
    content = result["parse"][prop] if "parse" in result else ""
    with db:
        db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, json.dumps((now, content))))
    return content


def extended_sets(wikitext):
    cards = {}
    for row in re.split(r"^\|-.*$", wikitext, flags=re.MULTILINE):
        names = re.findall(r'^\*[^\[\n]*\[\[([^\]|]+)', row, re.MULTILINE)
        sets = re.findall(r"^\|\s*''\[\[([^\]|]+)\]\]", row, re.MULTILINE)
        if names:
            for name in names:
                cards.setdefault(name_key(name.removesuffix(" (card)")), set()).update(sets)
    return cards


def marked_set_files(html, set_name):
    marked = set()
    parts = re.split(r"<h[2-6]\b[^>]*>(.*?)</h[2-6]>", html, flags=re.DOTALL)
    for heading, content in zip(parts[1::2], parts[2::2], strict=True):
        if EXTENDED.search(unescape(heading)):
            marked.update(unquote(unescape(file)).replace("_", " ") for file in FILE_LINK.findall(content))
    # Konami identifies the ten indexed Glorious Gallery cards as extended
    # in Ultra Rare and Starlight Rare. The set gallery has no separate heading.
    if set_name == "Battles of Legend: Glorious Gallery":
        marked.update(unquote(unescape(file)).replace("_", " ") for file in FILE_LINK.findall(html)
                      if re.search(r"-BLGG-EN-(?:UR|StR)-", file))
    return marked


def extended_files(files, marked):
    candidates = [file for file in files if file.replace("_", " ") in marked or MARKED_FILE.search(file)]
    return sorted(candidates, key=lambda file: (
        not bool(re.search(r"-(?:EN|NA|EU|AU)-", file)),
        "-AE-" not in file,
        bool(re.search(r"-(?:StR|PScR|ScR)-", file)),
        file,
    ))


def run_overframe(user_input):
    args = get_args(user_input).split()
    if any(not arg.isascii() or not arg.isdecimal() or len(arg) > 9 for arg in args):
        print("Use /overframe [ID ...] with existing EDOPro artwork passcodes.")
        return []
    installed = picture_index(Path("pics"))
    requested = installed.keys() if not args else installed.keys() & {int(arg) for arg in args}
    saved = current = missing = 0
    try:
        with closing(open_manifest()) as db:
            selected = {row["passcode"] for row in db.execute("SELECT passcode FROM overrides")}
            variants = local_variants(requested, selected)
            if not variants:
                print("No matching installed EDOPro alternate artwork IDs.")
                return []
            index = extended_sets(wiki_content(db, "Extended art", prop="wikitext"))
            variants = {code: name for code, name in variants.items() if name_key(name) in index}
            if not variants:
                print("No confirmed extended artwork entries for the installed variants.")
                return []
            paths = {
                code: next((path for path in installed[code]
                            if path.stem == str(code) and path.suffix.lower() == ".png"),
                           Path("pics") / f"{code}.jpg")
                for code in variants
            }
            titles = {f"Card Gallery:{name}" for name in variants.values()}
            galleries = look_up_galleries(db, titles, announce=False)
            needed = set().union(*(index[name_key(name)] for name in variants.values()))
            marked = set()
            for set_name in progress_iter(sorted(needed), "Checking extended art set galleries"):
                title = f"Set Card Galleries:{set_name} (TCG-EN-1E)"
                marked.update(marked_set_files(wiki_content(db, title, prop="text"), set_name))
            candidates = {}
            pending = set()
            urls = {}
            for code, name in variants.items():
                gallery = galleries.get(f"Card Gallery:{name}")
                files = extended_files(gallery[1], marked) if gallery else []
                candidates[code] = files
                previous = image_record(db, paths[code])
                if previous:
                    source = previous["url"]
                    filename = "File:" + unquote(source.rsplit("/", 1)[-1]).replace("_", " ")
                    if source.startswith("https://img.yugipedia.com/") and filename in files:
                        urls[filename] = source
                pending.update(files)
            urls.update({file: info[0] for file, info in resolve_file_info(pending - urls.keys()).items()})
            for code, name in progress_iter(sorted(variants.items()), "Installing extended artwork"):
                path = paths[code]
                for file in candidates[code]:
                    source = urls.get(file)
                    if not source:
                        continue
                    try:
                        if fetch_scan(db, path, source):
                            saved += 1
                            detail(f"{path.as_posix()} - {name} (ID {code}) - installed extended art from {file}. {source}")
                        else:
                            current += 1
                        break
                    except (OSError, ValueError, requests.RequestException):
                        continue
                else:
                    missing += 1
                    detail(f"{path.as_posix()} - {name} (ID {code}) - no usable extended art. Existing image kept.")
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, requests.RequestException) as error:
        print(f"Extended art lookup could not finish. {error}")
    print(f"Extended artwork: {saved} installed, {current} already present, {missing} unavailable.")
    return []


COMMAND_OVERFRAME = DownloaderCommand(
    "overframe", "downloads extended artwork for existing EDOPro alternate IDs", run_overframe, "overframe [ID ...]",
)
COMMAND_EXTENDEDART = COMMAND_OVERFRAME._replace(
    name="extendedart", shown_name="extendedart [ID ...]", help_text="same as /overframe",
)
