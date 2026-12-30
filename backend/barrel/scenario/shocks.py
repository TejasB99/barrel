"""What a scenario contains, its assumptions, and how each shock changes the flows.

1. ``Scenario`` is what the browser sends and what a saved file holds: shocks, responses
   and the assumptions the user changed.
2. ``Book`` collects every assumption a run uses, each with a low, a central and a high
   value, its class and where it comes from. ``Cases`` turns the book into numbers: one
   central case, each assumption alone at its low and high value, and random draws.
3. ``compile_shock`` turns a shock into signed changes to named baseline flows. It never
   touches stocks. The engine does that.

Three rules hold everywhere. A refinery loss reaches products only through yields. A change to
a movement between regions changes both ends by the same amount. Two shocks that stop the same
refinery on the same days take each barrel once.
"""

from __future__ import annotations

import functools
import re
import zlib
from copy import copy
from dataclasses import dataclass, field, replace
from datetime import date
from itertools import combinations
from typing import Annotated, Any, Callable, Literal, Union, get_args

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from ..analytics.lineage import series_ref
from ..core.taxonomy import CORE_PRODUCTS, PADDS, REGIONS, DataClass, region_name
from ..store.repo import Repo
from . import evidence as E
from .baseline import MAX_DAYS, Baseline
from .evidence import plain_date

SEED = 20261218                 # fixed, so the same scenario always gives the same answer
MAX_SHOCKS = 12
MAX_UNITS = 4                   # units of one refinery that can be out in one scenario, each with dates of its own
FUELS = ("GASOLINE", "DISTILLATE", "JET")
P = {p: i for i, p in enumerate(CORE_PRODUCTS)}
R = {r: i for i, r in enumerate(PADDS)}

FUEL = {"GASOLINE": "gasoline", "DISTILLATE": "distillate", "JET": "jet fuel", "CRUDE": "crude"}
PLACE = {"P1": "the East Coast", "P2": "the Midwest", "P3": "the Gulf Coast", "P4": "the Rocky Mountains", "P5": "the West Coast", "US": "the United States"}


def area_name(region: str) -> str:
    """Region as an adjective: "East Coast"."""
    return REGIONS[region].short


# ---------------------------------------------------------------------------
# 1. The scenario
# ---------------------------------------------------------------------------
Padd = Literal["P1", "P2", "P3", "P4", "P5"]
Area = Literal["US", "P1", "P2", "P3", "P4", "P5"]
MarketProduct = Literal["GASOLINE", "DISTILLATE", "JET", "CRUDE"]
SizeUnit = Literal["kb/d", "%"]


class Spec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


def number(default: Any, title: str, unit: str, low: float, high: float, about: str = "", pct: tuple[float, float] | None = None) -> Any:
    """A numeric input. The limits drive both the checks and the form on screen."""
    extra: dict[str, Any] = {"unit": unit, "low": low, "high": high}
    if pct:
        extra |= {"pct_low": pct[0], "pct_high": pct[1]}
    return Field(default, title=title, description=about or None, json_schema_extra=extra)


CUT = dict(low=0.1, high=10_000, pct=(0.1, 100))
SWING = dict(low=-10_000, high=10_000, pct=(-100, 200))


class Timing(Spec):
    id: str = Field("", title="Id", description="Your own short id, such as s1. Keep it the same when you edit the shock, so that changed assumptions stay attached.")
    label: str = Field("", title="Name", description="Leave out to let BARREL describe the shock.")
    enabled: bool = Field(True, title="On")
    start: date | None = Field(None, title="Start", description="First day of the shock. Leave out for two weeks after the latest stocks.")
    days: int = number(14, "Length", "days", 1, 180, "Days at full size, before any recovery.")
    recovery: Literal["immediate", "linear", "gradual"] = Field(
        "immediate", title="Recovery", description="Linear returns the same amount each day. Gradual returns fast at first and slowly at the end, as Gulf Coast plants did after past storms.")
    recovery_days: int = number(0, "Recovery length", "days", 0, 180)


class RefineryOutage(Timing):
    """Crude runs stop at one plant, or at a hypothetical plant of a given size."""

    type: Literal["refinery_outage"] = "refinery_outage"
    region: Padd = Field("P3", title="Region", description="Ignored when you choose a refinery.")
    refinery_id: str | None = Field(None, title="Refinery")
    capacity_kbd: float | None = number(None, "Crude capacity", "kb/d", 1, 2_000, "Needed unless you choose a refinery.")
    share_pct: float = number(100.0, "Share of the plant that stops", "%", 0.1, 100)
    utilization_pct: float | None = number(None, "Utilization before the outage", "%", 1, 110, "Leave out for the region's latest four-week average.")


class UnitOutage(Timing):
    """One process unit stops and the rest of the plant keeps running. Uses BARREL's refinery process model."""

    type: Literal["unit_outage"] = "unit_outage"
    region: Padd = Field("P3", title="Region", description="Ignored when you choose a refinery.")
    refinery_id: str | None = Field(None, title="Refinery")
    capacity_kbd: float | None = number(None, "Crude capacity", "kb/d", 1, 2_000, "Size of a hypothetical plant with the region's average mix of units. Leave out for a real refinery.")
    unit: str = Field("FCC", title="Unit", description="FCC, HCU (hydrocracker), COKER, REFORMER and so on.")
    available_pct: float = number(0.0, "Share of the unit still running", "%", 0, 99)
    utilization_pct: float | None = number(None, "Utilization before the outage", "%", 1, 110)
    crude: str | None = Field(None, title="Crude type", description="A crude type known to the process model. Leave out for its default.")


class UtilizationCut(Timing):
    """Refineries across a region run less."""

    type: Literal["utilization_cut"] = "utilization_cut"
    region: Padd = Field("P3", title="Region")
    points: float = number(5.0, "Fall in utilization", "points", 0.1, 100)


class CorridorCut(Timing):
    """Less product or crude moves from one region to another. The volume stays at the origin."""

    type: Literal["corridor_cut"] = "corridor_cut"
    destination: Padd = Field("P1", title="To")
    origin: Literal["ANY", "P1", "P2", "P3", "P4", "P5"] = Field("ANY", title="From", description="ANY spreads the cut over every origin, in proportion to its baseline movement.")
    product: MarketProduct = Field("DISTILLATE", title="Product")
    mode: Literal["all", "pipeline", "marine", "rail"] = Field("all", title="Mode")
    size: float = number(100.0, "Size of the cut", "kb/d", **CUT)
    unit: SizeUnit = Field("kb/d", title="Unit")


class ImportCut(Timing):
    """Fewer barrels arrive from abroad, and they do not come later."""

    type: Literal["import_cut"] = "import_cut"
    region: Padd = Field("P1", title="Region")
    product: MarketProduct = Field("GASOLINE", title="Product")
    size: float = number(100.0, "Size of the cut", "kb/d", **CUT)
    unit: SizeUnit = Field("kb/d", title="Unit")


class ImportDelay(Timing):
    """Cargoes due in the window arrive late. The total stays the same."""

    type: Literal["import_delay"] = "import_delay"
    region: Padd = Field("P1", title="Region")
    product: MarketProduct = Field("GASOLINE", title="Product")
    delay_days: int = number(10, "How late they arrive", "days", 1, 90)
    share_pct: float = number(100.0, "Share of imports that is late", "%", 0.1, 100)


