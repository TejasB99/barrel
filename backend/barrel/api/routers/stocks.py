"""Inventory detail: pace, builds and draws, the same week in earlier years, and regions side by side.

Every view takes weekly or monthly figures (``freq``). Weekly is the default.
"""

from __future__ import annotations

from typing import Literal

import pandas as pd
from fastapi import APIRouter, Query

from ...analytics import balances as B
from ...analytics import inventory as I
from ...analytics.lineage import series_ref
from ...analytics.seasonality import PANDEMIC, Spec, seasonal_chart, seasonal_table, snapshot
from ...core.taxonomy import PRODUCTS, REGIONS, SUBPADDS, DataClass
from ...store.repo import Repo
from ..deps import ProductId, RegionId, RepoAt, answer, definition_note, seasonal, seasonal_from
from ..schemas import Model, Number, OtherClasses, Seasonal
from .inventory import PRODUCT_ROWS, STOCK_REGIONS, Freq, has_stopped, last_period, subject

router = APIRouter(prefix="/inventory", tags=["inventories"])
Years = Query(5, ge=3, le=15, description="How many earlier years define normal")
Periods = Query(104, ge=13, le=1040, description="How many weeks or months to show")
WORD = {"W": "weekly", "M": "monthly"}
NEW, NO_AVERAGE = "Fewer than three earlier years.", "Stocks are zero, or there are too few earlier years."


def _name(product: str) -> str:
    """The product inside a sentence. Only the first letter changes, so that RBOB stays RBOB."""
    name = PRODUCTS[product].name
    return name[0].lower() + name[1:]


def _date(d: pd.Timestamp, freq: str) -> str:
    return f"{d:%b %Y}" if freq == "M" else f"{d.day} {d:%b %Y}"


def _missing(repo: Repo, freq: str, what: str) -> str:
    """Why there is no such series. The small reference set holds a few of EIA's figures, so a gap in it says nothing about EIA."""
    return f"BARREL's small reference set has no {WORD[freq]} {what}." if repo.reference_set else f"EIA does not publish {WORD[freq]} {what}."


def _none_shown(repo: Repo, keys: list[str], what: str, freq: str, end: pd.Timestamp) -> LookupError:
    """Why a view of several series is empty: EIA never publishes them, or its figures start later or stop earlier."""
    known = [s for k in keys if not (s := repo.get(k)).empty]
    if not known:
        return LookupError(_missing(repo, freq, f"stocks for {what}"))
    first, last = min(s.index[0] for s in known), max(s.index[-1] for s in known)
    return LookupError(f"EIA's {WORD[freq]} stocks for {what} {'start' if first > end else 'stop'} {'in' if freq == 'M' else 'on'} {_date(first if first > end else last, freq)}.")


def _stocks(repo: Repo, product: str, region: str, freq: str, at: str | None = None) -> tuple[str, pd.Series]:
    key, what = B.inventory_key(product, region, freq), f"{_name(product)} stocks for {REGIONS[region].name}"
    s = repo.get(key)
    if s.empty:
        raise LookupError(f"No {WORD[freq]} {what} had been published by then." if repo.has(key) else _missing(repo, freq, what))
    if at and s.index[0] > pd.Timestamp(at):
        raise LookupError(f"{WORD[freq].capitalize()} {what} start {'in' if freq == 'M' else 'on'} {_date(s.index[0], freq)}.")
    return key, s[s.index <= pd.Timestamp(at)] if at else s


class PastLevel(Model):
    """The level on an earlier date, against what was normal then."""

    periods: int                            # weeks or months before the latest
    date: str
    ref: str
    value: Number
    deviation_pct: Number
    percentile: Number
    robust_z: Number
    other_classes: OtherClasses = {"value": DataClass.REPORTED}


class Move(Model):
    """The change over the last few weeks or months beside the usual change. MMbbl."""

    periods: int
    change: Number
    normal: Number
    excess: Number


