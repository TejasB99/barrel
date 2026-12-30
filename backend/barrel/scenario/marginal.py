"""Where does the next barrel come from, what does it cost when it lands, and when does it arrive?

For one destination, grade, volume and date, this module lists every trip that BARREL has a public cost
for, adds up what a barrel costs by the time it lands, and puts the options in order:

    landed cost = price at the origin + transport + terminal + handling + financing + losses
                  + quality + duty and fees + other

Three rules keep the answer honest:

* The price at the origin is a published spot price, or a price the user types. Where neither exists, the
  option is listed with its trip cost and the price below which it would win, but it is not ranked. A
  hypothetical price stands beside it, so that the user has a place to start.
* Volume comes from what a corridor has carried before. That is history, not an offer.
* Nothing here is a quote. Nobody has offered these barrels at these prices.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from datetime import date, timedelta
from functools import cache

import pandas as pd

from ..analytics import arbitrage as A
from ..analytics import flow_data as D
from ..analytics import outlook_prices as O
from ..analytics import pricing as P
from ..analytics.lineage import series_ref
from ..analytics.signal_features import cached
from ..core.taxonomy import PADDS, REGIONS, DataClass
from ..core.units import convert_price
from ..store.repo import Repo
from . import logistics as L
from .logistics import hubs, market
from .network_data import AVERAGE, GULF, Month, before_file, month, origin_text, view_day, way_text
from .network_report import MODE_NAMES, cost_line, _join, _money
from .specification import check as specification

WINDOW_DAYS = 30                        # days over which the volume is lifted, unless the user says otherwise
VOLUME_KB = 300.0                       # one medium-range tanker, the cargo size in the freight model
HORIZON_DAYS = 365
STALE_DAYS = 7
CENT = 0.005                            # $/bbl. Two costs closer than this print the same
PRICE_IDS = {d.key: d.id for d in P.PRICES.values()}


@dataclass(frozen=True)
class Grade:
    """A specification the user can ask for. The ids match the prices in ``market_hubs.json``."""

    id: str
    name: str
    short: str                          # the name in the middle of a sentence
    product: str                        # the product whose flows and transport costs apply
    note: str = ""
    credits: bool = True                # an importer owes renewable fuel credits on it. Heating oil and jet fuel are free of them


GRADES: dict[str, Grade] = {g.id: g for g in (
    Grade("ULSD", "ULSD, 15 ppm sulfur", "ULSD", "DISTILLATE"),
    Grade("ULSD_CARB", "CARB diesel for California", "CARB diesel", "DISTILLATE", "Only Los Angeles has a public price for this grade."),
    Grade("HEATING_OIL", "No. 2 heating oil", "heating oil", "DISTILLATE", "Only New York Harbor has a public price for this grade.", credits=False),
    Grade("GASOLINE_CONV", "Conventional regular gasoline", "conventional gasoline", "GASOLINE", "EIA's New York and Gulf Coast prices are for this grade."),
    Grade("RBOB", "RBOB, before ethanol", "RBOB", "GASOLINE", "Only Los Angeles has a public price for this grade. California takes only RBOB made to its own recipe, called CARBOB."),
    Grade("CBOB", "CBOB, before ethanol", "CBOB", "GASOLINE", "No public price exists. The conventional gasoline price is the closest."),
    Grade("JET", "Jet fuel", "jet fuel", "JET", "Only the Gulf Coast has a public price.", credits=False),
)}

#: Days between the decision to buy and loading, then days to unload.
LEAD = {
    "pipeline": (L.Span(0, 2.5, 5), "derived", "Products pipelines pump each grade once in a five-day cycle, so a batch waits up to five days for its slot. Lines close nominations before that, so check the carrier's calendar."),
    "marine": (L.Span(5, 10, 15), "assumption", "Time to find a ship, reach the dock and load. No public source gives it, so enter your own if you have a ship in place."),
    "rail": (L.Span(3, 7, 14), "assumption", "Time to line up rail cars. No public source gives it. Travel times for trains already include loading and unloading."),
    "truck": (L.Span(1, 2, 5), "assumption", "Time to line up trucks. No public source gives it."),
}
LEAD_SOURCES = {"pipeline": ("COL_MANUAL_2", "PPL_MANUAL", "EXPL_100_135")}
UNLOAD = {"marine": L.Span(1, 2, 3)}    # the freight model allows three to four port days for loading and unloading together
UNLOAD_NOTE = "One to three days to unload a ship. The freight model allows three to four port days for loading and unloading together."

#: Cost lines the user can overwrite, with the part of the landed cost each belongs to.
LINES = {"transport": ("transport", "Transport"), "dock": ("terminal", "Loading onto the vessel"), "terminal": ("terminal", "Terminal at the destination"),
         "inspection": ("handling", "Inspection"), "loss": ("loss", "Losses"), "insurance": ("other", "Cargo insurance"), "harbor_fee": ("regulatory", "Harbor maintenance fee"),
         "duty": ("regulatory", "Import duty"), "petroleum_tax": ("regulatory", "Federal petroleum tax"), "fuel_credits": ("regulatory", "Renewable fuel credits"),
         "interest": ("financing", "Interest while in transit"),
         "quality": ("quality", "Quality adjustment"), "other": ("other", "Other costs")}
PARTS = {"origin": "Price at the origin", "transport": "Transport", "terminal": "Terminal", "handling": "Handling", "financing": "Financing", "loss": "Losses",
         "quality": "Quality", "regulatory": "Duty and fees", "other": "Other"}
EDITABLE = (*LINES, "transit_days", "available_kb")

STATEMENT = ("This is a worked example, not a quote. It adds typical costs to the last published prices. Nobody has offered these barrels at these prices, "
             "and the price will move before they land.")
METHOD = [
    "The price at the origin is the last spot price that EIA published for that market, or a price you type. An option without either is not ranked.",
    "An origin without a public price comes with a hypothetical one: the Gulf Coast price, or the Los Angeles price for a port on the West Coast. For a foreign barrel it is less the cost of fuel credits, because a US price includes them and a foreign price does not. "
    "It is an example and not an offer. The option joins the ranking only when you accept that price or type your own.",
    "Transport is the pipeline's filed tariff, or an estimate of freight from public ship earnings, distances and fuel use. Every line shows which.",
    "Losses, insurance, the harbor fee and interest are shares of the cargo's price, so they grow with it.",
    "The arrival date is the order date, plus the wait to load, plus the travel time, plus unloading. The early and late dates use the short and long end of each.",
    "Volume compares the last reported month with the highest month in five years on the same corridor. The gap is what history supports, not an offer.",
    "Options that arrive in time, and that history supports, are ranked by landed cost. The marginal barrel is the last one needed to cover your volume.",
]
LIMITATIONS = [
    "Spot prices are for the day they were published. Your barrel lands later, at a price that nobody knows yet.",
    "Published prices cover New York Harbor, the Gulf Coast and Los Angeles only. For every other origin you need your own price.",
    "Freight and line space change every day and are quoted privately. BARREL has no public source for either.",
    "Importers of gasoline and road diesel owe renewable fuel credits (RINs). No free public source gives their price, so the cost here is a hypothetical example. Replace it with your own.",
    "Sanctions and extra tariffs are not included.",
    "The corridor history is for a whole region and all grades together. It does not show whether a certain dock, line or grade has room.",
    "The costs are today's, even when you look at a past date.",
]
#: The same words for the public edition, which has no spot prices. They take the place of the lines with these numbers.
PUBLIC_STATEMENT = ("This is a worked example, not a quote. This public edition has no spot prices, so it adds typical costs to the price that you type at the origin. "
                    "Nobody has offered these barrels, and the price will move before they land.")
PUBLIC_METHOD = {
    0: "The price at the origin is one that you type. An option without a price is not ranked.",
    1: "Every origin comes with a hypothetical price to start from: EIA's average wholesale price for the country in this month, less the cost of fuel credits for a foreign barrel, because a US price includes them and a foreign price does not. "
       "It is an example and not an offer. The option joins the ranking only when you accept that price or type your own.",
}
PUBLIC_LIMITATIONS = {
    0: "A price holds for the day it was made. Your barrel lands later, at a price that nobody knows yet.",
    1: "EIA's average is for the whole country and a whole month, so differences between places are missing until you type your own prices.",
}


def _note(repo: Repo, g: Grade) -> str:
    """What to know about a grade. Where EIA publishes a price for it does not matter in an edition without prices."""
    return g.note if repo.edition != "public" else " ".join(x for x in re.split(r"(?<=\.) ", g.note) if "price" not in x)


def _words(repo: Repo) -> dict:
    """What the answer is, how it was made and where it fails, in the words of this edition."""
    if repo.edition != "public":
        return {"statement": STATEMENT, "method": METHOD, "limitations": LIMITATIONS}
    swap = lambda lines, new: [new.get(i, text) for i, text in enumerate(lines)]
    return {"statement": PUBLIC_STATEMENT, "method": swap(METHOD, PUBLIC_METHOD), "limitations": swap(LIMITATIONS, PUBLIC_LIMITATIONS)}


# ---------------------------------------------------------------------------
# What the user asks for
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class OwnPrice:
    """A price the user has for one origin, in $/bbl. With ``example`` the user accepts BARREL's hypothetical price instead."""

    place: str
    value: float = 0.0
    label: str = "Your price"
    day: str | None = None
    example: bool = False


