from collections import Counter
from contextlib import contextmanager, redirect_stdout
from contextvars import ContextVar
from itertools import cycle
from shutil import get_terminal_size
import sys
from threading import Event, Lock, Thread
from time import monotonic


from edopro_hd_downloader.session_log import terminal_stream


class Console:
    def __init__(self):
        self.silent = False
        self.group = None
        self.activity = None
        self.step = None
        self.timings = Counter()
        self.measured_total = 0.0

    def write(self, message, *, group=None):
        if group and group != self.group:
            print()
        print(message, flush=True)
        self.group = group


_current = ContextVar("command_console", default=None)


def format_elapsed(seconds):
    minutes, tenths = divmod(round(seconds * 10), 600)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {tenths / 10:04.1f}s"
    if minutes:
        return f"{minutes}m {tenths / 10:04.1f}s"
    return f"{tenths / 10:.1f}s"


@contextmanager
def command_console(command=None, *, report_timings=False):
    console = Console()
    token = _current.set(console)
    start = monotonic()

    def status():
        return console.step or console.activity or f"Running {command}"

    try:
        if command:
            with spinner(status):
                yield
        else:
            yield
    finally:
        _current.reset(token)
        if command:
            if report_timings and console.timings:
                breakdown = ", ".join(f"{name} {format_elapsed(duration)}" for name, duration in console.timings.most_common())
                print(f"Time by step: {breakdown}.", flush=True)
            print(f"{command} elapsed time: {format_elapsed(monotonic() - start)}.", flush=True)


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


def activity(message, *, live=None):
    console = _current.get()
    if console is not None:
        console.activity = live or message.rstrip(".")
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
def measure_step(name):
    console = _current.get()
    if console is None:
        yield
        return
    start = monotonic()
    nested_before = console.measured_total
    try:
        yield
    finally:
        exclusive = max(0, monotonic() - start - (console.measured_total - nested_before))
        console.timings[name] += exclusive
        console.measured_total += exclusive


@contextmanager
def work_step(label):
    console = _current.get()
    if console is None:
        yield
        return
    previous = console.step
    console.step = label
    try:
        yield
    finally:
        console.step = previous


def live_step(default):
    console = _current.get()
    return lambda: (console.step if console else None) or default


class StatusLine:
    def __init__(self, stream, status):
        self.stream = stream
        self.terminal = terminal_stream(stream)
        self.status = status
        self.lock = Lock()
        self.width = 0
        self.at_line_start = True
        self.last_output = monotonic()
        self.stop = Event()
        self.worker = Thread(target=self.animate, daemon=True)

    def isatty(self):
        return True

    def clear(self):
        if self.width:
            self.terminal.write("\r" + " " * self.width + "\r")
            self.width = 0

    def write(self, text):
        with self.lock:
            if text:
                self.clear()
                self.at_line_start = text.endswith("\n")
                self.last_output = monotonic()
            return self.stream.write(text)

    def flush(self):
        with self.lock:
            self.stream.flush()

    def animate(self):
        for frame in cycle("|/-\\"):
            if self.stop.wait(0.12):
                break
            with self.lock:
                if not self.at_line_start or monotonic() - self.last_output < 0.3:
                    continue
                limit = max(1, get_terminal_size().columns - 1)
                label, separator, elapsed = self.status().rpartition("  ")
                suffix = separator + elapsed
                budget = limit - len(suffix) - 2
                line = f"{frame} {label[:budget]}{suffix}" if budget > 0 else suffix.strip()[:limit]
                self.terminal.write("\r" + line.ljust(min(self.width, limit)))
                self.stream.flush()
                self.width = len(line)

    def close(self):
        self.stop.set()
        self.worker.join()
        with self.lock:
            self.clear()
            self.stream.flush()


@contextmanager
def spinner(status):
    start = monotonic()

    def timed_status():
        return f"{status()}  {format_elapsed(monotonic() - start)} elapsed"

    stream = sys.stdout
    if isinstance(stream, StatusLine):
        with stream.lock:
            previous = stream.status
            stream.status = timed_status
        try:
            yield
        finally:
            with stream.lock:
                stream.status = previous
    elif stream.isatty():
        line = StatusLine(stream, timed_status)
        with redirect_stdout(line):
            line.worker.start()
            try:
                yield
            finally:
                line.close()
    else:
        yield


def progress_iter(items, label):
    total = len(items)
    completed = 0
    step = live_step(label)
    with spinner(lambda: f"{completed:,}/{total:,}  {step()}"):
        for item in items:
            yield item
            completed += 1