class NormalShift(Model):
    """The last five full years against the five before them."""

    pct: Number
    recent: Number
    earlier: Number
    recent_years: tuple[int, int]
    earlier_years: tuple[int, int]
    against_earlier_pct: Number             # the latest level against the same week in the five earlier years


class Extreme(Model):
    """How far back to go for a lower level at this time of year, or for a higher one if stocks are above average."""

    side: Literal["low", "high"]
    since: int | None                       # None: not in any year of the history
    first: int                              # the first year with a figure


class Restated(Model):
    """A month in which EIA changed what the figure counts. The step in the level was neither a build nor a draw."""

    date: str
    size: Number                            # how far the level stepped, MMbbl


class LevelOnDate(Model):
    """What EIA reported for one week or month. MMbbl."""

    date: str
    ref: str
    value: Number
    data_class: DataClass = DataClass.REPORTED


class YearCompared(Model):
    """A year in the average, by its level at this time of year. In a year with 53 Fridays two weeks share the last place, and their mean counts. MMbbl."""

    year: int
    value: Number
    reports: list[LevelOnDate]
    data_class: DataClass


class WithoutReserve(Model):
    """Stocks of all petroleum without the Strategic Petroleum Reserve, whose level follows policy and not the market. MMbbl."""

    value: Number
    avg: Number                             # the same difference in earlier years
    deviation_pct: Number
    reserve: Number
    reserve_ref: str
    other_classes: OtherClasses = {"reserve": DataClass.REPORTED}


class WithReserve(Model):
    """Crude with the Strategic Petroleum Reserve, as the balance counts it. BARREL compares crude without the reserve. MMbbl."""

    value: Number
    avg: Number
    deviation_pct: Number
    ref: str
    other_classes: OtherClasses = {"value": DataClass.REPORTED}


class InventoryReading(Model):
    """Level, pace and context for one stock series. Rates are kb/d, volumes MMbbl.

    Fields named after weeks hold the monthly equivalent for a monthly series: ``percentile_change_4``
    is one month, ``percentile_change_52`` is twelve.
    """

    key: str
    freq: str
    at: str
    stocks: Seasonal
    compared: list[YearCompared]            # the years behind the average, newest first
    days_of_supply: Seasonal | None         # weekly where EIA publishes weekly demand (US), otherwise the latest month
    days_of_supply_freq: Freq | None
    days_of_supply_note: str
    percentile_change_4: Number
    percentile_change_52: Number
    pace_kbd: Number
    normal_pace_kbd: Number
    pattern_error: Number
    cumulative_deviation: Number
    streak: int
    change_percentile: Number
    change_years: int
    normal_shift_pct: Number
    normal_shift: NormalShift | None
    extreme: Extreme | None
    without_reserve: WithoutReserve | None  # only where the figure includes the reserve
    with_reserve: WithReserve | None        # only for crude, where the region holds a part of the reserve
    cushing: Seasonal | None                # only for crude, in the Midwest and in the country: the tanks where the US crude future delivers
    restated: list[Restated]                # in the whole history, oldest first
    levels: list[PastLevel]
    moves: list[Move]
    weeks_to_low: int | None
    days_to_low: int | None
    low_date: str | None
    low_level: Number                       # what stocks would meet on that date, or the low they are below
    low_note: str
    meanings: dict[str, str]
    method: list[str]
    limitations: list[str]
    data_class: DataClass = DataClass.DERIVED


def _method(spec: Spec, freq: str) -> list[str]:
    """How a reading is made, for the button on the screen. It covers what a careful reader asks first: week 53, gaps, freak years and changes of definition."""
    n, weekly, noun = I.spell(spec.years), freq == "W", I.SPANS[freq].noun
    return [
        f"Normal is the average of the same {noun} in the {n} years before. The range runs from the lowest to the highest of them. There is no average unless {I.spell(spec.min_years)} of these years have a figure.",
        *(["A year has 52 fixed weeks, counted from 1 January, so a leap year or a 53rd Friday never shifts the comparison. Where two weeks of a year share the last place, their mean counts.",
           f"The percentile and the z-scores also count the two weeks on either side, because {n} values are too few to rank against."] if weekly else []),
        "The robust z-score measures from the median, so one extreme year hardly moves it.",
        f"A build or draw is the difference between two reports in a row. After a gap there is none. {'' if weekly else 'The step that a new definition leaves in the level is neither a build nor a draw. '}".strip(),
        "The pandemic, 13 Mar 2020 to 30 Jun 2021, is left out of normal." if spec.exclude_pandemic else "The pandemic counts as normal until you leave it out.",
    ]


