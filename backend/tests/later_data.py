"""Copies of the dataset for the tests of the replay. Not a test file by itself.

In ``later_repo``, ``later_library`` and ``later_storms``, everything that came out after one moment is wrong. A blind
replay, a past view and an expected path must not notice the difference. In ``repo_without``, some tables are missing.
"""

from __future__ import annotations

import copy
import threading
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from barrel.analytics import events as E
from barrel.store.curated import MissingTable
from barrel.store.repo import Repo


def later_repo(repo: Repo, moment: datetime, how: str = "noise") -> Repo:
    """The dataset with every figure that EIA or NOAA published after ``moment`` changed (``noise``) or taken away (``missing``)."""
    out = object.__new__(Repo)
    out.store, out.version = _Store(repo, moment, how), f"{repo.version}-later-{how}"
    out._release_cache, out._lock = {}, threading.Lock()
    view = repo.view(moment)
    out._core, out._trade = _spoil(repo._core, view, how), _spoil(repo._trade, view, how)
    return out


def _spoil(table, view: Repo, how: str):
    dates = table.dates()
    freq = np.empty(len(dates), dtype="U1")
    for key, rows in table.slices.items():
        freq[rows] = key[0]
    later = np.zeros(len(freq), dtype=bool)
    for f in np.unique(freq):
        rows = freq == f
        periods, at = np.unique(dates[rows], return_inverse=True)
        later[rows] = ~view._released(str(f), pd.DatetimeIndex(periods))[at]
    out = copy.copy(table)
    out.value = _change(table.value, later, how)
    return out


def _change(values: np.ndarray, rows: np.ndarray, how: str) -> np.ndarray:
    out = values.copy()
    out[rows] = np.nan if how == "missing" else values[rows] * np.random.default_rng(7).uniform(-2, 5, int(rows.sum())) + 17
    return out


class _Store:
    """Reads the real files, and changes the rows of dated tables such as the weather that were not known yet."""

    root = Path("later-data")

    def __init__(self, repo: Repo, moment: datetime, how: str):
        self._repo, self._moment, self._how = repo, pd.Timestamp(moment), how

    def read(self, name: str, version: str | None = None, columns: list[str] | None = None, filters: list[tuple] | None = None) -> pd.DataFrame:
        table = self._repo.store.read(name, self._repo.version, columns, filters)
        if "known_at" not in table:
            return table
        table, later = table.copy(), (table["known_at"] > self._moment).to_numpy()
        for column in table.select_dtypes("number"):
            table[column] = _change(table[column].to_numpy(dtype=float), later, self._how)
        return table

    def report(self, version: str | None = None) -> dict:
        return self._repo.store.report(self._repo.version)


def repo_without(repo: Repo, *tables: str) -> Repo:
    """The same dataset on a computer that never downloaded these tables."""
    out = copy.copy(repo)
    out.store, out.version = _Gaps(repo, tables), f"{repo.version}-without-{'-'.join(tables)}"
    out.__dict__.pop("_trade", None)                                    # read on first use, so the real dataset may hold it already
    return out


class _Gaps:
    """Reads the real files, except for some that are not there."""

    root = Path("missing-tables")

    def __init__(self, repo: Repo, missing: tuple[str, ...]):
        self._repo, self._missing = repo, missing

    def read(self, name: str, version: str | None = None, columns: list[str] | None = None, filters: list[tuple] | None = None) -> pd.DataFrame:
        if name in self._missing:
            raise MissingTable(f"The data on this computer has no {name.replace('_', ' ')}. Run refresh.ps1 to download it.")
        return self._repo.store.read(name, self._repo.version, columns, filters)

    def report(self, version: str | None = None) -> dict:
        return self._repo.store.report(self._repo.version)


def later_library(library: E.Library, moment: datetime) -> E.Library:
    """The event library with every later event, fact, end, name and causal statement changed."""
    day = E.last_day(moment)
    return E.Library(tuple(_event(e, day, n) for n, e in enumerate(library.events)), "2030-01-01")


def _event(e: E.Event, day: str, n: int) -> E.Event:
    wrong = "Written with hindsight"
    e = replace(e, name=f"{wrong} {n}", summary=wrong, end=(None if n % 2 else "2031-01-01") if e.end is None or e.end > day else e.end, causes=(), caveats=(wrong,), watch=(),
                status=wrong, status_source=None,
                capacity_kbd=9999.0, regions=(e.regions[0], "P5") if e.regions else (),
                facts=tuple(f if f.public and f.public <= day else replace(f, statement=f"{wrong}: {f.statement}", value=-1.0) for f in e.facts))
    if e.start > day:
        e = replace(e, start=f"2031-{1 + n % 12:02d}-03", start_precision="year")
    if e.first_public is None or e.first_public > day:
        e = replace(e, category="demand", products=("GASOLINE", "DISTILLATE", "CRUDE", "JET"), regions=("P4",), storm=None, place=wrong, facts=())
    return e


def later_storms(doc: dict, moment: datetime) -> dict:
    """The storm file with every later position moved, and with half of the storms that had not come near yet left out."""
    now, out = pd.Timestamp(moment), []
    for n, feature in enumerate(doc["features"]):
        p = feature["properties"]
        times = pd.to_datetime(p["times"], utc=True) + pd.Timedelta(hours=3)            # the advisory delay in ``replay``
        if times[-1] <= now:
            out.append(feature)
            continue
        ahead = [x for x in p["near"] if pd.Timestamp(x["from"]) > now]
        if len(ahead) == len(p["near"]) and n % 2:
            continue
        line = [xy if t <= now else [xy[0] + 20, xy[1] - 9] for xy, t in zip(feature["geometry"]["coordinates"], times)]
        out.append({**feature, "geometry": {**feature["geometry"], "coordinates": line},
                    "properties": {**p, "wind_kt": [w if t <= now else 5 for w, t in zip(p["wind_kt"], times)],
                                   "near": [x if x not in ahead else {**x, "region": "P5", "closest_nm": 1} for x in p["near"]]}})
    return {**doc, "features": out}
