from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import Mock, patch

import requests

from edopro_hd_downloader.commands import cmd_checkupdate


class CheckUpdateTest(unittest.TestCase):
    def check(self, installed, latest):
        response = Mock(status_code=200)
        response.json.return_value = {"tag_name": latest}
        with (
            patch.object(cmd_checkupdate, "DOWNLOADER_VERSION", installed),
            patch.object(cmd_checkupdate.requests, "get", return_value=response),
            redirect_stdout(StringIO()) as output,
        ):
            self.assertEqual(cmd_checkupdate.check_update("/checkupdate"), [])
        return output.getvalue()

    def test_update_compares_version_numbers(self):
        output = self.check("3.3.9", "v3.3.10")
        self.assertIn("An update is available.", output)
        self.assertIn("/releases/tag/v3.3.10", output)

    def test_equal_and_newer_running_builds(self):
        self.assertIn("You're up to date.", self.check("3.3.0", "3.3"))
        self.assertIn("newer than the latest published release", self.check("3.3.4", "3.3.0"))

    def test_unrecognized_version(self):
        self.assertIn("unrecognized release version", self.check("3.3.4", "next"))

    def test_connection_failure_returns_to_the_cli(self):
        with (
            patch.object(cmd_checkupdate.requests, "get", side_effect=requests.Timeout("request timed out")),
            redirect_stdout(StringIO()) as output,
        ):
            self.assertEqual(cmd_checkupdate.check_update("/checkupdate"), [])
        self.assertIn("Could not check for updates.", output.getvalue())