@dataclass(frozen=True)
class LineEdit:
    option: str
    line: str                           # one of EDITABLE
    value: float


@dataclass(frozen=True)
class Need:
    destination: str = "new_york_harbor"
    grade: str = "ULSD"
    volume_kb: float = VOLUME_KB
    window_days: int = WINDOW_DAYS
    order_date: date | None = None      # when the user would buy. Today, or the day of the view
    needed_by: date | None = None
    modes: tuple[str, ...] = ()         # empty means every mode
    rvp_psi: float | None = None        # for the gasoline specification check
    prices: tuple[OwnPrice, ...] = ()
    edits: tuple[LineEdit, ...] = ()
    waits: tuple[tuple[str, float], ...] = ()                   # the user's own days to load, by mode


def check_need(b: L.Book, n: Need) -> None:
    if n.grade not in GRADES:
        raise LookupError(f"Unknown grade: {n.grade}. Choose from {', '.join(GRADES)}.")
    if n.destination not in b.places or b.places[n.destination]["region"] not in PADDS:
        raise LookupError(f"Unknown destination: {n.destination}. Choose one from the list.")
    if not 1 <= n.volume_kb <= 100_000:
        raise ValueError("The volume must be above zero: at least 1 and at most 100,000 thousand barrels.")
    if not 1 <= n.window_days <= HORIZON_DAYS:
        raise ValueError("Choose a lifting period of 1 to 365 days.")
    if n.order_date and n.needed_by:
        if n.needed_by < n.order_date:
            raise ValueError("The delivery date is before the order date.")
        if (n.needed_by - n.order_date).days > HORIZON_DAYS:
            raise ValueError("Choose a delivery date within a year of the order date.")
    if set(n.modes) - set(LEAD):
        raise ValueError(f"Choose transport from {', '.join(LEAD)}.")
    for what, ids in (("Enter one price for each origin.", [market(p.place) for p in n.prices]), ("Change each cost only once.", [(e.option, e.line) for e in n.edits]),
                      ("Enter one wait for each kind of transport.", [mode for mode, _ in n.waits])):
        if len(set(ids)) < len(ids):
            raise ValueError(what)
    for p in n.prices:
        if p.place not in b.places:
            raise LookupError(f"Unknown origin: {p.place}.")
        if not p.example:
            L.check_price(p.value, b.place_name(p.place))
    for e in n.edits:
        if e.line not in EDITABLE:
            raise ValueError(f"You cannot change '{e.line}'. Choose from {', '.join(EDITABLE)}.")
        if not math.isfinite(e.value) or (e.line not in {"quality", "other"} and e.value < 0) or (e.line not in {"available_kb"} and abs(e.value) > 1000):
            raise ValueError(f"{e.value:g} is not a possible value for {LINES.get(e.line, ('', e.line.replace('_', ' ')))[1].lower()}.")
    for mode, days in n.waits:
        if mode not in LEAD or not 0 <= days <= 180:
            raise ValueError("The wait to load must be 0 to 180 days.")


# ---------------------------------------------------------------------------
# Prices at the origin
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Price:
    """What one barrel costs at one place, in $/bbl."""

    value: float
    day: pd.Timestamp | None
    name: str
    fit: str                            # hub: a price for this place | region: a price for the wider market | yours | example: hypothetical
    grade: str | None                   # grade the price is for, or None for the user's own
    data_class: DataClass
    ref: str | None = None
    price_id: str | None = None
    called: str = GULF                  # what a sentence calls it when it stands for a market without a price


def average_price(repo: Repo, grade: Grade) -> Price | None:
    """EIA's average for the country in this month. It gives the public edition, which has no price at any place, something to compare with."""
    x = O.stand_in(repo, grade.id) if repo.edition == "public" else None
    return None if x is None else Price(x.value, None, x.text, "average", grade.id, x.data_class, series_ref(x.average.key, x.month), called=AVERAGE)


def public_price(repo: Repo, place: str, grade: Grade, table: dict[str, dict] | None = None) -> Price | None:
    """The published price for a place, in the grade asked for if there is one. Never the price of another market.

    A caller with many places passes ``hubs()`` as ``table``, so that the file is looked at once.
    """
    hub = (hubs() if table is None else table).get(place)
    found = []
    for s in hub["price_series"] if hub else []:
        id_ = PRICE_IDS.get(s["key"])
        if s["fit"] == "nearest" or id_ is None or s["product"] not in GRADES or GRADES[s["product"]].product != grade.product:
            continue
        d, values = P.PRICES[id_], P.price(repo, id_)
        if len(values):
            day = values.index[-1]
            found.append(Price(float(convert_price(float(values.iloc[-1]), d.unit, "$/bbl")), day, d.name, s["fit"], s["product"], DataClass.REPORTED, series_ref(s["key"], day), id_))
    return next((p for p in found if p.grade == grade.id), found[0] if found else None)


def is_local(b: L.Book, place: str, p: Price | None) -> bool:
    """Is a public price the price at this very place? The Gulf Coast price has no single hub. BARREL buys at it in every Gulf port, so it is the price there for a buyer too."""
    return p is not None and (p.fit == "hub" or b.places[place]["region"] == "P3")


def yardstick(b: L.Book, place: str, base: Price | None, public) -> Price | None:
    """The public price that a hypothetical one starts from. Ports on the West Coast follow Los Angeles, because no pipeline brings them fuel from the Gulf Coast.

    With the Gulf Coast price, San Francisco looked far cheaper than Los Angeles, and every test of the answer sent the reader there.
    """
    west = public("los_angeles") if b.places[place]["region"] == "P5" else None
    return base if west is None else replace(west, called="the Los Angeles price")


def example_price(b: L.Book, place: str, start: Price | None) -> Price | None:
    """A hypothetical price for an origin without a public one: the price of a market with one, less the fuel credits that a US price includes and a foreign price does not."""
    if start is None:
        return None
    less = L.fuel_credits().mid if b.places[place]["region"] not in PADDS and GRADES[start.grade].credits else 0.0
    text = f"Hypothetical: {start.called} of {_money(start.value)}" + (f", less {_money(less)} for fuel credits. A US price includes them and a foreign price does not." if less else ".")
    return Price(start.value - less, start.day, text, "example", start.grade, DataClass.SCENARIO)


def _own_price(b: L.Book, n: Need, place: str, start: Price | None) -> Price | None:
    p = next((p for p in n.prices if market(p.place) == market(place)), None)
    if p is None or p.example:
        return None if p is None else example_price(b, place, start)
    return Price(p.value, None if p.day is None else pd.Timestamp(p.day), p.label, "yours", None, DataClass.SCENARIO)


# ---------------------------------------------------------------------------
# Trips
# ---------------------------------------------------------------------------
Path_ = tuple[L.Route, ...]


def trips(b: L.Book, destination: str, product: str, priced=lambda place: False, published=lambda place: False) -> list[Path_]:
    """Every trip to a destination: direct ones, then two pipelines in a row where the start has a price and the joint has no published one."""
    here, region = market(destination), b.places[destination]["region"]
    direct = [r for r in b.routes.values() if market(r.destination) == here and market(r.origin) != here and product in r.products]
    out: list[Path_] = [(r,) for r in direct]
    starts = {market(r.origin) for r in direct}
    for last in direct:
        if last.mode != "pipeline" or published(last.origin):
            continue                                    # a published price at the joint already includes the first trip
        out += [(first, last) for first in b.routes.values()
                if first.mode == "pipeline" and market(first.destination) == market(last.origin) and product in first.products
                and first.origin_region in PADDS and first.origin_region != region and market(first.origin) not in starts and priced(first.origin)]
    return out


def trip_id(path: Path_) -> str:
    return "+".join(r.id for r in path)


