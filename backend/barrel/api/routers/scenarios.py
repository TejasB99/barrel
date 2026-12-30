"""Scenarios and reverse stress tests."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter

from ...core.taxonomy import DataClass
from ...scenario import compare as compared
from ...scenario import engine, evidence, form, results, reverse, saved, templates
from ...scenario.baseline import get_baseline, model_stamp
from ...scenario.shocks import MarketResponse, Scenario, ScenarioFocus, label_of
from ...store.repo import Repo
from ..deps import RepoAt, answer
from ..schemas import Model, Number, OtherClasses

router = APIRouter(tags=["scenarios"])


# ---------------------------------------------------------------------------
# One scenario
# ---------------------------------------------------------------------------
class ScenarioPlace(Model):
    region: str
    product: str
    region_name: str
    product_name: str


class ScenarioBaseline(Model):
    origin: str                         # date of the latest weekly stocks
    flows_through: str                  # latest monthly balance
    model: str | None
    model_version: str | None
    method: str
    usual_miss: Number                  # MMbbl, on the day of the largest gap
    usual_miss_note: str | None


class ScenarioEffect(Model):
    label: str
    volume: float                       # MMbbl in total, negative for a cut
    peak: float                         # kb/d


class ScenarioShock(Model):
    id: str
    type: str
    name: str
    label: str
    enabled: bool
    start: str
    end: str                            # last day at full size
    recovered: str                      # last day of the recovery
    regions: list[str]
    product: str | None
    effects: list[ScenarioEffect]


class ScenarioWindow(Model):
    start: str
    end: str
    days: int


class ScenarioPath(Model):
    """Stocks of one region and product, one value for each date."""

    region: str
    product: str
    unit: str
    changed: bool
    baseline: list[float]
    scenario: list[float]               # with responses
    no_response: list[float]
    low: list[Number]                   # 80% band around the scenario
    high: list[Number]
    change: list[float]                 # scenario minus baseline
    change_low: list[Number]
    change_high: list[Number]
    normal_low: list[Number]            # five earlier years
    normal_high: list[Number]
    normal: list[Number]


class ScenarioCell(Model):
    """The numbers that describe one region and product. Stocks in MMbbl, rates in kb/d."""

    region: str
    product: str
    changed: bool
    model: str | None                   # the trained model behind the baseline, if there is one
    gap: float                          # largest shortfall against baseline, or largest gain if there is no shortfall
    gap_pct: Number
    gap_date: str
    gap_low: float
    gap_high: float
    gap_level: float
    gap_baseline: float
    gap_no_response: float
    gap_no_response_date: str
    end_date: str                       # last day of the shocks
    end_change: float
    end_change_pct: Number
    end_level: float
    last_change: float                  # on the last day of the scenario
    lowest: float
    lowest_date: str
    lowest_baseline: float
    lowest_baseline_date: str
    days_below_range: int | None        # days below the five-year range
    days_below_range_baseline: int | None
    cover: Number                       # days, on the day of the largest gap
    cover_baseline: Number
    recovered: bool
    recovery_date: str | None
    lost: float                         # barrels that stocks and buyers go without, with no response
    unmet: float
    unmet_from: str | None
    unmet_no_response: float
    replacement: float                  # extra supply that would bring stocks back to baseline
    replacement_rate: float             # the same over 30 days


class ScenarioPeriod(Model):
    id: str
    label: str
    start: str
    end: str
    days: int


class ScenarioBalanceRow(Model):
    """One balance line, with one value for each period. Ids are those of the balance workbook."""

    id: str
    label: str
    side: Literal["position", "supply", "disposition"]
    sign: int
    unit: str
    note: str
    baseline: list[Number]
    scenario: list[Number]
    change: list[Number]
    recent: list[Number]                # the latest three months of a flow, oldest first, up to ``flows_through``. The baseline starts from them. Empty for other lines


class ScenarioBalance(Model):
    region: str
    product: str
    rows: list[ScenarioBalanceRow]


class ScenarioCorridor(Model):
    """A movement between two regions. Rates are averages up to the end of the shocks."""

    origin: str
    destination: str
    product: str
    baseline: float
    scenario: float
    change: float
    change_pct: Number
    volume: float                       # MMbbl over the whole scenario
    by_shock: float
    by_response: float


class ScenarioYield(Model):
    product: str
    name: str
    yield_pct: Number                   # barrels from 100 barrels of crude. Empty for a unit outage
    volume: float                       # MMbbl that refineries do not make
    rate: float                         # kb/d at full size
    modelled: bool                      # is it one of the products whose stocks the scenario follows?


class ScenarioProduction(Model):
    shock: str | None                   # empty for runs cut because crude ran short
    label: str
    region: str
    plant: str | None
    crude: float                        # MMbbl of crude not run
    crude_rate: float
    period: str | None                  # months behind the yields
    total_pct: Number
    rows: list[ScenarioYield]
    note: str


class ScenarioBuyer(Model):
    kind: Literal["own", "exports", "region"]
    region: str | None
    label: str
    baseline: float                     # kb/d
    share_pct: float
    rate: float                         # share of the loss, kb/d
    volume: float                       # MMbbl
    demand_pct: Number                  # share of the loss against that region's demand


class ScenarioDownstream(Model):
    """Who takes barrels from a region that loses production."""

    region: str
    product: str
    rate: float
    volume: float
    rows: list[ScenarioBuyer]
    note: str


class ScenarioResponse(Model):
    id: str
    type: str
    label: str
    region: str
    product: str
    partner: str | None
    enabled: bool
    suggested: bool
    spec: MarketResponse                # send this back to keep or edit the response
    delay_days: float
    ramp_days: float
    limit: float                        # kb/d. For refinery runs, crude throughput
    usual_limit: float                  # the limit without a size of the user's own
    baseline: float
    best: float                         # most helpful month in five years
    room: float
    volume: float                       # MMbbl used, on its own line
    peak: float
    product_volume: float               # MMbbl of the short product that it adds
    product_peak: float
    start: str | None
    end: str | None
    basis: str


class ScenarioOption(Model):
    """One place where extra supply could come from. Rates in kb/d."""

    type: str
    label: str
    partner: str | None
    needed: float
    baseline: float
    best: float
    room: float
    enough: bool


class ScenarioFixes(Model):
    region: str
    product: str
    volume: float
    days: int
    rate: float
    options: list[ScenarioOption]
    note: str


class ScenarioEnd(Model):
    input: str
    result: float


class ScenarioSensitivityRow(Model):
    id: str
    label: str
    low: ScenarioEnd
    high: ScenarioEnd
    swing: float


class ScenarioSensitivity(Model):
    """The result with one assumption at a time at its low and high value, largest effect first."""

    region: str
    product: str
    measure: str
    unit: str
    base: float
    rows: list[ScenarioSensitivityRow]
    left_out: int


class ScenarioOriginal(Model):
    low: float
    central: float
    high: float


class ScenarioAssumption(Model):
    id: str                             # send it back in ``overrides`` to change the value
    label: str
    group: str
    unit: str
    low: float
    central: float
    high: float
    data_class: DataClass
    basis: str
    refs: list[str]
    in_band: bool
    least: float | None                 # smallest value that makes sense, if there is one
    most: float | None
    changed: bool
    original: ScenarioOriginal | None   # after a change: BARREL's central value, and its range around the central value in use


class ScenarioBand(Model):
    level: int
    draws: int
    covers: str
    leaves_out: str
    note: str


class ScenarioAccounting(Model):
    closes: bool
    largest_error: float                # MMbbl
    largest_receipts_error: float       # kb/d
    checked: int
    at_sea: float                       # MMbbl of late imports still to come when the scenario ends
    note: str


class ScenarioOverlayCell(Model):
    region: str
    product: str
    end_change: float
    end_change_pct: Number
    end_level: float
    gap: float
    gap_pct: Number
    gap_date: str
    gap_level: float
    cover: Number
    cover_baseline: Number
    unmet: float


class ScenarioOverlayCorridor(Model):
    origin: str
    destination: str
    product: str
    baseline: float
    scenario: float
    change: float


class ScenarioOverlayLine(Model):
    id: str
    baseline: Number
    scenario: Number
    change: Number
    assumption: str | None              # the one that moves this line most. Empty if the line does not change


class ScenarioOverlayBalance(Model):
    """The balance while the shocks last, in the row ids of the balance workbook."""

    region: str
    product: str
    opening: Number
    supply: Number
    disposition: Number
    closing: Number
    lines: list[ScenarioOverlayLine]


class ScenarioOverlay(Model):
    """What the balance strip, the map, the workbook and the region panel need."""

    name: str
    start: str
    end: str
    days: int
    cells: list[ScenarioOverlayCell]
    corridors: list[ScenarioOverlayCorridor]
    balance: list[ScenarioOverlayBalance]


class ScenarioFact(Model):
    id: str
    label: str
    text: str | None                    # empty in a quick answer while the band is still to be worked out


class ScenarioReading(Model):
    """What the scenario means for one region and product."""

    region: str
    product: str
    headline: str
    sentences: list[str]
    facts: list[ScenarioFact]           # the same as the sentences, as labels with figures
    baseline: ScenarioBaseline
    fixes: ScenarioFixes | None
    sensitivity: ScenarioSensitivity


class ScenarioResult(Model):
    """``headline`` to ``baseline``, ``fixes`` and ``sensitivity`` describe ``focus``. ``readings`` holds the same for every region and product."""

    scenario: Scenario                  # with ids and dates filled in
    headline: str
    sentences: list[str]
    focus: ScenarioPlace
    largest: ScenarioPlace              # the largest shortfall, whatever the focus is
    baseline: ScenarioBaseline
    readings: list[ScenarioReading]
    dates: list[str]
    shocks: list[ScenarioShock]
    window: ScenarioWindow | None
    paths: list[ScenarioPath]
    cells: list[ScenarioCell]
    periods: list[ScenarioPeriod]
    balances: list[ScenarioBalance]
    corridors: list[ScenarioCorridor]
    production: list[ScenarioProduction]
    downstream: list[ScenarioDownstream]
    responses: list[ScenarioResponse]
    fixes: ScenarioFixes | None
    sensitivity: ScenarioSensitivity
    assumptions: list[ScenarioAssumption]
    band: ScenarioBand | None
    accounting: ScenarioAccounting
    overlay: ScenarioOverlay
    warnings: list[str]
    limits: list[str]
    data_class: DataClass
    other_classes: OtherClasses = {"baseline": DataClass.FORECAST, "gap_baseline": DataClass.FORECAST, "lowest_baseline": DataClass.FORECAST, "cover_baseline": DataClass.FORECAST, "usual_miss": DataClass.DERIVED, "normal": DataClass.DERIVED, "normal_low": DataClass.DERIVED, "normal_high": DataClass.DERIVED, "recent": DataClass.DERIVED}  # the path without the shocks, and earlier years


@router.post("/scenario/run")
def run_scenario(repo: RepoAt, scenario: Scenario, quick: bool = False) -> ScenarioResult:
    """Run a scenario: stocks, balances, movements, assumptions and what would fix it.

    ``quick`` leaves out the 80% band and the ranking of assumptions, which take most of the time. ``band`` is then empty.
    Every other figure is the same, so the screen can show it at once and ask for the rest.
    """
    return _run(repo, scenario.model_dump_json(), model_stamp(), quick)


@answer(32)
def _run(repo: Repo, request: str, models: tuple[str, ...], quick: bool) -> ScenarioResult:
    run = engine.central(repo, Scenario.model_validate_json(request))
    return ScenarioResult(**results.build(repo, run if quick else engine.with_bands(run)))


# ---------------------------------------------------------------------------
# Templates and the form
# ---------------------------------------------------------------------------
class ScenarioTemplate(Model):
    id: str
    name: str
    about: str
    size: str                           # where the size comes from
    compare: bool                       # send the scenarios to /scenario/compare
    available: bool
    reason: str | None
    scenarios: list[Scenario]


class ScenarioTemplates(Model):
    origin: str
    templates: list[ScenarioTemplate]
    data_class: DataClass = DataClass.SCENARIO


@router.get("/scenario/templates")
def scenario_templates(repo: RepoAt) -> ScenarioTemplates:
    """Ready-made scenarios, with dates for the current data."""
    return _templates(repo, model_stamp(), evidence.has_process_model())


@answer(32)
def _templates(repo: Repo, models: tuple[str, ...], process: bool) -> ScenarioTemplates:
    return ScenarioTemplates(origin=f"{get_baseline(repo).origin:%Y-%m-%d}", templates=[
        ScenarioTemplate(id=t.id, name=t.name, about=t.about, size=t.size, compare=len(t.scenarios) > 1, available=t.reason is None, reason=t.reason, scenarios=t.scenarios) for t in templates.templates(repo)])


class ScenarioChoice(Model):
    id: str
    label: str


class ScenarioField(Model):
    """One input. ``pct_low`` and ``pct_high`` apply when the unit of the size is a percentage."""

    name: str
    title: str
    about: str | None
    kind: Literal["number", "whole number", "choice", "date", "switch", "text", "refinery", "refineries", "list"]
    optional: bool
    default: bool | float | str | None
    unit: str | None
    low: Number
    high: Number
    pct_low: Number
    pct_high: Number
    choices: list[ScenarioChoice]


class ScenarioShockType(Model):
    type: str
    name: str
    about: str
    available: bool
    reason: str | None
    fields: list[ScenarioField]


class ScenarioResponseType(Model):
    type: str
    name: str
    delay: list[float]                  # low, usual and high, in days
    ramp: list[float]
    basis: str


class ReverseQuestionType(Model):
    id: str
    name: str
    about: str
    target: str                         # the usual target
    days: int                           # the usual length
    adds: bool                          # does the change add barrels?


class ReverseTargetType(Model):
    id: str
    name: str
    about: str
    unit: str | None                    # a target with a unit needs a value
    low: Number
    high: Number
    default: Number


class ScenarioFlows(Model):
    """Baseline stocks in MMbbl and flows in kb/d for one region and product."""

    region: str
    product: str
    stocks: float
    production: float
    imports: float
    exports: float
    receipts: float
    shipments: float
    demand: float                       # for crude, refinery runs
    cover: Number
    lowest_on_record: float
    data_class: DataClass = DataClass.FORECAST
    other_classes: OtherClasses = {"lowest_on_record": DataClass.DERIVED}


class ScenarioRoute(Model):
    origin: str
    destination: str
    product: str
    rate: float                         # kb/d in the baseline
    pipeline: float                     # share of each mode, %
    marine: float
    rail: float
    data_class: DataClass = DataClass.FORECAST
    other_classes: OtherClasses = {"pipeline": DataClass.DERIVED, "marine": DataClass.DERIVED, "rail": DataClass.DERIVED}


class ScenarioOptions(Model):
    origin: str
    first_start: str
    last_day: str
    default_start: str
    starts: dict[str, str]              # first days of the shocks that have one by the calendar
    horizon: ScenarioField
    draws: ScenarioField
    share: ScenarioField                # the switch that passes lost refinery output on to buyers
    refining: list[str]                 # the types of shock that it applies to
    max_shocks: int
    refineries: bool                    # can the user choose a refinery?
    shocks: list[ScenarioShockType]
    responses: list[ScenarioResponseType]
    response_fields: list[ScenarioField]
    questions: list[ReverseQuestionType]
    targets: list[ReverseTargetType]
    question_fields: list[ScenarioField]
    utilization: dict[str, float]       # percent, over the latest four weeks: used where a shock names none
    flows: list[ScenarioFlows]
    corridors: list[ScenarioRoute]
    note: str
    data_class: DataClass = DataClass.SCENARIO  # of the limits and the usual sizes of your inputs
    other_classes: OtherClasses = {"utilization": DataClass.DERIVED}


@router.get("/scenario/options")
def scenario_options(repo: RepoAt) -> ScenarioOptions:
    """Every input a scenario or reverse test can have, with its limits, and the baseline flows beside them."""
    return _options(repo, model_stamp())


@answer(32)
def _options(repo: Repo, models: tuple[str, ...]) -> ScenarioOptions:
    return ScenarioOptions(**form.options(repo))


# ---------------------------------------------------------------------------
# Comparing scenarios
# ---------------------------------------------------------------------------
class ScenarioCompareRequest(Model):
    scenarios: list[Scenario]           # two to four
    focus: ScenarioFocus | None = None


class ScenarioComparedBaseline(Model):
    region: str
    product: str
    values: list[float]


class ScenarioComparedPath(Model):
    region: str
    product: str
    scenario: list[float]
    no_response: list[float]


class ScenarioCompared(Model):
    letter: str                         # A to D
    name: str
    shocks: list[str]
    headline: str
    window: ScenarioWindow | None
    responses: int
    scenario: Scenario
    cells: list[ScenarioCell]
    paths: list[ScenarioComparedPath]
    closes: bool
    largest_error: float
    warnings: list[str]


class ScenarioComparedRow(Model):
    """One measure for the chosen region and product, with a value for each scenario."""

    id: str
    label: str
    unit: str
    kind: Literal["number", "date"]
    numbers: list[Number]
    dates: list[str | None]


class ScenarioComparedProduct(Model):
    product: str
    name: str
    unit: str
    values: list[float]                 # not made in each scenario. Negative means that refineries make more


class ScenarioComparison(Model):
    focus: ScenarioPlace
    origin: str
    dates: list[str]
    baseline: list[ScenarioComparedBaseline]
    scenarios: list[ScenarioCompared]
    table: list[ScenarioComparedRow]
    production: list[ScenarioComparedProduct]
    sentences: list[str]
    note: str
    data_class: DataClass
    other_classes: OtherClasses = {"baseline": DataClass.FORECAST, "gap_baseline": DataClass.FORECAST, "lowest_baseline": DataClass.FORECAST, "cover_baseline": DataClass.FORECAST}


@router.post("/scenario/compare")
def compare_scenarios(repo: RepoAt, request: ScenarioCompareRequest) -> ScenarioComparison:
    """Two to four scenarios on the same dates, with one table and every path that changes."""
    return _compare(repo, request.model_dump_json(), model_stamp())


@answer(32)
def _compare(repo: Repo, request: str, models: tuple[str, ...]) -> ScenarioComparison:
    asked = ScenarioCompareRequest.model_validate_json(request)
    return ScenarioComparison(**compared.compare(repo, asked.scenarios, asked.focus))


# ---------------------------------------------------------------------------
# Reverse stress tests
# ---------------------------------------------------------------------------
class ReverseAnswer(Model):
    label: str
    value: Number                       # empty if no change is large enough
    unit: str
    low: float                          # 80% range from the baseline's past errors
    high: float
    baseline: Number                    # imports before the change, for the import rate
    change: Number                      # the size of the change itself
    volume: Number                      # MMbbl over the whole change
    data_class: DataClass
    other_classes: OtherClasses = {"baseline": DataClass.FORECAST}


class ReverseTiming(Model):
    start: str
    end: str
    days: int
    counts_from: str                    # days on which the target counts
    counts_to: str
    note: str


class ReverseDeciding(Model):
    """The day that decides the answer. Stocks in MMbbl, before the change."""

    date: str
    stocks: float
    target: float
    days: float


class ReverseLine(Model):
    words: str
    numbers: str


class ReverseTerm(Model):
    label: str
    value: float
    unit: str


class ReverseEquation(Model):
    lines: list[ReverseLine]
    terms: list[ReverseTerm]
    explanation: str


class ReverseHelper(Model):
    label: str
    short: str                          # in few words, for a line about this market
    volume: float                       # MMbbl
    peak: float                         # kb/d


class ReverseHelped(Model):
    """The same question if the market responds."""

    value: Number                       # empty if stocks stay above the target at every size tested
    tested: float
    level: float
    date: str
    agrees: bool
    responses: list[ReverseHelper]
    scenario: Scenario


class ReverseComparison(Model):
    label: str
    value: float
    unit: str
    share_pct: float
    note: str


class ReverseLimit(Model):
    limit: float
    within: bool
    level: float
    target: float
    date: str
    note: str


class ReverseRange(Model):
    level: int
    draws: int
    already_pct: float                  # share of past cases that reach the target with no change
    covers: str
    leaves_out: str
    data_class: DataClass = DataClass.DERIVED


class ReverseCurve(Model):
    x: str
    y: str
    unit: str
    days: list[int]
    dates: list[str]
    values: list[float]
    note: str


class ReversePaths(Model):
    unit: str
    dates: list[str]
    start: list[Number]                 # the baseline, or the starting scenario with no response
    result: list[Number]
    with_responses: list[Number] | None
    target: list[Number]                # only on the days that count
    low: list[Number]
    high: list[Number]


class ReverseCheck(Model):
    """The answer run forwards through the scenario engine."""

    level: float
    target: float
    date: str
    miss: float                         # MMbbl
    tolerance: float
    agrees: bool
    unmet: float
    closes: bool
    largest_error: float


class ReverseResult(Model):
    question: str
    title: str
    status: Literal["solved", "already", "out_of_reach"]
    method: Literal["equation", "search"]
    region: str
    product: str
    target: str
    target_name: str
    starting_point: str
    headline: str
    sentences: list[str]
    facts: list[ScenarioFact]           # the same as the sentences, as labels with figures. The band stands with the answer
    answer: ReverseAnswer
    timing: ReverseTiming
    deciding: ReverseDeciding
    equation: ReverseEquation
    with_responses: ReverseHelped | None
    comparisons: list[ReverseComparison]
    options: list[ScenarioOption]
    limit: ReverseLimit | None
    range: ReverseRange
    sensitivity: ScenarioSensitivity
    curve: ReverseCurve
    paths: ReversePaths
    assumptions: list[ScenarioAssumption]
    scenario: Scenario | None           # the answer as a scenario, to open in the laboratory
    check: ReverseCheck | None
    warnings: list[str]
    limits: list[str]
    data_class: DataClass


@router.post("/scenario/reverse")
def reverse_test(repo: RepoAt, question: reverse.ReverseQuestion) -> ReverseResult:
    """Work back from an outcome to the size of the change that causes it."""
    return _reverse(repo, question.model_dump_json(), model_stamp())


@answer(16)
def _reverse(repo: Repo, request: str, models: tuple[str, ...]) -> ReverseResult:
    return ReverseResult(**reverse.solve(repo, reverse.ReverseQuestion.model_validate_json(request)))


# ---------------------------------------------------------------------------
# Saved scenarios
# ---------------------------------------------------------------------------
class ScenarioSavedRow(Model):
    id: str
    name: str
    created: str
    updated: str
    stocks_to: str                      # date of the latest stocks when it was saved
    shocks: list[str]
    start: str | None                   # first shock. Empty if it always starts two weeks after the latest stocks
    horizon_days: int
    past: bool                          # does it start before the latest stocks?


class ScenarioSavedList(Model):
    items: list[ScenarioSavedRow]
    problems: list[str]
    most: int


class ScenarioSaved(Model):
    id: str
    name: str
    created: str
    updated: str
    stocks_to: str
    scenario: Scenario
    moved: Scenario | None              # the same scenario on other dates, if its own do not fit the stocks known now
    note: str | None
    data_class: DataClass = DataClass.SCENARIO


class ScenarioDeleted(Model):
    id: str
    name: str | None


@router.get("/scenario/saved")
def saved_scenarios(repo: RepoAt) -> ScenarioSavedList:
    """Every saved scenario, latest change first."""
    items, problems = saved.everything()
    first = f"{get_baseline(repo).dates[1]:%Y-%m-%d}"
    rows = []
    for x in items:
        start = min((f"{s.start:%Y-%m-%d}" for s in x.scenario.shocks if s.start), default=None)
        rows.append(ScenarioSavedRow(id=x.id, name=x.scenario.name, created=x.created, updated=x.updated, stocks_to=x.stocks_to, shocks=[label_of(repo, s, x.scenario.overrides) for s in x.scenario.shocks], start=start,
                                     horizon_days=x.scenario.horizon_days, past=start is not None and start < first))
    return ScenarioSavedList(items=rows, problems=problems, most=saved.MAX_SAVED)


@router.post("/scenario/saved")
def save_scenario(repo: RepoAt, scenario: Scenario) -> ScenarioSaved:
    """Save a new scenario under its own name."""
    return _saved(repo, saved.create(scenario, get_baseline(repo)))


@router.get("/scenario/saved/{id}")
def open_scenario(repo: RepoAt, id: str) -> ScenarioSaved:
    """One saved scenario. If it now starts in the past, the answer also holds it on later dates."""
    return _saved(repo, saved.get(id))


@router.put("/scenario/saved/{id}")
def update_scenario(repo: RepoAt, id: str, scenario: Scenario) -> ScenarioSaved:
    """Replace a saved scenario. A new name renames it."""
    return _saved(repo, saved.update(id, scenario, get_baseline(repo)))


@router.delete("/scenario/saved/{id}")
def delete_scenario(id: str) -> ScenarioDeleted:
    """Delete a saved scenario."""
    try:
        name = saved.get(id).scenario.name
    except ValueError:                  # a damaged file can still be deleted
        name = None
    saved.delete(id)
    return ScenarioDeleted(id=id, name=name)


def _saved(repo: Repo, x: saved.Saved) -> ScenarioSaved:
    later = saved.moved(x.scenario, get_baseline(repo), x.stocks_to)
    return ScenarioSaved(id=x.id, name=x.scenario.name, created=x.created, updated=x.updated, stocks_to=x.stocks_to, scenario=x.scenario, moved=later[0] if later else None, note=later[1] if later else None)
