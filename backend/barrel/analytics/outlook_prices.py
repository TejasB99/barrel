"""Prices in EIA's outlook: one average a month for the whole country, with EIA's forecast for the months ahead.

These averages are EIA's own work, so everybody may have them. They stand in where BARREL has no spot price, as in the
public edition, and every screen that uses one names it:

* **Crude** is what refiners paid for a barrel, delivered. EIA asks them every month and estimates the newest months.
* **Products** are wholesale prices. EIA asked refiners until March 2022. Since then it estimates these averages itself.
* From the month in which an outlook comes out, every figure is EIA's forecast.

An average for the country says nothing about one port, and a month says nothing about one day. So no gap between two places
can come from here. EIA's outlook also has WTI, Brent and propane at Mont Belvieu. Their past months are averages of private spot
prices, so the public edition holds only EIA's forecast of them, and BARREL uses only that part here.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ..core.calendar import EASTERN, release_for
from ..core.taxonomy import DataClass
from ..core.units import convert_price
from ..store.edition import Link
from ..store.repo import Repo
from .signal_features import cached

SOURCE = "EIA's outlook (STEO)"
PAGE = Link("Open EIA's outlook", "https://www.eia.gov/outlooks/steo/")
#: The last month for which EIA asked refiners about their product prices.
SURVEY_ENDED = pd.Timestamp("2022-03-31")


@dataclass(frozen=True)
class Average:
    id: str
    name: str
    short: str                          # inside a sentence
    code: str                           # EIA's code in the outlook
    product: str                        # BARREL's product, or the grade of it
    unit: str                           # as EIA publishes it
    note: str = ""

    @property
    def key(self) -> str:
        """The name of the series for the lineage panel."""
        return f"STEO.{self.code}.M"


_WHOLESALE = "US average wholesale price. EIA asked refiners until March 2022 and has estimated it since."
AVERAGES: dict[str, Average] = {a.id: a for a in (
    Average("CRUDE", "Crude, cost to refiners", "what refiners pay for crude", "RACPUUS", "CRUDE", "$/bbl", "US average of what refiners paid for crude, delivered to the refinery. EIA estimates the newest months."),
    Average("GASOLINE", "Gasoline, wholesale", "wholesale gasoline", "MGWHUUS_$", "GASOLINE", "$/gal", _WHOLESALE),
    Average("ULSD", "Diesel, wholesale", "wholesale diesel", "DSWHUUS_$", "DISTILLATE", "$/gal", _WHOLESALE),
    Average("HEATING_OIL", "Heating oil, wholesale", "wholesale heating oil", "D2WHUUS_$", "DISTILLATE", "$/gal", _WHOLESALE),
    Average("JET", "Jet fuel, to airlines", "jet fuel", "JKTCUUS_$", "JET", "$/gal", "US average of what airlines and other users pay refiners. EIA asked refiners until March 2022 and has estimated it since."),
    Average("RESID", "Residual fuel oil", "residual fuel oil", "RFTCUUS_$", "RESID", "$/gal", _WHOLESALE),
)}
#: Market prices that EIA only forecasts here. The months before the issue belong to somebody else.
FORECAST_ONLY: dict[str, Average] = {a.id: a for a in (
    Average("WTI", "WTI at Cushing", "WTI", "WTIPUUS", "CRUDE", "$/bbl", "EIA's forecast of the monthly average."),
    Average("BRENT", "Brent", "Brent", "BREPUUS", "CRUDE", "$/bbl", "EIA's forecast of the monthly average."),
    Average("PROPANE", "Propane at Mont Belvieu", "propane", "PRMBUUS_$", "PROPANE", "$/gal", "EIA's forecast of the monthly average."),
)}
#: Why there is no past month of these three.
ONLY_FORECAST = "BARREL has only the months that EIA forecasts. The months before are averages of prices that belong to Refinitiv, an LSEG business."
#: The average that stands for a grade or a product.
STANDS_FOR = {"CRUDE": "CRUDE", "GASOLINE": "GASOLINE", "GASOLINE_CONV": "GASOLINE", "RBOB": "GASOLINE", "CBOB": "GASOLINE", "ULSD": "ULSD", "ULSD_CARB": "ULSD", "DISTILLATE": "ULSD",
              "HEATING_OIL": "HEATING_OIL", "JET": "JET", "RESID": "RESID"}
CODES = frozenset(a.code for a in (*AVERAGES.values(), *FORECAST_ONLY.values()))
#: What the reader has to know wherever one of these averages stands in for a price at a place.
LIMIT = "This is one average for the whole country and a whole month. It is not a price at a hub, so differences between places are missing."
METHOD = [
    "Wholesale averages come from EIA's Short-Term Energy Outlook. Each one is an average for the United States in one month.",
    "Crude is what refiners paid for a barrel, delivered. EIA asks them every month.",
    "Product prices rest on EIA's survey of refiners up to March 2022. Since then EIA estimates them.",
    "From the month in which an outlook comes out, the figures are EIA's forecast.",
    "The gap between a product and crude is a gross margin. It leaves out every cost of refining.",
]
LIMITATIONS = [
    LIMIT,
    "A monthly average hides the highs and lows of single days.",
    "BARREL has only the newest outlook, so for a past date it shows EIA's later corrections.",
]


@dataclass(frozen=True)
class Figure:
    """One average in one month."""

    average: Average
    month: pd.Timestamp                 # last day of the month
    value: float
    unit: str
    data_class: DataClass
    issued: pd.Timestamp                # when EIA's outlook came out

    @property
    def text(self) -> str:
        """For example "EIA's forecast of the US average for wholesale diesel in December 2026, from its outlook of 8 December 2026"."""
        what = f"the US average for {self.average.short}" if self.average.id in AVERAGES else self.average.short
        when = f"in {self.month:%B %Y}"
        if self.data_class is DataClass.REPORTED:
            return f"{what[0].upper()}{what[1:]} {when}, from EIA"
        return f"EIA's {'forecast' if self.data_class is DataClass.FORECAST else 'estimate'} of {what} {when}, from its outlook of {_day(self.issued)}"


# ---------------------------------------------------------------------------
# Reading the outlook
# ---------------------------------------------------------------------------
def _read(repo: Repo) -> tuple[dict[str, pd.Series], pd.Timestamp | None]:
    """Every average by code, as far as the view can know it, and the day on which the outlook came out."""
    wanted = {f"STEO.{code}.M": code for code in CODES}
    try:
        listed, obs = repo.table("steo_series"), repo.table("steo_obs", source_series_id=wanted)
    except (LookupError, OSError):
        return {}, None
    issued = pd.to_datetime(listed.loc[listed["series_id"].isin(wanted), "last_updated"], utc=True)
    if issued.empty:
        return {}, None
    ids = obs["source_series_id"].astype(str)
    rows = obs[ids.isin(wanted) & obs["value"].notna()].assign(code=ids.map(wanted)).sort_values("period")
    values = {code: pd.Series(g["value"].to_numpy(dtype=float), index=pd.DatetimeIndex(g["period"], name="period")) for code, g in rows.groupby("code")}
    day = issued.max().tz_convert(EASTERN).tz_localize(None).normalize()
    first = day.to_period("M").start_time
    for a in FORECAST_ONLY.values():                # the full edition holds the past months too. Both editions give the same answer here
        if a.code in values:
            values[a.code] = values[a.code][values[a.code].index >= first]
    return values, day


def _held(repo: Repo) -> tuple[dict[str, pd.Series], pd.Timestamp | None]:
    return cached(repo, ("outlook prices",), lambda: _read(repo))


def issued(repo: Repo) -> pd.Timestamp | None:
    """The day on which EIA's outlook came out, or None if this dataset has none."""
    return _held(repo)[1]


