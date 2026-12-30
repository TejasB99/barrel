"""Spot prices and spreads, each with its own history as context.

The source is EIA's daily spot prices (``D.price_spot.*``). EIA publishes crude in dollars a
barrel and products in dollars a gallon. One exact factor links them: 42 US gallons = 1 barrel.

Conventions

* A spread is a weighted sum of prices in $/bbl. It exists only on days when every price in
  it exists, so a holiday in one market never creates a false move.
* Percentiles, volatility and correlation look back from the date shown.
* Seasonal comparisons use weekly averages and earlier years only (``analytics/seasonality``).
* EIA publishes the futures price series only up to April 2024. There is no free forward
  curve after that, and nothing here pretends otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

import numpy as np
import pandas as pd

from ..core.taxonomy import SUPPLIERS
from ..core.units import convert_price
from ..store.repo import Repo
from .seasonality import Spec, snapshot
from .signal_features import cached

TRADING_DAYS = 252
#: Trading days in a row with the same gap before BARREL calls a differential fixed.
FIXED_DAYS = 5
#: A daily move is unusual when it is larger than this share of daily moves in the last five years.
UNUSUAL_PERCENTILE = 99.5
#: A price is old when it is more than this many calendar days behind the newest one on the board.
OLD_DAYS = 5
MIN_HISTORY = 200


# ---------------------------------------------------------------------------
# Definitions
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PriceDef:
    id: str
    key: str
    name: str
    short: str
    product: str
    place: str
    unit: str                       # as EIA publishes it
    note: str = ""
    note_day: str | None = None     # the day that the note is about, if it is about one


PRICES: dict[str, PriceDef] = {
    p.id: p
    for p in [
        PriceDef("WTI", "D.price_spot.WTI.Cushing, OK", "WTI crude, Cushing", "WTI", "CRUDE", "Cushing, Oklahoma", "$/bbl",
                 "The price fell below zero on 20 April 2020. That day is kept as published, but volatility leaves it out.", note_day="2020-04-20"),
        PriceDef("BRENT", "D.price_spot.BRENT.Europe", "Brent crude, North Sea", "Brent", "CRUDE", "North Sea", "$/bbl",
                 "The price of physical cargoes, not the futures contract. The two can be far apart when prompt supply is tight."),
        PriceDef("GASOLINE_NYH", "D.price_spot.GASOLINE_CONV.NYH", "Conventional gasoline, New York Harbor", "NYH gasoline", "GASOLINE", "New York Harbor", "$/gal",
                 "Conventional regular, not RBOB. EIA has no free New York Harbor RBOB spot price."),
        PriceDef("GASOLINE_USGC", "D.price_spot.GASOLINE_CONV.USGC", "Conventional gasoline, Gulf Coast", "USGC gasoline", "GASOLINE", "US Gulf Coast", "$/gal"),
        PriceDef("ULSD_NYH", "D.price_spot.ULSD.NYH", "ULSD, New York Harbor", "NYH ULSD", "ULSD", "New York Harbor", "$/gal"),
        PriceDef("ULSD_USGC", "D.price_spot.ULSD.USGC", "ULSD, Gulf Coast", "USGC ULSD", "ULSD", "US Gulf Coast", "$/gal"),
        PriceDef("HEATING_OIL_NYH", "D.price_spot.HEATING_OIL.NYH", "No. 2 heating oil, New York Harbor", "NYH heating oil", "DISTILLATE", "New York Harbor", "$/gal"),
        PriceDef("JET_USGC", "D.price_spot.JET.USGC", "Jet fuel, Gulf Coast", "USGC jet", "JET", "US Gulf Coast", "$/gal"),
        PriceDef("GASOLINE_LA", "D.price_spot.RBOB.LA", "RBOB gasoline, Los Angeles", "LA gasoline", "GASOLINE", "Los Angeles", "$/gal"),
        PriceDef("DIESEL_LA", "D.price_spot.ULSD_CARB.LA", "CARB diesel, Los Angeles", "LA diesel", "ULSD", "Los Angeles", "$/gal"),
        PriceDef("PROPANE_MB", "D.price_spot.PROPANE.Mont Belvieu", "Propane, Mont Belvieu", "Propane", "PROPANE", "Mont Belvieu, Texas", "$/gal"),
    ]
}


@dataclass(frozen=True)
class SpreadDef:
    """``legs`` are (price id, weight). The value is the weighted sum in $/bbl."""

    id: str
    name: str
    group: str                      # location | crude | product | crack | margin
    unit: str                       # the unit traders quote it in
    legs: tuple[tuple[str, float], ...]
    formula: str
    note: str = ""

    @property
    def crude(self) -> str | None:
        """The crude a crack is measured against."""
        return next((p for p, w in self.legs if PRICES[p].product == "CRUDE" and w < 0), None) if self.group in {"crack", "margin"} else None


GROUPS: dict[str, str] = {
    "location": "Regional differentials",
    "crude": "Crude",
    "product": "Product against product",
    "margin": "Refining margin proxies",
    "crack": "Crack spreads",
}
_LA = "California requires its own grades, so this gap is partly quality and partly location."
_RIN = "This is a gross crack. Product prices include the cost of renewable fuel credits (RINs), which a refiner has to pay."
#: The Renewable Fuel Standard covers gasoline and transport diesel, not jet fuel or heating oil.
_NO_RIN = ("This is a gross crack. Refiners owe no renewable fuel credits (RINs) on jet fuel. Gasoline and ULSD cracks include that cost, so do not compare them "
           "directly with this one.")
_ULSD_RIN = "Refiners owe renewable fuel credits (RINs) on ULSD but not on {}. The ULSD price includes that cost, so part of this gap is the credits."
_CUSHING = "WTI is priced at Cushing, so the cost of moving crude to the coast is left out."


def _difference(id_: str, name: str, group: str, unit: str, a: str, b: str, note: str = "") -> SpreadDef:
    return SpreadDef(id_, name, group, unit, ((a, 1.0), (b, -1.0)), f"{PRICES[a].short} − {PRICES[b].short}", note)


def _cracks() -> list[SpreadDef]:
    out = []
    for place, crudes in (("USGC", ("WTI", "BRENT")), ("NYH", ("BRENT",))):
        for crude in crudes:
            c = PRICES[crude].short
            note, jet_note = (f"{x} {_CUSHING}" if crude == "WTI" else x for x in (_RIN, _NO_RIN))
            gas, diesel = f"GASOLINE_{place}", f"ULSD_{place}"
            singles = [("GASOLINE", "gasoline", gas), ("ULSD", "ULSD", diesel)] + ([("JET", "jet", "JET_USGC")] if place == "USGC" else [])
            out += [_difference(f"CRACK_{p}_{place}_{crude}", f"{place} {label} crack on {c}", "crack", "$/bbl", leg, crude, jet_note if p == "JET" else note) for p, label, leg in singles]
            out.append(SpreadDef(f"CRACK_321_{place}_{crude}", f"{place} 3-2-1 on {c}", "margin", "$/bbl", ((gas, 2 / 3), (diesel, 1 / 3), (crude, -1.0)),
                                 f"(2 × {PRICES[gas].short} + 1 × {PRICES[diesel].short}) ÷ 3 − {c}", note))
            if place == "USGC":
                out.append(SpreadDef(f"CRACK_532_{place}_{crude}", f"{place} 5-3-2 on {c}", "margin", "$/bbl", ((gas, 3 / 5), (diesel, 2 / 5), (crude, -1.0)),
                                     f"(3 × {PRICES[gas].short} + 2 × {PRICES[diesel].short}) ÷ 5 − {c}", note))
    return out


SPREADS: dict[str, SpreadDef] = {
    s.id: s
    for s in [
        _difference("ULSD_NYH_USGC", "NYH − USGC ULSD", "location", "c/gal", "ULSD_NYH", "ULSD_USGC"),
        _difference("GASOLINE_NYH_USGC", "NYH − USGC gasoline", "location", "c/gal", "GASOLINE_NYH", "GASOLINE_USGC",
                    "Both prices are conventional gasoline. The main New York Harbor grade is RBOB, so this can differ from the traded spread."),
        _difference("DIESEL_LA_USGC", "LA − USGC diesel", "location", "c/gal", "DIESEL_LA", "ULSD_USGC", _LA),
        _difference("GASOLINE_LA_USGC", "LA − USGC gasoline", "location", "c/gal", "GASOLINE_LA", "GASOLINE_USGC", _LA),
        _difference("WTI_BRENT", "WTI − Brent", "crude", "$/bbl", "WTI", "BRENT", "Brent is a physical price here. It can jump when prompt cargoes are scarce."),
        _difference("REGRADE_USGC", "Jet regrade (USGC jet − ULSD)", "product", "c/gal", "JET_USGC", "ULSD_USGC", _ULSD_RIN.format("jet fuel")),
        _difference("HEATING_OIL_ULSD_NYH", "NYH heating oil − ULSD", "product", "c/gal", "HEATING_OIL_NYH", "ULSD_NYH", _ULSD_RIN.format("heating oil")),
        *_cracks(),
    ]
}


def definition(id_: str) -> PriceDef | SpreadDef:
    found = PRICES.get(id_) or SPREADS.get(id_)
    if found is None:
        raise LookupError(f"There is no price or spread called {id_[:60]}. The board and the spread table list every id.")
    return found


def note_on(d: PriceDef, last: pd.Timestamp) -> str:
    """The note beside a price whose history ends on ``last``. A note about one day needs that day among the five years on screen, so a view of the past never tells the future."""
    if d.note_day is None:
        return d.note
    return d.note if last - pd.DateOffset(years=5) <= pd.Timestamp(d.note_day) <= last else ""


# ---------------------------------------------------------------------------
# Series
# ---------------------------------------------------------------------------
def price(repo: Repo, price_id: str, unit: str | None = None) -> pd.Series:
    """Daily values of one published price. Values keep EIA's own unit unless ``unit`` is given. Treat the result as read-only."""
    d = PRICES[price_id]
    s = cached(repo, ("price", price_id), lambda: repo.get(d.key))
    return s if unit is None or unit == d.unit else convert_price(s, d.unit, unit)


