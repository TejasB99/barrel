"""The morning brief, its forecasts, its printable page and the watchlist.

The analytics do the work. This file checks the request, picks the report to describe, caches the
answer and gives every link its address in the application.

The brief comes in two parts. ``/brief`` holds the facts of the report and is quick. ``/brief/forecasts``
holds what BARREL expects. Its models can take several seconds after new data arrives, so nobody has to
wait for them to read the facts. The printable page has both.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timezone
from typing import Annotated, Any, Literal

import pandas as pd
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import Field

from ...analytics import brief as V
from ...analytics import brief_events as E
from ...analytics import brief_forecasts as C
from ...analytics import brief_measures as M
from ...analytics import brief_page as P
from ...analytics import brief_sections as Q
from ...analytics import brief_text as X
from ...analytics import signal_features as F
from ...analytics import watchlist as W
from ...core.calendar import release_for
from ...core.taxonomy import DataClass
from ...store.repo import Repo
from ..deps import RepoAt, memo
from ..schemas import Model, Number, OtherClasses, Quantity, Seasonal

router = APIRouter(tags=["brief"])

At = Annotated[date | None, Query(description="Describe the report for this week (YYYY-MM-DD), as it stood when it came out. The latest week on or before it is used.")]


# ---------------------------------------------------------------------------
# Shapes
# ---------------------------------------------------------------------------
class BriefLink(Model):
    """Where the application shows the detail."""

    workspace: str
    label: str
    product: str
    region: str
    freq: Literal["W", "M"]
    at: str
    params: dict[str, str]
    href: str                               # the same as one address, ready to follow


class BriefSource(Model):
    name: str
    url: str | None


class BriefOdds(Model):
    """How rare a change is against its own history. This is the measure that ranks the brief."""

    percent: float                          # percent of earlier weeks that were at least this unusual
    odds: str                               # the same in words: "About 1 week in 14"
    label: str
    z: Number                               # distance from usual, in units of the usual spread
    compared: int                           # earlier weeks (or months) compared
    data_class: DataClass = DataClass.DERIVED


class BriefLine(Model):
    """One published line behind a change."""

    label: str
    value: Quantity
    change: Number                          # since the week before, in the unit of the value
    average: Number                         # five-year average for the week, in the unit of the value
    effect: Number                          # share of the change, in the item's ``effect_unit``
    region: str | None
    data_class: DataClass = DataClass.DERIVED  # of the change, the average and the effect


class BriefPart(Model):
    """A change that says the same thing as the line above it."""

    id: str
    name: str
    measure: str
    product: str
    region: str
    sentence: str
    key: str | None
    unusual: BriefOdds
    value: Quantity
    change: Quantity
    usual: Quantity


class BriefItem(Model):
    """One line of the brief."""

    id: str
    rank: int
    first_view: bool
    kind: Literal["change", "level"]        # a one-week change, or a level that is far from normal
    theme: str
    theme_label: str
    measure: str
    product: str
    product_name: str
    region: str
    region_name: str
    sentence: str
    date: str
    period: str
    key: str | None                         # published series to chart, if there is one
    value: Quantity
    previous: Quantity | None
    change: Quantity | None
    usual: Quantity | None                  # middle change for these weeks of the year
    average: Quantity | None                # five-year average change for the week
    normal: Quantity | None                 # middle level for these weeks of the year, when ``kind`` is "level"
    unusual: BriefOdds
    context: list[str]
    seasonal: Seasonal | None
    lines: list[BriefLine]
    lines_note: str
    effect_unit: str
    parts: list[BriefPart]
    regions: list[BriefPart]                # every PADD, when the line is national
    also: list[str]
    notes: list[str]                        # what to know about the source before relying on the figure
    link: BriefLink
    source: BriefSource


class BriefTheme(Model):
    id: str
    label: str
    items: list[str]


class BriefBreadth(Model):
    """How busy the report was."""

    unusual: int                            # measures that moved further from usual than in nine weeks out of ten
    measures: int
    typical: float                          # the same count in a normal week
    busier_than: float                      # percent of weeks in the last ten years
    kind: str                               # the same in a word: "very quiet", "quiet", "ordinary", "busy" or "very busy"
    data_class: DataClass = DataClass.DERIVED


class BriefRow(Model):
    """The same few numbers for any measure, for tables."""

    id: str
    name: str
    measure: str
    group: str
    product: str
    product_name: str
    region: str
    region_name: str
    unit: str
    key: str | None
    value: Quantity
    change: Quantity | None
    usual: Quantity | None
    date: str | None
    unusual: BriefOdds | None
    seasonal: Seasonal | None
    sentence: str | None
    reason: str | None                      # why something is missing
    link: BriefLink


class BriefLevelPart(Model):
    id: str
    name: str
    sentence: str
    unusual: BriefOdds


class BriefLevel(Model):
    """An inventory that is far from normal for the week."""

    id: str
    name: str
    product: str
    region: str
    key: str | None
    sentence: str
    unusual: BriefOdds
    stats: Seasonal
    parts: list[BriefLevelPart]
    also: str | None                        # the parts in one short sentence
    link: BriefLink


class BriefAlert(Model):
    id: str
    kind: str
    product: str
    region: str
    measure: str
    new: bool                               # opened with this report
    start: str
    weeks: int
    confidence: str
    sentence: str
    link: BriefLink


class BriefMovement(Model):
    id: str
    product: str
    product_name: str
    kind: Literal["domestic", "import", "export"]
    origin: str
    destination: str
    region: str
    sentence: str
    value: Quantity
    average: Number
    difference: Number
    unusual: BriefOdds
    lines: list[BriefLine]
    link: BriefLink
    data_class: DataClass = DataClass.DERIVED  # of the average and the difference


class BriefMovements(Model):
    """Monthly movements and trade by country that are far from normal."""

    period: str
    period_text: str
    released_at: str
    new: bool                               # came out after the latest weekly report
    compared: int
    rows: list[BriefMovement]
    source: BriefSource
    note: str


class BriefForecast(Model):
    """A forecast that moved in four weeks, or a figure that missed its one-week forecast."""

    id: str
    name: str
    product: str
    region: str
    unit: str
    sentence: str
    target_week: str
    now: Quantity
    before: Quantity
    difference: Number
    unusual: BriefOdds
    link: BriefLink
    data_class: DataClass = DataClass.DERIVED  # of the difference


class BriefExpectation(Model):
    """One figure that the next weekly report should show."""

    id: str
    key: str
    name: str
    product: str
    region: str
    unit: str
    latest: Quantity
    expected: Quantity
    change: Number
    low: Number                             # 80% range, from the nowcast's own misses
    high: Number
    chance_up: Number                       # chance that the figure rises, from 0 to 1
    usual_change: Number                    # middle change for these weeks of the year
    average_miss: Number                    # how far such estimates were from EIA's figure, on average. ``note`` says which reports count
    link: BriefLink
    data_class: DataClass                   # the same as that of ``expected``
    other_classes: OtherClasses = {"usual_change": DataClass.DERIVED, "average_miss": DataClass.DERIVED}


class BriefNext(Model):
    """What BARREL expects the next weekly report to show."""

    week: str
    kind: Literal["nowcast", "forecast"]    # the one-week forecast stands in until the nowcast is trained
    summary: str | None
    rows: list[BriefExpectation]
    based_on: str                           # how far the data behind the estimates go
    note: str


class BriefEvent(Model):
    """A documented event, with the newest dated fact about it."""

    id: str
    title: str
    category: str
    start: str
    end: str | None                         # None when the sources give no end, and in a brief for an earlier week
    date: str                               # date of the fact in ``sentence``, or the day the event became public
    products: list[str]
    regions: list[str]
    sentence: str
    later: bool                             # every source came out after the date of this brief, so it quotes none of them
    sources: list[BriefSource]
    link: BriefLink


class BriefRelease(Model):
    """The newest report in the data and the one after it."""

    freq: Literal["W", "M"]
    name: str
    period: str
    period_text: str
    released_at: str
    released_text: str
    basis: str
    next_period: str
    next_period_text: str
    next_release_at: str
    next_text: str
    next_basis: str
    overdue: bool                           # the next report is out, but it is not in the data yet


class BriefGap(Model):
    section: str
    reason: str


class BriefForecasts(Model):
    """What BARREL expects, next to what the report says."""

    week: str                               # the report that the forecasts start from
    next: BriefNext | None
    changed: list[BriefForecast]            # most unusual first
    missed: list[BriefForecast]
    left_out: list[BriefGap]


class BriefWatch(Model):
    rows: list[BriefRow]
    is_default: bool
    note: str | None


class MorningBrief(Model):
    week: str
    latest: bool                            # false when this is an earlier report
    headline: str
    breadth: BriefBreadth | None
    items: list[BriefItem]                  # most unusual first
    themes: list[BriefTheme]
    glance: list[BriefRow]
    prices: list[BriefRow]
    levels: list[BriefLevel]
    alerts: list[BriefAlert]
    movements: BriefMovements | None
    events: list[BriefEvent]                # newest fact first
    events_note: str
    releases: list[BriefRelease]
    watchlist: BriefWatch
    left_out: list[BriefGap]                # parts that could not be built, with the reason
    method: list[str]
    limitations: list[str]
    forecasts: str                          # address of what BARREL expects. It loads on its own, because it can take several seconds
    export: str                             # address of the printable page


class WatchOption(Model):
    id: str
    name: str
    group: str
    product: str
    region: str
    unit: str


class WatchlistAnswer(Model):
    week: str
    rows: list[BriefRow]                    # in the user's order
    is_default: bool
    updated_at: str | None
    note: str | None
    limit: int
    defaults: list[str]
    options: list[WatchOption]              # everything a watchlist can hold


class WatchlistChange(Model):
    ids: list[Annotated[str, Field(max_length=80)]] = Field(max_length=200, description="Measures in the order to show them. An empty list clears the watchlist.")


# ---------------------------------------------------------------------------
# Choosing the report and building the answer
# ---------------------------------------------------------------------------
def saved_watchlist() -> W.Watchlist:
    """The user's list. Tests replace this with one in a temporary folder."""
    return W.Watchlist()


