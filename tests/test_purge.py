from contextlib import closing, redirect_stdout
from io import BytesIO, StringIO
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from edopro_hd_downloader.commands.cmd_purge import purge
from edopro_hd_downloader.commands.typing import DownloadCard
from edopro_hd_downloader.sync import normalize
from edopro_hd_downloader.tracker import RETIRED_REASON, open_manifest
from edopro_hd_downloader.web_access.downloader import Outcome, download_batch


def card_record(current, beta, *, field=False, release="2020-01-01", formats=None):
    return normalize({
        "id": current,
        "name": f"Card {current}",
        "type": "Spell Card" if field else "Effect Monster",
        "race": "Field" if field else "Warrior",
        "card_images": [{"id": current}],
        "misc_info": [{"beta_id": beta, "ocg_date": release, "formats": formats or ["OCG"]}],
    })


class PurgeTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(directory.name)
        Path("pics/field").mkdir(parents=True)
        Path("deck").mkdir()
        Path("expansions").mkdir()
        data = BytesIO()
        Image.new("RGB", (12, 18), "green").save(data, "JPEG")
        self.picture = data.getvalue()

    def test_purge_removes_stock_and_known_obsolete_images_but_keeps_custom(self):
        stock, custom = 100101001, 100101002
        Path(f"pics/{stock}.jpg").write_bytes(self.picture)
        Path(f"pics/{custom}.jpg").write_bytes(self.picture + b"custom")
        ygo, wiki = stock + 2, stock + 3
        for other in (ygo, wiki):
            Path(f"pics/{other}.jpg").write_bytes(self.picture)
        ordinary_stock = Path("pics/99.jpg")
        ordinary_stock.write_bytes(self.picture)
        for official in (11, 12, 13, 14):
            Path(f"pics/{official}.jpg").write_bytes(self.picture)
        with closing(open_manifest()) as db, db:
            for card in (card_record(11, stock), card_record(12, custom), card_record(13, ygo), card_record(14, wiki)):
                db.execute("INSERT INTO catalogue VALUES (?, ?)", (card["id"], json.dumps(card)))
            db.executemany(
                "INSERT INTO images (path, url, digest) VALUES (?, ?, ?)",
                ((f"pics/{code}.jpg", url, sha256(self.picture).hexdigest()) for code, url in (
                    (ygo, "https://images.ygoprodeck.com/images/cards/13.jpg"),
                    (wiki, "https://img.yugipedia.com/a/ab/Example.jpg"),
                )),
            )
        with (
            patch("edopro_hd_downloader.commands.cmd_purge.update_catalogue"),
            patch("edopro_hd_downloader.commands.cmd_purge.find_card_scan", return_value=None),
            patch("edopro_hd_downloader.commands.cmd_purge.make_request", side_effect=lambda url, **_: SimpleNamespace(
                content=self.picture if url.endswith((f"/{stock}.jpg", f"/{custom}.jpg", "/99.jpg")) else b"unrelated",
            )) as request,
            redirect_stdout(StringIO()) as log,
        ):
            purge("/purge")
            self.assertTrue(ordinary_stock.is_file())
            self.assertNotIn("other stock EDOPro image files", log.getvalue())
            self.assertFalse(any(call.args[0].endswith("/99.jpg") for call in request.call_args_list))
            purge("/purgeheavy preview", heavy=True)
            self.assertIn("EDOPro source, replacement pics/11.jpg", log.getvalue())
            self.assertIn("custom or unverified source. Skipped.", log.getvalue())
            self.assertIn("YGOPRODeck source, replacement pics/13.jpg", log.getvalue())
            self.assertIn("Yugipedia source, replacement pics/14.jpg", log.getvalue())
            self.assertIn("Would remove 1 other stock EDOPro image files.", log.getvalue())
            self.assertIn("Checking local image hashes", log.getvalue())
            self.assertIn("Caching stock EDOPro hashes", log.getvalue())
            self.assertIn("Checking artwork sources", log.getvalue())
            self.assertTrue(ordinary_stock.is_file())
            purge("/purgeheavy", heavy=True)
            custom_url = f"https://pics.projectignis.org:2096/pics/{custom}.jpg"
            self.assertEqual(sum(call.args[0] == custom_url for call in request.call_args_list), 1)
        self.assertFalse(Path(f"pics/{stock}.jpg").exists())
        self.assertTrue(Path(f"pics/{custom}.jpg").exists())
        self.assertFalse(any(Path(f"pics/{code}.jpg").exists() for code in (99, ygo, wiki)))
        with closing(open_manifest()) as db:
            self.assertIsNone(db.execute(
                "SELECT 1 FROM unavailable_images WHERE path = 'pics/99.jpg'"
            ).fetchone())
            self.assertEqual(db.execute("SELECT COUNT(*) FROM purge_stock_hashes").fetchone()[0], 3)

    def test_preview_and_purge_preserve_protected_or_unresolved_files(self):
        first = 100101001
        cards = [
            card_record(11, first, field=True),
            card_record(12, first + 1),  # Referenced by an existing deck.
            card_record(13, first + 2),  # Installed as a special-format version.
            card_record(14, first + 3),  # Still referenced as an image ID.
            card_record(15, first + 4, release="2099-01-01"),
            card_record(16, first + 5, formats=["Anime"]),
            card_record(17, first + 6),  # Replacement is invalid.
            card_record(18, first + 7),  # Referenced by a local alias.
        ]
        cards[0]["images"].append({"id": first + 3})
        for index, card in enumerate(cards):
            Path(f"pics/{first + index}.jpg").write_bytes(self.picture)
            replacement = self.picture if index != 6 else b"<html>404</html>"
            Path(f"pics/{card['id']}.jpg").write_bytes(replacement)
        Path(f"pics/field/{first}.jpg").write_bytes(self.picture)
        Path("deck/legacy.ydk").write_text(f"{first + 1}\n", encoding="utf-8")
        with closing(sqlite3.connect("expansions/test.cdb")) as cdb, cdb:
            cdb.execute("CREATE TABLE datas (id INTEGER, alias INTEGER, ot INTEGER)")
            cdb.executemany("INSERT INTO datas VALUES (?, ?, ?)", [(first + 2, 0, 4), (500, first + 7, 0)])
        with closing(open_manifest()) as db, db:
            db.executemany(
                "INSERT INTO catalogue VALUES (?, ?)",
                ((card["id"], json.dumps(card)) for card in cards),
            )
            db.execute(
                "INSERT INTO images (path, url, digest) VALUES (?, ?, ?)",
                (f"pics/{first}.jpg", "https://pics.projectignis.org:2096/pics/example.jpg",
                 sha256(self.picture).hexdigest()),
            )
        with (
            patch("edopro_hd_downloader.commands.cmd_purge.update_catalogue"),
            patch("edopro_hd_downloader.commands.cmd_purge.make_request",
                  return_value=SimpleNamespace(content=b"unrelated")),
            patch("edopro_hd_downloader.commands.cmd_purge.find_card_scan", return_value=None),
            redirect_stdout(StringIO()) as log,
        ):
            purge("/purge preview")
            self.assertIn("Would remove 1 obsolete prerelease image files.", log.getvalue())
            self.assertTrue(Path(f"pics/{first}.jpg").is_file())
            purge("/purge")
        self.assertFalse(Path(f"pics/{first}.jpg").exists())
        self.assertTrue(Path("pics/11.jpg").is_file())
        self.assertTrue(Path(f"pics/field/{first}.jpg").is_file())
        self.assertTrue(all(Path(f"pics/{first + i}.jpg").is_file() for i in range(1, len(cards))))
        with closing(open_manifest()) as db, patch("edopro_hd_downloader.web_access.downloader.make_request") as request:
            self.assertIsNone(db.execute("SELECT path FROM images").fetchone())
            self.assertTrue(db.execute("SELECT reason FROM unavailable_images").fetchone()[0].startswith(RETIRED_REASON))
            self.assertEqual(list(download_batch(db, [DownloadCard(first, False)]))[0].outcome, Outcome.RETIRED)
            request.assert_not_called()