def _add(a: L.Span, b: L.Span) -> L.Span:
    return L.Span(a.low + b.low, a.mid + b.mid, a.high + b.high)


_TRUST = ("tariff", "source", "derived", "assumption", "example")


def _merge(lines: list[L.CostLine]) -> L.CostLine:
    """One line for the same cost on both legs. It takes the weaker label of the two."""
    known = [x for x in lines if x.known]
    if not known:
        return lines[0]
    out = known[0]
    for x in known[1:]:
        out = replace(out, fixed=_add(out.fixed, x.fixed), share=_add(out.share, x.share), basis=max(out.basis, x.basis, key=_TRUST.index), source_ids=out.source_ids + x.source_ids, confirmed=out.confirmed and x.confirmed)
    how = " Then: ".join(dict.fromkeys(x.how for x in lines))
    return replace(out, how=how + (" The two rates are added together. A joint rate may be lower." if out.id == "transport" and len(known) > 1 else ""))


def trip_cost(b: L.Book, path: Path_, n: Need, grade: Grade, price: Price | None) -> list[L.CostLine]:
    """Every cost between the origin and the destination tank, without the price of the barrel."""
    by_id: dict[str, list[L.CostLine]] = {}
    for leg in path:
        for x in L.trip_lines(b, leg, grade.product):
            by_id.setdefault(x.id, []).append(x)
    lines = {i: _merge(xs) for i, xs in by_id.items()}
    lines["terminal"] = L.item_line(b, "terminal_products_throughput", "terminal", "terminal", LINES["terminal"][1])
    lines["inspection"] = L.item_line(b, "inspection", "inspection", "handling", LINES["inspection"][1])
    lines["quality"] = _quality(grade, price)
    if path[0].imported and grade.credits:
        lines["fuel_credits"] = L.credits_line()
    for e in n.edits:
        if e.option == trip_id(path) and e.line in LINES:
            part, label = LINES[e.line]
            lines[e.line] = L.CostLine(e.line, part, lines[e.line].label if e.line in lines else label, "yours", L.Span.flat(e.value), how="Your figure.")
    return [lines[i] for i in LINES if i in lines]


def _quality(grade: Grade, price: Price | None) -> L.CostLine:
    label = LINES["quality"][1]
    if price is None or price.grade is None:
        return L.CostLine("quality", "quality", label, "assumption", how="Zero, because your price should already be for the grade you need.")
    if price.grade == grade.id:
        return L.CostLine("quality", "quality", label, "assumption", how="Zero, because the price is for the grade you asked for.")
    return L.missing_line("quality", "quality", label, f"The price is for {GRADES[price.grade].short}, and you asked for {grade.short}. Enter what the difference is worth.")


# ---------------------------------------------------------------------------
# Volume that history supports
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Room:
    """What a corridor carried last, and how much more it has carried before."""

    shared: str                         # options with the same text here compete for the same space
    now: float | None                   # None where EIA reported nothing for the month
    average: float | None
    high: float | None
    high_month: str | None
    spare: float | None                 # kb/d, or None where BARREL cannot tell
    text: str
    month: str | None = None
    now_class: DataClass = DataClass.DERIVED
    now_ref: str | None = None          # EIA's own series, where one series is the whole corridor
    high_ref: str | None = None


def _room(m: Month, path: Path_, product: str) -> Room:
    """The tightest leg that EIA reports. It reports movements between regions, never inside one."""
    found = [x for x in (_leg_room(m, leg, product) for leg in path) if x is not None]
    if not found:
        return Room(trip_id(path), None, None, None, None, None, "This trip stays inside one region, and EIA reports only movements between regions. So BARREL cannot say how much volume it supports.")
    return min(found, key=lambda x: x.spare if x.spare is not None else math.inf)


def _leg_room(m: Month, leg: L.Route, product: str) -> Room | None:
    to = leg.destination_region
    if leg.imported:
        arcs = [a for a in m.arcs if a.kind == "import" and a.destination == to and a.route.origin_region == leg.origin_region]
        key = f"import:{leg.origin_region}>{to}"
    elif leg.origin_region == to:
        return None
    else:
        key = f"{leg.origin_region}>{to}:{leg.mode}"
        arcs = [a for a in m.arcs if a.id == key]
    if not arcs:
        return Room(key, None, None, None, None, 0.0, f"EIA shows no {D.text_name(product)} moving this way in the last five years, so history does not support any volume.", D.iso(m.period))
    now, high, limit = sum(a.moved for a in arcs), sum(a.high for a in arcs), sum(a.limit for a in arcs)
    averages, one = [a.average for a in arcs if a.average is not None], arcs[0] if len(arcs) == 1 else None
    silent, when = all(a.actual is None for a in arcs), f"{m.period:%B %Y}"
    way = way_text(one) if one else f"from {_join([origin_text(a) for a in arcs])} to {D.in_text(to)}"
    text = f"EIA reported nothing {way} in {when}." if silent else f"{D.kbd(now)} kb/d moved {way} in {when}."
    text += (f" The highest month in five years was {D.kbd(high)} kb/d." if len({a.high_month for a in arcs}) == 1 else
             f" The highest months of each in five years add up to {D.kbd(high)} kb/d. They were different months, so less may be possible at once.")
    if limit < high - 0.05:
        text += f" Other products have since taken some of the space, so {D.kbd(limit)} kb/d is the most that fits."
    return Room(key, None if silent else now, sum(averages) if averages else None, high, one.high_month if one else None, max(0.0, limit - now), text, D.iso(m.period),
                one.data_class if one else DataClass.DERIVED, one.ref if one else None, one.high_ref if one else None)


# ---------------------------------------------------------------------------
# One option
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Option:
    id: str
    path: Path_
    price: Price | None
    value: float                        # cargo price behind the lines that are shares of it: the option's own, or the Gulf Coast's as a stand-in
    lines: tuple[L.CostLine, ...]
    lead: L.Span
    travel: L.Span | None
    unload: L.Span
    room: Room
    spare_kb: float | None              # over the lifting period
    own_volume: bool = False            # the user typed the volume

    @property
    def mode(self) -> str:
        """Ship if any leg is one, because the ship sets the timing."""
        return next((r.mode for r in self.path if r.mode == "marine"), self.path[0].mode)

    @property
    def waiver(self) -> bool:
        return any(r.flag == "waiver" for r in self.path)

    def trip(self, case: str = "mid", ship: float = 0.0, credits: float = 0.0, slow: bool = False) -> float:
        """Cost of getting the barrel here, in $/bbl. ``ship`` moves freight on the water and ``credits`` the cost of fuel credits, both in percent.

        ``slow`` adds the interest for the longest travel time. Interest that the user typed stays as it is.
        """
        part = lambda id_: sum(x.value(self.value, case) for x in self.lines if x.id == id_)
        late = sum(x.share.at(case) for x in self.lines if x.id == "interest") * self.value * (self.travel.high / self.travel.mid - 1) if slow and self.travel and self.travel.mid else 0.0
        return L.total(self.lines, self.value, case) + (part("transport") * ship / 100 if self.mode == "marine" else 0.0) + part("fuel_credits") * credits / 100 + late

    def landed(self, case: str = "mid", ship: float = 0.0, credits: float = 0.0, slow: bool = False) -> float | None:
        return None if self.price is None else self.price.value + self.trip(case, ship, credits, slow)

    def buy_below(self, target: float) -> float:
        """The price at the origin that would make this barrel land at ``target``."""
        fixed, share = (sum(getattr(x, name).mid for x in self.lines if x.known) for name in ("fixed", "share"))
        return (target - fixed) / (1 + share)

    def days(self, case: str = "mid") -> float | None:
        return None if self.travel is None else self.lead.at(case) + self.travel.at(case) + self.unload.at(case)


def _option(b: L.Book, m: Month, path: Path_, n: Need, grade: Grade, price: Price | None, stand_in: float) -> Option:
    id_ = trip_id(path)
    mine = {e.line: e.value for e in n.edits if e.option == id_}
    travel = None if any(r.days is None for r in path) else L.Span(*(sum(r.days.span.at(c) for r in path) for c in L.CASES))
    if "transit_days" in mine:
        travel = L.Span.flat(mine["transit_days"])
        path = tuple(replace(r, days=L.Figure(travel if i == 0 else L.ZERO, "yours", "Your figure.")) for i, r in enumerate(path))      # interest follows the travel time
    mode = next((r.mode for r in path if r.mode == "marine"), path[0].mode)
    wait = dict(n.waits).get(mode)
    room = _room(m, path, grade.product)
    spare = mine.get("available_kb", None if room.spare is None else room.spare * n.window_days)
    return Option(id_, path, price, price.value if price else stand_in, tuple(trip_cost(b, path, n, grade, price)), LEAD[mode][0] if wait is None else L.Span.flat(wait), travel,
                  UNLOAD.get(mode, L.ZERO), room, spare, "available_kb" in mine)