def _limitations(spec: Spec, freq: str) -> list[str]:
    n, weekly = I.spell(spec.years), freq == "W"
    return [
        f"Normal is only the last {n} years. When stocks fall for years, normal falls with them.",
        "Weekly stocks are EIA's estimates from a sample of companies. The monthly figures from all of them follow about two months later." if weekly else "Monthly figures come out about two months after the month. The weekly report is newer, but EIA estimates it from a sample of companies.",
        "Every figure is EIA's latest revision. EIA offers no earlier versions for download, so a past date shows what had been published by then in today's values.",
        f"The time to the {n}-year low draws the recent pace out in a straight line, and what followed in earlier years is a record. Neither is a forecast.",
    ]


def _meanings(years: int, freq: str) -> dict[str, str]:
    n, weekly = I.spell(years), freq == "W"
    this, that, span = ("this week", "each week", "four weeks") if weekly else ("this month", "each month", "month")
    return {
        "percentile": f"Share of the last {n} years, for this time of year, with lower stocks. 0 is the lowest and 100 the highest."
                      + (" Two weeks on either side are counted too, so that 25 or more values are compared." if weekly else ""),
        "pace_kbd": f"Average daily change over the last {span}.",
        "normal_pace_kbd": f"Average daily change over the same {span} in the last {n} years.",
        "pattern_error": f"How far {'four-week' if weekly else 'monthly'} changes have typically been from the {n}-year average change, over the last five years.",
        "cumulative_deviation": f"{'Thirteen weeks' if weekly else 'Three months'} of changes, less the normal change for {that}.",
        "change_percentile": f"Where {this}'s change ranks among all earlier years{' within two weeks of this date' if weekly else ' for the same month'}. 0 is the largest draw.",
        "normal_shift_pct": "The average of the last five full years against the five before. A large shift means that normal itself has moved.",
        "weeks_to_low": f"Time until stocks would meet the {n}-year low, if the pace of the last {span} continued.",
        "z": f"Distance from the average in standard deviations, over the last {n} years{' and two weeks on either side' if weekly else ''}.",
        "robust_z": "The same distance, measured from the median so that one extreme year counts for less.",
        "exclude_pandemic": f"Leaves {_date(PANDEMIC[0], 'W')} to {_date(PANDEMIC[1], 'W')} out of what counts as normal.",
    }


@router.get("/reading", response_model=InventoryReading)
def reading(repo: RepoAt, product: ProductId, region: RegionId, freq: Freq = "W", at: str | None = None, years: int = Years, exclude_pandemic: bool = False) -> InventoryReading:
    """How unusual stocks are, and whether that is changing."""
    return _reading(repo, product, region, freq, at, years, exclude_pandemic)


def _restated(repo: Repo, product: str, region: str, freq: str) -> tuple[I.Restated, ...]:
    """When EIA changed what its stock figures count. Only monthly figures come with a published change to test them against."""
    return I.restatements(repo.get(f"M.stocks_end.{product}.{region}"), repo.get(f"M.stock_change.{product}.{region}")) if freq == "M" else ()


