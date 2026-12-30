"""The figures of an autopsy: weekly lines, prices, routes and refining districts around one date.

Each kind knows how it behaved before the event, so the steps can say how unusual a change was:
weekly and monthly figures carry an expected path (``autopsy_paths``), and prices carry the usual
size of a change over as many days.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

import numpy as np
import pandas as pd

from ..core.taxonomy import PRODUCTS, REFINING_DISTRICTS, REGIONS, DataClass
from ..store.curated import MissingTable
from ..store.repo import Repo
from . import autopsy_paths as AP
from . import flow_data as FD
from . import flows
from . import pricing as P
from . import replay as R
from . import signal_features as F

BEFORE = 26                             # weeks on the charts before the event
SMALL_ROUTE = 20.0                      # kb/d; a smaller route is noise in EIA's survey
ROUTE_SHARE = 0.01                      # of US use; a smaller gap on one route does not matter
TRADE_SHARE = 0.02                      # of what a region makes; a smaller gap in its imports or exports does not move its market
LIST_MONTHS = 42                        # months of a list without which its routes have no expected path
SMALL_DISTRICT = 0.10                   # of the capacity around it; one plant decides the figures of a smaller district
BIG_MOVE = 3.0                          # times the usual price change
RARE_MOVE = 10.0                        # percent of earlier stretches; when more of them saw such a change, it is large but not unusual
PRICE_YEARS, ENOUGH_STRETCHES = 5, 40   # years of earlier stretches to compare with, and how many it takes to say something
FAR_OFF = 0.25                          # a price stands far from its usual level when it did so on no more than this share of the year before
WAY_BACK = 0.75                         # of a change that must lead back to the usual level; with less, the price swung past it into a new strain
#: A figure is not judged when it leaves its path this often in ordinary times (percent of earlier eight-week stretches).
JUMPY = 20.0


# ---------------------------------------------------------------------------
# Weekly figures
# ---------------------------------------------------------------------------
@dataclass(frozen=True, eq=False)              # compared by identity: arrays have no simple equality
class Track:
    """One weekly figure around the event, with its expected path."""

    measure: str
    product: str
    region: str
    unit: str
    key: str | None                     # published series, or None when BARREL works it out from several
    known: np.ndarray                   # every value used, up to the last week before the event
    path: AP.Path | None                # None when earlier data is too short

    @property
    def id(self) -> str:
        return f"{self.measure}.{self.product}.{self.region}"

    @property
    def name(self) -> str:
        """Inside a sentence: "Gulf Coast gasoline stocks"."""
        if self.region == "CUSHING":
            return "Cushing crude stocks"
        return "releases from the strategic reserve" if self.measure == "spr_release" else R.phrase(self.product, self.region, self.measure)

    @property
    def plural(self) -> bool:
        return self.measure not in {"production", "utilization", "demand", "outflow"}

    @property
    def last(self) -> float:
        """The figure of the last week before the event."""
        return float(self.known[-1])

    @property
    def data_class(self) -> DataClass:
        return DataClass.REPORTED if self.key else DataClass.DERIVED

    @property
    def group(self) -> str:
        """What kind of activity it measures."""
        if self.measure == "production" and self.product == "CRUDE":
            return "wells"
        groups = {"stocks": "stocks", "demand": "demand", "imports": "trade", "exports": "trade", "outflow": "outflow", "spr_release": "reserve"}
        return groups.get(self.measure, "refining")

    @property
    def steady(self) -> bool:
        """Whether leaving the path says anything. Some small flows jump about all the time."""
        return self.path is not None and self.path.false_alarms is not None and self.path.false_alarms <= JUMPY

    def abnormal(self, within: int) -> bool:
        """Whether a steady figure left its path within so many weeks."""
        return self.steady and self.path.first is not None and self.path.first < within


#: The smallest gap that matters: a share of the level, and never less than the second figure.
_FLOORS = {"stocks": (0.03, 0.2), "utilization": (0.0, 3.0)}


class Reader:
    """Weekly series on one unbroken index. ``F.lines`` starts in 2003, which is too late to judge the storms of 2005."""

    def __init__(self, repo: Repo, index: pd.DatetimeIndex, base: int):
        self.repo, self.index, self.base, self._kept = repo, index, base, {}

    def series(self, key: str) -> np.ndarray:
        if key not in self._kept:
            s, out = self.repo.get(key, start=self.index[0], end=self.index[-1]), np.full(len(self.index), np.nan)
            out[((s.index - self.index[0]).days // 7).to_numpy()] = s.to_numpy()
            self._kept[key] = out
        return self._kept[key]

    def values(self, measure: str, product: str, region: str) -> tuple[np.ndarray, str | None]:
        """One figure and the series behind it."""
        if measure == "stocks":
            key = F.stock_key(product, region)
            return self.series(key), key
        if measure == "utilization":
            key = f"W.utilization.CRUDE.{region}"
            return self.series(key), key
        if measure == "spr_release":                                     # the fall in the reserve, as a daily rate
            return -np.r_[np.nan, np.diff(self.series("W.stocks_spr.CRUDE.US"))] * 1000.0 / 7.0, None
        if measure == "outflow":
            change = np.r_[np.nan, np.diff(self.values("stocks", product, region)[0])] * 1000.0 / 7.0
            return self.values("production", product, region)[0] + self.values("imports", product, region)[0] - change, None
        if measure == "production" and product == "GASOLINE":            # finished gasoline less the components blended into it
            return self.series(f"W.refinery_production.GASOLINE_FIN.{region}") - self.series(f"W.refinery_inputs.GASOLINE_BC.{region}"), None
        key = f"W.refinery_inputs.CRUDE.{region}" if measure == "runs" else F.series_keys(product, region)[measure]
        return self.series(key), key

    def track(self, measure: str, product: str, region: str, ahead: int, until: int) -> Track | None:
        values, key = self.values(measure, product, region)
        if not np.isfinite(values[self.base]):
            return None
        share, least = _FLOORS.get(measure, (0.05, self._least(product, region) if measure in {"imports", "exports"} else 20.0))
        path = AP.follow(values, self.base, ahead, flow=measure != "stocks", floor=max(share * abs(values[self.base]), least), until=until)
        unit = "MMbbl" if measure == "stocks" else "%" if measure == "utilization" else FD.UNIT
        return Track(measure, product, region, unit, key, values[: self.base + 1], path)

    def _least(self, product: str, region: str) -> float:
        """The smallest gap in imports or exports that matters beside the region's own output."""
        made = self.values("runs" if product == "CRUDE" else "production", product, region)[0][self.base]
        return max(SMALL_ROUTE, TRADE_SHARE * float(np.nan_to_num(made)))


