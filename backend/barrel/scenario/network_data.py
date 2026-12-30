"""One month of the five-region network: what moved, what each trip costs, and how far each flow could change.

This module only gathers facts. ``network_lp.py`` asks which pattern of movements would have cost least.

What the figures mean
---------------------
* A movement is EIA's monthly average between two regions by one mode, in kb/d.
* The highest month in five years stands in for what a corridor can carry. It is not a capacity: a flow can
  stop rising because the economics do. Where a public capacity exists, it covers all products together, so
  only the room that the other products left is available to this one.
* Costs come from the logistics file and are today's, for every month. They are the cost of the trip.
* The price of the barrel itself starts from the three regions that have a public spot price: New York Harbor,
  the Gulf Coast and Los Angeles. A foreign barrel has none, so it starts at a hypothetical one: the Gulf Coast
  price, less the fuel credits that an importer has to pay on top. The two cancel until the user types a price.
* Price gaps between two US regions do not change the cheapest routes. Each region keeps the supply that it had,
  so the same barrels are bought in the same places whichever way they travel. ``network_lp.py`` leaves them out
  and the report sets them beside each trip, to show whether the market paid for it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from ..analytics import balances as B
from ..analytics import flow_data as D
from ..analytics import outlook_prices as O
from ..analytics import pricing as P
from ..analytics.lineage import balance_ref, series_ref
from ..analytics.signal_features import cached
from ..core.calendar import EASTERN
from ..core.taxonomy import PADDS, REGIONS, DataClass
from ..core.units import KB_PER_MMBBL
from ..store.repo import Repo
from . import logistics as L

#: Products the model covers, with the Gulf Coast price that values a cargo for losses, insurance and interest.
VALUE = {"DISTILLATE": "ULSD_USGC", "ULSD": "ULSD_USGC", "GASOLINE": "GASOLINE_USGC", "JET": "JET_USGC"}
#: What texts call the price that values a cargo: the Gulf Coast price, or EIA's average for the country in the public edition, which has no spot prices.
GULF, AVERAGE = "the Gulf Coast price", "the US average price"
#: The public price that stands for a region. EIA has none for the Midwest or the Rocky Mountain region, and only one for jet fuel.
HOME = {"DISTILLATE": {"P1": "ULSD_NYH", "P3": "ULSD_USGC", "P5": "DIESEL_LA"}, "GASOLINE": {"P1": "GASOLINE_NYH", "P3": "GASOLINE_USGC", "P5": "GASOLINE_LA"}, "JET": {"P3": "JET_USGC"}}
HOME["ULSD"] = HOME["DISTILLATE"]
#: Products on which an importer owes renewable fuel credits. EIA's distillate also counts heating oil, which is free of them.
CREDITED = {"GASOLINE", "DISTILLATE", "ULSD"}
#: Products that share one pipeline.
TOGETHER = ("GASOLINE_FIN", "GASOLINE_BC", "DISTILLATE", "JET")
STOCKS_FROM = pd.Timestamp("2010-01-01")            # the scenario engine measures its lowest stock level from the same date
OLD_DAYS = 100                                      # EIA's latest month ends up to this long before today. For an earlier one, the reader hears that the costs are newer
BY_MODE = {"pipeline": "by pipeline", "marine": "by tanker and barge", "rail": "by rail"}
TRACE = 0.05                                        # kb/d. Below this a movement rounds to nothing
LEVERS = {
    "draw": ("Draw more from stocks", 1, "stocks"), "build": ("Put more into stocks", -1, "stocks"),
    "fewer_exports": ("Export less", 1, "exports"), "more_exports": ("Export more", -1, "exports"),
    "more_output": ("Refine more", 1, "output"), "less_output": ("Refine less", -1, "output"),
    "unmet": ("Demand not met", 1, "unmet"), "surplus": ("Barrels with nowhere to go", -1, "unmet"),
}


@dataclass(frozen=True)
class Capacity:
    """A public capacity for all products together, and what it leaves for this product in the month."""

    published: float
    basis: str
    as_of: str
    how: str
    source_ids: tuple[str, ...]
    combined_high: float                # highest month for all products together
    combined_month: str
    others: float                       # what the other products moved in the month

    @property
    def ceiling(self) -> float:
        """The published figure, or the highest month if more than that has already moved."""
        return max(self.published, self.combined_high)

    @property
    def room(self) -> float:
        return max(0.0, self.ceiling - self.others)


@dataclass(frozen=True)
class Arc:
    """One way for barrels to reach a region: a corridor by one mode, or imports from one part of the world."""

    id: str                             # "P3>P1:pipeline" or "TR:Eastern Canada>P1"
    kind: str                           # domestic | import
    origin: str
    destination: str
    mode: str
    route: L.Route                      # the typical trip whose cost is used
    lines: tuple[L.CostLine, ...]
    actual: float | None                # None where EIA reported nothing for the month
    data_class: DataClass
    ref: str | None
    average: float | None               # last 12 months
    recent: float                       # highest of the last 12 months
    high: float                         # highest of the last 60
    high_month: str
    high_ref: str | None
    capacity: Capacity | None = None
    floor: float = 0.0                  # barrels that only this route can deliver
    floor_note: str = ""

    @property
    def moved(self) -> float:
        return self.actual or 0.0

    @property
    def limit(self) -> float:
        """The most the model may use: the highest month, or the room in a public capacity if that is less."""
        most = self.high if self.capacity is None else min(self.high, self.capacity.room)
        return max(most, self.moved)

    @property
    def limit_basis(self) -> str:
        return "capacity" if self.capacity is not None and self.capacity.room < self.high else "highest"


@dataclass(frozen=True)
class StartPrice:
    """What a barrel is worth at a place before it travels, in $/bbl."""

    id: str                             # a PADD, or "TR:" and a part of the world
    value: float
    basis: str                          # source | example | yours
    text: str
    usual: float | None = None          # the price that the user's own replaced


@dataclass(frozen=True)
class Held:
    """A flow the model leaves as it was, because BARREL has no cost for it."""

    id: str
    name: str
    volume: float                       # kb/d in the month
    why: str
    average: float | None = None        # last 12 months


@dataclass(frozen=True)
class Flex:
    """How far one region could move away from what it did that month."""

    kind: str                           # a key of LEVERS
    region: str
    limit: float                        # kb/d
    note: str


@dataclass(frozen=True)
class RegionMonth:
    id: str
    lines: dict[str, dict]              # balance lines in the shape of the API's Quantity
    closing: float                      # barrels in EIA's totals that no single movement explains, kb/d
    imports_high: float                 # highest month for all imports together
    imports_month: str | None
    stocks_end: float | None
    stocks_low: float | None
    stocks_low_date: str | None


@dataclass(frozen=True)
class Month:
    product: str
    period: pd.Timestamp
    days: int
    value: float                        # price of the cargo, $/bbl
    value_text: str
    regions: dict[str, RegionMonth]
    arcs: tuple[Arc, ...]
    held: tuple[Held, ...]
    flex: tuple[Flex, ...]
    uncosted: tuple[str, ...]           # cost lines left out for lack of a public figure
    notes: tuple[str, ...]
    prices: dict[str, StartPrice] = field(default_factory=dict)
    base: str = GULF                    # what texts call the price of the cargo
    value_class: DataClass = DataClass.DERIVED
    past: bool = False                  # seen from a day before the logistics file. Its remarks on routes were not true or not known then, so they stay hidden


def supported(product: str) -> None:
    if product not in VALUE:
        name = D.text_name(product) if product in D.PRODUCTS else product
        raise ValueError(f"The network model covers gasoline, distillate, ULSD and jet fuel. BARREL does not have the transport costs to do the same for {name}.")


def arc_name(kind: str, origin: str, destination: str, mode: str) -> str:
    if kind == "import":
        return f"{D.region_name(origin)} to {D.in_text(destination)}"
    return f"{REGIONS[origin].short} to {D.in_text(destination)} {BY_MODE[mode]}"


def origin_text(a: Arc) -> str:
    """Where a flow starts, inside a sentence: "the Gulf Coast", "the Caribbean", "India"."""
    if a.kind == "domestic":
        return D.in_text(a.origin)
    name = D.region_name(a.origin)
    return f"the {name}" if name in {"Caribbean", "Mediterranean", "Middle East"} else name


def way_text(a: Arc) -> str:
    """The same movement inside a sentence: "from the Gulf Coast to the East Coast by pipeline"."""
    return f"from {origin_text(a)} to {D.in_text(a.destination)}" + ("" if a.kind == "import" else f" {BY_MODE[a.mode]}")


# ---------------------------------------------------------------------------
# The month
# ---------------------------------------------------------------------------
def month(repo: Repo, product: str, at: str | pd.Timestamp | None = None) -> Month:
    """Everything the model needs to know about one product in one month. Remembered until the data or the costs change.

    ``at`` is YYYY-MM. A full date stands for its month.
    """
    supported(product)
    if isinstance(at, str) and at:
        if not re.fullmatch(r"(1[7-9]|2[01])\d\d-(0[1-9]|1[0-2])(-\d\d)?", at):
            raise ValueError("Write the month as YYYY-MM, such as 2026-06.")
        at = at[:7]
    g, b = D.grid(repo, product), L.book()
    period = D.month_of(repo, at, g)
    return cached(repo, ("network month", product, period, b.stamp), lambda: _month(repo, b, g, product, period))


def _month(repo: Repo, b: L.Book, g: D.Grid, product: str, period: pd.Timestamp) -> Month:
    pos = g.row(period)
    value, value_text, value_class = _cargo_value(repo, product, period)
    base = AVERAGE if repo.edition == "public" else GULF
    entry = entry_lines(product, value, base=base)

    arcs, held = _domestic(repo, b, g, pos, product)
    more, other = _imports(b, g, pos, product, entry)
    arcs, held = arcs + more, held + other
    regions, flex = {}, []
    for r in PADDS:
        inside, ways = _region(repo, g, product, r, period, arcs, held)
        regions[r] = inside
        flex += ways
    left_out = sorted({f"{x.label.lower()} for {arc_name(a.kind, a.origin, a.destination, a.mode)}" for a in arcs for x in a.lines if not x.known})
    return Month(product, period, period.days_in_month, value, value_text, regions, tuple(arcs), tuple(held), tuple(flex), tuple(left_out),
                 tuple(_notes(repo, b, period, regions)), start_prices(repo, product, period, value, [a.origin for a in arcs if a.kind == "import"]), base, value_class, before_file(repo, b))


def _month_price(repo: Repo, id_: str, period: pd.Timestamp) -> tuple[float, str] | None:
    """A public spot price as the average of its days in one month."""
    s = P.price(repo, id_, "$/bbl")
    days = s[(s.index > period - pd.offsets.MonthEnd(1)) & (s.index <= period)]
    return None if days.empty else (float(days.mean()), f"{P.PRICES[id_].name}, average of {len(days)} days in {period:%B %Y}")


def _cargo_value(repo: Repo, product: str, period: pd.Timestamp) -> tuple[float, str, DataClass]:
    """The average Gulf Coast price in the month. Losses, insurance and interest grow with it. The public edition takes EIA's average for the country."""
    if repo.edition == "public":
        x = O.stand_in(repo, product, "$/bbl", period)
        if x is None or x.month != period:
            raise LookupError(f"The model needs a price to value the cargo, and EIA's outlook has no average for {period:%B %Y} yet. Choose another month.")
        return x.value, f"{x.text}. {O.LIMIT}", x.data_class
    found = _month_price(repo, VALUE[product], period)
    if found is None:
        d = P.PRICES[VALUE[product]]
        s = P.price(repo, d.id, "$/bbl")
        first = f"in {s.index[0]:%B %Y}" if len(s) else "later"
        raise LookupError(f"The model needs a price to value the cargo, and EIA's {d.name} price starts {first}. Choose a later month.")
    return *found, DataClass.DERIVED


