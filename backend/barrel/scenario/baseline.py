"""The baseline: where stocks and flows are heading if nothing unusual happens.

Every scenario is measured against this line, so it is simple and easy to check.

**Stocks** start at the latest weekly report. The path adds the average change over the same
weeks in each of the previous five years. Where a trained weekly model exists, the path goes
through its median at 1, 4, 8 and 12 weeks and keeps the seasonal shape in between and after.

**Flows** are monthly rates. Each one is the average of the latest three months, moved by the
usual change between those months and the month in question (five-year averages). A flow that
is smaller than it used to be moves less, in proportion. We tested this from 2012 to 2026,
three to six months ahead. On 83 balance lines its average error was 22% smaller than that of
the latest month alone and 24% smaller than that of the same month a year earlier. On 34
movements between regions it was 10% and 21% smaller.

**The room to do better.** For each flow the baseline also holds the highest and the lowest value of
every calendar month in the last five years. Most flows follow the seasons, so a response in winter is
judged by winters.

**The balancing term.** The path and the flows come from different methods, so they do not
agree exactly. One labelled line takes up the difference, so that the flows reproduce the path.

**Its error.** ``errors`` holds the mistakes the same method made from the same time of year
in every year since 2010. The scenario bands draw on them.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Callable, TypeVar

import numpy as np
import pandas as pd

from ..analytics import balances as B
from ..core.calendar import season_week
from ..core.taxonomy import CORE_PRODUCTS, PADDS, PRODUCTS
from ..store.repo import Repo

log = logging.getLogger("barrel.scenario")
T = TypeVar("T")

WEEKS = 52                      # the seasonal method cannot look further ahead without using the future
MAX_DAYS = WEEKS * 7
YEARS = 5
MIN_YEARS = 3
RECENT_MONTHS = 3
SAME_SEASON_WEEKS = 4           # past errors come from starting points this close to today's time of year
HISTORY_FROM = pd.Timestamp("2010-01-01")
MODEL_WEEKS = 520               # history the weekly models need for one forecast: none of their inputs looks back further than ten years
MODES = ("pipeline", "marine", "rail")

#: Balance lines and their effect on stocks. The ids are the row ids of ``analytics/balances.py``.
LINES: dict[str, int] = {
    "field_production": 1, "refinery_production": 1, "ethanol_blended": 1, "biofuel_production": 1, "imports": 1, "net_receipts": 1,
    "adjustments": 1, "transfers": 1, "refinery_inputs": -1, "exports": -1, "product_supplied": -1,
}
#: These are gross volumes, so a projection never goes below zero. The other lines are net and can be negative.
GROSS = {"field_production", "ethanol_blended", "imports", "refinery_inputs", "exports", "product_supplied"}
#: Products whose movements add up to each product in the balance.
PARTS = {"GASOLINE": ("GASOLINE_FIN", "GASOLINE_BC")}
#: Positions of the products that share pipelines and vessels between regions. Crude has its own.
SHARE_A_ROUTE = [i for i, p in enumerate(CORE_PRODUCTS) if p != "CRUDE"]


@dataclass(frozen=True)
class Baseline:
    """One baseline for a whole year ahead. Scenarios use as many days of it as they need.

    Arrays are indexed by day, region (P1 to P5) and product (``CORE_PRODUCTS`` order).
    Treat them as read-only: every scenario shares them.
    """

    origin: pd.Timestamp                    # date of the latest weekly stocks
    flows_through: pd.Timestamp             # latest monthly balance
    dates: pd.DatetimeIndex                 # the origin, then one date for each day ahead
    stocks: np.ndarray                      # [day, region, product] in MMbbl. Day 0 is the latest report
    months: pd.DatetimeIndex
    month_of: np.ndarray                    # [day] position in ``months`` for day 1, 2, 3 ...
    flows: dict[str, np.ndarray]            # line -> [month, region, product] in kb/d
    reported: dict[str, np.ndarray]         # line -> [region, product]: has EIA reported it in the last three months?
    recent: dict[str, np.ndarray]           # line -> [month, region, product]: those three months, oldest first. A month without a figure is missing
    corridors: np.ndarray                   # [month, origin, destination, product] in kb/d
    modes: dict[str, np.ndarray]            # mode -> its share of each corridor [origin, destination, product]
    floor: np.ndarray                       # lowest weekly level since ``floor_since`` [region, product]
    floor_date: np.ndarray
    floor_since: int                        # year
    oldest_low: np.ndarray                  # lowest weekly level in the whole history
    ceiling: np.ndarray                     # highest weekly level since ``floor_since``
    normal: dict[str, np.ndarray]           # avg, min, max of the same week in five earlier years [day, region or US, product]
    errors: np.ndarray                      # [episode, week, region, product] in MMbbl, centred on zero
    highest: dict[str, np.ndarray]          # line -> highest value of each calendar month in five years [month, region, product]. Missing where nothing was reported
    lowest: dict[str, np.ndarray]
    corridor_highest: np.ndarray            # [month, origin, destination, product]
    corridor_lowest: np.ndarray
    route_highest: np.ndarray               # all fuels together [month, origin, destination]
    utilization: pd.DataFrame               # by region: now, low, high (last 52 weeks), best (the most taken in over four weeks of the last five years, against today's capacity), capacity
    models: dict[tuple[str, str], ModelPath] = field(default_factory=dict)      # cells whose first twelve weeks follow a trained model
    skipped: int = 0                        # days between the latest report and ``origin``, see :meth:`skip`

    def skip(self, days: int) -> "Baseline":
        """The same baseline from a later start. A scenario has nothing to work out before its first shock."""
        return replace(self, origin=self.dates[days], dates=self.dates[days:], stocks=self.stocks[days:], month_of=self.month_of[days:],
                       normal={k: v[days:] for k, v in self.normal.items()}, skipped=self.skipped + days)

    @cached_property
    def still_to_fall(self) -> np.ndarray:
        """How far stocks are above their lowest point still to come, on every day to the end of the year ahead: [day, region, product] in MMbbl."""
        return self.stocks - np.minimum.accumulate(self.stocks[::-1], axis=0)[::-1]

    def most(self, by_month: np.ndarray, days: int | None = None) -> np.ndarray:
        """The highest month in five years, at any time of year or only in the calendar months that the first ``days`` days touch. Zero where nothing was reported."""
        return _over(np.fmax, by_month if days is None else by_month[self._season(days)])

    def least(self, by_month: np.ndarray, days: int | None = None) -> np.ndarray:
        """The lowest month in five years, in the same way."""
        return _over(np.fmin, by_month if days is None else by_month[self._season(days)])

    def _season(self, days: int) -> np.ndarray:
        return self.months[np.unique(self.month_of[:days])].month.to_numpy() - 1

    def past_errors(self, days: int) -> np.ndarray:
        """Baseline errors by week from every past start whose outcome is known: [episode, week, region, product] in MMbbl."""
        weekly = self.errors[:, : min(-(-(self.skipped + days) // 7), WEEKS) + 1]
        return weekly[~np.isnan(weekly).any(axis=(1, 2, 3))]

    def by_day(self, weekly: np.ndarray, days: int) -> np.ndarray:
        """Weekly values that count from the latest report, as daily values from ``origin``. The first axis is time."""
        gone = self.skipped // 7                            # whole weeks before ``origin`` are not needed
        return daily(weekly[gone:])[self.skipped - 7 * gone :][: days + 1]

    def flow(self, line: str, days: int) -> np.ndarray:
        """A balance line as a daily rate, [day, region, product]."""
        return self.flows[line][self.month_of[:days]]

    def corridor(self, days: int) -> np.ndarray:
        return self.corridors[self.month_of[:days]]

    def balancing(self, days: int) -> np.ndarray:
        """What it takes for the flows to reproduce the stock path, in kb/d."""
        net = sum(sign * self.flow(line, days) for line, sign in LINES.items())
        return np.diff(self.stocks[: days + 1], axis=0) * 1000.0 - net


# ---------------------------------------------------------------------------
# Weekly stocks
# ---------------------------------------------------------------------------
def _position(dates: pd.DatetimeIndex) -> np.ndarray:
    """Weeks on a calendar with 52 slots in every year, so week 53 never causes a gap."""
    return dates.year.to_numpy() * WEEKS + season_week(dates) - 1


def _weekly_grid(series: dict, origin: pd.Timestamp) -> tuple[int, np.ndarray]:
    """Stocks by calendar slot, one column for each series. Returns the first slot and the values up to ``origin``."""
    frame = pd.DataFrame(series)
    frame = frame[frame.index <= origin]
    slots = frame.groupby(_position(frame.index)).mean()        # two Fridays can share the last slot of a year
    first, last = int(slots.index[0]), int(_position(pd.DatetimeIndex([origin]))[0])
    return first, slots.reindex(range(first, last + 1)).to_numpy(dtype=float)


def _earlier_years(grid: np.ndarray, at: np.ndarray) -> np.ndarray:
    """Values 1 to 5 years before each slot, as [slot..., year, series]. Missing where there is no history."""
    want = at[..., None] - WEEKS * np.arange(1, YEARS + 1)
    inside = (want >= 0) & (want < len(grid))
    return np.where(inside[..., None], grid[np.clip(want, 0, len(grid) - 1)], np.nan)


def _mean(a: np.ndarray, axis: int, least: int = 1) -> np.ndarray:
    """Mean that skips missing values, and is missing if fewer than ``least`` values exist."""
    count = np.sum(~np.isnan(a), axis=axis)
    return np.where(count >= least, np.nansum(a, axis=axis) / np.maximum(count, 1), np.nan)


def usual_change(grid: np.ndarray, start: np.ndarray, weeks: np.ndarray) -> np.ndarray:
    """Average change over the next ``weeks`` in the five years before each start, as [start, week, series]."""
    ahead = _earlier_years(grid, start[:, None] + weeks[None, :])
    here = _earlier_years(grid, start)[:, None]
    return _mean(ahead - here, axis=2)


def _measure_errors(grid: np.ndarray, first: int) -> np.ndarray:
    """Forecast minus outcome for every start since 2010 near this time of year, as [start, week, series].

    Weeks whose outcome is not known yet are missing.
    """
    last, weeks = len(grid) - 1, np.arange(WEEKS + 1)
    begin = max(int(HISTORY_FROM.year * WEEKS) - first, YEARS * WEEKS)
    starts = np.arange(begin, last)
    gap = (starts - last) % WEEKS
    starts = starts[np.minimum(gap, WEEKS - gap) <= SAME_SEASON_WEEKS]
    if not len(starts):
        return np.zeros((0, WEEKS + 1, grid.shape[1]))
    guess = grid[starts][:, None] + usual_change(grid, starts, weeks)
    at = starts[:, None] + weeks[None, :]
    outcome = np.where((at <= last)[..., None], grid[np.minimum(at, last)], np.nan)
    errors = guess - outcome
    return errors - _mean(errors, axis=0)[None]


def daily(weekly: np.ndarray) -> np.ndarray:
    """Straight lines between weekly points. The first axis is weeks and becomes days."""
    day = np.arange((len(weekly) - 1) * 7 + 1)
    week = np.minimum(day // 7, len(weekly) - 2)
    part = ((day - 7 * week) / 7.0).reshape(-1, *[1] * (weekly.ndim - 1))
    return weekly[week] * (1 - part) + weekly[week + 1] * part


# ---------------------------------------------------------------------------
# Monthly flows
# ---------------------------------------------------------------------------
def project(values: np.ndarray, months_ahead: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Monthly rates ahead of the last row of ``values`` ([month, ...]), and whether each series is reported now.

    A blank month is skipped, never counted as zero. A series with no value in the latest
    three months is treated as not reported, and its flow stays out of the balance.
    """
    n = len(values)
    recent = values[-RECENT_MONTHS:]
    known = ~np.isnan(recent)
    level = _mean(recent, axis=0)

    def usual(index: int) -> np.ndarray:
        """Five-year average for a calendar month, from the latest years that exist."""
        back = [index - 12 * k for k in range(1, YEARS + 3)]
        rows = [values[i] for i in back if 0 <= i < n][:YEARS]
        return _mean(np.array(rows), axis=0, least=MIN_YEARS) if rows else np.full(values.shape[1:], np.nan)

    base = _mean(np.array([np.where(known[-1 - j], usual(n - 1 - j), np.nan) for j in range(min(RECENT_MONTHS, n))]), axis=0)
    swing = np.array([np.nan_to_num(usual(n - 1 + int(k)) - base) for k in months_ahead])
    # A flow that is smaller than it used to be also moves less with the season.
    share = np.where(base > 1.0, np.clip(level / np.maximum(base, 1.0), 0.0, 1.0), 1.0)
    return np.nan_to_num(level + swing * share), known.any(axis=0)


