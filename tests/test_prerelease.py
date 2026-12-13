from contextlib import closing, redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from edopro_hd_downloader.commands.cmd_prerelease import download_prerelease
from edopro_hd_downloader.commands.typing import DownloadCard
from edopro_hd_downloader.prerelease import PrereleaseCard, prerelease_gallery, index_catalogue, match_record, match_source, read_prerelease_cards, resolve_prerelease_batch
from edopro_hd_downloader.sync import normalize
from edopro_hd_downloader.tracker import open_manifest
from edopro_hd_downloader.web_access.downloader import Outcome, download_batch

BASE = "https://images.ygoprodeck.com/images"
BETA = 101234001


def source(image_id, folder="cards"):
    return f"{BASE}/{folder}/{image_id}.jpg"


def card_record(card_id, name, *, beta=None, former=None, images=None, field=False):
    return normalize({
        "id": card_id, "name": name,
        "type": "Spell Card" if field else "Effect Monster",
        "race": "Field" if field else "Warrior",
        "misc_info": [{"beta_id": beta, "beta_name": former}],
        "card_images": [
            {"id": n, "image_url": source(n), "image_url_cropped": source(n, "cards_cropped")}
            for n in (images or [card_id])
        ],
    })


class PrereleaseTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict("edopro_hd_downloader.config.ARTWORK_PRIORITY",
                                     yugipedia=True, yugipedia_verified=True))
        fallback = patch("edopro_hd_downloader.web_access.downloader.install_yugipedia_fallback", return_value=None)
        fallback.start()
        resolver = patch("edopro_hd_downloader.prerelease.resolve_wiki_title", return_value=None)
        resolver.start()
        self.addCleanup(resolver.stop)
        self.addCleanup(fallback.stop)
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temporary.name)
        folder = Path("repositories/delta-bagooska")
        folder.mkdir(parents=True)
        data = [
            (BETA, 257, 0x21, 0, "Uses direct image ID"),
            (BETA + 1, 257, 0x80002, 0, "Uses explicit beta ID"),
            (BETA + 2, 258, 0x21, 0, "  Old   Name "),
            (BETA + 3, 257, 0x21, 0, "Ambiguous"),
            (BETA + 4, 257, 0x21, 13, "Same name as the base"),
            (BETA + 5, 257, 0x21, 0, "Unmatched"),
            (160000001, 768, 0x21, 0, "Rush"),
        ]
        with closing(sqlite3.connect(folder / "prerelease-test.cdb")) as db, db:
            db.execute("CREATE TABLE datas(id, ot, type, alias)")
            db.execute("CREATE TABLE texts(id, name)")
            db.executemany("INSERT INTO datas VALUES (?, ?, ?, ?)", (row[:4] for row in data))
            db.executemany("INSERT INTO texts VALUES (?, ?)", ((row[0], row[4]) for row in data))

    def test_resolver_prioritizes_ids_and_skips_ambiguous_or_base_art(self):
        local = read_prerelease_cards()
        self.assertEqual(len(local), 6)
        catalogue = [
            card_record(11, "Other name", images=[11, BETA]),
            card_record(12, "Another name", beta=BETA + 1, field=True),
            card_record(13, "Same name as the base"),
            card_record(14, "Released Name", former="old name"),
            card_record(15, "Ambiguous"),
            card_record(16, "Ambiguous"),
            card_record(17, "Uses explicit beta ID"),
        ]
        indexes = index_catalogue(catalogue)
        def source_for(card):
            return match_source(card, match_record(card, local[card.card_id], indexes))

        self.assertEqual(source_for(DownloadCard(BETA, False)), source(BETA))
        self.assertEqual(
            source_for(DownloadCard(BETA + 1, True)),
            source(12, "cards_cropped"),
        )
        self.assertEqual(source_for(DownloadCard(BETA + 2, False)), source(14))
        for offset in (3, 4, 5):
            self.assertIsNone(source_for(DownloadCard(BETA + offset, False)))
        self.assertEqual(download_prerelease(f"prerelease {BETA + 1}"), [
            DownloadCard(BETA + 1, False), DownloadCard(BETA + 1, True),
        ])

    def test_prerelease_gallery_uses_set_number_and_keeps_extended_art_distinct(self):
        old_name = "Temporary name"
        entries = {PrereleaseCard(old_name, False, 0, "IMPH")}
        cards = {101403048: entries, 101403148: entries}
        with closing(open_manifest()) as db, patch(
            "edopro_hd_downloader.prerelease.resolve_wiki_title", return_value="Localized name",
        ) as resolve:
            name, original = prerelease_gallery(db, DownloadCard(101403048, False), entries, cards, None)
            self.assertEqual(name, "Localized name")
            name, extended = prerelease_gallery(db, DownloadCard(101403148, False), entries, cards, None)
            self.assertEqual(name, "Localized name")
            self.assertEqual(extended["required_file"], original["excluded_file"])
            self.assertEqual([call.args[1] for call in resolve.call_args_list], ["IMPH-JP048"] * 2)

    def test_mapping_downloads_under_local_passcode_and_records_missing_ids(self):
        matched = DownloadCard(BETA + 2, False)
        missing = DownloadCard(BETA + 5, False)
        standard = DownloadCard(123, False)
        record = card_record(14, "Released Name", former="Old Name")
        with closing(open_manifest()) as db, db:
            db.execute("INSERT INTO catalogue VALUES (?, ?)", (record["id"], json.dumps(record)))
        with (
            closing(open_manifest()) as db,
            patch("edopro_hd_downloader.prerelease.update_catalogue"),
            redirect_stdout(StringIO()) as output,
        ):
            cards, sources = resolve_prerelease_batch(db, [matched, missing, standard])
            self.assertEqual(cards, [matched, standard])
            self.assertEqual(sources, {(matched.card_id, False): source(14)})
            self.assertIn(f"pics/{missing.card_id}.jpg - Unmatched", output.getvalue())
            self.assertIsNotNone(db.execute("SELECT reason FROM unavailable_images WHERE card_id=?", (missing.card_id,)).fetchone())
            jpg = BytesIO()
            Image.new("RGB", (12, 18), "blue").save(jpg, "JPEG")
            response = SimpleNamespace(status_code=200, content=jpg.getvalue(), headers={})
            with patch("edopro_hd_downloader.web_access.downloader.make_request", return_value=response) as request:
                self.assertEqual(list(download_batch(db, [matched], sources=sources))[0].outcome, Outcome.SAVED)
                request.assert_called_once_with(source(14), headers={}, image=True)
            self.assertTrue(Path(f"pics/{matched.card_id}.jpg").is_file())
            self.assertFalse(Path("pics/14.jpg").exists())

    def test_released_artwork_refreshes_existing_copies_without_recreating_purged_ones(self):
        Path("pics/field").mkdir(parents=True)
        released = card_record(12, "Released Name", beta=BETA + 1, field=True)
        released.update(ocg_date="2020-01-01", formats=["OCG"])
        with closing(open_manifest()) as db, db:
            db.execute("INSERT INTO catalogue VALUES (?, ?)", (released["id"], json.dumps(released)))
        old = Path(f"pics/{BETA + 1}.jpg")
        gone_crop = Path(f"pics/field/{BETA + 1}.jpg")
        old.write_bytes(b"old version")
        image = BytesIO()
        Image.new("RGB", (12, 18), "blue").save(image, "JPEG")
        Path("pics/12.jpg").write_bytes(image.getvalue())
        Path("pics/field/12.jpg").write_bytes(image.getvalue())
        with (
            closing(open_manifest()) as db,
            patch("edopro_hd_downloader.prerelease.update_catalogue"),
            redirect_stdout(StringIO()) as output,
        ):
            batch = [DownloadCard(BETA + 1, False), DownloadCard(BETA + 1, True)]
            self.assertEqual(resolve_prerelease_batch(db, batch), ([], {}))
            self.assertEqual(old.read_bytes(), image.getvalue())
            self.assertFalse(gone_crop.exists())
            self.assertIn(f"{old.as_posix()} - Released Name (ID {BETA + 1}) - refreshed from pics/12.jpg.", output.getvalue())
            self.assertIn("1 skipped because the released artwork is already present", output.getvalue())
            row = db.execute("SELECT url FROM images WHERE path=?", (old.as_posix(),)).fetchone()
            self.assertEqual(row["url"], "pics/12.jpg")
            self.assertEqual(resolve_prerelease_batch(db, batch), ([], {}))
            self.assertIn("0 refreshed, 1 unchanged, 0 failed", output.getvalue())

    def test_missing_released_artwork_keeps_the_prerelease_download_eligible(self):
        record = card_record(12, "Released Name", beta=BETA + 1, field=True)
        record.update(ocg_date="2020-01-01", formats=["OCG"])
        card = DownloadCard(BETA + 1, False)
        with closing(open_manifest()) as db, db:
            db.execute("INSERT INTO catalogue VALUES (?, ?)", (record["id"], json.dumps(record)))
        with closing(open_manifest()) as db, patch("edopro_hd_downloader.prerelease.update_catalogue"):
            self.assertEqual(resolve_prerelease_batch(db, [card]), ([card], {(card.card_id, False): source(12)}))
