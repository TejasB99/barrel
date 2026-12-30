"""In-memory access to the live dataset.

``get_repo()`` returns the current data and reloads by itself after a refresh.
``repo.view(as_of)`` returns the same interface restricted to what was public at
that moment. Every model and replay feature reads through a view, so none of them
needs its own look-ahead protection.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass, fields
from datetime import date, datetime
from functools import cached_property, lru_cache
from typing import Callable, Iterable, Mapping, TypeVar

import numpy as np
import pandas as pd

from ..config import Settings, get_settings
from ..core.calendar import EASTERN, OUTLOOK_LAG, release_times, schedule_of
from ..ingest.normalize import TRADE, published_values, series_key
from .curated import CuratedStore

T = TypeVar("T")


@dataclass(frozen=True, slots=True)         # there are 12,000 of them, and with a dictionary each would take three times as much memory
class SeriesInfo:
    key: str
    freq: str
    component: str
    product: str
    region: str
    partner: str
    kind: str
    unit: str
    unit_native: str
    source: str
    source_series_id: str
    source_name: str
    start: pd.Timestamp
    end: pd.Timestamp
    n: int
    source_updated: str


DAY = 86_400_000_000_000            # nanoseconds, the unit of a pandas date


def _shared(column: pd.Series) -> list:
    """The values of a column, with one object for all equal ones. Most series begin and end on the same few dates."""
    seen: dict = {}
    return [seen.setdefault(x, x) for x in column.tolist()]


class _Table:
    """One observation table, sorted by key, with fast slicing.

    It has more than two million rows, so it holds only what no other column tells. A date takes four bytes, as a number of days.
    A figure as its source published it follows from the normalised one, and it is worked out when somebody asks.
    """

    COLUMNS = ["key", "period", "value", "flag"]

    def __init__(self, series: pd.DataFrame, obs: pd.DataFrame):
        (codes, keys), period = pd.factorize(obs["key"], sort=False), obs["period"].to_numpy(dtype="datetime64[ns]")
        if not np.all((codes[1:] > codes[:-1]) | (codes[1:] == codes[:-1]) & (period[1:] >= period[:-1])):       # a build writes its rows in order
            obs = obs.sort_values(["key", "period"], kind="stable", ignore_index=True)
            (codes, keys), period = pd.factorize(obs["key"], sort=False), obs["period"].to_numpy(dtype="datetime64[ns]")
        starts = np.flatnonzero(np.r_[True, codes[1:] != codes[:-1]]) if len(codes) else np.array([], dtype=int)
        ends = np.r_[starts[1:], len(codes)] if len(codes) else starts
        self.slices: dict[str, slice] = {str(k): slice(int(a), int(b)) for k, a, b in zip(keys, starts, ends)}
        self.days = (period.astype(np.int64) // DAY).astype(np.int32)
        self.value = obs["value"].to_numpy(dtype=float)
        self.flag = obs["flag"].astype("category")
        self.info: dict[str, SeriesInfo] = {i.key: i for i in map(SeriesInfo, *(_shared(series[f.name]) for f in fields(SeriesInfo)))}

    def dates(self, rows: slice | np.ndarray = slice(None)) -> np.ndarray:
        return (self.days[rows].astype(np.int64) * DAY).view("datetime64[ns]")


class Repo:
    """Read-only access to every series in one dataset version."""

    as_of: datetime | None = None

    def __init__(self, store: CuratedStore, version: str):
        self.store, self.version = store, version
        self._core = _Table(store.read("series", version), store.read("obs", version, _Table.COLUMNS))
        self._release_cache: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self._lock = threading.Lock()

    @cached_property
    def _trade(self) -> _Table:
        """Imports by origin and exports by destination. Large, so loaded on first use."""
        return _Table(self.store.read("trade_series", self.version), self.store.read("trade_obs", self.version, _Table.COLUMNS))

    def _table(self, key: str) -> _Table:
        return self._trade if key.split(".", 2)[1] in TRADE else self._core

    @cached_property
    def reference_set(self) -> str | None:
        """The period of the small reference set, or None for a downloaded dataset. No model may use the reference set."""
        return self.store.report(self.version).get("reference_set")

    @cached_property
    def edition(self) -> str:
        """``full``, or ``public`` for a dataset without the figures that may not be passed on. See ``edition.py``."""
        return self.store.report(self.version).get("edition", "full")

    # -- lookup --------------------------------------------------------------
    def info(self, key: str) -> SeriesInfo | None:
        return self._table(key).info.get(key)

    def has(self, key: str) -> bool:
        return key in self._table(key).slices

    def find(self, *, freq: str | None = None, component: str | None = None, product: str | None = None,
             region: str | None = None, trade: bool = False) -> list[SeriesInfo]:
        """Series that match every given field."""
        table = self._trade if trade else self._core
        return [
            i for i in table.info.values()
            if (freq is None or i.freq == freq) and (component is None or i.component == component)
            and (product is None or i.product == product) and (region is None or i.region == region)
        ]

    def table(self, name: str, **only: Iterable[str]) -> pd.DataFrame:
        """A whole table from this dataset, such as ``refineries``. A past view leaves out rows that were not public yet.

        The file is read once. Everybody gets the same figures, so make a copy before you change a value.
        ``only`` reads the rows with certain values in a column, such as ``source_series_id=["STEO.WTIPUUS.M"]``. Use it for
        EIA's outlook: it has half a million rows, and BARREL shows 60 of its 1,469 series.
        """
        table = self._whole(name, tuple((column, tuple(sorted(values))) for column, values in only.items()))
        return table.copy(deep=False) if self.as_of is None else table[self._public(name, table)].reset_index(drop=True)

    def _whole(self, name: str, only: tuple = ()) -> pd.DataFrame:
        tables = self.worked_out("tables")                  # all of them together take about 20 MB
        if (name, only) not in tables:
            tables[name, only] = self.store.read(name, self.version, **({"filters": [(column, "in", list(values)) for column, values in only]} if only else {}))
        return tables[name, only]

    def _public(self, name: str, table: pd.DataFrame) -> pd.Series | np.ndarray:
        """Which rows of a whole table were public at ``as_of``. The first of these columns decides:

        ``known_at``    when the figure came out, as for the weather
        ``released``    when the edition came out, as for the refinery list: the newest edition that was out counts. A view
                        from before the first edition still gets that one. An empty map would say less, so the answer
                        must say which edition it shows
        ``date``        the day that the figure is for, as for interest rates
        ``period``      EIA's release date for the month, as for the gaps in the balances. EIA's outlook has its own rule
        ``year``        state figures, which come out up to a year and a half after the year

        A table with none of them only describes another table.
        """
        now = pd.Timestamp(self.as_of)
        local = now.tz_convert(EASTERN).tz_localize(None)
        if "known_at" in table:
            return table["known_at"] <= now
        if "released" in table:
            out = table["released"][table["released"] <= local]
            return table["released"] == (out.max() if len(out) else table["released"].min())
        if "date" in table:
            return table["date"] <= local
        if name == "steo_obs" and now < pd.to_datetime(self._whole("steo_series")["last_updated"], utc=True).max():
            return table["period"] + OUTLOOK_LAG <= local
        if "period" in table and name != "steo_obs":
            return self._released("M", pd.DatetimeIndex(table["period"]))
        if "year" in table:
            return pd.to_datetime(table["year"] + 3, format="%Y") <= local
        return np.ones(len(table), dtype=bool)

    # -- observations ----------------------------------------------------------
    def get(self, key: str, *, native: bool = False, start: date | str | None = None, end: date | str | None = None,
            dropna: bool = True) -> pd.Series:
        """Observations for one series, oldest first. Empty if the series does not exist.

        ``native=True`` returns the value exactly as published. Otherwise values are
        normalised: stocks in MMbbl, flows in kb/d.
        """
        table = self._table(key)
        sl = table.slices.get(key)
        if sl is None:
            return pd.Series(dtype=float, index=pd.DatetimeIndex([], name="period"), name=key)
        # A screen reads hundreds of series, so the rows are chosen on plain arrays and pandas is called once.
        days = table.days[sl]
        first = 0 if start is None else int(np.searchsorted(days, -(-pd.Timestamp(start).value // DAY)))
        last = len(days) if end is None else int(np.searchsorted(days, pd.Timestamp(end).value // DAY, side="right"))
        rows = slice(sl.start + first, sl.start + max(first, last))
        periods, values = table.dates(rows), table.value[rows]
        if native:
            values = published_values(values, table.info[key].unit, table.info[key].unit_native, pd.DatetimeIndex(periods))
        keep = np.ones(len(periods), dtype=bool) if self.as_of is None else self._released(schedule_of(key), periods)
        if dropna:
            keep = keep & ~np.isnan(values)
        return pd.Series(values[keep], index=pd.DatetimeIndex(periods[keep], name="period"), name=key)

    def series(self, freq: str, component: str, product: str, region: str, partner: str = "", **kw) -> pd.Series:
        return self.get(series_key(freq, component, product, region, partner), **kw)

    def frame(self, keys: Mapping[str, str] | Iterable[str], **kw) -> pd.DataFrame:
        """Several series side by side. Pass ``{column: key}`` to name the columns."""
        items = keys.items() if isinstance(keys, Mapping) else [(k, k) for k in keys]
        cols = {name: self.get(key, **kw) for name, key in items}
        return pd.DataFrame(cols).sort_index() if cols else pd.DataFrame()

    def flag(self, key: str, period: pd.Timestamp) -> str | None:
        """The source's marker for a missing value, or None if the period is absent."""
        table = self._table(key)
        sl = table.slices.get(key)
        if sl is None:
            return None
        hit = np.flatnonzero(table.dates(sl) == np.datetime64(pd.Timestamp(period), "ns"))
        return str(table.flag.iloc[sl.start + int(hit[0])]) if len(hit) else None

    def latest(self, key: str) -> tuple[pd.Timestamp, float] | None:
        s = self.get(key)
        return (s.index[-1], float(s.iloc[-1])) if len(s) else None

    @cached_property
    def _probes(self) -> dict[str, str]:
        """The series that tells how far each frequency reaches. Without the national one, the stock series that ends last."""
        usual, out = {"W": "W.stocks_end.DISTILLATE.US", "M": "M.stocks_end.DISTILLATE.US", "D": "D.price_spot.WTI.Cushing, OK"}, {}
        for freq, key in usual.items():
            others = [i for i in self._core.info.values() if i.freq == freq and i.component == "stocks_end"]
            if key in self._core.info:
                out[freq] = key
            elif others:
                out[freq] = max(others, key=lambda i: i.end).key
        return out

    def latest_period(self, freq: str) -> pd.Timestamp:
        """Most recent reporting period, respecting the point-in-time view if there is one."""
        probe, word = self._probes.get(freq), {"W": "weekly", "M": "monthly", "D": "daily"}[freq]
        if probe is None:
            raise LookupError(f"This dataset has no {word} figures.")
        if self.as_of is None:
            return self._core.info[probe].end
        s = self.get(probe)
        if s.empty:
            raise LookupError(f"EIA had published no {word} figures by {self.as_of.day} {self.as_of:%B %Y}.")
        return s.index[-1]

    # -- point in time -----------------------------------------------------------
    def view(self, as_of: datetime | date | str) -> "RepoView":
        """This dataset as it could have been seen at ``as_of``."""
        if isinstance(as_of, str):
            as_of = pd.Timestamp(as_of).to_pydatetime()
            if as_of.time() == datetime.min.time():
                as_of = as_of.replace(hour=23, minute=59)
        elif not isinstance(as_of, datetime):
            as_of = datetime(as_of.year, as_of.month, as_of.day, 23, 59)
        if as_of.tzinfo is None:
            as_of = as_of.replace(tzinfo=EASTERN)
        return RepoView(self, as_of)

    def _released(self, freq: str, periods: pd.DatetimeIndex | np.ndarray) -> np.ndarray:
        """Mask of periods already public at ``as_of``."""
        base, values = self._base(), np.asarray(periods, dtype="datetime64[ns]")
        with base._lock:
            known, released = base._release_cache.get(freq, (values[:0], np.empty(0)))
            at = np.searchsorted(known, values)
            if len(values) and not (len(known) and np.array_equal(known[np.minimum(at, len(known) - 1)], values)):       # some dates come up for the first time
                fresh = np.setdiff1d(values, known)
                every = np.r_[known, fresh]
                order = np.argsort(every)
                known, released = every[order], np.r_[released, release_times(freq, pd.DatetimeIndex(fresh))][order]
                base._release_cache[freq] = known, released
                at = np.searchsorted(known, values)
        return released[at] <= self.as_of.timestamp()

    def _base(self) -> "Repo":
        return self

    def worked_out(self, kind: str) -> OrderedDict:
        """What one module has worked out from this dataset, for the present and for past views. It leaves the memory with the dataset.

        The results hang on the dataset itself. A dictionary outside it, even a weak one, would keep every old dataset for ever,
        because many results point back to their dataset.
        """
        return self._base().__dict__.setdefault("results", {}).setdefault(kind, OrderedDict())

    def __copy__(self) -> "Repo":
        """The same tables without the results, because a copy may get other tables."""
        out = object.__new__(type(self))
        out.__dict__ |= {name: value for name, value in self.__dict__.items() if name != "results"}
        return out