class ExportChange(Timing):
    """Exports rise, or fall if the size is negative."""

    type: Literal["export_change"] = "export_change"
    region: Padd = Field("P3", title="Region")
    product: MarketProduct = Field("DISTILLATE", title="Product")
    size: float = number(200.0, "Extra exports", "kb/d", **SWING)
    unit: SizeUnit = Field("kb/d", title="Unit")


class DemandChange(Timing):
    """Demand rises, or falls if the size is negative."""

    type: Literal["demand_change"] = "demand_change"
    region: Padd = Field("P1", title="Region")
    product: MarketProduct = Field("GASOLINE", title="Product")
    size: float = number(5.0, "Extra demand", "kb/d", **SWING)
    unit: SizeUnit = Field("%", title="Unit")


class ColdSnap(Timing):
    """Colder weather than normal raises heating demand. BARREL measures the effect from past winters."""

    type: Literal["cold_snap"] = "cold_snap"
    region: Padd = Field("P1", title="Region")
    product: Literal["DISTILLATE", "JET"] = Field("DISTILLATE", title="Product")
    degrees: float = number(10.0, "Degrees colder than normal", "°F", 0.5, 40, "Average over each day. One degree is one extra heating degree day a day.")


class Hurricane(Timing):
    """A storm that hits plants, ports, pipelines and offshore output together. Each part is a share of its baseline flow.

    The length and recovery describe the refineries. Everything else is down for the same time and
    then returns in ``other_recovery_days``, because past storms closed ports for less time than plants.
    """

    type: Literal["hurricane"] = "hurricane"
    region: Padd = Field("P3", title="Region")
    refinery_ids: list[str] = Field(default_factory=list, title="Refineries", description="Stop these plants instead of a share of the region.")
    refining_pct: float = number(27.0, "Crude runs lost", "%", 0, 100)
    imports_pct: float = number(35.0, "Imports lost", "%", 0, 100)
    exports_pct: float = number(35.0, "Exports lost", "%", 0, 100)
    movements_pct: float = number(12.0, "Shipments to other regions lost", "%", 0, 100)
    crude_output_pct: float = number(8.0, "Crude production lost", "%", 0, 100)
    demand_pct: float = number(0.0, "Local fuel demand lost", "%", 0, 100)
    other_recovery_days: int = number(7, "Recovery of ports, pipelines and fields", "days", 0, 180)


class SpecTransition(Timing):
    """A hard switch between winter and summer gasoline. The baseline already holds a normal switch, so this adds to it."""

    type: Literal["spec_transition"] = "spec_transition"
    region: Padd = Field("P1", title="Region")
    output_pct: float = number(3.0, "Gasoline output lost", "%", 0, 50, "Summer gasoline can hold less butane, so the same plants make less.")
    imports_pct: float = number(15.0, "Gasoline imports that miss the new grade", "%", 0, 100)


class SupplyChange(Timing):
    """Supply of one product changes for a reason you do not need to name. Reverse stress tests use this shock."""

    type: Literal["supply_change"] = "supply_change"
    region: Padd = Field("P1", title="Region")
    product: MarketProduct = Field("DISTILLATE", title="Product")
    size: float = number(-100.0, "Change in supply", "kb/d", **SWING)
    unit: SizeUnit = Field("kb/d", title="Unit")
    line: Literal["all", "production", "imports", "receipts"] = Field(
        "all", title="Through", description="All spreads the change over production, imports and receipts from other regions, in proportion to their baseline size.")


Shock = Annotated[Union[RefineryOutage, UnitOutage, UtilizationCut, CorridorCut, ImportCut, ImportDelay, ExportChange, DemandChange, ColdSnap, Hurricane,
                        SpecTransition, SupplyChange], Field(discriminator="type")]
SHOCK_TYPES: tuple[type[Timing], ...] = get_args(get_args(Shock)[0])
SHOCK_NAMES = {
    "refinery_outage": "Refinery outage", "unit_outage": "Process unit outage", "utilization_cut": "Lower refinery utilization",
    "corridor_cut": "Movement between regions", "import_cut": "Import cut", "import_delay": "Import delay", "export_change": "Export change",
    "demand_change": "Demand change", "cold_snap": "Cold snap", "hurricane": "Hurricane", "spec_transition": "Gasoline grade switch", "supply_change": "Supply change",
}


class MarketResponse(Spec):
    """Something the market does to replace lost barrels. It stops when stocks are back at baseline."""

    id: str = Field("", title="Id")
    type: Literal["imports", "receipts", "runs", "exports", "demand"] = Field(title="Response")
    region: Padd = Field(title="Region")
    product: MarketProduct = Field(title="Product", description="The product whose shortage this answers.")
    partner: Padd | None = Field(None, title="Other region", description="For receipts: the region that gives up barrels.")
    enabled: bool = Field(True, title="On")
    delay_days: float | None = number(None, "Starts after", "days", 0, 180, "Counted from the first day on which stocks fall below baseline. Leave out for BARREL's default, which also waits until no shock holds the same flow down.")
    ramp_days: float | None = number(None, "Days to full size", "days", 0, 120)
    limit_kbd: float | None = number(None, "Largest size", "kb/d", 0, 10_000, "Leave out for a default based on the last five years, which also keeps to the pace at which past gaps closed. For runs, this is crude throughput.")
    max_days: int | None = number(None, "Longest run", "days", 1, MAX_DAYS, "Counted from its first day at work. Leave out to continue until stocks are back at baseline.")


RESPONSE_NAMES = {"imports": "More imports", "receipts": "More from another region", "runs": "Higher refinery runs", "exports": "Fewer exports", "demand": "Lower demand"}


class ScenarioOverride(Spec):
    """Your value for one assumption, by its id. Anything you leave out keeps BARREL's value."""

    id: str
    low: float | None = None
    central: float | None = None
    high: float | None = None


class ScenarioFocus(Spec):
    """The region and product that the sentences and the sensitivity ranking describe."""

    region: Area
    product: MarketProduct


class Scenario(Spec):
    name: str = Field("Untitled scenario", title="Name")
    horizon_days: int = number(120, "Horizon", "days", 28, MAX_DAYS, "Days shown after the latest weekly stocks.")
    shocks: list[Shock] = Field(default_factory=list, title="Shocks")
    responses: list[MarketResponse] | None = Field(None, title="Responses", description="Leave out to let BARREL suggest cautious responses. An empty list means no response.")
    share_loss: bool = Field(True, title="Share the loss with buyers",
                             description="Lost refinery output also cuts shipments to other regions and exports, and exports by more, as after past losses. Otherwise the region's own tanks take the whole loss first.")
    overrides: list[ScenarioOverride] = Field(default_factory=list, title="Changed assumptions")
    focus: ScenarioFocus | None = Field(None, title="Focus", description="Leave out for the region and product with the largest shortfall.")
    draws: int = number(500, "Random draws", "", 400, 2_000)


# ---------------------------------------------------------------------------
# Checks and defaults
# ---------------------------------------------------------------------------
_ID = re.compile(r"[a-z0-9_-]{1,24}")
MAX_TEXT = 80


def show(x: float) -> str:
    """A number for a sentence: no needless decimals, and a comma for thousands."""
    return f"{x:,.0f}" if abs(x) >= 100 or float(x).is_integer() else f"{x:,.1f}"


