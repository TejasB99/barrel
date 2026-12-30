"""Spot prices, spreads, the arbitrage worksheet, imported prices and fair value."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date as Date
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, Query
from pydantic import Field

from ...analytics import arbitrage as A
from ...analytics import fairvalue as V
from ...analytics import outlook_prices as O
from ...analytics import price_context as C
from ...analytics import pricing as P
from ...analytics.lineage import series_ref
from ...analytics.price_import import MAX_BYTES, PREFIX, SOURCE, Imported, UserPrices, parse
from ...analytics.seasonality import seasonal_chart, snapshot
from ...config import get_settings
from ...core.calendar import EASTERN, release_for
from ...core.taxonomy import SUPPLIERS, DataClass
from ...core.units import convert_price
from ...scenario import logistics
from ...store import edition as rights
from ...store.curated import VERSION_FORMAT
from ...store.repo import Repo, RepoView
from ..deps import RepoAt, answer, memo, seasonal_from
from ..schemas import Line, Model, Number, OtherClasses, Quantity, Seasonal, line_from

router = APIRouter(prefix="/prices", tags=["prices"])

Unit = Literal["$/bbl", "$/gal", "c/gal"]
Finite = Annotated[float, Field(allow_inf_nan=False)]
EIA = f"EIA daily spot prices from {SUPPLIERS['price_spot']}"
#: Board sections, in order, and the products in each.
SECTIONS = {"crude": ("Crude", ("CRUDE",)), "gasoline": ("Gasoline", ("GASOLINE",)), "diesel": ("Diesel and heating oil", ("ULSD", "DISTILLATE")),
            "jet": ("Jet fuel", ("JET",)), "propane": ("Propane", ("PROPANE",))}


def user_prices() -> UserPrices:
    return UserPrices(get_settings().user_dir / "prices")


def models_folder() -> Path:
    return get_settings().models_dir


Mine = Annotated[UserPrices, Depends(user_prices)]
Models = Annotated[Path, Depends(models_folder)]
Day = Annotated[Date | None, Query(description="Show the prices of this day, or of the last trading day before it. Leave out for the latest.")]


class _DayView(RepoView):
    """The dataset at the moment the prices of one day came out, without the prices of any later day.

    The price of a holiday comes out together with the one before it, so the release time cannot tell the two days apart.
    The day is also in the microseconds of that time, because the caches know a view by its time alone.
    """

    def __init__(self, repo: Repo, day: Date):
        super().__init__(repo._base(), release_for("D", day).at.replace(microsecond=day.toordinal()))
        self.day = pd.Timestamp(day)

    def get(self, key: str, **kw) -> pd.Series:
        s = super().get(key, **kw)
        return s[s.index <= self.day] if key.startswith("D.") else s


def repo_on(repo: RepoAt, at: Day = None) -> Repo:
    """The dataset on a chosen day, or at the shared date if the prices of that day were not out by then."""
    chosen = _DayView(repo, at) if at else repo
    return repo if repo.as_of and at and chosen.as_of > repo.as_of else chosen


def user_prices_on(mine: Mine, at: Day = None) -> UserPrices:
    """An imported price carries no release time, so the chosen day limits it directly."""
    return UserPrices(mine.folder, until=at) if at else mine


RepoOn = Annotated[Repo, Depends(repo_on)]
MineOn = Annotated[UserPrices, Depends(user_prices_on)]


# ---------------------------------------------------------------------------
# Board and spreads
# ---------------------------------------------------------------------------
class PriceUnits(Model):
    """One price in all three units."""

    bbl: Number                     # $/bbl
    gal: Number                     # $/gal
    cents: Number                   # c/gal


class PriceFlag(Model):
    kind: str                       # fixed, linked, unusual, unchanged or old
    text: str


class PriceBoardRow(Model):
    id: str
    kind: Literal["price", "spread", "import"]
    name: str
    short: str
    place: str | None
    formula: str | None             # for a spread
    note: str
    unit: str
    native_unit: str                # as published, or as traders quote the spread
    data_class: DataClass
    source: str
    ref: str | None                 # pass to /api/lineage. A spread has none: see its legs in /prices/detail
    date: str
    value: Number
    all_units: PriceUnits
    previous: Number
    change: Number                  # from the trading day before
    change_week: Number             # over five trading days
    year_ago: Number
    yoy: Number
    percentile_1y: Number           # share of earlier daily values below this one
    percentile_5y: Number
    percentile_all: Number
    low_5y: Number
    high_5y: Number
    average_5y: Number
    since: str                      # first date in the series
    season: Seasonal | None         # latest full week's average against the same weeks of the five years before
    volatility: Number              # percent a year, 60 trading days; outright prices only
    swing: Number                   # typical daily change in the row's unit, 60 trading days; spreads only
    correlation: Number             # between daily changes on the two sides, 60 trading days; spreads only
    flags: list[PriceFlag]
    year: list[Number]              # every daily value of the last year, for a small line


class PriceBoardGroup(Model):
    id: str
    name: str
    rows: list[PriceBoardRow]


class PriceFuturesPoint(Model):
    product: str
    contract: int
    value: Number
    unit: str
    ref: str


class PriceFutures(Model):
    available: bool
    last_date: str | None
    text: str
    data_class: DataClass
    curve: list[PriceFuturesPoint]


class PriceContextRow(Model):
    id: str
    name: str
    season: Seasonal                # the average of the period, against the same month or week of the five years before
    base: Quantity | None           # the price it is compared with, in the same period. None for that price itself
    ahead: Quantity | None = None   # EIA's forecast for the present month, for an average from its outlook
    over_base: Seasonal | None      # this price less that one, against the same month or week of the five years before
    since: str                      # first period of the series


class PriceContextGroup(Model):
    """Averages that EIA publishes once a week or once a month. They are not spot prices, so they never stand among the daily ones."""

    id: str
    name: str
    row_name: str                   # what each row is, for the heading of the first column
    freq: str
    period: str                     # the same for every row
    unit: str
    base_name: str
    note: str
    rows: list[PriceContextRow]


class PriceLink(Model):
    text: str
    url: str


class PriceMissing(Model):
    """Why the public edition has no spot prices, where the reader finds them, and what to do instead."""

    text: str
    see: PriceLink | None
    instead: str


class PriceBoardResponse(Model):
    at: str                         # newest price on the board
    groups: list[PriceBoardGroup]
    missing: PriceMissing | None = None     # set in the public edition, which has only the averages in ``context``
    context: list[PriceContextGroup]        # weekly and monthly averages, apart from the daily prices
    imports: list[PriceBoardRow]
    import_problems: list[str]      # imported series that could not be read. They never hide the public prices
    futures: PriceFutures
    not_available: list[str]        # prices with no free public source
    method: list[str]
    limitations: list[str]


class PriceSpreadsResponse(Model):
    at: str
    groups: list[PriceBoardGroup]
    missing: PriceMissing | None = None
    method: list[str]
    limitations: list[str]


_CONTEXT = ("date", "value", "previous", "change", "year_ago", "yoy", "percentile_1y", "percentile_5y", "percentile_all", "low_5y", "high_5y", "average_5y", "since")


def _tidy(x: float | None) -> float | None:
    """Drop the noise that computers add far behind the decimal point: 17.499999999999986 is 17.5, and a tiny loss is 0, not -0."""
    return None if x is None else round(float(x), 6) + 0.0


def _units(per_barrel: float) -> PriceUnits:
    return PriceUnits(bbl=_tidy(per_barrel), gal=_tidy(convert_price(per_barrel, "$/bbl", "$/gal")), cents=_tidy(convert_price(per_barrel, "$/bbl", "c/gal")))


def _row(stats: dict, unit: str, **about) -> PriceBoardRow:
    c, season = stats["context"], stats["season"]
    return PriceBoardRow(
        unit=unit, all_units=_units(convert_price(c["value"], unit, "$/bbl")), change_week=_tidy(c["change_5"]), **{k: c[k] if isinstance(c[k], str) else _tidy(c[k]) for k in _CONTEXT},
        season=seasonal_from(season, unit, DataClass.DERIVED, note="Average of the trading days in the week.") if season else None,
        volatility=_tidy(stats["volatility"]), swing=_tidy(stats["swing"]), correlation=_tidy(stats["correlation"]), flags=[PriceFlag(kind=f.kind, text=f.text) for f in stats["flags"]],
        year=(np.round(stats["year"].to_numpy(dtype=float), 4) + 0.0).tolist(), **about)


def _newest(repo: Repo) -> pd.Timestamp:
    ends = [s.index[-1] for s in (P.price(repo, i) for i in P.PRICES) if len(s)]
    if not ends and repo.edition == "public":
        return _today(repo)
    if not ends:
        raise LookupError("No daily prices had been published by this date.")
    return max(ends)


def _today(repo: Repo) -> pd.Timestamp:
    """The day of the view, or the day on which this dataset was made. The clock would say something else in every copy of BARREL."""
    if isinstance(repo, _DayView):
        return repo.day
    if repo.as_of is not None:
        return pd.Timestamp(repo.as_of).tz_convert(EASTERN).tz_localize(None).normalize()
    try:
        return pd.Timestamp(pd.to_datetime(repo.version, format=VERSION_FORMAT, utc=True)).tz_convert(EASTERN).tz_localize(None).normalize()
    except ValueError:
        return pd.Timestamp(release_for("W", repo.latest_period("W").date()).at).tz_convert(EASTERN).tz_localize(None).normalize()


def _missing(id: str = "spot_prices") -> PriceMissing:
    x = rights.left_out(id)
    return PriceMissing(text=str(x), see=PriceLink(text=x.see.text, url=x.see.url) if x.see else None, instead=rights.TYPE_ONE)


@memo(64)
def _price_row(repo: Repo, id_: str, unit: str | None) -> PriceBoardRow | None:
    d, shown = P.PRICES[id_], unit or P.PRICES[id_].unit
    if P.price(repo, id_).empty:
        return None
    stats = P.price_row(repo, id_, _newest(repo), shown)
    return _row(stats, shown, id=id_, kind="price", name=d.name, short=d.short, place=d.place, formula=None, note=P.note_on(d, pd.Timestamp(stats["context"]["date"])), native_unit=d.unit, data_class=DataClass.REPORTED,
                source=EIA, ref=series_ref(d.key, stats["context"]["date"]))


@memo(128)
def _spread_row(repo: Repo, id_: str, unit: str | None) -> PriceBoardRow | None:
    d, shown = P.SPREADS[id_], unit or P.SPREADS[id_].unit
    if P.spread(repo, id_).empty:
        return None
    return _row(P.spread_row(repo, id_, shown, _newest(repo)), shown, id=id_, kind="spread", name=d.name, short=d.name, place=None, formula=d.formula, note=d.note, native_unit=d.unit,
                data_class=DataClass.DERIVED, source=f"Based on {EIA}", ref=None)


@memo(12)
def _context(repo: Repo, unit: str | None) -> list[PriceContextGroup]:
    out = []
    for t in C.tables(repo):
        shown, rows = unit or t.unit, []
        tidy = lambda stats: {k: _tidy(v) if isinstance(v, float) else v for k, v in stats.items()}
        for r in C.rows(repo, t, unit):
            cls = C.class_of(repo, r.price, pd.Timestamp(r.stats["date"]))
            season = seasonal_from(tidy(r.stats), shown, cls, series_ref(r.price.key, r.stats["date"]))
            base = None if r.base is None else Quantity(value=_tidy(r.base), unit=shown, data_class=cls, ref=series_ref(r.price.base, season.period), period=season.period)
            rows.append(PriceContextRow(id=r.price.id, name=r.price.name, season=season, base=base, ahead=_ahead(repo, r.price.id, shown) if t.id == "wholesale" else None,
                                        over_base=seasonal_from(tidy(r.over), shown, DataClass.DERIVED) if r.over else None, since=f"{r.since:%Y-%m-%d}"))
        if rows:
            out.append(PriceContextGroup(id=t.id, name=t.name, row_name=t.row_name, freq=t.freq, period=rows[0].season.period, unit=shown, base_name=t.base_name, note=t.note, rows=rows))
    return out


def _ahead(repo: Repo, id_: str, unit: str) -> Quantity | None:
    """EIA's forecast of an average for the present month."""
    x = O.current(repo, id_, unit)
    return Quantity(value=_tidy(x.value), unit=unit, data_class=x.data_class, ref=series_ref(x.average.key, x.month), period=f"{x.month:%Y-%m-%d}", note=x.text) if x and x.data_class is DataClass.FORECAST else None


