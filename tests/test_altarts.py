from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edopro_hd_downloader.commands.cmd_altarts import local_aliases, missing_alternates, picture_ids
from edopro_hd_downloader.sync import normalize
from edopro_hd_downloader.tracker import open_manifest


class AlternateArtTest(unittest.TestCase):
    def test_missing_siblings_aliases_and_exact_lookup_cache(self):
        with TemporaryDirectory() as directory:
            previous = Path.cwd()
            self.addCleanup(os.chdir, previous)
            os.chdir(directory)
            try:
                Path("pics").mkdir()
                Path("pics/101.png").touch()
                Path("pics/500.jpg").touch()
                Path("expansions").mkdir()
                with closing(sqlite3.connect("expansions/cards.cdb")) as cards:
                    cards.executescript("CREATE TABLE datas (id INTEGER, alias INTEGER); INSERT INTO datas VALUES (101, 100), (103, 100);")
                aliases = local_aliases()
                self.assertEqual(aliases, {101: 100, 103: 100})
                with closing(open_manifest()) as db:
                    record = normalize({
                        "id": 100, "name": "Example",
                        "card_images": [{"id": 100}, {"id": 101}, {"id": 102}],
                    })
                    with db:
                        db.execute("INSERT INTO catalogue VALUES (?, ?)", (100, json.dumps(record)))
                        db.execute("INSERT INTO settings VALUES ('catalogue_version', '1')")
                    with patch("edopro_hd_downloader.commands.cmd_altarts.fetch_cards", return_value=[
                        {"id": 500, "name": "Another", "card_images": [{"id": 500}, {"id": 501}]},
                    ]) as lookup:
                        installed = picture_ids()
                        for _ in range(2):
                            downloads, unmatched = missing_alternates(db, installed, installed, aliases)
                            self.assertEqual(unmatched, {103})
                            self.assertEqual([card.card_id for card in downloads], [100, 102, 501])
                        lookup.assert_called_once_with({"id": "103,500"})
            finally:
                os.chdir(previous)
