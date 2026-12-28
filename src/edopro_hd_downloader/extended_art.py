from contextlib import closing
from hashlib import sha256
from html import unescape
from itertools import chain
import json
from pathlib import Path
import re
import sqlite3
from time import time
import unicodedata
from urllib.parse import unquote

import requests

from edopro_hd_downloader.session_log import file_link
from edopro_hd_downloader import config
from edopro_hd_downloader.archive_art import is_archive_source
from edopro_hd_downloader.alias_art import prerelease_art_aliases, stock_alias_image
from edopro_hd_downloader.card_identity import card_label, install_databases, is_rush_id, is_ignored_id
from edopro_hd_downloader.commands.cmd_pre_errata import fetch_scan
from edopro_hd_downloader.console import detail, progress_iter
from edopro_hd_downloader.prerelease_retirement import picture_index
from edopro_hd_downloader.tracker import image_record, open_manifest
from edopro_hd_downloader.web_access.request_helper import make_request
from edopro_hd_downloader.web_access.yugipedia import (
    EXTENDED_FILE, GALLERY_CACHE_SECONDS, OFFICIAL_PREVIEWS, YUGIPEDIA_API, YUGIPEDIA_HEADERS, look_up_galleries, refresh_wiki_cache,
    resolve_file_info, verified_scan_url,
)


EXTENDED = re.compile(r"extended[ _-]*art|over[ _-]*frame", re.IGNORECASE)
FILE_LINK = re.compile(r'href="/wiki/(File:[^"]+)"')


def name_key(name):
    return "".join(char for char in unicodedata.normalize("NFKC", name).casefold() if char.isalnum())


def local_variants(selected, requested):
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
                for code, base, name, alternate in chain(rows, prerelease_art_aliases(db)):
                    if (
                        code not in selected
                        and (requested is None or code in requested or base in requested)
                        and not any(is_rush_id(value) or is_ignored_id(value) for value in (code, base))
                        and name_key(name) == name_key(alternate)
                    ):
                        variants.setdefault(code, set()).add(name)
        except sqlite3.Error:
            continue
    return {code: next(iter(names)) for code, names in variants.items() if len(names) == 1}


def wiki_content(db, title, *, prop):
    now = int(time())
    refresh_wiki_cache(db, now)
    key = f"overframe:{prop}:{title}"
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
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
    candidates = [file for file in files if file.replace("_", " ") in marked or EXTENDED_FILE.search(file)]
    return sorted(candidates, key=lambda file: (
        not bool(re.search(r"-(?:EN|NA|EU|AU)-", file)),
        "-AE-" not in file,
        bool(re.search(r"-(?:StR|PScR|ScR)-", file)),
        file,
    ))


def replaceable_variant(db, code, path):
    record = image_record(db, path)
    if record and sha256(path.read_bytes()).hexdigest() == record["digest"]:
        return True
    return stock_alias_image(db, code, path) is not None


def download_extended_art(requested):
    if not config.artwork_provider_enabled("yugipedia"):
        return
    installed = picture_index(Path("pics"))
    saved = current = missing = 0
    try:
        with closing(open_manifest()) as db:
            selected = {row["passcode"] for row in db.execute("SELECT passcode FROM overrides")}
            variants = local_variants(selected, requested)
            if not variants:
                return
            paths = {
                code: min(installed[code], key=lambda path: (path.suffix.lower() != ".png", path.name))
                if code in installed else Path("pics") / f"{code}.jpg"
                for code in variants
            }
            index = extended_sets(wiki_content(db, "Extended art", prop="wikitext"))
            variants = {code: name for code, name in variants.items() if name_key(name) in index}
            if not variants:
                return
            for code in tuple(variants):
                path = paths[code]
                record = image_record(db, path)
                exact_sources = {
                    f"https://images.ygoprodeck.com/images/cards/{code}.jpg",
                    verified_scan_url(code),
                }
                if (record and (record["url"] in exact_sources
                                or is_archive_source(record["url"], code))
                        and path.is_file() and sha256(path.read_bytes()).hexdigest() == record["digest"]):
                    current += 1
                    del variants[code]
            titles = set(variants.values()) | {f"Card Gallery:{name}" for name in variants.values()}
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
                article = galleries.get(name)
                combined = set(gallery[1] if gallery else ()) | set(article[1] if article else ())
                files = extended_files(combined, marked)
                candidates[code] = files
                previous = image_record(db, paths[code])
                if previous:
                    source = previous["url"]
                    filename = "File:" + unquote(source.rsplit("/", 1)[-1]).replace("_", " ")
                    if source.startswith("https://img.yugipedia.com/") and filename in files:
                        urls[filename] = source
                pending.update(files)
            urls.update({file: info[0] for file, info in resolve_file_info(db, pending - urls.keys()).items()})
            for code, name in progress_iter(sorted(variants.items()), "Yugipedia: installing extended artwork"):
                path = paths[code]
                if candidates[code] and any(
                    not replaceable_variant(db, code, existing)
                    for existing in installed.get(code, ())
                ):
                    current += 1
                    continue
                previous = image_record(db, path)
                stock_upgrade = path.is_file() and (
                    not previous or previous["url"] == OFFICIAL_PREVIEWS.get(code)
                    or sha256(path.read_bytes()).hexdigest() != previous["digest"]
                )
                for file in candidates[code]:
                    source = urls.get(file)
                    if not source:
                        continue
                    try:
                        if fetch_scan(db, path, source, require_larger=stock_upgrade):
                            saved += 1
                            detail(f"{file_link(path)} - {card_label(db, code, name)} (ID {code}) - installed extended art from {file}. {source}")
                        else:
                            current += 1
                        break
                    except (OSError, ValueError, requests.RequestException):
                        continue
                else:
                    missing += 1
                    detail(f"{file_link(path)} - {card_label(db, code, name)} (ID {code}) - no usable extended art.")
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, requests.RequestException) as error:
        print(f"Extended art lookup could not finish. {error}")
    print(f"Extended artwork: {saved} installed, {current} already present, {missing} unavailable.")