def _over(best: np.ufunc, a: np.ndarray) -> np.ndarray:
    """The highest or the lowest value along the first axis. Missing values are skipped, and a series without any value gives zero."""
    return np.nan_to_num(best.reduce(a, axis=0))


def _extremes(values: np.ndarray, last: int) -> tuple[np.ndarray, np.ndarray]:
    """Highest and lowest value of each calendar month in the last five years, as [month, ...]. ``last`` is the calendar month of the last row."""
    window = values[-12 * YEARS:]
    month = (last - 1 - np.arange(len(window))[::-1]) % 12
    blank = np.full(values.shape[1:], np.nan)
    return tuple(np.stack([best.reduce(window[month == m], axis=0) if (month == m).any() else blank for m in range(12)]) for best in (np.fmax, np.fmin))


class _Months:
    """Monthly series as arrays on one calendar. Same numbers as ``analytics/balances.py``, read in a tenth of the time."""

    def __init__(self, repo: Repo, end: pd.Timestamp, count: int):
        self.repo, self.count, self.first = repo, count, end.year * 12 + end.month - count + 1

    def total(self, terms: list[tuple[int, str]]) -> np.ndarray:
        """Signed sum of series, given as (sign, key). Missing only where every term is missing."""
        out, known = np.zeros(self.count), np.zeros(self.count, dtype=bool)
        for sign, key in terms:
            if not self.repo.has(key):
                continue
            s = self.repo.get(key)
            at = s.index.to_numpy().astype("datetime64[M]").astype(int) + 1970 * 12 + 1 - self.first      # NumPy counts months from January 1970
            keep = (at >= 0) & (at < self.count)
            out[at[keep]] += sign * s.to_numpy()[keep]
            known[at[keep]] = True
        return np.where(known, out, np.nan)

    def line(self, line: str, product: str, region: str) -> np.ndarray:
        """One balance row, from its definition in the balance engine."""
        row = next((r for r in B.MONTHLY[product] if r.id == line), None)
        return self.total([(t.sign, f"M.{t.component}.{t.product}.{region}") for t in row.terms] if row else [])

    def stocks(self, product: str, region: str) -> np.ndarray:
        """Stocks at the end of each month, in MMbbl."""
        return self.total([(1, f"M.stocks_end.{product}.{region}")])

    def movement(self, mode: str, product: str, origin: str, destination: str) -> np.ndarray:
        return self.total([(1, f"M.move_{mode}.{p}.{destination}.{origin}") for p in PARTS.get(product, (product,))])


