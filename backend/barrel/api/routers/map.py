"""Figures for the map: tank gauges for one week, history for playback, and what is out of the ordinary."""

from __future__ import annotations

from typing import Literal

import pandas as pd
from fastapi import APIRouter, Query

from ...analytics import events as E
from ...analytics import map_data as M
from ...analytics import map_events as V
from ...analytics.balances import days_meaning, inventory_key
from ...analytics.flow_data import month_of, text_name
from ...analytics.lineage import balance_ref, series_ref
from ...analytics.seasonality import snapshot
from ...connectors.hazards import active_alerts
from ...core.taxonomy import PRODUCTS, REGIONS, STATE_TO_PADD, STATE_TO_SUBPADD, DataClass, region_name
from ...refining import directory as R
from ...store.repo import Repo
from ..deps import ProductId, RepoAt, answer, seasonal, seasonal_from
from ..schemas import Model, Number, OtherClasses, Seasonal
from .refineries import RefineryStatus, present_status

router = APIRouter(prefix="/map", tags=["map"])


class Cover(Model):
    """How long a region's stocks would last at the pace of the latest four weeks."""

    label: str                      # days of cover with all outflow, or days of supply where EIA publishes no more
    region: str                     # P1 for a part of the East Coast
    days: Seasonal                  # its note says in one sentence what counts


class Gauge(Model):
    """One region's or hub's stocks inside its own ten-year range. ``stock`` is null when there is no current figure."""

    id: str
    name: str
    kind: Literal["region", "hub"]
    stock: Seasonal | None
    low: Number
    high: Number
    fill: Number                    # 0 at the ten-year low, 1 at the ten-year high
    average_fill: Number            # the five-year average for this week, on the same scale
    cover: Cover | None             # null for hubs, and where EIA publishes too little
    data_class: DataClass = DataClass.DERIVED  # of the range and the fill


class Gauges(Model):
    product: str
    product_name: str
    period: str
    unit: str
    range_years: int
    total: Gauge | None
    gauges: list[Gauge]
    note: str


class PlaybackStock(Model):
    id: str
    name: str
    kind: Literal["region", "hub"]
    key: str                        # lineage of a week: series:KEY@DATE
    low: Number
    high: Number
    values: list[Number]
    fill: list[Number]
    average_fill: list[Number]
    deviation_pct: list[Number]
    data_class: DataClass = DataClass.DERIVED
    other_classes: OtherClasses = {"values": DataClass.REPORTED}


class PlaybackRun(Model):
    id: str
    name: str
    key: str
    values: list[Number]            # percent of operable capacity
    data_class: DataClass = DataClass.REPORTED


class PlaybackMovement(Model):
    id: str                         # the same id as in /flows/network
    kind: str
    origin: str
    destination: str
    origin_name: str
    destination_name: str
    data_class: DataClass
    peak: float
    values: list[Number]            # one for each entry in ``months``


class Playback(Model):
    product: str
    unit: str
    flow_unit: str
    range_years: int
    dates: list[str]
    stocks: list[PlaybackStock]
    utilization: list[PlaybackRun]
    months: list[str]
    month_of_week: list[int | None]
    movements: list[PlaybackMovement]


class Plant(Model):
    id: str
    name: str
    operator: str
    site: str
    state: str
    region: str
    district: str                   # EIA's refining district. Its crude is in ``Plants.crude``
    lon: float
    lat: float
    capacity_bcd: float             # operable crude distillation, barrels per calendar day
    idle_bcd: float
    eia_class: str                  # EIA's label on ``capacity_date``: operating or idle. It is not a present status
    status: Literal["normal", "partial", "shutdown", "unknown"]     # only from a public report of the last 45 days
    report: RefineryStatus | None   # what the status rests on. Null while no such report names the plant
    closed: str | None              # the month in which it closed after EIA's list, such as "2026-04". It stays when the report grows old
    units_bsd: dict[str, float]     # reported process units, barrels per stream day; a missing name means EIA reports none
    hydrogen_mmcfd: float | None
    sulfur_std: float | None
    capacity_date: str
    released: str


