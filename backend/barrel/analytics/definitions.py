"""Dates on which EIA changed what a series holds, and weeks that it calls wrong.

EIA rarely carries such a change back through the whole history. An average over the years then mixes
figures that do not compare. ``data/reference/definition_changes.json`` lists the changes with EIA's own
words. This module finds those behind a series and writes the note that stands beside an average.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from fnmatch import fnmatchcase
from functools import lru_cache
from pathlib import Path
from typing import Iterable

import pandas as pd

from ..config import get_settings


@dataclass(frozen=True)
class Change:
    id: str
    date: pd.Timestamp              # the first period that ends on or after this day follows the new definition
    series: tuple[str, ...]         # series keys. A star stands for any part
    label: str                      # a few words, for a chart
    what: str                       # one or two sentences
    title: str                      # the page of EIA that says so
    url: str
    until: pd.Timestamp | None = None       # only for wrong weeks: the last of them


def changes(keys: Iterable[str]) -> list[Change]:
    """The changes behind these series, oldest first."""
    return _behind(keys, "changes")


def wrong_weeks(keys: Iterable[str]) -> list[Change]:
    """The periods behind these series that EIA calls wrong and has not corrected, oldest first. ``date`` is the first week of each."""
    return _behind(keys, "wrong_weeks")


def _behind(keys: Iterable[str], part: str) -> list[Change]:
    keys = list(keys)
    return [c for c in _load(get_settings().reference_dir / "definition_changes.json", part) if any(fnmatchcase(k, p) for k in keys for p in c.series)]


@lru_cache(maxsize=4)
def _load(path: Path, part: str) -> tuple[Change, ...]:
    file = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    found = [Change(c["id"], pd.Timestamp(c["date"]), tuple(c["series"]), c["label"], c["what"], file["sources"][c["source"]]["title"], file["sources"][c["source"]]["url"],
                    pd.Timestamp(c["until"]) if "until" in c else None) for c in file.get(part, [])]
    return tuple(sorted(found, key=lambda c: c.date))


def average_note(keys: Iterable[str], at: pd.Timestamp | str, first: pd.Timestamp | None, years: int = 5) -> str | None:
    """What to say beside the average of the ``years`` before ``at``, or None if all of them follow one definition and none is wrong.

    ``first`` is the first period with a figure. Nothing older can be in the average.
    """
    keys, at = list(keys), pd.Timestamp(at)
    if first is None:
        return None
    oldest = max(at - pd.DateOffset(years=years), first)
    found = [c.what for c in changes(keys) if oldest < c.date <= at]
    said = [f"The average mixes {'two definitions' if len(found) == 1 else 'several definitions'}.", *found] if found else []
    # An average takes the same week of each year. So wrong weeks are in it only at that time of the year.
    taken, near = [d for n in range(1, years + 1) if (d := at - pd.DateOffset(years=n)) >= first], pd.Timedelta(days=3)
    wrong = [w.what for w in wrong_weeks(keys) if any(w.date - near <= d <= w.until + near for d in taken)]
    return " ".join([*said, *(["The average includes weeks that EIA calls wrong.", *wrong] if wrong else [])]) or None
