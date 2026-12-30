"""The marginal barrel, and the least-cost network of movements and imports."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import Field

from ...analytics import flow_data as D
from ...analytics import pricing as P
from ...analytics.price_import import PREFIX, UserPrices
from ...config import get_settings
from ...core.taxonomy import DataClass
from ...core.units import convert_price
from ...scenario import logistics as L
from ...scenario import marginal as G
from ...scenario import network_lp as M
from ...scenario import network_report as R
from ...scenario import specification
from ...store.repo import Repo
from ..deps import ProductId, RepoAt, answer
from ..schemas import Model, Number, OtherClasses, Quantity

router = APIRouter(tags=["network"])        # two topics in one file, so each path is written out in full


def own_prices() -> UserPrices:
    """The prices the user imported."""
    return UserPrices(get_settings().user_dir / "prices")


# ---------------------------------------------------------------------------
# Shared by both
# ---------------------------------------------------------------------------
class ReferenceSource(Model):
    """A public document behind a cost, a capacity or a travel time."""

    id: str
    publisher: str
    title: str
    url: str | None
    date: str | None


class TripCostLine(Model):
    """One line of a cost build-up in $/bbl. ``value`` is empty where no public figure exists, which is not the same as zero."""

    id: str
    part: str
    label: str
    value: Number
    low: Number
    high: Number
    unit: str
    data_class: DataClass
    basis: str
    how: str
    as_of: str | None
    source_ids: list[str]
    usual: Number = None            # BARREL's own figure, where the user replaced it


# ---------------------------------------------------------------------------
# The network: request
# ---------------------------------------------------------------------------
class NetworkEdit(Model):
    """Your own figures for one movement. Leave a field out to keep BARREL's."""

    id: str = Field(max_length=100, description="Id of a movement, or imports>P1 for all imports of a region together")
    cost: float | None = Field(None, description="$/bbl for the whole trip, without fuel credits and the price at the origin")
    limit: float | None = Field(None, description="kb/d")
    minimum: float | None = Field(None, description="kb/d")


class NetworkDemandChange(Model):
    region: str = Field(max_length=5)
    change_kbd: float


class NetworkPriceInput(Model):
    """Your price for a barrel at one place: a region, or an origin of imports."""

    place: str = Field(max_length=60, description="Id of a region, or of a part of the world such as TR:Northwest Europe")
    value: float
    unit: Literal["$/bbl", "$/gal", "c/gal"] = "$/bbl"


class NetworkRequest(Model):
    product: str = "DISTILLATE"
    month: str | None = Field(None, max_length=10, description="YYYY-MM. Leave out for the latest month.")
    cost_case: Literal["low", "mid", "high"] = "mid"
    demand: list[NetworkDemandChange] = Field(default_factory=list, max_length=5)
    edits: list[NetworkEdit] = Field(default_factory=list, max_length=200)
    prices: list[NetworkPriceInput] = Field(default_factory=list, max_length=30)
    fuel_credits: float | None = Field(None, description="$/bbl of renewable fuel credits on an import. Leave out for the hypothetical example.")
    keep_two_way: bool = Field(True, description="Keep barrels that crossed a border in both directions")
    committed_pct: float = Field(0.0, description="Share of every actual movement that cannot change")
    stocks_cost: float | None = Field(None, description="$/bbl to change stocks")
    exports_cost: float | None = Field(None, description="$/bbl to change exports")
    output_cost: float | None = Field(None, description="$/bbl to change refinery output")
    unmet_cost: float | None = Field(None, description="Penalty in $/bbl for demand that is not met")


# ---------------------------------------------------------------------------
# The network: response
# ---------------------------------------------------------------------------
class NetworkPlace(Model):
    id: str
    name: str
    lat: Number
    lon: Number


class NetworkCapacity(Model):
    """A public capacity for all products together, and the room it leaves for this product."""

    value: float
    unit: str
    data_class: DataClass
    as_of: str
    how: str
    source_ids: list[str]
    highest_together: float
    highest_month: str
    others: float
    room: float
    other_classes: OtherClasses = {"highest_together": DataClass.DERIVED, "others": DataClass.DERIVED, "room": DataClass.DERIVED}