# ---------------------------------------------------------------------------
# Timing, problems and confidence
# ---------------------------------------------------------------------------
def _later(day: date, days: float) -> date:
    return day + timedelta(days=math.ceil(days - 1e-9))


def timing(o: Option, n: Need, waiver_end: date | None) -> dict:
    """When the barrel could land, against when it is needed. A part of a day counts as a day."""
    if o.travel is None:
        return {"status": "unknown", "load": None, "arrive": None, "arrive_early": None, "arrive_late": None, "order_by": None, "lead_days": o.lead.mid, "travel_days": None,
                "unload_days": o.unload.mid, "spare_days": None, "text": "BARREL has no public travel time for this trip.", "waiver_lapsed": False}
    early, mid, late = (_later(n.order_date, o.days(c)) for c in L.CASES)
    load = _later(n.order_date, o.lead.mid)
    status = "in_time" if late <= n.needed_by else "at_risk" if mid <= n.needed_by else "late"
    order_by = n.needed_by - timedelta(days=math.ceil(o.days("mid") - 1e-9))
    gap = (n.needed_by - mid).days
    text = {"in_time": f"Lands around {_day(mid)}, {f'{_days(gap)} before' if gap else 'the day'} you need it. " + (f"Even the late date, {_day(late)}, is in time." if late > mid else ""),
            "at_risk": f"Lands around {_day(mid)}, but it could slip to {_day(late)}, after the day you need it.",
            "late": f"Lands around {_day(mid)}, {_days(-gap)} too late. You would have had to buy by {_day(order_by)}."}[status].strip()
    lapsed = o.waiver and waiver_end is not None and load > waiver_end
    return {"status": status, "load": load.isoformat(), "arrive": mid.isoformat(), "arrive_early": early.isoformat(), "arrive_late": late.isoformat(), "order_by": order_by.isoformat(),
            "lead_days": o.lead.mid, "travel_days": o.travel.mid, "unload_days": o.unload.mid, "spare_days": gap, "text": text, "waiver_lapsed": lapsed}


def _day(d: date) -> str:
    return P.day(pd.Timestamp(d))


def _days(n: int) -> str:
    return "1 day" if n == 1 else f"{n:,} days"


def _low(text: str) -> str:
    """The same words in the middle of a sentence. An abbreviation such as RVP keeps its capitals."""
    return text if text[1:2].isupper() else text[0].lower() + text[1:]


def _signed(x: float) -> str:
    return ("+" if x > 0 else "") + _money(x)


def _by(route: str) -> str:
    """A route in the middle of a sentence. Names of pipelines keep their capital letter."""
    return route[0].lower() + route[1:] if route.split(" ")[0] in {"Tanker", "Barge", "Train", "Truck", "Pipeline"} else route


def _place_text(p: Price) -> str:
    """The market a published price is for, such as "the US Gulf Coast"."""
    where = P.PRICES[p.price_id].place
    return f"the {where}" if where.startswith("US ") else where


#: The names of the rules that keep an area for reformulated gasoline all start like this.
RESERVED = "Reformulated gasoline"


def sold_elsewhere(b: L.Book, n: Need, grade: Grade, local: Price | None, spec: dict) -> bool:
    """Does conventional gasoline, or its base CBOB, fail only for sale around a hub that also trades it for other areas?

    New York Harbor and Houston lie in areas that take reformulated gasoline in summer. Yet EIA prices conventional gasoline at both all
    summer. Its Gulf Coast price is for every port city in Texas and Louisiana.
    """
    hub = is_local(b, n.destination, local) and local.grade == "GASOLINE_CONV"
    return hub and grade.id in {"GASOLINE_CONV", "CBOB"} and spec["status"] == "failed" and (spec["rule"] or "").startswith(RESERVED)


def delivery(repo: Repo, b: L.Book, n: Need, grade: Grade, local: Price | None, on: date) -> dict:
    """The specification check for a barrel that lands on a day. Where the hub trades the grade for other areas, a failure is a warning."""
    spec = specification(repo, grade.id, grade.product, n.destination, on, n.rvp_psi)
    if not sold_elsewhere(b, n, grade, local, spec):
        return spec
    where = _place_text(local)
    return {**spec, "status": "not_checked", "text": f"Not checked for the place where you finally sell it. EIA publishes a price for conventional gasoline {'on' if where.startswith('the ') else 'in'} {where} all year, "
            f"so gasoline for other areas trades there too. The rule for gasoline sold around {b.place_name(n.destination)}: {spec['text']}"}


def problems(o: Option, when: dict, spec: dict, waiver_end: date | None) -> list[str]:
    """What stops an option from doing the job. An option with a problem is shown, but not ranked. Other sentences name only the first one."""
    out = [spec["text"]] if spec["status"] == "failed" else []
    if when["status"] == "late":
        out.append("It arrives after the day you need it.")
    if when["waiver_lapsed"]:
        out.append(f"It needs a foreign ship. The Jones Act waiver covers cargoes loaded by {_day(waiver_end)}, and this one would load later.")
    if o.spare_kb is not None and o.spare_kb < 0.5:
        out.append("History does not support any extra volume on this route.")
    return out


def _why(r: dict) -> str:
    """The first problem of an option, after "but" or a colon. A name at the start, such as California, keeps its capital letter."""
    text = r["problems"][0]
    return _low(text) if text.split(" ")[0] in {"It", "This", "The", "History"} else text


def confidence(o: Option, n: Need, grade: Grade) -> dict:
    """How far to trust the landed cost. Each weakness adds to a score, and the reasons are listed."""
    score, why = 0.0, []

    def doubt(points: float, reason: str) -> None:
        nonlocal score
        score += points
        why.append(reason)

    move = next(x for x in o.lines if x.id == "transport")
    if move.basis == "assumption":
        doubt(1, "The transport cost is an estimate. Real freight is quoted privately.")
    elif move.basis == "derived":
        doubt(0.5, "The transport cost is worked out from public figures. It is not one filed rate.")
    elif not move.confirmed:
        doubt(0.25, "The transport cost is a filed tariff. BARREL could not confirm it when it last checked, so a newer one may apply.")
    else:
        why.append("The transport cost is a filed tariff." if move.basis == "tariff" else "The transport cost is your own." if move.basis == "yours" else "The transport cost comes from a public source.")
    if o.waiver:
        doubt(1.5, "A foreign ship may carry this only with a Jones Act waiver. Each voyage needs approval, and many requests are refused.")
    if o.price is None:
        doubt(1, "There is no public price at the origin.")
    elif o.price.fit == "yours":
        why.append("The price at the origin is your own.")
    elif o.price.fit == "example":
        doubt(1, "The price at the origin is a hypothetical example. Nobody offered it.")
    else:
        if o.price.grade != grade.id:
            doubt(1, f"The price at the origin is for {GRADES[o.price.grade].short}, not for {grade.short}.")
        age = (n.order_date - o.price.day.date()).days
        if age > STALE_DAYS:
            doubt(0.5 if age <= 30 else 1.5 if age <= 90 else 2.5, f"The last published price is {_days(age)} old.")
    if any(x.basis == "example" for x in o.lines):
        doubt(0.5, "The cost of fuel credits is a hypothetical example, not a published figure.")
    spread = o.trip("high") - o.trip("low")
    if spread > 5:
        doubt(1, f"The cost of the trip has a wide range: {_money(o.trip('low'))} to {_money(o.trip('high'))} a barrel.")
    if o.room.spare is not None and (o.room.average or 0.0) < 0.05:
        doubt(1, "Almost nothing moved this way in the last 12 months.")
    left_out = [_low(x.label) for x in o.lines if not x.known]
    if left_out:
        doubt(0.5, f"No public figure for {_join(left_out)}, so the total leaves it out.")
    return {"level": "high" if score < 1 else "medium" if score < 2.5 else "low", "reasons": why}


# ---------------------------------------------------------------------------
# The answer
# ---------------------------------------------------------------------------
def settle(repo: Repo, n: Need) -> Need:
    """Fill in the dates the user left out."""
    today = n.order_date or view_day(repo) or date.today()
    return replace(n, order_date=today, needed_by=n.needed_by or today + timedelta(days=30), destination=market(n.destination))