def _import_row(mine: UserPrices, info: Imported, repo: Repo, unit: str | None) -> PriceBoardRow | None:
    s, shown = mine.read(info.id, unit, repo.as_of), unit or info.unit
    if s.empty:
        return None
    return _row(P.series_row(s), shown, id=info.id, kind="import", name=info.name, short=info.name, place=None, formula=None, native_unit=info.unit,
                note=f"Imported on {P.day(pd.Timestamp(info.imported_at))}" + (f" from {info.file}." if info.file else "."), data_class=DataClass.REPORTED, source=SOURCE, ref=None)


def _import_rows(mine: UserPrices, repo: Repo, unit: str | None) -> tuple[list[PriceBoardRow], list[str]]:
    """Every imported series with a price by this date, and what is wrong with any that cannot be read."""
    rows, problems = [], []
    try:
        for info in mine.list():
            try:
                rows.append(_import_row(mine, info, repo, unit))
            except ValueError as e:
                problems.append(str(e))
    except ValueError as e:
        problems.append(str(e))
    return [r for r in rows if r], problems


@router.get("/board", response_model=PriceBoardResponse)
def board(repo: RepoOn, mine: MineOn, unit: Annotated[Unit | None, Query(description="Show every price in this unit. Leave out for the unit each one is published in.")] = None) -> PriceBoardResponse:
    """Daily spot prices with their history as context, grouped by product. The public edition has EIA's averages instead."""
    newest = _newest(repo)
    groups = [PriceBoardGroup(id=gid, name=name, rows=[r for i, d in P.PRICES.items() if d.product in products and (r := _price_row(repo, i, unit))])
              for gid, (name, products) in SECTIONS.items()]
    imported, problems = _import_rows(mine, repo, unit)
    if repo.edition == "public":
        return PriceBoardResponse(
            at=f"{newest:%Y-%m-%d}", groups=[], missing=_missing(), context=_context(repo, unit), imports=imported, import_problems=problems,
            futures=PriceFutures(available=False, last_date=None, text=str(rights.left_out("futures_prices")), data_class=DataClass.UNAVAILABLE, curve=[]),
            not_available=[], method=O.METHOD, limitations=O.LIMITATIONS)
    f = P.futures(repo)
    curve = [PriceFuturesPoint(product=product, contract=x["contract"], value=x["value"], unit=x["unit"], ref=series_ref(x["key"], f.last_date)) for product, rows in f.curves.items() for x in rows]
    return PriceBoardResponse(
        at=f"{newest:%Y-%m-%d}", groups=[g for g in groups if g.rows], context=_context(repo, unit), imports=imported, import_problems=problems,
        futures=PriceFutures(available=f.available, last_date=f.last_date, text=f.reason, data_class=DataClass.REPORTED if f.available else DataClass.UNAVAILABLE, curve=curve),
        not_available=P.NOT_AVAILABLE, method=P.METHOD, limitations=P.LIMITATIONS)


@router.get("/spreads", response_model=PriceSpreadsResponse)
def spreads(repo: RepoOn, unit: Unit | None = None) -> PriceSpreadsResponse:
    """Regional differentials, crude spreads, jet regrade and cracks, with the same context as the board."""
    groups = [PriceBoardGroup(id=gid, name=name, rows=[r for i, d in P.SPREADS.items() if d.group == gid and (r := _spread_row(repo, i, unit))]) for gid, name in P.GROUPS.items()]
    return PriceSpreadsResponse(at=f"{_newest(repo):%Y-%m-%d}", groups=[g for g in groups if g.rows], missing=_missing() if repo.edition == "public" else None, method=P.METHOD, limitations=P.LIMITATIONS)


# ---------------------------------------------------------------------------
# History and detail
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class _Series:
    values: pd.Series
    name: str
    unit: str
    data_class: DataClass
    source: str
    short: str                      # for use inside a sentence
    key: str | None = None


def _series(repo: Repo, mine: UserPrices, id_: str, unit: str | None = None) -> _Series:
    """Any price, spread or imported series by id."""
    if id_.startswith(PREFIX):
        info = mine.info(id_)
        return _Series(mine.read(id_, unit, repo.as_of), info.name, unit or info.unit, DataClass.REPORTED, SOURCE, info.name)
    d = P.definition(id_)
    if repo.edition == "public":
        raise rights.left_out("spot_prices")
    if isinstance(d, P.PriceDef):
        return _Series(P.price(repo, id_, unit), d.name, unit or d.unit, DataClass.REPORTED, "EIA", d.short, d.key)
    return _Series(P.spread(repo, id_, unit), d.name, unit or d.unit, DataClass.DERIVED, "calculated from EIA prices", d.name)


def _line(s: pd.Series, id_: str, name: str, unit: str, data_class: DataClass, **kw) -> Line:
    return line_from(s.round(6) + 0.0, id_, name, unit, data_class, **kw)


class PriceHistoryResponse(Model):
    freq: str
    lines: list[Line]
    notes: list[str]