class NetworkMarket(Model):
    """What the published prices said about a trip. For a move between two regions: the price gap and what it left after the cost.
    For an import: the price at the origin below which the cargo paid."""

    gap: Quantity | None
    margin: Quantity | None
    buy_below: Quantity | None
    buy_below_gulf: Quantity | None
    text: str


class NetworkUsual(Model):
    """BARREL's own figures for a movement, where the user replaced them."""

    cost: Number                    # $/bbl for the trip
    limit: Number                   # kb/d
    minimum: Number


class NetworkFlow(Model):
    """One corridor by one mode, or imports from one part of the world, before the model runs."""

    id: str
    kind: Literal["domestic", "import"]
    name: str
    origin: NetworkPlace
    destination: NetworkPlace
    mode: str
    mode_name: str
    trip: str
    about: str
    actual: Quantity
    average_12m: Quantity
    highest: Quantity
    capacity: NetworkCapacity | None
    limit: Quantity
    limit_basis: Literal["highest", "capacity", "yours", "what_if"]
    limit_text: str
    minimum: Quantity
    minimum_text: str
    cost: Quantity                  # what the model pays: the trip, and for a foreign barrel also fuel credits and its price against the Gulf Coast
    trip_cost: Number
    market: NetworkMarket | None
    cost_low: Number
    cost_mid: Number
    cost_high: Number
    cost_case: str
    usual: NetworkUsual
    lines: list[TripCostLine]
    days: Number
    days_low: Number
    days_high: Number


class NetworkFlowResult(NetworkFlow):
    """The same movement in the cheapest pattern."""

    optimised: Quantity
    change: Quantity
    cost_actual: Number             # $ million in the month
    cost_optimised: Number
    used_pct: Number                # share of the limit in use
    binding: Literal["limit", "minimum"] | None
    worth: Quantity | None          # what one more barrel of room, or one barrel less of the minimum, would save
    too_dear_by: Quantity | None    # how much cheaper the barrel or the trip must be before the model uses it
    why: str


class NetworkLever(Model):
    """What it costs the model to change something other than a movement."""

    id: Literal["stocks", "exports", "output", "unmet"]
    label: str
    cost: Quantity
    reason: str
    usual: Number                   # BARREL's own figure, where the user replaced it


class NetworkStartPrice(Model):
    """The price a barrel starts from at one place: published, hypothetical or your own."""

    id: str
    name: str
    kind: Literal["region", "origin"]
    price: Quantity
    basis: str
    versus_gulf: float
    usual: Number                   # the price that the user's own replaced
    data_class: DataClass           # of the gap to the Gulf Coast: derived only where the price was published


class NetworkRule(Model):
    id: str
    name: str
    kind: Literal["imports", "two_way"]
    limit: Quantity
    text: str


class NetworkHeld(Model):
    id: str
    name: str
    volume: Quantity
    reason: str


class NetworkHeader(Model):
    product: str
    product_name: str
    period: str
    month: str
    days: int
    released_at: str
    release_basis: str
    cargo_value: Quantity
    costs_as_of: str
    prices: list[NetworkStartPrice]
    fuel_credits: TripCostLine | None
    levers: list[NetworkLever]
    rules: list[NetworkRule]
    held: list[NetworkHeld]
    missing_costs: list[str]
    notes: list[str]
    method: list[str]
    limitations: list[str]
    sources: list[ReferenceSource]
    data_class: DataClass = DataClass.SCENARIO  # costs, limits and results rest on assumptions


class NetworkAssumptions(NetworkHeader):
    first_month: str
    last_month: str
    flows: list[NetworkFlow]


class NetworkTotals(Model):
    actual: Quantity
    optimised: Quantity
    saving: Quantity | None
    saving_pct: Number
    trips: Quantity
    last_resort: Quantity
    actual_per_bbl: Quantity
    optimised_per_bbl: Quantity
    actual_volume: Quantity
    optimised_volume: Quantity
    demand_cost: Quantity | None    # what your change in demand adds, for the month and for each barrel
    demand_per_bbl: Quantity | None


