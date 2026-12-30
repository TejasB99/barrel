"""The supply and demand workbook."""

from __future__ import annotations

import csv
import io
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Query, Response

from ...analytics import balances as B
from ...analytics.definitions import changes, wrong_weeks
from ...analytics.lineage import balance_ref
from ...core.taxonomy import PRODUCTS, REGIONS, DataClass
from ..deps import ProductId, RegionId, RepoAt
from ..schemas import Model, Number

router = APIRouter(prefix="/balance", tags=["supply and demand"])
Freq = Literal["M", "W"]


class Summary(Model):
    current: Number
    previous: Number
    change: Number
    year_ago: Number
    yoy: Number
    avg: Number
    vs_avg: Number
    min: Number
    max: Number
    history_years: int
    avg_note: str | None = None     # EIA redefined the line within the five years or calls some of its weeks wrong, so the average mixes figures that do not compare


class DefinitionChange(Model):
    """A date on which EIA changed what a series holds, or the first of some weeks that it calls wrong."""

    date: str                       # the first period that ends on or after this day follows the new definition, or is wrong
    label: str                      # a few words, for a chart
    what: str
    source: str
    url: str


class BalanceRow(Model):
    id: str
    label: str
    side: str
    kind: str
    sign: int
    unit: str
    data_class: DataClass
    formula: str
    note: str
    expandable: bool
    ref: str                        # add @period, and ~column for a comparison, to explain a cell
    values: list[Number]
    status: list[str]
    summary: Summary
    definition_changes: list[DefinitionChange] = []         # within the periods of this answer


class BalanceResponse(Model):
    product: str
    region: str
    freq: str
    at: str
    title: str
    closing: str                    # residual, implied_outflow or implied_adjustment
    periods: list[str]
    rows: list[BalanceRow]
    notes: list[str]


def _period(b: B.Balance, at: str | None) -> pd.Timestamp:
    """The latest period on or before ``at``."""
    index = b.values.index
    if at:
        index = index[index <= pd.Timestamp(at)]
        if not len(index):
            raise LookupError(f"No data on or before {at}.")
    return index[-1]


_EXPANDABLE = {"M": {"stocks_end", "stocks_begin", "receipts", "shipments", "net_receipts", "imports", "exports"}, "W": {"stocks_end", "stocks_begin"}}


@router.get("", response_model=BalanceResponse)
def balance(repo: RepoAt, product: ProductId, region: RegionId, freq: Freq = "M", at: str | None = None, periods: int = Query(13, ge=1, le=520)) -> BalanceResponse:
    """The balance for one product and region: history, comparisons and notes."""
    b = B.get_balance(repo, product, region, freq)
    end = _period(b, at)
    window, known = b.values.loc[:end].tail(periods), b.status.loc[:end].tail(periods)
    stats = B.summarise(b, end)
    rows = []
    for r in b.rows:
        inside = r.id in _EXPANDABLE[freq] and (region in {"US", "P1"} or r.id not in {"stocks_end", "stocks_begin"})
        rows.append(BalanceRow(
            id=r.id, label=r.label, side=r.side, kind=r.kind.value, sign=r.sign, unit=b.unit(r.id), data_class=r.data_class, formula=r.formula, note=r.note,
            expandable=inside or len(r.terms) > 1 or any(B.is_split(repo, t, region, freq) for t in r.terms), ref=f"balance:{freq}.{product}.{region}.{r.id}", values=window[r.id].tolist(),
            status=known[r.id].tolist(), summary=Summary(**stats[r.id]),
            definition_changes=[DefinitionChange(date=f"{c.date:%Y-%m-%d}", label=c.label, what=c.what, source=c.title, url=c.url)
                                for c in sorted([*changes(B.series_behind(b, r)), *wrong_weeks(B.series_behind(b, r))], key=lambda c: c.date) if window.index[0] < c.date <= end]))
    return BalanceResponse(product=product, region=region, freq=freq, at=f"{end:%Y-%m-%d}", title=f"{PRODUCTS[product].name}, {REGIONS[region].name}",
                           closing=B.closing_line(product, region, freq), periods=[f"{d:%Y-%m-%d}" for d in window.index], rows=rows, notes=b.notes)


class DetailRow(Model):
    id: str
    label: str
    unit: str
    data_class: DataClass
    ref: str | None                 # add @period to explain a cell
    note: str
    values: list[Number]


class DetailResponse(Model):
    row: str
    periods: list[str]
    parts: list[DetailRow]


