"""The refinery directory: a table with filters, and everything BARREL knows and estimates about one site."""

from __future__ import annotations

from typing import Annotated, Iterable, Literal

import pandas as pd
from fastapi import APIRouter, Query

from ...analytics import events
from ...analytics.brief_text import day
from ...analytics.lineage import series_ref
from ...core.taxonomy import DataClass
from ...refining import calibration as C
from ...refining import directory as D
from ...refining import economics as E
from ...refining import inputs as I
from ...refining import process as P
from ...refining.cache import remembered
from ...scenario import logistics
from ...store.repo import Repo
from ..deps import RepoAt, pack, send
from ..schemas import Model, Number, OtherClasses, Quantity

router = APIRouter(prefix="/refineries", tags=["refineries"])

PADDS = ("P1", "P2", "P3", "P4", "P5")
KBD, BBL = "kb/d", "$/bbl of crude"
PAST_NOTE = "The model's settings describe 2025, and its costs come from one edition. BARREL has no earlier one, so a past view uses them too."


# ---------------------------------------------------------------------------
# Shared
# ---------------------------------------------------------------------------
class RefinerySource(Model):
    """A public document behind a fact or a figure."""

    id: str | None = None
    publisher: str | None
    title: str | None
    url: str | None
    published: str | None


class RefiningFit(Model):
    """How well the process model follows EIA's yields in a region. 2025 does not count, because the model was set on it."""

    region: str
    region_name: str
    fit: Literal["close", "fair", "poor"]
    worst: float                            # largest average miss among gasoline, diesel and jet, in points of crude
    years: list[int]
    text: str
    data_class: DataClass = DataClass.ESTIMATED


FITS = {"close": "The model follows EIA's yields closely in this region", "fair": "The model follows EIA's yields fairly well in this region", "poor": "The model fits this region poorly"}


class RefiningOwnerCheck(Model):
    """The model against a yield that the owner of one refinery publishes, in percent of throughput (crude and other feeds)."""

    refinery: str
    refinery_name: str
    owner: str
    year: int
    id: str
    name: str
    reported: float
    model: float
    gap: float                              # points: model less owner
    source: RefinerySource | None
    data_class: DataClass = DataClass.ESTIMATED
    other_classes: OtherClasses = {"reported": DataClass.REPORTED}


def owner_checks(repo: Repo) -> list[RefiningOwnerCheck]:
    listed, reports = D.sites(repo), C.owner_reports(repo)
    return [RefiningOwnerCheck(refinery=r.refinery_id, refinery_name=listed[r.refinery_id].name, owner=r.owner, year=r.year, id=r.line, name=C.OWNER_LINES[r.line][0], reported=r.reported, model=r.model, gap=r.gap,
                               source=file_source(reports[r.refinery_id].source_id)) for r in C.against_owners(repo) if r.refinery_id in listed]


def file_source(id: str | None) -> RefinerySource | None:
    """A source of the process file."""
    s = P.library().sources.get(id or "")
    return RefinerySource(id=id, publisher=s["publisher"], title=s["title"], url=s["url"], published=s.get("published")) if s else None


def region_fit(repo: Repo, region: str) -> RefiningFit | None:
    found = C.fit(repo, region)
    if found is None:
        return None
    word, worst, years = found
    text = f"{FITS[word]}. In {_spans(years)}, its largest average miss among gasoline, diesel and jet was {worst:.1f} points of crude."
    return RefiningFit(region=region, region_name=P.REGION_NAMES[region], fit=word, worst=worst, years=list(years), text=text)


def _spans(years: Iterable[int]) -> str:
    """Like "2022 to 2024 and 2026"."""
    spans: list[list[int]] = []
    for y in sorted(years):
        if spans and y == spans[-1][-1] + 1:
            spans[-1] = [spans[-1][0], y]
        else:
            spans.append([y])
    return C.listed([str(s[0]) if s[0] == s[-1] else f"{s[0]} to {s[-1]}" for s in spans])


def volume(kbd: float) -> str:
    return f"{kbd:,.0f}" if abs(kbd) >= 100 else f"{kbd:,.1f}"


def iso(d) -> str | None:
    return None if d is None or pd.isna(d) else f"{pd.Timestamp(d):%Y-%m-%d}"


def _cite(source: events.Source | None) -> RefinerySource | None:
    return RefinerySource(id=source.id, publisher=source.publisher, title=source.title, url=source.url, published=source.published) if source else None


# ---------------------------------------------------------------------------
# Directory: the list
# ---------------------------------------------------------------------------
class RefineryColumn(Model):
    """What a column of the table holds: its unit, its class and where it comes from."""

    id: str
    name: str
    unit: str
    data_class: DataClass
    note: str


