"""The refinery process model, the margin that it leaves, and how close it comes to EIA's yields."""

from __future__ import annotations

from dataclasses import replace
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import Field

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
from ..schemas import Line, Model, Number, OtherClasses, Quantity
from .refineries import BBL, KBD, PAST_NOTE, RefinerySource, RefiningFit, RefiningOwnerCheck, file_source, iso, owner_checks, owner_report, region_fit, volume

router = APIRouter(prefix="/refining", tags=["refining"])

Finite = Annotated[float, Field(allow_inf_nan=False)]
Values = Annotated[dict[str, Finite], Field(max_length=250)]
TypeId = Literal["topping", "simple", "conversion", "complex", "us_average"]

NO_TEST = "This view ends before the months that test the model. It was set on 2025, so the years here only show how well its settings hold in the past."
NO_WEEK = "This view has no weekly utilization yet, so the run uses the average load of 2025."


def _past(repo: Repo) -> list[str]:
    """What a view of the past cannot know: the settings, the costs and EIA's list have one edition each."""
    if repo.as_of is None:
        return []
    return [PAST_NOTE, D.edition(repo)] if D.late_edition(repo) else [PAST_NOTE]


# ---------------------------------------------------------------------------
# The request
# ---------------------------------------------------------------------------
class RefiningChoice(Model):
    """Which plant to run and how. Give a refinery, a region or a type. Everything left out keeps its usual value."""

    refinery: str | None = Field(None, max_length=80, description="Id from /refineries")
    region: str | None = Field(None, max_length=8, description="All refineries of the US, a PADD such as P3, or a refining district such as RD_3B, added together")
    type: TypeId | None = Field(None, description="The average US plant of one type")
    size_kbd: float = Field(100.0, gt=0, le=2000, description="Crude capacity of the plant, only with a type")
    utilization_pct: Finite | None = Field(None, description="Crude run in percent of calendar-day capacity. Leave out for the region's latest week")
    crude_kbd: Finite | None = Field(None, description="Crude run in thousand b/d, in place of the percentage")
    crude: str | None = Field(None, max_length=60, description="Id of a crude from /refining/parameters")
    running_pct: Values = Field(default_factory=dict, description="Share of each unit that still runs, 0 to 100. FCC: 0 stops the catalytic cracker")
    limits_kbd: Values = Field(default_factory=dict, description="Your own highest rate for a unit, thousand b/d")
    shift_pct: float = Field(0.0, ge=-100, le=100, description="-100 makes the most gasoline, 100 the most diesel, 0 is usual")
    extra_gain_pct: Finite = Field(0.0, description="Extra volume gain in percent of crude. A negative number is a loss")
    overrides: Values = Field(default_factory=dict, description="Your own values for settings from /refining/parameters")


@remembered(64)
def _start(repo: Repo, refinery: str | None, region: str | None, type_id: str | None, size_kbd: float) -> tuple[P.Plant, P.Result]:
    """A plant and its usual run: the latest utilization of its region, its usual crude and every unit at work."""
    plant = P.Plant.from_refinery(repo, refinery) if refinery is not None else P.Plant.from_region(repo, region) if region is not None else P.Plant.of_type(type_id, size_kbd)
    return plant, P.run(plant, P.Settings(P.usual_utilization(repo, plant)))


def _chosen(repo: Repo, c: RefiningChoice) -> tuple[P.Plant, P.Result, P.Settings]:
    """The plant, its usual run, and the request in the terms of the process model."""
    if sum(x is not None for x in (c.refinery, c.region, c.type)) != 1:
        raise ValueError("Choose one plant: a refinery, a region or a type.")
    plant, base = _start(repo, c.refinery, c.region, c.type, c.size_kbd if c.type else 0.0)
    if c.utilization_pct is not None and c.crude_kbd is not None:
        raise ValueError("Give the crude run as a percentage or in thousand b/d, not both.")
    if c.crude_kbd is not None and not 0 < c.crude_kbd <= 1.2 * plant.calendar_kbd * (1 + 1e-9):
        raise ValueError(f"{plant.name} has {volume(plant.calendar_kbd)} thousand b/d of crude capacity. The crude run must be above zero and at most 120% of that.")
    rate = c.utilization_pct / 100 if c.utilization_pct is not None else c.crude_kbd / plant.calendar_kbd if c.crude_kbd is not None else base.settings.utilization
    most = {}
    for u, kbd in c.limits_kbd.items():
        if u not in P.UNITS:
            raise ValueError(f"The process model has no unit called {u[:40]}. Choose from {', '.join(P.UNITS)}.")
        size = plant.capacity[u]
        if not size > 0:
            raise ValueError(f"EIA lists no {P.UNITS[u].lower()} here, so it cannot have a limit.")
        if not 0 <= kbd <= size * (1 + 1e-9):
            raise ValueError(f"The {P.UNITS[u].lower()} has {volume(size)} thousand b/d of capacity. Your limit must lie between zero and that.")
        most[f"most.{u}"] = min(100.0, 100 * kbd / size)
    extra = {"gain.extra": c.extra_gain_pct} if c.extra_gain_pct else {}
    running = {u: x / 100 for u, x in c.running_pct.items() if x != 100 or u not in P.UNITS}
    return plant, base, P.Settings(rate, c.crude, running, {**P.shifted(plant, c.shift_pct / 100, c.crude), **extra, **most, **c.overrides})


# ---------------------------------------------------------------------------
# The answer of a run
# ---------------------------------------------------------------------------
class RefiningPlant(Model):
    id: str
    name: str
    kind: Literal["refinery", "region", "type"]
    region: str                             # whose averages fill the gaps
    region_name: str
    padd: str | None
    capacity: Quantity                      # crude, calendar day
    capacity_stream_day: Quantity
    sites: int
    closed: list[str]                       # sites left out, because they closed after EIA's list
    note: str


class RefiningNode(Model):
    """A place on the flow diagram. ``column`` runs from left to right and ``row`` from top to bottom."""

    id: str
    name: str
    kind: Literal["feed", "unit", "junction", "product", "fuel"]
    column: int
    row: int
    kbd: float                              # what flows in, or out of a feed
    base_kbd: float


class RefiningStream(Model):
    """One line of the flow diagram. The list always holds the same streams in the same order, also when they are empty."""

    id: str
    source: str
    target: str
    material: str
    name: str
    group: str                              # colour group
    kbd: float
    base_kbd: float


class RefiningUnit(Model):
    id: str
    name: str
    exists: bool                            # EIA lists it at this plant
    counts: Literal["feed", "product"]      # what charge and capacity measure
    capacity_kbd: float                     # stream day, reported
    running_pct: float
    available_kbd: float
    limit_kbd: float                        # the most that the model sends to it
    charge_kbd: float
    base_charge_kbd: float
    load_pct: Number                        # charge in percent of capacity
    base_load_pct: Number
    waiting_kbd: float                      # feed that found no room
    gain_kbd: float
    bottleneck: bool                        # it holds the plant back. ``limits`` says how


class RefiningProduct(Model):
    """A product in the usual run and now. The three causes add up to the change."""

    id: str
    name: str
    base_kbd: float
    kbd: float
    change_kbd: float
    change_pct: Number
    from_settings_kbd: float                # your crude, rate and settings
    from_units_kbd: float                   # the units that are out, at the same crude run
    from_crude_kbd: float                   # the crude that the plant does not run because of them
    base_pct_of_crude: float
    pct_of_crude: float


