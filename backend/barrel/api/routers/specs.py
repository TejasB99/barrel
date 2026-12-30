"""Gasoline specifications: which gasoline can be sold where, on what date?

Four layers stay apart in every answer: federal rules, state rules, the dates of refineries, terminals and stations, and
commercial pipeline grades. Where a limit is not public, the answer says "unknown" and gives the reason.
"""

from __future__ import annotations

from datetime import date as Day
from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query
from pydantic import Field

from ...analytics import specs as S
from ...core.taxonomy import DataClass
from ...store.repo import Repo
from ..deps import RepoAt, answer
from ..schemas import Line, Model, Number, Quantity

router = APIRouter(prefix="/specs", tags=["specs"])

Level = Literal["refinery", "terminal", "retail"]
Answer = Literal["yes", "no", "unknown"]
Layer = Literal["federal", "state"]
Action = Literal["applies", "lifted", "kept", "unknown"]
Way = Literal["tighter", "looser", "mixed", "unclear", "same"]

#: Nothing in this module reads the clock, so a screen that shows today has to send today's date.
OnDate = Annotated[Day | None, Query(alias="date", description="The day that you ask about (YYYY-MM-DD). "
                                                               "Leave out for the day on which the rules were last checked, or for the day of as_of.")]
AtLevel = Annotated[Level, Query(description="Who has to meet the limit: refineries and importers, terminals, or filling stations")]
OfYear = Annotated[int | None, Query(description="Leave out for the summer that is under way or comes next on the day on which the rules were last checked, or on the day of as_of.")]


# ---------------------------------------------------------------------------
# Shared by several answers
# ---------------------------------------------------------------------------
class SpecLimit(Model):
    """One limit in psi. If ``psi`` is empty, the limit is not known. A blend at or below ``safe`` is still legal, and one above ``barred`` is still illegal."""

    psi: Number
    safe: Number
    barred: Number


class SpecLimits(Model):
    """The limits without ethanol, with 9 to 10% ethanol, and with more than 10 and up to 15% ethanol."""

    base: SpecLimit
    e10: SpecLimit
    e15: SpecLimit
    text: str
    unit: str
    data_class: DataClass


class SpecRule(Model):
    """The rule that sets a limit. ``lifted``: a waiver sets it aside. ``kept``: EPA waived it and the state did not."""

    id: str
    name: str
    title: str
    layer: Layer
    action: Action
    source_ids: list[str]


class SpecClass(Model):
    """One colour of the map: areas with the same limits. ``order`` runs from the strictest to no limit. ``base`` and ``e10`` are empty where a class has no limit or an unknown one."""

    id: str
    label: str
    base: Number
    e10: Number
    unit: str
    data_class: DataClass | None
    order: int
    areas: int
    share: Quantity


class SpecNotice(Model):
    """Something to know before reading the limits: a waiver in force, the law of December 2026, or the age of the file."""

    id: str
    kind: Literal["waiver", "law", "age"]
    title: str
    text: str
    start: Day
    end: Day | None
    states: list[str]
    source_ids: list[str]


class SpecSource(Model):
    id: str
    publisher: str
    title: str
    url: str
    date: str | None
    accessed: str
    quote: str | None
    reference: str | None
    note: str | None


class SpecHighBlend(Model):
    """What gasoline with 10 to 15% ethanol may reach, and whether the law of December 2026 leaves that open."""

    text: str
    open_question: bool


class SpecTurn(Model):
    """A day on which limits change, with the ids of the areas."""

    date: Day
    tighter: list[str]
    looser: list[str]
    unclear: list[str]
    text: str


class SpecWaiver(Model):
    id: str
    name: str
    effect: str
    issued: Day | None
    start: Day
    end: Day
    states: list[str]
    where: str
    counties: list[str]
    notes: str | None
    source_ids: list[str]


# ---------------------------------------------------------------------------
# Map
# ---------------------------------------------------------------------------
class SpecNext(Model):
    """The first day with other limits."""

    date: Day
    class_id: str
    direction: Way
    text: str


class SpecGradeName(Model):
    id: str
    name: str


class SpecMapPeriod(Model):
    start: Day
    end: Day
    class_id: str


class SpecMapArea(Model):
    """Counties with the same rules all year. ``counties`` holds their codes, as in ``/geo/base/us_counties.geojson``. A rule covers only a part of those in ``split``.
    ``periods`` has the class of every day of the year, for the slider."""

    id: str
    name: str
    label: str
    state: str
    padd: str
    counties: list[str]
    split: list[str]
    class_id: str
    limits: SpecLimits | None
    rule: SpecRule | None
    reason: str
    since: Day | None
    until: Day | None
    next: SpecNext | None
    warnings: list[str]
    e15: SpecHighBlend
    grade: SpecGradeName | None
    demand: Quantity
    share: Quantity
    periods: list[SpecMapPeriod]