def _utilization(repo: Repo) -> pd.DataFrame:
    rows = {}
    for r in PADDS:
        freq = "W" if len(repo.series("W", "utilization", "CRUDE", r)) >= 60 else "M"      # weekly regional series start in June 2010
        rate, capacity = repo.series(freq, "utilization", "CRUDE", r), repo.series(freq, "capacity_operable", "CRUDE", r)
        if rate.empty or capacity.empty:
            continue
        year, five_years, smooth = (52, 260, 4) if freq == "W" else (12, 60, 1)
        average, today = rate.rolling(smooth).mean(), capacity.iloc[-1]
        # EIA changes the capacity every year. The best percentage of a smaller plant, applied to today's capacity, can be more than the region ever took in.
        taken = 100 * (rate * capacity / 100).rolling(smooth).mean().tail(five_years).max() / today
        rows[r] = {"now": average.iloc[-1], "low": rate.tail(year).min(), "high": rate.tail(year).max(), "best": min(average.tail(five_years).max(), taken),
                   "capacity": today, "through": rate.index[-1], "freq": freq}
    return pd.DataFrame(rows).T.reindex(PADDS)


# ---------------------------------------------------------------------------
# A trained weekly model, where there is one
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ModelPath:
    """What the trained weekly model says about one region and product."""

    name: str                               # "average of the best three"
    version: str
    weeks: list[int]
    median: list[float]                     # MMbbl
    radius: list[float]                     # half-width of the model's 80% band, from its own past errors
    misses: dict[int, tuple[float, float]]  # weeks ahead -> average miss in the test years, for the method in use and for the best simple rule