@answer(128)
def _reading(repo: Repo, product: str, region: str, freq: str, at: str | None, years: int, exclude: bool) -> InventoryReading:
    key, s = _stocks(repo, product, region, freq, at)
    spec = Spec(years=years, exclude_pandemic=exclude)
    restated = _restated(repo, product, region, freq)
    r = I.reading(s, None, spec, freq, restated)
    days, days_freq, days_note = _days_of_supply(repo, product, region, freq, r.date, spec)
    shift = r.shift and NormalShift(pct=r.shift.pct, recent=r.shift.recent, earlier=r.shift.earlier, against_earlier_pct=r.shift.against_earlier_pct,
                                    recent_years=(r.date.year - 5, r.date.year - 1), earlier_years=(r.date.year - 10, r.date.year - 6))
    return InventoryReading(
        key=key, freq=freq, at=f"{r.date:%Y-%m-%d}", stocks=seasonal(repo, key, r.date, spec), compared=_compared(key, s, spec, freq),
        days_of_supply=days, days_of_supply_freq=days_freq, days_of_supply_note=days_note,
        percentile_change_4=r.percentile_change_4, percentile_change_52=r.percentile_change_52, pace_kbd=r.pace, normal_pace_kbd=r.normal_pace,
        pattern_error=r.pattern_error, cumulative_deviation=r.cumulative_deviation, streak=r.streak, change_percentile=r.change_percentile,
        change_years=r.change_years, normal_shift_pct=r.normal_shift_pct, normal_shift=shift, extreme=r.extreme and Extreme(side=r.extreme.side, since=r.extreme.since, first=r.extreme.first),
        without_reserve=_without_reserve(repo, product, region, freq, s, spec), with_reserve=_with_reserve(repo, product, region, freq, r.date, spec),
        cushing=_cushing(repo, freq, r.date, spec) if product == "CRUDE" and region in ("US", "P2") else None,
        restated=[Restated(date=f"{x.date:%Y-%m-%d}", size=x.size) for x in restated],
        levels=[PastLevel(periods=x.periods, date=f"{x.date:%Y-%m-%d}", ref=series_ref(key, x.date), value=x.value, deviation_pct=x.deviation_pct, percentile=x.percentile, robust_z=x.robust_z) for x in r.levels],
        moves=[Move(periods=m.periods, change=m.change, normal=m.normal, excess=None if m.change is None or m.normal is None else m.change - m.normal) for m in r.moves],
        weeks_to_low=r.weeks_to_low, days_to_low=r.low.days, low_date=None if r.low.date is None else f"{r.low.date:%Y-%m-%d}", low_level=r.low.level, low_note=r.low.note,
        meanings=_meanings(years, freq), method=_method(spec, freq), limitations=_limitations(spec, freq))


def _compared(key: str, s: pd.Series, spec: Spec, freq: str) -> list[YearCompared]:
    """The figures behind the average, so that a reader can add them up."""
    behind = I.behind_average(s, spec, freq)
    if len(behind) < spec.min_years:
        return []
    return [YearCompared(year=y.year, value=y.value, data_class=DataClass.REPORTED if len(y.days) == 1 else DataClass.DERIVED,
                         reports=[LevelOnDate(date=f"{d:%Y-%m-%d}", ref=series_ref(key, d), value=s[d]) for d in y.days]) for y in behind]


def _without_reserve(repo: Repo, product: str, region: str, freq: str, s: pd.Series, spec: Spec) -> WithoutReserve | None:
    """Crude is always compared without the reserve. EIA's total includes it, so the reading says where the rest stands."""
    key, when = f"{freq}.stocks_spr.CRUDE.{region}", s.index[-1]
    reserve = repo.get(key, end=when) if product == "TOTAL" else pd.Series(dtype=float)
    if reserve.empty or reserve.index[-1] != when:
        return None
    rest = snapshot(s - reserve, freq, when, spec)
    return WithoutReserve(value=rest["value"], avg=rest["avg"], deviation_pct=rest["deviation_pct"], reserve=reserve.iloc[-1], reserve_ref=series_ref(key, when))


def _with_reserve(repo: Repo, product: str, region: str, freq: str, at: pd.Timestamp, spec: Spec) -> WithReserve | None:
    """The balance strip counts every barrel of crude, so the reading says where that figure stands and why the two differ."""
    key = f"{freq}.stocks_end.CRUDE.{region}"
    if product != "CRUDE" or not repo.has(f"{freq}.stocks_spr.CRUDE.{region}"):
        return None
    whole = snapshot(repo.get(key), freq, at, spec)
    if not whole or whole["date"] != f"{at:%Y-%m-%d}":
        return None
    return WithReserve(value=whole["value"], avg=whole["avg"], deviation_pct=whole["deviation_pct"], ref=series_ref(key, at))