class RefiningFeed(Model):
    """Something that the plant buys besides crude."""

    id: str
    name: str
    base_kbd: float
    kbd: float
    change_kbd: float


class RefiningBalance(Model):
    """Crude, other feeds and gain on one side, products and fuel on the other."""

    crude_kbd: float
    other_feeds_kbd: float
    gain_kbd: float
    products_kbd: float
    fuel_and_losses_kbd: float
    gap_kbd: float                          # must be zero
    closes: bool
    text: str


class RefiningLimit(Model):
    """Something that stops the plant from making more."""

    id: str
    text: str
    waiting_kbd: Number
    new: bool                               # it does not bind in the usual run


class RefiningBlend(Model):
    """The gasoline that comes out, before ethanol, and the diesel that no hydrotreater had room for."""

    octane: Number
    octane_min: float
    vapor_pressure_psi: Number
    vapor_pressure_max_psi: float
    butane_pct: Number
    high_sulfur_diesel_kbd: float


class RefiningCut(Model):
    id: str
    name: str
    pct: float
    base_pct: float


class RefiningCrude(Model):
    id: str
    name: str
    gravity: float                          # degrees API
    sulfur: float                           # weight %
    basis: str
    note: str | None
    source: RefinerySource | None
    data_class: DataClass                   # of the gravity and the sulfur


class RefiningCrudeCard(RefiningCrude):
    cuts: list[RefiningCut]                 # percent of crude


class RefiningYieldRow(Model):
    """A yield by EIA's definition next to the region's own past."""

    id: str
    name: str
    base_pct: float
    pct: float
    low_pct: float                          # nine months in ten of the last ten years lie between low and high
    middle_pct: float
    high_pct: float
    outside: bool


class RefiningYieldCheck(Model):
    region: str
    region_name: str
    rows: list[RefiningYieldRow]
    text: str


class RefiningOutside(Model):
    """One of your values that lies outside the range of its source."""

    id: str
    name: str
    value: float
    low: Number
    high: Number
    unit: str


class RefiningResult(Model):
    headline: str
    data_class: DataClass                   # SCENARIO as soon as you change something
    unit: str
    plant: RefiningPlant
    utilization: Quantity                   # what this run uses
    base_utilization: Quantity
    crude_kbd: float                        # what the plant runs after every limit and outage
    crude_pct_of_capacity: float
    base_crude_kbd: float
    nodes: list[RefiningNode]
    streams: list[RefiningStream]
    units: list[RefiningUnit]
    products: list[RefiningProduct]
    total: RefiningProduct
    feeds: list[RefiningFeed]
    balance: RefiningBalance
    base_balance: RefiningBalance
    limits: list[RefiningLimit]
    blend: RefiningBlend
    base_blend: RefiningBlend
    crude: RefiningCrudeCard
    history: RefiningYieldCheck | None
    outside: list[RefiningOutside]
    notes: list[str]                        # what to know about this run
    doubts: list[str]                       # signs that the model fits this plant badly
    fit: RefiningFit | None
    method: list[str]
    limitations: list[str]
    other_classes: OtherClasses             # of the unit capacities, of the yields that EIA reported for the region, and of the usual run


#: The usual run stands beside yours. It stays an estimate when yours is a scenario.
USUAL_RUN = ("base_crude_kbd", "base_kbd", "base_charge_kbd", "base_load_pct", "base_pct_of_crude", "base_pct", "base_balance", "base_blend")
RUN_METHOD = (
    "Crude splits into cuts. Each cut goes to the units that can use it, in a fixed order, until they are full. What finds no room is sold or burnt.",
    "The usual run takes the latest weekly utilization of the region, the usual crude, and every unit at work.",
    "Unit capacities come from EIA's list. Yields, loads and blending rules come from public sources, each with a range. You can change every one of them.",
    "When a unit stops, the others take part of its feed, the plant trades unfinished oil, and it cuts crude for the rest.",
)


@router.post("/run", response_model=RefiningResult)
def run(repo: RepoAt, choice: RefiningChoice) -> RefiningResult:
    """Run a refinery, a region or a type of plant, next to its usual run. Every flow comes back for the diagram."""
    plant, base, settings = _chosen(repo, choice)
    changed = settings != base.settings
    now = P.run(plant, settings) if changed else base
    causes, before, binding = P.explain(base, now), {x.id for x in P.limits(base)}, P.limits(now)
    holds = {x.id for x in binding}
    old, new = {s.id: s.kbd for s in base.streams}, {s.id: s.kbd for s in now.streams}
    names = P.parameters(plant, settings.crude, settings.overrides)
    out = {u: x for u, x in settings.availability.items() if x < 1 and plant.capacity[u] > 0}
    return RefiningResult(
        headline=_headline(plant, base, now, changed), data_class=DataClass.SCENARIO if changed else DataClass.ESTIMATED, unit=KBD, plant=_about(plant), utilization=_rate(repo, plant, now, base), base_utilization=_rate(repo, plant, base, base),
        crude_kbd=now.balance.feed, crude_pct_of_capacity=100 * now.balance.feed / plant.calendar_kbd, base_crude_kbd=base.balance.feed,
        nodes=[RefiningNode(id=n, name=name, kind=kind, column=column, row=row, kbd=_through(now, n), base_kbd=_through(base, n)) for n, (name, kind, column, row) in P.NODES.items()],
        streams=[RefiningStream(id=s.id, source=s.source, target=s.target, material=s.material, name=s.name, group=s.group, kbd=x, base_kbd=old.get(s.id, 0.0)) for s in now.streams for x in (new[s.id],)],
        units=[RefiningUnit(id=u.id, name=u.name, exists=u.capacity > 0, counts="product" if u.id in P.PRODUCT_BASIS else "feed", capacity_kbd=u.capacity, running_pct=100 * out.get(u.id, 1.0), available_kbd=u.available,
                            limit_kbd=u.limit, charge_kbd=u.charge, base_charge_kbd=b.charge, load_pct=u.load, base_load_pct=b.load, waiting_kbd=u.waiting, gain_kbd=u.gain, bottleneck=u.id in holds) for u, b in zip(now.units, base.units)],
        products=[_product(p, name, base.products[p], now.products[p], (causes.settings[p], causes.unit[p], causes.crude[p]), base, now) for p, name in P.PRODUCTS.items()],
        total=_product("TOTAL", "All products", sum(base.products.values()), sum(now.products.values()), tuple(sum(x.values()) for x in (causes.settings, causes.unit, causes.crude)), base, now),
        feeds=[RefiningFeed(id=f, name=name, base_kbd=base.purchased[f], kbd=now.purchased[f], change_kbd=now.purchased[f] - base.purchased[f]) for f, name in P.FEEDS.items()],
        balance=_balance(now), base_balance=_balance(base), limits=[RefiningLimit(id=x.id, text=x.text, waiting_kbd=x.kbd, new=x.id not in before) for x in binding], blend=_blend(now), base_blend=_blend(base),
        crude=_crude_card(repo, plant, base, now), history=_history(repo, plant, base, now),
        outside=[RefiningOutside(id=k, name=names[k].name, value=settings.overrides[k], low=names[k].low, high=names[k].high, unit=names[k].unit) for k in now.outside],
        notes=_notes(repo, plant, base, now, out), doubts=_doubts(repo, plant, base), fit=region_fit(repo, plant.region), method=list(RUN_METHOD), limitations=list(P.LIMITATIONS),
        other_classes={"capacity_kbd": _capacity_class(plant), **dict.fromkeys(("low_pct", "middle_pct", "high_pct"), DataClass.DERIVED), **dict.fromkeys(USUAL_RUN, DataClass.ESTIMATED)})


