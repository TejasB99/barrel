"""Vocabulary, freshness, single series and lineage."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Query, Request
from pydantic import Field

from ... import config
from ...analytics import balances as B
from ...analytics import lineage
from ...analytics import sources as register
from ...analytics.flow_data import NO_SPLIT
from ...analytics.map_data import has_states
from ...core.calendar import BASIS, release_for
from ...core.taxonomy import CLASS_DESCRIPTIONS, COMPONENTS, CORE_PRODUCTS, PRODUCTS, REGIONS, DataClass
from ...store.edition import no_series
from ...store.repo import Repo, get_repo
from ...training import unfinished
from ..deps import RepoAt, memo
from ..schemas import Line, Model, Number, line_from

router = APIRouter(tags=["core"])


class ProductMeta(Model):
    id: str
    name: str
    short: str
    tier: str
    parent: str | None
    note: str
    core: bool
    monthly_regions: list[str]      # regions with a full monthly balance
    weekly_regions: list[str]
    stock_regions: list[str]        # regions with weekly inventories
    state_stocks: bool              # EIA also publishes month-end stocks by state: see /api/map/states
    no_split: str | None            # why supply cannot be split into shares, for products where a barrel would count twice


class RegionMeta(Model):
    id: str
    name: str
    short: str
    level: str
    parent: str | None
    states: list[str]
    centroid: tuple[float, float]


class ReleaseMeta(Model):
    freq: str
    name: str
    period: str                     # latest period in the dataset
    released_at: str
    basis: str                      # how the time is known: a key of ``release_bases``
    next_period: str
    next_release_at: str
    next_basis: str
    overdue: bool                   # the next release time has passed, so a refresh should find it


class DataProblem(Model):
    """Something that the last refresh could not bring up to date."""

    name: str | None                # the source or the group of sources. None for a step that follows the data, such as a model
    source: str | None              # its id in /api/data/sources, if the register has one
    since: str | None               # the last day on which the copy in use was known to be the newest
    text: str


class Meta(Model):
    app_version: str
    dataset_version: str
    retrieved_at: str | None
    as_of: str | None
    now: str
    offline: bool
    edition: Literal["full", "public"]      # the public one leaves out what may not be passed on, such as spot prices: see /api/data/edition
    reference_set: str | None       # the period of the small reference set, if nothing could be downloaded. Its figures are not current
    has_key: bool                   # with an EIA key BARREL gets a weekly report when it comes out, and without one the next morning
    stale: bool                     # there is at least one of ``problems``
    problems: list[DataProblem]     # sources and models that are older than the last refresh. /api/data/checks has the same sentences in ``warnings``
    products: list[ProductMeta]
    regions: list[RegionMeta]
    data_classes: dict[str, str]
    components: dict[str, str]
    releases: list[ReleaseMeta]
    release_bases: dict[str, str]   # how a release time is known, in words
    checks_passed: int
    checks_total: int
    failed_features: dict[str, str]


@router.get("/meta", response_model=Meta)
def meta(request: Request, repo: RepoAt) -> Meta:
    """Everything the interface needs to start: vocabulary, dates and data health."""
    base = get_repo()
    report = base.store.report()
    checks, sources = report.get("checks", []), report.get("sources", {})
    main, settings, problems = sources.get("eia_bulk/PET.zip", {}), config.get_settings(), _problems(report)
    return Meta(
        app_version=config.APP_VERSION, dataset_version=repo.version, retrieved_at=main.get("fetched_at") or main.get("retrieved_at"),
        as_of=repo.as_of.isoformat() if repo.as_of else None, now=datetime.now(timezone.utc).isoformat(), offline=settings.offline, edition=repo.edition, reference_set=repo.reference_set,
        has_key=bool(settings.eia_api_key), stale=bool(problems), problems=problems, products=_products(base), regions=[
            RegionMeta(id=r.id, name=r.name, short=r.short, level=r.level, parent=r.parent, states=list(r.states), centroid=r.centroid) for r in REGIONS.values()],
        data_classes={k.value if hasattr(k, "value") else k: v for k, v in CLASS_DESCRIPTIONS.items()}, components={c.id: c.name for c in COMPONENTS.values()},
        releases=[_release(repo, f) for f in ("W", "M")], release_bases=BASIS, checks_passed=sum(bool(c["ok"]) for c in checks), checks_total=len(checks),
        failed_features=request.app.state.failed_routers,
    )


def _problems(report: dict) -> list[DataProblem]:
    """Groups of sources that failed, sources that did not answer, and steps after the refresh that failed."""
    failed = {k for k, v in report.get("stages", {}).items() if not v.get("ok")}
    if failed:
        from ...ingest.build import NAMES           # only now: the browser edition would load the whole refresh with its first answer

        failed = {NAMES.get(k, k) for k in failed}
    groups = [DataProblem(name=head if (head := text.split(": ", 1)[0]) in failed else None, source=None, since=None, text=text) for text in report.get("warnings", [])]
    return [*groups, *(DataProblem(**x) for x in register.out_of_date(config.get_settings(), report)), *(DataProblem(name=None, source=None, since=None, text=t) for t in unfinished())]


@memo(2)
def _products(repo: Repo) -> list[ProductMeta]:
    """What EIA publishes for each product. Every screen asks for it, and it takes 250 series to answer, so it is worked out once for each dataset."""
    return [_product(repo, p) for p in PRODUCTS]


def _product(repo: Repo, pid: str) -> ProductMeta:
    p = PRODUCTS[pid]
    has = lambda f, r: B.supported(pid, r, f) and len(B.stock_series(repo, pid, r, f)) > 0
    return ProductMeta(id=p.id, name=p.name, short=p.short, tier=p.tier, parent=p.parent, note=p.note, core=pid in CORE_PRODUCTS,
                       monthly_regions=[r for r in REGIONS if has("M", r)], weekly_regions=[r for r in REGIONS if has("W", r)],
                       stock_regions=[r for r in REGIONS if len(B.stock_series(repo, pid, r, "W"))], state_stocks=has_states(repo, pid), no_split=NO_SPLIT[pid].split(". ", 1)[1] if pid in NO_SPLIT else None)


def _release(repo: Repo, freq: str) -> ReleaseMeta:
    period = repo.latest_period(freq)
    following = period + timedelta(days=7) if freq == "W" else period + pd.offsets.MonthEnd(1)
    now, last, nxt = repo.as_of or datetime.now(timezone.utc), release_for(freq, period.date()), release_for(freq, following.date())
    return ReleaseMeta(freq=freq, name="Weekly Petroleum Status Report" if freq == "W" else "Petroleum Supply Monthly", period=f"{period:%Y-%m-%d}",
                       released_at=last.at.isoformat(), basis=last.basis, next_period=f"{following:%Y-%m-%d}", next_release_at=nxt.at.isoformat(),
                       next_basis=nxt.basis, overdue=nxt.at <= now)


class SeriesResponse(Model):
    lines: list[Line]


def _split_keys(repo: Repo, text: str) -> list[str]:
    """Split at commas, except where the comma belongs to a key, as in ``D.price_spot.WTI.Cushing, OK``."""
    parts, keys = text.split(","), []
    while parts:
        size = next((n for n in range(min(len(parts), 3), 1, -1) if repo.info(",".join(parts[:n]).strip())), 1)
        keys.append(",".join(parts[:size]).strip())
        parts = parts[size:]
    return [k for k in keys if k]


@router.get("/series", response_model=SeriesResponse)
def series(repo: RepoAt, keys: str = Query(description="Up to 12 series keys, separated by commas"), start: str | None = None, end: str | None = None) -> SeriesResponse:
    """Published observations, for charts opened from a table cell."""
    wanted = _split_keys(repo, keys)
    if not 0 < len(wanted) <= 12:
        raise ValueError("Ask for between 1 and 12 series.")
    lines = []
    for key in wanted:
        info = repo.info(key) if key.count(".") >= 3 else None
        if info is None:
            raise no_series(repo, key)
        lines.append(line_from(repo.get(key, start=start, end=end), key, info.source_name, info.unit, DataClass.REPORTED, key=key))
    return SeriesResponse(lines=lines)


class LineageRevision(Model):
    seen_at: str
    value: Number                   # as published


class LineageTerm(Model):
    """One published observation behind a number."""

    key: str
    sign: int
    name: str
    component: str
    product: str
    region: str
    partner: str | None
    publisher: str
    source_series_id: str
    url: str
    period: str
    published_value: Number
    published_unit: str
    value: Number
    unit: str
    missing_reason: str | None
    released_at: str
    release_basis: str              # a key of ``release_bases`` in /api/meta
    source_updated: str             # when EIA last updated the whole series, which says nothing about this figure
    revisions: list[LineageRevision]        # the figures that this computer has seen for the period, oldest first. Empty if EIA never changed it
    conversion: str


class LineageInput(Model):
    """A line of the balance that goes into a calculated one."""

    id: str
    label: str
    value: Number
    unit: str
    data_class: DataClass = Field(alias="class")
    ref: str | None                 # none for an average that no line of a balance shows
    change: bool = False            # True: this adds to or takes from the figures above it, so show the sign
    note: str = ""


class LineageModel(Model):
    """What produced an estimate, what it knew, and how far such figures have missed."""

    name: str
    how: str
    is_rule: bool                   # True: a simple rule or a fixed formula, with nothing learned from data
    version: str | None             # None where nothing is trained
    trained_from: str | None
    trained_through: str | None     # last week it learned from. None for a past date, where each year had its own version
    trained_at: str | None
    live: bool                      # False: a stored walk-forward figure for a past date
    horizon: str
    made_from: str
    known_by: str                   # nothing published after this was used
    low80: Number
    high80: Number
    low95: Number
    high95: Number
    average_miss: Number            # since 2022, for the method in use
    rule: str | None                # the simple rule that was hardest to beat since 2022
    rule_miss: Number
    tests: int | None               # forecasts behind the average miss
    cover80: Number                 # share of outcomes inside the 80% range
    record: str
    actual: Number                  # the published figure, once it was out


class LineageYear(Model):
    year: int
    value: float


class LineageComparison(Model):
    column: str
    meaning: str
    current: Number
    history: list[LineageYear] | None = None        # the years behind an average


class Lineage(Model):
    title: str
    value: Number
    unit: str
    data_class: DataClass = Field(alias="class")
    class_meaning: str
    period: str
    freq: str
    formula: str | None
    terms: list[LineageTerm]
    inputs: list[LineageInput] = []
    model: LineageModel | None = None       # only for a forecast, a nowcast or a score
    comparison: LineageComparison | None = None
    note: str
    status: Literal["reported", "derived", "partial", "incomplete", "not_reported"] | None = None
    released_at: str
    release_basis: str              # a key of ``release_bases`` in /api/meta
    freshness: Literal["current", "ageing", "ended", "historical", "unpublished"]       # at the moment of the view
    dataset_version: str
    retrieved_at: str | None
    file: str | None
    stale: bool


@router.get("/lineage", response_model=Lineage)
def explain(repo: RepoAt, ref: str) -> dict:
    """Source, observation, units, transformations, formula and dates behind one number."""
    return lineage.explain(repo, ref, config.get_settings().vintages_dir)
