from collections import deque
from contextlib import closing
from io import BytesIO
import sqlite3
from threading import Barrier
import unittest
from unittest.mock import Mock, patch

import requests

from edopro_hd_downloader.commands.cmd_altarts import fetch_cards, lookup_unknown
from edopro_hd_downloader.web_access import request_helper


class CardLookupResponseTest(unittest.TestCase):
    def test_streamed_no_match_body_is_available_after_http_error(self):
        response = requests.Response()
        response.status_code = 400
        response.url = "https://db.ygoprodeck.com/api/v7/cardinfo.php"
        response.raw = BytesIO(b'{"error":"No card matching your query was found in the database."}')
        session = Mock()
        session.get.return_value = response
        with patch("edopro_hd_downloader.web_access.request_helper.session", return_value=session):
            self.assertEqual(fetch_cards({"id": "999999999"}), [])

    def test_unexpected_error_body_keeps_the_http_error(self):
        response = requests.Response()
        response.status_code = 400
        response.url = "https://db.ygoprodeck.com/api/v7/cardinfo.php"
        response.raw = BytesIO(b"<html>Bad Request</html>")
        session = Mock()
        session.get.return_value = response
        with patch("edopro_hd_downloader.web_access.request_helper.session", return_value=session):
            with self.assertRaises(requests.HTTPError):
                fetch_cards({"id": "999999999"})

    def test_temporary_batch_failure_does_not_cache_misses_or_stop_scan(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.row_factory = sqlite3.Row
            db.executescript("""
                CREATE TABLE settings (key TEXT, value TEXT);
                INSERT INTO settings VALUES ('catalogue_version', '1');
                CREATE TABLE art_lookups (id INTEGER, version TEXT, record TEXT);
            """)
            workers = Barrier(2)

            def fetch(params):
                workers.wait(timeout=3)
                if params["id"] != "51":
                    raise ValueError("empty body")
                return []

            with patch("edopro_hd_downloader.commands.cmd_altarts.fetch_cards", side_effect=fetch):
                recovered, deferred = lookup_unknown(db, set(range(1, 52)), {})
            self.assertEqual(recovered, {})
            self.assertEqual(deferred, set(range(1, 51)))
            self.assertEqual([row["id"] for row in db.execute("SELECT id FROM art_lookups")], [51])

    def test_api_gate_limits_rolling_starts_separately_from_images(self):
        now = 0.0

        def sleep(delay):
            nonlocal now
            now += delay

        with (
            patch.object(request_helper, "API_STARTS", deque(maxlen=20)),
            patch.object(request_helper, "LAST_REQUEST", {}),
            patch.object(request_helper, "PAUSED_UNTIL", {}),
            patch.object(request_helper, "monotonic", side_effect=lambda: now),
            patch.object(request_helper, "sleep", side_effect=sleep),
        ):
            starts = []
            for _ in range(41):
                request_helper.wait_for_request_slot(image=False)
                starts.append(now)
            self.assertAlmostEqual(starts[1] - starts[0], 0.05)
            self.assertTrue(all(b - a >= 1 - 1e-12 for a, b in zip(starts, starts[20:])))
            request_helper.wait_for_request_slot(image=True)
            first_image = now
            request_helper.wait_for_request_slot(image=True)
            self.assertAlmostEqual(now - first_image, 1)