class RefineryRow(Model):
    """One refinery. ``columns`` of the answer explains the figures."""

    id: str
    name: str
    operator: str
    parent: str
    site: str
    state: str
    padd: str
    district: str
    district_name: str
    lat: float
    lon: float
    capacity_kbd: float
    share_of_padd_pct: Number               # null if the site has closed or has no crude unit
    share_of_us_pct: Number
    complexity: Number
    kind: str
    kind_name: str
    eia_class: str                          # EIA's label on the day of its list, not a present status
    closed: str | None                      # the month in which it closed, after EIA's list
    status: str
    status_name: str
    unit_kbd: dict[str, float]              # main units and their size, in the order in which oil meets them
    throughput_kbd: Number                  # these five are estimates
    gasoline_pct: Number
    diesel_pct: Number
    jet_pct: Number
    main_product: str | None
    main_product_name: str | None


class RefineryOption(Model):
    id: str
    name: str
    count: int                              # refineries in the whole list


class RefineryOptions(Model):
    """Every choice for each filter."""

    padd: list[RefineryOption]
    state: list[RefineryOption]
    operator: list[RefineryOption]
    unit: list[RefineryOption]
    kind: list[RefineryOption]
    eia_class: list[RefineryOption]
    main_product: list[RefineryOption]
    status: list[RefineryOption]
    largest_kbd: float
    data_class: DataClass = DataClass.REPORTED      # of that capacity


class RefineryTotal(Model):
    """The row below the table."""

    count: int                              # rows in the table
    counted: int                            # open refineries with crude capacity. Only these are in the total
    capacity: Quantity
    share_of_us_pct: Number
    text: str


class RefineryNews(Model):
    """Something that a public source reported about one or more refineries of the table, with its newest fact."""

    id: str
    refinery_ids: list[str]                 # an event at two neighbouring sites is one line
    names: list[str]
    title: str
    category: str
    category_name: str
    start: str | None
    when: str                               # the dates in words
    timing: Literal["ahead", "open", "past"]    # open: no source reports an end
    fact: str | None
    source: RefinerySource | None


class RefineryList(Model):
    source: str
    url: str
    capacity_date: str
    released: str
    note: str
    total: RefineryTotal
    columns: list[RefineryColumn]
    options: RefineryOptions
    refineries: list[RefineryRow]           # largest first
    events: list[RefineryNews]              # at the refineries of the table, the latest first
    events_note: str
    limitations: list[str]


COLUMNS = (
    RefineryColumn(id="capacity_kbd", name="Crude capacity", unit=KBD, data_class=DataClass.REPORTED, note="Crude that the site can run on a calendar day, idle units included. From EIA's list."),
    RefineryColumn(id="share_of_padd_pct", name="Share of PADD", unit="%", data_class=DataClass.DERIVED, note="Crude capacity as a share of all open refineries in the PADD."),
    RefineryColumn(id="share_of_us_pct", name="Share of US", unit="%", data_class=DataClass.DERIVED, note="Crude capacity as a share of all open refineries in the US."),
    RefineryColumn(id="complexity", name="Complexity", unit="index", data_class=DataClass.ESTIMATED,
                   note="Nelson index: each unit's size against the crude unit, times a published factor from 1998, added up. A plant that only splits crude scores 1."),
    RefineryColumn(id="unit_kbd", name="Main units", unit=KBD, data_class=DataClass.REPORTED, note="Capacity on a stream day, a day on which the unit runs without a stop. From EIA's list."),
    RefineryColumn(id="throughput_kbd", name="Crude run", unit=KBD, data_class=DataClass.ESTIMATED, note="Capacity times the weekly utilization of the PADD: a regional average applied to this site. BARREL has no weekly rate for a single site."),
    RefineryColumn(id="gasoline_pct", name="Gasoline yield", unit="% of crude", data_class=DataClass.ESTIMATED, note="From the process model with the site's units and regional averages."),
    RefineryColumn(id="diesel_pct", name="Diesel yield", unit="% of crude", data_class=DataClass.ESTIMATED, note="Diesel and heating oil, from the process model with the site's units and regional averages."),
    RefineryColumn(id="jet_pct", name="Jet yield", unit="% of crude", data_class=DataClass.ESTIMATED, note="From the process model. The split between jet and diesel is the average of the region."),
    RefineryColumn(id="main_product", name="Main product", unit="", data_class=DataClass.ESTIMATED, note="The product that the process model makes most of at this site."),
)
LIST_LIMITS = (
    D.NO_REPORT.replace("this site", "a site"),
    "EIA's label, operating or idle, describes the day of its list. It is not a present status.",
    "BARREL has no current figures for the crude, the rate or the output of one refinery. All three are estimates here. The page of a refinery shows the yearly figures of the few owners that publish them.",
)