def _capacity_class(plant: P.Plant) -> DataClass:
    """EIA reports the units of one refinery. A region is a sum, and a type is an average that takes the size you choose."""
    return {"refinery": DataClass.REPORTED, "region": DataClass.DERIVED}.get(plant.kind, DataClass.ESTIMATED)


def _who(plant: P.Plant) -> str:
    """The plant as the subject of a sentence."""
    return P.in_text(plant.region) if plant.kind == "region" else f"the average US {P.TYPE_NAMES[plant.id][0].lower()}{P.TYPE_NAMES[plant.id][1:]}" if plant.kind == "type" and plant.id != "us_average" else "the average US plant" if plant.kind == "type" else plant.name


def _percent(share: float) -> str:
    """A change in percent with its sign, and a true minus sign."""
    return f"{100 * share:+.0f}%".replace("-", "\u2212")


def _headline(plant: P.Plant, base: P.Result, now: P.Result, changed: bool) -> str:
    who, p = _who(plant), now.products
    if not changed:
        return (f"In the usual run, {who} turns {volume(now.balance.feed)} thousand b/d of crude into {volume(p['GASOLINE'])} of gasoline, {volume(p['DISTILLATE'])} of diesel and heating oil, "
                f"and {volume(p['JET'])} of jet fuel.")
    moves = sorted(((p[k] - base.products[k], k) for k in P.PRODUCTS), key=lambda x: -abs(x[0]))
    least = max(0.05, 0.0005 * base.balance.feed)
    parts = [f"{volume(abs(x))} {'more' if x > 0 else 'less'} {P.PRODUCTS[k][0].lower()}{P.PRODUCTS[k][1:]}" + (f" ({_percent(x / base.products[k])})" if base.products[k] > max(least, abs(x) / 10) else "") for x, k in moves[:3] if abs(x) >= least]
    crude = now.balance.feed - base.balance.feed
    if not parts:
        return f"Your changes leave the output of {who} as it is in the usual run."
    text = f"Against the usual run, {who} makes {C.listed(parts)}, in thousand b/d."
    return f"{text} It runs {volume(abs(crude))} {'more' if crude > 0 else 'less'} crude ({_percent(crude / base.balance.feed)})." if abs(crude) >= least else f"{text} It runs the same crude."


def _about(plant: P.Plant) -> RefiningPlant:
    listed, week = iso(plant.capacity_date), plant.calendar_from
    source = DataClass.REPORTED if plant.kind == "refinery" else DataClass.DERIVED
    text = {"refinery": "One refinery with the unit capacities that EIA reports.", "region": f"{plant.sites} refineries added together, as if they were one plant. Real sites cannot share feed so freely.",
            "type": f"The average of the {plant.sites} US refineries of this type, scaled to the size that you chose."}[plant.kind]
    return RefiningPlant(id=plant.id, name=plant.name, kind=plant.kind, region=plant.region, region_name=P.REGION_NAMES[plant.region], padd=plant.padd, sites=plant.sites, closed=list(plant.closed), note=text,
                         capacity=Quantity(value=plant.calendar_kbd, unit=KBD, data_class=DataClass.REPORTED if week else source, ref=series_ref(week[1], week[0]) if week else None, period=iso(week[0]) if week else listed,
                                           note="EIA's operable crude capacity of the region. EIA measures utilization against it." if week else "Crude capacity on a calendar day. EIA measures utilization against it."),
                         capacity_stream_day=Quantity(value=plant.stream_kbd, unit=KBD, data_class=source, period=listed, note="Crude capacity on a day without any stop. Unit loads use this basis."))


def _rate(repo: Repo, plant: P.Plant, result: P.Result, base: P.Result) -> Quantity:
    """The crude run in percent of capacity, with its source if it is the usual one."""
    pct = 100 * result.utilization
    if result is not base and abs(result.utilization - base.utilization) > 1e-9:
        return Quantity(value=pct, unit="%", data_class=DataClass.SCENARIO, note="Your setting. Percent of calendar-day capacity, before any outage.")
    if base.settings.utilization is None:
        return Quantity(value=pct, unit="%", data_class=DataClass.ESTIMATED, period=str(C.SET_YEAR), note=NO_WEEK)
    week, _, key = P.utilization(repo, plant.padd or plant.region)
    whose = plant.padd or plant.region
    own = plant.kind == "region" and plant.region == whose
    note = f"EIA's figure for {P.in_text(whose)} in the week to {day(week)}." + ("" if own else " A regional average applied to this plant." if plant.kind != "region" else " EIA has no weekly figure for a district.")
    return Quantity(value=pct, unit="%", data_class=DataClass.REPORTED if own else DataClass.ESTIMATED, ref=series_ref(key, week), period=iso(week), note=note)


def _through(r: P.Result, node: str) -> float:
    """What flows into a node, or out of it if it is a feed."""
    return sum(s.kbd for s in r.streams if (s.source if P.NODES[node][1] == "feed" else s.target) == node)


def _product(id: str, name: str, before: float, after: float, causes: tuple[float, float, float], base: P.Result, now: P.Result) -> RefiningProduct:
    return RefiningProduct(id=id, name=name, base_kbd=before, kbd=after, change_kbd=after - before, change_pct=100 * (after / before - 1) if before > 1e-6 else None, from_settings_kbd=causes[0], from_units_kbd=causes[1],
                           from_crude_kbd=causes[2], base_pct_of_crude=100 * before / base.balance.feed, pct_of_crude=100 * after / now.balance.feed if now.balance.feed > 0 else 0.0)


def _balance(r: P.Result) -> RefiningBalance:
    b = r.balance
    closes = abs(b.residual) <= 1e-6 * max(1.0, b.feed)
    gain = f"{volume(b.gain)} of volume gain" if b.gain >= 0 else f"{volume(-b.gain)} of volume loss"
    text = f"In: {volume(b.feed)} of crude, {volume(b.purchases)} of other feeds and {gain}. Out: {volume(b.products)} of products and {volume(b.losses)} burnt as fuel."
    return RefiningBalance(crude_kbd=b.feed, other_feeds_kbd=b.purchases, gain_kbd=b.gain, products_kbd=b.products, fuel_and_losses_kbd=b.losses, gap_kbd=b.residual, closes=closes,
                           text=f"{text} The two sides match." if closes else f"{text} The two sides differ by {b.residual:.3f}. This is an error in the model.")


def _blend(r: P.Result) -> RefiningBlend:
    out = any(x < 1 and r.plant.capacity[u] > 0 for u, x in r.settings.availability.items())
    return RefiningBlend(octane=r.octane, octane_min=P.setting(r, "outage_octane_min" if out else "octane_min"), vapor_pressure_psi=r.vapor_pressure, vapor_pressure_max_psi=P.setting(r, "vapor_pressure_max"), butane_pct=r.butane_pct,
                         high_sulfur_diesel_kbd=r.high_sulfur)