class SpecNextChange(Model):
    date: Day
    areas: list[str]
    text: str


class SpecClassUse(Model):
    """How many areas have the limits of a class, and their share of US demand."""

    id: str
    areas: int
    share: Quantity


class SpecSpan(Model):
    """Days between two changes of any limit, with the classes in force. The spans of an answer cover the whole year."""

    start: Day
    end: Day
    classes: list[SpecClassUse]


class SpecMapResponse(Model):
    date: Day
    level: Level
    level_name: str
    headline: str
    classes: list[SpecClass]
    areas: list[SpecMapArea]
    turns: list[SpecTurn]
    spans: list[SpecSpan]
    next_change: SpecNextChange | None
    notices: list[SpecNotice]
    sources: list[SpecSource]
    method: str
    limitations: list[str]
    checked_on: Day


# ---------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------
class SpecSummer(Model):
    """The strictest season as the rules are written, before any waiver. Some rules date stations only: then the first day of refineries and terminals is empty."""

    class_id: str
    refinery_start: Day | None
    terminal_start: Day | None
    retail_start: Day
    end: Day
    text: str


class SpecCalendarBar(Model):
    """Days in a row with one limit from one rule. The refinery level is there only if it differs from the terminal's."""

    level: Level
    start: Day
    end: Day
    class_id: str
    text: str
    rule_id: str
    rule: str
    layer: Layer
    action: Action


class SpecCalendarRow(Model):
    id: str
    label: str
    state: str
    padd: str
    share: Quantity
    summer: SpecSummer | None
    bars: list[SpecCalendarBar]


class SpecDate(Model):
    """A date that the trade works to. ``operator``: a pipeline's own date, which is commercial practice and not law."""

    id: str
    start: Day
    end: Day | None
    kind: Literal["period", "first_day", "last_day"]
    estimated: bool
    who: list[str]
    where: str
    layer: Literal["federal", "state", "operator"]
    change: str
    text: str
    everywhere: bool
    areas: list[str]
    source_ids: list[str]
    data_class: DataClass


class SpecTurns(Model):
    terminal: list[SpecTurn]
    retail: list[SpecTurn]


class SpecWatch(Model):
    """A rule, a case or a date ahead that can change the limits."""

    id: str
    date: Day | None
    what: str
    why: str
    basis: str
    source_ids: list[str]


class SpecCalendarResponse(Model):
    year: int
    headline: str
    classes: list[SpecClass]
    areas: list[SpecCalendarRow]
    dates: list[SpecDate]
    turns: SpecTurns
    waivers: list[SpecWaiver]
    watch: list[SpecWatch]
    notices: list[SpecNotice]
    sources: list[SpecSource]
    method: str
    limitations: list[str]
    checked_on: Day


# ---------------------------------------------------------------------------
# Changes between two dates
# ---------------------------------------------------------------------------
class SpecSide(Model):
    class_id: str
    limits: SpecLimits | None
    rule: SpecRule | None
    reason: str


class SpecChange(Model):
    """An area whose limits differ. ``direction`` is for gasoline without ethanol and with 10%, ``e15_direction`` for 10 to 15%."""

    id: str
    label: str
    state: str
    padd: str
    counties: list[str]
    direction: Way
    e15_direction: Way
    demand: Quantity
    share: Quantity
    before: SpecSide
    after: SpecSide


class SpecChangeShares(Model):
    tighter: Quantity
    looser: Quantity
    mixed: Quantity
    unclear: Quantity


class SpecChangesResponse(Model):
    first: Day
    last: Day
    level: Level
    headline: str
    areas: list[SpecChange]
    shares: SpecChangeShares
    unchanged: Quantity
    notices: list[SpecNotice]
    sources: list[SpecSource]
    method: str
    limitations: list[str]


# ---------------------------------------------------------------------------
# One area
# ---------------------------------------------------------------------------
class SpecCounty(Model):
    fips: str
    name: str
    split: bool


class SpecToday(Model):
    """The limit at one point in the chain on the day asked for."""

    level: Level
    name: str
    class_id: str
    limits: SpecLimits | None
    rule: SpecRule | None
    reason: str
    since: Day | None
    until: Day | None