@remembered(3)  # 0.5 MB each: the present and two past dates
def _rows(repo: Repo, today: str, changed: tuple) -> list[RefineryRow]:
    """Every refinery, before any filter. ``today`` and ``changed`` renew the list when a report expires or the event file changes."""
    made, out = D.estimates(repo), []
    for s in D.sites(repo).values():
        run, state = made.get(s.id), D.status(repo, s)
        share = D.yields(run) if run else {}
        main = D.main_product(run) if run else None
        out.append(RefineryRow(
            id=s.id, name=s.name, operator=s.operator, parent=s.parent, site=s.site, state=s.state, padd=s.padd, district=s.district, district_name=P.REGION_NAMES.get(s.district, s.district), lat=s.lat, lon=s.lon,
            capacity_kbd=s.capacity, share_of_padd_pct=D.share(repo, s, s.padd), share_of_us_pct=D.share(repo, s, "US"), complexity=s.complexity, kind=s.kind, kind_name=D.CLASSES[s.kind][0], eia_class=s.eia_class,
            closed=s.closed, status=state.code, status_name=state.label, unit_kbd={u: s.units[u] for u in D.MAIN_UNITS if s.units.get(u)}, throughput_kbd=run.balance.feed if run else None,
            gasoline_pct=share.get("GASOLINE"), diesel_pct=share.get("DISTILLATE"), jet_pct=share.get("JET"), main_product=main, main_product_name=P.PRODUCTS[main] if main else None))
    return out


@remembered(3)  # 0.3 MB each
def _news(repo: Repo, today: str, changed: tuple) -> list[RefineryNews]:
    """Every event at any refinery, the latest first. A past view holds only what was public by then."""
    found: dict[str, RefineryNews] = {}
    for s in D.sites(repo).values():
        for e in D.stories(repo, s):
            if e.id in found:
                found[e.id].refinery_ids.append(s.id)
                found[e.id].names.append(s.name)
                continue
            last = e.facts[-1] if e.facts else None         # facts are in the order of their dates
            found[e.id] = RefineryNews(id=e.id, refinery_ids=[s.id], names=[s.name], title=e.title, category=e.category, category_name=e.category_name, start=e.start, when=D.when(e.start, e.start_precision, e.end, e.timing),
                                       timing=e.timing, fact=last["text"] if last else None, source=_cite(last["source"]) if last else None)
    return sorted(found.values(), key=lambda n: n.start or "9999", reverse=True)


def _options(repo: Repo, rows: list[RefineryRow]) -> RefineryOptions:
    def count(pick, names: dict[str, str] | None = None) -> list[RefineryOption]:
        """The choices of one filter. With ``names`` they keep that order, else they are sorted."""
        found: dict[str, int] = {}
        for r in rows:
            for x in pick(r):
                found[x] = found.get(x, 0) + 1
        return [RefineryOption(id=x, name=names[x] if names else x, count=found[x]) for x in (names or sorted(found)) if x in found]

    listed = D.sites(repo)
    return RefineryOptions(
        padd=count(lambda r: [r.padd], {p: P.REGION_NAMES[p] for p in PADDS}), state=count(lambda r: [r.state]), operator=count(lambda r: [r.parent]), unit=count(lambda r: listed[r.id].units, D.UNITS),
        kind=count(lambda r: [r.kind], {k: name for k, (name, _) in D.CLASSES.items()}), eia_class=count(lambda r: [r.eia_class], D.EIA_CLASSES), main_product=count(lambda r: [r.main_product] if r.main_product else [], P.PRODUCTS),
        status=count(lambda r: [r.status], D.STATUSES), largest_kbd=max((r.capacity_kbd for r in rows), default=0.0))