def has_waiver(repo: Repo) -> bool:
    """Had the Jones Act waiver been issued on the day the dataset is seen from? Before that, nobody could plan a trip that needs it."""
    day = view_day(repo)
    return day is None or day >= L.WAIVER_FROM


def run(repo: Repo, need: Need = Need()) -> dict:
    """Every source for one need, ranked where a price exists."""
    b = L.book()
    check_need(b, need)
    n = settle(repo, need)
    check_need(b, n)
    grade = GRADES[n.grade]
    m = month(repo, grade.product)
    table = hubs()
    public = cache(lambda place: public_price(repo, place, grade, table))
    gulf = public("houston")
    if gulf is not None and n.order_date < gulf.day.date():
        raise ValueError(f"Your order date, {_day(n.order_date)}, is before the last published prices, which are from {P.day(gulf.day)}. Choose a later date. To plan from a day in the past, set the \"As of\" date to that day.")
    base = gulf or average_price(repo, grade)            # what an origin without a price is compared with
    start = lambda place: yardstick(b, place, base, public)
    price_at = lambda place: _own_price(b, n, place, start(place)) or public(place)
    stand_in = base.value if base else m.value
    every = trips(b, n.destination, grade.product, lambda place: price_at(place) is not None, lambda place: public(place) is not None)
    waiver = has_waiver(repo)
    found = [p for p in every if (not n.modes or all(r.mode in n.modes for r in p)) and (waiver or not any(r.flag == "waiver" for r in p))]
    ids = {trip_id(p) for p in every}                    # a change to a trip that is hidden stays, and waits
    for e in n.edits:
        if e.option not in ids:
            raise LookupError("One of your changes is for a trip that is not in this list. Remove the change, or choose the destination again.")
    options = [_option(b, m, path, n, grade, price_at(path[0].origin), stand_in) for path in found]
    before = replace(n, edits=(), waits=())              # the same trips without the user's changes, so that each change shows what it replaced

    local = public(n.destination)
    rows = [_row(repo, b, o, n, grade, local, gulf, _option(b, m, path, before, grade, o.price, stand_in), public(path[0].origin)) for o, path in zip(options, found)]
    usable = sorted((r for r in rows if r["landed"]["value"] is not None and not r["problems"]), key=lambda r: r["landed"]["value"])
    for i, r in enumerate(usable, 1):
        r["rank"] = i
    blocked = sorted((r for r in rows if r["landed"]["value"] is not None and r["problems"]), key=lambda r: r["landed"]["value"])
    unpriced = sorted((r for r in rows if r["landed"]["value"] is None), key=lambda r: (bool(r["problems"]), r["trip"]["value"]))
    by_id = {o.id: o for o in options}
    _compare(usable, blocked, unpriced, by_id, base)
    examples = {o.id: _option(b, m, o.path, n, grade, example_price(b, o.path[0].origin, start(o.path[0].origin)), stand_in) for o in options if base is not None and public(o.path[0].origin) is None}
    for r in rows:
        r["example"] = _example(examples.get(r["id"]), _rival(r, usable), "best other option" if r["rank"] else "best option")
    supply = _supply(usable, by_id, n)
    said, caveats = _headline(b, n, usable, blocked, unpriced, by_id, local, supply, repo.edition == "public")
    place = b.places[n.destination]
    return {
        "destination": {"id": n.destination, "name": place["name"], "lat": place["lat"], "lon": place["lon"], "region": place["region"], "region_name": REGIONS[place["region"]].short},
        "product": grade.product, "product_name": D.PRODUCTS[grade.product].name, "grade": {"id": grade.id, "name": grade.name, "note": _note(repo, grade)},
        "volume_kb": n.volume_kb, "window_days": n.window_days, "rate_kbd": n.volume_kb / n.window_days, "order_date": n.order_date.isoformat(), "needed_by": n.needed_by.isoformat(),
        "headline": " ".join([said, *caveats]), "answer": said, "caveats": caveats, "local": _local(b, n, grade, local, usable),
        "options": usable + blocked, "needs_price": unpriced, "supply": supply, "sensitivity": _sensitivity(usable, by_id, n, unpriced, examples), "not_covered": _not_covered(m, b, n, options),
        "modes": [{"mode": k, "name": MODE_NAMES[k], "trips": sum(1 for p in every if any(r.mode == k for r in p))} for k in LEAD],
        "flows_month": f"{m.period:%B %Y}", "prices_as_of": None if gulf is None else D.iso(gulf.day), "costs_as_of": b.as_of, "notes": _notes(repo, b, n, grade, gulf, local),
        **_words(repo), "sources": b.cite([i for o in options for x in o.lines for i in x.source_ids] + [i for ids_ in LEAD_SOURCES.values() for i in ids_]),
    }


def _amount(value: float | None, cls: DataClass, unit: str = "$/bbl", ref: str | None = None, period: str | None = None, note: str | None = None) -> dict:
    return {"value": value, "unit": unit, "data_class": DataClass.UNAVAILABLE if value is None else cls, "ref": ref if value is not None else None, "period": period, "note": note}


def cents(value: float | None) -> float | None:
    """Dollars a barrel to cents a gallon, which is how traders quote products."""
    return None if value is None else convert_price(value, "$/bbl", "c/gal")


def source_name(b: L.Book, o: Option) -> str:
    return b.place_name(o.path[0].origin)


def route_name(b: L.Book, o: Option) -> str:
    """The trip in a few words, such as "Colonial Pipeline to Linden, NJ"."""
    legs = []
    for r in o.path:
        line, end = b.system_names(r), b.place_name(r.destination)
        how = _join(line) if line else {"marine": "Barge" if r.barge else "Tanker", "rail": "Train", "truck": "Truck"}.get(r.mode, "Pipeline")
        legs.append(f"{how} to {end}")
    text = ", then ".join(legs)
    way = next((w for w in ("Cape", "Suez") if any(r.id.upper().endswith(w.upper()) for r in o.path)), None)
    if way:
        text += " around the Cape" if way == "Cape" else " through the Suez Canal"
    if o.path[-1].id.endswith("LR2"):
        text += ", larger ship"
    flag = o.path[-1].flag
    return text + (" on a US ship" if flag == "jones_act" and not o.path[-1].barge else " on a foreign ship under the waiver" if flag == "waiver" else "")


def _row(repo: Repo, b: L.Book, o: Option, n: Need, grade: Grade, local: Price | None, gulf: Price | None, was: Option, public: Price | None) -> dict:
    """One option in full. ``was`` is the same trip without the user's changes, and ``public`` the published price at its origin."""
    when = timing(o, n, b.waiver_end)
    changed, usual = {e.line for e in n.edits if e.option == o.id}, {x.id: x for x in was.lines if x.known}
    arrive = date.fromisoformat(when["arrive"]) if when["arrive"] else n.needed_by
    spec = delivery(repo, b, n, grade, local, arrive)
    first, places = o.path[0], [o.path[0].origin, *(r.destination for r in o.path)]
    landed, p = o.landed(), o.price
    lines = [{"id": "origin", "part": "origin", "label": PARTS["origin"], "value": p.value if p else None, "low": p.value if p else None, "high": p.value if p else None, "unit": "$/bbl",
              "data_class": p.data_class if p else DataClass.UNAVAILABLE, "basis": L.BASIS["none" if p is None else p.fit if p.fit in {"yours", "example"} else "source"],
              "how": p.name if p else f"{'This public edition has no price' if repo.edition == 'public' else 'No public price exists'} for {source_name(b, o)}. Type one to rank this option.", "as_of": D.iso(p.day) if p and p.day is not None else None, "source_ids": [],
              "usual": public.value if p and public and p.fit in {"yours", "example"} else None},
             *({**cost_line(x, o.value), "usual": usual[x.id].value(o.value) if x.id in changed and x.id in usual else None} for x in o.lines)]
    parts = [{"part": k, "label": label, "value": sum(x["value"] for x in lines if x["part"] == k and x["value"] is not None)} for k, label in PARTS.items() if any(x["part"] == k and x["value"] is not None for x in lines)]
    cls = DataClass.SCENARIO
    return {
        "id": o.id, "source": source_name(b, o), "source_id": first.origin, "source_region": REGIONS[first.origin_region].short if first.origin_region in REGIONS else b.regions[first.origin_region]["name"],
        "kind": "import" if first.imported else "domestic", "route": route_name(b, o), "mode": o.mode, "mode_name": MODE_NAMES[o.mode],
        "path": [{"id": i, "name": b.place_name(i), "lat": b.places[i]["lat"], "lon": b.places[i]["lon"]} for i in places],
        "ends_note": None if o.path[-1].destination == n.destination else f"This trip ends at {b.place_name(o.path[-1].destination)}, inside the {b.place_name(n.destination)} market.",
        "rank": None, "problems": problems(o, when, spec, b.waiver_end),
        "origin_price": _amount(p.value if p else None, p.data_class if p else cls, ref=p.ref if p else None, period=D.iso(p.day) if p and p.day is not None else None,
                                note=None if p is None else p.name + (" (a price for the wider market)" if p.fit == "region" else "")),
        "landed": _amount(landed, cls), "landed_low": o.landed("low"), "landed_high": o.landed("high"), "landed_cents": cents(landed),
        "trip": _amount(o.trip(), L.weakest(o.lines), note="Every cost apart from the barrel itself." + ("" if p else f" Shares of the cargo's price use {gulf.called if gulf else GULF if repo.edition != 'public' else AVERAGE}.")),
        "trip_low": o.trip("low"), "trip_high": o.trip("high"), "lines": lines, "parts": parts,
        "versus_local": _amount(landed - local.value if landed is not None and is_local(b, n.destination, local) else None, DataClass.SCENARIO,
                                note=None if local is None or local.grade == grade.id else f"Against the price of {GRADES[local.grade].short} there, which is another grade."), "to_best": None, "buy_below": None, "buy_below_gulf": None, "what_changes": "",
        "timing": {**{k: v for k, v in when.items() if k != "waiver_lapsed"}, "usual_lead_days": was.lead.mid if o.lead != was.lead else None, "usual_travel_days": was.travel.mid if "transit_days" in changed and was.travel else None},
        "volume": {**_volume(o, n), "usual": was.spare_kb if o.own_volume else None}, "specification": spec, "confidence": confidence(o, n, grade),
        "price_move": _price_move(repo, local or gulf, o), "example": None,
        "conditions": [] if before_file(repo, b) else [r.status for r in o.path if r.status] + [x for x in map(_remark, o.path) if x],
    }