class SpecRuleLine(Model):
    """One federal or state rule for an area, in season or not."""

    id: str
    layer: Layer
    kind: Literal["pressure", "ethanol", "oxygen", "recipe", "class", "sulfur"]
    name: str
    title: str
    limit: str | None
    season: str | None
    now: Literal["applies", "lifted", "kept", "unknown", "out_of_season"]
    text: str
    warning: str | None
    source_ids: list[str]


class SpecPeriod(Model):
    level: Level
    start: Day
    end: Day
    class_id: str
    limits: SpecLimits | None
    rule: str | None
    rule_id: str | None
    action: Action | None


class SpecAreaGrade(Model):
    """The grade that a supplier has to make for an area. ``neat`` and ``finished`` are its limits before and after ethanol, each with its own data class.
    ``operator_grades`` holds the codes of the pipelines that cross the state."""

    id: str | None
    name: str | None
    blendstock: str | None
    neat: Number
    neat_class: DataClass
    finished: Number
    finished_class: DataClass
    unit: str
    text: str
    operator_grades: str | None


class SpecPipelineStep(Model):
    """A pressure that an operator takes between two days. ``before_ethanol`` says how it is measured."""

    start: Day
    end: Day
    psi: Number
    before_ethanol: bool
    codes: str | None
    volatility_class: str | None
    unit: str
    data_class: DataClass


class SpecPipelineLine(Model):
    """One schedule of an operator that serves the area. ``counts_at`` says where its dates count: some hold where the barrel enters the pipeline.
    ``note`` says why a schedule has no dates in the year asked for."""

    product: str
    place: str | None
    codes: str | None
    counts_at: str | None
    steps: list[SpecPipelineStep]
    note: str | None


class SpecPipeline(Model):
    """What an operator publishes. If ``public`` is false, no public document exists and the grades are not known."""

    id: str
    name: str
    operator: str
    public: bool
    document_date: Day | None
    sulfur_max_ppm: Number
    benzene_max_pct: Number
    text: str
    lines: list[SpecPipelineLine]
    source_ids: list[str]
    data_class: DataClass = DataClass.REPORTED


class SpecAreaResponse(Model):
    date: Day
    level: Level
    id: str
    name: str
    label: str
    state: str
    state_name: str
    padd: str
    demand: Quantity
    share: Quantity
    counties: list[SpecCounty]
    split_note: str | None
    headline: str
    today: list[SpecToday]
    rules: list[SpecRuleLine]
    summer: SpecSummer | None
    periods: list[SpecPeriod]
    grade: SpecAreaGrade
    pipelines: list[SpecPipeline]
    e15: SpecHighBlend
    cautions: list[str]
    waivers: list[SpecWaiver]
    notices: list[SpecNotice]
    sources: list[SpecSource]
    method: str
    limitations: list[str]
    checked_on: Day


# ---------------------------------------------------------------------------
# Can this blend be delivered?
# ---------------------------------------------------------------------------
class SpecBlendRequest(Model):
    """A batch of gasoline, the place and the day."""

    area: str = Field(max_length=120, description="Id of an area, or the five-digit code of a county")
    date: Day | None = Field(None, description="The day of delivery. Leave out for the day on which the rules were last checked, or for the day of as_of.")
    level: Level = "terminal"
    type: Literal["CBOB", "RBOB", "CONVENTIONAL", "RFG", "CARBOB", "CALIFORNIA", "AZRBOB", "ARIZONA"] = "CBOB"
    octane: Literal["REGULAR", "MIDGRADE", "PREMIUM"] = "REGULAR"
    rvp: float | None = Field(None, description="Vapor pressure in psi. Leave out if you do not know it.")
    rvp_after_ethanol: bool | None = Field(None, description="True if the pressure counts with the ethanol in it. "
                                                             "Leave out for the usual way: before ethanol for CBOB, CARBOB and AZRBOB, after ethanol for the others.")
    ethanol: float = Field(10.0, description="Percent of the finished gasoline by volume")
    sulfur: float | None = Field(None, description="ppm. Leave out if you do not know it.")


class SpecCheckArea(Model):
    id: str
    label: str
    state: str
    padd: str
    demand: Quantity
    share: Quantity


class SpecCheck(Model):
    """One rule against this blend."""

    id: Literal["type", "pressure", "class", "ethanol", "oxygen", "sulfur", "area"]
    layer: Layer
    answer: Answer
    text: str
    rule_id: str | None
    rule: str
    source_ids: list[str]


class SpecCheckLimit(SpecLimit):
    """The limit for this share of ethanol."""

    unit: str
    text: str
    data_class: DataClass


class SpecRange(Model):
    low: Number
    high: Number