def _crude(record: dict) -> dict:
    return dict(id=record["id"], name=record["name"], gravity=record["api_gravity"]["mid"], sulfur=record["sulfur_wt_pct"]["mid"], basis=(basis := record.get("basis") or ("published" if record["kind"] == "assay" else "assumption")), note=record.get("note"),
                data_class=DataClass.REPORTED if basis == "published" else DataClass.ESTIMATED,
                source=file_source(record.get("source_id")))


def _of_plant(repo: Repo, plant: P.Plant, crude: str | None = None) -> dict:
    """The crude that a plant runs, with what its owner says about it."""
    record = _crude(P.crude_record(plant, crude))
    return {**record, "note": C.crude_note(repo, plant.id, record["note"])}


def _crude_card(repo: Repo, plant: P.Plant, base: P.Result, now: P.Result) -> RefiningCrudeCard:
    return RefiningCrudeCard(**_of_plant(repo, plant, now.settings.crude), cuts=[RefiningCut(id=c, name=name, pct=now.cuts[c], base_pct=base.cuts[c]) for c, name in P.CUTS.items()])


def _history(repo: Repo, plant: P.Plant, base: P.Result, now: P.Result) -> RefiningYieldCheck | None:
    rows, before = C.against_history(repo, now), {x.line: x.value for x in C.against_history(repo, base)}
    if not rows:
        return None
    where, outside = P.in_place(plant.region), [C.SHORT[x.line] for x in rows if x.outside]
    out = any(x < 1 and plant.capacity[u] > 0 for u, x in now.settings.availability.items())
    if plant.kind != "region":
        text = f"The range is that of {P.in_text(plant.region)} as a whole. One plant can lie outside it."
    elif outside:
        text = f"{C.listed(outside).capitalize()} {'lies' if len(outside) == 1 else 'lie'} outside the range of nine months in ten over the last ten years {where}. " + ("That is what an outage does." if out else "Few months in EIA's data look like this run, so treat it with care.")
    else:
        text = f"All three yields lie inside the range of nine months in ten over the last ten years {where}."
    return RefiningYieldCheck(region=plant.region, region_name=P.REGION_NAMES[plant.region], text=text,
                              rows=[RefiningYieldRow(id=x.line, name=C.LINES[x.line][0], base_pct=before[x.line], pct=x.value, low_pct=x.low, middle_pct=x.middle, high_pct=x.high, outside=x.outside) for x in rows])


OTHER_OIL = 0.5              # percent of the input of the crude units. Less than this needs no words


def _notes(repo: Repo, plant: P.Plant, base: P.Result, now: P.Result, out: dict[str, float]) -> list[str]:
    rows = []
    if plant.closed:
        rows.append(f"Left out, because it closed after EIA's list: {', '.join(plant.closed)}.")
    if base.settings.utilization is None:
        rows.append(NO_WEEK)
    if plant.kind == "region" and (other := P.other_oil(repo, plant.region)) is not None and other >= OTHER_OIL:
        rows.append(f"EIA's utilization counts all oil that goes through the crude units, and the crude run here does the same. Over the last 52 weeks, {other:.1f}% of it was not crude. EIA's own figure for crude input is that much lower.")
    rows += [f"EIA lists no {P.UNITS[u].lower()} here, so stopping it changes nothing." for u, x in now.settings.availability.items() if x < 1 and u not in out]
    rows += P.outage_notes(now)
    if plant.kind == "refinery":
        own = owner_report(repo, plant.id)
        rows += [x for x in (own.text if own else None, C.owner_text(repo)) if x]
    return rows + _past(repo)


def _doubts(repo: Repo, plant: P.Plant, base: P.Result) -> list[str]:
    rows = list(C.doubts(repo, base))
    if plant.kind == "refinery" and (gone := D.find(repo, plant.id).closed):
        rows.insert(0, f"This site closed in {P.month(gone)}. The run shows what its units could do before that.")
    return rows


# ---------------------------------------------------------------------------
# Economics: the request and the answer
# ---------------------------------------------------------------------------
class RefiningEdits(Model):
    """Your own prices, yields and costs. Everything left out keeps BARREL's value."""

    prices: Values = Field(default_factory=dict, description="$/bbl by item, such as GASOLINE, CRUDE or feed.isobutane")
    yields: Values = Field(default_factory=dict, description="Percent of crude by product, in place of the model's")
    transport: Finite | None = Field(None, description="Transport of crude to the refinery, $/bbl of crude")
    gas: Finite | None = Field(None, description="Natural gas, $ per thousand cubic feet")
    power: Finite | None = Field(None, description="Power, cents per kWh")
    operating: Finite | None = Field(None, description="Cash operating cost at the energy prices of 2025, $/bbl of total feed")
    variable_pct: Finite | None = Field(None, description="Share of operating cost that moves with throughput")
    turnaround: Finite = Field(0.0, description="Money set aside for large maintenance, $/bbl of total feed")
    credits: Finite | None = Field(None, description="Renewable fuel credits (RINs), $/bbl of gasoline and diesel")
    days: int = Field(1, description="Trading days to average for the prices")


class RefiningMoney(RefiningChoice, RefiningEdits):
    """A plant, its run, and your own prices, yields and costs."""


class RefiningMarginLine(Model):
    """One line from product worth down to cash margin. Costs are positive numbers with ``sign`` -1."""

    id: str
    name: str
    sign: Literal[1, -1, 0]                 # 1 is a result, -1 is taken away, 0 is a part of the lines above
    total: bool
    usual: float                            # $/bbl of crude
    now: float
    change: float
    now_per_feed: float                     # $/bbl of all feeds, the basis of company reports
    usual_day: float                        # thousand dollars a day
    now_day: float
    change_day: float


class RefiningContribution(Model):
    """What one product brings, in $/bbl of crude."""

    id: str
    name: str
    kbd: float
    pct_of_crude: float
    price: float
    kind: Literal["published", "proxy", "yours"]
    worth: float
    usual_worth: float
    share_of_worth_pct: Number
    above_crude: float                      # worth less the delivered cost of the same volume of crude


class RefiningPrice(Model):
    id: str
    name: str
    value: float                            # $/bbl
    cents_per_gallon: float
    usual: float
    low: Number
    high: Number
    kind: Literal["published", "proxy", "yours"]
    data_class: DataClass
    formula: str
    reason: str | None                      # why a proxy stands in
    date: str | None
    ref: str | None


class RefiningCost(Model):
    id: str
    name: str
    value: float
    usual: float
    low: Number
    high: Number
    unit: str
    yours: bool
    data_class: DataClass
    note: str
    source: RefinerySource | None


class RefiningRoute(Model):
    """A public tariff or freight cost for crude into the region. Send its cost as ``transport`` to use it."""

    id: str
    name: str
    low: float
    mid: float
    high: float
    basis: str
    usual: bool
    sources: list[RefinerySource]


class RefiningSensitivity(Model):
    """What one price does to the margin."""

    id: str
    name: str
    follows: list[str]                      # what moves with it
    per_dollar: float                       # change of the margin in $/bbl of crude, when the price rises by $1/bbl
    usual_move: Number                      # normal size of a move over 21 trading days, $/bbl
    effect: Number                          # change of the margin with such a rise