def _remark(r: L.Route) -> str:
    """The file's remark on a route, without what concerns its own sums: the arrival date here counts the wait for a slot already, and nobody asks which miles they are."""
    return re.sub(r"(Statute miles[^.]*|Add [^.]*waiting[^.]*)\.\s*", "", r.note).strip()


def _rival(r: dict, usable: list[dict]) -> float | None:
    """What this option has to beat: the landed cost of the best other one."""
    return next((x["landed"]["value"] for x in usable if x is not r), None)


def _example(o: Option | None, lead: float | None, name: str = "best option") -> dict | None:
    """What an option without a public price would cost at the hypothetical one. It stands beside the option and never in the ranking."""
    if o is None:
        return None
    landed, cls = o.landed(), DataClass.SCENARIO
    gap = None if lead is None else landed - lead
    text = f"{o.price.name} At that price it would land at {_money(landed)}" + ("." if gap is None else f", {_money(abs(gap))} {'above' if gap > 0 else 'below'} the {name}.")
    return {"price": _amount(o.price.value, cls, note=o.price.name), "landed": _amount(landed, cls), "landed_low": o.landed("low"), "landed_high": o.landed("high"), "to_best": _amount(gap, cls), "text": text}


def _volume(o: Option, n: Need) -> dict:
    """The corridor's history against the volume needed, over the lifting period."""
    r, cls = o.room, DataClass.SCENARIO if o.own_volume else DataClass.DERIVED
    if o.spare_kb is None:
        status, text = "unknown", r.text
    else:
        share = min(1.0, o.spare_kb / n.volume_kb)
        status = "fits" if share >= 1 else "part" if o.spare_kb >= 0.5 else "none"
        start = f"Your figure: {o.spare_kb:,.0f} thousand barrels" if o.own_volume else f"{r.text} Over {_days(n.window_days)} that leaves room for {o.spare_kb:,.0f} thousand barrels"
        if status == "fits":
            text = f"{start}, enough for all of your volume."
        elif status == "part":
            text = f"{start}, {100 * share:.0f}% of your volume."
        elif o.own_volume:
            text = "Your figure: nothing is available."
        else:
            text = r.text if r.high is None else f"{r.text} That leaves no room for more."
    return {"status": status, "spare": _amount(o.spare_kb, cls, "thousand barrels"), "covers_pct": None if o.spare_kb is None else 100 * min(1.0, o.spare_kb / n.volume_kb),
            "now": _amount(r.now, r.now_class, "kb/d", r.now_ref, r.month), "average_12m": _amount(r.average, DataClass.DERIVED, "kb/d", period=r.month),
            "highest": _amount(r.high, DataClass.REPORTED if r.high_ref else DataClass.DERIVED, "kb/d", r.high_ref, r.high_month,
                               "The highest months of two or more origins, added together." if r.high is not None and r.high_month is None else None), "text": text}


def _price_move(repo: Repo, p: Price | None, o: Option) -> dict | None:
    """How far the price at the destination has moved in the past over the time this barrel needs to arrive."""
    if p is None or p.price_id is None or o.days() is None or o.days() < 1:
        return None
    days = round(o.days())
    risk = cached(repo, ("price risk", p.price_id, days), lambda: A.price_risk(P.price(repo, p.price_id, "$/bbl"), days, None))
    if risk is None:
        return None
    return {"days": days, "low": risk["p10"], "middle": risk["p50"], "high": risk["p90"], "unit": "$/bbl", "data_class": DataClass.DERIVED,
            "text": f"This barrel needs about {_days(days)} to land. In the last five years, the price of {p.name} changed by {_signed(risk['p10'])} to {_signed(risk['p90'])} a barrel over that time in 8 cases out of 10. "
                    "You carry that risk unless you hedge it."}


# ---------------------------------------------------------------------------
# Comparing the options
# ---------------------------------------------------------------------------
def _compare(usable: list[dict], blocked: list[dict], unpriced: list[dict], by_id: dict[str, Option], gulf: Price | None) -> None:
    """How far each option is from being the cheapest, and what would get it there."""
    if not usable:
        for r in unpriced:
            r["what_changes"] = "Type a price at the origin to see what this barrel costs when it lands." + (f" Even then it cannot do the job: {_why(r)}" if r["problems"] else "")
        for r in blocked:
            r["what_changes"] = f"It cannot do the job as it stands: {_why(r)}"
        return
    best = usable[0]
    lead = best["landed"]["value"]

    def break_even(r: dict, target: float, name: str) -> float:
        below = by_id[r["id"]].buy_below(target)
        r["buy_below"] = _amount(below, DataClass.SCENARIO, note=f"At this price the barrel would land at the same cost as the {name}, {_money(target)}.")
        if gulf is not None:
            r["buy_below_gulf"] = _amount(below - gulf.value, DataClass.SCENARIO, note=f"Against {gulf.called}.")
        return below

    for r in usable + blocked:
        o, gap = by_id[r["id"]], r["landed"]["value"] - lead
        r["to_best"] = _amount(gap, DataClass.SCENARIO)
        if o.price.fit in {"yours", "example"} and (rival := _rival(r, usable)) is not None:
            break_even(r, rival, "best other option")
        if r is best:
            if len(usable) > 1:
                second = usable[1]
                room = second["landed"]["value"] - lead
                other = f"the barrel from {second['source']} by {_by(second['route'])}"
                r["what_changes"] = f"It stays the cheapest until its cost rises by {_money(room)} a barrel. After that, {other} is cheaper." if room >= CENT else f"It costs the same as {other}."
                if second["landed_low"] < best["landed_high"]:
                    r["what_changes"] += " The cost ranges of the two overlap, so the order is not certain."
            else:
                r["what_changes"] = "It is the only option with a price that can do the job."
            continue
        if gap < CENT:                                  # only an option that cannot do the job can be cheaper than the best
            text = "It costs the same as the best option" if gap > -CENT else f"It would be {_money(-gap)} a barrel cheaper than the best option"
            r["what_changes"] = f"{text}, but it cannot do the job: {_why(r)}" if r["problems"] else f"{text}."
            continue
        freight = next(x.value(o.value) for x in o.lines if x.id == "transport")
        text = f"It becomes the cheapest if its cost falls by {_money(gap)} a barrel."
        if freight > gap:
            text += f" For example, if transport falls from {_money(freight)} to {_money(freight - gap)}."
        r["what_changes"] = text if not r["problems"] else f"{text} Even then it cannot do the job: {_why(r)}"
    for r in unpriced:
        below = break_even(r, lead, "best option")
        text = f"It beats the best option only if you can buy it in {r['source']} for less than {_money(below)} a barrel."
        if gulf is not None:
            text += f" That is {_money(abs(below - gulf.value))} {'below' if below < gulf.value else 'above'} {gulf.called}."
        r["what_changes"] = text if not r["problems"] else f"{text} Even then it cannot do the job: {_why(r)}"