def _cushing(repo: Repo, freq: str, at: pd.Timestamp, spec: Spec) -> Seasonal | None:
    """Crude at Cushing, Oklahoma, on the date of the reading. None before EIA began to report it in 2004."""
    found = seasonal(repo, _hub_key(freq), at, spec)
    return found if found and found.period == f"{at:%Y-%m-%d}" else None


def _hub_key(freq: str) -> str:
    """Crude at Cushing. There is no reserve there, so the monthly series carries the name of the total."""
    return f"{freq}.{'stocks_commercial' if freq == 'W' else 'stocks_end'}.CRUDE.CUSHING"


def _days_of_supply(repo: Repo, product: str, region: str, freq: str, at: pd.Timestamp, spec: Spec) -> tuple[Seasonal | None, str | None, str]:
    """Days of supply for the week if there is a weekly figure for demand, or for the latest month."""
    if region in SUBPADDS:
        return None, None, "EIA does not publish demand for parts of the East Coast, so there are no days of supply."
    verb = "does not publish"
    for f in ("W", "M") if freq == "W" else ("M",):
        try:
            x = subject(repo, f"{f}.days_supply.{product}.{region}")
        except LookupError:
            continue
        if has_stopped(x.values[x.values.index <= at].dropna(), last_period(repo, f, f"{at:%Y-%m-%d}"), f):
            verb = "no longer publishes" if x.values.first_valid_index() is not None else verb
            continue
        if stats := snapshot(x.values, f, at, spec):
            how = f"{x.formula.replace(' / ', ' divided by ')}." if x.formula else "Stocks divided by the average daily demand of the last four weeks, as EIA publishes it."
            return seasonal_from(stats, x.unit, x.data_class, x.ref(stats["date"]), definition_note(x.behind, stats, x.values, spec)), f, how + (" EIA does not publish weekly demand for this market." if f != freq else "")
    who = "BARREL's small reference set has no" if repo.reference_set else f"EIA {verb}"
    return None, None, f"{who} demand for this product and region, so there are no days of supply."


class ChangeSeason(Model):
    """Builds and draws on the slots of the seasonal chart, so that both can share an axis."""

    year: int
    slots: list[int]
    dates: list[str]
    change: list[Number]
    previous: list[Number]                  # the year before
    normal: list[Number]                    # for the whole year, weeks to come included
    average: list[Number]


class Changes(Model):
    key: str
    freq: str
    unit: str
    dates: list[str]
    change: list[Number]                    # build above zero, draw below
    normal: list[Number]
    average: list[Number]                   # rolling, over ``average_periods``
    average_periods: int
    season: ChangeSeason
    data_class: DataClass = DataClass.DERIVED


@router.get("/changes", response_model=Changes)
def changes(repo: RepoAt, product: ProductId, region: RegionId, freq: Freq = "W", periods: int = Periods, at: str | None = None, years: int = Years,
            exclude_pandemic: bool = False) -> Changes:
    """Builds and draws beside the normal change for the time of year."""
    return _changes(repo, product, region, freq, periods, at, years, exclude_pandemic)


@answer(128)
def _changes(repo: Repo, product: str, region: str, freq: str, periods: int, at: str | None, years: int, exclude: bool) -> Changes:
    key, s = _stocks(repo, product, region, freq, at)
    spec = Spec(years=years, exclude_pandemic=exclude)
    t = I.changes(s, freq, spec, _restated(repo, product, region, freq))
    # The chart is of the year that was asked for, like the seasonal chart above it. That holds when the series stops before
    # that year, and for a year that has no report yet: then only the usual change is known.
    when = pd.Timestamp(at) if at else s.index[-1]
    moves, average = seasonal_chart(t.change, freq, when, spec, lines=0), seasonal_chart(t.average, freq, when, spec, lines=0)
    shown = t.tail(periods)
    return Changes(key=key, freq=freq, unit="MMbbl", dates=[f"{d:%Y-%m-%d}" for d in shown.index], change=shown.change.tolist(), normal=shown.normal.tolist(), average=shown.average.tolist(),
                   average_periods=I.SPANS[freq].smooth, season=ChangeSeason(year=moves["year"], slots=moves["slots"], dates=moves["dates"], change=moves["current"],
                                                                            previous=moves["previous"], normal=moves["avg"], average=average["current"]))


