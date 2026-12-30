"""Forecasts that more than one part of BARREL shows, each worked out once.

The forecast screens, the side panel and the assistant ask for the same fan, forward balance or
estimate. The inputs behind them take seconds to build. So the results hang on the dataset, every
caller gets the same object, and they leave the memory when a refresh brings new data.
"""

from __future__ import annotations

import threading
from functools import lru_cache
from typing import Callable

import pandas as pd

from ..analytics.signal_features import cached
from ..core.calendar import EASTERN, wpsr_release
from ..core.taxonomy import DataClass
from ..store.repo import Repo, Slot
from . import forward as F
from . import nowcast as N
from . import validation as V
from . import weekly as W
from .features import WEEK, FeatureBuilder
from .registry import NotTrained, Registry, utc_now
from .targets import Target


_LOCK = threading.Lock()


def _inputs(repo: Repo, key: tuple, make: Callable[[], FeatureBuilder]) -> FeatureBuilder:
    """The inputs of the forecasts take up to 20 MB for each point in time, and every forecast made from them is kept anyway. So only the latest two sets stay."""
    with _LOCK:
        kept = repo.worked_out("forecast inputs")
        slot = kept.setdefault((repo.as_of, *key), Slot())
        kept.move_to_end((repo.as_of, *key))
        while len(kept) > 2:
            kept.popitem(last=False)
    return slot.get(make)


def builder(repo: Repo) -> FeatureBuilder:
    """The inputs of the weekly and the monthly forecasts."""
    return _inputs(repo, ("weekly",), lambda: FeatureBuilder(repo))


def fan(repo: Repo, target: Target) -> W.Fan:
    """The weekly forecasts of one series."""
    registry = Registry()
    return cached(repo, ("fan", target.key, registry.current(target.measure).version), lambda: W.fan(repo, target, registry, builder(repo)))


def forward(repo: Repo, product: str) -> F.Forward:
    """The monthly balance of one product, six months ahead."""
    return cached(repo, ("forward balance", product, *Registry("forward").stamp(), *Registry().stamp()), lambda: F.forward_balance(repo, product, fb=builder(repo)))


def corrected(kind: str = "weekly", cards: dict[str, dict] | None = None) -> dict[tuple[str, int], float | None]:
    """For each forecast in use, by series and horizon: the p-value against the simple rule that was hardest to beat, corrected for the number of forecasts tested.

    All weekly forecasts count together, and so do all figures of the nowcast. The texts and the tables take
    "more than luck" from here, so they cannot disagree.

    ``cards`` are those behind one estimate of the next report. After a training, the models before it can still
    serve, and a sentence about them must not rest on the test of the new ones.
    """
    return _corrected(kind, Registry(kind).stamp()) if cards is None else _adjusted(kind, [e for card in cards.values() for e in card["models"]])


@lru_cache(maxsize=4)                   # depends on the models only
def _corrected(kind: str, stamp: tuple[str, ...]) -> dict[tuple[str, int], float | None]:
    return _adjusted(kind, Registry(kind).cards())


def _adjusted(kind: str, entries: list[dict]) -> dict[tuple[str, int], float | None]:
    p = [e["against"][N.hardest_rule(e)]["p_value"] if kind == N.KIND else W.hardest_rule(e).p_value for e in entries]
    return {(e["key"], e["horizon"]): x for e, x in zip(entries, V.adjusted(p))}


# ---------------------------------------------------------------------------
# The next weekly report
# ---------------------------------------------------------------------------
def recent(repo: Repo) -> FeatureBuilder:
    """The inputs of the nowcast."""
    registry = Registry(N.KIND)
    return _inputs(repo, ("nowcast", *registry.stamp()), lambda: N.features(repo, N.trained(registry, repo.latest_period("W") + WEEK)))


def moments(repo: Repo) -> pd.DatetimeIndex:
    """The times at which a live estimate can change: a new price, a new day of weather or the end of the report week."""
    end = pd.Timestamp(repo.latest_period("W") + WEEK + pd.Timedelta(days=1)).tz_localize(EASTERN).tz_convert("UTC")
    return cached(repo, ("nowcast moments", *Registry(N.KIND).stamp()), lambda: N.moments(recent(repo)).append(pd.DatetimeIndex([end])).unique().sort_values())


def step(repo: Repo, clock: pd.Timestamp | None = None) -> int:
    """How many of those times have passed. The estimate stays the same until the next one."""
    return 0 if repo.as_of else int(moments(repo).searchsorted((clock or pd.Timestamp(utc_now())).tz_convert("UTC"), side="right"))


def next_report(repo: Repo, at: int | None = None) -> N.Nowcast:
    """The estimates for the report after the newest one in ``repo``. ``at`` is a ``step``."""
    registry = Registry(N.KIND)
    if repo.as_of is not None:
        return cached(repo, ("nowcast", *registry.stamp()), lambda: N.nowcast(repo, registry))
    at = step(repo) if at is None else at
    return cached(repo, ("nowcast", at, *registry.stamp()), lambda: N.nowcast(repo, registry, recent(repo), now=moments(repo)[max(at - 1, 0)].to_pydatetime()))


def before_last_report(repo: Repo) -> N.Nowcast | None:
    """What BARREL would have said just before the newest report. None if there was no estimate for that week."""
    week = repo.latest_period("W")
    try:
        n = next_report(when_newest(repo, week - WEEK))
    except NotTrained:
        raise
    except LookupError:
        return None
    return n if n.week == week else None            # EIA has twice published two weeks together. Nobody could estimate the second one


def nowcast_class(repo: Repo, n: N.Nowcast) -> DataClass:
    """Until the week is over, the figure is a forecast. After that it is an estimate of something that has happened."""
    clock = pd.Timestamp(repo.as_of) if repo.as_of else n.known_by
    return DataClass.ESTIMATED if clock.tz_convert(EASTERN).tz_localize(None) >= n.week + pd.Timedelta(days=1) else DataClass.FORECAST


def origin_for(repo: Repo, at=None) -> pd.Timestamp:
    """The newest weekly report on or before ``at``, or the newest of all."""
    newest = repo.latest_period("W")
    if at is None or pd.Timestamp(at) >= newest:
        return newest
    weeks = repo.get(N.HEADLINES[0], dropna=False).index
    if pd.Timestamp(at) < weeks[0]:
        raise LookupError(f"Weekly reports start in {weeks[0]:%B %Y}.")
    return weeks[weeks <= pd.Timestamp(at)][-1]


def when_newest(repo: Repo, origin: pd.Timestamp) -> Repo:
    """The dataset as it stood an hour before the report after ``origin``, so that a forecast made from ``origin`` can be found again."""
    newest = repo.latest_period("W")
    if origin == newest:
        return repo
    if origin > newest:
        raise LookupError(f"This figure starts from the weekly report for {origin.day} {origin:%B %Y}, which is not out yet at the date of this view.")
    return repo.view((pd.Timestamp(wpsr_release((origin + WEEK).date()).at) - N.LEAD).to_pydatetime())