@router.get("/detail", response_model=DetailResponse)
def detail(repo: RepoAt, product: ProductId, region: RegionId, row: str, freq: Freq = "M", at: str | None = None, periods: int = Query(13, ge=1, le=520)) -> DetailResponse:
    """The parts that add up to one row, such as net receipts by origin and destination."""
    b = B.get_balance(repo, product, region, freq)
    if row not in b.values:
        raise LookupError(f"There is no row called {row} in this balance.")
    end = _period(b, at)
    window = b.values.loc[:end].tail(periods).index
    parts = [DetailRow(id=d.id, label=d.label, unit=b.unit(row), data_class=d.data_class, ref=f"series:{d.key}" if d.key else None, note=d.note, values=d.values.reindex(window).tolist())
             for d in B.detail(repo, b, row, end) if d.id != "rest" or d.values.reindex(window).fillna(0.0).any()]     # nothing left over in these periods, so no line for it
    return DetailResponse(row=row, periods=[f"{d:%Y-%m-%d}" for d in window], parts=parts)


class Step(Model):
    id: str
    label: str
    value: Number                   # MMbbl over the period
    rate_kbd: Number = None
    type: Literal["total", "step", "residual"]


class WaterfallResponse(Model):
    at: str
    steps: list[Step]
    ref: str
    data_class: DataClass = DataClass.DERIVED


@router.get("/waterfall", response_model=WaterfallResponse)
def waterfall(repo: RepoAt, product: ProductId, region: RegionId, freq: Freq = "M", at: str | None = None) -> WaterfallResponse:
    """How each flow moved opening stocks to closing stocks."""
    b = B.get_balance(repo, product, region, freq)
    end = _period(b, at)
    return WaterfallResponse(at=f"{end:%Y-%m-%d}", steps=[Step(**s) for s in B.waterfall(b, end)], ref=balance_ref(b, "stocks_end", end))


class Contribution(Model):
    id: str
    label: str
    now: Number
    reference: Number
    contribution_kbd: Number
    incomplete: bool


class AttributionResponse(Model):
    at: str
    reference: str
    stock_change_now: Number
    stock_change_reference: Number
    difference_kbd: Number
    unexplained_kbd: Number
    contributions: list[Contribution]
    caution: str = "This is arithmetic. It shows which lines moved, not why they moved."
    data_class: DataClass = DataClass.DERIVED


@router.get("/attribution", response_model=AttributionResponse)
def attribution(repo: RepoAt, product: ProductId, region: RegionId, freq: Freq = "M", at: str | None = None,
                versus: Literal["previous", "year_ago", "average"] = "previous") -> AttributionResponse:
    """Why the stock change differs from the previous period, a year ago or the five-year average."""
    b = B.get_balance(repo, product, region, freq)
    return AttributionResponse(**B.attribution(b, _period(b, at), versus))


@router.get("/export.csv", response_class=Response)
def export(repo: RepoAt, product: ProductId, region: RegionId, freq: Freq = "M", at: str | None = None, periods: int = Query(60, ge=1, le=600)) -> Response:
    """The balance as a CSV file, with units, classification and source series."""
    b = B.get_balance(repo, product, region, freq)
    window = b.values.loc[:_period(b, at)].tail(periods)
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow([f"BARREL balance: {PRODUCTS[product].name}, {REGIONS[region].name}, {'monthly' if freq == 'M' else 'weekly'}"])
    w.writerow(["Source: U.S. Energy Information Administration (public domain). Blank cells were not reported. Product supplied is implied demand."])
    w.writerow([f"Dataset {repo.version}" + (f", as published by {repo.as_of:%Y-%m-%d}" if repo.as_of else "")])
    w.writerow([])
    w.writerow(["Line", "Unit", "Classification", "Formula or source series", *[f"{d:%Y-%m-%d}" for d in window.index]])
    for r in b.rows:
        keys = [repo.info(f"{freq}.{t.component}.{t.product}.{region}") for t in r.terms]
        origin = r.formula or " ".join(f"{'+' if t.sign > 0 else '-'}{i.source_series_id}" for t, i in zip(r.terms, keys) if i).lstrip("+")
        w.writerow([r.label, b.unit(r.id), r.data_class.value, origin, *["" if pd.isna(x) else round(float(x), 3) + 0.0 for x in window[r.id]]])             # "+ 0.0" turns minus zero into zero
    name = f"barrel_{product}_{region}_{freq}_{window.index[-1]:%Y%m%d}.csv".lower()
    return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})