class RefiningQuality(Model):
    """What a small change in the quality of the crude does, at the same crude price."""

    id: str
    name: str
    now: float
    step: float
    unit: str
    product_worth: float                    # change, $/bbl of crude
    worth: float                            # change after other feeds and moving costs
    paid: Number                            # what importers paid for the same change
    note: str


class RefiningCrudeWorth(Model):
    """The same plant on another crude."""

    id: str
    name: str
    gravity: float
    sulfur: float
    product_worth: float
    worth: float                            # the most that the plant can pay for it against its usual crude
    paid: Number                            # what importers paid for this gravity against the usual one
    margin: float                           # gross margin if it costs the same as the usual crude
    margin_paid: Number                     # gross margin at the price that importers paid


class RefiningProxies(Model):
    """How much of the result rests on stand-in prices."""

    share_of_worth_pct: float
    cash_low: float                         # cash margin with every proxy at the low end of its range, $/bbl of crude
    cash_high: float
    text: str


class RefiningEconomics(Model):
    headline: str
    data_class: DataClass
    unit: str
    plant: RefiningPlant
    prices_date: str
    prices_text: str | None                 # what the prices are, if they are averages of a month and not the prices of a day
    price_days: int
    crude_kbd: float
    lines: list[RefiningMarginLine]
    products: list[RefiningContribution]
    feeds: list[RefiningContribution]
    prices: list[RefiningPrice]
    costs: list[RefiningCost]
    routes: list[RefiningRoute]
    break_even: Quantity
    proxies: RefiningProxies
    sensitivities: list[RefiningSensitivity]
    quality: list[RefiningQuality]
    crudes: list[RefiningCrudeWorth]
    crudes_note: str
    history: Line | None                    # gross margin of this run at the prices of past months
    percentile: Number                      # share of the months of the last ten years in ``history`` below the gross margin in ``lines``
    slate_error: Quantity
    notes: list[str]
    method: list[str]
    left_out: list[str]
    #: Of the crudes, from their assays, and of the lines at BARREL's own prices and costs, which stay estimates when you change one.
    other_classes: OtherClasses = {"gravity": DataClass.REPORTED, "sulfur": DataClass.REPORTED, **dict.fromkeys(("usual", "usual_day", "usual_worth"), DataClass.ESTIMATED)}


TOTALS = ("product_worth", "gross_margin", "contribution_margin", "cash_margin")
CRUDES_NOTE = ("Each crude runs at the same rate with every unit at work. The model does not count the cost of taking out more sulfur, wear by acid, or a unit that is too small for the crude. "
               "What importers paid comes from EIA's prices by gravity, which mix sweet and sour crude.")


def _edits(e: RefiningEdits) -> E.Edits:
    return E.Edits(e.prices, e.yields, e.operating, e.variable_pct, e.transport, e.gas, e.power, e.turnaround, e.days, e.credits)


@router.post("/economics", response_model=RefiningEconomics)
def economics(repo: RepoAt, choice: RefiningMoney) -> RefiningEconomics:
    """What the products are worth, what the feed costs, what is left, and what moves it."""
    plant, _, settings = _chosen(repo, choice)
    e = E.evaluate(repo, plant, settings, _edits(choice))
    book, now = e.terms.prices, e.now
    past = E.history(repo, e.run, book, now.per["gross_margin"], e.edits)
    used = [E.CRUDE, *P.PRODUCTS, *(E.FEED + f for f in P.FEEDS if f != "hydrogen")]
    way = E.usual_route(book.padd)
    mine = lambda x: DataClass.SCENARIO if x else DataClass.ESTIMATED
    return RefiningEconomics(
        headline=E.headline(e), data_class=mine(e.changed), unit=BBL, plant=_about(plant), prices_date=iso(book.board.date), prices_text=book.board.average, price_days=e.edits.days, crude_kbd=now.crude_kbd,
        lines=[_line(id, name, e.usual, now) for id, name in E.LINES.items()], products=[_contribution(x, u, e) for x, u in zip(now.products, e.usual.products)], feeds=[_contribution(x, u, e) for x, u in zip(now.feeds, e.usual.feeds) if x.id != "hydrogen"],
        prices=[_price(book.line(i)) for i in used], costs=[_cost(c) for c in e.cost.values()],
        routes=[RefiningRoute(id=r.id, name=E.route_name(r), low=r.cost.span.low, mid=r.cost.span.mid, high=r.cost.span.high, basis=logistics.BASIS[r.cost.basis], usual=r.id == way.id,
                              sources=[RefinerySource(id=s["id"], publisher=s["publisher"], title=s["title"], url=s["url"], published=s["date"]) for s in logistics.book().cite(r.cost.source_ids)]) for r in E.routes(book.padd)],
        break_even=Quantity(value=e.break_even, unit="$/bbl", data_class=mine(e.changed), period=iso(book.board.date), note="Cost of crude at the refinery gate at which the cash margin is zero, while all other prices stay."),
        proxies=_proxies(e), sensitivities=[RefiningSensitivity(id=x.id, name=x.name, follows=[E.item_name(i) for i in x.follows], per_dollar=x.per_dollar, usual_move=x.usual_move, effect=x.effect) for x in E.sensitivities(repo, e.run, e.terms)],
        quality=[RefiningQuality(**{k: getattr(x, k) for k in RefiningQuality.model_fields}) for x in E.quality(repo, plant, e.settings, e.terms)],
        crudes=[RefiningCrudeWorth(**{k: getattr(x, k) for k in RefiningCrudeWorth.model_fields}) for x in E.crude_worths(repo, plant, e.settings, e.terms)], crudes_note=CRUDES_NOTE,
        history=Line(id="gross_margin", name="Gross margin of this run at past prices", unit=BBL, data_class=mine(e.changed), dates=[iso(m) for m in past.months], values=list(past.margin),
                     note="Today's volumes at the average prices of each month. It shows what prices did, not what the plant earned. Renewable fuel credits are not taken away, also not out of stand-in prices, because BARREL has no figure for them before 2024. The last month covers only the days so far.") if past.months else None, percentile=past.percentile,
        slate_error=Quantity(value=E.slate_error(repo, e.edits.days), unit=BBL, data_class=DataClass.ESTIMATED, note=f"The model's US products of 2025 are worth this much more than EIA's, at these prices{' and after renewable fuel credits' if E.usual_credit(repo) else ''}. This is the part of the bias of the margin that comes from the yields. Hub prices and average costs add more."),
        notes=_money_notes(repo, e), method=E.method(repo), left_out=E.left_out(repo))


def _line(id: str, name: str, usual: E.Worth, now: E.Worth) -> RefiningMarginLine:
    return RefiningMarginLine(id=id, name=name, sign=1 if id in TOTALS else 0 if id in E.PARTS else -1, total=id in TOTALS, usual=usual.per[id], now=now.per[id], change=now.per[id] - usual.per[id], now_per_feed=now.per_feed[id],
                              usual_day=usual.day[id], now_day=now.day[id], change_day=now.day[id] - usual.day[id])


