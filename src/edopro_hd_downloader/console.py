from contextlib import contextmanager
from contextvars import ContextVar
from itertools import cycle
from shutil import get_terminal_size
import sys
from threading import Event, Thread


class Console:
    def __init__(self):
        self.silent = False
        self.group = None
        self.activity = None

    def write(self, message, *, group=None):
        if group and group != self.group:
            print()
        print(message, flush=True)
        self.group = group


_current = ContextVar("command_console", default=None)


@contextmanager
def command_console():
    token = _current.set(Console())
    try:
        yield
    finally:
        _current.reset(token)


def enable_silent():
    console = _current.get()
    if console is not None:
        console.silent = True


def is_silent():
    console = _current.get()
    return console is not None and console.silent


def write(message, *, group=None):
    console = _current.get()
    if console is None:
        print(message, flush=True)
    else:
        console.write(message, group=group)


def activity(message):
    console = _current.get()
    if console is not None:
        console.activity = message.rstrip(".")
    write(message, group="activity")
    if console is not None:
        console.group = None


def detail(message):
    if not is_silent():
        write(message, group="image detail")


def activity_label(default):
    console = _current.get()
    return (console.activity or default) if console is not None else default


@contextmanager
def spinner(status):
    stream = sys.stdout
    if not stream.isatty():
        yield
        return

    stop = Event()
    width = 0

    def animate():
        nonlocal width
        for frame in cycle("|/-\\"):
            limit = max(1, get_terminal_size().columns - 1)
            line = f"{frame} {status()}"[:limit]
            stream.write("\r" + line.ljust(min(width, limit)))
            stream.flush()
            width = len(line)
            if stop.wait(0.12):
                break

    worker = Thread(target=animate, daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join()
        stream.write("\r" + " " * width + "\r")
        stream.flush()