@router.get("", response_model=RefineryList)
def refineries(
    repo: RepoAt,
    padd: Annotated[list[str], Query(description="PADD, such as P3. Repeat it for several.")] = [],
    state: Annotated[list[str], Query(description="State, such as TX. Repeat it for several.")] = [],
    operator: Annotated[list[str], Query(description="Operator or parent company, in full. Repeat it for several.")] = [],
    unit: Annotated[list[str], Query(description="Only refineries with this unit, such as FCC. Repeat it to ask for several units at one site.")] = [],
    kind: Annotated[list[str], Query(description="topping, hydroskimming, cracking, coking or no_crude_unit")] = [],
    eia_class: str | None = Query(None, description="EIA's label on the day of its list: operating or idle"),
    main_product: Annotated[list[str], Query(description="The product that the process model makes most of, such as GASOLINE")] = [],
    status: str | None = Query(None, description="Present status from a public report: normal, partial, shutdown or unknown"),
    min_kbd: float | None = Query(None, ge=0, description="Smallest crude capacity, thousand b/d"),
    max_kbd: float | None = Query(None, ge=0, description="Largest crude capacity, thousand b/d"),
    q: str = Query("", max_length=80, description="Words from the name, the company, the place or the state"),
) -> RefineryList:
    """The refineries that fit the filters, with a total row and every choice for each filter."""
    now = D.today(repo), events.stamp()
    rows, listed = _rows(repo, *now), D.sites(repo)
    options, words = _options(repo, rows), q.casefold().split()
    for what, asked, known in (("PADD", padd, options.padd), ("state", state, options.state), ("unit", unit, options.unit), ("class", kind, options.kind), ("main product", main_product, options.main_product),
                               ("EIA label", [eia_class] if eia_class else [], [RefineryOption(id=k, name=n, count=0) for k, n in D.EIA_CLASSES.items()]),
                               ("status", [status] if status else [], [RefineryOption(id=k, name=n, count=0) for k, n in D.STATUSES.items()])):
        if wrong := [x for x in asked if x not in {o.id for o in known}]:
            raise ValueError(f"The refinery list has no {what} called {wrong[0][:40]}. Choose from {', '.join(o.id for o in known)}.")

    def fits(r: RefineryRow) -> bool:
        text = f"{r.name} {r.operator} {r.parent} {r.site} {r.state}".casefold()
        return ((not padd or r.padd in padd) and (not state or r.state in state) and (not operator or r.operator in operator or r.parent in operator) and all(u in listed[r.id].units for u in unit)
                and (not kind or r.kind in kind) and (not eia_class or r.eia_class == eia_class) and (not main_product or r.main_product in main_product) and (not status or r.status == status)
                and (min_kbd is None or r.capacity_kbd >= min_kbd) and (max_kbd is None or r.capacity_kbd <= max_kbd) and all(w in text for w in words))

    shown, first = [r for r in rows if fits(r)], next(iter(listed.values()), None)
    if first is None:
        raise LookupError("This dataset has no refinery.")
    counted = [r for r in shown if r.share_of_us_pct is not None]
    capacity, whole = sum(r.capacity_kbd for r in counted), D.totals(repo)["US"]["crude"]
    text = f"{len(counted)} {'refinery' if len(counted) == 1 else 'refineries'} with {volume(capacity)} thousand b/d of crude capacity, {100 * capacity / whole:.1f}% of the US."
    if closed := [r for r in shown if r.closed]:
        text += f" {len(closed)} more {'has' if len(closed) == 1 else 'have'} closed since EIA's list."
    if bare := [r for r in shown if not r.closed and not r.capacity_kbd]:
        text += f" {len(bare)} more {'has' if len(bare) == 1 else 'have'} no crude unit."
    ids = {r.id for r in shown}
    return RefineryList(
        events=[n for n in _news(repo, *now) if not ids.isdisjoint(n.refinery_ids)], events_note=EVENTS_NOTE,
        source=D.LIST_NAME, url=D.LIST_URL, capacity_date=iso(first.capacity_date), released=iso(first.released), note=D.edition_note(repo), columns=list(COLUMNS), options=options, refineries=shown, limitations=list(LIST_LIMITS),
        total=RefineryTotal(count=len(shown), counted=len(counted), capacity=Quantity(value=capacity, unit=KBD, data_class=DataClass.DERIVED, period=iso(first.capacity_date), note="Sum of EIA's calendar-day crude capacities."),
                            share_of_us_pct=100 * capacity / whole if whole else None, text=text))


# ---------------------------------------------------------------------------
# Directory: one refinery
# ---------------------------------------------------------------------------
class RefineryStatus(Model):
    """The present condition, only from a public report of the last 45 days."""

    code: Literal["normal", "partial", "shutdown", "unknown"]
    label: str
    text: str
    source: RefinerySource | None
    until: str | None                       # the last day on which BARREL uses this report


class RefineryClosure(Model):
    """The site stopped for good after EIA's list. A fact with a date, apart from the status."""

    month: str
    text: str
    source: RefinerySource | None


class RefinerySale(Model):
    date: str
    when: str
    seller: str | None
    buyer: str | None
    text: str
    after_list: bool                        # EIA's list still names the seller
    source: RefinerySource | None


class RefineryUnit(Model):
    """The reported capacity of one unit against all units of its kind."""

    id: str
    name: str
    model_id: str | None                    # its id in the process model. Null if the model leaves it out
    capacity: float
    unit: str
    unit_name: str
    padd_total: float
    share_of_padd_pct: Number
    share_of_us_pct: Number


class RefineryOutput(Model):
    id: str
    name: str
    kbd: float
    pct_of_crude: float
    share_of_padd_output_pct: Number        # of the model's output for the whole PADD. Only gasoline, diesel and jet
    share_of_padd_demand_pct: Number        # of what the PADD used in the last 12 months


class RefineryEstimate(Model):
    """What the site would run and make at the average rate of its PADD. The site did not report these figures."""

    data_class: DataClass
    reason: str | None                      # why there is no estimate
    throughput: Quantity | None
    utilization: Quantity | None            # EIA's figure for the PADD
    crude: str | None
    crude_note: str | None
    gravity: Number
    sulfur: Number
    products: list[RefineryOutput]
    demand_months: str | None
    main_product: str | None
    doubts: list[str]
    accuracy: str | None                    # how far such an estimate was off where an owner publishes yields
    note: str


