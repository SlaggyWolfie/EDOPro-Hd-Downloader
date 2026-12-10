from contextlib import closing
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from edopro_hd_downloader.commands.setup import setup_folders
from edopro_hd_downloader.commands.typing import DownloadCard
from edopro_hd_downloader.config import CONFIG_NAME, configure_working_directory, state_path, yugipedia_available
from edopro_hd_downloader.deckread import get_deck
from edopro_hd_downloader.tracker import open_manifest
from edopro_hd_downloader.web_access.downloader import download_image


class ConfigTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        self.enterContext(patch("edopro_hd_downloader.config.STATE_DIRECTORY", Path(".")))
        self.enterContext(patch("edopro_hd_downloader.config.ARTWORK_PRIORITY"))
        self.enterContext(patch("edopro_hd_downloader.config.LOCAL_ARTWORK_SOURCES"))
        self.enterContext(patch("edopro_hd_downloader.config.LOGGING_ENABLED", True))
        self.root = Path(temporary.name).resolve()
        self.program = self.root / "launcher" / "edopro-hd-downloader.exe"
        self.program.parent.mkdir()
        self.config = self.program.with_name(CONFIG_NAME)
        self.invocation_directory = self.root / "launch-from-here"
        self.invocation_directory.mkdir()
        os.chdir(self.invocation_directory)

    def test_default_keeps_images_and_decks_at_edopro_root(self):
        edopro = configure_working_directory(self.program)
        self.assertEqual(Path.cwd(), self.program.parent)
        self.assertEqual(edopro, self.program.parent)
        self.assertTrue(self.config.is_file())
        self.assertIn('[artwork_sources]', self.config.read_text(encoding="utf-8"))
        self.assertFalse(yugipedia_available())

        setup_folders()
        Path("deck").mkdir()
        Path("deck/sample.ydk").write_text("123\n", encoding="utf-8")
        Path("hd_cards_downloader_tracker").write_text("123\n", encoding="utf-8")
        self.assertEqual(get_deck("sample"), [DownloadCard(123, False)])

        image = BytesIO()
        Image.new("RGB", (8, 8)).save(image, format="JPEG")
        with closing(open_manifest()) as db:
            self.assertEqual(db.execute("SELECT path FROM images").fetchone()[0], "pics/123.jpg")
            with db, patch("edopro_hd_downloader.web_access.downloader.make_request") as request:
                request.return_value.status_code = 200
                request.return_value.headers = {}
                request.return_value.content = image.getvalue()
                for crop in (False, True):
                    self.assertTrue(download_image(db, DownloadCard(123, crop)))

        state = edopro / "edopro-hd-downloader"
        self.assertTrue((state / "hd_downloader.sqlite3").is_file())
        self.assertTrue((edopro / "pics" / "123.jpg").is_file())
        self.assertTrue((edopro / "pics" / "field" / "123.jpg").is_file())
        self.assertFalse((state / "pics").exists())
        self.assertEqual(list(self.invocation_directory.iterdir()), [])

    def test_deck_lookup_accepts_paths_outside_deck_folder(self):
        configure_working_directory(self.program)
        Path("incoming").mkdir()
        relative = Path("incoming/My Deck.ydk")
        relative.write_text("#main\n123\n123\n!side\n456\n", encoding="utf-8")
        expected = [DownloadCard(123, False), DownloadCard(456, False)]
        self.assertEqual(get_deck(str(relative)), expected)
        self.assertEqual(get_deck(str(relative.resolve())), expected)
        self.assertIsNone(get_deck(str(relative.with_name("Missing.ydk"))))

    def test_logging_defaults_to_enabled_and_accepts_explicit_false(self):
        from edopro_hd_downloader import config

        self.config.write_text('working_directory = "state"\n', encoding="utf-8")
        configure_working_directory(self.program)
        self.assertTrue(config.LOGGING_ENABLED)
        self.config.write_text('working_directory = "state"\nlogging_enabled = false\n', encoding="utf-8")
        configure_working_directory(self.program)
        self.assertFalse(config.LOGGING_ENABLED)

    def test_existing_config_preserves_relative_or_absolute_state_path(self):
        for value, expected in (
            ("../custom data", self.root / "custom data"),
            ((self.root / "absolute data").as_posix(), self.root / "absolute data"),
        ):
            settings = f'working_directory = "{value}"\n'
            self.config.write_text(settings, encoding="utf-8")
            self.assertEqual(configure_working_directory(self.program), self.program.parent)
            self.assertEqual(state_path("art_variants.json"), expected / "art_variants.json")
            self.assertEqual(self.config.read_text(encoding="utf-8"), settings)
            self.assertFalse(yugipedia_available())

    def test_legacy_config_migrates_provider_order_and_effective_preferences(self):
        import tomllib
        from edopro_hd_downloader import config

        self.config.write_text(
            '# Keep this note\nworking_directory = "state"\nartwork_sources = ["local"]\n'
            'yugipedia_enabled = true\n[artwork_priority]\nyugipedia_verified = true\n'
            'yugipedia = false\nygoprodeck = true\n[other]\nkeep = true\n',
            encoding="utf-8",
        )
        configure_working_directory(self.program)
        migrated = self.config.read_text(encoding="utf-8")
        settings = tomllib.loads(migrated)
        self.assertIn("# Keep this note", migrated)
        self.assertNotIn("yugipedia_enabled", settings)
        self.assertNotIn("artwork_priority", settings)
        self.assertEqual(settings["local_artwork_source_paths"], ["local"])
        self.assertEqual(settings["other"], {"keep": True})
        self.assertEqual(list(settings["artwork_sources"]),
                         ["yugipedia_verified", "yugipedia", "ygoprodeck", "local_artwork_sources"])
        self.assertTrue(config.artwork_provider_enabled("yugipedia_verified"))
        self.assertFalse(yugipedia_available())
        configure_working_directory(self.program)
        self.assertEqual(self.config.read_text(encoding="utf-8"), migrated)

    def test_migrates_intermediate_source_table(self):
        import tomllib

        self.config.write_text(
            'working_directory = "state"\nlocal_artwork_sources = ["local"]\n'
            '[artwork_sources]\nartsources = false\nyugipedia_verified = true\nyugipedia = false\n',
            encoding="utf-8",
        )
        configure_working_directory(self.program)
        settings = tomllib.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(settings["local_artwork_source_paths"], ["local"])
        self.assertEqual(list(settings["artwork_sources"].items()), [
            ("local_artwork_sources", False), ("yugipedia_verified", True), ("yugipedia", False),
            ("ygoprodeck", True),
        ])

    def test_config_can_target_an_existing_edopro_directory(self):
        self.config.write_text(
            'working_directory = "edopro-hd-downloader"\nedopro_directory = "../game"\n',
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "EDOPro directory does not exist"):
            configure_working_directory(self.program)
        game = self.root / "game"
        game.mkdir()
        self.assertEqual(configure_working_directory(self.program), game)
        self.assertEqual(Path.cwd(), game)

    def test_invalid_config_reports_location_without_changing_directory(self):
        self.config.write_text("working_directory = 42\n", encoding="utf-8")
        with self.assertRaises(ValueError) as error:
            configure_working_directory(self.program)
        self.assertIn(str(self.config), str(error.exception))
        self.assertEqual(Path.cwd(), self.invocation_directory)