class DistrictCrude(Model):
    """The crude that the refineries of one district ran in a month: an average, weighted by volume. It never describes one refinery."""

    id: str                         # the same as ``Plant.district``
    name: str
    gravity: Seasonal               # degrees API. A higher figure means lighter crude
    sulfur: Seasonal                # percent by weight


class Plants(Model):
    source: str
    note: str | None                # set when a past view shows an edition from after its date
    total_bcd: float
    refineries: list[Plant]
    crude: list[DistrictCrude]
    crude_note: str
    data_class: DataClass = DataClass.REPORTED
    other_classes: OtherClasses = {"total_bcd": DataClass.DERIVED}


class Basin(Model):
    id: str
    name: str
    output: Number
    series: str


class Basins(Model):
    month: str
    released: str
    note: str | None                # set when a past view reads an edition from after its date
    unit: str
    data_class: DataClass
    source: str
    basins: list[Basin]


class NewsFact(Model):
    text: str
    date: str
    source: str
    url: str


class MapEvent(Model):
    """A documented event of the period on screen. ``lon`` and ``lat`` are null when no source gives it a place."""

    id: str
    title: str
    kind: Literal["market", "refinery"]
    category: str
    category_name: str
    start: str
    end: str | None
    state: Literal["ahead", "on", "over"]   # on the last day of the period
    when: str                       # the dates in words
    region: str | None              # where it happened. US for a national event
    regions: list[str]              # also the regions that felt it. A past view gives only the first
    products: list[str]
    product_names: list[str]
    place: str | None
    lon: Number
    lat: Number
    basis: Literal["plant", "storm", "town", "state", "region"]
    place_note: str | None          # what the position stands for, when it is not the exact site
    refinery_id: str | None
    fact: NewsFact | None           # the newest dated fact up to the last day on screen
    note: str | None


class MapEvents(Model):
    start: str                      # first and last day of the period
    end: str
    events: list[MapEvent]
    note: str


class HazardCount(Model):
    name: str
    count: int


class WeatherMark(Model):
    """All alerts of one kind of hazard in one state. The name, level and link are those of the most serious one."""

    id: str
    state: str
    state_name: str
    region: str | None
    hazard: str                     # tropical, winter, cold, heat, flood or wind
    level: str                      # warning, watch or advisory
    severity: str
    name: str
    count: int
    kinds: list[HazardCount]
    area: str
    starts_at: str | None
    ends_at: str | None
    issued_at: str | None
    office: str
    url: str
    lon: float
    lat: float
    is_outlined: bool               # False: the mark stands in the middle of the state, because the alert names only zones


class SeaAlert(Model):
    waters: str
    name: str
    count: int


class MapWeather(Model):
    """``available`` false means that we do not know, not that there are no alerts."""

    source: str
    source_url: str
    available: bool
    stale: bool
    retrieved_at: str | None
    reason: str | None
    note: str
    total: int
    marks: list[WeatherMark]
    at_sea: list[SeaAlert]


NOTE = ("Each tank shows a whole region's stocks between that region's lowest and highest week of the last ten years. "
        "The mark is the five-year average for the same week. The place of the tank on the map is illustrative.")


def _gauge(repo: Repo, product: str, kind: str, id: str, name: str, key: str, week: pd.Timestamp) -> Gauge:
    s = repo.get(key, end=week)
    if s.empty or week - s.index[-1] > M.MISSING_AFTER:
        return Gauge(id=id, name=name, kind=kind, stock=None, low=None, high=None, fill=None, average_fill=None, cover=None)
    low, high = M.ten_year_range(s, week)
    stock = seasonal(repo, key, week)
    return Gauge(id=id, name=name, kind=kind, stock=stock, low=low, high=high, fill=M.place_in(stock.value, low, high), average_fill=M.place_in(stock.avg, low, high),
                 cover=_cover(repo, product, id, week) if kind == "region" else None)


def _cover(repo: Repo, product: str, region: str, week: pd.Timestamp) -> Cover | None:
    """The line of the weekly balance, so the map and the workbook show one figure."""
    if (line := M.days_line(repo, product, region)) is None:
        return None
    b, row = line
    stats = snapshot(b.values[row], "W", week)
    if not stats or week - pd.Timestamp(stats["date"]) > M.MISSING_AFTER:
        return None
    return Cover(label=b.row(row).label, region=b.region, days=seasonal_from(stats, b.unit(row), b.row(row).data_class, balance_ref(b, row, stats["date"]), days_meaning(row, b.region)))