class RefineryOwnerPart(Model):
    id: str
    name: str
    pct: float                              # percent of throughput


class RefineryOwnerYear(Model):
    year: int
    throughput: Quantity                    # crude and other feeds
    parts: list[RefineryOwnerPart]          # products. Only what the owner lists
    feeds: list[RefineryOwnerPart]          # crude by weight and other feeds. Empty if the owner does not publish it
    cost: Quantity | None                   # cash operating cost
    margin: Quantity | None                 # products less crude, other feeds and renewable fuel credits
    data_class: DataClass = DataClass.REPORTED


class RefineryOwnerReport(Model):
    """What the owner publishes about this one refinery. Better than any estimate, but once a year."""

    owner: str
    years: list[RefineryOwnerYear]          # newest first
    checks: list[RefiningOwnerCheck]        # the model against the newest year
    text: str
    note: str | None                        # what to know about the figures
    where: str                              # where in the document
    source: RefinerySource | None


class RefineryRoute(Model):
    """A documented way to bring crude to the area, or to take products away. Not proof that the site uses it."""

    id: str
    name: str
    direction: Literal["crude_in", "products_out"]
    mode: str                               # pipeline | marine | rail | truck
    carriers: list[str]                     # pipelines on the way
    products: list[str]
    near: str                               # the end that lies near the site
    miles: float                            # from the site to that end
    cost_low: float                         # $/bbl
    cost: float
    cost_high: float
    days: Number                            # usual time on the way
    data_class: DataClass
    basis: str
    note: str | None
    sources: list[RefinerySource]


class RefineryFigure(Quantity):
    """One reported figure with its name."""

    id: str
    name: str
    region: str
    region_name: str
    url: str | None = None


class RefineryObserved(Model):
    """What EIA reports for the region of the site. It is never the site's own figure."""

    note: str
    figures: list[RefineryFigure]


class RefineryMargin(Model):
    """The margin that the process model and the price board give at the estimated rate."""

    prices: str
    prices_text: str | None         # what the prices are, if they are averages of a month and not the prices of a day
    gross: Quantity
    cash: Quantity
    note: str


class RefineryNeighbour(Model):
    name: str
    operator: str | None
    miles: float
    detail: str | None


class RefineryNearby(Model):
    """One kind of infrastructure around the site, nearest first."""

    id: str
    name: str
    within_miles: float
    count: int                              # all within the distance, also those that are not listed
    places: list[RefineryNeighbour]
    source: str | None
    url: str | None
    vintage: str | None
    note: str | None
    data_class: DataClass = DataClass.DERIVED       # of the distances


class RefineryEventFact(Model):
    date: str
    text: str
    source: RefinerySource


class RefineryEvent(Model):
    """Something that a public source reported about the site."""

    id: str
    title: str
    category: str
    category_name: str
    start: str | None
    end: str | None
    when: str
    timing: Literal["ahead", "open", "past"]
    summary: str | None
    capacity: Quantity | None
    facts: list[RefineryEventFact]
    caveats: list[str]


class RefineryDetail(Model):
    id: str
    name: str
    operator: str
    parent: str
    owner_note: str
    sales: list[RefinerySale]
    sales_note: str
    site: str
    state: str
    padd: str
    padd_name: str
    district: str
    district_name: str
    lat: float
    lon: float
    location_note: str
    source: str
    url: str
    capacity_date: str
    released: str
    edition_note: str
    kind: str
    kind_name: str
    kind_rule: str
    eia_class: str
    eia_class_note: str
    status: RefineryStatus
    closure: RefineryClosure | None
    capacity: Quantity                      # calendar day
    capacity_stream_day: Quantity
    capacity_idle: Quantity
    share_of_padd: Quantity
    share_of_us: Quantity
    complexity: Quantity
    complexity_left_out: list[str]
    units: list[RefineryUnit]
    units_class: DataClass
    units_note: str
    estimate: RefineryEstimate
    margin: RefineryMargin | None
    observed: RefineryObserved
    owner_report: RefineryOwnerReport | None
    nearby: list[RefineryNearby]
    nearby_note: str
    routes: list[RefineryRoute]             # crude in first, then products out, cheapest first
    routes_note: str
    events: list[RefineryEvent]
    events_note: str
    fit: RefiningFit | None
    method: list[str]
    limitations: list[str]


