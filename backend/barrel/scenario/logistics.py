"""Transport costs, times and fees from ``data/reference/logistics.json``.

Every figure in that file was copied from a public source, worked out from public figures, or marked
as an assumption with a reason. This module reads them and keeps the label attached. It never fills
a gap: a trip with no public cost has no cost here, and the caller has to say so.

A cost line is worth ``fixed + share x value`` dollars a barrel, where ``value`` is the price of the
cargo. Tariffs, freight and fees are fixed. Losses, insurance, the harbor fee and interest grow with
the price. Keeping the two apart lets a break-even price be solved exactly.
"""

from __future__ import annotations

import calendar
import json
import re
from dataclasses import dataclass, replace
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

from ..config import get_settings
from ..core.taxonomy import PADDS, DataClass
from ..core.units import GALLONS_PER_BARREL

CASES = ("low", "mid", "high")
CLASS = {"tariff": DataClass.REPORTED, "source": DataClass.REPORTED, "derived": DataClass.DERIVED, "assumption": DataClass.SCENARIO,
         "example": DataClass.SCENARIO, "yours": DataClass.SCENARIO, "none": DataClass.UNAVAILABLE}
BASIS = {"tariff": "Filed tariff", "source": "Public source", "derived": "Worked out from public figures", "assumption": "Assumption",
         "example": "Hypothetical example", "yours": "Your figure", "none": "No public figure"}
#: The product whose transport costs apply. ULSD moves on the same lines and ships as other distillate.
FAMILY = {"GASOLINE": "GASOLINE", "DISTILLATE": "DISTILLATE", "ULSD": "DISTILLATE", "JET": "JET"}
#: Loading ports on the US duty-free list. The note on the duty items in the reference file names these countries.
DUTY_FREE = {"saint_john": "Canada", "vancouver_bc": "Canada", "regina": "Canada", "calgary": "Canada", "hardisty": "Canada", "tuxpan": "Mexico",
             "manzanillo_mx": "Mexico", "ulsan": "South Korea", "singapore": "Singapore", "cartagena": "Colombia", "callao": "Peru"}
TRANSPORT_LABEL = {"pipeline": "Pipeline tariff", "rail": "Rail freight", "truck": "Truck freight", "marine": "Freight"}
DAYS_IN_YEAR = 365
#: What renewable fuel credits could cost an importer: the share of each gallon that needs a credit, and dollars for one credit.
#: Round numbers on purpose. No free public source gives the price of a credit, and nobody should take these for one.
CREDITS = {"low": (0.12, 0.50), "mid": (0.14, 1.00), "high": (0.16, 1.50)}
#: Places that are one market. EIA counts Linden in New York Harbor, and Explorer and Enterprise call their Indiana ends Chicago.
MARKETS = {"linden": "new_york_harbor", "hammond": "chicago", "griffith": "chicago"}
#: The date of the first Jones Act waiver of 2026, from the title of source CBP_JONES_2026. Before it, only US ships could carry fuel between US ports.
WAIVER_FROM = date(2026, 3, 17)
#: A price outside this range, in $/bbl, is almost certainly in another unit. No product price that EIA publishes has been below $11.
PRICE_RANGE = (10.0, 1000.0)


@dataclass(frozen=True)
class Span:
    """A low, middle and high value."""

    low: float
    mid: float
    high: float

    def at(self, case: str = "mid") -> float:
        return getattr(self, case)

    def times(self, factor: float) -> Span:
        return Span(self.low * factor, self.mid * factor, self.high * factor)

    @staticmethod
    def flat(value: float) -> Span:
        return Span(value, value, value)

    @staticmethod
    def read(d: dict) -> Span:
        return Span(float(d["low"]), float(d["mid"]), float(d["high"]))


ZERO = Span.flat(0.0)


@dataclass(frozen=True)
class Figure:
    """A value that remembers where it came from."""

    span: Span
    basis: str                          # tariff | source | derived | assumption | example | yours | none
    how: str = ""
    source_ids: tuple[str, ...] = ()
    as_of: str | None = None
    confirmed: bool = True              # False where the last check could not open the document, or a newer one may exist

    @property
    def data_class(self) -> DataClass:
        return CLASS[self.basis]