Store = Annotated[W.Watchlist, Depends(saved_watchlist)]


def report_for(repo: Repo, at: date | None, start: str = "The first morning brief is for") -> Repo:
    """The data as it stood when the report for the week of ``at`` came out. The newest report needs no change."""
    latest, first = repo.latest_period("W"), F.FIRST_WEEK + (V.FIRST_BRIEF - 1) * V.WEEK
    back = 0 if at is None else max(math.ceil((latest - pd.Timestamp(at)) / V.WEEK), 0)
    week = latest - back * V.WEEK
    if week < first:
        raise LookupError(f"{start} the week ending {X.day(first)}. Earlier weeks have too little history to compare with.")
    return repo.view(release_for("W", week.date()).at) if back else repo


def _changed() -> tuple:
    """Changes when an alert model is trained again or an event is added, so no answer outlives what it was built from."""
    return F.trained(), E.stamp()


def _addressed(x: Any, as_of: str | None) -> Any:
    """Give every link its path in the application."""
    if isinstance(x, dict):
        if "workspace" in x and "params" in x:
            return {**x, "href": P.address(x, as_of)}
        return {k: _addressed(v, as_of) for k, v in x.items()}
    return [_addressed(v, as_of) for v in x] if isinstance(x, list) else x


@memo(4)  # 0.6 MB each, and 3 seconds of work
def _brief(repo: Repo, as_of: str | None, changed: tuple) -> dict:
    return _addressed(V.build(repo), as_of)