def model_stamp() -> tuple[str, ...]:
    """Changes when the weekly models are retrained. Empty if there are none."""
    try:
        from ..forecasting.registry import Registry

        return tuple(s for s in Registry().stamp() if s.startswith("stocks"))
    except Exception:                       # no forecasting module, or nothing trained yet
        return ()


def model_paths(repo: Repo) -> dict[tuple[str, str], ModelPath]:
    """The trained model's forecast for every region and product that has one.

    A missing or broken model never stops a scenario. The seasonal method takes over and the
    response says which method each path uses.
    """
    if not model_stamp():
        return {}
    try:
        return _model_paths(repo)
    except Exception as exc:
        log.warning("The weekly model could not be used for the scenario baseline: %s: %s", type(exc).__name__, exc)
        return {}


def _model_paths(repo: Repo) -> dict[tuple[str, str], ModelPath]:
    from ..forecasting.features import FeatureBuilder
    from ..forecasting.models import MODELS
    from ..forecasting.registry import Registry
    from ..forecasting.targets import find_target
    from ..forecasting.validation import ERROR_WEEKS, conformal_radius
    from ..forecasting.weekly import levels

    registry, features, origin = Registry(), FeatureBuilder(repo), repo.latest_period("W")
    # After a new report and before the next training, the models run on the new data. Only the last week counts here,
    # so a shorter history gives the same forecasts in half the time.
    features.weeks = features.weeks[-MODEL_WEEKS:]
    bundle = registry.current("stocks")
    live = origin >= pd.Timestamp(bundle.card["trained_through"])
    targets = {(r, p): find_target("stocks", p, r) for r in PADDS for p in CORE_PRODUCTS}
    past = bundle.table("backtest", filters=[("key", "in", [t.key for t in targets.values()])])
    past = past[past["week"] <= origin].sort_values("week")
    rows = dict(tuple(past.groupby(["key", "horizon"])))

    out = {}
    for cell, target in targets.items():
        found = {h: x for h, x in levels(repo, target, registry, features).items() if np.isfinite(x)}
        if not found:
            continue
        radius, misses, names = [], {}, []
        for h in found:
            entry, table = bundle.entry(target.key, h), rows[target.key, h]
            model = entry["model"] if live else entry["chosen"]             # a replay must not know which model did better later
            known = np.searchsorted(table["week"].to_numpy(), (origin - pd.offsets.Week(h)).to_datetime64(), side="right")
            said, actual, scale = (table[c].to_numpy(dtype=float) for c in (model, "actual", "scale"))
            errors = (said[:known] - actual[:known]) / scale[:known]
            radius.append(conformal_radius(errors[~np.isnan(errors)][-ERROR_WEEKS:], 0.8) * float(scale[-1]))
            names.append(MODELS[model].name)
            if live:
                misses[h] = (entry["test"]["mae" if model == entry["chosen"] else "rule_mae"], entry["test"]["rule_mae"])
        out[cell] = ModelPath(max(names, key=names.count).lower(), bundle.version, list(found), list(found.values()), radius, misses)
    return out


