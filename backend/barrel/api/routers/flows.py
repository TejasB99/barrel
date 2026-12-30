"""Physical flows: movements between regions, trade by country, dependency and single corridors."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import Field

from ...analytics import flows as F
from ...core.taxonomy import PADDS, REGIONS, DataClass
from ...scenario import logistics as L
from ...store.repo import Repo
from ..deps import ProductId, RegionId, RepoAt, answer
from ..schemas import Line, Model, Number, OtherClasses, Quantity, Seasonal
from .network import ReferenceSource

router = APIRouter(tags=["flows"])

Scope = Literal["domestic", "imports", "exports", "trade", "all"]
Mode = Literal["all", "pipeline", "marine", "rail"]
Group = Literal["region", "country"]
At = Annotated[str | None, Query(description="Month to show, as YYYY-MM or a date. Leave out for the latest month.")]
Start = Annotated[str | None, Query(description="First date of the history lines (YYYY-MM-DD)")]
Months = Annotated[int, Query(ge=1, le=60, description="1 shows the month itself. A larger number shows the average of that many months.")]


class FlowUnavailable(Model):
    """Something a trader would want on an edge that public data cannot give."""

    field: str
    data_class: DataClass
    reason: str


class FlowHigh(Model):
    """The highest month in the last five years. It is not a capacity."""

    value: Number
    month: str | None
    share: Number                           # current volume as a percent of the highest month
    months: int
    note: str


class FlowMember(Model):
    id: str
    name: str
    value: Number                           # kb/d
    data_class: DataClass


class FlowWayFigure(Model):
    """A cost, travel time or capacity in short. ``/api/flows/corridor`` has its method and the addresses of its sources."""

    value: float
    low: float
    high: float
    unit: str
    data_class: DataClass
    basis: str                              # such as "Filed tariff" or "Assumption"
    dated: str | None                       # when it applied, in words
    source: str                             # who published what it rests on


class FlowWay(Model):
    """What public sources say about a trip along a movement. No volume belongs to a line, because EIA does not name the carrier."""

    mode: Literal["pipeline", "marine", "rail", "truck"]
    name: str
    lines: list[str]                        # pipelines on this corridor that carry the product
    trip: str | None                        # the trip that the figures are for, unless they are a blend
    cost: FlowWayFigure | None              # tariff or freight only
    days: FlowWayFigure | None
    capacity: FlowWayFigure | None          # all products together


class FlowEdge(Model):
    id: str
    kind: Literal["domestic", "import", "export"]
    origin: str
    destination: str
    origin_name: str
    destination_name: str
    product: str
    mode: Literal["all", "pipeline", "marine", "rail", "other", "trade"]
    mode_name: str
    volume: Seasonal
    high: FlowHigh
    destination_share: Number               # percent of the destination region's supply
    keys: list[str]                         # EIA series added up
    members: list[FlowMember]               # countries inside a trade region
    months_reported: int
    ways: list[FlowWay]                     # one for each way to move the product here that public sources describe


class FlowNode(Model):
    id: str
    kind: Literal["region", "partner", "trade_region"]
    name: str
    long_name: str | None
    lon: Number
    lat: Number
    place: str | None                       # port or hub the point marks
    iso3: str | None
    trade_region: str | None
    note: str | None
    receipts: Quantity | None
    shipments: Quantity | None
    net_receipts: Quantity | None
    imports: Quantity | None
    exports: Quantity | None


class FlowCheck(Model):
    id: str
    name: str
    passed: bool | None
    gap_kb: Number                          # largest gap in the month shown
    gap_region: str | None
    largest_kb: Number                      # largest gap in the last five years
    largest_month: str | None
    largest_region: str | None
    months_checked: int


class FlowConservation(Model):
    checks: list[FlowCheck]
    passed: bool | None
    tolerance_kb: Number
    note: str


class _Page(Model):
    """What every flows response carries."""

    product: str
    period: str
    released_at: str
    release_basis: str
    source: str
    headline: str | None
    notes: list[str]
    method: list[str]
    limitations: list[str]
    data_class: DataClass = DataClass.DERIVED  # of shares, averages and checks. A volume brings its own


class FlowNetwork(_Page):
    months: int
    scope: str
    mode: str
    by_mode: bool
    region: str | None
    group: str
    nodes: list[FlowNode]
    edges: list[FlowEdge]
    conservation: FlowConservation | None
    unavailable: list[FlowUnavailable]


@router.get("/flows/network", response_model=FlowNetwork)
def flow_network(repo: RepoAt, product: ProductId, at: At = None, scope: Scope = "all", mode: Mode = "all", by_mode: bool = False,
                 region: Annotated[str | None, Query(description="Show only movements that start or end here. US shows the whole country.")] = None, group: Group = "region", months: Months = 1) -> FlowNetwork:
    """Regions, trade regions or countries, and the volume moving between them in one month. Lines are not routes."""
    if region is not None and region not in REGIONS:
        raise LookupError(f"Unknown region: {region}. Choose from US, {', '.join(PADDS)}.")
    if region is not None and region not in ("US", *PADDS):
        raise ValueError(f"EIA publishes movements only for whole regions, not for {REGIONS[region].name}. Choose East Coast (P1) instead.")
    return _network(repo, product, at, scope, mode, by_mode, region, group, months, L.book().stamp)


@answer(256)
def _network(repo: Repo, product: str, at: str | None, scope: str, mode: str, by_mode: bool, region: str | None, group: str, months: int, costs: int) -> FlowNetwork:
    """``costs`` is the stamp of the reference file, so an edit to it is picked up at once."""
    return FlowNetwork(**F.network(repo, product, at, scope=scope, mode=mode, by_mode=by_mode, region=region, group=group, months=months))


class FlowSankeyNode(Model):
    id: str
    name: str
    kind: Literal["supply", "import", "receipts", "region", "use", "export", "shipments", "transit", "gap"]
    layer: int                              # column from the left, starting at 0
    place: str | None                       # matching node id in the network
    note: str | None


class FlowSankeyLink(Model):
    source: str
    target: str
    name: str
    volume: Quantity
    keys: list[str]
    edge: str | None                        # matching edge id in the network
    share: Number                           # percent of the region's supply, or of its use. Empty for stock changes, corrections and the whole country


class FlowSankey(_Page):
    region: str
    months: int
    group: str
    nodes: list[FlowSankeyNode]
    links: list[FlowSankeyLink]
    balance_error: Number                   # largest imbalance at any node, kb/d


@router.get("/flows/sankey", response_model=FlowSankey)
def flow_sankey(repo: RepoAt, product: ProductId, region: RegionId, at: At = None, group: Group = "region", months: Months = 1) -> FlowSankey:
    """Sources, regions and uses for one month. Every node balances. Use region US for the whole country."""
    return _sankey(repo, product, region, at, group, months)


@answer(256)
def _sankey(repo: Repo, product: str, region: str, at: str | None, group: str, months: int) -> FlowSankey:
    return FlowSankey(**F.sankey(repo, product, region, at, group=group, months=months))


class FlowMode(Model):
    mode: Literal["all", "pipeline", "marine", "rail", "other", "trade"]
    name: str
    volume: Seasonal
    high: FlowHigh
    share_of_corridor: Number
    keys: list[str]


class FlowSeasonalChart(Model):
    slots: list[int]
    dates: list[str]
    year: int
    current: list[Number]
    previous: list[Number]
    avg: list[Number]
    min: list[Number]
    max: list[Number]
    min10: list[Number]
    max10: list[Number]
    history_years: list[int]
    years: dict[str, list[Number]]
    data_class: DataClass = DataClass.DERIVED
    other_classes: OtherClasses             # the lines of single years, which EIA reported


class FlowPattern(Model):
    """The average shape of the year."""

    average: list[Number]
    peak_month: int
    low_month: int
    swing_pct: Number                       # highest minus lowest month, as a percent of the average
    text: str


class FlowReverse(Model):
    origin_name: str
    destination_name: str
    volume: Quantity


class FlowOther(Model):
    product: str
    name: str
    volume: Quantity


class FlowRouteFigure(Model):
    """A cost, travel time or capacity from BARREL's reference file, with its class, date, method and sources."""

    value: float
    low: float
    high: float
    unit: str
    data_class: DataClass
    basis: str                              # such as "Filed tariff" or "Assumption"
    as_of: str | None
    dated: str | None                       # the same date in words
    how: str
    sources: list[ReferenceSource]