def spread(repo: Repo, spread_id: str, unit: str | None = None) -> pd.Series:
    """Daily values of one spread, on days when every price in it was published."""
    d = SPREADS[spread_id]
    s = cached(repo, ("spread", spread_id), lambda: _basket(repo, d.legs))
    return convert_price(s, "$/bbl", unit or d.unit).rename(spread_id)


def _basket(repo: Repo, legs: Iterable[tuple[str, float]], last: int | None = None) -> pd.Series:
    """Weighted sum of prices in $/bbl, on the days they all share. ``last`` limits the work to recent days."""
    parts = [w * price(repo, p, "$/bbl") for p, w in legs]
    if last:
        parts = [s.tail(last) for s in parts]
    common = parts[0].index
    for s in parts[1:]:
        common = common.intersection(s.index)
    return pd.Series(sum(s.reindex(common).to_numpy() for s in parts), index=common)


def daily(repo: Repo, id_: str, unit: str | None = None) -> pd.Series:
    """One price or spread by id."""
    return price(repo, id_, unit) if isinstance(definition(id_), PriceDef) else spread(repo, id_, unit)


def weekly(s: pd.Series) -> pd.Series:
    """Average of the trading days in each week, dated Friday. A week still in progress is left out."""
    if s.empty:
        return s
    friday = s.index + pd.to_timedelta((4 - s.index.dayofweek) % 7, unit="D")
    starts = np.flatnonzero(np.r_[True, friday[1:] != friday[:-1]])
    means = np.add.reduceat(s.to_numpy(dtype=float), starts) / np.diff(np.r_[starts, len(s)])
    w = pd.Series(means, index=pd.DatetimeIndex(friday[starts], name="period"))
    return w[w.index <= s.index[-1]]


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------
def percentile_of(history: np.ndarray, value: float) -> float | None:
    """Share of earlier values below ``value``, in percent. Equal values count as half."""
    if len(history) < MIN_HISTORY:
        return None
    return float(100 * (np.sum(history < value) + 0.5 * np.sum(history == value)) / len(history))