def check_numbers(item: Spec, name: str) -> None:
    """Compare each numeric input with its limits, and explain any problem in plain words."""
    for key, info in type(item).model_fields.items():
        limits, value = info.json_schema_extra, getattr(item, key)
        if not isinstance(limits, dict) or "low" not in limits or value is None:
            continue
        unit, low, high = limits["unit"], limits["low"], limits["high"]
        if "pct_low" in limits and getattr(item, "unit", None) == "%":
            unit, low, high = "%", limits["pct_low"], limits["pct_high"]
        if not np.isfinite(value) or not low <= value <= high:
            raise ValueError(f"{name}: {info.title.lower()} must be between {show(low)} and {show(high)}{'%' if unit == '%' else f' {unit}'.rstrip()}. You entered {show(value) if np.isfinite(value) else value}.")


def check_texts(item: Spec, name: str) -> None:
    """Text inputs are short and can be shown. Nothing here ever becomes part of a file path."""
    for key, info in type(item).model_fields.items():
        for text in (value if isinstance(value := getattr(item, key), list) else [value]):
            if isinstance(text, str) and (len(text) > MAX_TEXT or not text.isprintable()):
                raise ValueError(f"{name}: {info.title.lower()} can have up to {MAX_TEXT} ordinary characters.")
    if len(getattr(item, "refinery_ids", [])) > 60:
        raise ValueError(f"{name}: choose up to 60 refineries.")


def default_start(base: Baseline) -> date:
    """Two weeks after the latest stocks: far enough ahead to be hypothetical, near enough for the baseline to mean something."""
    return base.dates[14].date()


def check(scenario: Scenario) -> Scenario:
    """The scenario with a clean name and an id for everything. Raises ``ValueError`` with a clear message if an input is out of range."""
    name = clean_name(scenario.name)
    check_numbers(scenario, "Scenario")
    if len(scenario.shocks) > MAX_SHOCKS:
        raise ValueError(f"A scenario can hold up to {MAX_SHOCKS} shocks. This one has {len(scenario.shocks)}.")
    if len(scenario.responses or []) > 2 * MAX_SHOCKS:
        raise ValueError(f"A scenario can hold up to {2 * MAX_SHOCKS} responses. This one has {len(scenario.responses or [])}.")
    if len(scenario.overrides) > 200:
        raise ValueError("A scenario can change up to 200 assumptions.")
    shocks = _with_ids(scenario.shocks, "s")
    for n, s in enumerate(shocks, 1):
        title = _title(n, s)
        check_numbers(s, title)
        check_texts(s, title)
        if s.recovery == "immediate":
            s.recovery_days = 0
        elif s.recovery_days == 0:
            raise ValueError(f"{title}: give the recovery a length in days, or choose an immediate recovery.")
    responses = None if scenario.responses is None else _with_ids(scenario.responses, "r")
    for n, r in enumerate(responses or [], 1):
        check_numbers(r, f"Response {n} ({RESPONSE_NAMES[r.type].lower()})")
    return scenario.model_copy(update={"name": name, "shocks": shocks, "responses": responses})


def _title(n: int, s: Timing) -> str:
    return f"Shock {n} ({SHOCK_NAMES[s.type].lower()})"


def resolve(scenario: Scenario, base: Baseline) -> Scenario:
    """A checked scenario with every date filled in."""
    scenario = check(scenario)
    first, last = base.dates[1].date(), base.dates[scenario.horizon_days].date()
    for n, s in enumerate(scenario.shocks, 1):
        s.start = s.start or default_start(base)
        if s.start < first:
            raise ValueError(f"{_title(n, s)}: it starts on {plain_date(s.start)}, but stocks are already known to {plain_date(base.origin)}. Choose a start from {plain_date(first)}.")
        if s.start > last:
            raise ValueError(f"{_title(n, s)}: it starts on {plain_date(s.start)}, after the scenario ends on {plain_date(last)}. Choose an earlier start or a longer horizon.")
    return scenario


def clean_name(name: str) -> str:
    """A name safe to show and to store: one line, up to 80 characters."""
    name = " ".join(name.split())
    if not name:
        raise ValueError("Give the scenario a name.")
    if len(name) > 80:
        raise ValueError(f"A scenario name can have up to 80 characters. This one has {len(name)}.")
    if not name.isprintable():
        raise ValueError("The scenario name has characters that cannot be shown. Use letters, numbers and ordinary punctuation.")
    return name


def _with_ids(items: list, letter: str) -> list:
    """Copies with an id each. Ids given by the caller are kept."""
    used = [x.id for x in items if x.id]
    for i in used:
        if not _ID.fullmatch(i):
            raise ValueError(f"The id {i[:30]!r} is not valid. Use up to 24 small letters, digits, dashes or underscores.")
    if len(set(used)) < len(used):
        raise ValueError("Two shocks or two responses have the same id. Give each one its own.")
    spare = (f"{letter}{n}" for n in range(1, len(items) + len(used) + 1) if f"{letter}{n}" not in used)
    return [x.model_copy(update={"id": x.id or next(spare)}) for x in items]


# ---------------------------------------------------------------------------
# 2. Assumptions
# ---------------------------------------------------------------------------
@dataclass
class Assumption:
    id: str
    label: str
    group: str                      # shock, refining, demand, response, stocks or baseline
    unit: str
    low: float
    central: float
    high: float
    data_class: DataClass
    basis: str                      # where the value comes from, or why BARREL chose it
    refs: tuple[str, ...] = ()      # lineage references for reported values behind it
    in_band: bool = True            # part of the random draws behind the 80% band
    bounds: tuple[float, float] = (0.0, float("inf"))         # what a value can be at all
    changed: bool = False
    original: tuple[float, float, float] | None = None      # BARREL's central value, and its range around the central value in use


class Book:
    """Every assumption in one run, in the order they were needed."""

    def __init__(self, overrides: list[ScenarioOverride]):
        self.items: dict[str, Assumption] = {}
        self.overrides = {o.id: o for o in overrides}

    def add(self, id: str, label: str, unit: str, central: float, low: float | None = None, high: float | None = None, *, cls: DataClass, basis: str,
            group: str, refs: tuple[str, ...] = (), in_band: bool = True, bounds: tuple[float, float] = (0.0, float("inf"))) -> str:
        """Record an assumption and apply the user's value, if there is one. Returns the id."""
        if id not in self.items:
            low, high = central if low is None else min(low, central), central if high is None else max(high, central)
            a = Assumption(id, label, group, unit, max(low, bounds[0]), central, min(high, bounds[1]), cls, basis, refs, in_band, bounds)
            self.items[id] = self._changed(a, self.overrides[id], bounds) if id in self.overrides else a
        return id

    @staticmethod
    def _changed(a: Assumption, o: ScenarioOverride, bounds: tuple[float, float]) -> Assumption:
        given = [x for x in (o.low, o.central, o.high) if x is not None]
        if not np.isfinite(given).all() or any(not bounds[0] <= x <= bounds[1] for x in given):
            limit = "an ordinary number" if not np.isfinite(bounds).any() else f"at least {show(bounds[0])}" if not np.isfinite(bounds[1]) else f"between {show(bounds[0])} and {show(bounds[1])}"
            raise ValueError(f"{a.label}: each value must be {limit}{'%' if a.unit == '%' else f' {a.unit}'.rstrip()}.")
        central = a.central if o.central is None else o.central
        # The range moves with the central value unless the user gives a range as well.
        stretch = (lambda x: x * central / a.central) if a.central else (lambda x: x + central)
        usual = max(min(stretch(a.low), central), bounds[0]), a.central, min(max(stretch(a.high), central), bounds[1])
        low, high = usual[0] if o.low is None else o.low, usual[2] if o.high is None else o.high
        if not low <= central <= high:
            raise ValueError(f"{a.label}: the low value must not be above the central value, and the central value must not be above the high value.")
        ranged, unit = o.low is not None or o.high is not None, "%" if a.unit == "%" else f" {a.unit}".rstrip()
        note = f"You changed this. BARREL's value was {show_exact(a.central)}{unit}." if central != a.central else f"You changed the range. BARREL's range was {show_exact(usual[0])} to {show_exact(usual[2])}{unit}."
        return replace(a, low=low, central=central, high=high, changed=True, original=usual, in_band=a.in_band or ranged, basis=f"{note} {a.basis}")

    @property
    def unknown(self) -> list[str]:
        """Changed assumptions that this scenario does not use, for example after a shock was removed."""
        return [i for i in self.overrides if i not in self.items]