def _contribution(x: E.Item, usual: E.Item, e: E.Economics) -> RefiningContribution:
    item = x.id if x.id in P.PRODUCTS else E.FEED + x.id
    delivered, share = e.terms.prices.value(E.CRUDE) + e.terms.transport, x.kbd / e.now.crude_kbd
    whole = e.now.per["product_worth"]
    return RefiningContribution(id=item, name=E.item_name(item), kbd=x.kbd, pct_of_crude=100 * share, price=x.price, kind=e.terms.prices.line(item).kind, worth=x.per_barrel, usual_worth=usual.per_barrel,
                                share_of_worth_pct=100 * x.per_barrel / whole if whole > 0 and item in P.PRODUCTS else None, above_crude=share * (x.price - delivered))


def _price(p: E.Price) -> RefiningPrice:
    # One of EIA's averages stands in for a price at a place, and the reader can still open it.
    one = p.legs[0][0] if len(p.legs) == 1 and (p.kind == "published" or p.legs[0][0] in E.US and p.legs[0][1] == 1 and p.kind != "yours") else None
    return RefiningPrice(id=p.item, name=p.name, value=p.value, cents_per_gallon=p.cents_per_gallon, usual=p.usual, low=p.low, high=p.high, kind=p.kind, data_class={"published": DataClass.REPORTED, "proxy": DataClass.ESTIMATED}.get(p.kind, DataClass.SCENARIO),
                         formula=p.formula, reason=p.reason, date=iso(p.date), ref=series_ref(E.price_key(one), p.date) if one else None)


def _cost(c: E.Cost) -> RefiningCost:
    transport = logistics.book().cite([c.source] if c.source else [])
    source = RefinerySource(id=c.source, publisher=transport[0]["publisher"], title=transport[0]["title"], url=transport[0]["url"], published=transport[0]["date"]) if transport else file_source(c.source)
    return RefiningCost(id=c.id, name=c.name, value=c.value, usual=c.usual, low=c.low, high=c.high, unit=c.unit, yours=c.yours, note=c.note, source=source,
                        data_class=DataClass.SCENARIO if c.yours else DataClass.REPORTED if c.basis in ("tariff", "owner") else DataClass.DERIVED if c.basis == "derived" else DataClass.ESTIMATED)


def _proxies(e: E.Economics) -> RefiningProxies:
    x, now = E.proxy_range(e.run, e.terms), e.now.per["cash_margin"]
    why = "averages for the whole country or on stand-ins, because this public edition has no spot prices" if e.terms.prices.board.average else None
    text = f"{x.share:.0f}% of the product worth {f'rests on {why}' if why else 'uses stand-in prices, because EIA publishes none for that product or place'}. With all of them at one end of their range, the cash margin is {E.money(x.low)} or {E.money(x.high)} in place of {E.money(now)}."
    return RefiningProxies(share_of_worth_pct=x.share, cash_low=x.low, cash_high=x.high, text=text)


def _money_notes(repo: Repo, e: E.Economics) -> list[str]:
    rows = [f"Prices are the average of {e.edits.days} trading days."] if e.edits.days > 1 else []
    if e.edits.yields:
        made, gave = sum(e.run.products.values()), sum(x.kbd for x in e.now.products)
        rows.append(f"Your yields add up to {100 * gave / e.now.crude_kbd:.1f}% of crude. The model's add up to {100 * made / e.now.crude_kbd:.1f}%. BARREL does not balance yours.")
    if any(x < 1 for x in e.settings.availability.values()):
        rows.append("The margin of an outage leaves out repairs, extra gas for fuel, and products that the owner has to buy to meet contracts.")
    if (owed := e.now.per["credits"]) >= 0.005:
        rows.append(f"The costs that move with throughput hold {E.money(owed)} for renewable fuel credits (RINs): {E.money(e.terms.credits)} for each barrel of gasoline and diesel.")
    if e.plant.kind == "refinery" and (single := E.owner_margin_text(repo)):
        rows.append(single)
    return rows + _past(repo)


# ---------------------------------------------------------------------------
# Plants side by side
# ---------------------------------------------------------------------------
class RefiningCompare(Model):
    """Which plants to put side by side: the simple, cracking and coking type, and one of your choice."""

    region: str = Field("P3", max_length=8, description="Whose prices and usual crude all plants get")
    types: list[TypeId] = Field(default_factory=lambda: ["simple", "conversion", "complex"], max_length=5)
    refinery: str | None = Field(None, max_length=80, description="A refinery to show beside them, on the same crude")
    crude: str | None = Field(None, max_length=60)
    utilization_pct: Finite | None = None
    prices: Values = Field(default_factory=dict)
    transport: Finite | None = None
    gas: Finite | None = None
    power: Finite | None = None
    credits: Finite | None = None
    days: int = 1


class RefiningCompared(Model):
    id: str
    name: str
    what: str
    sites: int
    capacity_kbd: float
    capacity_kbd_class: DataClass


class RefiningCompareLine(Model):
    """One row of the table. ``values`` follows the order of ``plants``."""

    id: str
    name: str
    total: bool
    values: list[Number]


class RefiningComparison(Model):
    headline: str
    data_class: DataClass
    prices_date: str
    prices_text: str | None
    region_name: str
    crude: RefiningCrude
    utilization_pct: float
    plants: list[RefiningCompared]
    margin: list[RefiningCompareLine]       # $/bbl of crude
    yields: list[RefiningCompareLine]       # percent of crude
    units: list[RefiningCompareLine]        # capacity in percent of the crude unit
    margin_unit: str
    yields_unit: str
    units_unit: str
    notes: list[str]
    method: list[str]
    left_out: list[str]


COMPARE_METHOD = (
    "Each type is the average of all US refineries of that type, from EIA's capacity list. All plants run the same crude at the same rate and sell at the same prices.",
    "Operating cost differs by type. It comes from company reports and is an assumption with a range.",
)


