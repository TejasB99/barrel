"""Results that stay with the dataset, for the present and for past views.

Each request brings its own view of a past date, and ``per_dataset`` takes two views of the same date for two datasets.
It would work out all 124 refineries again on each click. ``Repo.worked_out`` keeps the results of every view, and they
leave the memory with the dataset.
"""

from __future__ import annotations

import threading
import time
from functools import lru_cache, wraps
from pathlib import Path
from typing import Callable, TypeVar

import pandas as pd

from ..config import get_settings
from ..store.frames import table_file
from ..store.repo import Repo

T = TypeVar("T")

PROCESS_FILE = "refining_process.json"                      # in data/reference
INPUTS_FILE = Path("refining") / "eia_inputs.parquet"       # in data/models


def changed(path: Path) -> int | None:
    """The time of the last change to a file, or None without the file. Looks at the disk once a second at most, because one run asks many times.

    A missing file is looked for each time, so the answer is right as soon as somebody has built it."""
    try:
        return _changed(path, int(time.monotonic()))
    except FileNotFoundError:
        return None


@lru_cache(maxsize=16)
def _changed(path: Path, second: int) -> int:
    return path.stat().st_mtime_ns              # an error is not kept, so a missing file does not stay missing


def stamp() -> tuple[int | None, int | None]:
    """Changes when somebody edits the process file or builds the refinery inputs again."""
    s = get_settings()
    return _stamp(s.reference_dir, s.models_dir, int(time.monotonic()))


@lru_cache(maxsize=4)
def _stamp(reference_dir: Path, models_dir: Path, second: int) -> tuple[int | None, int | None]:
    return changed(reference_dir / PROCESS_FILE), changed(table_file(models_dir / INPUTS_FILE))


def shared(result: T) -> T:
    """Make a table safe for several requests at once.

    pandas looks for duplicates in an index when somebody first needs to know. While one request does that, a second one
    gets a wrong answer: "cannot reindex on an axis with duplicate labels". So it happens here, before anybody shares it."""
    for part in result if isinstance(result, tuple) else (result,):
        for index in (part, getattr(part, "index", None), getattr(part, "columns", None)):
            if isinstance(index, pd.Index):
                index.is_unique
    return result


def remembered(maxsize: int) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Keep the last ``maxsize`` results of a function of ``(repo, *args)``. A new dataset, process file or set of inputs gives new results."""

    def wrap(fn: Callable[..., T]) -> Callable[..., T]:
        lock, name = threading.Lock(), f"{fn.__module__}.{fn.__qualname__}"

        @wraps(fn)
        def inner(repo: Repo, *args) -> T:
            kept, key = repo.worked_out(name), (repo.as_of, stamp(), args)
            with lock:
                if key in kept:
                    kept.move_to_end(key)
                    return kept[key]
            result = shared(fn(repo, *args))
            with lock:
                kept[key] = result
                while len(kept) > maxsize:
                    kept.popitem(last=False)
            return result

        return inner

    return wrap