UNITS_NOTE = "Capacity on a stream day, a day on which the unit runs without a stop. The share compares it with the same unit at all open refineries of the PADD."
EVENTS_NOTE = "People built this library from public sources, and some events are missing. A site without an event here is not a site without trouble."
DETAIL_METHOD = (
    "Capacity comes from EIA's yearly list. The crude run is that capacity times the weekly utilization of the PADD, a regional average applied to this site.",
    "The output comes from the process model with the reported units of this site. BARREL estimates the crude from those units. The unit loads and the share of jet are averages of the region.",
    "What EIA observes about yields and crude quality exists for regions only. A few owners publish yearly figures for one site.",
)
ROUTE_PRODUCTS = {"GASOLINE": "Gasoline", "DISTILLATE": "Diesel and heating oil", "ULSD": "Diesel", "JET": "Jet fuel"}
LOCATIONS = {"atlas": "Position from EIA's energy atlas.", "manual": "Position set by hand from public maps.", "geocoded_city": "Position of the town, not of the plant."}
_MODEL_ID = {eia: u for u, eia in P.EIA_UNIT.items()}


@router.get("/{id}", response_model=RefineryDetail)
def refinery(repo: RepoAt, id: str) -> RefineryDetail:
    """One refinery: who runs it, what EIA reports, what BARREL estimates, what stands nearby and what happened there."""
    return send(_detail_kept(repo, id, D.today(repo), events.stamp()))


@remembered(200)  # as it is sent, like ``answer`` in ``deps.py``. As a model, each page takes 0.1 MB
def _detail_kept(repo: Repo, id: str, today: str, changed: tuple) -> bytes:
    """``today`` and ``changed`` renew the page when a report expires or the event file changes."""
    return pack(_detail(repo, id))


def _detail(repo: Repo, id: str) -> RefineryDetail:
    s, total = D.find(repo, id), D.totals(repo)
    padd, us, listed_on = total.get(s.padd, {}), total["US"], iso(s.capacity_date)
    share = lambda region: Quantity(value=D.share(repo, s, region), unit="%", data_class=DataClass.DERIVED, period=listed_on, note=f"Of the crude capacity of all open refineries {P.in_place(region)}.")
    reported = lambda value, unit, note: Quantity(value=value, unit=unit, data_class=DataClass.REPORTED, period=listed_on, note=note)
    units = [RefineryUnit(id=u, name=D.UNITS[u], model_id=_MODEL_ID.get(u), capacity=x, unit=_unit_of(u)[0], unit_name=_unit_of(u)[1], padd_total=padd.get(u, 0.0),
                          share_of_padd_pct=100 * x / padd[u] if s.closed is None and padd.get(u) else None, share_of_us_pct=100 * x / us[u] if s.closed is None and us.get(u) else None) for u, x in s.units.items()]
    state, gone = D.status(repo, s), D.closure(repo, s)
    return RefineryDetail(
        id=s.id, name=s.name, operator=s.operator, parent=s.parent, owner_note=D.owner_note(repo, s), sales_note=D.SALES_NOTE, site=s.site, state=s.state, padd=s.padd, padd_name=P.REGION_NAMES[s.padd], district=s.district,
        district_name=P.REGION_NAMES.get(s.district, s.district), lat=s.lat, lon=s.lon, location_note=LOCATIONS.get(s.location_basis, ""), source=D.LIST_NAME, url=D.LIST_URL, capacity_date=listed_on, released=iso(s.released),
        edition_note=D.edition_note(repo), kind=s.kind, kind_name=D.CLASSES[s.kind][0], kind_rule=D.CLASSES[s.kind][1], eia_class=s.eia_class, eia_class_note=f"EIA listed the site as {s.eia_class} on {day(s.capacity_date)}. That is not a present status.",
        sales=[RefinerySale(date=x.date, when=D.when(x.date, x.precision), seller=x.seller, buyer=x.buyer, text=x.text, after_list=x.after_list, source=_cite(x.source)) for x in D.sales(repo, s)],
        status=present_status(state),
        closure=RefineryClosure(month=f"{gone.month:%Y-%m}", text=gone.text, source=RefinerySource(publisher=gone.publisher, title=gone.title, url=gone.url, published=gone.published) if gone.url else None) if gone else None,
        capacity=reported(s.capacity, KBD, "Crude that the site can run on a calendar day, idle units included."), capacity_stream_day=reported(s.stream, KBD, "Crude that the site can run on a day without any stop."),
        capacity_idle=reported(s.idle, KBD, f"Part of the capacity that was not running on {day(s.capacity_date)} but could start within 30 days, or within 90 days with repairs."), share_of_padd=share(s.padd), share_of_us=share("US"),
        complexity=Quantity(value=s.complexity, unit="index", data_class=DataClass.ESTIMATED if s.complexity is not None else DataClass.UNAVAILABLE, period=listed_on, note=COLUMNS[3].note), complexity_left_out=list(s.not_scored),
        units=units, units_class=DataClass.REPORTED, units_note=UNITS_NOTE, estimate=_estimate(repo, s), margin=_margin(repo, s), observed=_observed(repo, s), owner_report=owner_report(repo, s.id), nearby_note=D.NO_LINKS, events_note=EVENTS_NOTE,
        fit=region_fit(repo, s.district), routes=(ways := _routes(repo, s)), routes_note=D.ROUTES_NOTE if ways else D.NO_ROUTES,
        nearby=[RefineryNearby(id=n.layer.id, name=n.layer.name, within_miles=n.layer.miles, count=n.count, source=n.source, url=n.url, vintage=n.vintage, note=n.note,
                               places=[RefineryNeighbour(name=x.name, operator=x.operator, miles=x.miles, detail=x.detail) for x in n.rows]) for n in D.nearby(s)],
        events=[_event(e) for e in D.stories(repo, s)], method=list(DETAIL_METHOD), limitations=[*([PAST_NOTE] if repo.as_of is not None else []), P.LIMITATIONS[1], P.LIMITATIONS[0], D.NO_LINKS])


