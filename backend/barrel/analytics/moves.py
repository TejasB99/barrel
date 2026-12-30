"""Large moves in the record, so an autopsy can start from the data as well as from a documented event.

* **Stocks**: the change over four weeks, against the same weeks of the five years before. The size of
  the surprise is the part that the time of year does not explain, as a percent of normal stocks.
* **Price differences**: the change over four weeks of the weekly average, against the usual size of
  such changes in the five years before.

Each move is judged with data up to its own week. The list as a whole is hindsight, because it picks
the largest moves of all years.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..core.taxonomy import CORE_PRODUCTS, PRODUCTS, REGIONS, DataClass, find_region
from ..store.edition import left_out
from ..store.repo import Repo
from . import brief_text as X
from . import events as E
from . import pricing as P
from . import replay as R
from . import signal_features as F

WEEKS = 4                               # length of a move
APART = 13                              # weeks between two moves of the same figure in the same direction
HISTORY = 260                           # weeks that say what is usual for a price difference
PRICE_TIMES = 5.0                       # times the usual four-week move
PRICE_FLOOR = {"c/gal": 5.0, "$/bbl": 2.0}
SMALLEST = 1.0                          # percent of normal US stocks of the product; a smaller surprise does not move the market
#: The price differences to search: places, crude grades and products against each other. Cracks follow the same prices, so they are left out.
PRICE_GROUPS = ("location", "crude", "product")
#: Regions of the markets with a product price. Crude differences speak about the whole country.
PLACES = {"New York Harbor": "P1", "US Gulf Coast": "P3", "Los Angeles": "P5"}
_STOCKS = (f"A stock move is a change over {WEEKS} weeks that stands at least three times as far from the usual change for the time of year as normal. "
           f"The surprise must reach {SMALLEST:.0f}% of the country's normal stocks of the product. ")
_PRICES = f"A price move is a change over {WEEKS} weeks in the weekly average of a price difference that is at least {PRICE_TIMES:.0f} times the usual one. "
_APART = f"Two rises, or two falls, of the same figure lie at least {APART} weeks apart."
METHOD = _STOCKS + _PRICES + _APART
#: The public edition has no price differences to search.
PUBLIC_METHOD = _STOCKS + _APART
NOTE = ("BARREL judges each move with data up to its own week. The list itself is hindsight, because it picks the largest moves of all years. "
        "An event of the same weeks may have nothing to do with a move.")
BEFORE, AFTER = 12, 26                  # weeks to replay around a move


@dataclass(frozen=True)
class Move:
    id: str
    kind: str                           # stocks | price
    product: str
    region: str
    measure: str                        # stocks, or the id of a price difference
    name: str                           # "East Coast distillate stocks"
    unit: str
    base: pd.Timestamp                  # the week before the move began
    week: pd.Timestamp                  # the week that ended it
    value: float                        # after the move
    change: float
    usual: float                        # stocks: usual change for the time of year. Prices: usual size of a change
    size: float                         # stocks: surprise as a percent of normal stocks. Prices: times the usual change
    score: float | None                 # stocks: robust z-score of the change
    key: str | None
    large: bool                         # false for a move that the user picked and that is ordinary

    @property
    def title(self) -> str:
        return f"{self.name} {'rose' if self.change > 0 else 'fell'} {X.amount(self.change, self.unit)} in {X.count(WEEKS)} weeks"

    @property
    def data_class(self) -> DataClass:
        return DataClass.DERIVED

    @property
    def text(self) -> str:
        """How unusual the move was, in one sentence."""
        if self.kind == "price":
            return f"The usual change over {X.count(WEEKS)} weeks was {X.amount(self.usual, self.unit)}, so this one was {self.size:.0f} times as large."
        small = X.is_zero(self.usual, self.unit)
        usual = "Stocks usually change little at that time of year" if small else \
            f"Stocks usually {'rise' if self.usual > 0 else 'fall'} {X.amount(self.usual, self.unit)} at that time of year"
        return f"{usual}. The surprise came to {self.size:.0f}% of normal stocks."


def large(repo: Repo, product: str | None = None, region: str | None = None, kind: str | None = None) -> list[Move]:
    """Every large move, the largest surprise first within each kind, and the two kinds in turn."""
    from . import anomalies as A

    R.need_history(repo, "The list of large moves")
    judged = repo.latest_period("W") >= A.HISTORY_START                  # an earlier view has prices, and no judged stocks yet
    found = F.cached(repo, ("large moves",), lambda: (_stock_moves(repo) if judged else [], _price_moves(repo)))
    fits = lambda m: (product is None or m.product == product or (product in PRODUCTS and PRODUCTS[product].parent == m.product)
                      or PRODUCTS[m.product].parent == product) and (region is None or m.region == region)
    stocks, prices = ([m for m in rows if fits(m)] for rows in found)
    if kind:
        return stocks if kind == "stocks" else prices
    turns = [m for pair in zip(stocks, prices) for m in pair]
    return turns + stocks[len(prices):] + prices[len(stocks):]


def find(repo: Repo, id: str) -> Move:
    """A move by its id, such as ``move:DISTILLATE.P1.stocks:2022-05-27``. It may be one that the list leaves out."""
    try:
        _, what, day = id.split(":")
        week = E.week_of(day)
    except ValueError:
        raise LookupError(f"BARREL cannot read this move: {id[:80]}.") from None
    if week > repo.latest_period("W"):
        raise LookupError("The data ends before this move.")
    if what in P.SPREADS:
        return _price_move(repo, what, week)
    product, _, rest = what.partition(".")
    region = rest.removesuffix(".stocks")
    if not rest.endswith(".stocks") or product not in CORE_PRODUCTS or not (region in REGIONS or region == "CUSHING"):
        raise LookupError(f"BARREL does not know this figure: {what[:60]}.")
    return _stock_move(repo, product, region, week)


def alongside(library: E.Library, move: Move, day: str | None = None) -> list[E.Event]:
    """Documented events that began during the move, or up to four weeks before it, and that touch its product and region.

    An earlier view knows where an event happened. Which other regions felt it is hindsight, so there it links fewer events. And an
    event with an inexact start counts there only once it had begun for certain.
    """
    first, last = (move.base - pd.Timedelta(weeks=WEEKS)).date().isoformat(), move.week.date().isoformat()
    near = {move.region, "US"} | ({area.parent} if (area := find_region(move.region)) and area.parent else set())
    found = [e for e in library.events if first <= e.start and (e.opens if day is None else e.start) <= last and e.category != "sale" and E.concerns(e, move.product)
             and near & set(e.regions if day is None else e.regions[:1]) and (day is None or E.known(e, day) is not None)]
    return sorted(found, key=lambda e: (e.kind == "refinery", move.region not in e.regions, e.start))


def replay_weeks(move: Move, latest: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp]:
    """The first and the last week of a replay around a move, as far as the data goes."""
    return move.base - pd.Timedelta(weeks=BEFORE), min(move.week + pd.Timedelta(weeks=AFTER), latest)


# ---------------------------------------------------------------------------
# Stocks
# ---------------------------------------------------------------------------
def _stock_moves(repo: Repo) -> list[Move]:
    from . import anomalies as A

    w, out = A.watch(repo), []
    early = np.asarray(w.index < earliest())                             # a replay could not start before it
    for (p, r, measure), j in w.columns.items():
        if measure != "change_4w":
            continue
        level = w.columns[p, r, "stocks"]
        with np.errstate(invalid="ignore", divide="ignore"):
            surprise = w.value[:, j] - w.median[:, j]
            large = np.abs(surprise) >= SMALLEST / 100.0 * np.abs(w.median[:, w.columns[p, "US", "stocks"]])
            strong = (np.abs(w.z[:, j]) >= A.ENTER) & w.may_open[:, j] & large & ~early
            size = surprise / np.abs(w.median[:, level]) * 100.0
        out += [_stock(p, r, w.index[t], w.value[t, level], w.value[t, j], w.median[t, j], abs(size[t]), w.z[t, j], True) for t in _peaks(np.where(strong, size, 0.0))]
    return sorted(out, key=lambda m: -m.size)


def earliest() -> pd.Timestamp:
    """The first week that a listed move can end in, so that a replay has room before it."""
    return F.FIRST_WEEK + pd.Timedelta(weeks=WEEKS + BEFORE)


def _stock_move(repo: Repo, product: str, region: str, week: pd.Timestamp) -> Move:
    from . import anomalies as A

    w = A.watch(repo)
    if (product, region, "change_4w") not in w.columns or week not in w.index:
        raise LookupError(f"BARREL cannot judge {R.phrase(product, region, 'stocks')} for the week to {F.day(week)}.")
    t, j, level = w.row(week), w.columns[product, region, "change_4w"], w.columns[product, region, "stocks"]
    if not np.isfinite(w.value[t, j]) or not np.isfinite(w.median[t, j]):
        raise LookupError(f"EIA has no complete figures for these four weeks to {F.day(week)}.")
    size = abs(w.value[t, j] - w.median[t, j]) / abs(w.median[t, level]) * 100.0
    return _stock(product, region, week, w.value[t, level], w.value[t, j], w.median[t, j], size, w.z[t, j], bool(abs(w.z[t, j]) >= A.ENTER and w.may_open[t, j]))


def _stock(product: str, region: str, week: pd.Timestamp, value: float, change: float, usual: float, size: float, z: float, is_large: bool) -> Move:
    return Move(f"move:{product}.{region}.stocks:{week:%Y-%m-%d}", "stocks", product, region, "stocks", R.phrase(product, region, "stocks"), "MMbbl",
                week - pd.Timedelta(weeks=WEEKS), week,
                float(value), float(change), float(usual), float(size), float(z) if np.isfinite(z) else None, F.stock_key(product, region), is_large)


def _peaks(size: np.ndarray) -> list[int]:
    """The rows with the largest rises and the largest falls, each at least ``APART`` weeks from a larger one of its kind. A fall and the rebound after it are two moves."""
    out: list[int] = []
    for side in (size, -size):
        kept: list[int] = []
        for t in np.argsort(-side, kind="stable"):
            if side[t] <= 0:
                break
            if all(abs(t - other) >= APART for other in kept):
                kept.append(int(t))
        out += kept
    return out


# ---------------------------------------------------------------------------
# Price differences
# ---------------------------------------------------------------------------
def _changes(repo: Repo, id: str) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Weekly average, change over four weeks, and the usual size of such a change in the five years before."""
    def build():
        s = P.weekly(P.daily(repo, id))
        if len(s):                                      # the small reference set has no prices
            s = s.reindex(pd.date_range(s.index[0], s.index[-1], freq="7D"))
        change = s.diff(WEEKS)
        return s, change, change.abs().rolling(HISTORY, min_periods=HISTORY // 2).median().shift(WEEKS)

    return F.cached(repo, ("price moves", id), build)


def _price_moves(repo: Repo) -> list[Move]:
    out = []
    for id, d in P.SPREADS.items():
        if d.group not in PRICE_GROUPS:
            continue
        s, change, usual = _changes(repo, id)
        with np.errstate(invalid="ignore", divide="ignore"):
            times = (change / usual).to_numpy()
            strong = (np.abs(times) >= PRICE_TIMES) & (change.abs().to_numpy() >= PRICE_FLOOR[d.unit]) & np.asarray(s.index >= earliest())
        out += [_price(id, s.index[t], s.iloc[t], change.iloc[t], usual.iloc[t], True) for t in _peaks(np.where(strong, times, 0.0))]
    return sorted(out, key=lambda m: -m.size)


def _price_move(repo: Repo, id: str, week: pd.Timestamp) -> Move:
    s, change, usual = _changes(repo, id)
    if s.empty and repo.edition == "public":
        raise left_out()
    if week not in s.index or not np.isfinite(change[week]) or not np.isfinite(usual[week]):
        raise LookupError(f"EIA has no complete prices for these four weeks to {F.day(week)}.")
    unit = P.SPREADS[id].unit
    return _price(id, week, s[week], change[week], usual[week], bool(abs(change[week]) >= max(PRICE_TIMES * usual[week], PRICE_FLOOR[unit])))


def _price(id: str, week: pd.Timestamp, value: float, change: float, usual: float, is_large: bool) -> Move:
    d = P.SPREADS[id]
    first = P.PRICES[d.legs[0][0]]
    product = PRODUCTS[first.product].parent if first.product not in CORE_PRODUCTS else first.product
    return Move(f"move:{id}:{week:%Y-%m-%d}", "price", product or first.product, PLACES.get(first.place, "US"), id, d.name, d.unit, week - pd.Timedelta(weeks=WEEKS), week,
                float(value), float(change), float(usual), float(abs(change) / usual) if usual else 0.0, None, None, is_large)