def show_exact(x: float) -> str:
    return f"{x:,.4g}" if abs(x) < 1000 else f"{x:,.0f}"


class Cases:
    """Values of every assumption in every case.

    Case 0 is central. Case 1 is central with no response from the market. Then each
    assumption takes its low and its high value alone. The rest are random draws, evenly
    spread over each range (a triangular distribution that peaks at the central value).
    Each assumption has its own random numbers, so changing one leaves the others alone.
    """

    CENTRAL, QUIET = 0, 1

    def __init__(self, book: Book, draws: int = 0):
        items = list(book.items.values())
        self.alone = [a for a in items if a.low < a.high] if draws else []
        self.first_draw = 2 + 2 * len(self.alone)
        self.count, self.draws = self.first_draw + draws, draws
        self.all_draws, self.mine = draws, slice(None)          # a part of the cases holds some of the draws
        self.values: dict[str, np.ndarray] = {}
        self._kept: dict[Any, np.ndarray] = {}
        for a in items:
            v = np.full(self.count, float(a.central))                               # a length of 14 days is tested at 11.2 and 16.8, not at 11 and 16
            if draws and a.in_band and a.low < a.high:
                v[self.first_draw:] = _triangular(self.uniform(a.id), a.low, a.central, a.high)
            self.values[a.id] = v
        for n, a in enumerate(self.alone):
            self.values[a.id][2 + 2 * n], self.values[a.id][3 + 2 * n] = a.low, a.high

    def __getitem__(self, id: str) -> np.ndarray:
        """One value for each case, as a column so that it multiplies a row of days."""
        return self.values[id][:, None]

    def keep(self, key: Any, make: Callable[["Cases"], np.ndarray]) -> np.ndarray:
        """Work out an array once for these cases."""
        if key not in self._kept:
            self._kept[key] = make(self)
        return self._kept[key]

    def uniform(self, name: str) -> np.ndarray:
        """Evenly spread random numbers from 0 to 1 that depend only on the name."""
        rng = np.random.default_rng([SEED, zlib.crc32(name.encode())])
        return ((rng.permutation(self.all_draws) + rng.random(self.all_draws)) / max(self.all_draws, 1))[self.mine]

    def part(self, first: int, last: int) -> "Cases":
        """The first two cases, and those from ``first`` up to ``last``. Each one has the values that it has here."""
        out, alone = copy(self), max(min(self.first_draw, last) - first, 0)
        out.count, out.first_draw, out.draws, out._kept = 2 + last - first, 2 + alone, last - first - alone, {}
        out.mine = slice(first + alone - self.first_draw, last - self.first_draw)
        out.values = {id: np.concatenate([v[:2], v[first:last]]) for id, v in self.values.items()}
        return out


class Sweep(Cases):
    """One assumption at many values, with everything else central. The values start at case 2, after the central case and the case with no response."""

    FIRST = 2

    def __init__(self, book: Book, id: str, sizes: np.ndarray):
        super().__init__(book)
        self.count = self.FIRST + len(sizes)
        self.values = {key: np.full(self.count, v[self.CENTRAL]) for key, v in self.values.items()}
        self.values[id][self.FIRST :] = sizes


def _triangular(u: np.ndarray, low: float, mode: float, high: float) -> np.ndarray:
    width = high - low
    left = low + np.sqrt(u * width * (mode - low))
    right = high - np.sqrt((1 - u) * width * (high - mode))
    return np.where(u < (mode - low) / width, left, right)


# ---------------------------------------------------------------------------
# 3. From shocks to flows
# ---------------------------------------------------------------------------
@dataclass
class Move:
    """A signed change to one baseline flow in every case and on every day.

    ``flow`` is one of ("runs", region), ("field", region), ("output" | "imports" | "exports" |
    "demand", region, product) or ("corridor", origin, destination, product, mode).
    """

    shock: str
    flow: tuple[str, ...]
    change: np.ndarray                                          # [case, day] in kb/d. Negative is a cut
    slate: dict[str, np.ndarray] = field(default_factory=dict)  # for runs: product -> barrels made per barrel run [case, 1]
    late: np.ndarray | None = None                              # for delays: days until the volume arrives after all [case, 1]
    facts: dict[str, Any] = field(default_factory=dict)         # shown with the result


Maker = Callable[[Cases], list[Move]]
Share = Callable[[Cases], np.ndarray]                           # a share from 0 to 1 as [case, day]


@dataclass
class Site:
    """What the shocks of one scenario take from one refinery. A barrel that is lost already cannot be lost again."""

    name: str = ""
    whole: list[Share] = field(default_factory=list)            # the share of the plant that each outage of the plant stops
    units: list[tuple[str, float, Share]] = field(default_factory=list)     # each unit outage: the unit, the share of it that still runs, and the share of the shock in force

    def stopped(self, c: Cases, count: int | None = None) -> np.ndarray | float:
        """The share of the plant that stands still because of all outages of the plant, or of the first ``count``."""
        parts = self.whole[:count]
        return np.minimum(sum(x(c) for x in parts), 1.0) if parts else 0.0

    def stop(self, share: Share) -> Share:
        """Add an outage of the plant. Returns what it stops on top of the outages before it."""
        self.whole.append(share)
        count = len(self.whole)
        return lambda c: self.stopped(c, count) - self.stopped(c, count - 1)