def present_status(state: D.Status) -> RefineryStatus:
    """A condition with the report behind it. The map service gives the same."""
    return RefineryStatus(code=state.code, label=state.label, text=state.text, until=state.until,
                          source=RefinerySource(publisher=state.publisher, title=state.title, url=state.url, published=state.published) if state.url else None)


def _unit_of(unit: str) -> tuple[str, str]:
    return ("MMcf/d", D.MEASURES["MMcf/d"]) if unit == "HYDROGEN" else ("st/d", D.MEASURES["st/d"]) if unit == "SULFUR" else (KBD, "thousand barrels per stream day")


def _event(e: D.Story) -> RefineryEvent:
    return RefineryEvent(
        id=e.id, title=e.title, category=e.category, category_name=e.category_name, start=e.start, end=e.end, when=D.when(e.start, e.start_precision, e.end, e.timing), timing=e.timing, summary=e.summary,
        capacity=Quantity(value=e.capacity, unit=KBD, data_class=DataClass.REPORTED, note=e.capacity_note) if e.capacity is not None else None,
        facts=[RefineryEventFact(date=f["date"], text=f["text"], source=_cite(f["source"])) for f in e.facts], caveats=list(e.caveats))


def _estimate(repo: Repo, s: D.Site) -> RefineryEstimate:
    try:
        rate, reason = D.throughput(repo, s)
    except LookupError as missing:                      # a view from before the first weekly report
        rate, reason = None, str(missing.args[0])
    if rate is None:
        return RefineryEstimate(data_class=DataClass.UNAVAILABLE, reason=reason, throughput=None, utilization=None, crude=None, crude_note=None, gravity=None, sulfur=None, products=[], demand_months=None, main_product=None,
                                doubts=[], accuracy=None, note="BARREL gives no estimate for this site.")
    products, run, months = D.outputs(repo, s)
    crude = P.crude_record(run.plant)
    return RefineryEstimate(
        data_class=DataClass.ESTIMATED, reason=None, throughput=Quantity(value=rate.kbd, unit=KBD, data_class=DataClass.ESTIMATED, period=iso(rate.week), note=rate.note),
        utilization=Quantity(value=rate.utilization, unit="%", data_class=DataClass.REPORTED, ref=series_ref(rate.key, rate.week), period=iso(rate.week), note=f"EIA's weekly figure for {P.in_text(s.padd)}, not for this site."),
        crude=crude["name"], crude_note=C.crude_note(repo, s.id, crude.get("note")), gravity=crude["api_gravity"]["mid"], sulfur=crude["sulfur_wt_pct"]["mid"], demand_months=months, main_product=P.PRODUCTS[D.main_product(run)], doubts=list(C.doubts(repo, run)), accuracy=C.owner_text(repo),
        products=[RefineryOutput(id=x.product, name=P.PRODUCTS[x.product], kbd=x.kbd, pct_of_crude=x.percent_of_crude, share_of_padd_output_pct=x.share_of_output, share_of_padd_demand_pct=x.share_of_demand) for x in products],
        note="The process model at the estimated crude run. The shares of the PADD compare model with model, and the output with what the PADD used.")


def owner_report(repo: Repo, refinery_id: str) -> RefineryOwnerReport | None:
    r = C.owner_reports(repo).get(refinery_id)
    if r is None:
        return None
    checks = [c for c in owner_checks(repo) if c.refinery == refinery_id]
    said = [f"{c.name.lower()} {c.reported:.0f}% (the model gives {c.model:.0f}%)" for c in checks]
    last = r.years[0]
    ran = f" Its feed was {C.listed([f'{x:.0f}% {C.OWNER_FEEDS[k]}' for k, x in last.feeds.items()])}." if last.feeds else ""
    paid = lambda x, note, year: Quantity(value=x, unit="$/bbl of throughput", data_class=DataClass.REPORTED, period=str(year), note=note) if x is not None else None
    return RefineryOwnerReport(
        owner=r.owner, note=r.note, where=r.locator, source=file_source(r.source_id), checks=checks,
        text=f"{r.owner} reports {volume(last.throughput)} thousand b/d of crude and other feeds in {last.year}" + (f", and as a share of it {C.listed(said)}." if said else ".") + ran,
        years=[RefineryOwnerYear(year=y.year, throughput=Quantity(value=y.throughput, unit=KBD, data_class=DataClass.REPORTED, period=str(y.year), note="Crude and other feeds, average of the year, as the owner reports it."),
                                 parts=[RefineryOwnerPart(id=p, name=C.OWNER_PARTS[p], pct=x) for p, x in y.yields.items()], feeds=[RefineryOwnerPart(id=k, name=C.OWNER_FEEDS[k].capitalize(), pct=x) for k, x in y.feeds.items()],
                                 cost=paid(y.cost, "Cash operating cost without depreciation, as the owner reports it.", y.year),
                                 margin=paid(y.margin, "Products less crude, other feeds and renewable fuel credits, before operating cost, as the owner reports it.", y.year)) for y in r.years])