class NetworkChange(Model):
    kind: str
    label: str
    volume: Quantity
    cost: Quantity


class NetworkOneMore(Model):
    """What one more barrel in the region would save. A model result, not a market price."""

    value: Quantity
    one_less: Quantity
    versus_gulf: Quantity
    market_gap: Quantity | None
    confirmed: bool
    text: str


class NetworkOption(Model):
    """One way to bring the next barrel to a region."""

    id: str
    name: str
    delivered: float                # $/bbl by the time it arrives, with the origin's own shadow price
    trip: float
    room: float                     # kb/d left
    in_use: bool
    is_change: bool


class NetworkRegion(NetworkPlace):
    demand: Quantity
    demand_added: Quantity | None
    output: Quantity
    other_supply: Quantity
    exports: Quantity
    imports: Quantity
    receipts: Quantity
    stock_change: Quantity
    stocks_end: Quantity
    stocks_minimum: Quantity        # the lowest level the model may leave behind
    imports_actual: Number          # the part the model may change, kb/d
    imports_optimised: Number
    receipts_actual: Number
    receipts_optimised: Number
    unmet: Quantity
    changes: list[NetworkChange]
    one_more: NetworkOneMore
    options: list[NetworkOption]
    other_classes: OtherClasses = {"imports_actual": DataClass.DERIVED, "receipts_actual": DataClass.DERIVED}


class NetworkBinding(Model):
    id: str
    name: str
    kind: Literal["limit", "minimum", "together", "both_ways"]
    volume: Quantity
    worth: Quantity
    text: str


class NetworkReason(Model):
    id: str
    title: str
    text: str
    amount: Quantity | None
    part_of_gap: bool               # the amounts marked true add up to the saving


class NetworkCaseValue(Model):
    region: str
    name: str
    value: Number


class NetworkCase(Model):
    """The answer with one assumption moved."""

    id: str
    label: str
    cost: Quantity
    change: Quantity
    trips: Number
    last_resort: Number
    unmet: Quantity
    saving: Quantity | None
    one_more: list[NetworkCaseValue]
    text: str


class NetworkCheck(Model):
    id: str
    name: str
    passed: bool | None
    value: Number
    unit: str
    text: str


class NetworkResult(NetworkHeader):
    headline: str
    statement: str
    totals: NetworkTotals
    flows: list[NetworkFlowResult]
    regions: list[NetworkRegion]
    binding: list[NetworkBinding]
    reasons: list[NetworkReason]
    sensitivity: list[NetworkCase]
    shadow_note: str
    checks: list[NetworkCheck]
    verified: bool
    solve_ms: float


# ---------------------------------------------------------------------------
# The marginal barrel: request
# ---------------------------------------------------------------------------
class MarginalPriceInput(Model):
    """Your price for one origin: a number, the id of a price you imported, or ``example`` to accept the hypothetical price."""

    place: str = Field(max_length=60)
    value: float | None = None
    unit: Literal["$/bbl", "$/gal", "c/gal"] = "$/bbl"
    price_id: str | None = Field(None, max_length=200)
    example: bool = False


class MarginalEdit(Model):
    option: str = Field(max_length=200, description="Id of the option")
    line: str = Field(max_length=30, description="Id of a cost line, transit_days or available_kb")
    value: float


class MarginalWait(Model):
    mode: Literal["pipeline", "marine", "rail", "truck"]
    days: float


class MarginalRequest(Model):
    destination: str = Field("new_york_harbor", max_length=60)
    grade: str = Field("ULSD", max_length=30)
    volume_kb: float = Field(G.VOLUME_KB, description="Thousand barrels")
    window_days: int = Field(G.WINDOW_DAYS, description="Days over which you lift the volume")
    order_date: date | None = None
    needed_by: date | None = None
    modes: list[Literal["pipeline", "marine", "rail", "truck"]] = Field(default_factory=list, max_length=4)
    rvp_psi: float | None = Field(None, gt=0, le=20, description="Vapor pressure of the gasoline, for the specification check")
    prices: list[MarginalPriceInput] = Field(default_factory=list, max_length=40)
    edits: list[MarginalEdit] = Field(default_factory=list, max_length=200)
    waits: list[MarginalWait] = Field(default_factory=list, max_length=4)