@router.get("/gauges", response_model=Gauges)
def gauges(repo: RepoAt, product: ProductId, at: str | None = Query(None, description="Week to show. Leave out for the latest")) -> Gauges:
    """Stock levels for the tank gauges."""
    return _gauges(repo, product, at)


@answer(64)
def _gauges(repo: Repo, product: str, at: str | None) -> Gauges:
    week, rows = M.week_of(repo, at), M.gauge_keys(repo, product)
    if not rows:
        raise LookupError(f"EIA does not publish weekly regional stocks of {PRODUCTS[product].name.lower()}.")
    total = _gauge(repo, product, "region", "US", REGIONS["US"].name, inventory_key(product, "US"), week)
    return Gauges(product=product, product_name=PRODUCTS[product].name, period=f"{week:%Y-%m-%d}", unit="MMbbl", range_years=M.RANGE_YEARS,
                  total=total if total.stock else None, gauges=[_gauge(repo, product, *row, week) for row in rows], note=NOTE)


@router.get("/playback", response_model=Playback)
def playback(repo: RepoAt, product: ProductId, start: str = Query("2016-01-01", description="First week"),
             end: str | None = Query(None, description="Last week. Leave out for the latest")) -> Playback:
    """Weekly stocks and monthly movements on fixed scales, for playback. These are today's revised figures."""
    return _playback(repo, product, start, end)


@answer(24)
def _playback(repo: Repo, product: str, start: str, end: str | None) -> Playback:
    return Playback(**M.playback(repo, product, start, end))


@router.get("/refineries", response_model=Plants)
def plants(repo: RepoAt) -> Plants:
    """Every refinery with its place, crude capacity and process units."""
    return _plants(repo, R.today(repo), E.stamp())


@answer(4)
def _plants(repo: Repo, today: str, changed: tuple) -> Plants:
    """``today`` and ``changed`` renew the list when a report expires or the event file changes."""
    rows, sites = M.refineries(repo), R.sites(repo)
    for r in rows:
        found = present_status(R.status(repo, sites[r["id"]]))
        r |= {"status": found.code, "report": found if found.source else None, "closed": sites[r["id"]].closed}
    return Plants(source="EIA Refinery Capacity Report", note=M.refineries_note(repo), total_bcd=sum(r["capacity_bcd"] for r in rows), refineries=rows,
                  crude=[x for d in sorted({r["district"] for r in rows}) if (x := _crude(repo, d))], crude_note=CRUDE_NOTE)


CRUDE_NOTE = "EIA publishes the gravity and sulfur of crude by refining district, not by refinery. This is the average of all crude that the district ran in the month."


def _crude(repo: Repo, district: str) -> DistrictCrude | None:
    gravity, sulfur = (seasonal(repo, f"M.{c}.CRUDE.{district}") for c in ("crude_gravity", "crude_sulfur"))
    return DistrictCrude(id=district, name=region_name(district), gravity=gravity, sulfur=sulfur) if gravity and sulfur else None


class StateStock(Model):
    id: str                         # postal code
    name: str
    region: str                     # its PADD, or its part of the East Coast
    stock: Seasonal                 # against the same month of the five years before


class StateStocks(Model):
    product: str
    product_name: str
    period: str
    unit: str
    total: Seasonal                 # EIA's national figure of the same kind
    states: list[StateStock]        # largest first. A state without a figure had nothing to report, so it is left out
    note: str


@router.get("/states", response_model=StateStocks)
def states(repo: RepoAt, product: ProductId, at: str | None = Query(None, description="Month to show. Leave out for the latest")) -> StateStocks:
    """Month-end stocks in each state, with Alaska and Hawaii. EIA publishes nothing finer than a region by week."""
    return _states(repo, product, at)


