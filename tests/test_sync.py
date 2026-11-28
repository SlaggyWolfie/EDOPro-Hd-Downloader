from contextlib import closing
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from edopro_hd_downloader.commands.cmd_art import select_variant
from edopro_hd_downloader.commands.typing import DownloadCard
from edopro_hd_downloader.sync import FOLLOWUP_DELAY, process_pending, update_catalogue
from edopro_hd_downloader.tracker import image_path, open_manifest
from edopro_hd_downloader.web_access.downloader import download_image
from edopro_hd_downloader.web_access.request_helper import DownloadPaused

CARD = DownloadCard(12381100, False)
URL = "https://images.ygoprodeck.com/images/cards/12381100.jpg"


def jpeg(color):
    output = BytesIO()
    Image.new("RGB", (8, 8), color).save(output, format="JPEG")
    return output.getvalue()


def response(status, data=b"", headers=None):
    return SimpleNamespace(status_code=status, content=data, headers=headers or {})


class SyncTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        directory = Path.cwd()
        os.chdir(temporary.name)
        self.addCleanup(os.chdir, directory)

    def test_legacy_import_recovers_corrupt_image_and_revalidates(self):
        Path("hd_cards_downloader_tracker").write_text(str(CARD.card_id), encoding="utf-8")
        path = image_path(CARD)
        path.parent.mkdir()
        path.write_bytes(b"old server error")
        valid = jpeg("blue")
        with closing(open_manifest()) as db, patch(
            "edopro_hd_downloader.web_access.downloader.make_request", side_effect=[
                response(200, valid, {"Last-Modified": "saved timestamp"}),
                response(304),
                response(200, b"new server error"),
            ]
        ) as request:
            with db:
                self.assertTrue(download_image(db, CARD))
            self.assertEqual(path.read_bytes(), valid)
            self.assertFalse(download_image(db, CARD, refresh=True))
            request.assert_called_with(URL, headers={"If-Modified-Since": "saved timestamp"}, image=True)
            self.assertFalse(download_image(db, CARD, refresh=True))
            self.assertIsNotNone(db.execute("SELECT reason FROM unavailable_images").fetchone())
            self.assertEqual(path.read_bytes(), valid)

    def test_catalogue_rename_queues_only_the_changed_card_and_retries(self):
        def catalogue(name):
            return [
                {"id": CARD.card_id, "name": name, "card_images": [{"id": CARD.card_id, "image_url": URL}]},
                {"id": 42, "name": "Unchanged", "card_images": [{"id": 42}]},
            ]

        values = [
            [{"database_version": "1"}], {"data": catalogue("Beta Name")},
            [{"database_version": "2"}], {"data": catalogue("Official Name")},
        ]
        path = image_path(CARD)
        path.parent.mkdir()
        path.write_bytes(jpeg("blue"))
        with closing(open_manifest()) as db, patch(
            "edopro_hd_downloader.sync.make_request", side_effect=[SimpleNamespace(json=lambda value=value: value) for value in values]
        ):
            now = 100000
            update_catalogue(db, now, check_now=True)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM pending").fetchone()[0], 0)
            update_catalogue(db, now, check_now=True)
            self.assertEqual([row["id"] for row in db.execute("SELECT id FROM pending")], [CARD.card_id])
            with patch("edopro_hd_downloader.web_access.downloader.make_request", side_effect=DownloadPaused):
                with self.assertRaises(DownloadPaused):
                    process_pending(db, now)
            self.assertEqual(db.execute("SELECT due FROM pending").fetchone()[0], now)
            with patch("edopro_hd_downloader.web_access.downloader.make_request", return_value=response(200, jpeg("red"))):
                process_pending(db, now)
                self.assertEqual(path.read_bytes(), jpeg("red"))
                self.assertEqual(db.execute("SELECT due FROM pending").fetchone()[0], now + FOLLOWUP_DELAY)
                process_pending(db, now + FOLLOWUP_DELAY)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM pending").fetchone()[0], 0)

    def test_selected_printing_survives_reopen_and_sync(self):
        image = Path("extended.jpg")
        image.write_bytes(jpeg("red"))
        Path("art_variants.json").write_text(json.dumps([{
            "set_code": "TEST-EN001", "region": "TCG-EN", "passcode": CARD.card_id, "source": str(image),
        }]), encoding="utf-8")
        with closing(open_manifest()) as db:
            select_variant(db, "TEST-EN001", "TCG-EN")
        with closing(open_manifest()) as db, patch("edopro_hd_downloader.web_access.downloader.make_request") as request:
            self.assertFalse(download_image(db, CARD, source=URL, refresh=True))
            request.assert_not_called()
            self.assertEqual(image_path(CARD).read_bytes(), image.read_bytes())


if __name__ == "__main__":
    unittest.main()