@router.get("/history", response_model=PriceHistoryResponse)
def history(repo: RepoAt, mine: Mine, ids: Annotated[list[str], Query(description="Prices, spreads or imported series. Repeat the parameter or separate ids with commas.")],
            unit: Unit | None = None, freq: Literal["D", "W"] = "D", start: Date | None = None, end: Date | None = None) -> PriceHistoryResponse:
    """Daily values or weekly averages of up to 12 series. Without a start date, this returns the five years up to the end date or the last price."""
    wanted = list(dict.fromkeys(i.strip() for part in ids for i in part.split(",") if i.strip()))
    if not 1 <= len(wanted) <= 12:
        raise ValueError("Choose between 1 and 12 series.")
    if start and end and start > end:
        raise ValueError("The start date is after the end date.")
    lines, empty = [], []
    for i in wanted:
        x = _series(repo, mine, i, unit)
        s = P.weekly(x.values) if freq == "W" else x.values
        s = s[s.index <= pd.Timestamp(end)] if end else s
        first = pd.Timestamp(start) if start else (s.index[-1] - pd.DateOffset(years=5) if len(s) else None)
        s = s[s.index >= first] if first is not None else s
        if s.empty:
            days = x.values.index
            why = "" if not len(days) else f" Its first price is from {P.day(days[0])}." if end and days[0] > pd.Timestamp(end) else f" Its last price is from {P.day(days[-1])}." if start and days[-1] < pd.Timestamp(start) else ""
            empty.append(f"{x.short} has no prices in this period.{why}")
        lines.append(_line(s, i, x.name, x.unit, DataClass.DERIVED if freq == "W" else x.data_class, key=x.key if freq == "D" else None, note=f"Source: {x.source}."))
    notes = ["Each point is the average of the trading days in a week, dated Friday. A week still in progress is left out."] if freq == "W" else []
    return PriceHistoryResponse(freq=freq, lines=lines, notes=notes + empty)


class PriceSeason(Model):
    """Weekly averages for a seasonal chart. The band uses the five years before the current one."""

    year: int
    slots: list[int]
    dates: list[str]
    current: list[Number]
    previous: list[Number]
    avg: list[Number]
    min: list[Number]
    max: list[Number]
    min10: list[Number]
    max10: list[Number]
    history_years: list[int]
    years: dict[str, list[Number]]
    data_class: DataClass = DataClass.DERIVED


class PriceDistribution(Model):
    """How often each level occurred over the last five years."""

    edges: list[float]
    share: list[float]              # percent of days in each bin
    days: int
    p5: float
    p25: float
    p50: float
    p75: float
    p95: float
    data_class: DataClass = DataClass.DERIVED


class PriceLeg(Model):
    id: str
    name: str
    weight: float                   # barrels of this for each barrel of the spread; minus means sold
    price: Quantity
    flags: list[PriceFlag]


class PriceDetailResponse(Model):
    row: PriceBoardRow
    history: Line                   # daily, five years
    season: PriceSeason | None
    movement: Line                  # rolling 60 trading days: volatility for a price, typical daily change for a spread
    correlation: Line | None        # rolling 60 trading days, between the two sides of a spread
    distribution: PriceDistribution | None
    legs: list[PriceLeg]
    method: list[str]


@router.get("/detail", response_model=PriceDetailResponse)
def detail(repo: RepoOn, mine: MineOn, id: Annotated[str, Query(description="A price, a spread or an imported series")], unit: Unit | None = None) -> PriceDetailResponse:
    """One price or spread in depth: history, seasonality, movement, correlation and distribution."""
    if id.startswith(PREFIX):
        return _detail(repo, _import_row(mine, mine.info(id), repo, unit), _series(repo, mine, id, unit))
    P.definition(id)
    if repo.edition == "public":
        raise rights.left_out("spot_prices")
    return _published_detail(repo, id, unit)


@answer(64)
def _published_detail(repo: Repo, id_: str, unit: str | None) -> PriceDetailResponse:
    return _detail(repo, _price_row(repo, id_, unit) if id_ in P.PRICES else _spread_row(repo, id_, unit), _series(repo, None, id_, unit))


def _detail(repo: Repo, row: PriceBoardRow | None, x: _Series) -> PriceDetailResponse:
    s = x.values
    if row is None or s.empty:
        raise LookupError(f"{x.name} has no prices by this date.")
    five = lambda v: v[v.index >= s.index[-1] - pd.DateOffset(years=5)]
    weekly, spread = P.weekly(s), P.SPREADS.get(row.id)
    legs = []
    for pid, weight in spread.legs if spread else ():
        d, p = P.PRICES[pid], P.price(repo, pid)
        p = p[p.index <= pd.Timestamp(row.date)]
        latest = Quantity(value=float(p.iloc[-1]), unit=d.unit, data_class=DataClass.REPORTED, ref=series_ref(d.key, p.index[-1]), period=f"{p.index[-1]:%Y-%m-%d}")
        legs.append(PriceLeg(id=pid, name=d.name, weight=weight, price=latest, flags=_price_row(repo, pid, None).flags))
    if spread:
        movement = _line(five(P.daily_swing(s).dropna()), "swing", "Typical daily change", x.unit, DataClass.DERIVED, note="Standard deviation of daily changes over 60 trading days.")
        correlation = _line(five(P.rolling_correlation(repo, row.id)), "correlation", "Correlation of daily changes", "", DataClass.DERIVED,
                            note="Between the two sides of the spread, over 60 trading days.")
    else:
        movement = _line(five(P.realised_volatility(s).dropna()), "volatility", "Volatility", "% a year", DataClass.DERIVED, note="From daily percentage moves over 60 trading days.")
        correlation = None
    spread_out = P.distribution(s)
    return PriceDetailResponse(row=row, history=_line(five(s), row.id, x.name, x.unit, x.data_class, key=x.key), season=PriceSeason(**seasonal_chart(weekly, "W")) if len(weekly) else None,
                               movement=movement, correlation=correlation, distribution=PriceDistribution(**spread_out) if spread_out else None, legs=legs, method=P.METHOD)


class PriceAverageResponse(Model):
    """One of the averages in EIA's outlook: every month since 2000, EIA's forecast, and what refiners paid for crude."""

    id: str
    name: str
    unit: str
    note: str
    limit: str                      # what an average for the country cannot say
    source: str
    see: PriceLink
    issued: str                     # when EIA's outlook came out
    last: Seasonal                  # the last month before EIA's forecast, against the same month of the five years before
    ahead: Quantity | None          # EIA's forecast for the present month
    over_crude: Seasonal | None     # the gross margin over crude in the last month. None for crude itself
    lines: list[Line]               # the average, EIA's forecast of it, and the cost of crude
    estimated_from: dict[str, str]  # by id of a line: the first month that EIA estimated, because its survey ended or is not out yet
    season: PriceSeason | None


@router.get("/average", response_model=PriceAverageResponse)
def average(repo: RepoOn, id: Annotated[str, Query(description="CRUDE, GASOLINE, ULSD, HEATING_OIL, JET or RESID")] = "ULSD", unit: Unit | None = None) -> PriceAverageResponse:
    """A US average from EIA's outlook, with EIA's forecast. The public edition shows it where the full one shows a spot price."""
    if id not in O.AVERAGES:
        raise LookupError(f"EIA's outlook has no wholesale average called {id[:60]}. Choose from {', '.join(O.AVERAGES)}.")
    return _average(repo, id, unit or "$/bbl")


@memo(32)
def _average(repo: Repo, id_: str, unit: str) -> PriceAverageResponse:
    a, issued = O.AVERAGES[id_], O.issued(repo)
    s, crude = (O.series(repo, i, unit) for i in (id_, "CRUDE"))
    if s.empty or issued is None:
        raise LookupError("This dataset has no outlook from EIA for this date.")
    turn = issued.to_period("M").start_time                             # the first month that EIA forecasts
    known, before = s[s.index < turn], crude[crude.index < turn]
    if known.empty:
        raise LookupError(f"EIA's outlook has no {a.short} for this date yet.")
    tidy = lambda stats: {k: _tidy(v) if isinstance(v, float) else v for k, v in stats.items()}
    since = lambda x: x[x.index >= "2000-01-01"]
    cls, month = O.class_of(repo, id_, known.index[-1]), known.index[-1]
    lines = [_line(since(known), id_, a.name, unit, cls, key=a.key)]
    if len(ahead := s[s.index >= month]) > 1:                           # it starts at the last month before it, so that the two lines join
        lines.append(_line(ahead, "ahead", "EIA's forecast", unit, DataClass.FORECAST, note=f"From EIA's outlook of {P.day(issued)}."))
    if id_ != "CRUDE":
        lines.append(_line(since(before), "CRUDE", O.AVERAGES["CRUDE"].name, unit, O.class_of(repo, "CRUDE", before.index[-1]), key=O.AVERAGES["CRUDE"].key))
    guessed = {i: next((f"{m:%Y-%m-%d}" for m in x.index[x.index >= "2000-01-01"] if O.class_of(repo, i, m) is not DataClass.REPORTED), None) for i, x in ((id_, known), ("CRUDE", before))}
    return PriceAverageResponse(
        id=id_, name=a.name, unit=unit, note=a.note, estimated_from={i: m for i, m in guessed.items() if m}, limit=O.LIMIT, source=O.SOURCE, see=PriceLink(text=O.PAGE.text, url=O.PAGE.url), issued=f"{issued:%Y-%m-%d}",
        last=seasonal_from(tidy(snapshot(known, "M")), unit, cls, series_ref(a.key, month)), ahead=_ahead(repo, id_, unit),
        over_crude=None if id_ == "CRUDE" else seasonal_from(tidy(snapshot((known - before).dropna(), "M")), unit, DataClass.DERIVED), lines=lines, season=PriceSeason(**seasonal_chart(known, "M")))