def example_text(product: str, gulf: float, base: str = GULF) -> tuple[float, str]:
    """The hypothetical price of a foreign barrel, and how it was made."""
    less = L.fuel_credits().mid if product in CREDITED else 0.0
    return gulf - less, f"Hypothetical: {base} of ${gulf:,.2f}" + (f", less ${less:,.2f} for fuel credits. A US price includes them and a foreign price does not." if less else ".")


def start_prices(repo: Repo, product: str, period: pd.Timestamp, gulf: float, origins: list[str]) -> dict[str, StartPrice]:
    """The price each place starts from: a public one where EIA has it, and a hypothetical one everywhere else."""
    out = {}
    for r in PADDS:
        found = _month_price(repo, HOME[product][r], period) if r in HOME[product] else None
        out[r] = (StartPrice(r, found[0], "source", found[1]) if found else
                  StartPrice(r, gulf, "example", f"Hypothetical: {AVERAGE}. This public edition has no price for {D.in_text(r)}.") if repo.edition == "public" else
                  StartPrice(r, gulf, "example", f"Hypothetical: the Gulf Coast price. BARREL has no public price for {D.in_text(r)}."))
    value, text = example_text(product, gulf, AVERAGE if repo.edition == "public" else GULF)
    return out | {o: StartPrice(o, value, "example", text) for o in dict.fromkeys(origins)}


