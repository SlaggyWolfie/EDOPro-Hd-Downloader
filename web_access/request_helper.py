from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from time import monotonic, sleep

import requests

from constants import REQUEST_HEADERS

SESSION = requests.Session()
SESSION.headers.update(REQUEST_HEADERS)
LAST_REQUEST = {}
PAUSED_UNTIL = {}


class DownloadPaused(Exception):
    """The server asked the client to stop sending requests."""


def retry_delay(value):
    if value:
        try:
            return max(0, int(value))
        except ValueError:
            try:
                timestamp = parsedate_to_datetime(value)
                return max(0, timestamp.timestamp() - datetime.now(timezone.utc).timestamp())
            except (ValueError, TypeError, OverflowError):
                pass
    return 3600


def make_request(url, params=None, *, headers=None, image=False):
    bucket = "image" if image else "api"
    remaining = PAUSED_UNTIL.get(bucket, 0) - monotonic()
    if remaining > 0:
        raise DownloadPaused(f"Try again in {int(remaining) + 1} seconds.")
    interval = 1 if image else 0.1
    sleep(max(0, LAST_REQUEST.get(bucket, 0) + interval - monotonic()))
    LAST_REQUEST[bucket] = monotonic()
    response = SESSION.get(
        url, params=params, headers=headers, timeout=(5, 30), allow_redirects=False
    )
    if response.status_code in (403, 429) or (
        response.status_code == 503 and "Retry-After" in response.headers
    ):
        retry_after = response.headers.get("Retry-After")
        delay = retry_delay(retry_after)
        PAUSED_UNTIL[bucket] = monotonic() + delay
        raise DownloadPaused(f"Server returned HTTP {response.status_code}. Retry in {int(delay)} seconds.")
    response.raise_for_status()
    if response.status_code not in (200, 304):
        raise requests.HTTPError(f"Unexpected HTTP {response.status_code} from {url}")
    return response