def _supply(usable: list[dict], by_id: dict[str, Option], n: Need) -> dict:
    """Fill the volume from the cheapest option up. The marginal barrel is the last one used."""
    left, used, steps = n.volume_kb, {}, []
    for r in usable:
        if left <= 1e-6:
            break
        o = by_id[r["id"]]
        pool = o.id if o.own_volume else o.room.shared          # a volume the user typed is for that option alone
        spare = math.inf if o.spare_kb is None else o.spare_kb - used.get(pool, 0.0)
        take = min(left, spare)
        if take < 0.5:
            continue
        used[pool] = used.get(pool, 0.0) + take
        left -= take
        steps.append({"option": r["id"], "source": r["source"], "route": r["route"], "volume_kb": take, "covered_kb": n.volume_kb - left, "landed": r["landed"]["value"], "unchecked": o.spare_kb is None})
    last, blind = steps[-1] if steps else None, _join(list(dict.fromkeys(s["source"] for s in steps if s["unchecked"])))
    covered = n.volume_kb - max(0.0, left)
    if last is None:
        text = "No option with a price can supply this volume in time."
    elif left > 0.5:
        text = f"The options with a price cover {covered:,.0f} of {n.volume_kb:,.0f} thousand barrels. The rest needs an origin that has no public price, a longer lifting period or a later date."
    elif len(steps) == 1:
        text = (f"BARREL cannot check how much {blind} can send. If it covers all of the volume, it is also the marginal barrel." if blind else
                f"{last['source']} can cover all of the volume, so it is also the marginal barrel.")
    else:
        text = f"It takes {len(steps)} options to cover the volume. The last one used is {last['source']} by {_by(last['route'])}, at {_money(last['landed'])} a barrel. That is the marginal barrel."
        text += f" BARREL cannot check how much {blind} can send." if blind else ""
    average = sum(s["volume_kb"] * s["landed"] for s in steps) / covered if covered > 0 and steps else None
    return {"steps": steps, "stack": _stack(usable, by_id), "covered_kb": covered if steps else 0.0, "short_kb": max(0.0, left), "marginal_option": last["option"] if last else None,
            "marginal_cost": _amount(last["landed"] if last else None, DataClass.SCENARIO), "average_cost": _amount(average, DataClass.SCENARIO), "text": text}


def _stack(usable: list[dict], by_id: dict[str, Option]) -> list[dict]:
    """The supply curve: every usable option from the cheapest up, with the volume that history supports, whether or not the need takes it.

    Ships on one corridor share its room, so a dearer ship adds nothing to a cheaper one. Where the room is not known, ``volume_kb`` is empty.
    """
    out, used, reach = [], {}, 0.0
    for r in usable:
        o = by_id[r["id"]]
        pool = o.id if o.own_volume else o.room.shared
        room = None if o.spare_kb is None else o.spare_kb - used.get(pool, 0.0)
        if room is not None and room < 0.5:
            continue
        out.append({"option": r["id"], "source": r["source"], "route": r["route"], "from_kb": reach, "volume_kb": room, "landed": r["landed"]["value"]})
        used[pool] = used.get(pool, 0.0) + (room or 0.0)
        reach += room or 0.0
    return out


def _sensitivity(usable: list[dict], by_id: dict[str, Option], n: Need, unpriced: list[dict], examples: dict[str, Option]) -> list[dict]:
    """Which option wins if one kind of assumption moves. The prices at the origin stay as they are.

    The last cases also let the origins without a public price compete, at their hypothetical price. That is the only place where they do.
    """
    if not usable:
        return []
    options = [by_id[r["id"]] for r in usable]
    names = {r["id"]: f"{r['source']}, {r['route']}" for r in usable + unpriced}
    guests = [examples[r["id"]] for r in unpriced if r["id"] in examples and not r["problems"]]
    everybody = options + guests
    slow = [o for o in options if o.days("high") is not None and _later(n.order_date, o.days("high")) <= n.needed_by]
    cases = [("low", "Every cost at the low end of its range", options, {"case": "low"}), ("high", "Every cost at the high end of its range", options, {"case": "high"})]
    if any(o.mode == "marine" for o in options):        # where only pipelines go, freight on the water changes nothing
        cases += [("ships_down", "Ship and barge freight 25% lower", options, {"ship": -25.0}), ("ships_up", "Ship and barge freight 25% higher", options, {"ship": 25.0})]
    cases.append(("slow", "Every trip takes its longest time", slow, {"slow": True}))
    if guests:
        cases.append(("example", "Example prices where none is public", everybody, {}))
    if any(x.id == "fuel_credits" for o in everybody for x in o.lines):
        start = "The same, fuel" if guests else "Fuel"
        cases += [("credits_down", f"{start} credits 50% lower", everybody, {"credits": -50.0}), ("credits_up", f"{start} credits 50% higher", everybody, {"credits": 50.0})]
    out = []
    for id_, label, pool, change in cases:
        best = min(pool, key=lambda o: o.landed(**change), default=None)
        made_up = best is not None and best.price.fit == "example"
        out.append({"id": id_, "label": label, "option": None if best is None else best.id, "name": None if best is None else names[best.id],
                    "landed": _amount(None if best is None else best.landed(**change), DataClass.SCENARIO), "changes_winner": best is None or best.id != options[0].id, "hypothetical": made_up,
                    "text": "Nothing arrives in time." if best is None else "The same option stays the cheapest." if best.id == options[0].id
                    else f"{names[best.id]} becomes the cheapest." + (" Its price at the origin is hypothetical." if made_up else "")})
    return out


def _local(b: L.Book, n: Need, grade: Grade, p: Price | None, usable: list[dict]) -> dict | None:
    """The published price at or near the destination, as a yardstick. A barrel from elsewhere has to beat it."""
    if p is None:
        return None
    here, where, same = is_local(b, n.destination, p), _place_text(p), p.grade == grade.id
    best = usable[0]["landed"]["value"] if usable else None
    gap = None if best is None else best - p.value
    text = f"{p.name} was {_money(p.value)} a barrel on {P.day(p.day)}."
    if not here:
        text += f" It is a price for {where}, not for {b.place_name(n.destination)} itself."
    elif gap is not None:
        text += f" The cheapest barrel from elsewhere lands {_money(abs(gap))} {'above' if gap > 0 else 'below'} it" + (", so buying here costs less today." if gap > 0 and same else ".")
    if not same:
        text += f" The price is for {GRADES[p.grade].short}, not for {grade.short}" + (", so the two do not compare directly." if here and gap is not None else ".")
    open_ = here and gap is not None and any(x["id"] == "quality" and x["value"] is None for x in usable[0]["lines"])
    if open_:
        text += " That leaves out what the difference in grade is worth."
    return {"price": _amount(p.value, p.data_class, ref=p.ref, period=D.iso(p.day), note=p.name), "data_class": p.data_class, "cents": cents(p.value), "is_here": here, "best_less_local": _amount(gap, DataClass.SCENARIO),
            "buying_here_is_cheaper": None if not here or gap is None or not same or (open_ and gap <= 0) else gap > 0, "text": text}