class FlowRoute(Model):
    """A way to move the product along the corridor. No volume belongs to a line, because EIA does not name the carrier."""

    mode: Literal["pipeline", "marine", "rail", "truck"]
    name: str
    lines: list[str]                        # pipelines on this corridor that carry the product
    carries: list[str]                      # products those pipelines carry
    trip: str | None                        # the trip that the cost and the days are for, unless they are a blend
    cost: FlowRouteFigure | None            # tariff or freight only
    days: FlowRouteFigure | None
    capacity: FlowRouteFigure | None        # all products together
    about: str


class FlowCorridor(_Page):
    kind: Literal["domestic", "import", "export"]
    origin: str
    destination: str
    origin_name: str
    destination_name: str
    modes: list[FlowMode]                   # the total first, then each mode
    history: list[Line]
    seasonal: FlowSeasonalChart | None
    typical: FlowPattern | None
    share: Seasonal | None
    share_of: str
    share_history: Line | None
    reverse: FlowReverse | None
    countries: list[str]                    # countries added up when an end is a trade region
    detail: list[Line]                      # movements into parts of the East Coast
    other_products: list[FlowOther]
    routes: list[FlowRoute]
    unavailable: list[FlowUnavailable]


@router.get("/flows/corridor", response_model=FlowCorridor)
def flow_corridor(repo: RepoAt, product: ProductId, origin: Annotated[str, Query(description="Region (P3), country (Netherlands) or trade region (Northwest Europe)")],
                  destination: Annotated[str, Query(description="Region, country or trade region")], at: At = None, start: Start = None) -> FlowCorridor:
    """One corridor: history by mode, seasonal pattern, highest month, share of supply, the way back, and what public sources say about cost and travel time."""
    return _corridor(repo, product, origin, destination, at, start, L.book().stamp)


