from contextlib import contextmanager, redirect_stderr, redirect_stdout
from contextvars import ContextVar
from pathlib import Path
import sys
from threading import Lock

from edopro_hd_downloader import config


_log = ContextVar("session_log", default=None)


class Transcript:
    def __init__(self, file):
        self.file = file
        self.lock = Lock()
        self.failed = False

    def write(self, text):
        with self.lock:
            if not self.failed:
                try:
                    self.file.write(text)
                except OSError as error:
                    self.failed = True
                    print(f"Session logging stopped: {error}", file=terminal_stream(sys.stderr))


class LoggedStream:
    def __init__(self, terminal, transcript):
        self.terminal = terminal
        self.transcript = transcript

    def write(self, text):
        result = self.terminal.write(text)
        self.transcript.write(text)
        return result

    def __getattr__(self, name):
        return getattr(self.terminal, name)


def terminal_stream(stream):
    return stream.terminal if isinstance(stream, LoggedStream) else stream


def log_input(text):
    if (transcript := _log.get()) is not None:
        transcript.write(text + "\n")


def logging_active():
    return _log.get() is not None


@contextmanager
def session_log(started):
    if not config.LOGGING_ENABLED:
        yield
        return
    name = Path(sys.executable).stem if getattr(sys, "frozen", False) else "edopro-hd-downloader"
    stamp = started.strftime("%Y-%m-%d_%H-%M-%S-%f")
    directory = config.state_path("logs")
    path = directory / f"{name}-log-{stamp}.txt"
    try:
        directory.mkdir(parents=True, exist_ok=True)
        file = path.open("x", encoding="utf-8", errors="backslashreplace", buffering=1)
    except OSError as error:
        print(f"Could not open session log: {error}", file=sys.stderr)
        yield
        return
    with file:
        transcript = Transcript(file)
        token = _log.set(transcript)
        try:
            with redirect_stdout(LoggedStream(sys.stdout, transcript)), redirect_stderr(LoggedStream(sys.stderr, transcript)):
                log_input(f"Session started {started.isoformat(timespec='seconds')}")
                yield
        finally:
            _log.reset(token)