@memo(64)
def _rows(repo: Repo, ids: tuple[str, ...], as_of: str | None, changed: tuple) -> list[dict]:
    return _addressed(V.rows(V.analyse(repo), ids), as_of)


@memo(16)
def _moved(repo: Repo, as_of: str | None, trained: tuple) -> dict:
    return _addressed(C.moved(repo), as_of)


@memo(16)
def _upcoming(repo: Repo, as_of: str | None, trained: tuple, hour: str) -> dict:
    return _addressed(C.upcoming(repo), as_of)


def _forecasts(report: Repo, as_of: str | None) -> dict:
    """What BARREL expects. Weather and prices come in during the week, so it estimates the next report again each hour."""
    from ...forecasting.registry import Registry

    weekly, hour = Registry().stamp(), "" if report.as_of else f"{datetime.now(timezone.utc):%Y%m%d%H}"
    soon, moved = _upcoming(report, as_of, (weekly, Registry("nowcast").stamp()), hour), _moved(report, as_of, weekly)
    return {"week": V.iso(report.latest_period("W")), "next": soon["next"], "changed": moved["changed"], "missed": moved["missed"], "left_out": [*soon["left_out"], *moved["left_out"]]}


def _query(at: date | None, as_of: str | None) -> str:
    text = "&".join(f"{k}={v}" for k, v in (("at", at), ("as_of", as_of)) if v)
    return f"?{text}" if text else ""