class TimelineRow(Model):
    id: str
    name: str
    key: str
    values: list[Number]
    levels: list[Number]                    # stocks, MMbbl


class Timeline(Model):
    measure: str
    unit: str
    by: str
    freq: str
    dates: list[str]
    rows: list[TimelineRow]
    data_class: DataClass = DataClass.DERIVED
    other_classes: OtherClasses = {"levels": DataClass.REPORTED}


@router.get("/timeline", response_model=Timeline)
def timeline(repo: RepoAt, product: ProductId, region: RegionId, freq: Freq = "W", by: Literal["region", "product"] = "region",
             measure: Literal["deviation_pct", "percentile", "robust_z"] = "deviation_pct", periods: int = Periods,
             at: str | None = None, years: int = Years, exclude_pandemic: bool = False) -> Timeline:
    """How far stocks were from normal, period by period, for every region or every product. For crude, Cushing stands under the Midwest that it is a part of."""
    return _timeline(repo, product, region, freq, by, measure, periods, at, years, exclude_pandemic)


@answer(64)
def _timeline(repo: Repo, product: str, region: str, freq: str, by: str, measure: str, periods: int, at: str | None, years: int, exclude: bool) -> Timeline:
    pairs = [(product, r) for r in STOCK_REGIONS] if by == "region" else [(p, region) for p in PRODUCT_ROWS]
    lines = [(r if by == "region" else p, REGIONS[r].name if by == "region" else PRODUCTS[p].name, B.inventory_key(p, r, freq)) for p, r in pairs]
    if by == "region" and product == "CRUDE":
        lines.insert(1 + STOCK_REGIONS.index("P2"), ("CUSHING", "Cushing", _hub_key(freq)))
    end, spec, rows = last_period(repo, freq, at), Spec(years=years, exclude_pandemic=exclude), []
    dates = pd.date_range(end=end, periods=periods, freq="7D" if freq == "W" else "ME")
    for id_, name, key in lines:
        s = repo.get(key, end=end)
        if s.empty or s.index[-1] < dates[0]:
            continue
        table = seasonal_table(s, freq, spec).reindex(dates)
        rows.append(TimelineRow(id=id_, name=name, key=key, values=table[measure].tolist(), levels=table["value"].tolist()))
    if not rows:
        raise _none_shown(repo, [key for _, _, key in lines], _name(product) if by == "region" else REGIONS[region].name, freq, end)
    return Timeline(measure=measure, unit={"deviation_pct": "%", "percentile": "percentile", "robust_z": "robust z"}[measure], by=by, freq=freq,
                    dates=[f"{d:%Y-%m-%d}" for d in dates], rows=rows)


class SameWeek(Model):
    year: int
    date: str
    ref: str
    level: Number
    deviation_pct: Number
    change: Number
    after_4: Number
    after_8: Number
    left_out: bool                          # in the pandemic, when that is left out


class SameWeekTable(Model):
    """The same week in earlier years. For monthly figures ``after_4`` and ``after_8`` are one and two months."""

    key: str
    freq: str
    unit: str
    rows: list[SameWeek]
    average_after_4: Number                 # earlier years only, without those left out
    average_after_8: Number
    builds_after_4: int                     # how many earlier years saw a build
    draws_after_4: int                      # and how many a draw. In the rest nothing changed.
    years_after_4: int
    data_class: DataClass = DataClass.DERIVED
    other_classes: OtherClasses = {"level": DataClass.REPORTED}