@dataclass
class Context:
    """What the shocks need to know about the market."""

    repo: Repo
    base: Baseline
    book: Book
    days: int
    period: tuple[pd.Timestamp, pd.Timestamp]       # first and last day of the refinery losses, whose calendar months give the yields
    names: dict[str, str]                           # shock id -> its name inside assumption labels
    warnings: list[str] = field(default_factory=list)
    sites: dict[str, Site] = field(default_factory=dict)
    look: int = 0                                   # days behind the average flows that show the room for a response. 0 means every day
    sharing: frozenset[str] = frozenset()           # regions whose buyers share a refinery loss
    pulled: frozenset[tuple[str, str]] = frozenset()        # regions and products whose exports a shock raises
    dry: frozenset[tuple[str, str]] = frozenset()           # and those whose tanks run dry if nobody responds

    def __post_init__(self) -> None:
        self.look = self.look or self.days

    def site(self, plant: E.Plant | None) -> Site:
        """The refinery that a shock stops. A hypothetical plant is always a new one."""
        return self.sites.setdefault(plant.id, Site(plant.name)) if plant else Site()

    def warn(self, text: str) -> None:
        if text not in self.warnings:
            self.warnings.append(text)

    def flow(self, kind: str, region: str, product: str) -> np.ndarray:
        """A baseline flow by day, in kb/d."""
        line = {"output": "refinery_production", "imports": "imports", "exports": "exports", "demand": "product_supplied", "runs": "refinery_inputs",
                "field": "field_production"}[kind]
        return self.base.flow(line, self.days)[:, R[region], P[product]]

    def corridor(self, origin: str, destination: str, product: str, mode: str = "all") -> np.ndarray:
        volume = self.base.corridor(self.days)[:, R[origin], R[destination], P[product]]
        return volume if mode == "all" else volume * self.base.modes[mode][R[origin], R[destination], P[product]]

    # -- assumptions that several shocks share ------------------------------------
    def shape(self, s: Timing, recovery: str | None = None, days: int | None = None, key: str = "recovery_days", what: str = "days to recover") -> Callable[[Cases], np.ndarray]:
        """Share of the shock in force on each day, from 0 to 1. Part of a shock can have a recovery of its own."""
        recovery, days = recovery or s.recovery, s.recovery_days if days is None else days
        length = self.book.add(f"shock.{s.id}.days", f"{self.names[s.id]}: days at full size", "days", s.days, 0.8 * s.days, 1.2 * s.days, cls=DataClass.SCENARIO, group="shock",
                               basis="You set this. The range of 20% either way only shows how much the result depends on it.", in_band=False, bounds=(0, MAX_DAYS))
        fade = None
        if days:
            fade = self.book.add(f"shock.{s.id}.{key}", f"{self.names[s.id]}: {what}", "days", days, 0.5 * days, 1.5 * days,
                                 cls=DataClass.SCENARIO, group="shock", basis="You set this. BARREL assumes recovery could take half as long or half as long again.", bounds=(0, MAX_DAYS))
        nth = np.arange(1, self.days + 1)[None, :] - (pd.Timestamp(s.start) - self.base.origin).days + 1      # 1 on the first day of the shock
        power = 2 if recovery == "gradual" else 1

        def share(c: Cases) -> np.ndarray:
            over = nth - c[length]                                                                          # days since full size ended
            tail = np.clip(1 - over / ((c[fade] if fade else 0.0) + 1), 0.0, 1.0) ** power
            return np.where(nth < 1, 0.0, np.where(over <= 0, 1.0, tail))

        return lambda c: c.keep((s.id, key), share)

    def size(self, s: Timing, value: float, unit: str, label: str = "size", key: str = "size", spread: tuple[float, float] = (0.8, 1.2), basis: str = "", most: float = float("inf")) -> str:
        """The size the user chose. Its range feeds the sensitivity ranking, not the band."""
        ends = sorted((value * spread[0], value * spread[1]))
        return self.book.add(f"shock.{s.id}.{key}", f"{self.names[s.id]}: {label}", unit, value, *ends, cls=DataClass.SCENARIO, group="shock", in_band=False,
                             basis=basis or "You set this. The range of 20% either way only shows how much the result depends on it.",
                             bounds=(-float("inf") if value < 0 else 0.0, most))

    def utilization(self, region: str, s: RefineryOutage | UnitOutage | Hurricane) -> str:
        given = getattr(s, "utilization_pct", None)
        if given is not None:
            return self.book.add(f"shock.{s.id}.utilization", f"{self.names[s.id]}: utilization before", "%", given, cls=DataClass.SCENARIO, group="refining", basis="You set this.", bounds=(0, 110))
        u = self.base.utilization.loc[region]
        if pd.isna(u["now"]):
            raise LookupError(f"EIA reports no refinery utilization for {PLACE[region]} at this date. Enter the utilization yourself.")
        top = lambda x: min(float(x), 100.0)
        span = "four-week" if u["freq"] == "W" else "latest month's"
        note = " The regional figure is above 100%, so BARREL uses 100% for one plant." if u["now"] > 100 else ""
        return self.book.add(f"utilization.{region}", f"{area_name(region)} refinery utilization", "%", top(u["now"]), top(u["low"]), top(u["high"]), cls=DataClass.ESTIMATED, group="refining", bounds=(0, 110),
                             refs=(series_ref(f"{u['freq']}.utilization.CRUDE.{region}", u["through"]),),
                             basis=f"The region's {span} average to {plain_date(u['through'])}, applied to this plant. EIA does not publish rates for single refineries. "
                                   f"The range is the lowest and highest {'week' if u['freq'] == 'W' else 'month'} of the last year.{note}")

    def yields(self, area: str) -> dict[str, str]:
        """Barrels of each fuel from 100 barrels of crude, for the calendar months of this scenario."""
        found = E.yields(self.repo, area, *self.period)
        return {p: self.book.add(f"yield.{area}.{p}", f"{region_name(area) if area.startswith('RD_') else area_name(area)} {FUEL[p]} yield", "%", y.mean, y.low, y.high, cls=DataClass.DERIVED,
                                 group="refining", refs=y.refs, bounds=(0, 100),
                                 basis=f"Average of EIA's reported yields for {found.period}. The range is the lowest and highest of those months. EIA counts barrels made from crude and unfinished oils only, not ethanol or other blendstocks.")
                for p, y in found.fuels.items()}

    def ethanol(self, region: str) -> str:
        """Ethanol that comes with each extra barrel of gasoline demand."""
        b, now = self.base, slice(0, 3)
        blended, demand = b.flows["ethanol_blended"][now, R[region], 0], b.flows["product_supplied"][now, R[region], 0]
        share = blended / np.where(demand > 0, demand, np.nan)
        known = bool(np.isfinite(share).all())
        return self.book.add(f"ethanol.{region}", f"Ethanol in {area_name(region)} gasoline", "%", 100 * float(np.mean(share)) if known else 0.0, 100 * float(np.min(share)) if known else 0.0,
                             100 * float(np.max(share)) if known else 0.0, cls=DataClass.DERIVED, group="demand", bounds=(0, 100), in_band=False,
                             basis="Ethanol blended as a share of gasoline demand in the baseline. Ethanol is not part of gasoline stocks until it is blended, so it covers this share of any change in demand.")


def compile_shock(s: Timing, ctx: Context) -> Maker:
    """Record what the shock assumes, and return a function that works out its moves for any set of cases."""
    return _COMPILERS[s.type](s, ctx)


def _runs_move(s: Timing, ctx: Context, region: str, area: str, loss: Callable[[Cases], np.ndarray], facts: dict[str, Any]) -> Callable[[Cases], Move]:
    """Lost crude runs, with the products that go with them."""
    yields = ctx.yields(area)
    facts = {"region": region, "area": area, **facts}
    return lambda c: Move(s.id, ("runs", region), -loss(c), {p: c[i] / 100.0 for p, i in yields.items()}, facts=facts)


def _refinery_outage(s: RefineryOutage, ctx: Context) -> Maker:
    plant = E.refinery(ctx.repo, s.refinery_id) if s.refinery_id else None
    if plant is None and s.capacity_kbd is None:
        raise ValueError("A refinery outage needs a refinery or a crude capacity.")
    region = plant.region if plant else s.region
    if plant and not s.capacity_kbd:
        capacity = ctx.book.add(f"shock.{s.id}.size", f"Crude capacity of {plant.name}", "kb/d", plant.capacity_kbd, cls=DataClass.REPORTED, group="shock", basis=plant.source)
    else:
        capacity = ctx.size(s, s.capacity_kbd, "kb/d", "crude capacity of the plant")
    share = ctx.size(s, s.share_pct, "%", "share of the plant that stops", "share", (0.8, 1.2) if s.share_pct < 100 else (1.0, 1.0), "You set this." if s.share_pct < 100 else "The whole plant stops.", 100)
    rate, shape = ctx.utilization(region, s), ctx.shape(s)
    stops = ctx.site(plant).stop(lambda c: c[share] / 100 * shape(c))
    move = _runs_move(s, ctx, region, plant.district if plant else region, lambda c: c[capacity] * c[rate] / 100 * stops(c),
                      {"capacity": capacity, "utilization": rate, "plant": plant.name if plant else None})
    return lambda c: [move(c)]