def context(s: pd.Series) -> dict:
    """The last value of a daily series against its own past."""
    v, at = s.to_numpy(dtype=float), s.index[-1]
    value, past = float(v[-1]), s.iloc[:-1]
    since = lambda years: past[past.index >= at - pd.DateOffset(years=years)].to_numpy()
    before = s[s.index <= at - pd.DateOffset(years=1)]
    year_ago = float(before.iloc[-1]) if len(before) and (at - before.index[-1]).days <= 372 else None
    five = since(5)
    return {
        "date": f"{at:%Y-%m-%d}", "value": value,
        "previous": float(v[-2]) if len(v) > 1 else None, "change": float(v[-1] - v[-2]) if len(v) > 1 else None,
        "change_5": float(v[-1] - v[-6]) if len(v) > 5 else None,
        "year_ago": year_ago, "yoy": None if year_ago is None else value - year_ago,
        "percentile_1y": percentile_of(since(1), value), "percentile_5y": percentile_of(five, value), "percentile_all": percentile_of(past.to_numpy(), value),
        "low_5y": float(min(five.min(), value)) if len(five) else None, "high_5y": float(max(five.max(), value)) if len(five) else None,
        "average_5y": float(five.mean()) if len(five) >= MIN_HISTORY else None, "since": f"{s.index[0]:%Y-%m-%d}",
    }