def entry_lines(product: str, gulf: float, price: float | None = None, credits: float | None = None, credits_pct: float = 0.0, shift: float = 0.0,
                base: str = GULF) -> tuple[L.CostLine, ...]:
    """What a foreign barrel costs on top of its trip: fuel credits, and its price at the origin against the Gulf Coast.

    At the start the two cancel, at every end of their ranges. ``price`` and ``credits`` are the user's own figures in $/bbl.
    ``credits_pct`` and ``shift`` belong to the what-if table: they move one of the two and leave the other where it was.
    """
    out, example = [], L.fuel_credits() if product in CREDITED else L.ZERO
    if product in CREDITED:
        line = L.credits_line() if credits is None else L.CostLine("fuel_credits", "regulatory", "Renewable fuel credits", "yours", L.Span.flat(credits), how="Your figure.")
        out.append(replace(line, fixed=line.fixed.times(1 + credits_pct / 100)))
    if price is not None:
        gap, basis, how = L.Span.flat(price - gulf), "yours", f"Your price of ${price:,.2f}, less {base} of ${gulf:,.2f}."
    else:
        gap, basis, how = example.times(-1) if credits is None and not credits_pct else L.Span.flat(-example.mid), "example", example_text(product, gulf, base)[1]
    out.append(L.CostLine("origin", "origin", f"Price at the origin, against {'the Gulf Coast' if base == GULF else 'the US average'}", basis, L.Span(*(gap.at(c) + shift for c in L.CASES)), how=how))
    return tuple(out)


