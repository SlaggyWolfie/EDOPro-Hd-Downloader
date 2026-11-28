import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from commands.setup import setup_folders
from config import CONFIG_NAME, configure_working_directory
from tracker import open_manifest


class ConfigTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        self.root = Path(temporary.name).resolve()
        self.program = self.root / "launcher" / "edopro-hd-downloader.exe"
        self.program.parent.mkdir()
        self.config = self.program.with_name(CONFIG_NAME)
        self.invocation_directory = self.root / "launch-from-here"
        self.invocation_directory.mkdir()
        os.chdir(self.invocation_directory)

    def test_fresh_launch_separates_config_and_data(self):
        directory = configure_working_directory(self.program)
        self.assertEqual(directory, self.program.parent / "edopro-hd-downloader")
        self.assertEqual(Path.cwd(), directory)
        self.assertTrue(self.config.is_file())
        setup_folders()
        open_manifest().close()
        self.assertEqual(list(self.invocation_directory.iterdir()), [])
        self.assertTrue((directory / "pics" / "field").is_dir())
        self.assertTrue((directory / "hd_downloader.sqlite3").is_file())

    def test_existing_relative_or_absolute_directory_is_respected(self):
        for value, expected in (
            ("../custom data", self.root / "custom data"),
            ((self.root / "absolute data").as_posix(), self.root / "absolute data"),
        ):
            settings = f'working_directory = "{value}"\n'
            self.config.write_text(settings, encoding="utf-8")
            self.assertEqual(configure_working_directory(self.program), expected)
            self.assertEqual(Path.cwd(), expected)
            self.assertEqual(self.config.read_text(encoding="utf-8"), settings)

    def test_invalid_config_reports_location_without_changing_directory(self):
        self.config.write_text("working_directory = 42\n", encoding="utf-8")
        with self.assertRaises(ValueError) as error:
            configure_working_directory(self.program)
        self.assertIn(str(self.config), str(error.exception))
        self.assertEqual(Path.cwd(), self.invocation_directory)