# ---------------------------------------------------------------------------
# The marginal barrel: response
# ---------------------------------------------------------------------------
class MarginalPoint(Model):
    id: str
    name: str
    lat: float
    lon: float


class MarginalPlace(MarginalPoint):
    region: str
    region_name: str


class MarginalGrade(Model):
    id: str
    name: str
    note: str


class MarginalPart(Model):
    part: str
    label: str
    value: float


class MarginalTiming(Model):
    status: Literal["in_time", "at_risk", "late", "unknown"]
    load: str | None
    arrive_early: str | None
    arrive: str | None
    arrive_late: str | None
    order_by: str | None
    lead_days: Number
    travel_days: Number
    unload_days: Number
    spare_days: int | None
    text: str
    usual_lead_days: Number = None      # BARREL's own figures, where the user replaced them
    usual_travel_days: Number = None


class MarginalVolume(Model):
    """How much more this corridor has carried before. History, not an offer."""

    status: Literal["fits", "part", "none", "unknown"]
    spare: Quantity
    covers_pct: Number
    now: Quantity
    average_12m: Quantity
    highest: Quantity
    text: str
    usual: Number = None                # thousand barrels that history supports, where the user typed another volume


class MarginalSpecification(Model):
    status: Literal["passed", "failed", "not_checked"]
    text: str
    rule: str | None
    date: str | None
    sources: list[ReferenceSource]          # the documents behind the rule


class MarginalConfidence(Model):
    level: Literal["high", "medium", "low"]
    reasons: list[str]


class MarginalPriceMove(Model):
    days: int
    low: float
    middle: float
    high: float
    unit: str
    data_class: DataClass
    text: str


class MarginalExample(Model):
    """What an option would cost at a hypothetical price, for an origin without a public one. Never part of the ranking."""

    price: Quantity
    landed: Quantity
    landed_low: Number
    landed_high: Number
    to_best: Quantity
    text: str


class MarginalOption(Model):
    """One way to get the barrel."""

    id: str
    source: str
    source_id: str
    source_region: str
    kind: Literal["domestic", "import"]
    route: str
    mode: str
    mode_name: str
    path: list[MarginalPoint]
    ends_note: str | None
    rank: int | None
    problems: list[str]
    origin_price: Quantity
    landed: Quantity
    landed_low: Number
    landed_high: Number
    landed_cents: Number            # c/gal
    trip: Quantity
    trip_low: Number
    trip_high: Number
    lines: list[TripCostLine]
    parts: list[MarginalPart]
    versus_local: Quantity
    to_best: Quantity | None
    buy_below: Quantity | None
    buy_below_gulf: Quantity | None
    what_changes: str
    timing: MarginalTiming
    volume: MarginalVolume
    specification: MarginalSpecification
    confidence: MarginalConfidence
    price_move: MarginalPriceMove | None
    conditions: list[str]
    example: MarginalExample | None


class MarginalStep(Model):
    option: str
    source: str
    route: str
    volume_kb: float
    covered_kb: float
    landed: float
    unchecked: bool


class MarginalStack(Model):
    """One step of the supply curve."""

    option: str
    source: str
    route: str
    from_kb: float
    volume_kb: Number               # thousand barrels that history supports, or empty where nobody knows
    landed: float


class MarginalSupply(Model):
    """The volume filled from the cheapest option up. The last step is the marginal barrel."""

    steps: list[MarginalStep]
    stack: list[MarginalStack]      # every usable option, whether or not the need takes it
    covered_kb: float
    short_kb: float
    marginal_option: str | None
    marginal_cost: Quantity
    average_cost: Quantity
    text: str