# ---------------------------------------------------------------------------
# Arbitrage
# ---------------------------------------------------------------------------
class ArbitragePrice(Model):
    """One side of the move: a series, a price you type, or both. A typed price wins, and the series still supplies the history."""

    series: str | None = None       # a price id, or an imported series
    value: Finite | None = None
    unit: Unit = "c/gal"


class ArbitrageAmount(Model):
    """A cost for each barrel, or a lump sum in dollars for the whole cargo. A lump sum needs ``volume_bbl``."""

    value: Finite
    unit: Literal["$/bbl", "$/gal", "c/gal", "$"] = "c/gal"


class ArbitrageRequest(Model):
    origin: ArbitragePrice
    destination: ArbitragePrice
    basis: Literal["spot", "forward"] = "spot"      # forward needs a typed destination price for the sale date
    freight: ArbitrageAmount | None = None
    tariff: ArbitrageAmount | None = None
    terminal: ArbitrageAmount | None = None
    storage_per_month: ArbitrageAmount | None = None
    other: ArbitrageAmount | None = None
    quality: ArbitrageAmount | None = None          # above zero when the cargo is worth more than the quoted grade
    loss_pct: Finite | None = None
    rate_pct: Finite | None = None                  # leave out to use the Treasury bill rate
    credit_margin_pct: Finite | None = None         # what your lender adds to the rate
    day_count: Literal[360, 365] = 365
    transit_days: Finite | None = None
    storage_days: Finite | None = None
    volume_bbl: Annotated[float, Field(gt=0, le=10_000_000, allow_inf_nan=False)] | None = None
    date: Date | None = None                        # loading date; leave out for the latest day with both prices
    route: Annotated[str, Field(max_length=80)] | None = None  # a trip from /prices/arbitrage/tariffs. It fills the tariff, the days and the losses that you leave out
    unit: Unit = "c/gal"                            # for the table, the history and the price risk


class ArbitrageLine(Model):
    id: str
    label: str
    kind: str                       # price, cost, subtotal or result
    value: PriceUnits
    data_class: DataClass
    source: str
    entered: bool                   # False when BARREL used zero because nothing was entered
    cargo_usd: Number               # for the whole cargo, in dollars. None without a cargo size


class ArbitrageBreakEven(Model):
    text: str
    freight: PriceUnits             # the highest freight that leaves no loss
    destination: PriceUnits         # the lowest sale price that leaves no loss
    origin: PriceUnits              # the highest purchase price that leaves no loss


class ArbitrageSensitivity(Model):
    id: str
    label: str
    value: PriceUnits               # change in margin


class ArbitrageGrid(Model):
    """Margin for each freight rate (rows) and destination price (columns), in the unit asked for."""

    unit: str
    destination: list[float]
    freight: list[float]
    margin: list[list[float]]


class ArbitrageRisk(Model):
    """How far the destination price moved over the same number of days in the last five years."""

    days: float
    unit: str
    p10: float
    p50: float
    p90: float
    share_wiped_out: Number         # percent of cases when the price moved far enough to leave a loss, for a barrel that is not sold or hedged. None if the deal already loses money
    observations: int
    start: str
    text: str
    data_class: DataClass = DataClass.DERIVED


class ArbitrageHistory(Model):
    """The same costs applied to every day of the last five years."""

    line: Line
    share_positive: float
    median: float
    held_up: Number                 # of days with a spot margin above zero, percent still above zero at the later sale price
    text: str


class ArbitrageOutcome(Model):
    """For a past loading date: what the price turned out to be."""

    date: str
    price: PriceUnits
    margin: PriceUnits
    text: str
    data_class: DataClass = DataClass.SCENARIO
    other_classes: OtherClasses = {"price": DataClass.REPORTED}


class ArbitrageCargo(Model):
    volume_bbl: float
    delivered_bbl: float
    margin_usd: float
    outlay_usd: float               # origin price times volume


class ArbitrageResponse(Model):
    basis: str
    executable: bool                # always False: see the statement
    statement: str
    headline: str
    loading_date: str
    sale_date: str
    lines: list[ArbitrageLine]
    margin: PriceUnits
    data_class: DataClass
    bill_pct: float | None          # the Treasury bill yield in use, in % a year. None if the user entered a rate, or if there is no yield for that date
    bill_term: str | None           # and the bill it comes from, such as "4-week"
    bill_date: str | None
    break_even: ArbitrageBreakEven
    sensitivities: list[ArbitrageSensitivity]
    grid: ArbitrageGrid
    risk: ArbitrageRisk | None
    history: ArbitrageHistory | None
    outcome: ArbitrageOutcome | None
    cargo: ArbitrageCargo | None
    not_entered: list[str]
    warnings: list[str]
    limitations: list[str]
    other_classes: OtherClasses = {"bill_pct": DataClass.REPORTED}


@dataclass(frozen=True)
class _Side:
    price: float                    # $/bbl
    source: str
    data_class: DataClass
    history: pd.Series | None       # $/bbl, up to the loading date
    name: str
    id: str | None = None           # the series behind it
    typed: bool = False             # True when the user entered the price


def _side(repo: Repo, mine: UserPrices, x: ArbitragePrice, on: pd.Timestamp, what: str) -> _Side:
    if x.series is None:
        return _Side(convert_price(x.value, x.unit, "$/bbl"), "You entered", DataClass.SCENARIO, None, f"the {what} price", typed=True)
    found = _series(repo, mine, x.series, "$/bbl")
    s = found.values[found.values.index <= on]
    if x.value is not None:
        return _Side(convert_price(x.value, x.unit, "$/bbl"), "You entered", DataClass.SCENARIO, s, found.short, x.series, typed=True)
    source = "Your file" if found.source == SOURCE else found.source
    return _Side(float(s[on]), f"{source}, {P.day(on)}", found.data_class, s, found.short, x.series)


@memo(64)
def _flags_on(repo: Repo, id_: str, day: pd.Timestamp) -> list[P.Flag]:
    return P.price_flags(repo, id_, day, until=day)


def _about_the_prices(repo: Repo, origin: _Side, destination: _Side, loading: pd.Timestamp) -> list[str]:
    """Warnings a trader needs before trusting the gap: different products or grades, and prices that may not reflect trade."""
    found = [A.mismatch(origin.id, destination.id)]
    for side in (origin, destination):
        if side.id in P.PRICES and not side.typed:
            # The "linked" warning names its own spread. The others need the name of the price.
            found += [f.text if f.kind == "linked" else f"{side.name}: {f.text[0].lower()}{f.text[1:]}" for f in _flags_on(repo, side.id, loading)]
    return list(dict.fromkeys(x for x in found if x))


def _loading_day(repo: Repo, mine: UserPrices, body: ArbitrageRequest) -> tuple[pd.Timestamp, bool]:
    """The last trading day up to the date asked for with every price that is needed, and whether it is the latest one."""
    sides = [_series(repo, mine, x.series, "$/bbl") for x in (body.origin, body.destination) if x.series and x.value is None]
    days = [x.values.index for x in sides]
    asked = pd.Timestamp(body.date) if body.date else None
    if not days:
        newest = _newest(repo)
        return asked or newest, asked is None or asked >= newest
    shared = days[0] if len(days) == 1 else days[0].intersection(days[1])
    if not len(shared):
        raise LookupError("These two prices have no day in common.")
    if asked is None:
        return shared[-1], True
    if asked > shared[-1]:
        raise ValueError(f"The latest day with {'both prices' if len(days) == 2 else 'this price'} is {P.day(shared[-1])}. Choose that day or an earlier one.")
    before = shared[shared <= asked]
    if not len(before) or (asked - before[-1]).days > 7:
        silent = list(dict.fromkeys(x.short for x in sides if not ((x.values.index <= asked) & (x.values.index >= asked - pd.Timedelta(days=7))).any()))
        raise LookupError(f"{V.join(silent)} {'has' if len(silent) == 1 else 'have'} no published price in the week before {P.day(asked)}." if silent
                          else f"These two prices have no day in common in the week before {P.day(asked)}.")
    return before[-1], before[-1] == shared[-1]