def _utilization_cut(s: UtilizationCut, ctx: Context) -> Maker:
    u = ctx.base.utilization.loc[s.region]
    if pd.isna(u["capacity"]):
        raise LookupError(f"EIA reports no refinery capacity for {PLACE[s.region]} at this date.")
    points, shape = ctx.size(s, s.points, "points", "fall in utilization"), ctx.shape(s)
    capacity = ctx.book.add(f"capacity.{s.region}", f"{area_name(s.region)} crude capacity", "kb/d", float(u["capacity"]), cls=DataClass.REPORTED, group="refining",
                            refs=(series_ref(f"{u['freq']}.capacity_operable.CRUDE.{s.region}", u["through"]),), basis=f"Operable capacity reported by EIA on {plain_date(u['through'])}.")
    move = _runs_move(s, ctx, s.region, s.region, lambda c: c[points] / 100 * c[capacity] * shape(c), {"capacity": capacity, "utilization": None, "plant": None})
    return lambda c: [move(c)]


def _unit_outage(s: UnitOutage, ctx: Context) -> Maker:
    """What the process model loses when one unit stops, at every utilization in its range.

    Units of one refinery lean on each other. If the shocks before this one stop other units there, this outage changes
    only what it adds to theirs on the days that they share, so that all of them together lose what the model loses with
    all of those units down.
    """
    if not s.refinery_id and s.capacity_kbd is None:
        raise ValueError("A unit outage needs a refinery, or the crude capacity of a hypothetical plant.")
    unit = E.unit_id(s.unit)
    if unit not in E.UNIT_NAMES:
        raise ValueError(f"BARREL knows no process unit called {s.unit.strip()!r}. Choose one of these: {', '.join(E.UNIT_NAMES.values())}.")
    plant = E.refinery(ctx.repo, s.refinery_id) if s.refinery_id else None
    region, name, site = plant.region if plant else s.region, E.UNIT_NAMES[unit], ctx.site(plant)
    rate, shape = ctx.utilization(region, s), ctx.shape(s)
    others, me = tuple(site.units), (unit, s.available_pct / 100, shape)
    if len(others) >= MAX_UNITS:
        raise ValueError(f"A scenario can stop up to {MAX_UNITS} units of one refinery. For more, stop the whole plant.")
    site.units.append(me)
    if later := E.later_list(ctx.repo):
        ctx.warn(later)
    factor = ctx.book.add(f"shock.{s.id}.process", f"{ctx.names[s.id]}: process model result", "times", 1.0, 0.75, 1.25, cls=DataClass.ESTIMATED, group="refining",
                          basis="BARREL's refinery process model gives the change in each product. The model is simple, so its result could be a quarter smaller or larger.")
    given = ctx.book.items[rate]
    rates = sorted({given.low, given.central, given.high})

    @functools.cache
    def model(units: tuple[tuple[str, float], ...], utilization: float) -> dict[str, float]:
        left: dict[str, float] = {}
        for u, runs in units:                                   # two outages of one unit add up
            left[u] = max(left.get(u, 1.0) - (1.0 - runs), 0.0)
        return E.units_out(ctx.repo, region=region, refinery_id=s.refinery_id, availability=left, utilization=utilization / 100, capacity_kbd=s.capacity_kbd, crude=s.crude)

    products = list(model((me[:2],), given.central))
    crude = products.index("CRUDE")

    def lost(units: tuple) -> np.ndarray:
        """The change with these units out together, in kb/d: [utilization, product]."""
        return np.array([[model(tuple(x[:2] for x in units), u)[p] for p in products] for u in rates]) if units else np.zeros((len(rates), len(products)))

    @functools.cache
    def adds(group: tuple[int, ...]) -> np.ndarray:
        """What this outage and these others lose together beyond every smaller group of them. The groups add up to what all of them lose."""
        parts = [tuple(others[i] for i in part) for n in range(len(group) + 1) for part in combinations(group, n)]
        return sum((-1) ** (len(group) - len(part)) * (lost((*part, me)) - lost(part)) for part in parts)

    groups = [group for n in range(len(others) + 1) for group in combinations(range(len(others)), n)]
    if max(np.abs(adds(group)[rates.index(given.central)]).max() for group in {groups[0], groups[-1]}) < 1e-6:
        where = "this refinery" if plant else "this region's average plant"
        raise LookupError(f"The process model shows no effect: {where} may not have {'an' if name[0] in 'aeiou' else 'a'} {name}, or its other units can take the load.")
    cuts_crude = bool(others) or np.abs(adds(())[:, crude]).max() > 1e-9

    def moves(c: Cases) -> list[Move]:
        up = c[factor] * (1.0 - site.stopped(c))                # a plant that stands still has no units left to lose
        change = dict.fromkeys(products, 0.0)
        for group in groups:
            force = np.minimum.reduce([shape(c), *(others[i][2](c) for i in group)])
            if group and not force.any():
                continue
            for j, p in enumerate(products):
                rows = slice(None) if p in FUELS or j == crude else slice(1)               # the other products only show in the table, so the central case is enough
                change[p] = change[p] + np.interp(c.values[rate][rows], rates, adds(group)[:, j])[:, None] * (force * up)[rows]
        facts = {"region": region, "plant": plant.name if plant else None, "unit": unit, "name": name, "available": s.available_pct, "crude": change["CRUDE"][0],
                 "others": {p: change[p][0] for p in products if p not in FUELS and p != "CRUDE"}}
        out = [Move(s.id, ("output", region, p), change[p], facts=facts) for p in FUELS]
        return out + ([Move(s.id, ("runs", region), change["CRUDE"], facts=facts)] if cuts_crude else [])

    return moves


def _corridor_cut(s: CorridorCut, ctx: Context) -> Maker:
    if s.origin == s.destination:
        raise ValueError("A movement needs two different regions.")
    origins = [r for r in PADDS if r != s.destination] if s.origin == "ANY" else [s.origin]
    routes = {o: ctx.corridor(o, s.destination, s.product, s.mode) for o in origins}
    total = sum(routes.values())
    if not total.max() > 0.05:
        by = "" if s.mode == "all" else f" by {s.mode}"
        start = "other regions" if s.origin == "ANY" else PLACE[s.origin]
        raise ValueError(f"EIA shows no {FUEL[s.product]} moving from {start} to {PLACE[s.destination]}{by}, so there is nothing to cut.")
    size, shape = ctx.size(s, s.size, s.unit, most=100 if s.unit == "%" else float("inf")), ctx.shape(s)
    share = lambda o: routes[o] / 100 if s.unit == "%" else routes[o] / np.maximum(total, 1e-9)
    return lambda c: [Move(s.id, ("corridor", o, s.destination, s.product, s.mode), -c[size] * share(o) * shape(c)) for o in origins if routes[o].max() > 0]


