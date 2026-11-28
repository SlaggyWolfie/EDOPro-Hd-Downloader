from time import monotonic, sleep

import requests

from constants import REQUEST_HEADERS

SESSION = requests.Session()
SESSION.headers.update(REQUEST_HEADERS)
LAST_REQUEST = {}


class DownloadPaused(Exception):
    """The server asked the client to stop sending requests."""


def make_request(url, params=None, *, headers=None, image=False):
    bucket = "image" if image else "api"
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
        detail = f" Retry-After: {retry_after}." if retry_after else ""
        raise DownloadPaused(f"Server returned HTTP {response.status_code}.{detail}")
    response.raise_for_status()
    if response.status_code not in (200, 304):
        raise requests.HTTPError(f"Unexpected HTTP {response.status_code} from {url}")
    return response
