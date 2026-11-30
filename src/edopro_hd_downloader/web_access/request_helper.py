from collections import deque
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from threading import Lock, local
from time import monotonic, sleep

import requests

from edopro_hd_downloader.constants import REQUEST_HEADERS

THREAD = local()
GATES = {"image": Lock(), "api": Lock()}
LAST_REQUEST = {}
API_STARTS = deque(maxlen=20)
PAUSED_UNTIL = {}


class DownloadPaused(Exception):
    """The server asked the client to stop sending requests."""


def session():
    if not hasattr(THREAD, "session"):
        THREAD.session = requests.Session()
        THREAD.session.headers.update(REQUEST_HEADERS)
    return THREAD.session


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


def wait_for_request_slot(image):
    bucket = "image" if image else "api"
    interval = 1 if image else 1 / API_STARTS.maxlen
    while True:
        with GATES[bucket]:
            now = monotonic()
            remaining = PAUSED_UNTIL.get(bucket, 0) - now
            if remaining > 0:
                raise DownloadPaused(f"Try again in {int(remaining) + 1} seconds.")
            wait = LAST_REQUEST.get(bucket, float("-inf")) + interval - now
            if not image and len(API_STARTS) == API_STARTS.maxlen:
                wait = max(wait, API_STARTS[0] + 1 - now)
            if wait <= 0:
                LAST_REQUEST[bucket] = now
                if not image:
                    API_STARTS.append(now)
                return bucket
        sleep(wait)


def make_request(url, params=None, *, headers=None, image=False):
    client = session()
    bucket = wait_for_request_slot(image)
    # Check the status as soon as headers arrive, even if a body is slow.
    with client.get(
        url, params=params, headers=headers, timeout=(5, 30), allow_redirects=False, stream=True
    ) as response:
        if response.status_code in (403, 429) or (
            response.status_code == 503 and "Retry-After" in response.headers
        ):
            delay = retry_delay(response.headers.get("Retry-After"))
            with GATES[bucket]:
                PAUSED_UNTIL[bucket] = max(PAUSED_UNTIL.get(bucket, 0), monotonic() + delay)
            raise DownloadPaused(f"Server returned HTTP {response.status_code}. Retry in {int(delay)} seconds.")
        if not image and response.status_code == 400:
            # The API uses JSON HTTP 400 responses for catalogue misses.
            _ = response.content
        response.raise_for_status()
        if response.status_code not in (200, 304):
            raise requests.HTTPError(f"Unexpected HTTP {response.status_code} from {url}")
        _ = response.content
        return response