def definition(id: str) -> Average:
    found = AVERAGES.get(id) or FORECAST_ONLY.get(id)
    if found is None:
        raise LookupError(f"EIA's outlook has no average called {id[:60]}.")
    return found


def series(repo: Repo, id: str, unit: str | None = None) -> pd.Series:
    """One average by month, with EIA's forecast. Empty where this view has none. Treat it as read-only."""
    a = definition(id)
    s = _held(repo)[0].get(a.code)
    if s is None:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([], name="period"))
    return s if unit is None or unit == a.unit else convert_price(s, a.unit, unit)


def class_of(repo: Repo, id: str, month: pd.Timestamp) -> DataClass:
    """What a figure rests on: a survey, EIA's estimate, or its forecast."""
    came = issued(repo)
    if came is not None and month >= came.to_period("M").start_time:
        return DataClass.FORECAST
    if id == "CRUDE":                               # the survey of refiners comes out about two months after the month
        return DataClass.REPORTED if came is None or month <= came - pd.DateOffset(months=3) + pd.offsets.MonthEnd(0) else DataClass.ESTIMATED
    return DataClass.REPORTED if month <= SURVEY_ENDED else DataClass.ESTIMATED


def month_now(repo: Repo) -> pd.Timestamp:
    """The month in which the newest weekly report came out. It follows from the data and not from the clock, so every copy of BARREL gives the same answer."""
    week = repo.latest_period("W")
    out = pd.Timestamp(release_for("W", week.date()).at).tz_convert(EASTERN).tz_localize(None)
    return out.normalize() + pd.offsets.MonthEnd(0)


def current(repo: Repo, id: str, unit: str | None = None, month: pd.Timestamp | None = None) -> Figure | None:
    """The average for the present month, or for the last month before it that this view has. ``month`` asks for another one."""
    a = definition(id)
    s = series(repo, id, unit)
    s = s[s.index <= (month_now(repo) if month is None else month)]
    if s.empty:
        return None
    return Figure(a, s.index[-1], float(s.iloc[-1]), unit or a.unit, class_of(repo, id, s.index[-1]), issued(repo))


def stand_in(repo: Repo, product: str, unit: str = "$/bbl", month: pd.Timestamp | None = None) -> Figure | None:
    """The average that stands for a product or a grade, in the month asked for or the present one. None if EIA has none."""
    id = STANDS_FOR.get(product)
    return current(repo, id, unit, month) if id else None


def _day(d: pd.Timestamp) -> str:
    return f"{d.day} {d:%B %Y}"