@answer(64)
def _states(repo: Repo, product: str, at: str | None) -> StateStocks:
    lines, month = M.state_stocks(repo, product), month_of(repo, at)
    shown = {place: x for place, (s, keys) in lines.items() if (x := _month_end(s, keys, product, month))}
    total = shown.pop("US", None)
    if not total or not shown:
        raise LookupError(f"EIA has no stocks of {text_name(product)} by state for {month:%B %Y}." + (" It lists one part of them, blending components, only since January 2005." if product == "GASOLINE" else ""))
    rows = [StateStock(id=code, name=M.STATE_NAMES[code], region=STATE_TO_SUBPADD.get(code) or STATE_TO_PADD[code], stock=x) for code, x in shown.items()]
    note = M.STATE_NOTE + (" Gasoline is finished gasoline plus blending components." if product == "GASOLINE" else "")
    return StateStocks(product=product, product_name=PRODUCTS[product].name, period=f"{month:%Y-%m-%d}", unit="MMbbl", total=total, states=sorted(rows, key=lambda r: -r.stock.value), note=note)


def _month_end(s: pd.Series, keys: tuple[str, ...], product: str, month: pd.Timestamp) -> Seasonal | None:
    stats = snapshot(s, "M", month)
    if not stats or stats["date"] != f"{month:%Y-%m-%d}":
        return None
    added = product == "GASOLINE"
    return seasonal_from(stats, "MMbbl", DataClass.DERIVED if added else DataClass.REPORTED, None if added else series_ref(keys[0], month))


class StateUse(Model):
    id: str                         # postal code
    name: str
    region: str                     # its PADD, or its part of the East Coast
    lon: float                      # the middle of the state
    lat: float
    kbd: float                      # the average day of the year
    share_pct: float                # of the whole country
    series: str                     # EIA's name for the figure


class StateDemand(Model):
    product: str
    product_name: str
    year: int
    unit: str
    total: float                    # all states together
    states: list[StateUse]          # largest first
    data_class: DataClass = DataClass.ESTIMATED
    source: str
    note: str


@router.get("/demand", response_model=StateDemand)
def demand(repo: RepoAt, product: ProductId, at: str | None = Query(None, description="Any day of the year to show. Leave out for the latest year")) -> StateDemand:
    """Demand by state, as EIA estimates it once a year."""
    return _demand(repo, product, at)


@answer(32)
def _demand(repo: Repo, product: str, at: str | None) -> StateDemand:
    year, rows = M.state_demand(repo, product, at)
    middles = V.state_middles()
    states = [StateUse(**r, name=M.STATE_NAMES.get(r["id"], r["id"]), region=STATE_TO_SUBPADD.get(r["id"]) or STATE_TO_PADD[r["id"]], lon=middles[r["id"]][0], lat=middles[r["id"]][1])
              for r in rows if r["id"] in middles]
    return StateDemand(product=product, product_name=PRODUCTS[product].name, year=year, unit="kb/d", total=sum(r["kbd"] for r in rows), states=states, source="EIA State Energy Data System", note=M.DEMAND_NOTE)


@router.get("/basins", response_model=Basins)
def basins(repo: RepoAt, at: str | None = Query(None, description="Month to show. Leave out for the latest")) -> Basins:
    """Crude output by producing area, as EIA estimates it."""
    return _basins(repo, at)


@answer(32)
def _basins(repo: Repo, at: str | None) -> Basins:
    return Basins(**M.basins(repo, at), data_class=DataClass.ESTIMATED, source="EIA Short-Term Energy Outlook")


@router.get("/events", response_model=MapEvents)
def map_events(repo: RepoAt, at: str | None = Query(None, description="Any day of the week or month to show. Leave out for today"),
               freq: Literal["W", "M"] = Query("W", description="W for the week, M for the whole month")) -> MapEvents:
    """Documented events that were going on in the period: storms, outages, closures, policy and war."""
    return _map_events(repo, at, freq, V.shown_days(repo), E.stamp())


@answer(64)
def _map_events(repo: Repo, at: str | None, freq: str, today: tuple, changed: tuple) -> MapEvents:
    return MapEvents(**V.events(repo, at, freq))


# A plain function, so FastAPI runs it in a worker thread: it may wait for a download.
@router.get("/weather", response_model=MapWeather)
def map_weather(repo: RepoAt) -> MapWeather:
    """Weather alerts in effect now, by state and kind of hazard. They say nothing about any plant."""
    past = repo.as_of is not None
    return MapWeather(**V.weather(None if past else active_alerts(), past))