def _simple(kind: str, sign: int) -> Callable[[Timing, Context], Maker]:
    """A shock that changes one published flow by a rate or a share."""
    def build(s: Timing, ctx: Context) -> Maker:
        if kind == "demand" and s.product == "CRUDE":
            raise ValueError("Crude demand is refinery runs. Use a refinery outage or lower utilization instead.")
        volume = ctx.flow(kind, s.region, s.product)
        if (s.unit == "%" or sign < 0) and not volume.max() > 0.05:
            raise ValueError(f"EIA reports no {FUEL[s.product]} {kind} for {PLACE[s.region]} in recent months, so there is nothing to change.")
        size, shape = ctx.size(s, s.size, s.unit, most=100 if s.unit == "%" and sign < 0 else float("inf")), ctx.shape(s)
        if kind == "demand" and s.product == "GASOLINE":
            ctx.ethanol(s.region)
        return lambda c: [Move(s.id, (kind, s.region, s.product), sign * c[size] * (volume / 100 if s.unit == "%" else 1.0) * shape(c))]
    return build


def _import_delay(s: ImportDelay, ctx: Context) -> Maker:
    volume = ctx.flow("imports", s.region, s.product)
    if not volume.max() > 0.05:
        raise ValueError(f"EIA reports no {FUEL[s.product]} imports for {PLACE[s.region]} in recent months, so there is nothing to delay.")
    share = ctx.size(s, s.share_pct, "%", "share of imports that is late", "share", most=100)
    late = ctx.size(s, s.delay_days, "days", "days late", "delay", (0.7, 1.3), "You set this. The range of 30% either way only shows how much the result depends on it.")
    shape = ctx.shape(s)
    return lambda c: [Move(s.id, ("imports", s.region, s.product), -c[share] / 100 * volume * shape(c), late=c[late])]


def _cold_snap(s: ColdSnap, ctx: Context) -> Maker:
    fit = E.cold_sensitivity(ctx.repo, s.region, s.product)
    if fit is None:
        raise LookupError("The weather table is not in this dataset, or does not reach far enough back, so BARREL cannot measure how cold changes demand. Use a demand change instead.")
    reach = 1.2816 * fit.error                      # 80% range
    slope = ctx.book.add(f"cold.{s.region}.{s.product}", f"Extra {area_name(s.region)} {FUEL[s.product]} demand for each degree", "kb/d per °F", fit.slope, fit.slope - reach, fit.slope + reach,
                         cls=DataClass.ESTIMATED, group="demand", bounds=(-float("inf"), float("inf")), basis=fit.basis)
    if abs(fit.slope) < 1.96 * fit.error:
        ctx.warn(f"Past winters show no clear link between cold and {area_name(s.region)} {FUEL[s.product]} demand. The range for this effect includes zero, so treat the result with care.")
    degrees, shape = ctx.size(s, s.degrees, "°F", "degrees colder than normal"), ctx.shape(s)
    return lambda c: [Move(s.id, ("demand", s.region, s.product), c[slope] * c[degrees] * shape(c))]


def _hurricane(s: Hurricane, ctx: Context) -> Maker:
    if not any((s.refinery_ids, s.refining_pct, s.imports_pct, s.exports_pct, s.movements_pct, s.crude_output_pct, s.demand_pct)):
        raise ValueError("Give the hurricane at least one effect.")
    shape, r = ctx.shape(s), s.region
    others = ctx.shape(s, "linear", s.other_recovery_days, "other_recovery_days", "days for ports, pipelines and fields to recover")
    history = E.storm_history(ctx.repo)
    past = f" {history.sentence}" if history and r == "P3" else ""
    part = lambda key, value, label, extra="", spread=(0.8, 1.2): ctx.size(s, value, "%", label, key, spread, "You set this." + extra + " The range only shows how much the result depends on it.", 100)
    parts: list[tuple[tuple[str, ...], np.ndarray, str]] = []
    runs: list[Callable[[Cases], Move]] = []
    if s.refinery_ids:
        plants = [E.refinery(ctx.repo, i) for i in dict.fromkeys(s.refinery_ids)]
        if {x.region for x in plants} != {r}:
            raise ValueError(f"Every refinery in this hurricane must be in {PLACE[r]}.")
        total = sum(x.capacity_kbd for x in plants)
        capacity = ctx.book.add(f"shock.{s.id}.size", f"Crude capacity of {len(plants)} refineries" if len(plants) > 1 else f"Crude capacity of {plants[0].name}", "kb/d", total, cls=DataClass.REPORTED, group="shock", basis=plants[0].source)
        rate, stops = ctx.utilization(r, s), [(x.capacity_kbd / total, ctx.site(x).stop(shape)) for x in plants]
        runs.append(_runs_move(s, ctx, r, r, lambda c: c[capacity] * c[rate] / 100 * sum(part * stop(c) for part, stop in stops), {"capacity": capacity, "utilization": rate, "plant": ", ".join(x.name for x in plants)}))
    elif s.refining_pct:
        spread = (history.low / s.refining_pct, history.high / s.refining_pct) if past else (0.8, 1.2)
        lost, volume = part("refining", s.refining_pct, "crude runs lost", past, spread), ctx.flow("runs", r, "CRUDE")
        runs.append(_runs_move(s, ctx, r, r, lambda c: c[lost] / 100 * volume * shape(c), {"capacity": None, "utilization": None, "plant": None}))
    for key, kind, value, label, products in (("imports", "imports", s.imports_pct, "imports lost", CORE_PRODUCTS), ("exports", "exports", s.exports_pct, "exports lost", CORE_PRODUCTS),
                                              ("demand", "demand", s.demand_pct, "fuel demand lost", FUELS), ("field", "field", s.crude_output_pct, "crude production lost", ("CRUDE",))):
        if value:
            i = part(key, value, label)
            parts += [((kind, r) if kind == "field" else (kind, r, p), ctx.flow(kind, r, p), i) for p in products]
    if s.demand_pct:
        ctx.ethanol(r)
    if s.movements_pct:
        i = part("movements", s.movements_pct, "shipments to other regions lost")
        parts += [(("corridor", r, d, p, "all"), ctx.corridor(r, d, p), i) for d in PADDS if d != r for p in CORE_PRODUCTS]
    parts = [x for x in parts if x[1].max() > 0]
    return lambda c: [m(c) for m in runs] + [Move(s.id, flow, -c[i] / 100 * volume * others(c)) for flow, volume, i in parts]


def _spec_transition(s: SpecTransition, ctx: Context) -> Maker:
    output = ctx.size(s, s.output_pct, "%", "gasoline output lost", "output", (0.5, 1.5), "BARREL's assumption unless you changed it. No public series measures this loss.", 100)
    imports = ctx.size(s, s.imports_pct, "%", "gasoline imports lost", "imports", (0.5, 1.5), "BARREL's assumption unless you changed it. No public series measures this loss.", 100)
    shape, made, bought = ctx.shape(s), ctx.flow("output", s.region, "GASOLINE"), ctx.flow("imports", s.region, "GASOLINE")
    return lambda c: [Move(s.id, ("output", s.region, "GASOLINE"), -c[output] / 100 * np.maximum(made, 0.0) * shape(c)), Move(s.id, ("imports", s.region, "GASOLINE"), -c[imports] / 100 * bought * shape(c))]