class ArbitrageSource(Model):
    id: str
    publisher: str
    title: str
    url: str
    date: str | None


class ArbitrageTariff(Model):
    """A pipeline trip with a public tariff. ``typical`` is what most shippers pay."""

    route: str                      # send this back as ``route`` to use the tariff in the worksheet
    name: str
    pipeline: str                   # the two halves of the name, for a list with one heading for each pipeline
    trip: str
    fits: bool                      # the pipeline joins the markets of the two chosen prices
    products: list[str]
    cost: PriceUnits                # what the worksheet uses: the typical tariff and the charge for losses
    typical: PriceUnits
    lowest: PriceUnits              # the rate for shippers who promise a volume, where there is one
    highest: PriceUnits             # the rate without any promise
    loss_charge: PriceUnits | None  # a fixed charge for losses, on top of the tariff
    loss_pct: Number                # or the share of the barrels that the pipeline keeps
    days: Number                    # typical days in transit
    days_low: Number
    days_high: Number
    days_class: DataClass | None
    effective: str                  # the first day of the tariff
    data_class: DataClass
    how: str
    sources: list[ArbitrageSource]


class ArbitrageTariffs(Model):
    tariffs: list[ArbitrageTariff]
    note: str


def _price_id(what: str, id_: str | None) -> str | None:
    if id_ is not None and id_ not in P.PRICES:
        raise ValueError(f"Choose a published price for the {what}, or leave it out.")
    return id_


@router.get("/arbitrage/tariffs", response_model=ArbitrageTariffs)
def arbitrage_tariffs(repo: RepoAt, origin: str | None = None, destination: str | None = None) -> ArbitrageTariffs:
    """Pipeline tariffs on file, first the ones that join the two prices. Ship freight is not here, because the cost of one voyage is not public."""
    found = A.filed_tariffs(repo, _price_id("origin", origin), _price_id("destination", destination))
    book, rows = logistics.book(), []
    for x in found:
        r = x.route
        rows.append(ArbitrageTariff(
            route=r.id, name=x.name, pipeline=" and ".join(book.system_names(r)), trip=f"{book.place_name(r.origin)} to {book.place_name(r.destination)}", fits=x.fits,
            products=list(r.products), cost=_units(x.cost), typical=_units(r.cost.span.mid), lowest=_units(r.cost.span.low), highest=_units(r.cost.span.high),
            loss_charge=_units(x.loss_charge) if x.loss_charge else None, loss_pct=x.loss_pct, days=r.days.span.mid if r.days else None, days_low=r.days.span.low if r.days else None,
            days_high=r.days.span.high if r.days else None, days_class=r.days.data_class if r.days else None, effective=f"{x.effective:%Y-%m-%d}", data_class=x.data_class, how=r.cost.how,
            sources=[ArbitrageSource(**s) for s in book.cite(r.cost.source_ids)]))
    if not rows:
        return ArbitrageTariffs(tariffs=[], note="BARREL has no tariff for this product that was in force on this date. Enter your own.")
    fits = sum(x.fits for x in found)
    known = origin is not None and destination is not None
    note = ("" if not known else "No pipeline tariff on file joins these two places. " if not fits else f"{fits} pipeline trip{'s join' if fits > 1 else ' joins'} these two places. ")
    return ArbitrageTariffs(tariffs=rows, note=note + "A tariff does not mean that the pipeline has room for your barrels. Ship freight is not public, so enter your own.")


@router.post("/arbitrage", response_model=ArbitrageResponse)
def arbitrage(repo: RepoAt, mine: Mine, body: ArbitrageRequest) -> ArbitrageResponse:
    """What moving a barrel would earn: landed cost, margin, break-evens and how much the answer depends on each input."""
    for what, x in (("origin", body.origin), ("destination", body.destination)):
        if x.series is None and x.value is None:
            raise ValueError(f"Choose a price series for the {what}, or enter a price.")
        if x.series in P.SPREADS:
            raise ValueError(f"The {what} must be a price, not a spread.")
    forward = body.basis == "forward"
    if forward and body.destination.value is None:
        raise ValueError("Enter the destination price for the sale date. BARREL has no forward prices.")
    loading, latest = _loading_day(repo, mine, body)
    origin, destination = _side(repo, mine, body.origin, loading, "origin"), _side(repo, mine, body.destination, loading, "destination")

    amount = lambda a: 0.0 if a is None else _per_barrel(a, body.volume_bbl)
    trip = _trip(repo, body, origin, destination)
    filed, trip_days = trip if body.tariff is None else None, trip.route.days if trip and body.transit_days is None else None
    kept = trip.loss_pct if trip and body.loss_pct is None else None        # the share of the barrels that the pipeline keeps
    transit, storage = trip_days.span.mid if trip_days else body.transit_days or 0.0, body.storage_days or 0.0
    bill = A.bill_rate(repo, transit + storage, loading) if body.rate_pct is None else None
    base, extra = body.rate_pct if body.rate_pct is not None else bill.pct if bill else 0.0, body.credit_margin_pct or 0.0
    deal = A.Deal(origin.price, destination.price, freight=amount(body.freight), tariff=filed.cost if filed else amount(body.tariff), storage_per_month=amount(body.storage_per_month), terminal=amount(body.terminal),
                  other=amount(body.other), quality=amount(body.quality), loss_pct=kept if kept is not None else body.loss_pct or 0.0, rate_pct=base + extra, transit_days=transit, storage_days=storage, day_count=body.day_count)
    A.check(deal)

    warnings = _about_the_prices(repo, origin, destination, loading) + (_about_the_trip(trip, origin, destination, loading) if trip else [])
    if body.rate_pct is None and bill is None:
        warnings.append("This dataset has no interest rates for that date. Enter a rate, or interest counts as zero.")
    if deal.storage_per_month and not storage:
        warnings.append("You entered a storage rate but no storage days, so storage counts as zero.")
    if transit + storage and origin.price < 0:
        warnings.append("The origin price is below zero, so the interest is a credit.")
    typed = {"Freight": deal.freight, "The tariff": deal.tariff, "The terminal fee": deal.terminal, "The storage rate": deal.storage_per_month, "Other costs": deal.other, "Quality": deal.quality}
    warnings += [f"{name} equals {_signed(v, '$/bbl').lstrip('+')}, which is very high. Check the unit." for name, v in typed.items() if abs(v) > A.HIGH_COST]

    inputs = {"freight": body.freight, "tariff": filed or body.tariff, "terminal": body.terminal, "other": body.other, "quality": body.quality, "losses": kept if kept is not None else body.loss_pct,
              "storage": body.storage_per_month if storage else None, "interest": trip_days or (body.transit_days if body.transit_days is not None else body.storage_days)}
    rate = f"{bill.text}{f', plus {extra:g}% margin' if extra else ''}" if bill else f"{deal.rate_pct:g}% a year"
    explained = {"interest": f"{rate}, for {deal.days:g} days", "losses": f"{deal.loss_pct:g}% of the volume, at the sale price", "storage": f"You entered a monthly rate, for {storage:g} days"}
    if filed:
        explained["tariff"] = filed.text
    if kept is not None:
        explained["losses"] += ", from the pipeline's tariff"
    if trip_days:
        explained["interest"] += f". {trip_days.span.mid:g} days is a typical trip on this pipeline"
    lines = []
    for row in A.worksheet(deal):
        side = {"origin": origin, "destination": destination}.get(row["id"])
        entered = side is not None or row["kind"] in {"subtotal", "result"} or inputs[row["id"]] is not None
        if side:
            source = side.source
        elif row["kind"] in {"subtotal", "result"}:
            source = "Sum of the lines above" if row["id"] == "landed" else "Destination price minus landed cost"
        elif not entered:
            source = "Not entered, so it counts as zero"
        else:
            typed = inputs[row["id"]]
            lump = isinstance(typed, ArbitrageAmount) and typed.unit == "$"
            source = explained.get(row["id"], f"You entered ${typed.value:,.0f} for {body.volume_bbl:,.0f} barrels" if lump else "You entered")
        lines.append(ArbitrageLine(id=row["id"], label=row["label"], kind=row["kind"], value=_units(row["value"]), data_class=side.data_class if side else filed.data_class if filed and row["id"] == "tariff" else DataClass.SCENARIO,
                                   source=source, entered=entered, cargo_usd=round(body.volume_bbl * row["value"], 2) + 0.0 if body.volume_bbl else None))
    not_entered = [line.label.lower() for line in lines if not line.entered]
    # A pipeline that joins the two places needs no ship, so its headline does not ask for freight.
    left_out = [x for x in not_entered if not (x == "freight" and trip and trip.fits)]

    shown = lambda per_barrel: _tidy(convert_price(per_barrel, "$/bbl", body.unit))
    table = A.grid(deal, body.unit)
    sale = loading + pd.Timedelta(days=round(deal.days))
    cargo = None
    if body.volume_bbl:
        volume = body.volume_bbl
        cargo = ArbitrageCargo(volume_bbl=volume, delivered_bbl=volume * deal.delivered, margin_usd=round(volume * deal.margin, 2), outlay_usd=round(volume * deal.origin, 2))
    return ArbitrageResponse(
        basis=body.basis, executable=False, statement=A.statement(forward, deal, loading, latest), headline=_headline(deal.margin, forward, left_out, A.different_products(origin.id, destination.id)), loading_date=f"{loading:%Y-%m-%d}",
        sale_date=f"{sale:%Y-%m-%d}", lines=lines, margin=_units(deal.margin), data_class=DataClass.SCENARIO,
        bill_pct=bill.pct if bill else None, bill_term=bill.term if bill else None, bill_date=f"{bill.date:%Y-%m-%d}" if bill else None,
        break_even=ArbitrageBreakEven(text=_break_even_text(deal, sale, body.unit), freight=_units(deal.break_even_freight), destination=_units(deal.break_even_destination),
                                      origin=_units(deal.break_even_origin)),
        sensitivities=[ArbitrageSensitivity(id=x["id"], label=x["label"], value=_units(x["value"])) for x in A.sensitivities(deal, body.unit)],
        grid=ArbitrageGrid(unit=body.unit, destination=[shown(v) for v in table["destination"]], freight=[shown(v) for v in table["freight"]],
                           margin=[[shown(v) for v in row] for row in table["margin"]]),
        risk=_risk(destination, deal, body.unit, forward), history=_past(origin, destination, deal, body.unit, any(x.entered for x in lines if x.kind == "cost")),
        outcome=None if forward or latest else _outcome(repo, mine, body.destination, destination.name, deal, sale, body.unit),
        cargo=cargo, not_entered=not_entered, warnings=warnings, limitations=A.LIMITATIONS)