class RepoView(Repo):
    """A :class:`Repo` that hides anything published after ``as_of``."""

    def __init__(self, base: Repo, as_of: datetime):  # noqa: super().__init__ would reload the data
        self._base_repo, self.as_of = base, as_of
        self.store, self.version = base.store, base.version
        self._latest: dict[str, pd.Timestamp] = {}

    def _base(self) -> Repo:
        return self._base_repo

    def _table(self, key: str) -> _Table:
        return self._base_repo._table(key)

    def latest_period(self, freq: str) -> pd.Timestamp:
        """An answer asks for it hundreds of times, and in a past view only a whole series can tell."""
        if freq not in self._latest:
            self._latest[freq] = super().latest_period(freq)
        return self._latest[freq]

    @property
    def _core(self) -> _Table:
        return self._base_repo._core

    @property
    def _trade(self) -> _Table:  # type: ignore[override]
        return self._base_repo._trade

    @property
    def _probes(self) -> dict[str, str]:  # type: ignore[override]
        return self._base_repo._probes

    @property
    def reference_set(self) -> str | None:  # type: ignore[override]
        return self._base_repo.reference_set

    @property
    def edition(self) -> str:  # type: ignore[override]
        return self._base_repo.edition

    def view(self, as_of) -> "RepoView":
        """Narrow the view further. A view can never be widened."""
        new = self._base_repo.view(as_of)
        return new if new.as_of <= self.as_of else self


