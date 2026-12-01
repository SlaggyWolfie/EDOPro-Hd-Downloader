from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edopro_hd_downloader.commands.cmd_altarts import local_aliases, missing_alternates, picture_ids
from edopro_hd_downloader.extended_art import local_variants
from edopro_hd_downloader.sync import normalize
from edopro_hd_downloader.tracker import open_manifest


class AlternateArtTest(unittest.TestCase):
    def test_empty_pics_discovers_cdb_and_catalogue_families(self):
        previous = Path.cwd()
        with TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                Path("pics").mkdir()
                with closing(sqlite3.connect("cards.cdb")) as cards:
                    cards.executescript("""
                        CREATE TABLE datas (id INTEGER, alias INTEGER, ot INTEGER);
                        CREATE TABLE texts (id INTEGER, name TEXT);
                        INSERT INTO datas VALUES (100, 0, 3), (101, 100, 3);
                        INSERT INTO texts VALUES (100, 'Example'), (101, 'Example');
                    """)
                with closing(open_manifest()) as db, db:
                    for code, image_ids in ((100, [100]), (200, [200, 201]), (300, [300])):
                        record = {"id": code, "name": str(code), "images": [{"id": image} for image in image_ids]}
                        db.execute("INSERT INTO catalogue VALUES (?, ?)", (code, json.dumps(record)))
                    with patch("edopro_hd_downloader.commands.cmd_altarts.lookup_unknown",
                               side_effect=lambda db, ids, names: ({}, set())):
                        aliases = local_aliases()
                        downloads, unmatched = missing_alternates(db, None, set(), aliases)
                        self.assertEqual(unmatched, {101})
                        self.assertEqual([card.card_id for card in downloads], [100, 200, 201])
                        downloads, unmatched = missing_alternates(db, {100}, set(), aliases)
                        self.assertEqual(unmatched, {101})
                        self.assertEqual([card.card_id for card in downloads], [100])
                self.assertEqual(local_variants(set(), None), {101: "Example"})
                self.assertEqual(local_variants(set(), {100}), {101: "Example"})
                self.assertEqual(local_variants(set(), {200}), {})
            finally:
                os.chdir(previous)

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