class MarginalCase(Model):
    id: str
    label: str
    option: str | None
    name: str | None
    landed: Quantity
    changes_winner: bool
    hypothetical: bool              # the winner's price at the origin is an example
    text: str


class MarginalUncovered(Model):
    name: str
    average_12m: Quantity
    reason: str


class MarginalLocal(Model):
    """The published price at or near the destination."""

    price: Quantity
    cents: Number
    is_here: bool
    best_less_local: Quantity
    buying_here_is_cheaper: bool | None
    text: str
    data_class: DataClass           # of ``cents``, the same as that of the price


class MarginalMode(Model):
    """A way of transport, and how many trips to this destination use it. The count does not change when the user leaves some ways out."""

    mode: Literal["pipeline", "marine", "rail", "truck"]
    name: str
    trips: int


class MarginalResult(Model):
    destination: MarginalPlace
    product: str
    product_name: str
    grade: MarginalGrade
    volume_kb: float
    window_days: int
    rate_kbd: float
    order_date: str
    needed_by: str
    headline: str
    answer: str                     # the headline is this answer, followed by the caveats
    caveats: list[str]
    statement: str
    local: MarginalLocal | None
    options: list[MarginalOption]
    needs_price: list[MarginalOption]
    supply: MarginalSupply
    sensitivity: list[MarginalCase]
    not_covered: list[MarginalUncovered]
    modes: list[MarginalMode]
    flows_month: str
    prices_as_of: str | None
    costs_as_of: str
    notes: list[str]
    method: list[str]
    limitations: list[str]
    sources: list[ReferenceSource]
    data_class: DataClass = DataClass.SCENARIO


class MarginalDestination(MarginalPlace):
    products: list[str]
    trips: int
    has_price: bool


class MarginalProductChoice(Model):
    id: str
    name: str
    grades: list[MarginalGrade]


class MarginalOriginPrice(Quantity):
    grade: str


class MarginalOrigin(Model):
    id: str
    name: str
    region_name: str
    prices: list[MarginalOriginPrice]


class MarginalWaitRange(Model):
    mode: str
    mode_name: str
    low: float
    mid: float
    high: float
    unit: str
    data_class: DataClass
    how: str


class MarginalEditable(Model):
    id: str
    part: str
    label: str


class MarginalDefaults(Model):
    destination: str
    grade: str
    volume_kb: float
    window_days: int
    order_date: str
    needed_by: str
    data_class: DataClass = DataClass.SCENARIO


class MarginalCatalogue(Model):
    """Everything the screen needs to build its inputs."""

    destinations: list[MarginalDestination]
    products: list[MarginalProductChoice]
    origins: list[MarginalOrigin]
    waits: list[MarginalWaitRange]
    unload_note: str
    editable: list[MarginalEditable]
    defaults: MarginalDefaults
    waiver_end: str | None
    prices_as_of: str | None
    costs_as_of: str
    statement: str
    method: list[str]
    limitations: list[str]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
# The answers are large, so only a few of each stay in memory, as the text that is sent. The assistant asks inside the process, and
# its reader (``assistant/endpoints.py``) turns that text back into the model.
@answer(16)
def _assumptions(repo: Repo, product: str, month: str | None, costs: int) -> NetworkAssumptions:
    M.prepare_solver()      # the next question is usually "what is the cheapest pattern?"
    specification.prepare(repo)         # the server asks for this page when it starts, so the first gasoline barrel finds the rules loaded
    return NetworkAssumptions(**R.assumptions(repo, product, month))


@router.get("/network/assumptions", response_model=NetworkAssumptions)
def network_assumptions(repo: RepoAt, product: ProductId, month: Annotated[str | None, Query(max_length=10, description="YYYY-MM. Leave out for the latest month.")] = None) -> NetworkAssumptions:
    """Every cost, limit and rule the least-cost network starts from, with its source."""
    return _assumptions(repo, product, month, L.book().stamp)


@answer(16)
def _optimise(repo: Repo, product: str, month: str | None, settings: M.Settings, costs: int) -> NetworkResult:
    return NetworkResult(**R.optimise(repo, product, month, settings))


