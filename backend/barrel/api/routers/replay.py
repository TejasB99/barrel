"""Historical replay: the event library, the frames of a replay, the decision log and the autopsy.

The analytics do the work. This file checks the request, caches the answer and names the shape
of every response. Large answers are kept as ready-made JSON, so asking twice costs nothing.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response
from pydantic import Field

from ...analytics import autopsy as U
from ...analytics import decisions as D
from ...analytics import events as E
from ...analytics import moves as V
from ...analytics import replay as R
from ...analytics.lineage import series_ref
from ...core.calendar import EASTERN
from ...core.taxonomy import HUBS, PRODUCTS, REGIONS, DataClass, find_region
from ...store.repo import Repo
from ..deps import ProductId, RepoAt, memo
from ..schemas import Model, Number, OtherClasses
from .map import Playback, PlaybackMovement, PlaybackRun, PlaybackStock

router = APIRouter(tags=["replay"])


# ---------------------------------------------------------------------------
# The event library
# ---------------------------------------------------------------------------
class EventCard(Model):
    id: str                                 # an earlier view gets the plain code, because the id can say how the event ended
    code: str                               # an id that gives nothing away
    title: str
    blind_title: str                        # show this one while the user picks a period for a blind replay
    kind: Literal["market", "refinery"]
    category: str
    category_name: str
    start: str | None                       # null while the event was announced but had not begun
    start_precision: str                    # day, week, month, quarter, year, or by (no later than). ``start`` is the last day that fits
    end: str | None
    end_precision: str | None               # the same for ``end``: "2026-05-08" with "by" means on or before 8 May
    first_public: str | None                # a blind replay shows the event from this day on
    regions: list[str]                      # where it happened comes first, then the places that felt it
    products: list[str]
    summary: str | None
    place: str | None
    facts: int
    causes: int                             # sources that say it caused something
    case: bool                              # one of the case studies
    replay_start: str | None                # send these to /replay/frames
    replay_end: str | None


class EventCategory(Model):
    id: str
    name: str
    count: int


class EventLibrary(Model):
    checked: str                            # the day on which people last checked the files
    last_week: str                          # the newest week that a replay can show
    total: int                              # events that fit the filters, before the limit
    events: list[EventCard]                 # newest first
    categories: list[EventCategory]
    cases: list[str]                        # case studies in the order to show them
    note: str


class EventSource(Model):
    id: str
    publisher: str
    title: str
    url: str
    published: str | None
    quote: str | None


class EventFact(Model):
    date: str
    public: str | None                      # the day on which the fact and its source were both out; null means the source gives no date
    text: str
    value: Number
    unit: str | None
    source: EventSource
    data_class: DataClass = DataClass.REPORTED  # a dated figure from the source named here


class EventClaim(Model):
    """A source that says one thing caused another."""

    text: str
    source: EventSource


class EventLink(Model):
    id: str
    title: str
    start: str | None


class EventRecord(EventCard):
    facts: list[EventFact]
    causes: list[EventClaim]
    caveats: list[str]
    watch: list[str]                        # series that show the event best
    operator: str | None
    refinery_ids: list[str]
    capacity_kbd: Number
    capacity_note: str | None
    status: str | None                      # the plant's condition, from a source of the last 45 days
    status_source: EventSource | None
    related: list[EventLink]
    note: str
    data_class: DataClass = DataClass.REPORTED


def _view(repo: Repo) -> str | None:
    """The last full day of an earlier view, or None for the live data."""
    return None if repo.as_of is None else E.last_day(repo.as_of)


@router.get("/events", response_model=EventLibrary)
def events(repo: RepoAt, product: Annotated[str | None, Query(description="Only events that touch this product, such as GASOLINE")] = None,
           region: Annotated[str | None, Query(description="Only events that touch this region, such as P3")] = None, kind: Literal["market", "refinery"] | None = None,
           category: str | None = None, text: Annotated[str | None, Query(max_length=100, description="Words to look for in the name, the place and the summary")] = None,
           start: Annotated[date | None, Query(description="Only events that began on or after this date")] = None,
           end: Annotated[date | None, Query(description="Only events that began on or before this date")] = None,
           limit: Annotated[int, Query(ge=1, le=500)] = 200) -> EventLibrary:
    """Documented events: storms, outages, closures, policy and war. Each fact has a source."""
    if product is not None and product not in PRODUCTS:
        raise LookupError(f"Unknown product: {product}. Choose from {', '.join(PRODUCTS)}.")
    if region is not None and find_region(region) is None:
        raise LookupError(f"Unknown region: {region}.")
    if category is not None and category not in E.CATEGORIES:
        raise LookupError(f"Unknown category: {category}. Choose from {', '.join(E.CATEGORIES)}.")
    cards = _cards(repo, E.stamp())
    chosen = [c for c in cards if (kind is None or c.kind == kind) and (category is None or c.category == category) and (region is None or region in c.regions)
              and (product is None or E.concerned(product, c.products)) and (start is None or (c.start or "") >= start.isoformat())
              and (end is None or (c.start or "") <= end.isoformat())
              and all(word in f"{c.title} {c.category_name} {c.place or ''} {c.summary or ''}".lower() for word in (text or "").lower().split())]
    counts = {id: sum(c.category == id for c in chosen) for id in E.CATEGORIES}
    present = {c.id for c in cards}
    return EventLibrary(checked=E.library().as_of, last_week=f"{repo.latest_period('W'):%Y-%m-%d}", total=len(chosen), events=chosen[:limit],
                        categories=[EventCategory(id=id, name=E.CATEGORIES[id][0], count=n) for id, n in counts.items() if n],
                        cases=[id for id in E.CASES if id in present], note=E.NOTE if repo.as_of is None else f"{E.NOTE} {E.PAST_NOTE}")


@memo(16)
def _cards(repo: Repo, changed: tuple) -> list[EventCard]:
    return [EventCard(**c) for c in E.cards(E.library(), repo.latest_period("W"), _view(repo))]


class EventMove(Model):
    """A large move in the data. An autopsy can start from it."""

    id: str                                 # send it to /autopsy/{id}
    kind: Literal["stocks", "price"]
    product: str
    region: str
    name: str
    title: str
    text: str                               # how unusual it was
    unit: str
    base: str                               # the week before the move
    week: str                               # the week that ended it
    value: float                            # after the move
    change: float
    usual: float                            # stocks: the usual change for the time of year. Prices: the usual size of a change
    size: float                             # stocks: the surprise as a percent of normal stocks. Prices: times the usual change
    data_class: DataClass
    other_classes: OtherClasses             # of the level, where EIA publishes it
    ref: str | None
    replay_start: str                       # send these to /replay/frames
    replay_end: str
    events: list[EventLink]                 # documented events of the same weeks, which may have nothing to do with the move


class EventMoves(Model):
    total: int                              # moves that fit the filters, before the limit
    moves: list[EventMove]                  # the largest surprise first, stocks and prices in turn
    method: str
    note: str


@router.get("/events/moves", response_model=EventMoves)
def event_moves(repo: RepoAt, product: Annotated[str | None, Query(description="Only moves of this product, such as DISTILLATE")] = None,
                region: Annotated[str | None, Query(description="Only moves in this region, such as P1")] = None, kind: Literal["stocks", "price"] | None = None,
                limit: Annotated[int, Query(ge=1, le=200)] = 40) -> EventMoves:
    """Large moves of stocks (since 2010) and of price differences, to start an autopsy from."""
    if product is not None and product not in PRODUCTS:
        raise LookupError(f"Unknown product: {product}. Choose from {', '.join(PRODUCTS)}.")
    if region is not None and find_region(region) is None:
        raise LookupError(f"Unknown region: {region}.")
    return _moves(repo, product, region, kind, limit, E.stamp())


@memo(32)
def _moves(repo: Repo, product: str | None, region: str | None, kind: str | None, limit: int, changed: tuple) -> EventMoves:
    library, day, latest = E.library(), _view(repo), repo.latest_period("W")
    found, out = V.large(repo, product, region, kind), []
    for m in found[:limit]:
        first, last = V.replay_weeks(m, latest)
        linked = [EventLink(id=e.id if day is None else e.code, title=e.name if day is None else e.blind_title, start=e.start) for e in V.alongside(library, m, day)[:3]]
        out.append(EventMove(id=m.id, kind=m.kind, product=m.product, region=m.region, name=m.name, title=m.title, text=m.text, unit=m.unit, base=f"{m.base:%Y-%m-%d}",
                             week=f"{m.week:%Y-%m-%d}", value=round(m.value, 3),
                             change=round(m.change, 3), usual=round(m.usual, 3), size=round(m.size, 1), data_class=m.data_class, other_classes={"value": DataClass.REPORTED} if m.key else {},
                             ref=series_ref(m.key, m.week) if m.key else None,
                             replay_start=f"{first:%Y-%m-%d}", replay_end=f"{last:%Y-%m-%d}", events=linked))
    return EventMoves(total=len(found), moves=out, method=V.PUBLIC_METHOD if repo.edition == "public" else V.METHOD, note=V.NOTE)


@router.get("/events/{event_id}", response_model=EventRecord)
def event(repo: RepoAt, event_id: str) -> EventRecord:
    """One event: what happened, who says so, and what a source says it caused."""
    library, day = E.library(), _view(repo)
    found = E.record(library, library.find(event_id), repo.latest_period("W"), datetime.now(EASTERN).date().isoformat(), day)
    if found is None:
        raise LookupError("This event was not public yet at the date that you are viewing.")
    return EventRecord.model_validate(found, from_attributes=True)


# ---------------------------------------------------------------------------
# Frames
# ---------------------------------------------------------------------------
class ReplayStock(PlaybackStock):
    """``low`` and ``high`` are the range at the first frame. In a blind replay the range moves on with each report, and ``fill`` with it, so show the two lists."""

    range_low: list[Number]                 # the lowest and the highest week of ten years, as known at each frame: 0 and 1 of ``fill``
    range_high: list[Number]
    deviation: list[Number]                 # against the same week of the five years before
    average: list[Number]
    usual_low: list[Number]
    usual_high: list[Number]
    percentile: list[Number]
    change: list[Number]                    # on the week before


class ReplayPart(Model):
    """A published figure inside one that BARREL works out. The figure is the sum of its parts, each times its weight."""

    label: str
    key: str
    weight: float
    values: list[Number]                    # in the unit of the whole figure. For a price in a blind replay: on the day of the whole figure
    data_class: DataClass = DataClass.REPORTED


class ReplayLine(Model):
    region: str
    measure: str
    label: str
    unit: str
    key: str | None                         # series behind the line; null when BARREL works it out from several
    data_class: DataClass
    values: list[Number]
    parts: list[ReplayPart]                 # empty when one series is behind the line, or when other lines of the answer are


class ReplayBalance(Model):
    region: str
    line: str
    label: str
    unit: str
    key: str                                # lineage of a month: balance:KEY@DATE
    data_class: DataClass
    values: list[Number]                    # one for each entry in ``months``


class ReplayPrice(Model):
    id: str
    name: str
    unit: str
    kind: Literal["price", "spread", "retail"]
    key: str | None
    data_class: DataClass
    values: list[Number]
    days: list[str | None]                  # blind: the trading day behind each value. Research: empty, the values are weekly averages
    formula: str | None                     # for a price difference
    parts: list[ReplayPart]


class ReplayWeather(Model):
    region: str
    hdd: list[Number]                       # heating degree days in the week, weighted by population
    hdd_usual: list[Number]
    cdd: list[Number]
    cdd_usual: list[Number]
    data_class: DataClass = DataClass.DERIVED


class ReplayTightness(Model):
    region: str
    values: list[Number]                    # 0 to 100
    data_class: DataClass = DataClass.DERIVED


class ReplayAlert(Model):
    region: str
    measure: str
    direction: Literal["high", "low"]
    label: str                              # names a four-week average, because it differs from the figure of the week
    unit: str
    text: str


class ReplayAlertFigures(Model):
    """For each week, one figure for each entry of ``alerts_at``."""

    values: list[list[Number]]              # what the alert judges
    usual: list[list[Number]]               # the middle of the same weeks, and those beside them, in the five years before
    fading: list[list[bool]]                # back near normal. One more such report ends the alert
    data_class: DataClass = DataClass.DERIVED


class ReplayUpdate(Model):
    """Something that became known, or that happened, at one frame."""

    frame: int
    date: str
    public: str | None
    kind: Literal["fact", "start"]
    text: str
    source: str | None
    url: str | None


class ReplayEvent(Model):
    id: str
    title: str
    kind: Literal["market", "refinery"]
    category: str
    category_name: str
    regions: list[str]
    start: str | None
    start_precision: str                    # as in EventCard. An update says in words when an inexact start was
    end: str | None                         # research only
    end_precision: str | None               # research only
    first_public: str | None
    from_frame: int                         # show nothing of the event before this frame
    to_frame: int | None                    # research only
    summary: str | None                     # research only
    refinery_ids: list[str]
    updates: list[ReplayUpdate]             # each one shows from its own frame, which is never before ``from_frame``


class ReplayStorm(Model):
    id: str
    name: str
    event_id: str | None                    # null when the library has no event on it, or when a blind replay may not know of one yet
    from_frame: int
    points_shown: list[int]                 # from ``from_frame`` on: how many points of the track to draw. Zero means that the storm is over
    points: list[tuple[float, float, Number, str]]    # longitude, latitude, wind in knots, time
    data_class: DataClass = DataClass.REPORTED


class ReplayFrames(Playback):
    """A replay. Every list holds one entry per week in ``dates`` unless a comment says otherwise. Show nothing beyond the frame on screen."""

    mode: Literal["blind", "research"]
    mode_note: str
    revised_note: str                       # always show it: revised history is not a true point-in-time replay
    product_name: str
    clocks: list[str]                       # the moment at which each frame stands
    released: list[str]                     # the day on which EIA published each weekly report
    release_basis: list[str]                # how each of these times is known: a key of ``release_bases`` in /api/meta
    headlines: list[str]
    stocks: list[ReplayStock]
    totals: list[ReplayStock]               # the United States, and the East Coast when its parts have their own gauges
    utilization: list[PlaybackRun]
    lines: list[ReplayLine]
    month_released: list[str]
    movements: list[PlaybackMovement]
    balances: list[ReplayBalance]
    prices: list[ReplayPrice]
    weather: list[ReplayWeather]
    tightness: list[ReplayTightness]
    alerts: list[ReplayAlert]
    alerts_at: list[list[int]]              # for each week, the places in ``alerts`` that were on
    alert_figures: ReplayAlertFigures
    events: list[ReplayEvent]
    storms: list[ReplayStorm]
    storm_source: str | None
    notes: list[str]


@router.get("/replay/frames", response_model=ReplayFrames)
def replay_frames(repo: RepoAt, product: ProductId,
                  mode: Annotated[Literal["blind", "research"], Query(description="blind shows only what was public; research has hindsight")] = "blind",
                  start: Annotated[date | None, Query(description="First week. Leave out for two years before the end.")] = None,
                  end: Annotated[date | None, Query(description="Last week. Leave out for the latest.")] = None) -> Response:
    """The market week by week. Five years at most, two years by default."""
    return _json(_frames(repo, product, start, end, mode, R.stamp()))


def _json(body: bytes) -> Response:
    return Response(body, media_type="application/json")


@memo(24)
def _frames(repo: Repo, product: str, start: date | None, end: date | None, mode: str, changed: tuple) -> bytes:
    return ReplayFrames(**R.frames(repo, product, start and start.isoformat(), end and end.isoformat(), mode)).model_dump_json().encode()


# ---------------------------------------------------------------------------
# Decision log
# ---------------------------------------------------------------------------
class DecisionChoice(Model):
    id: str                                 # send it as ``measure``
    label: str
    unit: str
    data_class: DataClass


class DecisionEvent(Model):
    id: str
    title: str
    start: str
    summary: str


class DecisionOutcome(Model):
    value: float
    ref: str | None
    change: float
    direction: Literal["up", "flat", "down"]
    right: bool
    error: Number                           # gap between the expected and the real change
    no_change_error: float                  # the same gap for "nothing changes"
    usual_error: Number                     # and for "the usual change for the time of year"
    public_on: str
    text: str
    dataset: str
    events: list[DecisionEvent]             # documented events in between
    other_classes: OtherClasses = dict.fromkeys(("change", "error", "no_change_error", "usual_error"), DataClass.DERIVED)


class Decision(Model):
    id: str
    recorded_at: str
    product: str
    region: str
    measure: str
    label: str
    unit: str
    data_class: DataClass
    week: str
    seen_until: str                         # nothing published later was on screen
    value: float
    ref: str | None
    weeks_ahead: int
    target_week: str
    direction: Literal["up", "flat", "down"]
    change: Number
    confidence: int | None                  # percent
    note: str | None
    usual_change: Number                    # average of the same weeks in the five years before
    little: Number                          # a change up to this size counts as "little change"
    informed: bool                          # the user had already seen a later figure, so the score leaves it out
    revealed_at: str | None
    outcome: DecisionOutcome | None         # null until the user reveals it
    other_classes: OtherClasses = {"change": DataClass.FORECAST, "usual_change": DataClass.DERIVED, "little": DataClass.DERIVED}      # what the user expects is no published figure


class DecisionScore(Model):
    revealed: int
    right: int
    share_right: Number                     # percent
    average_confidence: Number              # percent
    sized: int                              # decisions that also gave a size
    error: Number                           # average miss, where 1.0 is the largest move that counts as "little change"
    no_change_error: Number
    usual_error: Number
    left_out: int
    text: str
    data_class: DataClass = DataClass.DERIVED


class DecisionLog(Model):
    choices: list[DecisionChoice]           # figures the user can log for the chosen product and region
    horizons: list[int]                     # weeks ahead
    decisions: list[Decision]               # newest first
    score: DecisionScore
    note: str


class DecisionRequest(Model):
    product: str
    region: str = "US"
    measure: str
    week: date                              # the week on screen
    weeks_ahead: int
    direction: Literal["up", "flat", "down"]
    change: Annotated[float | None, Field(ge=-1e6, le=1e6, description="Expected change, in the unit of the figure")] = None
    confidence: Annotated[int | None, Field(ge=0, le=100, description="Percent")] = None
    note: Annotated[str | None, Field(max_length=D.NOTE_LENGTH)] = None


@router.get("/replay/decisions", response_model=DecisionLog)
def decisions(product: ProductId, region: str = "US") -> DecisionLog:
    """Your decision log, its score and the figures that you can log."""
    if region not in REGIONS and region not in HUBS:
        raise LookupError(f"Unknown region: {region[:60]}. Choose from {', '.join((*REGIONS, *HUBS))}.")
    entries = D.Decisions().read()
    return DecisionLog(choices=[DecisionChoice(id=s.id, label=s.label, unit=s.unit, data_class=s.data_class) for s in D.choices(product, region)], horizons=list(D.HORIZONS),
                       decisions=entries, score=D.score(entries), note=D.NOTE)


@router.post("/replay/decisions", response_model=Decision)
def record_decision(repo: RepoAt, body: DecisionRequest) -> Decision:
    """Write down what you expect. The answer says nothing about what happened."""
    return Decision(**D.Decisions().record(repo, **{**body.model_dump(), "week": body.week.isoformat()}))


@router.post("/replay/decisions/{decision_id}/reveal", response_model=Decision)
def reveal_decision(repo: RepoAt, decision_id: str) -> Decision:
    """Show what happened. This cannot be undone."""
    return Decision(**D.Decisions().reveal(repo, decision_id))


# ---------------------------------------------------------------------------
# Autopsy
# ---------------------------------------------------------------------------
class AutopsyPoint(Model):
    """One statement in the first or the third column."""

    text: str
    basis: Literal["data", "fact", "source", "comparison"]    # BARREL's figures, a dated fact from a source, a source that names a cause, a comparison between places
    data_class: DataClass | None
    ref: str | None
    date: str | None                        # the week, month or day that it describes
    public: str | None                      # when EIA or the source published it
    source: EventSource | None


class AutopsyCell(Model):
    value: Number
    text: str | None                        # for dates and words
    data_class: DataClass | None
    ref: str | None


class AutopsyColumn(Model):
    label: str
    unit: str | None                        # null: each row names its own unit


class AutopsyRow(Model):
    name: str
    unit: str | None
    line: str | None                        # the chart line that belongs to the row
    cells: list[AutopsyCell]


class AutopsyTable(Model):
    title: str
    columns: list[AutopsyColumn]
    rows: list[AutopsyRow]


class AutopsyStep(Model):
    """One question. The three columns stay apart: what the data show, what they may mean, what supports a cause."""

    number: int
    id: str
    title: str
    question: str
    finding: str
    data: list[AutopsyPoint]
    meaning: list[str]
    cause: list[AutopsyPoint]
    no_cause: str | None                    # show it in the third column when ``cause`` is empty, and below it otherwise
    tables: list[AutopsyTable]
    lines: list[str]                        # ids in ``lines`` or ``price_lines`` to draw next to the step


class AutopsyMark(Model):
    """One entry on the timeline."""

    date: str
    public: str | None
    lane: Literal["event", "source", "data", "price", "signal", "recovery", "other"]
    text: str
    step: str                               # the step that says more
    source: str | None
    url: str | None
    data_class: DataClass | None


class AutopsyLine(Model):
    """A weekly figure around the event, one value for each entry in ``dates``. The path starts at ``base_index``."""

    id: str
    measure: str
    product: str
    region: str
    label: str
    unit: str
    key: str | None
    data_class: DataClass
    values: list[Number]
    expected: list[Number] | None           # null when earlier data is too short for a path
    low: list[Number] | None                # the band held 80% of the method's earlier misses
    high: list[Number] | None
    judged: bool                            # false: the figure jumps about too much to call a week abnormal
    first: str | None                       # the week in which it left its path
    worst: str | None
    back: str | None
    other_classes: OtherClasses = {"expected": DataClass.ESTIMATED, "low": DataClass.ESTIMATED, "high": DataClass.ESTIMATED}


class AutopsyPriceLine(Model):
    id: str
    name: str
    unit: str
    kind: Literal["price", "spread", "retail"]
    key: str | None
    data_class: DataClass
    days: list[str]
    values: list[Number]
    base_index: int                         # the last price before the news


class AutopsyPair(Model):
    """How two weekly figures moved together in the five years before the event."""

    first: str
    second: str
    lags: list[int]                         # weeks by which the first figure leads the second
    correlation: list[Number]
    limit: float                            # a correlation inside plus or minus this could be chance
    best: int | None
    text: str
    data_class: DataClass = DataClass.DERIVED


class AutopsyReport(Model):
    id: str
    title: str
    kind: Literal["event", "stocks", "price"]
    when: str                               # the dates in words, no more exact than the sources. Show this one
    start: str                              # the first day on which it can have begun
    end: str | None                         # the last day on which it can have ended; null when no source gives an end
    product: str
    product_name: str
    region: str
    region_name: str
    area: str                               # the PADD around the region
    products: list[str]                     # other products to ask for
    regions: list[str]
    headline: str
    hindsight: str                          # always show it
    revised_note: str
    base_week: str                          # the last week before the event
    base_public: str
    seen_week: str                          # the newest week that EIA had published before the event
    last_week: str
    steps: list[AutopsyStep]                # ten
    timeline: list[AutopsyMark]
    dates: list[str]
    base_index: int
    lines: list[AutopsyLine]
    price_lines: list[AutopsyPriceLine]
    pairs: list[AutopsyPair]
    also: list[EventLink]                   # other documented events in the same weeks
    method: list[str]
    caveats: list[str]                      # what the library says about reading this event, such as a second storm in the same weeks
    limitations: list[str]                  # the caveats, then the limits of the method


@router.get("/autopsy/{event_id}", response_model=AutopsyReport)
def autopsy(repo: RepoAt, event_id: str, product: Annotated[str | None, Query(description="Leave out for the product that shows the event best")] = None,
            region: Annotated[str | None, Query(description="Leave out for the region that the event hit first")] = None) -> Response:
    """What happened around one event or one large move, in ten steps."""
    return _json(_autopsy(repo, event_id, product, region, R.stamp()))


@memo(24)
def _autopsy(repo: Repo, event_id: str, product: str | None, region: str | None, changed: tuple) -> bytes:
    return AutopsyReport.model_validate(U.report(repo, event_id, product, region), from_attributes=True).model_dump_json().encode()