def _bend(path: np.ndarray, weeks: list[int], median: list[float]) -> np.ndarray:
    """Move a seasonal path so that it goes through the model's medians and keeps its shape elsewhere."""
    gap = np.r_[0.0, np.array(median) - path[weeks]]
    return path + np.interp(np.arange(len(path)), np.r_[0, weeks], gap)


def _rescale(errors: np.ndarray, weeks: list[int], radius: list[float]) -> np.ndarray:
    """Stretch past errors so that their 80% width matches the model's own interval at each horizon."""
    spread = np.nanquantile(np.abs(errors[:, weeks]), 0.8, axis=0) if len(errors) else np.ones(len(weeks))
    want = np.array(radius) / np.maximum(spread, 1e-9)
    good = np.isfinite(want)
    if not good.any():
        return errors
    factor = np.interp(np.arange(errors.shape[1]), np.array(weeks)[good], want[good])
    return errors * factor[None, :]


# ---------------------------------------------------------------------------
# Putting it together
# ---------------------------------------------------------------------------
def build(repo: Repo) -> Baseline:
    """Work out the baseline from everything ``repo`` can see."""
    stocks = {(r, p): B.stock_series(repo, p, r, "W") for r in PADDS for p in CORE_PRODUCTS}
    national = {("US", p): repo.series("W", "stocks_commercial" if p == "CRUDE" else "stocks_end", p, "US") for p in CORE_PRODUCTS}
    missing = [f"{PRODUCTS[p].short} in {r}" for (r, p), s in stocks.items() if s.empty]
    if missing:
        raise LookupError(f"A scenario needs weekly stocks for every region. There are none for {missing[0]}.")
    origin = max(s.index[-1] for s in stocks.values())
    first, grid = _weekly_grid({**stocks, **national}, origin)
    if len(grid) < (YEARS + 1) * WEEKS:
        raise LookupError(f"A scenario needs six years of weekly stocks before its start. The data available on {origin:%d %B %Y} does not reach that far back.")
    shape, cells = (len(PADDS), len(CORE_PRODUCTS)), len(stocks)
    here, weeks = np.array([len(grid) - 1]), np.arange(WEEKS + 1)
    last = np.array([s.iloc[-1] for s in stocks.values()])
    path = last + np.nan_to_num(usual_change(grid, here, weeks)[0][:, :cells])
    errors = _measure_errors(grid, first)[:, :, :cells]

    models = model_paths(repo)
    for (r, p), m in models.items():
        i = PADDS.index(r) * shape[1] + CORE_PRODUCTS.index(p)
        path[:, i] = _bend(path[:, i], m.weeks, m.median)
        errors[:, :, i] = _rescale(errors[:, :, i], m.weeks, m.radius)

    earlier = _earlier_years(grid, here[0] + weeks)              # [week, year, series]
    enough = np.sum(~np.isnan(earlier), axis=1) >= MIN_YEARS
    normal = {"avg": _mean(earlier, axis=1, least=MIN_YEARS)}
    for name, fn, blank in (("min", np.min, np.inf), ("max", np.max, -np.inf)):
        normal[name] = np.where(enough, fn(np.where(np.isnan(earlier), blank, earlier), axis=1), np.nan)
    regions = (len(PADDS) + 1, shape[1])

    since = min(HISTORY_FROM, origin - pd.DateOffset(years=10))             # ten years at least, for runs that start in the past
    window = {k: s[s.index >= since] for k, s in stocks.items()}
    dates = pd.date_range(origin, periods=MAX_DAYS + 1, freq="D")
    months = pd.date_range(dates[1] + pd.offsets.MonthEnd(0), dates[-1] + pd.offsets.MonthEnd(0), freq="ME")
    monthly = _monthly(repo, months)
    return Baseline(
        origin=origin, dates=dates, stocks=daily(path).reshape(-1, *shape), months=months, month_of=months.searchsorted(dates[1:] + pd.offsets.MonthEnd(0)),
        floor=np.array([s.min() for s in window.values()]).reshape(shape), floor_date=np.array([s.idxmin() for s in window.values()]).reshape(shape),
        floor_since=since.year, oldest_low=np.array([s.min() for s in stocks.values()]).reshape(shape),
        ceiling=np.array([s.max() for s in window.values()]).reshape(shape), normal={k: daily(v).reshape(-1, *regions) for k, v in normal.items()},
        errors=errors.reshape(len(errors), WEEKS + 1, *shape), utilization=_utilization(repo), models=models, **monthly)