def _trip(repo: Repo, body: ArbitrageRequest, origin: _Side, destination: _Side) -> A.FiledTariff | None:
    """The filed tariff that the user picked."""
    if body.route is None:
        return None
    trip = next((x for x in A.filed_tariffs(repo, origin.id if origin.id in P.PRICES else None, destination.id if destination.id in P.PRICES else None) if x.route.id == body.route), None)
    if trip is None:
        raise ValueError("BARREL has no such pipeline tariff for this product and date. Choose one from the list, or enter your own.")
    return trip


def _about_the_trip(trip: A.FiledTariff, origin: _Side, destination: _Side, loading: pd.Timestamp) -> list[str]:
    out = [A.wrong_place(trip, origin.id, destination.id)]
    if trip.effective > loading:
        out.append(f"This tariff is in force from {P.day(trip.effective)}, after your loading date. An earlier tariff was probably different.")
    return [x for x in out if x]


def _per_barrel(a: ArbitrageAmount, volume: float | None) -> float:
    if a.unit != "$":
        return convert_price(a.value, a.unit, "$/bbl")
    if not volume:
        raise ValueError("Enter the cargo size in barrels to use a lump sum.")
    return a.value / volume


def _break_even_text(d: A.Deal, sale: pd.Timestamp, unit: str) -> str:
    text = f"To avoid a loss, you must sell at {_signed(d.break_even_destination, unit).lstrip('+')} or more on {P.day(sale)}."
    if d.break_even_freight < 0:
        return text + " At the destination price above, no freight rate makes this move pay."
    return text + f" At the destination price above, freight can be up to {_money(d.break_even_freight, unit)}."


def _money(per_barrel: float, unit: str) -> str:
    """An amount without its sign, in words a trader would use."""
    v = abs(convert_price(per_barrel, "$/bbl", unit))
    return {"$/bbl": f"${v:.2f} a barrel", "$/gal": f"${v:.4f} a gallon", "c/gal": f"{v:.1f} c/gal"}[unit]


def _price(per_barrel: float, unit: str) -> str:
    """A price, with a minus sign when it is below zero, as WTI was on 20 April 2020."""
    return ("−" if per_barrel < 0 else "") + _money(per_barrel, unit)


def _signed(per_barrel: float, unit: str) -> str:
    return ("−" if per_barrel < 0 else "+") + _money(per_barrel, unit)


def _headline(margin: float, forward: bool, not_entered: list[str], different: bool = False) -> str:
    text = f"{'Forward estimate' if forward else 'Spot comparison'}{' of two different products' if different else ''}: a {'loss' if margin < 0 else 'margin'} of {_money(margin, 'c/gal')}, or {_money(margin, '$/bbl')}."
    left_out = [{"interest": "transit time"}.get(x, x) for x in not_entered if x in {"freight", "pipeline tariff", "terminal fees", "interest"}]
    return text + (f" This leaves out {V.join(left_out)}, because you have not entered {'it' if len(left_out) == 1 and not left_out[0].endswith('s') else 'them'}." if left_out else "")


def _often(share: float) -> str:
    """A share of days or cases. A rare one is not rounded away, and a common one is not rounded up to all."""
    return "less than 1%" if 0 < share < 1 else "more than 99%" if 99 < share < 100 else f"{share:.0f}%"


def _risk(destination: _Side, d: A.Deal, unit: str, forward: bool) -> ArbitrageRisk | None:
    if destination.history is None or destination.history.empty:
        return None
    spot, on = float(destination.history.iloc[-1]), destination.history.index[-1]
    r = A.price_risk(destination.history, d.days, A.room_to_fall(d, spot if forward else None))
    if r is None:
        return None
    text = f"Over {d.days:g} days, {destination.name} moved between {_signed(r['p10'], unit)} and {_signed(r['p90'], unit)} in 80% of cases since {pd.Timestamp(r['start']):%B %Y}."
    lost = r["share_wiped_out"]
    if forward:
        text += " If you have sold or hedged at the price you entered, you do not carry this risk."
        if lost is not None:
            text += f" If you have not, you sell at the spot price of the day. From {_price(spot, unit)} on {P.day(on)}, moves like these would {f'have left a loss {_often(lost)} of the time' if lost else 'never have left a loss'}."
    elif lost is not None:
        text += f" It fell far enough to wipe out this margin {_often(lost)} of the time." if lost else " It never fell far enough to wipe out this margin."
    convert = lambda v: _tidy(convert_price(v, "$/bbl", unit))
    return ArbitrageRisk(days=r["days"], unit=unit, p10=convert(r["p10"]), p50=convert(r["p50"]), p90=convert(r["p90"]), share_wiped_out=r["share_wiped_out"],
                         observations=r["observations"], start=r["start"], text=text)


def _past(origin: _Side, destination: _Side, d: A.Deal, unit: str, costs: bool) -> ArbitrageHistory | None:
    h = A.compare_history(origin.history, destination.history, d) if origin.history is not None and destination.history is not None else None
    if h is None:
        return None
    share, since = h["share_positive"], f"since {pd.Timestamp(h['start']):%B %Y}"
    above = lambda level: f"was above {level} on {_often(share)} of days" if share else f"has never been above {level}"
    if costs:
        text = f"With the same costs, the spot margin {above('zero')} {since}."
        if d.days and h["held_up"] is not None:
            text += f" On those days, the barrel would still have made money at the price {d.days:g} days later {_often(h['held_up'])} of the time."
        text += " Real freight and fees changed over that time, so this only shows how often the prices alone were wide enough."
    else:                                                                       # a gap between two prices is not a margin
        text = f"Before any costs, {destination.name} {above(origin.name)} {since}. Enter your costs to see how often the gap would have paid for them."
    line = _line(convert_price(h["spot"], "$/bbl", unit), "spot_margin", "Spot margin with your costs" if costs else "Gap before costs", unit, DataClass.SCENARIO)
    return ArbitrageHistory(line=line, share_positive=share, median=_tidy(convert_price(h["median"], "$/bbl", unit)), held_up=h["held_up"] if d.days else None, text=text)


def _outcome(repo: Repo, mine: UserPrices, destination: ArbitragePrice, name: str, d: A.Deal, sale: pd.Timestamp, unit: str) -> ArbitrageOutcome | None:
    """Uses every price in the view, so a sale date that has not come yet has no outcome."""
    o = A.outcome(_series(repo, mine, destination.series, "$/bbl").values, d, sale) if destination.series and d.days else None
    if o is None:
        return None
    result = "a margin" if o["margin"] >= 0 else "a loss"
    return ArbitrageOutcome(date=o["date"], price=_units(o["price"]), margin=_units(o["margin"]),
                            text=f"On {P.day(pd.Timestamp(o['date']))}, {name} was {_price(o['price'], unit)}. The barrel would have made {result} of {_money(o['margin'], unit)}.")