def _asked(request: Request) -> str | None:
    """The date in ``as_of``, for the links. ``RepoAt`` has already checked it."""
    return (request.query_params.get("as_of") or "")[:10] or None


def _releases(repo: Repo) -> list[dict]:
    return [Q.release(repo, freq) for freq in ("W", "M")]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.get("/brief", response_model=MorningBrief)
def brief(request: Request, repo: RepoAt, store: Store, at: At = None) -> MorningBrief:
    """What the latest weekly report changed, most unusual first."""
    report, as_of, saved, changed = report_for(repo, at), _asked(request), store.read(), _changed()
    core, query = _brief(report, as_of, changed), _query(at, as_of)
    return MorningBrief(**core, latest=core["week"] == V.iso(repo.latest_period("W")), releases=_releases(report), forecasts=f"/api/brief/forecasts{query}", export=f"/api/brief/export.html{query}",
                        watchlist={"rows": _rows(report, saved.ids, as_of, changed), "is_default": saved.is_default, "note": saved.note})


@router.get("/brief/forecasts", response_model=BriefForecasts)
def forecasts(request: Request, repo: RepoAt, at: At = None) -> BriefForecasts:
    """What BARREL expects from the next weekly report, which forecasts moved, and which figures missed theirs."""
    return BriefForecasts(**_forecasts(report_for(repo, at), _asked(request)))


@router.get("/brief/export.html", response_class=HTMLResponse)
def export(request: Request, repo: RepoAt, store: Store, at: At = None,
           download: Annotated[bool, Query(description="Save the page as a file instead of opening it")] = False) -> HTMLResponse:
    """The brief as one page that prints on two sheets of A4 or Letter. It loads nothing and runs no script."""
    report, as_of, changed = report_for(repo, at), _asked(request), _changed()
    core = _brief(report, as_of, changed)
    page = P.render(core, _releases(report), _rows(report, store.read().ids, as_of, changed), _forecasts(report, as_of), str(request.base_url), as_of, report.as_of)
    return HTMLResponse(page, headers={
        "Content-Disposition": f'{"attachment" if download else "inline"}; filename="barrel-morning-brief-{core["week"]}.html"',
        "Content-Security-Policy": P.POLICY, "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"})


def _watchlist(request: Request, repo: Repo, saved: W.Saved) -> WatchlistAnswer:
    cat = M.catalogue()
    return WatchlistAnswer(week=V.iso(repo.latest_period("W")), rows=_rows(repo, saved.ids, _asked(request), _changed()), is_default=saved.is_default, updated_at=saved.updated_at, note=saved.note,
                           limit=W.LIMIT, defaults=[i for i in W.DEFAULT if i in cat],
                           options=[WatchOption(id=s.id, name=s.name, group=s.group, product=s.product, region=s.region, unit=s.unit) for s in cat.values()])


@router.get("/watchlist", response_model=WatchlistAnswer)
def watchlist(request: Request, repo: RepoAt, store: Store, at: At = None) -> WatchlistAnswer:
    """The measures the user follows, with this week's figures, and everything that can be added."""
    return _watchlist(request, report_for(repo, at, "The watchlist starts with"), store.read())


@router.put("/watchlist", response_model=WatchlistAnswer)
def save_watchlist(request: Request, change: WatchlistChange, repo: RepoAt, store: Store) -> WatchlistAnswer:
    """Replace the watchlist."""
    report = report_for(repo, None)
    return _watchlist(request, report, store.write(change.ids))