def _window(pos: int) -> slice:
    return slice(max(0, pos - D.HIGH_MONTHS + 1), pos + 1)


def _peak(values: np.ndarray, pos: int, index: pd.DatetimeIndex) -> tuple[float, pd.Timestamp | None]:
    """The highest month in five years, and which one it was. Zero if nothing was reported."""
    w = values[_window(pos)]
    if np.isnan(w).all():
        return 0.0, None
    i = int(np.nanargmax(w))
    return float(w[i]), index[_window(pos)][i]


def _last_year(values: np.ndarray, days: np.ndarray, pos: int) -> tuple[float | None, float]:
    """Average and highest of the last 12 months. In the average, a month without a figure counts as nothing moved."""
    w = slice(max(0, pos - 11), pos + 1)
    v = values[w]
    if np.isnan(v).all():
        return None, 0.0
    return float((np.nan_to_num(v) * days[w]).sum() / days[w].sum()), float(np.nanmax(v))


def _domestic(repo: Repo, b: L.Book, g: D.Grid, pos: int, product: str) -> tuple[list[Arc], list[Held]]:
    """Corridors between regions, by mode. One with no public cost is held at what it moved."""
    arcs, held = [], []
    period = g.index[pos]
    for j, e in enumerate(g.edges):
        if e.kind != "domestic" or e.mode not in BY_MODE:
            continue
        v, now = g.values[:, j], D.num(g.values[pos, j])
        high, when = _peak(v, pos, g.index)
        if high <= 0:
            continue
        route = b.lane(e.origin, e.destination, e.mode, product)
        if route is not None and route.flag == "waiver" and not b.waiver_in(period.date()):
            route = b.on_us_ship(route, product)        # a foreign ship could not carry it in that month
        average, recent = _last_year(v, g.days, pos)
        if route is None:
            if max(now or 0, average or 0) >= TRACE:
                held.append(Held(e.id, arc_name("domestic", e.origin, e.destination, e.mode), now or 0.0, "BARREL has no public cost for this movement, so the model leaves it as it was.", average))
            continue
        cls, ref = D.published(e.keys, period)
        floor, note = _only_way(g, e, pos)
        arcs.append(Arc(e.id, "domestic", e.origin, e.destination, e.mode, route, tuple(L.trip_lines(b, route, product)), now, cls if now is not None else DataClass.UNAVAILABLE,
                        ref if now is not None else None, average, recent, high, D.iso(when), series_ref(e.keys[0], when) if len(e.keys) == 1 else None,
                        _capacity(repo, b, e, now, period), floor, note))
    whole = {e.id: j for j, e in enumerate(g.edges) if e.kind == "domestic" and e.mode == "all"}
    for id_, j in whole.items():
        split = [k for k, e in enumerate(g.edges) if e.id.startswith(f"{id_}:")]
        rest = D.num(D.remainder(g, j, split)[pos])
        if rest is not None and rest >= TRACE:
            origin, destination = id_.split(">")
            held.append(Held(f"{id_}:other", f"{REGIONS[origin].short} to {D.in_text(destination)}, mode not itemised", rest, "EIA does not say how these barrels moved, so they have no cost."))
    return arcs, held