@router.post("/compare", response_model=RefiningComparison)
def compare(repo: RepoAt, choice: RefiningCompare) -> RefiningComparison:
    """Simple, cracking and coking plants side by side, with the same crude, rate and prices."""
    lib = P.library()
    if choice.region not in lib.regions:
        raise LookupError(f"The process model has no averages for the region {choice.region}. Choose the US, a PADD or one of EIA's refining districts.")
    if not choice.types and not choice.refinery:
        raise ValueError("Choose at least one plant.")
    crude = choice.crude or lib.regions[choice.region]["crude_id"]
    plants = [P.Plant.of_type(t, 100.0, choice.region) for t in dict.fromkeys(choice.types)] + ([P.Plant.from_refinery(repo, choice.refinery)] if choice.refinery else [])
    region = choice.region if choice.region == "US" or choice.region[0] == "P" else E.padd_of(P.Plant.of_type("us_average", 100.0, choice.region))
    rate = choice.utilization_pct / 100 if choice.utilization_pct is not None else P.usual_utilization(repo, replace(plants[0], padd=region))
    same = E.book(repo, P.Plant.of_type("us_average", 100.0, region), lib.crudes[crude], E.Edits(days=choice.days)).value(E.CRUDE) if crude in lib.crudes else 0.0       # one price of that crude for every plant
    edits = E.Edits(prices={E.CRUDE: same, **choice.prices}, transport=choice.transport, gas=choice.gas, power=choice.power, days=choice.days, credits=choice.credits)
    found = [E.evaluate(repo, p if p.kind == "type" else replace(p, padd=region), P.Settings(rate, crude), edits) for p in plants]
    cash = [e.now.per["cash_margin"] for e in found]
    best, worst = max(range(len(found)), key=cash.__getitem__), min(range(len(found)), key=cash.__getitem__)
    called = lambda p: p.name if p.kind == "refinery" else f"the {p.name[0].lower() if p.id != 'us_average' else p.name[0]}{p.name[1:]}"
    own = bool(choice.prices) or any(x is not None for x in (choice.transport, choice.gas, choice.power, choice.credits))
    text = f"{E.at_prices(found[0].terms.prices.board, own)}, {called(plants[best])} {'keeps' if cash[best] >= 0 else 'loses'} {E.money(abs(cash[best]))} for each barrel of crude"
    text += f", {E.money(cash[best] - cash[worst])} {'more' if cash[best] >= 0 else 'less'} than {called(plants[worst])}." if len(found) > 1 else "."
    row = lambda id, name, values, total=False: RefiningCompareLine(id=id, name=name, total=total, values=values)
    proxies = [E.proxy_range(e.run, e.terms) for e in found]
    rests = "rests on averages for the whole country or on stand-ins" if found[0].terms.prices.board.average else "uses stand-in prices"
    notes = [f"{p.name}: {x.share:.0f}% of the product worth {rests}, so the cash margin can lie between {E.money(x.low)} and {E.money(x.high)}." for p, x in zip(plants, proxies) if x.share >= 20]
    notes += _past(repo)
    yours = own or bool(choice.crude) or choice.utilization_pct is not None
    return RefiningComparison(
        headline=text, data_class=DataClass.SCENARIO if yours else DataClass.ESTIMATED, prices_date=iso(found[0].terms.prices.board.date), prices_text=found[0].terms.prices.board.average, region_name=P.REGION_NAMES[choice.region], crude=RefiningCrude(**_crude(P.crude_record(plants[0], crude))),
        utilization_pct=100 * found[0].run.utilization, plants=[RefiningCompared(id=p.id, name=p.name, what=lib.types[p.id]["definition"] if p.kind == "type" else D.CLASSES[D.find(repo, p.id).kind][1], sites=p.sites, capacity_kbd=p.calendar_kbd, capacity_kbd_class=_capacity_class(p)) for p in plants],
        margin=[row(k, name, [e.now.per[k] for e in found], k in TOTALS) for k, name in E.LINES.items()] + [row("cash_low", "Cash margin, stand-in prices at the low end", [x.low for x in proxies]), row("cash_high", "Cash margin, stand-in prices at the high end", [x.high for x in proxies])],
        notes=notes, yields=[row(p, name, [100 * e.run.products[p] / e.run.balance.feed for e in found]) for p, name in P.PRODUCTS.items()],
        units=[row(u, name, [100 * p.capacity[u] / p.stream_kbd for p in plants]) for u, name in P.UNITS.items()], margin_unit=BBL, yields_unit="% of crude", units_unit="% of the crude unit", method=list(COMPARE_METHOD), left_out=E.left_out(repo))


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
class RefiningParameter(Model):
    """One number that the model uses. Send your own value under its id in ``overrides``."""

    id: str
    group: str
    name: str
    value: float
    low: Number
    high: Number
    unit: str
    basis: str                              # published | assumption
    data_class: DataClass
    source: str | None                      # id in ``sources``
    note: str | None
    process: str | None                     # the unit that it belongs to


class RefiningName(Model):
    id: str
    name: str


class RefiningType(RefiningName):
    what: str
    sites: int


class RefiningUnitName(RefiningName):
    capacity_kbd: float
    counts: Literal["feed", "product"]
    data_class: DataClass


class RefiningParameters(Model):
    plant: RefiningPlant
    groups: list[RefiningName]
    parameters: list[RefiningParameter]
    sources: list[RefinerySource]
    usual_crude: RefiningCrude              # what the plant runs if you choose none
    crudes: list[RefiningCrude]
    units: list[RefiningUnitName]
    types: list[RefiningType]
    regions: list[RefiningName]
    products: list[RefiningName]
    feeds: list[RefiningName]
    colours: list[RefiningName]             # colour groups of the streams
    shift: list[RefiningName]               # settings that the shift between gasoline and diesel moves
    checked: str                            # the day on which people last checked the file
    note: str


GROUPS = {"operation": "Unit loads and settings", "crude": "Crude cuts", "yields": "Unit yields", "blending": "Blending rules", "purchases": "Bought feeds", "outage": "Outage rules"}
COLOURS = {"crude": "Crude", "light_ends": "Propane and butanes", "naphtha": "Naphtha", "gasoline": "Gasoline parts", "jet": "Kerosene", "distillate": "Diesel", "gasoil": "Gasoil", "residue": "Residue", "coke": "Coke", "fuel": "Refinery fuel",
           "hydrogen": "Hydrogen", "other": "Sulfur"}
PARAMETERS_NOTE = "A published value comes from the source beside it. An assumption is BARREL's choice, with the reason in its note. If you change one cut or yield, the others of the same group move so that the total stays the same."


@router.get("/parameters", response_model=RefiningParameters)
def parameters(repo: RepoAt, refinery: str | None = Query(None, max_length=80), region: str | None = Query(None, max_length=8), type: TypeId | None = Query(None), crude: str | None = Query(None, max_length=60)) -> RefiningParameters:
    """Every number that the model uses for a plant, with its range and source, and every choice for a run."""
    return send(_parameters_kept(repo, refinery, region if region or refinery or type else "US", type, crude))


@remembered(64)  # as it is sent, like ``answer`` in ``deps.py``. As a model, each answer takes 0.4 MB
def _parameters_kept(repo: Repo, refinery: str | None, region: str | None, type_id: str | None, crude: str | None) -> bytes:
    return pack(_parameters(repo, refinery, region, type_id, crude))


def _parameters(repo: Repo, refinery: str | None, region: str | None, type_id: str | None, crude: str | None) -> RefiningParameters:
    if sum(x is not None for x in (refinery, region, type_id)) != 1:
        raise ValueError("Choose one plant: a refinery, a region or a type.")
    plant, _ = _start(repo, refinery, region, type_id, 100.0)
    lib, rows = P.library(), P.parameters(plant, crude).values()
    names = lambda d: [RefiningName(id=k, name=v) for k, v in d.items()]
    return RefiningParameters(
        plant=_about(plant), groups=names(GROUPS), usual_crude=RefiningCrude(**_of_plant(repo, plant)), crudes=[RefiningCrude(**_crude(c)) for c in lib.crudes.values()], checked=lib.raw["as_of"], note=PARAMETERS_NOTE,
        parameters=[RefiningParameter(id=p.id, group=p.group, name=p.name, value=p.value, low=p.low, high=p.high, unit=p.unit, basis=p.basis, data_class=DataClass.DERIVED if p.basis == "published" else DataClass.ESTIMATED, source=p.source,
                                      note=p.note, process=p.process) for p in rows],
        sources=[x for i in dict.fromkeys(p.source for p in rows) if (x := file_source(i))],
        units=[RefiningUnitName(id=u, name=name, capacity_kbd=plant.capacity[u], counts="product" if u in P.PRODUCT_BASIS else "feed", data_class=_about(plant).capacity.data_class) for u, name in P.UNITS.items()],
        types=[RefiningType(id=t, name=name, what=lib.types[t]["definition"], sites=lib.types[t]["refineries"]) for t, name in P.TYPE_NAMES.items()], regions=names(P.REGION_NAMES), products=names(P.PRODUCTS), feeds=names(P.FEEDS),
        colours=names(COLOURS), shift=[RefiningName(id=k, name=P.parameters(plant, crude)[k].name) for k in P.SHIFT])


