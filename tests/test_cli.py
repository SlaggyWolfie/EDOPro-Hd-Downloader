from contextlib import closing, redirect_stdout
from io import StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edopro_hd_downloader.commands.typing import DownloadCard
from edopro_hd_downloader.main import main
from edopro_hd_downloader.tracker import open_manifest
from edopro_hd_downloader.web_access.downloader import DownloadResult, Outcome
from edopro_hd_downloader.web_access.request_helper import DownloadPaused


class CliTest(unittest.TestCase):
    def run_cli(self, *commands, paused=False):
        events = []

        def sync(command):
            events.append(command)
            with closing(open_manifest()) as db, db:
                db.execute("INSERT INTO settings VALUES ('catalogue_version', '1')")

        def download(db, cards, *, sources):
            if cards:
                events.append(tuple(cards))
                if paused:
                    raise DownloadPaused("test cooldown")
            for card in cards:
                yield DownloadResult(card, Outcome.SAVED)

        def altarts(command):
            events.append(command)
            return [DownloadCard(11, False)]

        def prerelease(command):
            events.append(command)
            return [DownloadCard(12, False)]

        previous = Path.cwd()
        output = StringIO()
        with TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                with (
                    patch("builtins.input", side_effect=[*commands, "/exit"]),
                    patch("edopro_hd_downloader.commands.cmd_all.run_sync", side_effect=sync),
                    patch("edopro_hd_downloader.commands.cmd_all.get_all_cards", return_value=[10]),
                    patch("edopro_hd_downloader.commands.cmd_all.get_all_fields", return_value=[20]),
                    patch("edopro_hd_downloader.commands.cmd_all.run_altarts", side_effect=altarts),
                    patch("edopro_hd_downloader.commands.cmd_all.download_prerelease", side_effect=prerelease),
                    patch("edopro_hd_downloader.main.download_batch", side_effect=download),
                    redirect_stdout(output),
                    self.assertRaises(SystemExit) as exit_error,
                ):
                    main()
                self.assertEqual(exit_error.exception.code, 0)
            finally:
                os.chdir(previous)
        return events, output.getvalue()

    def test_all_stages_and_bulk_only(self):
        base = (DownloadCard(10, False), DownloadCard(20, True))
        alternate = (DownloadCard(11, False),)
        prerelease = (DownloadCard(12, False),)
        events, output = self.run_cli("/allbase", "/all", "/allnoprerelease")
        self.assertEqual(events, [
            base, "/sync", base, "/prerelease", prerelease, "/altarts", alternate,
            base, "/altarts", alternate,
        ])
        self.assertIn("Download batch finished: 2/2 handled", output)
        self.assertIn("2 new images saved", output)

    def test_force_all_and_pause(self):
        base = (DownloadCard(10, False, True), DownloadCard(20, True, True))
        alternate = (DownloadCard(11, False, True),)
        events, _ = self.run_cli("/force /all")
        self.assertEqual(events, ["/sync", base, "/prerelease", (DownloadCard(12, False, True),), "/altarts", alternate])
        events, output = self.run_cli("/all", paused=True)
        self.assertEqual(events, ["/sync", (DownloadCard(10, False), DownloadCard(20, True))])
        self.assertIn("Download paused.", output)
        self.assertIn("Download batch stopped: 0/2 handled", output)

    def test_help_aliases_print_the_same_manual(self):
        _, help_output = self.run_cli("/help")
        for alias in ("/man", "/manual"):
            self.assertEqual(self.run_cli(alias)[1], help_output)
        for command in ("/allbase", "/allnoprerelease", "/prerelease", "/sync", "/altarts", "/art use", "/cleanexif", "/checkupdate"):
            self.assertIn(command, help_output)