def _only_way(g: D.Grid, e: D.Edge, pos: int) -> tuple[float, str]:
    """Barrels that no other route can deliver. Ships from the Gulf Coast to the Lower Atlantic are the one case EIA's data shows.

    EIA reports those landings on their own. Most go to Florida, which no products pipeline from the Gulf Coast reaches.
    """
    j = g.column.get("P3>P1C:marine") if e.id == "P3>P1:marine" else None
    landed = 0.0 if j is None else D.num(g.values[pos, j]) or 0.0
    if landed < TRACE:
        return 0.0, ""
    return min(landed, D.num(g.values[pos, g.column[e.id]]) or 0.0), ("Ships landed this much in the Lower Atlantic states in the month. Most of it goes to Florida, "
                                                                     "which no products pipeline from the Gulf Coast reaches. So the model keeps it on ships.")


def _capacity(repo: Repo, b: L.Book, e: D.Edge, own: float | None, period: pd.Timestamp) -> Capacity | None:
    """A cited capacity for the corridor, with the space the other products took in the month."""
    m = b.mode(e.origin, e.destination, e.mode)
    cap = m["published_capacity"] if m else None
    if not cap or not L.published_by(cap["as_of"], view_day(repo)):
        return None
    keys = [k for k in (f"M.move_{e.mode}.{p}.{e.destination}.{e.origin}" for p in TOGETHER) if repo.has(k)]
    if not keys:
        return None
    both = pd.concat([repo.get(k) for k in keys], axis=1).sum(axis=1, min_count=1)
    recent = both[(both.index <= period) & (both.index > period - pd.offsets.MonthEnd(D.HIGH_MONTHS))].dropna()
    if recent.empty or period not in recent.index:
        return None
    return Capacity(float(cap["value_kbd"]), cap["basis"], cap["as_of"], cap.get("method") or "", tuple(cap["source_ids"]), float(recent.max()), D.iso(recent.idxmax()),
                    max(0.0, float(recent[period]) - (own or 0.0)))