_repo: Repo | None = None
_repo_lock = threading.Lock()
_empty_caches: list[Callable[[], None]] = []


class Slot:
    """The place of one remembered result. A second caller waits for the first instead of doing the same work again."""

    __slots__ = ("lock", "ready", "value")

    def __init__(self) -> None:
        self.lock, self.ready, self.value = threading.Lock(), False, None

    def get(self, build: Callable[[], T]) -> T:
        if not self.ready:
            with self.lock:
                if not self.ready:
                    self.value, self.ready = build(), True
        return self.value                                       # type: ignore[return-value]


def per_dataset(maxsize: int) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """``lru_cache`` for a function of a :class:`Repo`.

    A plain cache would keep the previous dataset in memory after a refresh, because the dataset is part of its keys.
    These caches are emptied when :func:`get_repo` loads a newer version.
    """

    def wrap(fn: Callable[..., T]) -> Callable[..., T]:
        cached = lru_cache(maxsize=maxsize)(fn)
        on_new_dataset(cached.cache_clear)
        return cached

    return wrap


def on_new_dataset(empty: Callable[[], None]) -> None:
    """Register a function that drops results of the previous dataset."""
    _empty_caches.append(empty)


def get_repo(settings: Settings | None = None) -> Repo:
    """The live dataset. Reloads after a refresh publishes a new version."""
    global _repo
    store = CuratedStore(settings or get_settings())
    version = store.current_version()
    if _repo is None or _repo.version != version or _repo.store.root != store.root:
        with _repo_lock:
            if _repo is None or _repo.version != version or _repo.store.root != store.root:
                loaded = Repo(store, version)
                if store.settings.public and loaded.edition != "public":        # a wrong folder must end in an error, never on the website
                    raise RuntimeError("The public edition was told to read the full dataset. Make the public one with tools/site/public_data.py and name its folder in BARREL_DATA_DIR.")
                old, _repo = _repo, loaded
                if old is not None:
                    old.__dict__.pop("results", None)       # a request that still reads the old dataset keeps what it holds
                for empty in _empty_caches:
                    empty()
    return _repo