# ---------------------------------------------------------------------------
# Calibration
# ---------------------------------------------------------------------------
class RefiningCheck(Model):
    """The model's yield against EIA's for one region, year and product, in percent. ``gap`` is in percentage points."""

    region: str
    region_name: str
    year: int
    role: Literal["earlier", "set", "later"]        # set: the year on which the model was set
    months: int
    id: str
    name: str
    main: bool
    eia: float
    model: float
    gap: float
    year_before: Number                     # EIA's yield a year earlier
    us_average: Number                      # EIA's yield for the whole US in the same year


class RefiningScore(Model):
    """Average size of the miss over the five PADDs in one year, in percentage points, next to two simple guesses."""

    year: int
    role: Literal["earlier", "set", "later"]
    months: int
    id: str
    name: str
    main: bool
    model: float
    bias: float                             # average miss with its sign
    year_before: Number                     # miss of someone who repeats last year's yields
    us_average: Number                      # miss of someone who uses the US yields everywhere


class RefiningMisfit(Model):
    """A yield of the chosen region that has missed EIA's by a point or more on average, and the setting that would help most inside its range. BARREL does not move it."""

    id: str
    name: str
    gap: float                              # average miss, in points
    left: float                             # what the setting would leave of it
    closes: bool
    setting: str | None                     # id in /refining/parameters
    setting_name: str | None
    usual: Number                           # value in use
    at: Number                              # value that would help most
    low: Number
    high: Number
    unit: str | None
    text: str


class RefiningVerdict(Model):
    headline: str
    points: list[str]
    weak: list[str]


class RefiningCalibration(Model):
    available: bool
    reason: str | None                      # why there is no check, or no verdict, and what to do
    data_class: DataClass
    region: str
    region_name: str
    year: int | None
    years: list[int]
    last_month: str | None
    regions: list[RefiningCheck]            # every region in the chosen year
    history: list[RefiningCheck]            # the chosen region in every year
    scores: list[RefiningScore]
    sites: list[RefiningCheck]              # every refinery run on its own, then added up by PADD
    sites_note: str
    owners: list[RefiningOwnerCheck]        # single refineries whose owners publish yields
    owners_note: str
    misfits: list[RefiningMisfit]           # lasting misses of the chosen region, largest first
    misfits_note: str
    fits: list[RefiningFit]
    verdict: RefiningVerdict | None
    roles: list[RefiningName]
    method: list[str]
    limitations: list[str]
    other_classes: OtherClasses = dict.fromkeys(("eia", "year_before", "us_average"), DataClass.DERIVED)        # averages of EIA's monthly yields, weighted by barrels


ROLES = {"earlier": "Before 2025. The model keeps the settings of 2025.", "set": "2025. The model was set on this year, so its errors flatter the model.", "later": "After 2025. No setting was tuned on these months, so this is the real test."}
SITES_NOTE = "Every refinery runs on its own with its usual settings. The sum by PADD stands against EIA's yields of 2025. Real sites sell unfinished oil to each other. Runs of single sites cannot show that, so the sum holds too much fuel oil."
OWNERS_NOTE = ("EIA publishes no yields for one refinery, but a few owners do. This is the only direct test of the estimates for a single site. The model runs with its usual settings. The figures led BARREL to two rules: "
               "the refinery in Hawaii runs average crude, and sites without a vacuum unit crack the bottoms of their crude unit. No setting was fitted to them. Owners count naphtha as a part of gasoline, so the check adds the model's naphtha for sale to its gasoline.")


@router.get("/calibration", response_model=RefiningCalibration)
def calibration(repo: RepoAt, region: str = Query("US", max_length=8, description="Region for the history: US, a PADD or a refining district"),
                year: int | None = Query(None, ge=1990, le=2100, description="Year for the table of regions. Leave out for the latest")) -> RefiningCalibration:
    """The model's yields against EIA's, by region, year and product, with every miss."""
    return send(_calibration_kept(repo, region, year))


@remembered(24)  # as it is sent, like ``answer`` in ``deps.py``
def _calibration_kept(repo: Repo, region: str, year: int | None) -> bytes:
    return pack(_calibration(repo, region, year))


def _calibration(repo: Repo, region: str, year: int | None) -> RefiningCalibration:
    if region not in P.REGION_NAMES:
        raise LookupError(f"The process model has no averages for the region {region}. Choose the US, a PADD or one of EIA's refining districts.")
    known, years = C.cases(repo, "US"), C.years(repo)
    if years and year is not None and year not in years:
        raise LookupError(f"The check covers {years[0]} to {years[-1]}. Choose one of these years.")
    year = year or (years[-1] if years else None)
    checked = lambda r: RefiningCheck(region=r.region, region_name=P.REGION_NAMES[r.region], year=r.year, role=C.role(r.year), months=C.cases(repo, r.region)[r.year].months, id=r.line, name=C.LINES[r.line][0], main=r.line in C.MAIN, eia=r.eia, model=r.model,
                                      gap=r.gap, year_before=r.year_before, us_average=r.us_average)
    verdict, every = C.verdict(repo) if years else None, C.years(repo, region)
    return RefiningCalibration(
        available=bool(years), reason=(None if verdict else NO_TEST) if years else I.NOT_BUILT if I.load() is None else "This view has no month with yields and refinery inputs from EIA. Choose a later date.", data_class=DataClass.ESTIMATED if years else DataClass.UNAVAILABLE,
        region=region, region_name=P.REGION_NAMES[region], year=year, years=years, last_month=iso(known[years[-1]].last_month) if years else None,
        regions=[checked(r) for g in C.REGIONS for r in (C.check(repo, g, year) if year else ())], history=[checked(r) for y in every for r in C.check(repo, region, y)],
        scores=[RefiningScore(year=y, role=C.role(y), months=known[y].months, id=k, name=C.LINES[k][0], main=k in C.MAIN, model=x.model, bias=x.bias, year_before=x.year_before, us_average=x.us_average) for y in years for k, x in C.padd_score(repo, y).items()],
        sites=[checked(r) for r in C.sites_added(repo)], sites_note=SITES_NOTE, owners=owner_checks(repo), owners_note=OWNERS_NOTE, misfits=[_misfit(m) for m in C.misfits(repo, region)] if every else [], misfits_note=C.MISFITS_NOTE, fits=[f for g in C.REGIONS if (f := region_fit(repo, g))],
        verdict=RefiningVerdict(headline=verdict.headline, points=list(verdict.points), weak=list(verdict.weak)) if verdict else None, roles=[RefiningName(id=k, name=v) for k, v in ROLES.items()], method=list(C.METHOD),
        limitations=[*([late] if (late := C.behind(repo)) else []), *C.LIMITATIONS])


def _misfit(m: C.Misfit) -> RefiningMisfit:
    p = m.setting
    return RefiningMisfit(id=m.line, name=C.LINES[m.line][0], gap=m.gap, left=m.left, closes=m.closes, setting=p.id if p else None, setting_name=p.name if p else None, usual=p.value if p else None, at=m.at, low=p.low if p else None,
                          high=p.high if p else None, unit=p.unit if p else None, text=m.text)