@router.post("/network/optimize", response_model=NetworkResult)
def network_optimize(repo: RepoAt, ask: NetworkRequest) -> NetworkResult:
    """The cheapest pattern of movements and imports for one month, beside what happened."""
    if ask.product not in D.PRODUCTS:
        raise LookupError(f"Unknown product: {ask.product}.")
    settings = M.Settings(case=ask.cost_case, demand=tuple((d.region, d.change_kbd) for d in ask.demand if d.change_kbd), keep_two_way=ask.keep_two_way, committed_pct=ask.committed_pct,
                          edits=tuple(M.Edit(e.id, e.cost, e.limit, e.minimum) for e in ask.edits), stocks=ask.stocks_cost, exports=ask.exports_cost, output=ask.output_cost, unmet=ask.unmet_cost,
                          prices=tuple((p.place, convert_price(p.value, p.unit, "$/bbl")) for p in ask.prices), credits=ask.fuel_credits)
    return _optimise(repo, ask.product, ask.month, settings, L.book().stamp)


@answer(8)
def _options(repo: Repo, today: date, costs: int) -> MarginalCatalogue:
    return MarginalCatalogue(**G.catalogue(repo))


@router.get("/marginal/options", response_model=MarginalCatalogue)
def marginal_options(repo: RepoAt) -> MarginalCatalogue:
    """Destinations, grades and origins to choose from, and which of them have a public price."""
    return _options(repo, date.today(), L.book().stamp)


@answer(32)
def _run(repo: Repo, need: G.Need, costs: int) -> MarginalResult:
    out = MarginalResult(**G.run(repo, need))
    M.prepare_solver()      # the network is the next tab. Its solver takes seconds to load, so that starts when this answer is ready and not before
    return out


@router.post("/marginal/run", response_model=MarginalResult)
def marginal_run(repo: RepoAt, ask: MarginalRequest, mine: Annotated[UserPrices, Depends(own_prices)]) -> MarginalResult:
    """Every source for one need, ranked by landed cost where a price exists. A worked example, not a quote."""
    need = G.Need(destination=ask.destination, grade=ask.grade, volume_kb=ask.volume_kb, window_days=ask.window_days, order_date=ask.order_date, needed_by=ask.needed_by, modes=tuple(ask.modes),
                  rvp_psi=ask.rvp_psi, prices=tuple(_own_price(repo, mine, p, ask.grade) for p in ask.prices), edits=tuple(G.LineEdit(e.option, e.line, e.value) for e in ask.edits),
                  waits=tuple((w.mode, w.days) for w in ask.waits))
    G.check_need(L.book(), need)
    return _run(repo, G.settle(repo, need), L.book().stamp)


def _own_price(repo: Repo, mine: UserPrices, p: MarginalPriceInput, grade: str) -> G.OwnPrice:
    """The number typed, the last value of a series that the user picked for this origin, or BARREL's hypothetical price."""
    if p.example:
        return G.OwnPrice(p.place, example=True)
    if p.price_id is None:
        if p.value is None:
            raise ValueError(f"Enter a price for {p.place}, or choose one of your imported prices.")
        return G.OwnPrice(p.place, convert_price(p.value, p.unit, "$/bbl"))
    if p.price_id.startswith(PREFIX):
        name, values = f"Your price: {mine.info(p.price_id).name}", mine.read(p.price_id, "$/bbl", repo.as_of)
    elif p.price_id in P.PRICES:
        d, wanted = P.PRICES[p.price_id], G.GRADES.get(grade)
        if wanted and L.FAMILY.get(d.product) != wanted.product:
            raise ValueError(f"{d.name} is not a price for {wanted.short}. Choose a price for the same product, or type your own.")
        name, values = f"You chose {d.name}", P.price(repo, p.price_id, "$/bbl")
    else:
        raise LookupError(f"There is no price called {p.price_id}.")
    if values.empty:
        raise ValueError(f"{name} has no value on or before this date.")
    return G.OwnPrice(p.place, float(values.iloc[-1]), name, D.iso(values.index[-1]))
