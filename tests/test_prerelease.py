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
from edopro_hd_downloader.prerelease import index_catalogue, match_source, read_prerelease_cards, resolve_prerelease_batch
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
        self.assertEqual(match_source(DownloadCard(BETA, False), local[BETA], indexes), source(BETA))
        self.assertEqual(
            match_source(DownloadCard(BETA + 1, True), local[BETA + 1], indexes),
            source(12, "cards_cropped"),
        )
        self.assertEqual(match_source(DownloadCard(BETA + 2, False), local[BETA + 2], indexes), source(14))
        for offset in (3, 4, 5):
            self.assertIsNone(match_source(DownloadCard(BETA + offset, False), local[BETA + offset], indexes))
        self.assertEqual(download_prerelease(f"/prerelease {BETA + 1}"), [
            DownloadCard(BETA + 1, False), DownloadCard(BETA + 1, True),
        ])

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