def _headline(b: L.Book, n: Need, usable: list[dict], blocked: list[dict], unpriced: list[dict], by_id: dict[str, Option], local: Price | None, supply: dict, public: bool = False) -> tuple[str, list[str]]:
    """The answer, then what the reader has to know about it, most important first. The two together are the headline."""
    there, when = b.place_name(n.destination), _day(n.needed_by)
    if not usable:
        every = blocked + unpriced
        if every and all(r["specification"]["status"] == "failed" for r in every):
            name = GRADES[n.grade].short + ("" if n.rvp_psi is None else f" at {n.rvp_psi:g} psi")
            return f"{name[0].upper()}{name[1:]} does not meet the gasoline rules around {there}, so no option is ranked.", [every[0]["specification"]["text"], "The costs below still hold for barrels that you sell in another area."]
        if blocked:
            text = f"No option with a price can do the job in {there} by {when}."
            late = [r for r in blocked if r["timing"]["status"] == "late"]
            if len(late) < len(blocked):
                r = next(r for r in blocked if r["timing"]["status"] != "late")
                return f"{text} The cheapest that arrives in time comes from {r['source']}, but {_why(r)}", []
            first = min(late, key=lambda r: r["timing"]["arrive"])
            return f"{text} The first to arrive comes from {first['source']}, by {_by(first['route'])}, around {_day(date.fromisoformat(first['timing']['arrive']))}.", []
        if unpriced:
            which = f"one of the {len(unpriced)} origins below" if len(unpriced) > 1 else unpriced[0]["source"]
            if public:
                return f"This public edition has no spot prices, so nothing is ranked yet. Type a price for {which}, or start from the example price beside it.", []
            return f"No origin that supplies {there} has a public price. Type a price for {which} to rank it.", []
        return f"BARREL has no public transport cost for any trip to {there}{' by ' + _join([MODE_NAMES[m].lower() for m in n.modes]) if n.modes else ''}.", []
    best, caveats = usable[0], [supply["text"]] if len(supply["steps"]) > 1 or supply["short_kb"] > 0.5 else []
    text = f"The cheapest barrel that reaches {there} by {when} comes from {best['source']}, by {_by(best['route'])}."
    text += f" It lands at about {_money(best['landed']['value'])} a barrel ({best['landed_cents']:,.1f} ¢/gal)"
    if is_local(b, n.destination, local):
        gap, same = best["landed"]["value"] - local.value, local.grade == n.grade
        text += f", {_money(abs(gap))} {'above' if gap > 0 else 'below'} the {_place_text(local).removeprefix('the ')} price"
        text += (", so buying there costs less today." if gap > 0 else ".") if same else f" for {GRADES[local.grade].short}. That is another grade, so the two do not compare directly."
    else:
        text += "."
    paid = by_id[best["id"]].price
    if paid.fit == "example":
        text += " That uses a hypothetical price at the origin, not an offer."
    elif paid.fit == "yours":
        text += " That uses your price at the origin."
    if paid.grade not in {None, n.grade}:
        caveats.append(f"At the origin, BARREL uses a price for {GRADES[paid.grade].short}, because no public price for {GRADES[n.grade].short} exists there. Add what the difference in grade is worth.")
    if by_id[best["id"]].waiver:
        caveats.append("Each voyage needs approval under the Jones Act waiver, and many requests are refused.")
        plain = next((r for r in usable if not by_id[r["id"]].waiver), None)
        if plain:
            caveats[-1] += f" Without it, the cheapest is {plain['source']} by {_by(plain['route'])}, at {_money(plain['landed']['value'])}."
    return text, caveats


def _not_covered(m: Month, b: L.Book, n: Need, options: list[Option]) -> list[dict]:
    """Origins that did supply the region in the last year but have no trip to this place in the file."""
    region = b.places[n.destination]["region"]
    seen = {o.path[0].origin_region for o in options}
    out = []
    for a in m.arcs:
        if a.destination != region or a.kind != "import" or a.route.origin_region in seen or (a.average or 0) < 0.5:
            continue
        end = b.place_name(a.route.destination)
        out.append({"name": D.region_name(a.origin), "average_12m": _amount(a.average, DataClass.DERIVED, "kb/d", period=D.iso(m.period)),
                    "reason": f"BARREL has a trip cost from here to {end}, but not to {b.place_name(n.destination)}."})
    out += [{"name": h.name.split(" to ")[0], "average_12m": _amount(h.average, DataClass.DERIVED, "kb/d", period=D.iso(m.period)), "reason": h.why.split(",")[0] + "."}
            for h in m.held if h.id.startswith("TR:") and h.id.endswith(f">{region}") and (h.average or 0) >= 0.5]
    return sorted(out, key=lambda x: -x["average_12m"]["value"])


def _notes(repo: Repo, b: L.Book, n: Need, grade: Grade, gulf: Price | None, local: Price | None) -> list[str]:
    out = []
    if sold_elsewhere(b, n, grade, local, specification(repo, grade.id, grade.product, n.destination, n.needed_by, n.rvp_psi)):
        out.append(f"The area around {b.place_name(n.destination)} takes reformulated gasoline on {_day(n.needed_by)}, so this ranking is for barrels that you sell elsewhere. For the area itself, choose RBOB.")
    day = view_day(repo)
    if before_file(repo, b):
        out.append(f"The transport costs were collected on {P.day(pd.Timestamp(b.as_of))}, so nobody had them on {_day(day)}. Read this as today's costs with the prices of that day."
                   + (" The last loading day of the Jones Act waiver is also the one known today." if has_waiver(repo) else ""))
    if gulf is not None and (n.order_date - gulf.day.date()).days > STALE_DAYS:
        out.append(f"The last published prices are from {P.day(gulf.day)}, {_days((n.order_date - gulf.day.date()).days)} before the order date.")
    if note := _note(repo, grade):
        out.append(note)
    if 0 < (ahead := (n.needed_by - n.order_date).days) < n.window_days:
        out.append(f"You lift over {_days(n.window_days)}, but you need the barrels within {_days(ahead)}. So a part of the volume would land too late.")
    if any(market(p.place) == n.destination for p in n.prices):
        out.append(f"Your price for {b.place_name(n.destination)} is not used here, because that is where the barrel goes.")
    return out


# ---------------------------------------------------------------------------
# What the user can choose
# ---------------------------------------------------------------------------
def catalogue(repo: Repo) -> dict:
    """Destinations, grades and origins, with what has a public price."""
    b, n, table, waiver = L.book(), settle(repo, Need()), hubs(), has_waiver(repo)
    places: dict[str, dict] = {}
    for product in ("DISTILLATE", "GASOLINE", "JET"):
        for r in b.routes.values():
            if r.destination_region in PADDS and product in r.products:
                id_ = market(r.destination)
                place = places.setdefault(id_, {"id": id_, "name": b.place_name(id_), "region": r.destination_region, "region_name": REGIONS[r.destination_region].short,
                                                "lat": b.places[id_]["lat"], "lon": b.places[id_]["lon"], "products": [], "trips": 0})
                if product not in place["products"]:
                    place["products"].append(product)
    for id_, place in places.items():
        place["trips"] = sum(1 for r in b.routes.values() if market(r.destination) == id_ and market(r.origin) != id_ and set(r.products) & {"GASOLINE", "DISTILLATE", "JET"} and (waiver or r.flag != "waiver"))
        place["has_price"] = any(is_local(b, id_, public_price(repo, id_, g, table)) for g in GRADES.values())
    origins = []
    for id_ in dict.fromkeys(r.origin for r in b.routes.values() if r.destination_region in PADDS and set(r.products) & {"GASOLINE", "DISTILLATE", "JET"}):
        region = b.places[id_]["region"]
        prices = [{"grade": g.id, **_amount(p.value, p.data_class, ref=p.ref, period=D.iso(p.day), note=p.name)} for g in GRADES.values() if (p := public_price(repo, id_, g, table)) is not None and p.grade == g.id]
        origins.append({"id": id_, "name": b.place_name(id_), "region_name": REGIONS[region].short if region in REGIONS else b.regions[region]["name"], "prices": prices})
    newest = max((P.price(repo, i).index[-1] for i in ("ULSD_USGC", "GASOLINE_USGC", "JET_USGC") if len(P.price(repo, i))), default=None)
    return {
        "destinations": sorted((p for p in places.values() if p["trips"]), key=lambda p: (-p["has_price"], p["region"], p["name"])),
        "products": [{"id": p, "name": D.PRODUCTS[p].name, "grades": [{"id": g.id, "name": g.name, "note": _note(repo, g)} for g in GRADES.values() if g.product == p]} for p in ("DISTILLATE", "GASOLINE", "JET")],
        "origins": sorted(origins, key=lambda o: (not o["prices"], o["region_name"], o["name"])),
        "waits": [{"mode": k, "mode_name": MODE_NAMES[k], "low": s.low, "mid": s.mid, "high": s.high, "unit": "days", "data_class": L.CLASS[basis], "how": how} for k, (s, basis, how) in LEAD.items()],
        "unload_note": UNLOAD_NOTE, "editable": [{"id": k, "part": part, "label": label} for k, (part, label) in LINES.items()],
        "defaults": {"destination": n.destination, "grade": n.grade, "volume_kb": n.volume_kb, "window_days": n.window_days, "order_date": n.order_date.isoformat(), "needed_by": n.needed_by.isoformat()},
        "waiver_end": b.waiver_end.isoformat() if b.waiver_end and waiver else None, "prices_as_of": None if newest is None else D.iso(newest), "costs_as_of": b.as_of, **_words(repo),
    }