@dataclass(frozen=True)
class CostLine:
    """One part of what a trip costs, in $/bbl: ``fixed`` plus ``share`` of the cargo's price."""

    id: str
    part: str                           # transport | terminal | handling | financing | loss | quality | regulatory | other
    label: str
    basis: str
    fixed: Span = ZERO
    share: Span = ZERO
    how: str = ""
    source_ids: tuple[str, ...] = ()
    as_of: str | None = None
    confirmed: bool = True

    @property
    def known(self) -> bool:
        """False where no public figure exists. Such a line is shown, but it is not counted as zero."""
        return self.basis != "none"

    @property
    def data_class(self) -> DataClass:
        return CLASS[self.basis]

    def value(self, price: float, case: str = "mid") -> float:
        return self.fixed.at(case) + self.share.at(case) * price


@dataclass(frozen=True)
class Route:
    """One trip between two places."""

    id: str
    mode: str                           # pipeline | marine | rail | truck
    origin: str                         # place ids
    destination: str
    origin_region: str                  # a PADD, or a region of the logistics file such as NWE
    destination_region: str
    systems: tuple[str, ...]
    products: tuple[str, ...]
    cost: Figure                        # tariff or freight only
    days: Figure | None
    loss: dict | None
    flag: str | None                    # jones_act | waiver | foreign
    status: str = ""
    note: str = ""
    blend: bool = False                 # the cost stands for a whole corridor and is not the rate of this one trip

    @property
    def imported(self) -> bool:
        return self.origin_region not in PADDS

    @property
    def barge(self) -> bool:
        """River barges pay no harbor fee, and the figures for losses and insurance are for tankers."""
        return "inland_waterways" in self.systems


def _text(*parts: str | None) -> str:
    return " ".join(p.strip() for p in parts if p)


#: What a reader has to know about a copied figure without the tick "verified" in the file.
UNCONFIRMED = "BARREL could not confirm this figure when it last checked its sources, so a newer one may apply."


def _figure(d: dict | None) -> Figure | None:
    if not d or d.get("mid") is None:
        return None
    confirmed = d["basis"] not in {"tariff", "source"} or bool(d.get("verified"))
    return Figure(Span.read(d), d["basis"], _text(d.get("method"), d.get("reason"), None if confirmed else UNCONFIRMED), tuple(d.get("source_ids") or ()), d.get("as_of"), confirmed)


def _route(r: dict) -> Route | None:
    cost = _figure(r["cost"])
    if cost is None:
        return None
    return Route(id=r["id"], mode=r["mode"], origin=r["origin_place"], destination=r["destination_place"], origin_region=r["origin_region"],
                 destination_region=r["destination_region"], systems=tuple(r["systems"]), products=tuple(r["products"]), cost=cost, days=_figure(r["transit_days"]),
                 loss=r["loss"], flag=r["flag_rule"], status=r.get("status") or "", note=r.get("notes") or "")