def _monthly(repo: Repo, months: pd.DatetimeIndex) -> dict:
    """Every flow, by month ahead. Net receipts come from the corridors, so they cancel out across regions."""
    end = repo.latest_period("M")
    read = _Months(repo, end, 12 * (YEARS + 3))
    ahead = np.array([(m.year - end.year) * 12 + m.month - end.month for m in months])
    n, k = shape = (len(PADDS), len(CORE_PRODUCTS))
    flows, reported, recent, highest, lowest = {}, {}, {}, {}, {}
    for line in LINES:
        table = np.stack([read.line(line, p, r) for r in PADDS for p in CORE_PRODUCTS], axis=1)
        highest[line], lowest[line] = (x.reshape(12, *shape) for x in _extremes(table, end.month))
        if line == "net_receipts":
            reported[line] = np.ones(shape, dtype=bool)
            continue
        rates, now = project(table, ahead)
        rates = np.where(now, np.maximum(rates, 0.0) if line in GROSS else rates, 0.0)
        flows[line], reported[line], recent[line] = rates.reshape(-1, *shape), now.reshape(shape), table[-RECENT_MONTHS:].reshape(-1, *shape)

    moves = {mode: np.full((read.count, n, n, k), np.nan) for mode in ("all", *MODES)}
    for mode, table in moves.items():
        for o, d, p in np.ndindex(n, n, k):
            if o != d:
                table[:, o, d, p] = read.movement(mode, CORE_PRODUCTS[p], PADDS[o], PADDS[d])
    rates, now = project(moves["all"], ahead)
    corridors = np.where(now, np.maximum(rates, 0.0), 0.0)
    flows["net_receipts"] = corridors.sum(axis=1) - corridors.sum(axis=2)
    moved = moves["all"][-RECENT_MONTHS:]
    recent["net_receipts"] = np.where(np.isnan(moved).all(axis=(1, 2))[:, None], np.nan, np.nansum(moved, axis=1) - np.nansum(moved, axis=2))
    high, low = _extremes(moves["all"], end.month)
    together = _extremes(np.nansum(moves["all"][..., SHARE_A_ROUTE], axis=-1), end.month)[0]
    by_mode = {mode: np.nan_to_num(_mean(moves[mode][-RECENT_MONTHS:], axis=0)) for mode in MODES}
    total = sum(by_mode.values())
    return dict(flows_through=end, flows=flows, reported=reported, recent=recent, highest=highest, lowest=lowest, corridors=corridors, corridor_highest=high, corridor_lowest=low, route_highest=together,
                modes={mode: np.divide(x, total, out=np.zeros_like(x), where=total > 0) for mode, x in by_mode.items()})


_lock = threading.RLock()


def once(repo: Repo, kind: str, key: tuple, make: Callable[[], T], keep: int = 32) -> T:
    """Work something out once for each dataset and point in time, and keep the ``keep`` results of a kind that were asked for last.

    The cache belongs to the dataset in memory, so it disappears when a refresh replaces the dataset.
    """
    key = (repo.as_of, *key)
    with _lock:
        store = repo.worked_out("scenario").setdefault(kind, {})
        found = store.pop(key) if key in store else make()
        while len(store) >= keep:
            store.pop(next(iter(store)))
        store[key] = found                              # at the end of the line, so what is in use stays
        return found


def get_baseline(repo: Repo) -> Baseline:
    """The baseline for this dataset, point in time and set of trained models."""
    return once(repo, "baseline", (model_stamp(),), lambda: build(repo), keep=4)