class SpecPressure(Model):
    """The pressure before and after ethanol. The one that you did not give is an estimate, so it is a range."""

    before: SpecRange
    after: SpecRange
    given: Literal["before", "after"] | None
    text: str
    unit: str
    data_class: DataClass


class SpecLayer(Model):
    """The answer of one layer. The commercial one never changes the legal answer."""

    id: Literal["federal", "state", "chain", "commercial"]
    name: str
    answer: Answer
    text: str


class SpecChainStep(Model):
    level: Level
    name: str
    answer: Answer
    text: str


class SpecPipelineAnswer(Model):
    id: str
    name: str
    answer: Answer
    text: str
    public: bool
    document_date: Day | None
    source_ids: list[str]


class SpecHolds(Model):
    """How long the answer lasts, and what comes after it."""

    until: Day
    next: Answer
    text: str


class SpecWindow(Model):
    start: Day
    end: Day
    answer: Answer
    text: str


class SpecRegionAnswer(Model):
    """Shares of a region's demand where the blend is legal, not legal, or not known."""

    id: str
    name: str
    unit: str
    data_class: DataClass
    yes: Number
    no: Number
    unknown: Number


class SpecOtherArea(Model):
    id: str
    label: str
    padd: str
    share: Quantity


class SpecElsewhere(Model):
    """Where else the same blend is legal on the same day. ``areas`` holds the legal ones, the largest first, and ``answers`` the answer for every area."""

    text: str
    regions: list[SpecRegionAnswer]
    areas: list[SpecOtherArea]
    answers: dict[str, Answer]


class SpecBlendResponse(Model):
    date: Day
    level: Level
    level_name: str
    area: SpecCheckArea
    blend: str
    answer: Answer
    headline: str
    reason: str
    holds: SpecHolds | None
    rule: SpecCheck
    limits: SpecLimits | None
    limit: SpecCheckLimit | None
    pressure: SpecPressure | None
    layers: list[SpecLayer]
    checks: list[SpecCheck]
    chain: list[SpecChainStep]
    pipelines: list[SpecPipelineAnswer]
    windows: list[SpecWindow]
    fixes: list[str]
    elsewhere: SpecElsewhere
    cautions: list[str]
    notices: list[SpecNotice]
    sources: list[SpecSource]
    method: str
    limitations: list[str]
    checked_on: Day


# ---------------------------------------------------------------------------
# Fragmentation
# ---------------------------------------------------------------------------
class SpecGradeUse(Model):
    id: str
    share: Quantity
    demand: Quantity
    areas: int


class SpecGradePeriod(Model):
    """The grades that a region needs between two days. If ``at_least`` is true, the limit of some areas is not known, so the count can be higher."""

    start: Day
    end: Day
    count: int
    at_least: bool
    grades: list[SpecGradeUse]
    unknown: Quantity
    outside: Quantity


class SpecRegionGrades(Model):
    id: str
    name: str
    short: str
    periods: list[SpecGradePeriod]


class SpecGrade(Model):
    """A grade that a supplier has to make. ``neat`` and ``finished`` are its limits before and after ethanol, each with its own data class."""

    id: str
    name: str
    blendstock: str
    neat: Number
    neat_class: DataClass
    finished: Number
    finished_class: DataClass
    unit: str
    serves: str
    basis: str
    source_ids: list[str]


class SpecGradeCount(Model):
    """The number of grades at terminals on 15 July."""

    year: int
    region: str
    count: int
    at_least: bool


class SpecFragmentationResponse(Model):
    year: int
    level: Level
    headline: str
    regions: list[SpecRegionGrades]
    grades: list[SpecGrade]
    history: list[SpecGradeCount]
    reported: list[Line]
    demand_year: int | None
    notices: list[SpecNotice]
    sources: list[SpecSource]
    method: str
    limitations: list[str]


# ---------------------------------------------------------------------------
# Choices for the form
# ---------------------------------------------------------------------------
class SpecAreaChoice(Model):
    id: str
    label: str
    state: str
    state_name: str
    padd: str


class SpecType(Model):
    """A type of gasoline. ``base``: ethanol still has to go in. ``after_ethanol``: the trade states its pressure with the ethanol in it.
    ``usual_rvp`` is the highest pressure of its ordinary summer grade in psi, stated the same way."""

    id: str
    name: str
    base: bool
    after_ethanol: bool
    about: str
    usual_rvp: Number
    data_class: DataClass = DataClass.REPORTED


class SpecChoice(Model):
    id: str
    name: str


class SpecTerm(Model):
    """A word of the trade in plain English, such as RBOB."""

    term: str
    name: str
    text: str
    source_ids: list[str]