def _imports(b: L.Book, g: D.Grid, pos: int, product: str, entry: tuple[L.CostLine, ...]) -> tuple[list[Arc], list[Held]]:
    """Imports into each region, grouped by the part of the world they came from."""
    groups: dict[tuple[str, str], list[int]] = {}
    for j, e in enumerate(g.edges):
        if e.kind == "import" and e.region in PADDS:
            groups.setdefault((e.partner.trade_region, e.region), []).append(j)
    arcs, held = [], []
    period = g.index[pos]
    for (origin, r), js in sorted(groups.items(), key=lambda x: (x[0][1], D.TRADE_REGIONS.index(x[0][0]))):
        v = D.row_total(g.values[:, js])
        now = D.num(v[pos])
        high, when = _peak(v, pos, g.index)
        if high <= 0:
            continue
        route, (average, recent) = b.import_lane(origin, r, product), _last_year(v, g.days, pos)
        if route is None:
            if max(now or 0, average or 0) >= TRACE:
                held.append(Held(f"TR:{origin}>{r}", f"{origin} to {D.in_text(r)}", now or 0.0, "BARREL has no public freight cost for this trip, so the model leaves it as it was.", average))
            continue
        single = [k for j in js for k in g.edges[j].keys]
        cls, ref = D.published(tuple(single), period, listed=bool(g.listed[pos, js].any()))
        arcs.append(Arc(f"TR:{origin}>{r}", "import", f"TR:{origin}", r, route.mode, route, (*L.trip_lines(b, route, product), *entry), now,
                        cls if now is not None else DataClass.UNAVAILABLE, ref if now is not None else None, average, recent, high, D.iso(when),
                        series_ref(single[0], when) if len(single) == 1 else None))
    return arcs, held


# ---------------------------------------------------------------------------
# Inside each region
# ---------------------------------------------------------------------------
SUPPLY = ("field_production", "ethanol_blended", "biofuel_production")


def _region(repo: Repo, g: D.Grid, product: str, r: str, period: pd.Timestamp, arcs: list[Arc], held: list[Held]) -> tuple[RegionMonth, list[Flex]]:
    b = B.get_balance(repo, product, r, "M")
    v = b.values
    if period not in v.index:
        raise LookupError(f"EIA has no {D.text_name(product)} balance for {D.in_text(r)} in {period:%B %Y}.")
    now, recent = v.loc[period], v[(v.index <= period) & (v.index > period - pd.offsets.MonthEnd(D.HIGH_MONTHS))]
    has = lambda id_: id_ in v.columns

    def q(id_: str) -> dict:
        x = D.num(now[id_]) if has(id_) else None
        note = None if x is not None else "EIA did not report this for the month."
        return {"value": x, "unit": b.unit(id_), "data_class": DataClass.UNAVAILABLE if x is None else b.row(id_).data_class,
                "ref": None if x is None else balance_ref(b, id_, period), "period": D.iso(period), "note": note}

    other = [D.num(now[i]) for i in SUPPLY if has(i)]
    lines = {"demand": q("product_supplied"), "output": q("refinery_production"), "exports": q("exports"), "imports": q("imports"), "receipts": q("net_receipts"),
             "stock_change": q("stock_change"), "stocks_end": q("stocks_end"),
             "other_supply": D.quantity(sum(x for x in other if x is not None) if any(x is not None for x in other) else None, "kb/d", DataClass.DERIVED, period,
                                        note="Ethanol and other biofuels blended or made in the region.")}
    outside = (D.num(now["imports"]) or 0.0) + (D.num(now["net_receipts"]) or 0.0)
    moved = sum(a.moved * ((a.destination == r) - (a.origin == r)) for a in arcs)
    kept = sum(h.volume * ((h.id.split(">")[1].split(":")[0] == r) - (h.id.split(">")[0] == r)) for h in held)
    peak = recent["imports"].max()

    end = D.num(now["stocks_end"])
    low, low_day, top = _stock_range(repo, product, r, period)
    below = end is not None and low is not None and end < low            # EIA counts the month again, so it can end lower than any week did
    floor, day = (end, period) if below else (low, low_day)
    inside = RegionMonth(r, lines, outside - moved - kept, 0.0 if pd.isna(peak) else float(peak), None if pd.isna(peak) else D.iso(recent["imports"].idxmax()), end, floor,
                         None if day is None else D.iso(day))
    return inside, _flex(r, period, now, recent, end, low, low_day, top)


