from collections import Counter
from contextlib import contextmanager, redirect_stdout
from contextvars import ContextVar
import json
import sys


_results = ContextVar("cli_results", default=None)


def collecting_results():
    return _results.get() is not None


def image_result(path, outcome, *, card_id=None, source=None, error=None):
    results = _results.get()
    if results is None:
        return
    key = path.as_posix()
    row = results.setdefault(key, {"path": key, "id": int(path.stem)})
    row["outcome"] = outcome
    if card_id is not None:
        row["id"] = card_id
    if source is not None:
        row["source"] = source
    if error is not None:
        row["error"] = str(error)
    elif outcome not in {"unavailable", "failed"}:
        row.pop("error", None)


@contextmanager
def json_results():
    stream = sys.stdout
    results = {}
    token = _results.set(results)
    code = 0
    try:
        with redirect_stdout(sys.stderr):
            yield
    except SystemExit as error:
        code = error.code if isinstance(error.code, int) else 1
        raise
    finally:
        _results.reset(token)
        json.dump({
            "exit_code": code,
            "counts": dict(sorted(Counter(row["outcome"] for row in results.values()).items())),
            "images": list(results.values()),
        }, stream, ensure_ascii=True)
        stream.write("\n")
        stream.flush()
