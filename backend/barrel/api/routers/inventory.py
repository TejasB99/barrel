"""Inventories, seasonal comparison and the regional summary behind the map."""

from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
from typing import Callable, Literal

import pandas as pd
from fastapi import APIRouter, Query

from ...analytics import balances as B
from ...analytics import flow_data as F
from ...analytics import outlook_prices as O
from ...analytics.inventory import SPANS, shift
from ...analytics.lineage import balance_ref, series_ref
from ...analytics.seasonality import Spec, seasonal_chart, seasonal_table, slot_dates, snapshot, usual_before
from ...core.taxonomy import PRODUCTS, REGIONS, SUBPADDS, DataClass
from ...store.edition import LeftOut, no_series
from ...store.repo import Repo
from ..deps import ProductId, RegionId, RepoAt, answer, definition_note, seasonal, seasonal_from
from ..schemas import Model, Number, OtherClasses, Seasonal

router = APIRouter(tags=["inventories"])
PADDS = ("P1", "P2", "P3", "P4", "P5")
STOCK_REGIONS = ("US", "P1", "P1A", "P1B", "P1C", "P2", "P3", "P4", "P5")
#: Products side by side. The last two have monthly stocks only.
PRODUCT_ROWS = ("GASOLINE", "DISTILLATE", "ULSD", "JET", "RESID", "CRUDE", "ETHANOL", "RENEWABLE_DIESEL", "BIODIESEL")
Freq = Literal["M", "W"]


def last_period(repo: Repo, freq: str, at: str | None) -> pd.Timestamp:
    """The latest week or month on or before a date. A month end leads to the Friday before it."""
    latest = repo.latest_period(freq)
    if not at:
        return latest
    offset = pd.offsets.Week(weekday=4) if freq == "W" else pd.offsets.MonthEnd()
    return min(offset.rollback(pd.Timestamp(at)), latest)


def has_stopped(s: pd.Series, when: pd.Timestamp, freq: str) -> bool:
    """True if nothing was reported for a quarter before ``when``. An old figure must not stand for the present."""
    return s.empty or s.index[-1] < shift(when, -SPANS[freq].quarter, freq)


@dataclass(frozen=True)
class Subject:
    """Anything with a history that can be compared with earlier years."""

    values: pd.Series
    name: str
    unit: str
    freq: str
    data_class: DataClass
    formula: str                            # empty for a published series
    ref: Callable[[str], str]
    behind: list[str]                       # the published series whose definition decides what the figures mean
    earlier: DataClass | None = None        # of the years before, if they rest on something else than the newest figure


def subject(repo: Repo, key: str, at: str | None = None) -> Subject:
    """A published series, a line of a balance that BARREL works out, such as ``M.days_supply.DISTILLATE.P1``, or a US average from EIA's outlook.

    Only an average from the outlook needs ``at``: its last months are EIA's forecast, and they belong to the answer only if the reader asks for one."""
    info = repo.info(key)
    if info is not None:
        return Subject(repo.get(key), info.source_name, info.unit, info.freq, DataClass.REPORTED, "", lambda date: series_ref(key, date), [key])
    freq, row, product, region = (key.split(".") + [""] * 4)[:4]
    if freq in ("M", "W") and product in PRODUCTS and region in REGIONS and B.supported(product, region, freq):
        b = B.get_balance(repo, product, region, freq)
        if row in b.values:
            line = b.row(row)
            return Subject(b.values[row].dropna(), f"{line.label}, {PRODUCTS[product].name}, {REGIONS[region].name}", b.unit(row), freq, line.data_class, line.formula, lambda date: balance_ref(b, row, date), B.series_behind(b, line))
    average = next((a for a in O.AVERAGES.values() if a.key == key), None)
    if average and (issued := O.issued(repo)) is not None:
        s = O.series(repo, average.id)
        s = s[s.index <= pd.Timestamp(at)] if at else s[s.index < issued.to_period("M").start_time]
        if not s.empty:
            now, before = (O.class_of(repo, average.id, month) for month in (s.index[-1], s.index[-1] - pd.offsets.YearEnd()))
            return Subject(s, average.name, average.unit, "M", now, "", lambda date: series_ref(key, date), [], before)
    if any(a.key == key for a in O.FORECAST_ONLY.values()):
        raise LeftOut(O.ONLY_FORECAST, O.PAGE)              # without past years there is nothing to compare
    raise no_series(repo, key, "No data for {}.")


class SeasonalChart(Model):
    key: str
    name: str
    unit: str
    freq: str
    start: str                              # the first period with a figure
    at: str                                 # the last period with a figure, on or before the date asked for
    stats: Seasonal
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
    p10: list[Number]                       # percentiles of the earlier years, with the weeks on either side
    p25: list[Number]
    p50: list[Number]
    p75: list[Number]
    p90: list[Number]
    history_years: list[int]
    years: dict[str, list[Number]]          # one line for each of the last 20 years
    data_class: DataClass = DataClass.DERIVED  # of the averages and ranges
    other_classes: OtherClasses             # the lines of single years have the class of the series