class Book:
    """The reference file, indexed for look-up."""

    def __init__(self, data: dict, stamp: int = 0):
        self.stamp = stamp                  # changes when the file does, so cached results can depend on it
        self.as_of: str = data["as_of"]
        self.places: dict[str, dict] = {p["id"]: p for p in data["places"]}
        self.regions: dict[str, dict] = {r["id"]: r for r in data["regions"]}
        self.systems: dict[str, dict] = {s["id"]: s for s in data["systems"]}
        self.sources: dict[str, dict] = {s["id"]: s for s in data["sources"]}
        self.handling: dict[str, dict] = {h["id"]: h for h in data["handling"]}
        self.gaps: list[str] = data["gaps"]
        self.routes: dict[str, Route] = {r.id: r for r in map(_route, data["routes"]) if r is not None}
        self._corridors: dict[tuple[str, str], dict] = {(c["origin_region"], c["destination_region"]): c for c in data["corridors"]}
        self.waiver_end = _waiver_end(data["conventions"]["flag_rule"]["waiver"])

    # -- places and names ---------------------------------------------------
    def place_name(self, id_: str) -> str:
        return self.places[id_]["name"]

    def system_names(self, r: Route) -> list[str]:
        """Names of the pipelines on a route, without a remark in brackets at the end. A river or "Railroads" is not a carrier."""
        return [re.sub(r"\s*\([^()]*\)$", "", self.systems[s]["name"]) for s in r.systems if self.systems[s]["kind"] not in {"network", "waterway"}]

    def cite(self, ids) -> list[dict]:
        """Publisher, title, link and date for each source, in the order first used."""
        out = []
        for i in dict.fromkeys(ids):
            s = self.sources.get(i)
            if s:
                out.append({"id": i, "publisher": s["publisher"], "title": s["title"], "url": s["url"], "date": s.get("published") or s.get("accessed")})
        return out

    # -- corridors ----------------------------------------------------------
    def corridor(self, origin: str, destination: str) -> dict | None:
        return self._corridors.get((origin, destination))

    def mode(self, origin: str, destination: str, mode: str) -> dict | None:
        c = self.corridor(origin, destination)
        return next((m for m in c["modes"] if m["mode"] == mode), None) if c else None

    def lane(self, origin: str, destination: str, mode: str, product: str) -> Route | None:
        """The typical trip for a whole corridor. ``None`` where the file has no cost for this product and mode."""
        m = self.mode(origin, destination, mode)
        d = next((d for d in m["defaults"] if FAMILY[product] in d["products"]), None) if m else None
        if d is None or d["route_id"] not in self.routes:
            return None
        cost, days, own = _figure(d["cost"]), _figure(d["transit_days"]), self.routes[d["route_id"]]
        return replace(own, cost=cost, days=days, note=d.get("note") or "", blend=cost.span != own.cost.span) if cost else None

    def waiver_in(self, month_end: date) -> bool:
        """Did the Jones Act waiver cover any day of this month?"""
        return WAIVER_FROM <= month_end and (self.waiver_end is None or month_end.replace(day=1) <= self.waiver_end)

    def on_us_ship(self, r: Route, product: str) -> Route | None:
        """The same trip on a US ship, which needs no waiver. ``None`` where the file has no cost for it."""
        return next((x for x in self.routes.values() if x.flag == "jones_act" and (x.origin, x.destination, x.mode) == (r.origin, r.destination, r.mode) and FAMILY[product] in x.products), None)

    def import_corridor(self, trade_region: str, padd: str) -> dict | None:
        return next((c for (_, to), c in self._corridors.items() if to == padd and c["kind"] == "import" and trade_region in c["trade_regions"]), None)

    def import_lane(self, trade_region: str, padd: str, product: str) -> Route | None:
        """The typical trip from one foreign region into one PADD."""
        c = self.import_corridor(trade_region, padd)
        lanes = (self.lane(c["origin_region"], padd, m["mode"], product) for m in c["modes"]) if c else ()
        return next((x for x in lanes if x is not None), None)


def _waiver_end(text: str) -> date | None:
    """The last loading day under the Jones Act waiver, from the sentence that explains it."""
    found = re.search(r"(\d{1,2} [A-Z][a-z]+ \d{4})", text)
    return datetime.strptime(found.group(1), "%d %B %Y").date() if found else None


@lru_cache(maxsize=2)
def _load(path: Path, changed: int) -> Book:
    return Book(json.loads(path.read_text(encoding="utf-8")), changed)


def book() -> Book:
    """The reference file. An edit to it is picked up at once."""
    path = get_settings().reference_dir / "logistics.json"
    return _load(path, path.stat().st_mtime_ns)


def market(place: str) -> str:
    return MARKETS.get(place, place)


@lru_cache(maxsize=2)
def _load_hubs(path: Path, changed: int) -> dict[str, dict]:
    return {h["place_id"]: h for h in json.loads(path.read_text(encoding="utf-8"))["hubs"] if h["place_id"]}


