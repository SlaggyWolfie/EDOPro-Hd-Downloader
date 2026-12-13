"""Reuse artwork transfers within one command without keeping an image library."""

from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from pathlib import Path
from tempfile import TemporaryDirectory

import requests


_current = ContextVar("scan_cache", default=None)


@contextmanager
def scan_session():
    with ExitStack() as cleanup:
        directory = None

        def cache_directory():
            nonlocal directory
            if directory is None:
                directory = Path(cleanup.enter_context(TemporaryDirectory(prefix="edopro-scans-")))
            return directory

        token = _current.set((cache_directory, {}))
        try:
            yield
        finally:
            _current.reset(token)


def scan_bytes(url, request, **kwargs):
    state = _current.get()
    if state is None:
        return request(url, image=True, **kwargs).content

    make_directory, entries = state
    if url in entries:
        cached = entries[url]
        if isinstance(cached, requests.Response):
            raise requests.HTTPError(f"Image returned HTTP {cached.status_code}: {url}", response=cached)
        return cached.read_bytes()

    try:
        data = request(url, image=True, **kwargs).content
    except requests.HTTPError as error:
        if error.response is not None and error.response.status_code in (404, 410):
            entries[url] = error.response
        raise
    try:
        path = make_directory() / str(len(entries))
        path.write_bytes(data)
        entries[url] = path
    except OSError:
        # A temporary cache failure should not prevent installing a valid scan.
        pass
    return data