# ---------------------------------------------------------------------------
# Prices
# ---------------------------------------------------------------------------
@dataclass(frozen=True, eq=False)              # compared by identity: arrays have no simple equality
class Quote:
    """One price from the last day before the event, or one weekly pump price."""

    id: str
    name: str
    unit: str
    kind: str                           # price | spread | retail
    group: str                          # flat | location | crude | product | crack | margin | retail
    key: str | None
    shown: pd.Series                    # for the chart: from before the event to well after it
    after: pd.Series                    # from the last day before the event; the first entry is that day
    usual: np.ndarray                   # usual size of a change over 0, 1, 2 ... entries, in the year before
    level: float                        # the usual level: the middle of the year before
    beyond: float                       # share of that year in which the price stood at least as far from this level as on the last day before the event
    earlier: np.ndarray                 # the largest change in earlier stretches as long as the window, each as a multiple of what was usual then
    steps: tuple[int, ...]              # entries after which to read the change
    window: int                         # entries in which a change can belong to the event

    @property
    def start(self) -> float:
        return float(self.after.iloc[0])

    @property
    def data_class(self) -> DataClass:
        return DataClass.REPORTED if self.key else DataClass.DERIVED

    @property
    def crude_only(self) -> bool:
        """Whether it speaks about crude alone. Then it is background in the story of a fuel."""
        return self.group == "crude" or (self.group == "flat" and P.PRICES[self.id].product == "CRUDE")

    def change(self, n: int) -> float | None:
        return float(self.after.iloc[n]) - self.start if n < len(self.after) else None

    def times(self, n: int) -> float | None:
        """The change after ``n`` entries as a multiple of the usual change over as many entries."""
        change, usual = self.change(n), self.usual[n] if n < len(self.usual) else 0.0
        return None if change is None or not usual > 0 else abs(change) / float(usual)

    @cached_property
    def peak(self) -> int:
        """The entry furthest from the start, within the window."""
        return int(np.argmax(np.abs(self.after.to_numpy()[: self.window + 1] - self.start)))

    @cached_property
    def rare(self) -> float | None:
        """Percent of earlier stretches of the same length whose largest change was at least as many times the usual one. None with too few of them.

        The largest of many changes is always larger than the middle one. So a multiple alone says little: in ordinary times more than
        a quarter of all prices reach three times the usual change within the window.
        """
        times = self.times(self.peak)
        if times is None or len(self.earlier) < ENOUGH_STRETCHES:
            return None
        return 100.0 * float((self.earlier >= times - 1e-9).mean())

    @property
    def big(self) -> bool:
        """Whether it moved far more than it often does: a large multiple that few earlier stretches reached."""
        return self.large and (self.rare is None or self.rare <= RARE_MOVE)

    @property
    def large(self) -> bool:
        return (self.times(self.peak) or 0.0) >= BIG_MOVE

    @cached_property
    def eased(self) -> bool:
        """Whether the largest change brought the price back from an unusual height or low. That tells of the end of a strain, not of a new one."""
        change = self.change(self.peak)
        return self.beyond <= FAR_OFF and bool((self.level - self.start) * np.sign(change) >= WAY_BACK * abs(change) > 0)

    @property
    def high(self) -> bool:
        """Whether the price stood above its usual level before the event."""
        return self.start > self.level

    @cached_property
    def half(self) -> pd.Timestamp:
        """The first day on which the price had made half of its largest change."""
        top = self.change(self.peak)
        return self.after.index[int(np.argmax((self.after.to_numpy() - self.start) * np.sign(top) >= abs(top) / 2))]

    @cached_property
    def back(self) -> pd.Timestamp | None:
        """The first day after the peak from which the change stayed inside the usual size for a week."""
        if self.times(self.peak) is None:
            return None
        usual = np.r_[self.usual, np.full(max(len(self.after) - len(self.usual), 0), self.usual[-1])][: len(self.after)]
        inside = np.abs(self.after.to_numpy() - self.start) <= usual
        run = 1 if self.kind == "retail" else 5
        return next((self.after.index[i] for i in range(self.peak + 1, len(inside) - run + 1) if inside[i: i + run].all()), None)