def hubs() -> dict[str, dict]:
    """Which public prices fit each place, from ``market_hubs.json``."""
    path = get_settings().reference_dir / "market_hubs.json"
    return _load_hubs(path, path.stat().st_mtime_ns)


def quoted_at(place: str, key: str) -> bool:
    """Is a public price quoted at this very place? The Gulf Coast price has no single hub, so it counts at each port that the hub file gives it to."""
    fits = {p: s["fit"] for p, h in hubs().items() for s in h["price_series"] if s["key"] == key}
    return fits.get(market(place)) == ("hub" if "hub" in fits.values() else "region")


# ---------------------------------------------------------------------------
# What a trip costs
# ---------------------------------------------------------------------------
def item_line(b: Book, id_: str, line: str, part: str, label: str, extra: str = "") -> CostLine:
    """One fee from the file. A fee in percent becomes a share of the cargo's price."""
    h = b.handling[id_]
    span, percent = Span.read(h["value"]), h["unit"].startswith("%")
    return CostLine(line, part, label, h["basis"], ZERO if percent else span, span.times(0.01) if percent else ZERO,
                    _text(h.get("what_it_is"), h.get("method"), h.get("reason"), extra), tuple(h.get("source_ids") or ()), h.get("as_of"))


def missing_line(line: str, part: str, label: str, why: str) -> CostLine:
    return CostLine(line, part, label, "none", how=why)


def _loss_line(b: Book, r: Route) -> CostLine:
    if not r.loss:
        return missing_line("loss", "loss", "Losses", "BARREL found no public figure for losses on this route, so they are left out.")
    ids, basis = tuple(r.loss.get("source_ids") or ()), r.loss["basis"]
    how = "The loss Argus uses for a tanker voyage." if r.mode == "marine" else "The loss charge in the pipeline's tariff."
    if r.loss.get("usd_per_bbl") is not None:
        return CostLine("loss", "loss", "Losses", basis, Span.flat(float(r.loss["usd_per_bbl"])), how=how, source_ids=ids)
    return CostLine("loss", "loss", "Losses", basis, share=Span.flat(float(r.loss["pct"]) / 100), how=_text(how, f"{r.loss['pct']:g}% of the cargo.", r.loss.get("reason")), source_ids=ids)


def _dock_line(b: Book, r: Route, product: str) -> CostLine:
    """Moving barrels from the pipeline market onto a ship. Only two US ports have a public figure, and San Francisco's leaves out jet fuel."""
    id_ = "terminal_pipe_to_vessel_gulf" if r.origin_region == "P3" else "terminal_pipe_to_vessel_sf" if r.origin == "san_francisco" else None
    if id_ and FAMILY[product] in {FAMILY.get(p) for p in b.handling[id_]["applies_to"]["products"]}:
        return item_line(b, id_, "dock", "terminal", "Loading onto the vessel")
    return missing_line("dock", "terminal", "Loading onto the vessel", f"BARREL found no public loading fee for {b.place_name(r.origin)}, so it is left out.")


def interest_line(b: Book, days: Span, label: str = "Interest while in transit") -> CostLine:
    """The money tied up in the cargo: price x yearly rate x days / 365."""
    h = b.handling["interest_in_transit"]
    rate = Span.read(h["value"])
    share = Span(*(rate.at(c) / 100 * days.at(c) / DAYS_IN_YEAR for c in CASES))
    return CostLine("interest", "financing", label, h["basis"], share=share, how=f"{rate.mid:g}% a year for {days.mid:.1f} days. {h['reason']}", as_of=h["as_of"])


def fuel_credits() -> Span:
    """The example cost of fuel credits in $/bbl: share of each gallon x price of a credit x 42 gallons."""
    return Span(*(share * credit * GALLONS_PER_BARREL for share, credit in (CREDITS[c] for c in CASES)))