def _supply_change(s: SupplyChange, ctx: Context) -> Maker:
    """Spread a change over the supply lines, so that receipts still leave their volume at the origin."""
    if s.size == 0:
        raise ValueError("Give the supply change a size other than zero.")
    own = ("field", s.region) if s.product == "CRUDE" else ("output", s.region, s.product)
    lines: dict[tuple[str, ...], np.ndarray] = {}
    if s.line in {"all", "production"}:
        lines[own] = np.maximum(ctx.flow(own[0], s.region, s.product), 0.0)
    if s.line in {"all", "imports"}:
        lines["imports", s.region, s.product] = ctx.flow("imports", s.region, s.product)
    if s.line in {"all", "receipts"}:
        lines |= {("corridor", o, s.region, s.product, "all"): ctx.corridor(o, s.region, s.product) for o in PADDS if o != s.region}
    total = sum(lines.values())
    if s.line in {"production", "imports"} and s.size > 0 and s.unit == "kb/d" and not total.max() > 0.05:
        lines = {flow: np.ones(ctx.days) for flow in lines}                     # supply can start where there is none today
        total = np.ones(ctx.days)
    if not total.max() > 0.05:
        raise ValueError(f"EIA reports no {FUEL[s.product]} {'supply' if s.line == 'all' else s.line} for {PLACE[s.region]} in recent months, so there is nothing to change.")
    size, shape = ctx.size(s, s.size, s.unit), ctx.shape(s)
    weight = lambda v: v / 100 if s.unit == "%" else v / np.maximum(total, 1e-9)
    facts = {"open": s.line == "all", "spread": s.line == "all" and s.unit == "kb/d" and s.size < 0}         # a loss spread over every source blocks none of them, and it falls on what other shocks leave
    return lambda c: [Move(s.id, flow, c[size] * weight(v) * shape(c), facts=facts) for flow, v in lines.items() if v.max() > 0]


_COMPILERS: dict[str, Callable[[Any, Context], Maker]] = {
    "refinery_outage": _refinery_outage, "unit_outage": _unit_outage, "utilization_cut": _utilization_cut, "corridor_cut": _corridor_cut,
    "import_cut": _simple("imports", -1), "import_delay": _import_delay, "export_change": _simple("exports", 1), "demand_change": _simple("demand", 1),
    "cold_snap": _cold_snap, "hurricane": _hurricane, "spec_transition": _spec_transition, "supply_change": _supply_change,
}


def at_its_plant(repo: Repo, s: Timing) -> Timing:
    """A shock at a chosen refinery takes the region from it, and a unit outage takes the size as well."""
    if not getattr(s, "refinery_id", None):
        return s
    return s.model_copy(update={"region": E.refinery(repo, s.refinery_id).region, **({"capacity_kbd": None} if s.type == "unit_outage" else {})})


def met_twice(ctx: Context, c: Cases) -> list[str]:
    """A sentence for each refinery that more than one shock stops on the same days of the central case."""
    out = []
    for site in ctx.sites.values():
        at_work = [x(c)[0] > 1e-9 for x in (*site.whole, *(share for *_, share in site.units))]
        if np.sum(at_work, axis=0).max() > 1:
            out.append(f"More than one shock stops {site.name} on the same days. BARREL counts each lost barrel once.")
    return out


#: Shocks that stop refinery output. Buyers can share that loss.
REFINING = ("refinery_outage", "unit_outage", "utilization_cut", "hurricane")


def cuts_refining(s: Timing) -> bool:
    return s.type in REFINING and not (s.type == "hurricane" and not s.refinery_ids and not s.refining_pct)


def short_names(shocks: list[Timing]) -> dict[str, str]:
    """A name for each shock that fits inside another label. Shocks of the same kind get a number."""
    names = [s.label or SHOCK_NAMES[s.type] for s in shocks]
    return {s.id: f"{n} {names[: i + 1].count(n)}" if names.count(n) > 1 else n for i, (s, n) in enumerate(zip(shocks, names))}


#: The assumption that holds each number of a shock that its label shows.
KEPT = {"size": "size", "capacity_kbd": "size", "points": "size", "degrees": "size", "share_pct": "share", "delay_days": "delay"}


def as_used(s: Timing, overrides: list[ScenarioOverride]) -> Timing:
    """The shock with the user's changed assumptions in place of its own numbers, so that its dates and its label show what the run used. A part day counts as a day."""
    changed = {o.id: o.central for o in overrides if o.central is not None}
    new = {name: changed[id] for name, key in KEPT.items() if getattr(s, name, None) is not None and (id := f"shock.{s.id}.{key}") in changed}
    full = changed.get(f"shock.{s.id}.days", s.days)
    days = max(int(np.ceil(full)), 1)
    fade = lambda name: max(int(np.ceil(full + changed.get(f"shock.{s.id}.{name}", getattr(s, name)))) - days, 0) if getattr(s, name) else 0
    return s.model_copy(update={**new, "days": days, **{name: fade(name) for name in ("recovery_days", "other_recovery_days") if hasattr(s, name)}})


def back_after(s: Timing) -> int:
    """Days from the end of a shock at full size until every part of it has recovered. The ports and pipelines of a storm have a recovery of their own."""
    return max(s.recovery_days, getattr(s, "other_recovery_days", 0))


def describe(s: Timing) -> str:
    """A shock in a few words."""
    if s.label:
        return s.label
    where = area_name(getattr(s, "region", None) or getattr(s, "destination", "US"))
    size = f"{show(abs(getattr(s, 'size', 0)))}{'%' if getattr(s, 'unit', '') == '%' else ' kb/d'}"
    more = "higher" if getattr(s, "size", 0) > 0 else "lower"
    fuel = FUEL.get(getattr(s, "product", ""), "")
    match s.type:
        case "refinery_outage":
            part = "" if s.share_pct >= 100 else f", {show(s.share_pct)}% of the plant"
            return f"{where} refinery outage" + (f", {show(s.capacity_kbd)} kb/d" if s.capacity_kbd else "") + part
        case "unit_outage":
            return f"{where} {E.UNIT_NAMES.get(E.unit_id(s.unit), s.unit)} outage" + (f" at a {show(s.capacity_kbd)} kb/d refinery" if s.capacity_kbd else "")
        case "utilization_cut":
            return f"{where} utilization {show(s.points)} points lower"
        case "corridor_cut":
            return f"{where} {fuel} receipts{'' if s.origin == 'ANY' else ' from ' + PLACE[s.origin]} {size} lower" + ("" if s.mode == "all" else f", {s.mode}")
        case "import_cut":
            return f"{where} {fuel} imports {size} lower"
        case "import_delay":
            return f"{where} {fuel} imports {show(s.delay_days)} day{'' if s.delay_days == 1 else 's'} late"
        case "export_change":
            return f"{where} {fuel} exports {size} {more}"
        case "demand_change":
            return f"{where} {fuel} demand {size} {more}"
        case "cold_snap":
            return f"{where} {show(s.degrees)}°F colder than normal"
        case "hurricane":
            return f"{where} hurricane"
        case "spec_transition":
            return f"{where} gasoline grade switch"
    return f"{where} {fuel} supply {size} {more}"


def label_of(repo: Repo, s: Timing, overrides: list[ScenarioOverride]) -> str:
    """A saved shock in a few words, with the values that a run would use. If its refinery is no longer in the list, the region is the one that the user saved."""
    try:
        s = at_its_plant(repo, s)
    except LookupError:
        pass
    return describe(as_used(s, overrides))