@dataclass(frozen=True)
class _Pace:
    """How one kind of price is read: entries in a year, on the chart before and after, in the window, and at which to read the change."""

    year: int
    before: int
    after: int
    window: int
    steps: tuple[int, ...]


def quotes(repo: Repo, ids: tuple[str, ...], product: str, start: pd.Timestamp, weeks: int, window: int, until: pd.Timestamp | None = None) -> list[Quote]:
    """The chosen prices and differences, and the pump price of the product.

    ``window`` counts trading days. A change on or after ``until`` does not count, because the next event was news by then.
    """
    out, daily = [], _Pace(250, 5 * BEFORE, 5 * weeks, window, (1, 5, 20))
    for id in ids:
        d = P.definition(id)
        flat = isinstance(d, P.PriceDef)
        out.append(_quote(P.daily(repo, id), start, until, daily, id=id, name=d.name, unit=d.unit, kind="price" if flat else "spread",
                          group="flat" if flat else d.group, key=d.key if flat else None))
    if (pump := R.RETAIL.get(product) or R.RETAIL.get(PRODUCTS[product].parent or "")) is not None:
        id, name, key = pump
        pace = _Pace(52, BEFORE, weeks, window // 5 + 3, (1, 2, 4))      # pump prices follow wholesale prices by some weeks
        out.append(_quote(repo.get(key), start, until, pace, id=id, name=name, unit="$/gal", kind="retail", group="retail", key=key))
    return [q for q in out if q is not None]


def _quote(s: pd.Series, start: pd.Timestamp, until: pd.Timestamp | None, pace: _Pace, **about) -> Quote | None:
    s = s.dropna()
    at = int(s.index.searchsorted(start)) - 1                            # the last day before the event
    if at < pace.year or at + 1 >= len(s) or (start - s.index[at]).days > 14:
        return None
    window = pace.window if until is None else max(1, min(pace.window, int(s.index.searchsorted(until)) - 1 - at))
    past = s.to_numpy()[: at + 1]
    year = past[-pace.year:]
    level = float(np.median(year))
    return Quote(shown=s.iloc[max(at - pace.before, 0): at + pace.after + 1], after=s.iloc[at: at + pace.after + 1], usual=_usual(past, max(window, pace.steps[-1]), pace.year),
                 level=level, beyond=float(np.mean(np.abs(year - level) >= abs(year[-1] - level))), earlier=_stretches(past, window, pace.year), steps=pace.steps, window=window,
                 **about)


def _usual(past: np.ndarray, most: int, year: int) -> np.ndarray:
    """The middle size of a change over 0, 1, 2 ... entries, among the changes that ended in the year before the event."""
    first = max(len(past) - year, min(most, len(past) - year // 4))
    ends, back = np.arange(first, len(past)), np.arange(min(most, first) + 1)
    return np.median(np.abs(past[ends][:, None] - past[ends[:, None] - back[None, :]]), axis=0)


def _stretches(past: np.ndarray, window: int, year: int) -> np.ndarray:
    """The largest change in each earlier stretch of ``window`` entries, as a multiple of the usual change over as many entries in the year before that stretch.

    The stretches begin every week in the five years before the event, and all of them end before it. So the event is held against
    the same calculation at other times.
    """
    last = len(past) - 1 - window
    starts = np.arange(last, max(year - 1 + window, last - PRICE_YEARS * year) - 1, -max(1, year // 50))
    if not len(starts):
        return np.empty(0)
    path = np.abs(past[starts[:, None] + np.arange(1, window + 1)] - past[starts][:, None])
    n = path.argmax(axis=1) + 1
    ends = starts[:, None] - np.arange(year)
    usual = np.median(np.abs(past[ends] - past[ends - n[:, None]]), axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = path.max(axis=1) / usual
    return out[~np.isnan(out)]


# ---------------------------------------------------------------------------
# Monthly figures
# ---------------------------------------------------------------------------
@dataclass(frozen=True, eq=False)              # compared by identity: arrays have no simple equality
class Monthly:
    """A route between regions, or the utilization of one refining district, by month."""

    id: str
    name: str
    unit: str
    kind: str                           # domestic | import | export | district
    origin: str | None
    destination: str | None
    keys: tuple[str, ...]
    data_class: DataClass
    path: AP.Path
    size: float = 1.0                   # capacity of a district, in kb/d
    way: str = ""                       # a route inside a sentence: "from the Gulf Coast to the East Coast"


def _month_row(index: pd.DatetimeIndex, start: pd.Timestamp) -> int:
    """The last full month before the event."""
    return int(index.searchsorted(start - pd.offsets.MonthEnd(1), side="right")) - 1


def routes(repo: Repo, product: str, start: pd.Timestamp, ahead: int, near: frozenset[str]) -> tuple[pd.DatetimeIndex, list[Monthly]]:
    """Every route to or from the regions in ``near`` that is large enough to matter, with its expected path, and the months after the event."""
    try:
        g = FD.grid(repo, product)
    except MissingTable:
        raise
    except LookupError:                                                                  # EIA reports no routes for this product
        return pd.DatetimeIndex([]), []
    base = _month_row(g.index, start)
    months = g.index[base + 1: base + 1 + ahead]
    if base < 0 or not len(months):
        return pd.DatetimeIndex([]), []
    floor, out = _route_floor(repo, product, g.index[base]), []
    for edge, column in _with_history(g, base):
        lately = column[max(base - 2, 0): base + 1 + len(months)]
        if near.isdisjoint((edge.origin, edge.destination)) or np.nan_to_num(lately).max(initial=0.0) < SMALL_ROUTE:
            continue
        path = AP.follow(column, base, len(months), flow=True, floor=floor, rhythm=AP.MONTHLY)
        if path is not None:
            name, way = f"{_end(edge, edge.origin)} to {_end(edge, edge.destination)}", f"from {_inside(edge, edge.origin)} to {_inside(edge, edge.destination)}"
            cls = DataClass.REPORTED if len(edge.keys) == 1 else DataClass.DERIVED                 # a part of the world with one country in it, such as Mexico, is one published series
            out.append(Monthly(edge.id, f"{name[0].upper()}{name[1:]}", FD.UNIT, edge.kind, edge.origin, edge.destination, edge.keys, cls, path, way=way))
    return months, out


def _with_history(g: FD.Grid, base: int) -> list[tuple[FD.Edge, np.ndarray]]:
    """Every route with its monthly volumes. A path needs some years of figures, so soon after EIA's regional lists of countries began, its national list serves."""
    chosen = flows.select(g)
    out = list(zip(chosen.edges, chosen.columns))
    for kind in ("import", "export"):
        since = R.regional_since(g, kind)
        if since is not None and base - since < LIST_MONTHS and (whole := R.national(g, kind)):
            out = [x for x in out if x[0].kind != kind] + whole
    return out


def _route_floor(repo: Repo, product: str, month: pd.Timestamp) -> float:
    """The smallest gap that matters on one route: one percent of what the country uses."""
    key = "M.refinery_inputs.CRUDE.US" if product == "CRUDE" else f"M.product_supplied.{'GASOLINE_FIN' if product == 'GASOLINE' else product}.US"
    used = repo.get(key, end=month).tail(12).mean()
    return max(SMALL_ROUTE, ROUTE_SHARE * float(used)) if np.isfinite(used) else SMALL_ROUTE


def _end(edge: FD.Edge, id: str) -> str:
    name = flows.end_name(edge, id)
    return {"US": "the United States", "United States": "the United States", "Other": "other countries"}.get(name, name)


def _inside(edge: FD.Edge, id: str) -> str:
    """The same place inside a sentence: "the Gulf Coast", "the Middle East", "Canada"."""
    name = _end(edge, id)
    return FD.in_text(id) if id in REGIONS else f"the {name}" if name in {"Caribbean", "Mediterranean", "Middle East"} else name


def districts(repo: Repo, area: str, start: pd.Timestamp, ahead: int) -> list[Monthly]:
    """Monthly utilization of the large refining districts inside one PADD. They are the finest regions that EIA publishes."""
    size = {d.id: float(repo.get(f"M.capacity_operable.CRUDE.{d.id}", end=start).tail(1).sum()) for d in REFINING_DISTRICTS.values() if d.parent == area}
    out = []
    for d in (d for d in size if size[d] >= SMALL_DISTRICT * sum(size.values())):
        key = f"M.utilization.CRUDE.{d}"
        s = repo.get(key)
        if s.empty:
            continue
        s = s.reindex(pd.date_range(s.index[0], s.index[-1], freq="ME"))
        base = _month_row(s.index, start)
        if base < 0 or base + 1 >= len(s):
            continue
        path = AP.follow(s.to_numpy(), base, min(ahead, len(s) - base - 1), flow=True, floor=5.0, rhythm=AP.MONTHLY)
        if path is not None:
            out.append(Monthly(d, REFINING_DISTRICTS[d].short.removesuffix(" district"), "%", "district", None, None, (key,), DataClass.REPORTED, path, size[d]))
    return out