class SpecOpenPoint(Model):
    """Something that nobody could find out in a public source, and why."""

    topic: str
    why: str


class SpecOptionsResponse(Model):
    date: Day
    first_date: Day
    last_date: Day
    checked_on: Day
    areas: list[SpecAreaChoice]
    types: list[SpecType]
    octanes: list[SpecChoice]
    levels: list[SpecChoice]
    terms: list[SpecTerm]
    open_points: list[SpecOpenPoint]
    sources: list[SpecSource]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
# The text of a map is about 0.2 MB and that of an area 0.04 MB, so these caches stay small. ``rules`` is the stamp of the rule files: an edit to them shows at once.
@answer(48)
def _map(repo: Repo, rules: tuple[int, ...], on: Day | None, level: str) -> SpecMapResponse:
    return SpecMapResponse(**S.map_on(repo, on, level))


@answer(16)
def _calendar(repo: Repo, rules: tuple[int, ...], year: int | None) -> SpecCalendarResponse:
    return SpecCalendarResponse(**S.calendar(repo, year))


@answer(16)
def _changes(repo: Repo, rules: tuple[int, ...], first: Day, last: Day, level: str) -> SpecChangesResponse:
    return SpecChangesResponse(**S.changes(repo, first, last, level))


@answer(128)
def _area(repo: Repo, rules: tuple[int, ...], id_: str, on: Day | None, level: str) -> SpecAreaResponse:
    return SpecAreaResponse(**S.area_on(repo, id_, on, level))


@answer(128)
def _check(repo: Repo, rules: tuple[int, ...], id_: str, blend: S.Blend, on: Day | None, level: str) -> SpecBlendResponse:
    return SpecBlendResponse(**S.check_blend(repo, id_, blend, on, level))


@answer(16)
def _fragmentation(repo: Repo, rules: tuple[int, ...], year: int | None, level: str) -> SpecFragmentationResponse:
    return SpecFragmentationResponse(**S.fragmentation(repo, year, level))


@router.get("/options", response_model=SpecOptionsResponse)
def options(repo: RepoAt, on: OnDate = None) -> SpecOptionsResponse:
    """The areas, types, grades, levels and dates that a user can choose, the words of the trade, and the points that nobody could find out."""
    return SpecOptionsResponse(**S.options(repo, on))


@router.get("/map", response_model=SpecMapResponse)
def map_on(repo: RepoAt, on: OnDate = None, level: AtLevel = "terminal") -> SpecMapResponse:
    """The summer pressure limit of every area on one day, and its class on every other day of that year."""
    return _map(repo, S.stamp(), on, level)


@router.get("/calendar", response_model=SpecCalendarResponse)
def calendar(repo: RepoAt, year: OfYear = None) -> SpecCalendarResponse:
    """A year of limits in every area at refineries, terminals and stations, and the dates that the trade works to."""
    return _calendar(repo, S.stamp(), year)


@router.get("/changes", response_model=SpecChangesResponse)
def changes(repo: RepoAt, first: Annotated[Day, Query(description="YYYY-MM-DD")], last: Annotated[Day, Query(description="YYYY-MM-DD, later than the first")],
            level: AtLevel = "terminal") -> SpecChangesResponse:
    """The areas whose limits differ between two days."""
    return _changes(repo, S.stamp(), first, last, level)


@router.get("/area/{id}", response_model=SpecAreaResponse)
def area(repo: RepoAt, id: Annotated[str, Path(max_length=120, description="Id of an area, or the five-digit code of a county")], on: OnDate = None,
         level: AtLevel = "terminal") -> SpecAreaResponse:
    """Every rule of one area, its year, its grade, and what the pipelines that cross its state publish."""
    return _area(repo, S.stamp(), id, on, level)


@router.post("/compatibility", response_model=SpecBlendResponse)
def compatibility(request: SpecBlendRequest, repo: RepoAt) -> SpecBlendResponse:
    """May this blend be delivered to this area on this day? Yes, no or unknown, with the rule and its source."""
    blend = S.Blend(request.type, request.rvp, request.rvp_after_ethanol, request.ethanol, request.octane, request.sulfur)
    return _check(repo, S.stamp(), request.area, blend, request.date, request.level)


@router.get("/fragmentation", response_model=SpecFragmentationResponse)
def fragmentation(repo: RepoAt, year: OfYear = None, level: AtLevel = "terminal") -> SpecFragmentationResponse:
    """How many different grades each region needs through a year, and the demand behind each one."""
    return _fragmentation(repo, S.stamp(), year, level)