def _stock_range(repo: Repo, product: str, r: str, period: pd.Timestamp) -> tuple[float | None, pd.Timestamp | None, float | None]:
    """Lowest and highest weekly stock level since 2010, or in the ten years before an earlier month."""
    s = B.stock_series(repo, product, r, "W")
    if s is None or s.dropna().empty:
        s = B.stock_series(repo, product, r, "M")
    s = s[(s.index >= min(STOCKS_FROM, period - pd.DateOffset(years=10))) & (s.index <= period)].dropna()
    return (None, None, None) if s.empty else (float(s.min()), s.idxmin(), float(s.max()))


def _flex(r: str, period: pd.Timestamp, now: pd.Series, recent: pd.DataFrame, end: float | None, low: float | None, low_day: pd.Timestamp | None, top: float | None) -> list[Flex]:
    """The most that stocks, exports and refinery output could change, judged by what they have done before."""
    rate = KB_PER_MMBBL / period.days_in_month
    out = []

    def add(kind: str, limit: float, note: str) -> None:
        out.append(Flex(kind, r, max(0.0, limit), note))

    if end is not None and low is not None:
        since = min(STOCKS_FROM, period - pd.DateOffset(years=10)).year
        record = f"The lowest weekly level since {since} was {low:.1f} MMbbl on {P.day(low_day)}." if end >= low else f"The month ended at {end:.1f} MMbbl, below every weekly level since {since}. So the model may not draw more."
        add("draw", (end - low) * rate, f"{record} Tank bottoms are not public, so this is a record and not an operating minimum.")
        add("build", (top - end) * rate, f"The highest weekly level in the same years was {top:.1f} MMbbl. Tank space is not public by product.")
    exports = D.num(now["exports"])
    if exports is not None:
        add("fewer_exports", exports, f"Exports were {exports:,.1f} kb/d in the month.")
        add("more_exports", recent["exports"].max() - exports, f"The highest month for exports in five years was {recent['exports'].max():,.1f} kb/d.")
    output = D.num(now["refinery_production"]) if "refinery_production" in now else None
    if output is not None:
        most, least = recent["refinery_production"].max(), recent["refinery_production"].min()
        add("more_output", most - output, f"The highest month for refinery output in five years was {most:,.1f} kb/d.")
        add("less_output", output - least, f"The lowest month for refinery output in five years was {least:,.1f} kb/d.")
    add("unmet", D.num(now["product_supplied"]) or 0.0, "Implied demand in the month.")
    add("surplus", 1e6, "A last resort, so that the model always has an answer.")
    return out


# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------
def view_day(repo: Repo):
    """The day the dataset is seen from, or None for the latest."""
    return None if repo.as_of is None else repo.as_of.astimezone(EASTERN).date()


def before_file(repo: Repo, b: L.Book) -> bool:
    """Is the dataset seen from a day before the logistics file was collected?"""
    day = view_day(repo)
    return day is not None and f"{day:%Y-%m-%d}" < b.as_of


def _notes(repo: Repo, b: L.Book, period: pd.Timestamp, regions: dict[str, RegionMonth]) -> list[str]:
    out = []
    day = view_day(repo)
    if before_file(repo, b):
        out.append(f"The transport costs were collected on {P.day(pd.Timestamp(b.as_of))}, so nobody had them on {P.day(pd.Timestamp(day))}. Read this as today's costs applied to that month.")
    elif (pd.Timestamp(b.as_of) - period).days > OLD_DAYS:
        out.append(f"The transport costs are from {pd.Timestamp(b.as_of):%B %Y}. Freight in {period:%B %Y} was different, so the comparison shows what today's costs imply.")
    open_ = [(r, x.closing) for r, x in regions.items() if abs(x.closing) >= 1.0]
    if open_:
        parts = ", ".join(f"{x:+.1f}".replace("-", "−") + f" kb/d in {D.in_text(r)}" for r, x in open_)
        out.append(f"EIA's totals include barrels that no single movement explains: {parts}. The model keeps them as they were.")
    return out