@router.get("/same-week", response_model=SameWeekTable)
def same_week(repo: RepoAt, product: ProductId, region: RegionId, freq: Freq = "W", at: str | None = None, history: int = Query(15, ge=5, le=30),
              years: int = Years, exclude_pandemic: bool = False) -> SameWeekTable:
    """The same week, or month, in earlier years and what followed."""
    return _same_week(repo, product, region, freq, at, history, years, exclude_pandemic)


@answer(128)
def _same_week(repo: Repo, product: str, region: str, freq: str, at: str | None, history: int, years: int, exclude: bool) -> SameWeekTable:
    _stocks(repo, product, region, freq, at)                          # explains why there is nothing to show
    key, s = _stocks(repo, product, region, freq)
    t = I.same_week(s, pd.Timestamp(at) if at else None, history, Spec(years=years, exclude_pandemic=exclude), freq, _restated(repo, product, region, freq))
    earlier = t.iloc[1:]
    earlier = earlier[~earlier.left_out.astype(bool)]
    known = earlier.after_4.dropna()
    return SameWeekTable(key=key, freq=freq, unit="MMbbl", average_after_4=earlier.after_4.mean(), average_after_8=earlier.after_8.mean(), builds_after_4=int((known > 0).sum()),
                         draws_after_4=int((known < 0).sum()), years_after_4=len(known), rows=[SameWeek(**{**r, "date": f"{r['date']:%Y-%m-%d}"}, ref=series_ref(key, r["date"])) for r in t.to_dict("records")])


class RegionOfNormal(Model):
    """One region's stocks as percent above or below its own average."""

    id: str
    name: str
    key: str
    stats: Seasonal
    current: list[Number]
    previous: list[Number]
    min: list[Number]
    max: list[Number]
    data_class: DataClass = DataClass.DERIVED


class RegionLeftOut(Model):
    id: str
    name: str
    why: str


class Comparison(Model):
    product: str
    freq: str
    year: int
    slots: list[int]
    dates: list[str]
    regions: list[RegionOfNormal]
    missing: list[RegionLeftOut]


@router.get("/compare", response_model=Comparison)
def compare(repo: RepoAt, product: ProductId, freq: Freq = "W", at: str | None = None, years: int = Years, exclude_pandemic: bool = False) -> Comparison:
    """Every region on one scale: percent above or below its own seasonal average."""
    return _compare(repo, product, freq, at, years, exclude_pandemic)


@answer(64)
def _compare(repo: Repo, product: str, freq: str, at: str | None, years: int, exclude: bool) -> Comparison:
    spec, when = Spec(years=years, exclude_pandemic=exclude), last_period(repo, freq, at)
    out, missing, frame = [], [], None
    for r in STOCK_REGIONS:
        key = B.inventory_key(product, r, freq)
        s = repo.get(key, end=when)
        why = (_missing(repo, freq, "figures") if not repo.has(key) else f"Figures start {_date(repo.get(key).index[0], freq)}." if s.empty
               else f"Figures stop {_date(s.index[-1], freq)}." if has_stopped(s, when, freq) else NEW if s.index[0] > when - pd.Timedelta(weeks=60) else "")
        c = I.percent_of_normal(s, when, spec, freq) if not why else None
        if c is not None and not any(v is not None for v in c["current"] + c["previous"]):
            why = NO_AVERAGE
        if why:
            missing.append(RegionLeftOut(id=r, name=REGIONS[r].name, why=why))
            continue
        frame = frame or c
        out.append(RegionOfNormal(id=r, name=REGIONS[r].name, key=key, stats=seasonal(repo, key, when, spec), **{k: c[k] for k in ("current", "previous", "min", "max")}))
    if not out:
        raise (LookupError(f"There are too few earlier years of {_name(product)} stocks to compare with.") if {m.why for m in missing} & {NEW, NO_AVERAGE}
               else _none_shown(repo, [B.inventory_key(product, r, freq) for r in STOCK_REGIONS], _name(product), freq, when))
    return Comparison(product=product, freq=freq, year=frame["year"], slots=frame["slots"], dates=frame["dates"], regions=out, missing=missing)