def _routes(repo: Repo, s: D.Site) -> list[RefineryRoute]:
    book = logistics.book()
    kind = {"tariff": DataClass.REPORTED, "source": DataClass.REPORTED, "derived": DataClass.DERIVED}
    return [RefineryRoute(id=r.id, name=E.route_name(r), direction="crude_in" if x.brings else "products_out", mode=r.mode, carriers=book.system_names(r), products=["Crude oil"] if x.brings else [n for p, n in ROUTE_PRODUCTS.items() if p in r.products],
                          near=book.place_name(x.near), miles=x.miles, cost_low=r.cost.span.low, cost=r.cost.span.mid, cost_high=r.cost.span.high, days=r.days.span.mid if r.days else None, data_class=kind.get(r.cost.basis, DataClass.ESTIMATED),
                          basis=logistics.BASIS[r.cost.basis], note=" ".join(t for t in (r.status, r.note) if t) or None, sources=[RefinerySource(id=q["id"], publisher=q["publisher"], title=q["title"], url=q["url"], published=q["date"]) for q in book.cite(r.cost.source_ids)])
            for x in D.options(repo, s) for r in (x.route,)]


def _margin(repo: Repo, s: D.Site) -> RefineryMargin | None:
    """The simplified margin of a site that runs. None if the view has no prices or no weekly report yet."""
    if s.id not in D.estimates(repo):
        return None
    try:
        e = E.evaluate(repo, P.Plant.from_refinery(repo, s.id))
    except LookupError:
        return None
    single, cost = E.owner_margin_text(repo), "the owner reports the operating cost" if e.cost["operating"].basis == "owner" else "the operating cost is an average of the region"
    made = lambda line, note: Quantity(value=e.now.per[line], unit=BBL, data_class=DataClass.ESTIMATED, period=iso(e.terms.prices.board.date), note=note)
    return RefineryMargin(prices=iso(e.terms.prices.board.date), gross=made("gross_margin", "Products less crude, its transport and other feeds."), cash=made("cash_margin", f"Gross margin less cash operating cost{' and renewable fuel credits' if e.now.day['credits'] > 0 else ''}."),
                          prices_text=(average := e.terms.prices.board.average),
                          note=" ".join([f"Estimated output at {average or 'spot prices'}. The crude and the rate are estimates, and {cost}.", *([single] if single else []), "The page Economics shows each part and what is left out."]))


YIELDS = (("GASOLINE_FIN", "Gasoline yield"), ("DISTILLATE", "Diesel and heating oil yield"), ("JET", "Jet fuel yield"), ("RESID", "Residual fuel oil yield"), ("PETROLEUM_COKE", "Petroleum coke yield"))


def _observed(repo: Repo, s: D.Site) -> RefineryObserved:
    stored, out = I.load(), []
    figure = lambda id, name, value, unit, period, ref=None, url=None: out.append(
        RefineryFigure(id=id, name=name, value=value, unit=unit, data_class=DataClass.REPORTED, ref=ref, period=iso(period), region=s.district, region_name=P.REGION_NAMES.get(s.district, s.district), url=url))
    for part, name in YIELDS:
        rows, key = C.reported(repo, part, s.district), f"M.yield_pct.{part}.{s.district}"
        if len(rows):
            known = repo.has(key)
            figure(part, name, rows.iloc[-1], "%", rows.index[-1], series_ref(key, rows.index[-1]) if known else None, None if known or stored is None else stored.url(f"yield.{part}", s.district))
    for item, name, unit in (("gravity", "Gravity of the crude run", "degrees API"), ("sulfur", "Sulfur in the crude run", "weight %")) if stored else ():
        rows = stored.get(item, s.district, repo.as_of)
        if len(rows):
            known = repo.has(key := f"M.crude_{item}.CRUDE.{s.district}")
            figure(item, name, rows.iloc[-1], unit, rows.index[-1], series_ref(key, rows.index[-1]) if known else None, None if known else stored.url(item, s.district))
    note = f"EIA reports these for {P.in_text(s.district)} as a whole. They do not describe this site alone."
    return RefineryObserved(note=note if stored else f"{note} {I.NOT_BUILT}", figures=out)
