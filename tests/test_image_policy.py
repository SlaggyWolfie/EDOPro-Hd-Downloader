from contextlib import closing, redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
from types import SimpleNamespace
import unittest
import warnings
from unittest.mock import patch

from PIL import Image
from requests import HTTPError, Response

from edopro_hd_downloader.card_identity import is_tbr_id, refresh_tbr_ids
from edopro_hd_downloader.commands.cmd_auditpics import audit_pictures
from edopro_hd_downloader.commands.cmd_cleanexif import clean_crops
from edopro_hd_downloader.extended_art import extended_files, extended_sets, marked_set_files, name_key
from edopro_hd_downloader.commands.cmd_pre_errata import ranked_printings, read_errata_cards, run_pre_errata
from edopro_hd_downloader.commands.typing import DownloadCard
from edopro_hd_downloader.sync import normalize
from edopro_hd_downloader.tracker import mark_unavailable, open_manifest
from edopro_hd_downloader.web_access.downloader import DownloadResult, Outcome, UnavailableImage, download_batch
from edopro_hd_downloader.web_access.placeholders import CARD_BACKS, is_card_back
from edopro_hd_downloader.web_access.yugipedia import card_scan, find_card_scan
from edopro_hd_downloader.web_access.ygoprodeck_api import _get_ids_from_response


def jpeg(image):
    output = BytesIO()
    image.save(output, format="JPEG", quality=75)
    return output.getvalue()


class ImagePolicyTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict("edopro_hd_downloader.config.ARTWORK_PRIORITY",
                                     yugipedia=True, yugipedia_verified=True))
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temporary.name)
        Path("pics/field").mkdir(parents=True)
        self.placeholder = jpeg(Image.frombytes("RGB", (6, 9), CARD_BACKS[0]).resize((120, 180)))
        self.front = jpeg(Image.new("RGB", (120, 180), "blue"))
        self.assertTrue(is_card_back(self.placeholder))
        self.assertFalse(is_card_back(self.front))

    def test_alltokens_discovers_far_aliases_and_uses_only_exact_sources(self):
        from edopro_hd_downloader import config
        from edopro_hd_downloader.commands.cmd_alltokens import download_tokens
        from edopro_hd_downloader.prerelease import resolve_prerelease_batch

        with closing(sqlite3.connect("cards.cdb")) as db, db:
            db.execute("CREATE TABLE datas (id, alias, type)")
            db.executemany("INSERT INTO datas VALUES (?, ?, ?)", [
                (100, 0, 0x4011), (101, 100, 0x4011), (1000, 100, 0x4011),
                (1001, 100, 0x4011), (102, 100, 0x21),
            ])
        Path("pics/100.webp").write_bytes(self.front)
        pack = Path("pack").resolve()
        pack.mkdir()
        image = jpeg(Image.new("RGB", (480, 700), "red"))
        (pack / "1000.jpg").write_bytes(image)
        module = "edopro_hd_downloader.web_access.downloader"
        with (
            patch.object(config, "LOCAL_ARTWORK_SOURCES", (pack,)),
            patch("edopro_hd_downloader.commands.cmd_alltokens.get_all_tokens", return_value=[100, 101]),
            patch(f"{module}.make_request", return_value=SimpleNamespace(
                status_code=200, headers={}, content=self.front
            )) as primary,
            patch(f"{module}.find_card_scan") as gallery,
            closing(open_manifest()) as db,
            redirect_stdout(StringIO()),
        ):
            cards, sources = resolve_prerelease_batch(db, download_tokens("alltokens"))
            self.assertEqual([card.card_id for card in cards], [101, 1000, 1001])
            self.assertEqual({item.card.card_id: item.outcome for item in download_batch(db, cards, sources=sources)},
                             {101: Outcome.SAVED, 1000: Outcome.SAVED, 1001: Outcome.UNAVAILABLE})
        self.assertIn("/101.jpg", primary.call_args.args[0])
        primary.assert_called_once()
        gallery.assert_not_called()
        self.assertTrue(Path("pics/100.webp").exists())
        self.assertEqual(Path("pics/1000.jpg").read_bytes(), image)
        self.assertFalse(Path("pics/1001.jpg").exists())

    def test_rejected_download_is_missing_until_a_valid_image_arrives(self):
        card = DownloadCard(77, False)
        response = SimpleNamespace(status_code=200, headers={}, content=self.placeholder)
        record = normalize({"id": 77, "name": "Example Card", "card_images": [{"id": 77}]})
        with closing(open_manifest()) as db, patch(
            "edopro_hd_downloader.web_access.downloader.make_request", return_value=response
        ) as request, patch(
            "edopro_hd_downloader.web_access.downloader.find_card_scan", return_value=None
        ), redirect_stdout(StringIO()) as output:
            with db:
                db.execute("INSERT INTO catalogue VALUES (?, ?)", (77, json.dumps(record)))
            result = list(download_batch(db, [card]))
            self.assertIs(result[0].outcome, Outcome.UNAVAILABLE)
            self.assertIsInstance(result[0].error, UnavailableImage)
            self.assertIn("pics/77.jpg - Example Card (ID 77)", output.getvalue())
            self.assertIn("https://ygoprodeck.com/card/?search=77", output.getvalue())
            self.assertFalse(Path("pics/77.jpg").exists())
            self.assertEqual(db.execute("SELECT COUNT(*) FROM images").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT reason FROM unavailable_images").fetchone()[0], "card-back placeholder")
            self.assertEqual(list(download_batch(db, [card])), [DownloadResult(card, Outcome.RECENTLY_UNAVAILABLE)])
            request.assert_called_once()
            response.content = self.front
            list(download_batch(db, [card], refresh=True))
            self.assertTrue(Path("pics/77.jpg").is_file())
            self.assertEqual(db.execute("SELECT COUNT(*) FROM images").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM unavailable_images").fetchone()[0], 0)

    def test_overframe_uses_marked_printing_and_prefers_english_tcg(self):
        title = "The Great Gallant Bandit"
        index = extended_sets("""
|-
* "[[The Great Gallant Bandit]]"
| ''[[Beyond the Brave]]''
""")
        self.assertEqual(index[name_key(title)], {"Beyond the Brave"})
        prefix = "File:TheGreatGallantBandit-BETB-"
        normal = prefix + "EN-ScR-1E.png"
        english = prefix + "EN-UR-1E.png"
        asian = prefix + "AE-UE-OP-EA.png"
        gallery = f'<h2>Base set</h2><a href="/wiki/{normal}"></a>'
        gallery += f'<h2 id="Extended_art">Extended art</h2><a href="/wiki/{english}"></a>'
        marked = marked_set_files(gallery, "Beyond the Brave")
        self.assertEqual(extended_files([normal, asian, english], marked), [english, asian])

    def test_errata_ranks_english_printings_and_filters_goat_sets(self):
        files = [
            "File:Example-LON-NA-R-1E.jpg", "File:Example-DB2-EN-C-UE.png",
            "File:Example-LON-JP-C.jpg", "File:Example-LON-NA-ScR.jpg",
            "File:Example-CRV-EN-C-1E.jpg", "File:Example-RA03-EN-C-1E.jpg",
        ]
        self.assertEqual(ranked_printings(files, goat=True), [files[1], files[0]])
        self.assertEqual(set(ranked_printings(files, goat=False)), {files[i] for i in (0, 1, 4, 5)})

    def test_pre_errata_prefers_newer_rare_over_older_common(self):
        old = "File:Example-LON-NA-C-1E.jpg"
        latest = "File:Example-DB2-EN-R-1E.jpg"
        foil = "File:Example-RA03-EN-SR-1E.jpg"
        self.assertEqual(ranked_printings([old, latest, foil], goat=False,
                                        dates={"LON": 10, "DB2": 20, "RA03": 30}),
                         [latest, old, foil])

    def test_twenty_image_transfers_can_overlap(self):
        started = Barrier(20)

        def transfer(_job):
            started.wait(timeout=3)
            return self.front, None, None

        cards = [DownloadCard(code, False) for code in range(1000, 1020)]
        with (
            closing(open_manifest()) as db,
            patch("edopro_hd_downloader.web_access.downloader.transfer_image", side_effect=transfer),
        ):
            results = list(download_batch(db, cards))
        self.assertEqual(len(results), 20)
        self.assertTrue(all(result.outcome is Outcome.SAVED for result in results))

    def test_yugipedia_file_cache_refreshes_only_changed_entries(self):
        from edopro_hd_downloader.web_access import yugipedia

        changed = "File:Changed.png"
        stable = "File:Stable.png"
        now = 1_800_000_000

        def response(*titles):
            return {"query": {"pages": [
                {"title": title, "imageinfo": [{
                    "url": f"https://img.yugipedia.com/{title[5:]}", "width": 480, "height": 700,
                }]} for title in titles
            ]}}

        with (
            closing(open_manifest()) as db,
            patch.object(yugipedia, "time", return_value=now),
            patch.object(yugipedia, "make_request") as request,
        ):
            yugipedia.refresh_wiki_cache(db, now)
            request.return_value.json.return_value = response(changed, stable)
            self.assertEqual(len(yugipedia.resolve_file_info(db, {changed, stable})), 2)
            self.assertEqual(len(yugipedia.resolve_file_info(db, {changed, stable})), 2)
            self.assertEqual(request.call_count, 1)
            request.return_value.json.return_value = {"query": {"recentchanges": [{"title": changed}]}}
            yugipedia.refresh_wiki_cache(db, now + 86400)
            self.assertEqual(request.call_args.kwargs["params"]["list"], "recentchanges")
            request.return_value.json.return_value = response(changed)
            self.assertEqual(len(yugipedia.resolve_file_info(db, {changed, stable})), 2)
            self.assertEqual(request.call_args.kwargs["params"]["titles"], changed)

    def test_yugipedia_tries_japanese_after_unavailable_english(self):
        en, jp = "File:Example-SET-EN-R.jpg", "File:Example-SET-JP-R.jpg"
        english_url, japanese_url = "https://img.yugipedia.com/en.jpg", "https://img.yugipedia.com/jp.jpg"
        artwork = jpeg(Image.new("RGB", (380, 550), "blue"))
        missing = Response()
        missing.status_code = 404
        module = "edopro_hd_downloader.web_access.yugipedia"
        with (
            closing(open_manifest()) as db,
            patch(f"{module}.look_up_galleries", return_value={"Card Gallery:Example": ("Card Gallery:Example", [en, jp])}),
            patch(f"{module}.resolve_file_info", return_value={
                jp: (japanese_url, 380, 550), en: (english_url, 480, 700),
            }),
            patch(f"{module}.make_request", side_effect=[HTTPError(response=missing), SimpleNamespace(content=artwork)]) as request,
        ):
            self.assertEqual(find_card_scan(db, "Example"), (japanese_url, artwork))
            self.assertEqual([call.args[0] for call in request.call_args_list], [english_url, japanese_url])

    def test_transparent_palette_scan_converts_without_warnings(self):
        image = Image.new("P", (480, 700), 1)
        image.putpalette([255, 0, 0, 0, 0, 255] + [0] * 762)
        output = BytesIO()
        image.save(output, format="PNG", transparency=bytes((0, 128)))
        with warnings.catch_warnings():
            warnings.simplefilter("error", UserWarning)
            data = card_scan(output.getvalue())
        with Image.open(BytesIO(data)) as scan:
            self.assertEqual(scan.format, "JPEG")
            self.assertEqual(scan.size, (480, 700))

    def test_anime_and_vg_filter_keeps_official_bases_and_skips_unofficial_alias_families(self):
        from edopro_hd_downloader.card_identity import ANIME_OR_VG_IDS, is_anime_or_vg_id, refresh_anime_or_vg_ids

        with closing(sqlite3.connect("cards.cdb")) as cards, cards:
            cards.executescript("""
                CREATE TABLE datas (id INTEGER, alias INTEGER, ot INTEGER);
                CREATE TABLE texts (id INTEGER, name TEXT);
                INSERT INTO datas VALUES (80, 0, 4112), (81, 80, 4100), (82, 80, 16),
                                         (90, 0, 3), (91, 90, 4), (92, 0, 16);
                INSERT INTO texts VALUES (80, 'Speed'), (81, 'Speed (Anime)'), (82, 'Speed'),
                                         (90, 'Official'), (91, 'Official (Anime)'), (92, 'Game card');
            """)
        before = ANIME_OR_VG_IDS.copy()
        try:
            refresh_anime_or_vg_ids()
            self.assertEqual({code for code in (80, 81, 82, 90, 91, 92) if is_anime_or_vg_id(code)},
                             {80, 81, 82, 91, 92})
            with closing(open_manifest()) as db:
                card = DownloadCard(80, False)
                self.assertEqual(list(download_batch(db, [card])), [DownloadResult(card, Outcome.ANIME_OR_VG)])
        finally:
            ANIME_OR_VG_IDS.clear()
            ANIME_OR_VG_IDS.update(before)

    def test_verified_file_metadata_skips_reads_until_file_changes(self):
        from edopro_hd_downloader.web_access.downloader import ImageRequest, prepare_image, save_image

        path = Path("pics/77.jpg")
        source = "https://images.ygoprodeck.com/images/cards/77.jpg"
        with closing(open_manifest()) as db, db:
            save_image(db, ImageRequest(path, source, None, {}), (self.front, "etag", None))
            with patch.object(Path, "read_bytes", side_effect=AssertionError("cached file read")):
                self.assertIs(prepare_image(db, path, source, 77), Outcome.CACHED)
                refresh = prepare_image(db, path, source, 77, refresh=True)
                self.assertEqual(refresh.headers, {"If-None-Match": "etag"})

            path.write_bytes(self.placeholder)
            self.assertIs(prepare_image(db, path, source, 77), Outcome.RECENTLY_UNAVAILABLE)
            job = prepare_image(db, path, source, 77, force=True)
            self.assertIsNone(job.digest)
            self.assertEqual(job.headers, {})
            self.assertFalse(path.exists())

    def test_existing_cache_rows_learn_metadata_on_first_check(self):
        from edopro_hd_downloader.web_access.downloader import prepare_image

        path = Path("pics/77.jpg")
        path.write_bytes(self.front)
        source = "https://images.ygoprodeck.com/images/cards/77.jpg"
        with closing(open_manifest()) as db, db:
            db.execute("INSERT INTO images (path, url, digest) VALUES (?, ?, ?)",
                       (path.as_posix(), source, sha256(self.front).hexdigest()))
            self.assertIs(prepare_image(db, path, source, 77), Outcome.CACHED)
            with patch.object(Path, "read_bytes", side_effect=AssertionError("cached file read")):
                self.assertIs(prepare_image(db, path, source, 77), Outcome.CACHED)

    def test_regular_downloads_use_local_cards_and_crops_after_ygo_miss(self):
        from edopro_hd_downloader import config

        root = Path("collection").resolve()
        (root / "field").mkdir(parents=True)
        front = jpeg(Image.new("RGB", (484, 700), "orange"))
        crop = jpeg(Image.new("RGB", (512, 512), "blue"))
        (root / "77.jpg").write_bytes(front)
        (root / "field" / "77.jpg").write_bytes(crop)
        response = SimpleNamespace(status_code=200, headers={}, content=self.placeholder)
        with (
            closing(open_manifest()) as db,
            patch.object(config, "LOCAL_ARTWORK_SOURCES", (root,)),
            patch("edopro_hd_downloader.web_access.downloader.make_request", return_value=response) as primary,
            patch("edopro_hd_downloader.web_access.downloader.find_card_scan") as wiki,
        ):
            cards = [DownloadCard(77, False), DownloadCard(77, True)]
            self.assertEqual([result.outcome for result in download_batch(db, cards)],
                             [Outcome.SAVED, Outcome.SAVED])
            self.assertEqual(Path("pics/77.jpg").read_bytes(), front)
            self.assertEqual(Path("pics/field/77.jpg").read_bytes(), crop)
            self.assertEqual([result.outcome for result in download_batch(db, cards)],
                             [Outcome.CACHED, Outcome.CACHED])
            self.assertEqual(primary.call_count, 2)
            wiki.assert_not_called()

    def test_local_source_sync_replaces_changed_tracked_scans_only(self):
        from edopro_hd_downloader import config
        from edopro_hd_downloader.commands.cmd_art_sources import sync_sources
        from edopro_hd_downloader.web_access.downloader import ImageRequest, save_image

        root = Path("collection").resolve()
        root.mkdir()
        old = jpeg(Image.new("RGB", (484, 700), "orange"))
        new = jpeg(Image.new("RGB", (484, 700), "blue"))
        for code in (77, 78):
            (root / f"{code}.jpg").write_bytes(old)
        with patch.object(config, "LOCAL_ARTWORK_SOURCES", (root,)), closing(open_manifest()) as db, db:
            for code in (77, 78):
                path = Path(f"pics/{code}.jpg")
                save_image(db, ImageRequest(path, str(root / f"{code}.jpg"), None, {}), (old, None, None))
        (root / "77.jpg").write_bytes(new)
        (root / "78.jpg").write_bytes(new)
        Path("pics/78.jpg").write_bytes(self.front)
        with patch.object(config, "LOCAL_ARTWORK_SOURCES", (root,)), redirect_stdout(StringIO()) as output:
            sync_sources("")
            sync_sources("77")
        self.assertEqual(Path("pics/77.jpg").read_bytes(), new)
        self.assertEqual(Path("pics/78.jpg").read_bytes(), self.front)
        self.assertIn("1 updated, 0 unchanged, 1 kept", output.getvalue())
        self.assertIn("0 updated, 1 unchanged, 0 kept", output.getvalue())

    def test_bulk_archive_is_unpacked_once_and_cleaned_up(self):
        from zipfile import ZipFile

        from edopro_hd_downloader import config
        from edopro_hd_downloader import archive_art

        source = Path("cards.zip").resolve()
        scan = jpeg(Image.new("RGB", (484, 700), "orange"))
        with ZipFile(source, "w") as archive:
            archive.writestr("484x700/77.jpg", scan)
            archive.writestr("484x700/78.jpg", scan)
        with (
            patch.object(config, "LOCAL_ARTWORK_SOURCES", (source,)),
            patch.object(archive_art, "unpack_archive", wraps=archive_art.unpack_archive) as unpack,
        ):
            self.assertEqual(archive_art.archive_scan(77)[1], scan)
            unpack.assert_not_called()
            with archive_art.archive_session(bulk=True):
                self.assertEqual(archive_art.archive_scan(77)[1], scan)
                self.assertEqual(archive_art.archive_scan(78)[1], scan)
                temporary = archive_art._bulk_archives.get()[1][source]
                self.assertTrue(temporary.is_dir())
            unpack.assert_called_once()
            self.assertFalse(temporary.parent.exists())

    def test_folder_source_searches_nested_images_and_archives(self):
        from zipfile import ZipFile

        from edopro_hd_downloader import config
        from edopro_hd_downloader.archive_art import archive_scan, is_archive_source

        root = Path("collection").resolve()
        nested = root / "packs" / "new"
        nested.mkdir(parents=True)
        loose = jpeg(Image.new("RGB", (484, 700), "orange"))
        archived = jpeg(Image.new("RGB", (484, 700), "blue"))
        (nested / "77.jpg").write_bytes(loose)
        with ZipFile(nested / "cards.zip", "w") as archive:
            archive.writestr("484x700/77.jpg", archived)
            archive.writestr("japanese/full/78.jpg", archived)
            archive.writestr("field/79.jpg", archived)

        with patch.object(config, "LOCAL_ARTWORK_SOURCES", (root,)):
            self.assertEqual(archive_scan(77), (str(nested / "77.jpg"), loose))
            source, data = archive_scan(78)
            self.assertTrue(source.endswith("cards.zip!japanese/full/78.jpg"))
            self.assertEqual(data, archived)
            self.assertTrue(is_archive_source(source, 78))
            self.assertIsNone(archive_scan(79))

    def test_altarts_reads_optional_zip_and_folder_sources(self):
        from zipfile import ZipFile

        from edopro_hd_downloader import config
        from edopro_hd_downloader.commands.cmd_altarts import install_missing_alternates

        scan = jpeg(Image.new("RGB", (484, 700), "orange"))
        archive_path = Path("images.zip").resolve()
        folder = Path("artwork").resolve()
        folder.mkdir()
        (folder / "78.jpg").write_bytes(scan)
        with ZipFile(archive_path, "w") as archive:
            archive.writestr("484x700/77.jpg", scan)
            archive.writestr("484x700/78.jpg", self.placeholder)
        with (
            patch.object(config, "LOCAL_ARTWORK_SOURCES", (archive_path, folder)),
            patch.dict(config.ARTWORK_PRIORITY, yugipedia=False, yugipedia_verified=False),
        ):
            install_missing_alternates({76}, set(), {77: 76, 78: 76, 79: 75})
            self.assertIsNone(find_card_scan(None, "Example"))
        self.assertEqual(Path("pics/77.jpg").read_bytes(), scan)
        self.assertEqual(Path("pics/78.jpg").read_bytes(), scan)
        self.assertFalse(Path("pics/79.jpg").exists())
        with closing(open_manifest()) as db:
            paths = dict(db.execute("SELECT path, url FROM images"))
        self.assertTrue(paths["pics/77.jpg"].endswith("images.zip!484x700/77.jpg"))

    def test_altarts_upgrades_exact_stock_but_preserves_unverified_file(self):
        from edopro_hd_downloader.commands.cmd_altarts import upgrade_stock_aliases

        stock = jpeg(Image.new("RGB", (177, 254), "orange"))
        custom = jpeg(Image.new("RGB", (177, 254), "blue"))
        scan = jpeg(Image.new("RGB", (480, 700), "orange"))
        path = Path("pics/77.jpg")
        other = Path("pics/78.jpg")
        path.write_bytes(stock)
        other.write_bytes(custom)
        with (
            patch("edopro_hd_downloader.alias_art.make_request", return_value=SimpleNamespace(content=stock)),
            patch("edopro_hd_downloader.commands.cmd_altarts.find_stock_upgrade",
                  return_value=("https://img.yugipedia.com/scan.jpg", scan)) as find,
        ):
            upgrade_stock_aliases({76}, {77: 76, 78: 76})
        find.assert_called_once()
        self.assertEqual(path.read_bytes(), scan)
        self.assertEqual(other.read_bytes(), custom)

    def test_alias_matcher_accepts_same_illustration_and_rejects_base(self):
        from edopro_hd_downloader.alias_art import alias_artwork_matcher

        alias = jpeg(Image.new("RGB", (240, 350), "orange"))
        base = jpeg(Image.new("RGB", (240, 350), "blue"))
        scan = jpeg(Image.new("RGB", (480, 700), "orange"))
        module = "edopro_hd_downloader.alias_art"
        with patch(f"{module}.make_request", side_effect=[
            SimpleNamespace(content=alias), SimpleNamespace(content=base),
        ]):
            matches = alias_artwork_matcher(2, 1)
        self.assertIsNotNone(matches)
        self.assertTrue(matches(scan))
        self.assertFalse(matches(base))

        with patch(f"{module}.make_request", return_value=SimpleNamespace(content=base)):
            self.assertIsNone(alias_artwork_matcher(2, 1))

    def test_yugipedia_card_page_supplies_extended_scan_separately(self):
        base = "File:Example-PASO-JP-OP.png"
        extended = "File:Example-PASO-JP-OP-EA.png"
        base_url = "https://img.yugipedia.com/base.png"
        extended_url = "https://img.yugipedia.com/extended.png"
        files = {base: (base_url, 480, 700), extended: (extended_url, 480, 700)}
        pages = {
            "Card Gallery:Example": ("Card Gallery:Example", [base]),
            "Example": ("Example", [base, extended, "File:DARK.svg"]),
        }
        artwork = jpeg(Image.new("RGB", (480, 700), "blue"))
        module = "edopro_hd_downloader.web_access.yugipedia"
        with (
            closing(open_manifest()) as db,
            patch(f"{module}.look_up_galleries", return_value=pages),
            patch(f"{module}.resolve_file_info", side_effect=lambda db, names: {name: files[name] for name in names}),
            patch(f"{module}.make_request", return_value=SimpleNamespace(content=artwork)),
        ):
            self.assertEqual(find_card_scan(db, "Example"), (base_url, artwork))
            self.assertEqual(
                find_card_scan(db, "Example", extended=True, preferred_set="PASO"), (extended_url, artwork)
            )
            self.assertIsNone(find_card_scan(db, "Example", field=True))

    def test_alternate_ids_share_transfers_but_match_independently_per_command(self):
        from edopro_hd_downloader.commands.cmd_pre_errata import fetch_scan
        from edopro_hd_downloader.web_access.scan_cache import scan_session

        red_file = "File:Example-SET-EN-UR.png"
        blue_file = "File:Example-SET-JP-UR.png"
        red_url = "https://img.yugipedia.com/red.png"
        blue_url = "https://img.yugipedia.com/blue.png"
        red = jpeg(Image.new("RGB", (480, 700), "red"))
        blue = jpeg(Image.new("RGB", (480, 700), "blue"))
        module = "edopro_hd_downloader.web_access.yugipedia"
        with (
            closing(open_manifest()) as db,
            patch(f"{module}.look_up_galleries", return_value={"Example": ("Example", [red_file, blue_file])}),
            patch(f"{module}.resolve_file_info",
                  return_value={red_file: (red_url, 480, 700), blue_file: (blue_url, 480, 700)}),
            patch(f"{module}.make_request", side_effect=lambda url, **_: SimpleNamespace(
                content={red_url: red, blue_url: blue}[url]
            )) as download,
            patch("edopro_hd_downloader.commands.cmd_pre_errata.make_request") as extended_download,
        ):
            with scan_session():
                self.assertEqual(find_card_scan(db, "Example", matches_artwork=lambda data: data == blue),
                                 (blue_url, blue))
                self.assertEqual(find_card_scan(db, "Example", matches_artwork=lambda data: data == red),
                                 (red_url, red))
                self.assertTrue(fetch_scan(db, Path("pics/77.jpg"), blue_url))
            self.assertEqual([call.args[0] for call in download.call_args_list], [red_url, blue_url])
            extended_download.assert_not_called()
            with scan_session():
                self.assertEqual(find_card_scan(db, "Example"), (red_url, red))
            self.assertEqual(download.call_count, 3)

    def test_extended_art_preserves_installed_exact_verified_scan(self):
        from edopro_hd_downloader.extended_art import download_extended_art
        from edopro_hd_downloader.web_access.yugipedia import verified_scan_url

        code = 38817296
        path = Path(f"pics/{code}.jpg")
        path.write_bytes(self.front)
        source = verified_scan_url(code)
        with closing(open_manifest()) as db, db:
            db.execute("INSERT INTO images VALUES (?, ?, NULL, NULL, ?)",
                       (path.as_posix(), source, sha256(self.front).hexdigest()))
        module = "edopro_hd_downloader.extended_art"
        with (
            patch(f"{module}.local_variants", return_value={code: "Ultimate Sky"}),
            patch(f"{module}.wiki_content"),
            patch(f"{module}.extended_sets", return_value={"ultimatesky": {"Utility Selection"}}),
            patch(f"{module}.look_up_galleries", return_value={}),
            patch(f"{module}.fetch_scan") as fetch,
            redirect_stdout(StringIO()) as output,
        ):
            download_extended_art({code})
        fetch.assert_not_called()
        self.assertIn("1 already present", output.getvalue())
        self.assertEqual(path.read_bytes(), self.front)

    def test_usable_ygoprodeck_image_takes_priority_over_yugipedia(self):
        with (
            closing(open_manifest()) as db,
            patch("edopro_hd_downloader.web_access.downloader.make_request",
                  return_value=SimpleNamespace(status_code=200, headers={}, content=self.front)),
            patch("edopro_hd_downloader.web_access.downloader.find_card_scan") as fallback,
        ):
            self.assertEqual(list(download_batch(db, [DownloadCard(77, False)]))[0].outcome, Outcome.SAVED)
            fallback.assert_not_called()

    def test_missing_primary_image_is_saved_from_yugipedia_and_cached(self):
        card = DownloadCard(77, False)
        response = SimpleNamespace(status_code=200, headers={}, content=self.placeholder)
        source = "https://img.yugipedia.com/a/ab/Example.jpg"
        with closing(open_manifest()) as db, patch(
            "edopro_hd_downloader.web_access.downloader.make_request", return_value=response
        ) as primary, patch(
            "edopro_hd_downloader.web_access.downloader.find_card_scan", return_value=(source, self.front)
        ) as fallback:
            self.assertEqual(list(download_batch(db, [card]))[0].outcome, Outcome.SAVED)
            self.assertEqual(Path("pics/77.jpg").read_bytes(), self.front)
            self.assertEqual(list(download_batch(db, [card]))[0].outcome, Outcome.CACHED)
            primary.assert_called_once()
            fallback.assert_called_once()

    def test_tournament_placeholder_ids_skip_downloads(self):
        cards = [DownloadCard(code, False) for code in range(149694341, 149694350)]
        with closing(open_manifest()) as db, patch(
            "edopro_hd_downloader.web_access.downloader.make_request"
        ) as request:
            self.assertEqual(list(download_batch(db, cards)), [
                DownloadResult(card, Outcome.TOURNAMENT_PLACEHOLDER) for card in cards
            ])
            request.assert_not_called()

    def test_verified_scan_retries_yugipedia_after_cached_primary_miss(self):
        card = DownloadCard(101206080, False)
        path = Path("pics/101206080.jpg")
        primary_url = "https://images.ygoprodeck.com/images/cards/101206080.jpg"
        scan = jpeg(Image.new("RGB", (473, 696), "orange"))
        with (
            closing(open_manifest()) as db,
            patch("edopro_hd_downloader.web_access.yugipedia.make_request",
                  return_value=SimpleNamespace(content=scan)) as request,
            patch("edopro_hd_downloader.web_access.downloader.make_request") as primary,
        ):
            mark_unavailable(db, path, card.card_id, "card-back placeholder", primary_url)
            self.assertEqual(list(download_batch(db, [card]))[0].outcome, Outcome.SAVED)
            self.assertEqual(path.read_bytes(), scan)
            self.assertEqual(list(download_batch(db, [card]))[0].outcome, Outcome.CACHED)
            primary.assert_not_called()
            self.assertIn("SummerSchoolworkSuccessful", request.call_args.args[0])
            request.assert_called_once()

    def test_provider_priority_can_run_verified_before_primary_or_disable_it(self):
        from edopro_hd_downloader import config

        scan = jpeg(Image.new("RGB", (473, 696), "orange"))
        card = DownloadCard(101206080, False)
        with (
            closing(open_manifest()) as db,
            patch.object(config, "ARTWORK_PRIORITY", {
                "yugipedia_verified": True, "ygoprodeck": True, "local_artwork_sources": False, "yugipedia": False,
            }),
            patch("edopro_hd_downloader.web_access.yugipedia.make_request",
                  return_value=SimpleNamespace(content=scan)) as verified,
            patch("edopro_hd_downloader.web_access.downloader.make_request") as primary,
            patch("edopro_hd_downloader.web_access.downloader.find_card_scan") as gallery,
        ):
            self.assertEqual(list(download_batch(db, [card]))[0].outcome, Outcome.SAVED)
            config.ARTWORK_PRIORITY.update(yugipedia_verified=False, ygoprodeck=False)
            self.assertEqual(list(download_batch(db, [DownloadCard(88, False)]))[0].outcome,
                             Outcome.UNAVAILABLE)
            primary.assert_not_called()
            gallery.assert_not_called()
            verified.assert_called_once()

    def test_endless_darkness_crops_full_card_only_after_standalone_miss(self):
        card = DownloadCard(101404049, True)
        path = Path("pics/field/101404049.jpg")
        full = Image.new("RGB", (480, 700), "red")
        full.paste("blue", (59, 130, 421, 492))
        primary_url = "https://images.ygoprodeck.com/images/cards_cropped/101404049.jpg"
        with (
            closing(open_manifest()) as db,
            patch("edopro_hd_downloader.web_access.downloader.find_card_scan",
                  return_value=None) as standalone,
            patch("edopro_hd_downloader.web_access.yugipedia.make_request",
                  return_value=SimpleNamespace(content=jpeg(full))) as request,
        ):
            mark_unavailable(db, path, card.card_id, "image URL returned HTTP 404", primary_url)
            self.assertEqual(list(download_batch(db, [card]))[0].outcome, Outcome.SAVED)
            standalone.assert_called_once()
            self.assertTrue(standalone.call_args.kwargs["field"])
            request.assert_called_once()
            with Image.open(path) as crop:
                self.assertEqual(crop.size, (362, 362))
                self.assertGreater(crop.getpixel((180, 180))[2], 240)
                self.assertFalse(crop.getexif())

    def test_satisfaction_pride_crop_uses_verified_source_with_general_discovery_disabled(self):
        from edopro_hd_downloader import config

        card = DownloadCard(101404054, True)
        path = Path("pics/field/101404054.jpg")
        full = Image.new("RGB", (480, 700), "red")
        full.paste("blue", (59, 130, 421, 492))
        with (
            closing(open_manifest()) as db,
            patch.object(config, "ARTWORK_PRIORITY", {**config.ARTWORK_PRIORITY, "yugipedia": False}),
            patch("edopro_hd_downloader.web_access.downloader.find_card_scan") as gallery,
            patch("edopro_hd_downloader.web_access.yugipedia.make_request",
                  return_value=SimpleNamespace(content=jpeg(full))) as request,
        ):
            mark_unavailable(db, path, card.card_id, "missing crop",
                             "https://images.ygoprodeck.com/images/cards_cropped/101404054.jpg")
            self.assertEqual(list(download_batch(db, [card]))[0].outcome, Outcome.SAVED)
            gallery.assert_not_called()
            self.assertIn("SatisfactionPride-PASO-JP-OP.png", request.call_args.args[0])
            with Image.open(path) as crop:
                self.assertEqual(crop.size, (362, 362))
                self.assertGreater(crop.getpixel((180, 180))[2], 240)
                self.assertFalse(crop.getexif())

    def test_errata_preview_and_manual_pin_preserve_and_track_artwork(self):
        module = "edopro_hd_downloader.commands.cmd_pre_errata"
        path = Path("pics/77.jpg")
        path.write_bytes(self.front)
        old = path.read_bytes()
        scan = jpeg(Image.new("RGB", (480, 700), "orange"))
        file = "File:Example-LON-NA-C-1E.jpg"
        url = "https://img.yugipedia.com/example.jpg"
        with (
            patch(f"{module}.read_errata_cards", side_effect=lambda include_text=False: {
                77: {(76, "Example (GOAT)", "Draw 1 card.") if include_text else (76, "Example (GOAT)")}
            }),
            patch(f"{module}.resolve_file_info", return_value={file: (url, 480, 700)}) as lookup,
            patch(f"{module}.make_request", return_value=SimpleNamespace(content=scan)),
            redirect_stdout(StringIO()) as log,
        ):
            run_pre_errata("errata pin 77 " + file)
            run_pre_errata("errata preview 77")
            self.assertEqual(path.read_bytes(), old)
            lookup.assert_not_called()
            self.assertIn("Would replace", log.getvalue())
            run_pre_errata("errata 77")
            self.assertEqual(path.read_bytes(), scan)
            with closing(open_manifest()) as db:
                row = db.execute("SELECT digest, method FROM historical_verification").fetchone()
                self.assertEqual(tuple(row), (sha256(scan).hexdigest(), "user-pinned printing"))
            run_pre_errata("errata unpin 77")
            with closing(open_manifest()) as db:
                self.assertIsNone(db.execute("SELECT id FROM historical_pins").fetchone())

    def test_unmatched_errata_preserves_existing_artwork(self):
        module = "edopro_hd_downloader.commands.cmd_pre_errata"
        path = Path("pics/77.jpg")
        path.write_bytes(self.front)
        with (
            patch(f"{module}.read_errata_cards", return_value={77: {(76, "Example (Pre-Errata)", "Draw 1 card.")}}),
            patch(f"{module}.look_up_galleries", return_value={}),
            patch(f"{module}.resolve_file_info") as lookup,
            redirect_stdout(StringIO()) as log,
        ):
            run_pre_errata("errata 77")
        lookup.assert_not_called()
        self.assertEqual(path.read_bytes(), self.front)
        self.assertIn("1 unverified", log.getvalue())

    def test_errata_tries_ranked_scan_after_verified_url_is_missing(self):
        module = "edopro_hd_downloader.commands.cmd_pre_errata"
        old = "https://img.yugipedia.com/a/ab/Example-LON-NA-C-1E.jpg"
        candidate = "File:Example-DB2-EN-R-1E.jpg"
        source = "https://img.yugipedia.com/b/bc/Example-DB2-EN-R-1E.jpg"
        response = Response()
        response.status_code = 404
        with (
            patch(f"{module}.read_errata_cards", return_value={77: {(76, "Example (GOAT)", "Draw 1 card.")}}),
            patch(f"{module}.VERIFIED_IMAGES", {(77, 76): (old, "digest")}),
            patch(f"{module}.look_up_galleries", return_value={
                "Card Errata:Example": ("Card Errata:Example", """
== English ==
{{Errata table
| lore0 = Draw 1 <del>card</del>.
| image0 = Example-LON-NA-C-1E.jpg
| lore1 = Draw 1 <ins>card</ins>.
| image1 = Example-DB2-EN-R-1E.jpg
| lore2 = Draw 2 cards.
| image2 = Example-DB2-EN-C-1E.jpg
}}
"""),
            }),
            patch(f"{module}.resolve_file_info", return_value={candidate: (source, 600, 900)}) as lookup,
            patch(f"{module}.make_request", side_effect=[
                HTTPError(response=response), SimpleNamespace(content=self.front),
            ]) as request,
            redirect_stdout(StringIO()) as log,
        ):
            run_pre_errata("errata 77")
            self.assertEqual(lookup.call_args.args[1], {candidate})
            self.assertEqual([call.args[0] for call in request.call_args_list], [old, source])
            self.assertEqual(Path("pics/77.jpg").read_bytes(), self.front)
            self.assertIn("1 installed, 0 already present, 0 unverified, 0 failed", log.getvalue())

    def test_errata_discovers_aliased_goat_and_pre_errata_entries(self):
        path = Path("expansions/cards.cdb")
        path.parent.mkdir()
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript('''
                CREATE TABLE datas (id INTEGER, alias INTEGER);
                CREATE TABLE texts (id INTEGER, name TEXT);
                INSERT INTO datas VALUES (10, 1), (20, 2), (30, 3), (40, 0);
                INSERT INTO texts VALUES (10, 'First (GOAT)'), (20, 'Second (Pre-Errata)'),
                                         (30, 'Third (Anime)'), (40, 'Fourth (GOAT)');
            ''')
        self.assertEqual(read_errata_cards(), {
            10: {(1, "First (GOAT)")}, 20: {(2, "Second (Pre-Errata)")},
        })

    def test_pre_errata_rejects_a_changed_render_without_overwriting(self):
        path = Path("pics/77.jpg")
        old = jpeg(Image.new("RGB", (120, 180), "green"))
        response = SimpleNamespace(status_code=200, headers={}, content=self.front)
        command_module = "edopro_hd_downloader.commands.cmd_pre_errata"
        with (
            patch(f"{command_module}.read_errata_cards", return_value={77: {(76, "Test (Pre-Errata)", "Draw 1 card.")}}),
            patch(f"{command_module}.VERIFIED_IMAGES", {(77, 76): ("https://img.yugipedia.com/test.jpg", sha256(old).hexdigest())}),
            patch(f"{command_module}.make_request", return_value=response) as request,
            redirect_stdout(StringIO()) as log,
        ):
            # Start with a valid local image other than the reviewed render.
            path.write_bytes(jpeg(Image.new("RGB", (120, 180), "red")))
            previous = path.read_bytes()
            run_pre_errata("errata 77")
            self.assertEqual(path.read_bytes(), previous)
            self.assertIn("changed since verification", log.getvalue())
            response.content = old
            run_pre_errata("errata 77")
            self.assertEqual(path.read_bytes(), old)
            run_pre_errata("errata 77")
            self.assertEqual(request.call_count, 2)
            self.assertTrue(request.call_args.kwargs["image"])
            self.assertIn("github.com/SlaggyWolfie", request.call_args.kwargs["headers"]["User-Agent"])

    def test_audit_removes_only_placeholders_and_records_them_as_missing(self):
        Path("pics/77.jpg").write_bytes(self.placeholder)
        Path("pics/78.jpg").write_bytes(self.front)
        with closing(open_manifest()) as db, db:
            db.execute("INSERT INTO images (path, url) VALUES ('pics/77.jpg', 'example')")
        with redirect_stdout(StringIO()):
            audit_pictures("auditpics")
        with closing(open_manifest()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM images").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT card_id FROM unavailable_images").fetchone()[0], 77)
        self.assertFalse(Path("pics/77.jpg").exists())
        self.assertTrue(Path("pics/78.jpg").exists())

    def test_cleanexif_reports_html_and_audit_removes_it(self):
        invalid = Path("pics/field/77.jpg")
        invalid.write_bytes(b"<!DOCTYPE html><title>404</title>")
        valid = Path("pics/field/78.jpg")
        valid.write_bytes(self.front)
        with closing(open_manifest()) as db, db:
            db.execute("INSERT INTO images (path, url) VALUES (?, ?)", (invalid.as_posix(), "example"))
        with redirect_stdout(StringIO()) as log:
            clean_crops("cleanexif")
        self.assertIn("contains an HTML page saved as an image", log.getvalue())
        self.assertIn("Skipped 1 unreadable or invalid crop files.", log.getvalue())
        self.assertTrue(invalid.is_file())
        with redirect_stdout(StringIO()) as log:
            audit_pictures("auditpics")
        self.assertIn("1 HTML files saved as images", log.getvalue())
        self.assertFalse(invalid.exists())
        self.assertEqual(valid.read_bytes(), self.front)
        with closing(open_manifest()) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM images WHERE path=?", (invalid.as_posix(),)).fetchone())
            entry = db.execute("SELECT reason FROM unavailable_images WHERE path=?", (invalid.as_posix(),)).fetchone()
            self.assertEqual(entry[0], "HTML page saved as an image")

    def test_tbr_entries_are_neither_downloaded_nor_cleaned_up(self):
        with closing(sqlite3.connect("cards.cdb")) as db, db:
            db.executescript("""
                CREATE TABLE texts (id INTEGER, name TEXT);
                INSERT INTO texts VALUES (77, 'TBR - Example'),
                                         (78, 'Example (Anime/TBR)'),
                                         (79, 'Example (Manga) - TBR'),
                                         (80, 'Nightbringer Dragon');
            """)
        card_path = Path("pics/77.jpg")
        crop_path = Path("pics/field/78.jpg")
        for path in (card_path, crop_path):
            path.write_bytes(b"<!DOCTYPE html><title>404</title>")
        with (
            patch("edopro_hd_downloader.card_identity.TBR_IDS", set()),
            patch("edopro_hd_downloader.web_access.downloader.make_request") as request,
            closing(open_manifest()) as db,
            redirect_stdout(StringIO()),
        ):
            refresh_tbr_ids()
            self.assertTrue(all(is_tbr_id(code) for code in (77, 78, 79)))
            self.assertFalse(is_tbr_id(80))
            cards = [DownloadCard(77, False, force=True), DownloadCard(78, True), DownloadCard(79, False)]
            self.assertEqual(list(download_batch(db, cards)), [DownloadResult(card, Outcome.TBR) for card in cards])
            request.assert_not_called()
            audit_pictures("auditpics")
            clean_crops("cleanexif")
            self.assertTrue(card_path.exists())
            self.assertTrue(crop_path.exists())
            self.assertEqual(db.execute("SELECT COUNT(*) FROM unavailable_images").fetchone()[0], 0)

    def test_rush_cards_are_excluded_by_format_and_ignis_id(self):
        records = [
            {"id": 77, "card_images": [{"id": 77}]},
            {"id": 81, "misc_info": [{"formats": ["Rush Duel"]}], "card_images": [{"id": 82}]},
            {"id": 160000001, "card_images": [{"id": 160000001}]},
        ]
        with patch("edopro_hd_downloader.card_identity.RUSH_IDS", set()):
            self.assertEqual(_get_ids_from_response(SimpleNamespace(json=lambda: {"data": records})), [77])
            with closing(open_manifest()) as db, patch("edopro_hd_downloader.web_access.downloader.make_request") as request:
                list(download_batch(db, [DownloadCard(82, False), DownloadCard(160000001, False)]))
                request.assert_not_called()