@answer(256)
def _corridor(repo: Repo, product: str, origin: str, destination: str, at: str | None, start: str | None, costs: int) -> FlowCorridor:
    """``costs`` is the stamp of the reference file, so an edit to it is picked up at once."""
    return FlowCorridor(**F.corridor(repo, product, origin, destination, at, start=start))


class FlowShare(Model):
    id: Literal["production", "ethanol", "imports", "receipts"]
    name: str
    share: Seasonal                         # percent of supply
    volume: Quantity


class FlowLargest(Model):
    """The largest single corridor into a region."""

    id: str
    kind: Literal["region", "country", "imports"]
    name: str
    value: Number                           # kb/d
    share: Number                           # percent of supply


class FlowSupplyLine(Model):
    """A published line behind a region's supply, or behind the use that its production is compared with."""

    source: Literal["production", "ethanol", "imports", "receipts", "demand"]
    name: str
    volume: Quantity


class FlowRegionDependency(Model):
    region: str
    name: str
    supply: Number                          # kb/d
    demand: Number                          # kb/d
    production_share: Number
    ethanol_share: Number
    imports_share: Number
    receipts_share: Number
    production_cover: Number
    hhi_outside: Number
    hhi: Number
    largest: FlowLargest | None
    lines: list[FlowSupplyLine]


class FlowDependencyText(Model):
    """The sentences of the headline, one for each view of dependence."""

    split: str                              # where supply came from
    cover: str | None                       # how far own production would go
    source: str | None                      # the largest outside source


class FlowDependency(_Page):
    region: str
    text: FlowDependencyText
    supply: Quantity
    demand: Quantity
    demand_name: str
    shares: list[FlowShare]
    production_cover: Seasonal              # own production as a percent of demand
    hhi: Seasonal                           # concentration of all supply, own production included
    hhi_outside: Seasonal                   # concentration of imports and receipts
    equal_sources: Number                   # 10,000 divided by hhi_outside
    largest: FlowLargest | None
    history: list[Line]
    regions: list[FlowRegionDependency]


@router.get("/flows/dependency", response_model=FlowDependency)
def flow_dependency(repo: RepoAt, product: ProductId, region: RegionId, at: At = None, start: Start = None) -> FlowDependency:
    """How a region is supplied, how much it could cover itself, and how concentrated its outside supply is."""
    return _dependency(repo, product, region, at, start)


@answer(128)
def _dependency(repo: Repo, product: str, region: str, at: str | None, start: str | None) -> FlowDependency:
    return FlowDependency(**F.dependency(repo, product, region, at, start=start or "2010-01-01"))


class FlowPartner(Model):
    id: str
    rank: int
    partner: str
    name: str
    iso3: str | None
    trade_region: str
    lon: Number
    lat: Number
    place: str | None
    basis: Literal["reference", "assumption", "unmapped"] = Field(description="How the map point and the trade region were set. The volume always comes from EIA.")
    note: str | None
    volume: Seasonal
    average_12: Quantity                    # last 12 months
    previous_12: Quantity                   # the 12 months before
    change_12: Number                       # kb/d
    share: Number                           # percent of all imports or exports of the region this month
    share_12: Number                        # the same for the last 12 months
    months_active: int                      # months with trade in the last 12
    last_month: str
    keys: list[str]


class FlowTradeRegion(Model):
    id: str
    name: str
    volume: Seasonal
    average_12: Quantity                    # last 12 months
    previous_12: Quantity                   # the 12 months before
    share: Number
    share_12: Number
    countries: int                          # countries with trade this month
    months_active: int                      # months with trade in the last 12


class FlowReconciliation(Model):
    """Whether the countries add up to EIA's total. Gaps are in thousand barrels for a month."""

    gap_kb: Number
    passed: bool | None
    matches_partner: str | None
    largest_kb: Number
    largest_month: str | None
    months_checked: int
    months_passed: int
    tolerance_kb: Number
    text: str | None


class FlowTrade(_Page):
    region: str
    direction: Literal["imports", "exports"]
    total: Seasonal | None                  # EIA's published total, also below
    average_12: Quantity                    # last 12 months
    previous_12: Quantity                   # the 12 months before
    change_12: Number
    partners: list[FlowPartner]
    trade_regions: list[FlowTradeRegion]
    history: list[Line]
    reconciliation: FlowReconciliation | None
    unmapped: list[str]


@router.get("/flows/trade", response_model=FlowTrade)
def flow_trade(repo: RepoAt, product: ProductId, region: RegionId, direction: Literal["imports", "exports"] = "imports", at: At = None, start: Start = None,
               top: Annotated[int, Query(ge=1, le=20, description="Countries that get their own history line")] = 8) -> FlowTrade:
    """Imports by origin or exports by destination: the month, the last 12 months and history."""
    return _trade(repo, product, region, direction, at, start, top)


@answer(96)
def _trade(repo: Repo, product: str, region: str, direction: str, at: str | None, start: str | None, top: int) -> FlowTrade:
    return FlowTrade(**F.trade(repo, product, region, direction, at, start=start, top=top))