def realised_volatility(s: pd.Series, window: int = 60) -> pd.Series:
    """Annualised volatility of an outright price, in percent, from daily percentage moves.

    A percentage move from or to a price at or below zero has no meaning, so those days are left out.
    """
    returns = np.log(s.where(s > 0)).diff()
    return returns.rolling(window, min_periods=int(window * 0.9)).std() * np.sqrt(TRADING_DAYS) * 100


def daily_swing(s: pd.Series, window: int = 60) -> pd.Series:
    """Standard deviation of daily changes, in the unit of the series. A spread can be negative, so percentages do not work for it."""
    return s.diff().rolling(window, min_periods=int(window * 0.9)).std()


def rolling_correlation(repo: Repo, spread_id: str, window: int = 60, last: int | None = None) -> pd.Series:
    """Correlation between daily changes on the two sides of a spread, both in $/bbl."""
    legs = SPREADS[spread_id].legs
    bought, sold = (_basket(repo, [(p, abs(w)) for p, w in legs if np.sign(w) == side], last) for side in (1, -1))
    common = bought.index.intersection(sold.index)
    a, b = bought.reindex(common).diff(), sold.reindex(common).diff()
    return a.rolling(window).corr(b).replace([np.inf, -np.inf], np.nan).dropna()


# ---------------------------------------------------------------------------
# Warnings about the data itself
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Flag:
    """Something in the source data that a trader should know before using the number."""

    kind: str                       # fixed | linked | unusual | unchanged | old
    text: str


def _run_lengths(s: pd.Series) -> tuple[int, int]:
    """Length of the last run of equal values, and of the longest run before it."""
    v = np.round(s.to_numpy(dtype=float), 6)
    if not len(v):
        return 0, 0
    starts = np.flatnonzero(np.r_[True, v[1:] != v[:-1]])
    lengths = np.diff(np.r_[starts, len(v)])
    return int(lengths[-1]), int(lengths[:-1].max()) if len(lengths) > 1 else 0


def _unusual_move(s: pd.Series, unit: str) -> Flag | None:
    """Flag the last daily move if it is among the largest of the last five years."""
    moves = s.diff().dropna()
    recent = moves[moves.index >= s.index[-1] - pd.DateOffset(years=5)].abs()
    if len(recent) < 2 * MIN_HISTORY:
        return None
    last, past = float(recent.iloc[-1]), recent.iloc[:-1].to_numpy()
    rank = 100 * np.mean(past < last)
    if rank < UNUSUAL_PERCENTILE:
        return None
    share = "every other daily move" if rank == 100 else f"{rank:.1f}% of daily moves"
    return Flag("unusual", f"Moved {_signed(float(moves.iloc[-1]), unit)} on {day(s.index[-1])}, more than {share} in the last five years. Check it against another source.")


def price_flags(repo: Repo, price_id: str, newest: pd.Timestamp, until: pd.Timestamp | None = None) -> list[Flag]:
    """Warnings about one price. ``until`` describes the price as it stood on an earlier day."""
    d = PRICES[price_id]
    s = _until(price(repo, price_id), until)
    out = []
    if s.empty:
        return out
    run, _ = _run_lengths(s)
    if run >= FIXED_DAYS:
        out.append(Flag("unchanged", f"Published at the same price for {run} trading days in a row. It may not reflect fresh trades."))
    unit = "c/gal" if d.unit == "$/gal" else d.unit
    move = _unusual_move(_until(price(repo, price_id, unit), until), unit)
    if move:
        out.append(move)
    if (newest - s.index[-1]).days > OLD_DAYS:
        out.append(Flag("old", f"The last published price is from {day(s.index[-1])}."))
    for other in SPREADS.values():
        if other.group == "location" and price_id in {p for p, _ in other.legs}:
            gap = _until(spread(repo, other.id), until)
            run = _fixed_days(repo, other, gap)
            if run:
                out.append(Flag("linked", f"The gap {other.name} has been exactly {_signed(float(gap.iloc[-1]), other.unit)} for {run} trading days in a row. "
                                          "At least one of the two prices may not reflect fresh trades."))
    return out