# ---------------------------------------------------------------------------
# Imported prices
# ---------------------------------------------------------------------------
class PriceFile(Model):
    """A CSV file with the columns date, series, value and unit."""

    text: str = Field(max_length=MAX_BYTES)
    file_name: str | None = Field(None, max_length=260)
    replace: bool = False           # drop the dates already stored for these series
    check_only: bool = False        # report problems without saving


class PriceFileProblem(Model):
    line: int
    text: str


class PriceFileSeries(Model):
    id: str
    name: str
    unit: str
    rows: int                       # valid prices in this file
    start: str
    end: str
    added: int | None = None        # new dates, once saved
    changed: int | None = None      # stored dates that took a new value


class PriceImportResponse(Model):
    saved: bool
    message: str
    lines_read: int
    series: list[PriceFileSeries]
    problems: list[PriceFileProblem]
    warnings: list[str]


class ImportedSeries(Model):
    id: str
    name: str
    unit: str
    rows: int
    start: str
    end: str
    imported_at: str
    file: str | None
    data_class: DataClass = DataClass.REPORTED
    source: str = SOURCE


class ImportedSeriesList(Model):
    columns: list[str] = ["date", "series", "value", "unit"]
    example: str = "date,series,value,unit\n2026-12-22,NYH RBOB barge,2.3150,$/gal"
    privacy: str = "Your prices stay on this computer, in data/user/prices. BARREL never sends them anywhere."
    series: list[ImportedSeries]


#: The same promise for the public site, where the calculation runs in the reader's browser and no folder exists.
IN_THE_BROWSER = "Your prices stay in this browser. BARREL never sends them anywhere."


@router.post("/import", response_model=PriceImportResponse)
def import_prices(mine: Mine, body: PriceFile) -> PriceImportResponse:
    """Check a CSV of your own prices and store it on this computer. A file with any problem is not saved."""
    parsed = parse(body.text)
    ready = not parsed.problems
    report = {r["id"]: r for r in mine.save(parsed, body.file_name, body.replace)} if ready and not body.check_only else {}
    series = [PriceFileSeries(id=PREFIX + sid, name=parsed.names[sid], unit=parsed.units[sid], rows=len(f), start=f"{f['period'].iloc[0]:%Y-%m-%d}", end=f"{f['period'].iloc[-1]:%Y-%m-%d}",
                              added=report.get(PREFIX + sid, {}).get("added"), changed=report.get(PREFIX + sid, {}).get("changed")) for sid, f in parsed.series.items()]
    if not ready:
        message = "Nothing was saved. Fix the lines below and try again."
    elif body.check_only:
        message = "The file is valid. Nothing has been saved yet."
    else:
        message = f"Saved {'in this browser' if get_settings().public else 'on this computer'}. BARREL never sends these prices anywhere."
    return PriceImportResponse(saved=bool(report), message=message, lines_read=parsed.rows, series=series, warnings=parsed.warnings,
                               problems=[PriceFileProblem(line=p.line, text=p.text) for p in parsed.problems])


@router.get("/imports", response_model=ImportedSeriesList)
def imports(mine: Mine) -> ImportedSeriesList:
    """The price series you have imported."""
    kept = [ImportedSeries(id=i.id, name=i.name, unit=i.unit, rows=i.rows, start=i.start, end=i.end, imported_at=i.imported_at, file=i.file) for i in mine.list()]
    return ImportedSeriesList(series=kept, **({"privacy": IN_THE_BROWSER} if get_settings().public else {}))


@router.delete("/imports/{id}", response_model=ImportedSeriesList)
def remove_import(mine: Mine, id: str) -> ImportedSeriesList:
    """Delete one imported series from this computer."""
    mine.remove(id if id.startswith(PREFIX) else PREFIX + id)
    return imports(mine)


# ---------------------------------------------------------------------------
# Fair value
# ---------------------------------------------------------------------------
class FairValueDriver(Model):
    id: str
    label: str
    effect: float                   # c/gal added to the average of the weeks the model learned from
    input: Number                   # what the report showed
    unit: str
    why: str
    ref: str | None
    data_class: DataClass = DataClass.ESTIMATED
    other_classes: OtherClasses = {"input": DataClass.REPORTED}


class FairValueAlternative(Model):
    id: str
    name: str
    value: Number


class FairValueNow(Model):
    report_week: str                # the week that EIA's report covers
    released_at: str
    window_start: str               # the days whose average spread this estimates
    window_end: str
    fair: Quantity
    low80: Number
    high80: Number
    low95: Number
    high95: Number
    held80: Annotated[Number, Field(description="Percent of the test weeks since January 2020 that the 80% range held. Show it beside the range. None until the test has a year of results")] = None
    held95: Annotated[Number, Field(description="The same for the 95% range")] = None
    last: Quantity | None           # the latest published daily spread
    gap: Number                     # last spread minus fair value
    text: str
    average: float                  # where the model starts, before any driver
    drivers: list[FairValueDriver]  # effects add up to fair value minus the average
    alternatives: list[FairValueAlternative]        # what the other models and the baselines say


class FairValueHistory(Model):
    """One value for each weekly report, dated by the week it covers. Every estimate uses earlier weeks only."""

    dates: list[str]
    actual: list[Number]
    fair: list[Number]
    residual: list[Number]          # actual minus fair value
    no_change: list[Number]
    low80: list[Number]
    high80: list[Number]
    low95: list[Number]
    high95: list[Number]
    data_class: DataClass = DataClass.ESTIMATED
    other_classes: OtherClasses = {"actual": DataClass.DERIVED, "no_change": DataClass.DERIVED}


class FairValueScore(Model):
    weeks: int
    mae: Number                     # average error, c/gal
    rmse: Number
    bias: Number                    # above zero means the estimates were too high
    correlation: Number
    against_no_change: Number       # average error minus that of "no change"; below zero is better
    p: Number                       # chance of a difference this large if both were equally good


class FairValueModel(Model):
    id: str
    name: str
    description: str
    kind: Literal["model", "baseline"]
    shown: bool
    settings: str
    tuning: FairValueScore          # weeks up to 2019, used to choose settings
    test: FairValueScore            # weeks from 2020
    data_class: DataClass = DataClass.DERIVED


class FairValueCoverage(Model):
    period: str
    level: int
    weeks: int
    inside: Number                  # percent of weeks inside the range
    data_class: DataClass = DataClass.DERIVED


class FairValueYear(Model):
    year: int
    weeks: int
    model: float
    no_change: float
    data_class: DataClass = DataClass.DERIVED


class FairValueGapTest(Model):
    """Average error of four guesses of the spread some reports later."""

    period: str
    ahead: int
    weeks: int
    no_change: Number
    fair: Number
    long_run: Number
    past_year: Number
    against_no_change: Number       # chance of a difference this large if fair value and no change were equally good
    against_long_run: Number
    data_class: DataClass = DataClass.DERIVED


class FairValueCheck(Model):
    id: str
    title: str
    ok: bool
    text: str


class FairValueEffect(Model):
    """One line of the regression on every week. It describes the past and is not used for estimates."""

    id: str
    label: str
    unit: str
    typical_move: float
    effect: float                   # c/gal for a typical move
    low: float
    high: float
    p: float
    expected_sign: int              # +1 or -1 where economics is clear, 0 where it is open
    vif: float                      # overlap with the other inputs; above 5 is high


class FairValueStatistics(Model):
    """The numbers behind the checks."""

    regression_weeks: int
    r2: float
    effects: list[FairValueEffect]
    spread_adf_p: float
    spread_kpss_p: float
    residual_adf_p: float
    residual_kpss_p: float
    error_autocorrelation: float
    durbin_watson: float
    independent_weeks: float
    condition_number: float
    break_date: str
    break_statistic: float
    break_bar: float                # 95% level from simulated histories without a break
    break_p: float
    recent_error_ratio: float


class FairValueVerdict(Model):
    beats_no_change: bool | None
    headline: str
    points: list[str]


class FairValueResponse(Model):
    available: bool
    reason: str | None = None
    question: str = V.QUESTION
    spread: str = P.SPREADS[V.SPREAD].name
    unit: str = V.UNIT
    data_class: DataClass = DataClass.ESTIMATED
    verdict: FairValueVerdict | None = None
    now: FairValueNow | None = None
    history: FairValueHistory | None = None
    models: list[FairValueModel] = []
    coverage: list[FairValueCoverage] = []
    years: list[FairValueYear] = []
    gap_tests: list[FairValueGapTest] = []
    checks: list[FairValueCheck] = []
    statistics: FairValueStatistics | None = None
    notes: list[str] = []
    method: list[str] = V.METHOD
    limitations: list[str] = V.LIMITATIONS
    trained_at: str | None = None
    dataset_version: str | None = None
    stale: bool = False
    update_command: str = V.COMMAND