@router.get("/seasonal", response_model=SeasonalChart)
def seasonal_view(repo: RepoAt, key: str, at: str | None = None, years: int = Query(5, ge=3, le=15), exclude_pandemic: bool = False) -> SeasonalChart:
    """One series against its seasonal history. ``key`` may also name a line of a balance, such as M.days_supply.DISTILLATE.P1."""
    x = subject(repo, key, at)
    if x.values.empty:
        raise LookupError(f"No data for {key}.")
    spec, when = Spec(years=years, exclude_pandemic=exclude_pandemic), pd.Timestamp(at) if at else x.values.index[-1]
    stats = snapshot(x.values, x.freq, when, spec)
    if not stats:
        raise LookupError(f"No data on or before {at}.")
    chart = seasonal_chart(x.values, x.freq, when, spec, lines=20)
    spread = usual_before(x.values[x.values.index <= when], slot_dates(chart["year"], x.freq), x.freq, spec)
    return SeasonalChart(key=key, name=x.name, unit=x.unit, freq=x.freq, start=f"{x.values.index[0]:%Y-%m-%d}", at=stats["date"],
                         stats=seasonal_from(stats, x.unit, x.data_class, x.ref(stats["date"]), definition_note(x.behind, stats, x.values, spec)), **chart, **{p: spread[p].tolist() for p in ("p10", "p25", "p50", "p75", "p90")},
                         other_classes={"current": x.data_class, "previous": x.earlier or x.data_class, "years": x.earlier or x.data_class})


class StatHistory(Model):
    key: str
    unit: str
    dates: list[str]
    value: list[Number]
    avg: list[Number]
    min: list[Number]
    max: list[Number]
    deviation_pct: list[Number]
    percentile: list[Number]
    robust_z: list[Number]
    data_class: DataClass = DataClass.DERIVED
    other_classes: OtherClasses


@router.get("/seasonal/history", response_model=StatHistory)
def seasonal_history(repo: RepoAt, key: str, years: int = Query(5, ge=3, le=15), start: str = "2010-01-01", exclude_pandemic: bool = False) -> StatHistory:
    """How far the series was from normal at every past date, using only earlier years."""
    x = subject(repo, key)
    t = seasonal_table(x.values, x.freq, Spec(years=years, exclude_pandemic=exclude_pandemic)).loc[start:]
    return StatHistory(key=key, unit=x.unit, dates=[f"{d:%Y-%m-%d}" for d in t.index], **{c: t[c].tolist() for c in ("value", "avg", "min", "max", "deviation_pct", "percentile", "robust_z")},
                       other_classes={"value": x.data_class})


class HeatCell(Model):
    product: str
    region: str
    key: str
    stats: Seasonal | None


class Heatmap(Model):
    freq: str
    component: str
    at: str
    products: list[str]
    regions: list[str]
    cells: list[HeatCell]


@router.get("/inventory/heatmap", response_model=Heatmap)
def heatmap(repo: RepoAt, component: Literal["stocks_end", "refinery_production", "imports"] = "stocks_end", freq: Freq = "W", at: str | None = None,
            years: int = Query(5, ge=3, le=15), exclude_pandemic: bool = False) -> Heatmap:
    """Every product and region against its own seasonal history."""
    return _heatmap(repo, component, freq, at, years, exclude_pandemic)


@answer(64)
def _heatmap(repo: Repo, component: str, freq: str, at: str | None, years: int, exclude_pandemic: bool) -> Heatmap:
    when = last_period(repo, freq, at)
    spec, cells = Spec(years=years, exclude_pandemic=exclude_pandemic), []
    for p in PRODUCT_ROWS:
        for r in STOCK_REGIONS:
            key = B.inventory_key(p, r, freq) if component == "stocks_end" else f"{freq}.{component}.{p}.{r}"
            if repo.has(key):
                stopped = has_stopped(repo.get(key, end=when), when, freq)
                cells.append(HeatCell(product=p, region=r, key=key, stats=None if stopped else seasonal(repo, key, when, spec)))
    regions = [r for r in STOCK_REGIONS if any(c.region == r for c in cells)]
    return Heatmap(freq=freq, component=component, at=f"{when:%Y-%m-%d}", products=[p for p in PRODUCT_ROWS if any(c.product == p for c in cells)], regions=regions, cells=cells)


class RegionSummary(Model):
    id: str
    name: str
    short: str
    centroid: tuple[float, float]
    stocks: Seasonal | None                 # weekly
    production: Seasonal | None             # weekly
    imports: Seasonal | None                # weekly
    utilization: Seasonal | None            # weekly, all refineries in the region
    product_supplied: Seasonal | None       # monthly, implied demand
    net_receipts: Seasonal | None           # monthly
    exports: Seasonal | None                # monthly
    gulf_receipts: Seasonal | None          # monthly, by tanker and barge from the Gulf Coast. Only for a part of the East Coast, and never its whole supply
    days_supply: Seasonal | None            # monthly, at use in the region alone
    days_cover: Seasonal | None             # monthly, with exports and shipments to other regions
    receipts_share: Number                  # percent of monthly supply that arrives from other PADDs (gross)
    shipments_share: Number                 # shipments to other PADDs, as a percent of the same supply
    import_share: Number                    # percent of monthly supply that is imported
    production_cover: Number                # percent of monthly implied demand covered by production in the region
    data_class: DataClass = DataClass.DERIVED  # of the shares


