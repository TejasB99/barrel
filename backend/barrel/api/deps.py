"""Helpers every router uses: the dataset at a point in time, caching and seasonal numbers."""

from __future__ import annotations

import functools
import gzip
import threading
from collections import OrderedDict
from typing import Annotated, Callable, TypeVar

import pandas as pd
from fastapi import Depends, Query, Request, Response
from starlette.datastructures import Headers

from ..analytics.definitions import average_note
from ..analytics.lineage import series_ref
from ..analytics.seasonality import Spec, snapshot
from ..core import host
from ..core.taxonomy import PRODUCTS, REGIONS, DataClass
from ..store.repo import Repo, Slot, get_repo, on_new_dataset
from .schemas import Model, Seasonal

T = TypeVar("T")


def repo_at(request: Request, as_of: Annotated[str | None, Query(description="Show only data published by this date (YYYY-MM-DD) or time. Leave out for the latest data.")] = None) -> Repo:
    """The live dataset, or the dataset as it could have been seen on ``as_of``. The answer names its version."""
    repo = get_repo()
    request.state.dataset = repo.version
    return repo.view(as_of) if as_of else repo


RepoAt = Annotated[Repo, Depends(repo_at)]


def product_id(product: Annotated[str, Query(description="Product, such as DISTILLATE")] = "DISTILLATE") -> str:
    if product not in PRODUCTS:
        raise LookupError(f"Unknown product: {product}. Choose from {', '.join(PRODUCTS)}.")
    return product


def region_id(region: Annotated[str, Query(description="Region, such as P1 or US")] = "US") -> str:
    if region not in REGIONS:
        raise LookupError(f"Unknown region: {region}. Choose from {', '.join(REGIONS)}.")
    return region


ProductId = Annotated[str, Depends(product_id)]
RegionId = Annotated[str, Depends(region_id)]


def memo(size: int = 256) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Cache the last ``size`` results of a function of ``(repo, *args)`` by dataset version and point in time.

    A refresh publishes a new version, so old results are never returned for new data. They leave the memory at the same time.
    Choose ``size`` by the weight of a result: a full cache should take a few megabytes. A function that makes the whole answer
    of an endpoint should use ``answer`` instead, which takes a hundredth of the memory.
    """

    def wrap(fn: Callable[..., T]) -> Callable[..., T]:
        store: OrderedDict[tuple, Slot] = OrderedDict()
        lock = threading.Lock()
        on_new_dataset(store.clear)

        @functools.wraps(fn)
        def inner(repo: Repo, *args, **kw) -> T:
            key = (str(repo.store.root), repo.version, repo.as_of, args, tuple(sorted(kw.items())))
            with lock:
                slot = store.setdefault(key, Slot())
                store.move_to_end(key)
                while len(store) > size:
                    store.popitem(last=False)
            try:
                return slot.get(lambda: fn(repo, *args, **kw))
            except BaseException:
                with lock:                                  # a refusal is not a result, and must not push one out
                    if store.get(key) is slot:
                        del store[key]
                raise

        return inner

    return wrap


def pack(model: Model) -> bytes:
    """An answer as the server keeps it: its text, and a longer text as a gzip file, just as it goes to the browser.

    A model is thousands of small objects. Its text takes a tenth of the memory, and the file a tenth of the text.
    """
    text = model.model_dump_json(by_alias=True).encode()
    return text if len(text) < 1024 or host.IN_BROWSER else gzip.compress(text, 5, mtime=0)


class Packed(Response):
    """A gzip file from ``pack``. A browser opens it by itself. For any other program, and for code that reads ``body``, the server does."""

    def __init__(self, file: bytes) -> None:
        self.file = b""                                     # so that the framework does not open it to count its length
        super().__init__(media_type="application/json")
        self.file = file

    @property
    def body(self) -> bytes:
        return gzip.decompress(self.file)

    @body.setter
    def body(self, _: bytes) -> None:
        """The framework writes an empty one here when it makes a response."""

    async def __call__(self, scope, receive, send) -> None:
        if "gzip" in Headers(scope=scope).get("accept-encoding", ""):
            plain = Response(self.file, media_type="application/json", headers={"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})
        else:
            plain = Response(self.body, media_type="application/json")
        await plain(scope, receive, send)


def send(kept: bytes) -> Response:
    """The response for something that ``pack`` made."""
    return Packed(kept) if kept.startswith(b"\x1f\x8b") else Response(kept, media_type="application/json")


def answer(size: int = 256) -> Callable[[Callable[..., Model]], Callable[..., Response]]:
    """Like ``memo``, for a function that makes the whole answer of an endpoint: keep what is sent, not the model.

    The endpoint still names the model as what it returns, because the description of the API and the types of the interface come from there.
    """

    def wrap(fn: Callable[..., Model]) -> Callable[..., Response]:
        kept = memo(size)(functools.wraps(fn)(lambda *args, **kw: pack(fn(*args, **kw))))
        return functools.wraps(fn)(lambda *args, **kw: send(kept(*args, **kw)))

    return wrap


def seasonal(repo: Repo, key: str, at: pd.Timestamp | None = None, spec: Spec = Spec()) -> Seasonal | None:
    """One published series with its seasonal context, or None if it does not exist."""
    info = repo.info(key)
    if info is None:
        return None
    s = repo.get(key)
    stats = snapshot(s, info.freq, at, spec)
    return seasonal_from(stats, info.unit, DataClass.REPORTED, series_ref(key, stats["date"]), definition_note([key], stats, s, spec)) if stats else None


def definition_note(keys: list[str], stats: dict, s: pd.Series, spec: Spec = Spec()) -> str | None:
    """Says so if EIA redefined a series within the years of the average in ``stats``."""
    return average_note(keys, stats["date"], s.first_valid_index(), spec.years) if stats.get("avg") is not None else None


def seasonal_from(stats: dict, unit: str, data_class: DataClass, ref: str | None = None, note: str | None = None) -> Seasonal:
    names = ("value", "previous", "change", "change_4", "yoy", "avg", "min", "max", "deviation", "deviation_pct", "percentile", "z", "robust_z", "streak", "years")
    return Seasonal(unit=unit, data_class=data_class, ref=ref, period=stats.get("date"), note=note, **{n: stats.get(n) for n in names})