def _until(s: pd.Series, day: pd.Timestamp | None) -> pd.Series:
    return s if day is None else s[s.index <= day]


def _fixed_days(repo: Repo, d: SpreadDef, s: pd.Series) -> int:
    """Trading days in a row with exactly the same gap while the prices moved. Zero if the run is short."""
    run, _ = _run_lengths(s)
    if len(d.legs) != 2 or run < FIXED_DAYS:
        return 0
    return run if any(price(repo, p).reindex(s.index[-run:]).nunique() > 1 for p, _ in d.legs) else 0


def spread_flags(repo: Repo, spread_id: str, s: pd.Series, newest: pd.Timestamp | None = None) -> list[Flag]:
    """Warnings about one spread. ``s`` is its daily series in the quoted unit. ``newest`` is the newest price on the board, to notice a spread that has stopped."""
    d = SPREADS[spread_id]
    out = []
    run = _fixed_days(repo, d, s)
    if run:
        record = f", the longest run since {s.index[0].year}" if run > _run_lengths(s)[1] else ""
        out.append(Flag("fixed", f"Exactly {_signed(float(s.iloc[-1]), d.unit)} for {run} trading days in a row{record}, while the prices themselves moved. "
                                 "One price may be set as a fixed amount from the other, so this gap says little about current trade."))
    move = _unusual_move(s, d.unit)
    if move:
        out.append(move)
    if newest is not None and (newest - s.index[-1]).days > OLD_DAYS:
        out.append(Flag("old", f"The last day with every price in this spread is {day(s.index[-1])}."))
    return out


def day(d: pd.Timestamp) -> str:
    return f"{d.day} {d:%B %Y}"


def _signed(x: float, unit: str) -> str:
    sign = "−" if x < 0 else "+"
    return f"{sign}${abs(x):.2f} a barrel" if unit == "$/bbl" else f"{sign}{abs(x):.1f} c/gal"


# ---------------------------------------------------------------------------
# Futures
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Futures:
    available: bool
    last_date: str | None
    reason: str
    curves: dict[str, list[dict]] = field(default_factory=dict)       # product -> contracts 1 to 4


def futures(repo: Repo) -> Futures:
    """NYMEX contracts 1 to 4 where EIA still published them. After April 2024 this says they are unavailable."""
    return cached(repo, ("futures",), lambda: _futures(repo))


def _futures(repo: Repo) -> Futures:
    front = repo.get("D.price_future_1.WTI.NYMEX")
    spot = repo.get(PRICES["WTI"].key)
    if front.empty or spot.empty:
        return Futures(False, None, "No futures prices are in this dataset.")
    last = front.index[-1]
    if (spot.index[-1] - last).days > 10:
        return Futures(False, f"{last:%Y-%m-%d}", f"EIA stopped publishing NYMEX futures prices after {day(last)}, so BARREL has no forward curve. "
                       "Enter your own forward price in the arbitrage worksheet, or import settlements you are licensed to use.")
    curves = {}
    for product, unit in (("WTI", "$/bbl"), ("RBOB", "$/gal"), ("ULSD", "$/gal")):
        rows = []
        for n in range(1, 5):
            key = f"D.price_future_{n}.{product}.NYMEX"
            s = repo.get(key, start=last, end=last)
            if len(s):
                rows.append({"contract": n, "value": float(s.iloc[0]), "unit": unit, "key": key})
        curves[product] = rows
    return Futures(True, f"{last:%Y-%m-%d}", f"NYMEX settlement prices for {day(last)}, from {SUPPLIERS['price_future_1']} through EIA. The series ends in April 2024.", curves)