class RegionsResponse(Model):
    product: str
    weekly_period: str
    monthly_period: str
    regions: list[RegionSummary]


@router.get("/regions", response_model=RegionsResponse)
def regions(repo: RepoAt, product: ProductId, at: str | None = None) -> RegionsResponse:
    """Weekly and monthly position of each region for one product. This feeds the map."""
    return _regions(repo, product, at)


@answer(128)
def _regions(repo: Repo, product: str, at: str | None) -> RegionsResponse:
    week, month = last_period(repo, "W", at), last_period(repo, "M", at)
    out = []
    for r in STOCK_REGIONS:
        region = REGIONS[r]
        monthly = {}
        if B.supported(product, r, "M"):
            with suppress(LookupError):                 # the small reference set covers only some regions
                b = B.get_balance(repo, product, r, "M")
                for row in ("product_supplied", "net_receipts", "exports", "days_supply", "days_cover"):
                    monthly[row] = _monthly(b, row, month)
        crude = product == "CRUDE"
        out.append(RegionSummary(
            id=r, name=region.name, short=region.short, centroid=region.centroid, stocks=seasonal(repo, B.inventory_key(product, r, "W"), week),
            production=seasonal(repo, f"W.{'refinery_inputs' if crude else 'refinery_production'}.{product}.{r}", week),
            imports=seasonal(repo, f"W.{'commercial_imports' if crude and r != 'US' else 'imports'}.{product}.{r}", week),
            utilization=seasonal(repo, f"W.utilization.CRUDE.{r}", week), product_supplied=monthly.get("product_supplied"), net_receipts=monthly.get("net_receipts"),
            exports=monthly.get("exports"), gulf_receipts=_gulf_receipts(repo, product, r, month) if r in SUBPADDS else None,
            days_supply=monthly.get("days_supply"), days_cover=monthly.get("days_cover"),
            **_shares(repo, product, r, month)))
    return RegionsResponse(product=product, weekly_period=f"{week:%Y-%m-%d}", monthly_period=f"{month:%Y-%m-%d}", regions=out)


def _monthly(b: B.Balance, row: str, at: pd.Timestamp) -> Seasonal | None:
    if row not in b.values:
        return None
    stats = snapshot(b.values[row], "M", at)
    if not stats:
        return None
    notes = (B.days_meaning(row, b.region) if row.startswith("days_") else None, definition_note(B.series_behind(b, b.row(row)), stats, b.values[row]))
    return seasonal_from(stats, b.unit(row), b.row(row).data_class, balance_ref(b, row, stats["date"]), " ".join(filter(None, notes)) or None)


GULF_NOTE = "By tanker and barge. EIA publishes no other movement for this part of the East Coast, so this is not its whole supply."


def _gulf_receipts(repo: Repo, product: str, region: str, at: pd.Timestamp) -> Seasonal | None:
    """The one line of supply that EIA publishes for a part of the East Coast. It shows the same figure as the corridor on the flows screen."""
    try:
        g = F.grid(repo, product)
        month = F.month_of(repo, at, g)
        pos, j = g.row(month), g.column.get(f"P3>{region}:marine")
    except LookupError:
        return None
    if j is None:
        return None
    cls, ref = F.published(g.edges[j].keys, month)
    counted = pd.Series(g.table(12)[:, j], index=g.index)           # a blank month counts as nothing moved in the average
    found = F.seasonal_of(g.series(g.edges[j].id), month, F.UNIT, cls, ref, GULF_NOTE, counted)
    return Seasonal(**found) if found else Seasonal(value=None, unit=F.UNIT, data_class=DataClass.UNAVAILABLE, period=F.iso(g.index[pos]), note=f"EIA lists nothing that came by tanker and barge from the Gulf Coast in {month:%B %Y}. It publishes no other movement for this part of the East Coast.")


def _shares(repo: Repo, product: str, region: str, at: pd.Timestamp) -> dict[str, float | None]:
    """Where a region's supply comes from. Supply counts gross receipts, as on the flows screen, so both screens agree.

    Net receipts would hide the barrels that enter a region which ships even more of them out.
    """
    none = dict.fromkeys(("receipts_share", "shipments_share", "import_share", "production_cover"))
    frame = F.supply_frame(repo, product, region)
    frame = frame.loc[:at] if frame is not None else None
    if frame is None or frame.empty:
        return none
    last = frame.iloc[-1]
    shipped = F.published_total(repo, product, region, "shipments")[1] if region != "US" else None

    def pct(top: float | None, bottom: float | None) -> float | None:
        return None if top is None or bottom is None or pd.isna(top) or pd.isna(bottom) or bottom <= 0 else 100 * float(top) / float(bottom)

    return {"receipts_share": pct(last.get("receipts"), last["supply"]), "import_share": pct(last["imports"], last["supply"]),
            "shipments_share": pct(None if shipped is None else shipped.get(frame.index[-1]), last["supply"]), "production_cover": pct(last["production"], last["demand"])}