@router.get("/fair-value", response_model=FairValueResponse)
def fair_value(repo: RepoOn, models: Models) -> FairValueResponse:
    """What the NYH - USGC ULSD spread has usually been in conditions like these, and how far to trust that."""
    if repo.edition == "public":
        return FairValueResponse(available=False, data_class=DataClass.UNAVAILABLE, reason=str(rights.left_out("fair_value")))
    stored = V.load(models)
    if stored is None:
        return FairValueResponse(available=False, data_class=DataClass.UNAVAILABLE, reason=f"The fair-value models have not been trained yet. Run {V.COMMAND}.")
    return _fair_value(repo, str(models), stored.report["trained_at"])


@answer(32)
def _fair_value(repo: Repo, folder: str, trained_at: str) -> FairValueResponse:
    stored = V.load(Path(folder))
    report, w = stored.report, V.as_seen(stored, repo.as_of)
    about = {"trained_at": trained_at, "dataset_version": report["dataset_version"]}
    if w.empty:
        first = pd.Timestamp(stored.weeks["released_at"].iloc[0]).tz_convert("America/New_York")
        reason = f"The first estimate is for the report of {P.day(first)}. The models need three years of history before that."
        return FairValueResponse(available=False, data_class=DataClass.UNAVAILABLE, reason=reason, **about)
    live, shown = repo.as_of is None, report["model"]
    names = {m["id"]: m["name"] for m in report["models"]}
    notes, newest = [], repo.latest_period("W")
    stale = newest > w.index[-1]
    if stale:
        notes.append(f"These models were trained before EIA's report on the week of {P.day(newest)}. The estimate below is from the week of {P.day(w.index[-1])}. Run the update command to include the newer report.")
    elif live and "data" in report and report["data"] != V.fingerprint(V.usable(*V.dataset(repo))[0]):
        stale = True
        notes.append("Some figures that these models use have changed since they were trained, for example the weather. Run the update command to include the change.")
    if not live:
        notes.append("The checks and the regression use the whole history, so they are not shown for a past date.")
        if pd.Timestamp(repo.as_of).tz_localize(None) <= V.TUNING_END:
            notes.append("BARREL chose the settings with data up to the end of 2019. For this date, the inputs are only what was known then, but the settings are not.")
    notes += [f"Not used: {V.INPUTS[i].label.lower()}. {reason}" for i, reason in report["missing"].items()]
    if pd.isna(w[shown].iloc[-1]):
        notes.append(f"There is no estimate for the report on the week of {P.day(w.index[-1])}, because an input was missing or not yet public when it came out.")
    gone = w[w[shown].isna()]
    if len(gone):
        notes.append(f"{len(gone)} {'week has' if len(gone) == 1 else 'weeks have'} no estimate, because an input was missing or not yet public.")

    dates = [f"{d:%Y-%m-%d}" for d in w.index]
    column = lambda c: w[c].round(3).tolist()
    lines = {"actual": column("spread"), "fair": column(shown), "residual": (w["spread"] - w[shown]).round(3).tolist(), **{c: column(c) for c in ("no_change", "low80", "high80", "low95", "high95")}}
    return FairValueResponse(
        available=True, verdict=FairValueVerdict(**{k: v for k, v in V.verdict(w, report).items() if k != "beats"}), now=_fair_now(repo, w, report, names),
        history=FairValueHistory(dates=dates, **lines), models=_fair_models(w, report, names), coverage=[FairValueCoverage(**c) for c in V.coverage(w)],
        years=[FairValueYear(**y) for y in V.by_year(w, shown)], gap_tests=[FairValueGapTest(**g) for g in V.gaps(w)],
        checks=[FairValueCheck(**c) for c in V.checks(report)] if live else [], statistics=_fair_statistics(report) if live else None, notes=notes, method=V.method(report, w), stale=stale, **about)


def _fair_now(repo: Repo, w: pd.DataFrame, report: dict, names: dict[str, str]) -> FairValueNow | None:
    """The estimate for the newest report."""
    row, week, shown = w.iloc[-1], w.index[-1], report["model"]
    if pd.isna(row[shown]):
        return None
    fair, drivers = float(row[shown]), []
    for i in report["inputs"]:
        d = V.INPUTS[i]
        if i not in V.SEASON:
            ref = series_ref(d.key, week) if d.key and d.key.startswith("W.") else None
            drivers.append(FairValueDriver(id=i, label=d.label, effect=_tidy(row[f"part_{i}"]), input=_tidy(row[i]), unit=d.unit, why=d.why, ref=ref))
    season = V.INPUTS[V.SEASON[0]]
    drivers.append(FairValueDriver(id="season", label=season.label, effect=_tidy(sum(row[f"part_{i}"] for i in V.SEASON)), input=None, unit="", why=season.why, ref=None))

    daily = P.spread(repo, V.SPREAD, V.UNIT)
    last = _tidy(daily.iloc[-1]) if len(daily) else None
    cents, held = lambda v: f"{v:.1f}".replace("-", "−"), V.measured(w)
    text = f"Fair value is {cents(fair)} c/gal."
    if last is not None:
        inside = None if pd.isna(row["low80"]) else row["low80"] <= last <= row["high80"]
        text += f" The spread was {cents(last)} on {P.day(daily.index[-1])}, {abs(last - fair):.1f} {'above' if last >= fair else 'below'} fair value"
        text += "." if inside is None else f" and {'inside' if inside else 'outside'} the 80% range of {cents(row['low80'])} to {cents(row['high80'])}."
        text += f" In the test, that range held the spread in {held[80]:.0f}% of the weeks." if inside is not None and held else ""
    others = [FairValueAlternative(id=i, name=name, value=_tidy(row[i])) for i, name in [*names.items(), *((i, b[0]) for i, b in V.BASELINES.items())] if i != shown]
    return FairValueNow(
        report_week=f"{week:%Y-%m-%d}", released_at=row["released_at"].isoformat(), window_start=f"{row['start']:%Y-%m-%d}", window_end=f"{row['end']:%Y-%m-%d}",
        fair=Quantity(value=_tidy(fair), unit=V.UNIT, data_class=DataClass.ESTIMATED, period=f"{week:%Y-%m-%d}", note=f"{names[shown]}, fitted on earlier weeks only."),
        last=Quantity(value=last, unit=V.UNIT, data_class=DataClass.DERIVED, period=f"{daily.index[-1]:%Y-%m-%d}", note=f"Based on {EIA}.") if last is not None else None,
        gap=None if last is None else _tidy(last - fair), text=text, average=_tidy(row["base"]), drivers=sorted(drivers, key=lambda d: -abs(d.effect)), alternatives=others,
        **{k: _tidy(row[k]) for k in ("low80", "high80", "low95", "high95")}, **{f"held{level}": share for level, share in held.items()})


def _fair_models(w: pd.DataFrame, report: dict, names: dict[str, str]) -> list[FairValueModel]:
    found = {(r["id"], r["period"]): r for r in V.scores(w, [*V.BASELINES, *names])}

    def score(i: str, period: str) -> FairValueScore:
        r = found[i, period]
        against = r["against"] or {"mean": None, "p": None}
        return FairValueScore(**{k: r[k] for k in ("weeks", "mae", "rmse", "bias", "correlation")}, against_no_change=against["mean"], p=against["p"])

    out = [FairValueModel(id=i, name=name, description=text, kind="baseline", shown=False, settings="", tuning=score(i, "tuning"), test=score(i, "test")) for i, (name, text) in V.BASELINES.items()]
    for m in report["models"]:
        settings = ", ".join(f"{k} {v:g}" for k, v in m["settings"].items())
        out.append(FairValueModel(id=m["id"], name=m["name"], description=m["description"], kind="model", shown=m["id"] == report["model"], settings=settings,
                                  tuning=score(m["id"], "tuning"), test=score(m["id"], "test")))
    return out


def _fair_statistics(report: dict) -> FairValueStatistics:
    r, s, a, c, b = (report[k] for k in ("regression", "stationarity", "autocorrelation", "collinearity", "breaks"))
    fields = ("id", "label", "unit", "typical_move", "effect", "low", "high", "p", "expected_sign")
    return FairValueStatistics(
        regression_weeks=r["weeks"], r2=r["r2"], effects=[FairValueEffect(**{k: x[k] for k in fields}, vif=c["vif"][x["id"]]) for x in r["coefficients"]],
        spread_adf_p=s["spread"]["adf_p"], spread_kpss_p=s["spread"]["kpss_p"], residual_adf_p=s["residual"]["adf_p"], residual_kpss_p=s["residual"]["kpss_p"], error_autocorrelation=a["lag1"],
        durbin_watson=a["durbin_watson"], independent_weeks=a["effective_weeks"], condition_number=c["condition_number"], break_date=b["date"], break_statistic=b["statistic"], break_bar=b["bar_95"],
        break_p=b["p"], recent_error_ratio=report["drift"]["ratio"])