def credits_line() -> CostLine:
    """What an importer of gasoline or road diesel owes on top of the duty. A hypothetical example that the user can replace."""
    (less, cheap), (share, credit), (more, dear) = (CREDITS[c] for c in CASES)
    return CostLine("fuel_credits", "regulatory", "Renewable fuel credits", "example", fuel_credits(), how=(
        f"A hypothetical example, not a published figure. Whoever imports gasoline or road diesel has to hand in renewable fuel credits (RINs). Here {share:.0%} of each gallon needs a credit, "
        f"and a credit costs ${credit:.2f}. That makes {100 * share * credit:.0f} cents a gallon. The low end uses {less:.0%} and ${cheap:.2f}, the high end {more:.0%} and ${dear:.2f}. "
        "EPA publishes the percentage for each year. Take the price of a credit from your broker, then enter your own cost."))


def trip_lines(b: Book, r: Route, product: str) -> list[CostLine]:
    """Every cost of one trip, without the price of the barrel or the terminal at the far end."""
    ship = r.mode == "marine" and not r.barge
    out = [CostLine("transport", "transport", TRANSPORT_LABEL[r.mode], r.cost.basis, r.cost.span, how=r.cost.how, source_ids=r.cost.source_ids, as_of=r.cost.as_of, confirmed=r.cost.confirmed)]
    if r.mode == "marine" and not r.imported:
        out.append(_dock_line(b, r, product))
    out.append(_loss_line(b, r))
    if ship:
        insurance = item_line(b, "insurance_marine", "insurance", "other", "Cargo insurance", b.handling["insurance_marine"]["notes"])
        out.append(replace(insurance, basis="assumption"))      # Argus gives the rate for voyages to South America, and every voyage here ends in the US
        out.append(item_line(b, "harbor_maintenance_fee", "harbor_fee", "regulatory", "Harbor maintenance fee"))
    if r.imported:
        if r.origin in DUTY_FREE:
            duty = b.handling["duty_distillate" if FAMILY[product] == "DISTILLATE" else "duty_gasoline_jet"]
            out.append(CostLine("duty", "regulatory", "Import duty", "source", how=(
                f"No duty on goods from {DUTY_FREE[r.origin]} that meet the origin rules of its trade agreement with the US. Extra tariffs under other laws are not included."), source_ids=tuple(duty["source_ids"]), as_of=duty["as_of"]))
        else:
            out.append(item_line(b, "duty_distillate" if FAMILY[product] == "DISTILLATE" else "duty_gasoline_jet", "duty", "regulatory", "Import duty",
                                 "Extra tariffs under other laws are not included."))
        out.append(item_line(b, "superfund_tax", "petroleum_tax", "regulatory", "Federal petroleum tax"))
    if r.days:
        out.append(interest_line(b, r.days.span))
    else:
        out.append(missing_line("interest", "financing", "Interest while in transit", "The travel time is not known, so interest is left out."))
    return out


def total(lines: list[CostLine] | tuple[CostLine, ...], price: float, case: str = "mid") -> float:
    """The sum of the lines that have a figure."""
    return sum(x.value(price, case) for x in lines if x.known)


def weakest(lines) -> DataClass:
    """How far to trust a total: one assumption makes the whole sum an assumption."""
    bases = {x.basis for x in lines if x.known}
    return DataClass.SCENARIO if bases & {"assumption", "example", "yours"} else DataClass.DERIVED


def published_by(as_of: str | None, view: date | None) -> bool:
    """Was a figure public on ``view``? Dates in the file can be a year, a month, a day or two of them in one text; the last one counts.

    "2024" can mean any day of 2024 and "2026-11" any day of that November, so each counts from its last day.
    """
    if view is None or not as_of:
        return True
    parts = [(int(y), int(m or 12), int(d or 0)) for y, m, d in re.findall(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", as_of)]
    return not parts or max(date(y, m, d or calendar.monthrange(y, m)[1]) for y, m, d in parts) <= view


def check_price(value: float, where: str) -> None:
    """Refuse a price that is almost certainly $/gal or c/gal, entered as $/bbl."""
    if not PRICE_RANGE[0] <= value <= PRICE_RANGE[1]:
        raise ValueError(f"The price for {where} is {value:,.2f} $/bbl, which looks like the wrong unit. Enter $/bbl, $/gal or c/gal and name the unit.")