# ---------------------------------------------------------------------------
# What the screens show
# ---------------------------------------------------------------------------
METHOD = [
    f"Prices are EIA's daily spot prices. {SUPPLIERS['price_spot']} supplies them, and EIA republishes them with permission. Crude is published in $/bbl and products in $/gal. 42 US gallons make one barrel.",
    "A spread uses only days when every price in it was published.",
    "Percentiles compare the latest value with every daily value before it in the period named.",
    "Seasonal comparisons use weekly averages and the same weeks of the five years before.",
    "Volatility is the standard deviation of daily percentage moves over 60 trading days, at a yearly rate. "
    "For spreads BARREL shows the standard deviation of daily changes instead, because a spread can be zero or negative.",
    "Correlation compares the daily changes of the two sides of a spread.",
]
LIMITATIONS = [
    "These are spot assessments for prompt delivery at one place. They are not offers you can deal on.",
    "EIA publishes them a few days late, and it does not say how many trades stand behind a price.",
    "EIA does not say exactly when it posts each day's prices. For a past date, BARREL counts a price as public three business days later, at 1 p.m. Eastern time.",
    "Grades differ between places. A regional gap can include a quality difference.",
    "EIA has no daily price for Gulf Coast crude, only monthly averages, so Gulf Coast cracks use WTI at Cushing or Brent.",
]


#: Prices traders use that EIA does not publish free of charge.
NOT_AVAILABLE = [
    "RBOB gasoline and jet fuel in New York Harbor",
    "Daily Gulf Coast crude, such as LLS, MEH and Mars",
    "Products in Chicago and Group 3",
    "Residual fuel oil",
    "Futures prices after 5 April 2024",
    "Freight, pipeline space and renewable fuel credits (RINs)",
]


def seasonal_now(s: pd.Series, spec: Spec = Spec()) -> dict:
    """The latest full week against the same weeks of earlier years. ``s`` is daily. Empty if there is no full week yet."""
    return snapshot(weekly(s[s.index >= s.index[-1] - pd.DateOffset(years=spec.years + 2)]), "W", spec=spec)


def last_year(s: pd.Series) -> pd.Series:
    return s[s.index >= s.index[-1] - pd.DateOffset(years=1)]


def _last(s: pd.Series) -> float | None:
    s = s.dropna()
    return float(s.iloc[-1]) if len(s) else None


def price_row(repo: Repo, price_id: str, newest: pd.Timestamp, unit: str | None = None) -> dict:
    """One line of the price board, in the published unit unless ``unit`` is given."""
    s = price(repo, price_id, unit)
    return {"context": context(s), "season": seasonal_now(s), "volatility": _last(realised_volatility(s.tail(90))), "swing": None, "correlation": None,
            "flags": price_flags(repo, price_id, newest), "year": last_year(s)}


def spread_row(repo: Repo, spread_id: str, unit: str | None = None, newest: pd.Timestamp | None = None) -> dict:
    """One line of the spread table, in the unit the spread is quoted in unless ``unit`` is given."""
    s = spread(repo, spread_id, unit)
    return {"context": context(s), "season": seasonal_now(s), "volatility": None, "swing": _last(daily_swing(s.tail(90))),
            "correlation": _last(rolling_correlation(repo, spread_id, last=90)), "flags": spread_flags(repo, spread_id, spread(repo, spread_id), newest), "year": last_year(s)}


def series_row(s: pd.Series) -> dict:
    """The same line for any other daily price, such as one the user imported."""
    return {"context": context(s), "season": seasonal_now(s), "volatility": _last(realised_volatility(s.tail(90))), "swing": None, "correlation": None,
            "flags": [], "year": last_year(s)}


def distribution(s: pd.Series, years: int = 5, bins: int = 30) -> dict | None:
    """How often each level occurred, for a histogram. The outer 0.5% at each end is gathered into the end bins."""
    v = s[s.index >= s.index[-1] - pd.DateOffset(years=years)].to_numpy(dtype=float)
    if len(v) < MIN_HISTORY:
        return None
    lo, hi = np.quantile(v, [0.005, 0.995])
    if hi <= lo:
        lo, hi = lo - 0.5, hi + 0.5
    counts, edges = np.histogram(np.clip(v, lo, hi), bins=bins, range=(lo, hi))
    marks = {f"p{q}": float(np.quantile(v, q / 100)) for q in (5, 25, 50, 75, 95)}
    return {"edges": [float(x) for x in edges], "share": [float(100 * c / len(v)) for c in counts], "days": int(len(v)), **marks}
