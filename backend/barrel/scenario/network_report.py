"""The least-cost network in words and tables: actual against optimised, what binds, and why the two differ.

``network_lp.py`` does the arithmetic. This module puts the answer in the shape the screen needs and says
what each number means. It never claims that the market was wrong. The gap between the actual month and
the cheapest pattern measures what a model with five regions and public costs leaves out.
"""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pandas as pd

from ..analytics import flow_data as D
from ..analytics import outlook_prices as O
from ..analytics import pricing as P
from ..core.taxonomy import PADDS, REGIONS, DataClass
from ..store.repo import Repo
from . import logistics as L
from . import network_lp as M
from .network_data import AVERAGE, CREDITED, HOME, LEVERS, TRACE, VALUE, Arc, Month, StartPrice, month, origin_text, way_text

SAME = 0.5                              # kb/d. A smaller change than this reads as "about the same"
MODE_NAMES = {**D.MODE_NAMES, "truck": "Truck"}
#: Public price gaps to set beside a modelled one: region -> (dearer place, Gulf Coast), with a note where the grades differ.
MARKET_GAPS = {
    "DISTILLATE": {"P1": ("ULSD_NYH", "ULSD_USGC", ""), "P5": ("DIESEL_LA", "ULSD_USGC", "CARB diesel in Los Angeles against ordinary ULSD, so part of the gap is grade.")},
    "GASOLINE": {"P1": ("GASOLINE_NYH", "GASOLINE_USGC", ""), "P5": ("GASOLINE_LA", "GASOLINE_USGC", "RBOB in Los Angeles against conventional gasoline, so part of the gap is grade.")},
}
MARKET_GAPS["ULSD"] = MARKET_GAPS["DISTILLATE"]
GRADES = {
    "GASOLINE": "EIA's gasoline total mixes grades with different vapor pressure and base stocks. A barrel that suits one city may not be legal in another, and the season changes the answer. "
                "The model treats them all as one pool and checks no grade. Supply options checks the grade of one cargo.",
    "DISTILLATE": "EIA's distillate total mixes ULSD, heating oil and other grades, and California needs its own diesel. The model treats them all as one pool and checks no grade.",
    "ULSD": "California needs its own diesel grade, and winter diesel differs from summer diesel. The model treats all ULSD as one pool and checks no grade.",
    "JET": "The model treats all jet fuel as one pool. Airports are often tied to one pipeline or terminal, so jet fuel cannot always switch route.",
}
METHOD = [
    "The model has five regions. It chooses how much moves along each corridor and how much each region imports from each part of the world, so that the trips cost as little as possible in total.",
    "Every region receives the same net volume as in the month. Demand, refinery output, exports and stock changes stay as they were, unless trips cannot supply a region or would cost more than the change.",
    "The cost of a trip is the tariff or freight, plus loading, losses, insurance, duty, port charges and interest while the barrel travels. It leaves out the terminal at the far end, which every barrel pays.",
    "Prices start from the three regions with a public spot price: New York Harbor, the Gulf Coast and Los Angeles. Price gaps between US regions do not change the cheapest routes, because each region keeps the supply that it had. The model shows them beside each trip.",
    "A foreign barrel starts at a hypothetical price: the Gulf Coast price, less the fuel credits that the importer pays on top. The two cancel until you type a price for an origin or a cost for the credits.",
    "The limit on each flow is its highest month in five years. Where a public capacity exists and the other products leave less room than that, the lower figure applies.",
    "The model solves with HiGHS, a public solver. BARREL then adds up the answer again without the solver and checks every rule.",
]
LIMITATIONS = [
    "The highest month is not a capacity. A corridor may be able to carry more, or less in a given week.",
    "The highest months for different origins did not happen together, so all of them at once may be more than the market can deliver.",
    "The model can pass a barrel through a region at no extra cost. Two short trips can then look cheaper than one long trip, even where the two pipelines do not meet.",
    "Every foreign barrel starts at the same hypothetical price, because no free public price exists for its origin. Type a price for an origin to test a premium or a discount.",
    "Costs are typical trips for a whole corridor. A shipper's own rate, line space or freight fixture can be very different.",
    "The cost of renewable fuel credits (RINs) is a hypothetical example. Sanctions and extra tariffs are not in any cost.",
    "The model looks at one month on its own. It does not plan stocks for the months after it.",
]
#: The lines about prices for the public edition, which has no spot prices.
PUBLIC_METHOD = {
    3: "This public edition has no spot prices. Every region starts from EIA's average wholesale price for the country in that month, and you can type your own. Price gaps between US regions do not change the cheapest routes, because each region keeps the supply that it had.",
    4: "A foreign barrel starts at a hypothetical price: the US average price, less the fuel credits that the importer pays on top. The two cancel until you type a price for an origin or a cost for the credits.",
}


def method(m: Month) -> list[str]:
    return [PUBLIC_METHOD.get(i, text) if m.base == AVERAGE else text for i, text in enumerate(METHOD)]


#: What the model has to do when trips alone are not enough.
LEVER_TASK = {"draw": "draw more from stocks", "build": "put more into stocks", "fewer_exports": "export less", "more_exports": "export more",
              "more_output": "refine more", "less_output": "refine less", "unmet": "leave demand unmet", "surplus": "leave barrels with nowhere to go"}
#: What one more barrel changes, by kind of change and by whether it falls (-1) or rises (1).
LEVER_MOVE = {("draw", -1): "draw less from stocks", ("build", 1): "put it into stocks", ("fewer_exports", -1): "export more", ("more_exports", 1): "export it",
              ("more_output", -1): "refine less", ("less_output", 1): "refine less", ("unmet", -1): "meet demand that it could not meet before", ("surplus", 1): "have nowhere to send it"}
SHADOW_NOTE = ("These values come from the model. They are not market prices and nobody trades at them. Each one says how much the total cost of supplying the country would fall "
               "with one more barrel in that region. A minus sign means that the extra barrel adds cost, because it has to move on to a region that needs it. "
               "Where a published price gap exists, it stands beside the model's figure as a rough guide. Prices also follow place, grade, timing and local supply, so the two can differ or even point opposite ways.")
STATEMENT = "The gap is not a mistake by the market. It measures what this model leaves out: contracts, grades, prices at the origin, places inside a region, and timing."
DEARER = "Your limits rule out what happened in the month. The difference is what those limits would cost in this model."
TWICE = "Barrels that take two trips count twice."
OTHER_VOLUME = "Your change in demand means that the two totals cover different volumes, so BARREL does not show a saving. It shows what the change would cost."


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def million(thousand_a_day: float, m: Month) -> float:
    """Thousand dollars a day to million dollars for the month."""
    return thousand_a_day * m.days / 1000


def _millions(thousand_a_day: float, m: Month) -> str:
    """The same as words. A total falls below zero where barrels from abroad are priced far below the Gulf Coast, and then it carries a true minus sign."""
    x = million(thousand_a_day, m)
    return f"{'−' if x < -0.05 else ''}${abs(x):,.1f} million"


def _q(value, unit: str, cls: DataClass, m: Month, ref: str | None = None, note: str | None = None) -> dict:
    return D.quantity(value, unit, cls, m.period, ref, note)


def _money(x: float) -> str:
    return f"−${-x:,.2f}" if x < -0.005 else f"${abs(x):,.2f}"


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1] if parts else ""


def place(id_: str) -> dict:
    """Name and map point of a region or a trade region."""
    if id_ in REGIONS:
        lon, lat = REGIONS[id_].centroid
        return {"id": id_, "name": REGIONS[id_].short, "lat": lat, "lon": lon}
    hub = D.trade_hubs().get(id_.removeprefix("TR:"))
    return {"id": id_, "name": D.region_name(id_), "lat": hub.lat if hub else None, "lon": hub.lon if hub else None}


def cost_line(x: L.CostLine, value: float) -> dict:
    """One line of a cost build-up. A line without a public figure has no value, so it cannot be mistaken for zero."""
    at = lambda case: x.value(value, case) if x.known else None
    return {"id": x.id, "part": x.part, "label": x.label, "value": at("mid"), "low": at("low"), "high": at("high"), "unit": "$/bbl", "data_class": x.data_class,
            "basis": L.BASIS[x.basis], "how": x.how, "as_of": x.as_of, "source_ids": list(x.source_ids)}


# ---------------------------------------------------------------------------
# One flow
# ---------------------------------------------------------------------------
def _ends(b: L.Book, r: L.Route) -> str:
    """One trip in words: "Houston, TX to Linden, NJ on Colonial Pipeline"."""
    line, ship = b.system_names(r), "" if r.barge else {"jones_act": " on a US ship", "waiver": " on a foreign ship under the Jones Act waiver"}.get(r.flag or "", "")
    return f"{b.place_name(r.origin)} to {b.place_name(r.destination)}{' on ' + _join(line) if line else ship}"


def _trip_text(b: L.Book, a: Arc) -> str:
    """Which trip the cost is for. EIA never says which line or ship carried a barrel, so this is an example."""
    if a.route.blend:
        return f"The cost is a blend for the whole corridor, not the rate of one trip. {a.route.cost.how}".strip()
    return f"The cost is for a typical trip: {_ends(b, a.route)}. EIA does not say which line or vessel carried the barrels."


def _limit_text(c: M.Column) -> str:
    a = c.arc
    when = f"{pd.Timestamp(a.high_month):%B %Y}"
    if c.limit_basis == "yours":
        return "Your limit."
    if c.limit_basis == "what_if":
        return "The usual limit, changed for this test."
    if c.limit_basis == "capacity":
        return f"Room left on the corridor: {a.capacity.ceiling:,.1f} kb/d for all products together, less {a.capacity.others:,.1f} kb/d that the other products used in the month."
    return f"Highest observed month in five years, {when}. This is not a capacity."


FLOOR_TEXT = {"committed": "The share that you marked as fixed by contract.", "yours": "Your minimum.", "": ""}


def flow_row(b: L.Book, c: M.Column, p: M.Problem) -> dict:
    """What the model knows about one flow before it solves."""
    a, m, case = c.arc, p.month, p.settings.case
    lines = [cost_line(x, m.value) for x in a.lines]
    mine = next((e for e in p.settings.edits if e.id == a.id), M.Edit(a.id))
    typed = mine.cost is not None
    corridor = b.corridor(a.origin, a.destination) if a.kind == "domestic" else b.import_corridor(a.origin.removeprefix("TR:"), a.destination)
    cap = a.capacity
    return {
        "id": a.id, "kind": a.kind, "name": c.name, "origin": place(a.origin), "destination": place(a.destination), "mode": a.mode, "mode_name": MODE_NAMES[a.mode],
        "trip": _trip_text(b, a), "about": corridor["summary"] if corridor and not m.past else "",
        "actual": _q(a.actual, "kb/d", a.data_class, m, a.ref, "EIA did not report this movement for the month. The region's total closes without it, so the model counts it as nothing moved."
                     if not a.actual and a.ref is None else None),
        "average_12m": _q(a.average, "kb/d", DataClass.DERIVED, m, note="Average of the last 12 months. A month without a figure counts as nothing moved, because the region's totals close without it."),
        "highest": D.quantity(a.high, "kb/d", DataClass.REPORTED if a.high_ref else DataClass.DERIVED, pd.Timestamp(a.high_month), a.high_ref, D.HIGH_NOTE),
        "capacity": None if cap is None else {"value": cap.published, "unit": "kb/d", "data_class": L.CLASS[cap.basis], "as_of": cap.as_of, "how": cap.how, "source_ids": list(cap.source_ids),
                                              "highest_together": cap.combined_high, "highest_month": cap.combined_month, "others": cap.others, "room": cap.room},
        "limit": _q(c.high, "kb/d", DataClass.SCENARIO if c.limit_basis in {"yours", "what_if"} else DataClass.DERIVED, m), "limit_basis": c.limit_basis, "limit_text": _limit_text(c),
        "minimum": _q(c.low, "kb/d", DataClass.SCENARIO if c.floor_basis in {"yours", "committed"} else DataClass.DERIVED, m),
        "minimum_text": a.floor_note if c.floor_basis == "only_way" else FLOOR_TEXT[c.floor_basis],
        "cost": _q(c.cost, "$/bbl", DataClass.SCENARIO if typed or p.settings.ship_pct else L.weakest(a.lines), m, note="Your figure." if typed else None),
        "trip_cost": c.cost - M.entry_cost(a, m, case),
        "usual": {"cost": M.arc_cost(a, m, case, p.settings.ship_pct) - M.entry_cost(a, m, case) if typed else None, "limit": None if mine.limit is None else a.limit, "minimum": None if mine.minimum is None else a.floor},
        "cost_low": L.total(a.lines, m.value, "low"), "cost_mid": L.total(a.lines, m.value), "cost_high": L.total(a.lines, m.value, "high"), "cost_case": case, "lines": lines, "market": _market(b, c, p),
        "days": None if a.route.days is None else a.route.days.span.mid, "days_low": None if a.route.days is None else a.route.days.span.low,
        "days_high": None if a.route.days is None else a.route.days.span.high,
    }


def _quote(m: Month, x: StartPrice) -> str:
    """The place a price is for: "in New York Harbor", "on the Gulf Coast". A price that the user typed is for the whole region."""
    if x.basis != "source":
        return _where(x.id)
    place = P.PRICES[HOME[m.product][x.id]].place.removeprefix("US ")
    return f"{'on the' if place.endswith('Coast') else 'in'} {place}"


def _between(b: L.Book, a: Arc, m: Month) -> L.Route | None:
    """The trip that joins the places whose prices are compared, by the same means of transport.

    The typical trip of a corridor can end elsewhere. Colonial's ends in Greensboro, and New York's price says nothing about Greensboro.
    """
    def quoted(place: str, region: str) -> bool:
        return m.prices[region].basis != "source" or L.quoted_at(place, P.PRICES[HOME[m.product][region]].key)

    def fits(r: L.Route) -> bool:
        return (a.kind == "import" or quoted(r.origin, a.origin)) and quoted(r.destination, a.destination)

    if fits(a.route):
        return a.route
    same = lambda r: (r.mode, r.flag, r.origin_region, r.destination_region)
    return next((r for r in b.routes.values() if same(r) == same(a.route) and L.FAMILY[m.product] in r.products and (a.kind == "domestic" or r.origin == a.route.origin) and fits(r)), None)


def _market(b: L.Book, c: M.Column, p: M.Problem) -> dict | None:
    """Did the published prices pay for a trip? The gap between the two places against its cost, or the price below which a foreign cargo paid."""
    a, m, case = c.arc, p.month, p.settings.case
    here, there = m.prices.get(a.origin), m.prices.get(a.destination)
    if there is None or there.basis == "example" or a.kind == "domestic" and (here is None or here.basis == "example"):
        return None
    typed = any(e.id == a.id and e.cost is not None for e in p.settings.edits)
    route = a.route if typed else _between(b, a, m)                 # the cost that the user typed is for the trip that the user has in mind
    out = dict.fromkeys(("gap", "margin", "buy_below", "buy_below_gulf"))
    if a.kind == "import":
        end = b.place_name((route or a.route).destination)
        if route is None:
            return out | {"text": f"This trip ends in {end}, and no public price is for that place. So BARREL cannot say below which price at the origin it paid."}
        lines = a.lines if route is a.route else (*L.trip_lines(b, route, m.product), *(x for x in a.lines if x.id in M.ENTRY))
        kept = [x for x in lines if x.id == "fuel_credits"] if typed else [x for x in lines if x.id != "origin" and x.known]
        fixed, share = (sum(getattr(x, k).at(case) for x in kept) for k in ("fixed", "share"))
        below = (there.value - fixed - (c.cost - M.entry_cost(a, m, case) if typed else 0.0)) / (1 + share)
        gap = below - m.value
        price = f"your price of {_money(there.value)} for {D.in_text(there.id)}" if there.basis == "yours" else f"the average {P.PRICES[HOME[m.product][there.id]].place.removeprefix('US ')} price of {_money(there.value)}"
        trip = "this trip" if route is a.route else f"the trip from {b.place_name(route.origin)} to {end}"
        return out | {"buy_below": _q(below, "$/bbl", DataClass.SCENARIO, m), "buy_below_gulf": _q(gap, "$/bbl", DataClass.SCENARIO, m),
                      "text": f"At {price}, {trip} paid for a cargo that cost less than {_money(below)} at the origin. That is {_money(abs(gap))} {'above' if gap > 0 else 'below'} {m.base}."
                              + (f" It is {_money(abs(below - here.value))} {'above' if below > here.value else 'below'} your price for the origin." if here is not None and here.basis == "yours" else "")}
    gap = there.value - here.value
    note = MARKET_GAPS.get(m.product, {}).get("P5", ("", "", ""))[2] if "P5" in {a.origin, a.destination} else ""
    out["gap"] = _q(gap, "$/bbl", DataClass.DERIVED if {here.basis, there.basis} == {"source"} else DataClass.SCENARIO, m)
    start = f"On average in the month a barrel was worth {_money(gap) + ' more' if gap >= 0 else _money(-gap) + ' less'} {_quote(m, there)} than {_quote(m, here)}."
    if route is None:
        return out | {"text": f"{start} The trips on this corridor do not join those two places. A typical one runs from {_ends(b, a.route)}, so BARREL cannot say whether the gap paid for it. {note}".strip()}
    cost, name = (c.cost, "The trip") if route is a.route else (L.total(L.trip_lines(b, route, m.product), m.value, case), f"The trip between the two, {_ends(b, route)},")
    return out | {"margin": _q(gap - cost, "$/bbl", DataClass.SCENARIO, m),
                  "text": f"{start} {name} cost {_money(cost)}, so the gap {'paid for it with ' + _money(gap - cost) + ' to spare' if gap >= cost else 'fell ' + _money(cost - gap) + ' short'}. {note}".strip()}


def _flow_result(b: L.Book, c: M.Column, j: int, p: M.Problem, s: M.Solution) -> dict:
    x, m = float(s.x[j]), p.month
    x = 0.0 if abs(x) < M.EPS else x
    change = x - c.arc.moved
    room, floor = float(s.at_limit[j]), float(s.at_floor[j])
    at_limit, at_floor = room > 1e-4 and c.high - x < 1e-4, floor > 1e-4 and c.low > 0 and x - c.low < 1e-4
    return {
        **flow_row(b, c, p), "optimised": _q(x, "kb/d", DataClass.SCENARIO, m), "change": _q(0.0 if abs(change) < 1e-9 else change, "kb/d", DataClass.SCENARIO, m),
        "cost_actual": million(c.cost * c.arc.moved, m), "cost_optimised": million(c.cost * x, m), "used_pct": 100 * x / c.high if c.high > 0 else None,
        "binding": "limit" if at_limit else "minimum" if at_floor else None,
        "worth": _q(room if at_limit else floor, "$/bbl", DataClass.SCENARIO, m) if at_limit or at_floor else None,
        "too_dear_by": _q(floor, "$/bbl", DataClass.SCENARIO, m) if floor > 1e-4 and c.low <= 0 else None,
        "why": _why(b, c, j, change, p, s),
    }


def _why(b: L.Book, c: M.Column, j: int, change: float, p: M.Problem, s: M.Solution) -> str:
    """Why the model moves more or less than the market did, without claiming that the market was wrong."""
    if abs(change) < SAME:
        return "About the same as in the month."
    a, x = c.arc, float(s.x[j])
    there = D.in_text(a.destination)
    if a.kind == "import":
        if change > 0:
            text = f"The trip costs {_money(c.cost)} a barrel, which is among the cheapest ways into {there}. The model assumes that {origin_text(a)} had more to sell at the same price. BARREL cannot check that."
            return text + (" The model uses all of the limit." if s.at_limit[j] > 1e-4 else "")
        dear = float(s.at_floor[j])
        if x > M.EPS and dear <= 0.005:
            return f"The trip costs {_money(c.cost)} a barrel. Cheaper ways into {there} replace part of it, and the model still needs the rest."
        start = f"The trip costs {_money(c.cost)} a barrel, and the model finds a cheaper way to supply {there}."
        return start + (f" These cargoes still make sense if they cost about {_money(dear)} less to buy, if they serve places that other routes do not reach, or if they were under contract." if dear > 0.005 else
                        " The two ways cost the same at this point, so either could be right.")
    others = [(float(s.x[k]) - q.arc.moved, q) for k, q in enumerate(p.columns) if q.arc and k != j and q.arc.destination == a.destination]
    risen = max(others, key=lambda o: o[0], default=(0.0, None))
    if change < 0:
        text = f"The model moves more {way_text(risen[1].arc)} instead." if risen[0] >= SAME else "In the cheapest pattern, fewer barrels need to go this way."
        corridor = b.corridor(a.origin, a.destination)
        return f"{text} The real flow serves particular places: {corridor['summary']}" if corridor and not p.month.past else text
    text = f"This is a cheaper way to reach {there} than the routes it replaces."
    arriving = sum(float(s.x[k]) - q.arc.moved for k, q in enumerate(p.columns) if q.arc and q.arc.destination == a.origin)
    if arriving >= SAME:
        text += f" Some of the barrels only pass through {D.in_text(a.origin)}. The model adds up two trips, and the two may not meet."
    if s.at_limit[j] > 1e-4:
        text += " The model uses all of its limit."
    return text + (" On a full pipeline, space goes to shippers by what they moved before, so a shipper cannot always get more." if a.mode == "pipeline" else
                   " Ships and barges have to be free in the right place at the right time.")


# ---------------------------------------------------------------------------
# One region
# ---------------------------------------------------------------------------
def _moves_text(p: M.Problem, q: M.Shadow) -> str:
    """What one more barrel in a region would change, in one sentence."""
    less = [way_text(p.columns[j].arc) for j, d in q.moves if d < 0 and p.columns[j].arc]
    more = [way_text(p.columns[j].arc) for j, d in q.moves if d > 0 and p.columns[j].arc]
    levers = [LEVER_MOVE.get((p.columns[j].flex.kind, 1 if d > 0 else -1)) for j, d in q.moves if p.columns[j].flex]
    levers = [x for x in levers if x]
    parts = ([f"less {_join(less)}"] if less else []) + ([f"more {_join(more)}"] if more else [])
    if not parts and not levers:
        return "One more barrel here would change nothing."
    text = f"With it, the model would move {', and '.join(parts)}." if parts else ""
    if levers:
        text += f" The model would {'also ' if parts else ''}{_join(levers)}. No public figure prices that, so this value rests on an assumed cost."
    return text.strip()


def _where(r: str) -> str:
    return f"{'on' if REGIONS[r].short.endswith('Coast') else 'in'} {D.in_text(r)}"


def _market_gap(repo: Repo, m: Month, r: str) -> dict | None:
    """The public price gap to the Gulf Coast in the month, for context beside a modelled one."""
    pair = MARKET_GAPS.get(m.product, {}).get(r)
    if pair is None:
        return None
    a, b = P.price(repo, pair[0], "$/bbl"), P.price(repo, pair[1], "$/bbl")
    gap = (a - b).dropna()
    gap = gap[(gap.index > m.period - pd.offsets.MonthEnd(1)) & (gap.index <= m.period)]
    if gap.empty:
        return None
    return _q(float(gap.mean()), "$/bbl", DataClass.DERIVED, m, note=f"{P.PRICES[pair[0]].name} less {P.PRICES[pair[1]].name}, average of the month. {pair[2]}".strip())


def _region_row(repo: Repo, r: str, p: M.Problem, s: M.Solution, q: M.Shadow, gulf: M.Shadow) -> dict:
    m = p.month
    inside = m.regions[r]
    flow = lambda x, kind: sum(float(v) * sign for c, v in zip(p.columns, x) if c.arc and c.arc.kind == kind for place_, sign in c.ends if place_ == r)
    actual = M.actual_flows(p)
    added = dict(p.settings.demand).get(r, 0.0)
    changes = [{"kind": c.flex.kind, "label": LEVERS[c.flex.kind][0], "volume": _q(float(v), "kb/d", DataClass.SCENARIO, m, note=c.flex.note), "cost": _q(c.cost, "$/bbl", DataClass.SCENARIO, m)}
               for c, v in zip(p.columns, s.x) if c.flex and c.flex.region == r and v > 1e-4 and LEVERS[c.flex.kind][2] != "unmet"]
    unmet = float(s.x[p.position[f"unmet:{r}"]])
    verb, other = "saves" if q.less >= 0 else "adds", "cost" if q.more >= 0 else "save"
    return {
        **place(r), **inside.lines, "stocks_minimum": _stock_floor(m, r), "demand_added": _q(added, "kb/d", DataClass.SCENARIO, m) if added else None,
        "imports_actual": flow(actual, "import"), "imports_optimised": flow(s.x, "import"), "receipts_actual": flow(actual, "domestic"), "receipts_optimised": flow(s.x, "domestic"),
        "unmet": _q(0.0 if unmet < M.EPS else unmet, "kb/d", DataClass.SCENARIO, m), "changes": changes,
        "one_more": {
            "value": _q(q.less, "$/bbl", DataClass.SCENARIO, m), "one_less": _q(q.more, "$/bbl", DataClass.SCENARIO, m, note="What it would cost to have one barrel less here."),
            "versus_gulf": _q(q.less - gulf.less, "$/bbl", DataClass.SCENARIO, m), "market_gap": _market_gap(repo, m, r), "confirmed": q.confirmed,
            "text": f"One more barrel here {verb} {_money(abs(q.less))}. {_moves_text(p, q)}"
                    + ("" if abs(q.more - q.less) < 1e-4 else f" One barrel less would {other} {_money(abs(q.more))}. The two differ because a limit is reached at exactly this point."),
        },
        "options": _options(p, s, r),
    }


def _stock_floor(m: Month, r: str) -> dict:
    """The lowest stock level the model may leave behind."""
    inside = m.regions[r]
    when = m.period if inside.stocks_low_date is None else pd.Timestamp(inside.stocks_low_date)
    note = next((f.note for f in m.flex if f.region == r and f.kind == "draw"), "EIA reports no stocks here for this product.")
    return D.quantity(inside.stocks_low, "MMbbl", DataClass.DERIVED, when, note=note)


def _options(p: M.Problem, s: M.Solution, r: str, top: int = 6) -> list[dict]:
    """Ways to bring one more barrel to a region, cheapest first, with the room each has left."""
    out, under = [], {j: g.limit - sum(float(s.x[k]) for k in g.members) for g in p.groups if g.kind == "imports" for j in g.members}
    for j, c in enumerate(p.columns):
        if c.flex and (c.flex.region != r or LEVERS[c.flex.kind][1] < 0 or LEVERS[c.flex.kind][2] == "unmet"):
            continue
        if c.arc and c.arc.destination != r:
            continue
        room = min(c.high - float(s.x[j]), under.get(j, math.inf))
        if room < 0.05:
            continue
        origin = float(s.shadow[PADDS.index(c.arc.origin)]) if c.arc and c.arc.kind == "domestic" else 0.0
        out.append({"id": c.id, "name": c.name, "delivered": c.cost + origin, "trip": c.cost, "room": room, "in_use": bool(s.x[j] > M.EPS), "is_change": c.flex is not None})
    return sorted(out, key=lambda o: o["delivered"])[:top]


# ---------------------------------------------------------------------------
# What binds, what explains the gap, what would change it
# ---------------------------------------------------------------------------
def _binding(p: M.Problem, s: M.Solution) -> list[dict]:
    m, out = p.month, []
    for j, c in enumerate(p.columns):
        x, room, floor = float(s.x[j]), float(s.at_limit[j]), float(s.at_floor[j])
        if room > 1e-4 and c.high - x < 1e-4 and c.high > 0:
            text = _limit_text(c) if c.arc else c.flex.note
            out.append({"id": c.id, "name": c.name, "kind": "limit", "volume": x, "worth": room, "text": f"At its limit. {text} One more barrel of room would save {_money(room)}."})
        elif floor > 1e-4 and c.low > 0 and x - c.low < 1e-4:
            why = c.arc.floor_note if c.floor_basis == "only_way" else FLOOR_TEXT[c.floor_basis]
            out.append({"id": c.id, "name": c.name, "kind": "minimum", "volume": x, "worth": floor, "text": f"At its minimum. {why} Each barrel costs {_money(floor)} more than the model's next best way."})
    for g, y in zip(p.groups, s.group):
        if y > 1e-4:
            cap = g.kind == "imports"
            text = f"At its limit. {g.note} One more barrel of room would save" if cap else f"Kept. {g.note} One barrel less of this rule would save"
            out.append({"id": g.id, "name": g.name, "kind": "together" if cap else "both_ways", "volume": g.whole, "worth": float(y), "text": f"{text} {_money(float(y))}."})
    return [{**o, "volume": _q(o["volume"], "kb/d", DataClass.SCENARIO, m), "worth": _q(o["worth"], "$/bbl", DataClass.SCENARIO, m)}
            for o in sorted(out, key=lambda o: (o["kind"] in {"both_ways"}, -o["worth"]))]


def _reasons(p: M.Problem, gap: dict[str, float]) -> list[dict]:
    """Why the actual month cost more than the cheapest pattern. An amount is shown only where the model can measure one.

    A change in demand, or a limit that rules out the actual month, leaves no saving to split. Then no amount is a part of it.
    """
    m = p.month
    if p.settings.demand or min(gap["total"], gap["routes"]) < -1e-3:
        gap = {**gap, "imports": None, "routes": None}
    amount = lambda x: None if x is None or x < 1e-3 else _q(million(x, m), "$ million", DataClass.SCENARIO, m)
    measures = lambda x, change: "" if amount(x) is None else f" The amount is what the model saves by changing {change}. BARREL cannot tell how much of it this reason explains."
    both = sum(g.limit for g in p.groups if g.kind == "two_way") / 2
    out = [
        ("origin_price", "Prices at the origin", "Most of the world has no public price, so every foreign barrel starts at the same hypothetical one. A cargo that looks dear to ship may have been cheap to buy."
         + measures(gap["imports"], "where imports come from"), amount(gap["imports"])),
        ("contracts", "Contracts and line space", "Barrels move under contracts signed months before, and a full pipeline shares its space by past shipments. The model moves any barrel to the cheapest route at once."
         + measures(gap["routes"], "the routes between regions"), amount(gap["routes"])),
        ("places", "Places inside a region", "The model sees five points on a map. It cannot tell Phoenix from Seattle, or Boston from Miami, so it may serve one with barrels that can only reach the other.", None),
        ("quality", "Grades and seasons", GRADES[m.product], None),
        ("limits", "Limits are records", "The highest month observed is not what a corridor can carry. In some weeks there is less room than that, and in others more.", None),
        ("timing", "Timing", "A cargo is bought weeks before it lands, at the prices of that day. The average of the month hides the days on which a route made sense.", None),
    ]
    if "both_ways" in gap and both > 0:
        out.insert(2, ("both_ways", "Barrels that cross a border both ways", f"About {both:,.0f} kb/d crossed the same border in each direction. They serve different places, so the model keeps them. "
                       "A model that cancelled them would show this much more saving, and it would not be real.", amount(gap["both_ways"])))
    return [{"id": i, "title": t, "text": x, "amount": a, "part_of_gap": i in {"origin_price", "contracts"} and a is not None} for i, t, x, a in out]


def _beyond_trips(p: M.Problem, x: np.ndarray) -> str:
    """What the model does apart from moving barrels, and what that costs. Empty where trips are enough."""
    used = [(q.flex, float(v)) for q, v in zip(p.columns, x) if q.flex and v >= SAME]
    if not used:
        return ""
    parts, what = M.cost_parts(p, x), _join([f"{LEVER_TASK[f.kind]} {_where(f.region)} ({v:,.0f} kb/d)" for f, v in used])
    price = f"That step costs ${million(parts['changes'] + parts['unmet'], p.month):,.1f} million"
    if all(getattr(p.settings, LEVERS[f.kind][2]) is not None for f, _ in used):
        return f" At the costs you set, the model also chooses to {what}. {price}."
    why = f"Trips alone could do it, but for more money, so the model chooses to {what}" if M.trips_are_enough(p) else f"Trips alone cannot do it, so the model has to {what}"
    return f" {why}. {price}, at costs that are assumptions."


def _case_row(c: M.Case, base: M.Solution, p: M.Problem) -> dict:
    m = p.month
    if c.solution is None:
        none = lambda unit: _q(None, unit, DataClass.SCENARIO, m)
        return {"id": c.id, "label": c.label, "cost": none("$ million"), "change": none("$ million"), "trips": None, "last_resort": None, "unmet": none("kb/d"), "saving": None,
                "one_more": [{"region": r, "name": REGIONS[r].short, "value": None} for r in PADDS], "text": "No pattern of movements meets the limits in this case."}
    parts, before = M.cost_parts(c.problem, c.solution.x), base.x
    moved = sorted(((float(v) - float(before[p.position[q.id]]), q) for q, v in zip(c.problem.columns, c.solution.x) if q.arc and q.id in p.position), key=lambda o: -abs(o[0]))
    moved = [(d, q) for d, q in moved if abs(d) >= SAME][:3]
    beyond = _beyond_trips(c.problem, c.solution.x)
    text = "Largest changes: " + "; ".join(f"{q.name} {d:+,.0f} kb/d".replace(" -", " −") for d, q in moved) + "." if moved else "No flow changes."
    if c.id == "credits_up" and not moved and not beyond:
        text += " Every import pays the same credits, and the country needs the same volume of imports, so only the cost rises."
    text += beyond
    unmet = sum(float(v) for q, v in zip(c.problem.columns, c.solution.x) if q.flex and q.flex.kind == "unmet")
    return {
        "id": c.id, "label": c.label, "cost": _q(million(c.solution.cost, m), "$ million", DataClass.SCENARIO, m), "change": _q(million(c.solution.cost - base.cost, m), "$ million", DataClass.SCENARIO, m),
        "trips": million(parts["domestic"] + parts["imports"], m), "last_resort": million(parts["changes"] + parts["unmet"], m), "unmet": _q(0.0 if unmet < M.EPS else unmet, "kb/d", DataClass.SCENARIO, m),
        "saving": None if c.actual_cost is None else _q(million(c.actual_cost - c.solution.cost, m), "$ million", DataClass.SCENARIO, m),
        "one_more": [{"region": r, "name": REGIONS[r].short, "value": float(y)} for r, y in zip(PADDS, c.solution.shadow)], "text": text,
    }


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------
def checks(p: M.Problem, s: M.Solution, shadow: list[M.Shadow]) -> list[dict]:
    """The answer worked out again without the solver."""
    actual = M.actual_flows(p)
    again, broken, was = sum(M.cost_parts(p, s.x).values()), M.breaches(p, s.x), M.breaches(p, actual)
    row = lambda id_, name, passed, value, unit, text: {"id": id_, "name": name, "passed": bool(passed), "value": float(value), "unit": unit, "text": text}
    worst = max(broken["limit"], broken["minimum"], broken["rules"])
    gap = max((max(0.0, min(q.less, q.more) - q.dual, q.dual - max(q.less, q.more)) for q in shadow), default=0.0)
    fits = max(was.values()) < 1e-6
    saving, apart, breach = sum(M.cost_parts(p, actual).values()) - s.cost, abs(M.dual_value(p, s) - s.cost), M.dual_breach(p, s)
    out = [
        row("cost", "Total cost", abs(again - s.cost) < 1e-3, abs(again - s.cost) * 1000, "$/day", "The cost added up flow by flow equals the solver's total."),
        row("balance", "Balance of each region", broken["balance"] < 1e-6, broken["balance"] * 1000, "barrels/day", "What arrives, less what leaves, equals what each region needs."),
        row("limits", "Limits and minimums", worst < 1e-6, worst * 1000, "barrels/day", "No flow breaks a limit, a minimum or a rule."),
        row("dual", "No cheaper pattern exists", apart < 1e-3 and breach < 1e-6, apart * 1000, "$/day", "The shadow prices explain the cost of every flow, and they alone give the same total cost. Both are true only at the minimum."),
        row("shadow", "Shadow prices", gap < 1e-3, gap, "$/bbl", "Demand was changed by 1 kb/d in each region and the model solved again. The change in cost matches the shadow price."),
    ]
    if fits:
        out.append(row("actual", "The month as it happened", saving >= -1e-3, million(saving, p.month), "$ million", "The actual flows pass every rule and cost no less than the model's answer."))
    else:
        out.append({"id": "actual", "name": "The month as it happened", "passed": None, "value": None, "unit": "$ million",
                    "text": "Your changes rule out what happened in the month, so the two cannot be compared rule by rule."})
    return out


def verified(proof: list[dict]) -> bool:
    """True unless a check failed. A check that does not apply has no result, and that is not a failure."""
    return all(c["passed"] is not False for c in proof)


# ---------------------------------------------------------------------------
# Whole answers
# ---------------------------------------------------------------------------
def _header(m: Month) -> dict:
    return {"product": m.product, "product_name": D.PRODUCTS[m.product].name, "period": D.iso(m.period), "month": f"{m.period:%B %Y}", "days": m.days, **D.release_info(m.period),
            "cargo_value": _q(m.value, "$/bbl", m.value_class, m, note=m.value_text)}


def _levers(p: M.Problem) -> list[dict]:
    yours = p.settings
    usual = M.lever_costs(p.month, replace(yours, **dict.fromkeys(p.lever_costs)))
    return [{"id": k, "label": {"stocks": "Change stocks", "exports": "Change exports", "output": "Change refinery output", "unmet": "Leave demand unmet"}[k],
             "cost": _q(v, "$/bbl", DataClass.SCENARIO, p.month, note="Your figure." if getattr(yours, k) is not None else "Assumption."), "reason": M.LEVER_REASON[k],
             "usual": usual[k] if getattr(yours, k) is not None else None} for k, v in p.lever_costs.items()]


def _prices(p: M.Problem) -> list[dict]:
    """The price each place starts from. The regions come first, then the origins of imports."""
    m, order = p.month, {f"TR:{t}": i for i, t in enumerate(D.TRADE_REGIONS)}
    cls = {"source": DataClass.DERIVED, "example": DataClass.SCENARIO, "yours": DataClass.SCENARIO}         # the average of a month is worked out from published days
    return [{"id": x.id, "name": D.region_name(x.id), "kind": "region" if x.id in REGIONS else "origin", "price": _q(x.value, "$/bbl", cls[x.basis], m, note=x.text), "basis": L.BASIS[x.basis],
             "versus_gulf": x.value - m.value, "usual": x.usual, "data_class": cls[x.basis]} for x in sorted(m.prices.values(), key=lambda x: (x.id not in REGIONS, order.get(x.id, 0), x.id))]


def _credits(p: M.Problem) -> dict | None:
    """The cost of fuel credits on an import, or nothing for a product that owes none."""
    line = next((x for a in p.month.arcs for x in a.lines if x.id == "fuel_credits"), L.credits_line() if p.month.product in CREDITED else None)
    return None if line is None else {**cost_line(line, p.month.value), "usual": None if p.settings.credits is None else L.fuel_credits().mid}


def _groups(p: M.Problem) -> list[dict]:
    mine = {e.id for e in p.settings.edits if e.limit is not None}
    return [{"id": g.id, "name": g.name, "kind": g.kind, "limit": _q(g.whole, "kb/d", DataClass.SCENARIO if g.id in mine else DataClass.DERIVED, p.month), "text": g.note} for g in p.groups]


def _held(m: Month) -> list[dict]:
    return [{"id": h.id, "name": h.name, "volume": _q(h.volume, "kb/d", DataClass.DERIVED, m), "reason": h.why} for h in m.held if h.volume >= TRACE]


def _sources(b: L.Book, m: Month) -> list[dict]:
    return b.cite([i for a in m.arcs for x in a.lines for i in x.source_ids] + [i for a in m.arcs if a.capacity for i in a.capacity.source_ids])


def _uncosted(m: Month) -> list[str]:
    """One sentence for each kind of cost that has no public figure."""
    kinds: dict[str, int] = {}
    for a in m.arcs:
        for x in a.lines:
            if not x.known:
                kinds[x.label] = kinds.get(x.label, 0) + 1
    return [f"{k}: no public figure for {n} of {len(m.arcs)} flows. Their cost leaves it out, so they look a little cheaper than they are." for k, n in kinds.items()]


def _first_price(repo: Repo, product: str) -> pd.Timestamp:
    """The first month in which there is a price to value a cargo."""
    s = O.series(repo, O.STANDS_FOR[product]) if repo.edition == "public" else P.price(repo, VALUE[product])
    return s.index[0] + pd.offsets.MonthEnd(0)


def assumptions(repo: Repo, product: str, at: str | None = None) -> dict:
    """Every cost and limit the model starts from, before anybody changes one."""
    m = month(repo, product, at)
    b, p = L.book(), M.build(m)
    g = D.grid(repo, product)
    return {
        **_header(m), "costs_as_of": b.as_of, "first_month": D.iso(max(g.index[0], _first_price(repo, product))), "last_month": D.iso(D.month_of(repo, None, g)),
        "flows": [flow_row(b, c, p) for c in p.columns if c.arc], "prices": _prices(p), "fuel_credits": _credits(p), "levers": _levers(p), "rules": _groups(p), "held": _held(m), "missing_costs": _uncosted(m),
        "notes": [*_asked(m, at), *m.notes], "method": method(m), "limitations": LIMITATIONS, "sources": _sources(b, m),
    }


def optimise(repo: Repo, product: str, at: str | None = None, settings: M.Settings = M.Settings()) -> dict:
    """The cheapest pattern for one month beside what happened, with everything the screen shows."""
    m = month(repo, product, at)
    b, p = L.book(), M.build(m, settings)
    s = M.solve(p)
    shadow = M.shadows(p, s)
    gulf = shadow[PADDS.index("P3")]
    actual = sum(M.cost_parts(p, M.actual_flows(p)).values())
    gap, parts = M.explain_gap(p, s), M.cost_parts(p, s.x)
    trips = parts["domestic"] + parts["imports"]
    fair, before = not settings.demand, _without_change(p)
    moved, chosen = (sum(float(v) for c, v in zip(p.columns, x) if c.arc) for x in (M.actual_flows(p), s.x))
    dollars = lambda x, note=None: _q(million(x, m), "$ million", DataClass.SCENARIO, m, note=note)
    proof = checks(p, s, shadow)
    return {
        **_header(m), "headline": _headline(p, s, actual, before), "statement": OTHER_VOLUME if not fair else DEARER if s.cost > actual + 1e-3 else STATEMENT,
        "totals": {
            "actual": dollars(actual, "What the month's movements and imports cost at the costs used here."), "optimised": dollars(s.cost), "saving": dollars(actual - s.cost) if fair else None,
            "saving_pct": 100 * (actual - s.cost) / actual if fair and min(actual, s.cost) > 0 else None, "trips": dollars(trips), "last_resort": dollars(parts["changes"] + parts["unmet"]),
            "actual_per_bbl": _q(actual / moved if moved else None, "$/bbl", DataClass.SCENARIO, m), "optimised_per_bbl": _q(trips / chosen if chosen else None, "$/bbl", DataClass.SCENARIO, m),
            "actual_volume": _q(moved, "kb/d", DataClass.DERIVED, m, note=TWICE), "optimised_volume": _q(chosen, "kb/d", DataClass.SCENARIO, m, note=TWICE),
            "demand_cost": None if before is None else dollars(s.cost - before, "What your change in demand adds to the cheapest pattern."),
            "demand_per_bbl": None if before is None or not _added(p) else _q((s.cost - before) / abs(_added(p)), "$/bbl", DataClass.SCENARIO, m, note="The same cost for each barrel of your change, on average."),
        },
        "flows": [_flow_result(b, c, j, p, s) for j, c in enumerate(p.columns) if c.arc],
        "regions": [_region_row(repo, r, p, s, q, gulf) for r, q in zip(PADDS, shadow)],
        "binding": _binding(p, s), "reasons": _reasons(p, gap), "sensitivity": [_case_row(c, s, p) for c in M.what_if(p)],
        "prices": _prices(p), "fuel_credits": _credits(p), "levers": _levers(p), "rules": _groups(p), "held": _held(m), "missing_costs": _uncosted(m), "shadow_note": SHADOW_NOTE,
        "checks": proof, "verified": verified(proof), "solve_ms": round(s.ms, 1), "costs_as_of": b.as_of,
        "notes": [*_asked(m, at), *m.notes, *_warnings(p, s)], "method": method(m), "limitations": LIMITATIONS, "sources": _sources(b, m),
    }


def _added(p: M.Problem) -> float:
    return sum(x for _, x in p.settings.demand)


def _without_change(p: M.Problem) -> float | None:
    """Cost of the cheapest pattern without the user's change in demand, so that the change has a price of its own."""
    if not p.settings.demand:
        return None
    try:
        return M.solve(M.build(p.month, replace(p.settings, demand=()))).cost
    except ValueError:
        return None


def _headline(p: M.Problem, s: M.Solution, actual: float, before: float | None) -> str:
    m, best, changes, beyond = p.month, s.cost, p.settings.demand, _beyond_trips(p, s.x)
    name, when = D.text_name(m.product), f"{m.period:%B %Y}"
    unmet = sum(float(v) for c, v in zip(p.columns, s.x) if c.flex and c.flex.kind == "unmet")
    below = f" A total below zero means that barrels from abroad are priced further below {m.base} than their trips cost." if min(best, best if changes else actual) < 0 else ""
    if unmet >= SAME:
        if p.settings.unmet is not None:
            return f"The model leaves {unmet:,.0f} kb/d of {name} demand unmet, because that costs less than supplying it at your penalty of {_money(p.settings.unmet)} a barrel."
        return f"With these limits, the model cannot supply {unmet:,.0f} kb/d of {name} demand."
    if changes:
        size = _added(p)
        what = f"{abs(size):,.0f} kb/d {'more' if size > 0 else 'less'} demand {_where(changes[0][0])}" if len(changes) == 1 else "your changes in demand"
        text = f"With {what}, the cheapest way to supply every region with {name} costs {_millions(best, m)} for the month"
        gap = None if before is None else million(best - before, m)
        return text + ("." if gap is None else f", ${abs(gap):,.1f} million {'more' if gap >= 0 else 'less'} than without the change.") + below + beyond
    # Against the larger of the two, because a total can be zero or below it. Then a share of it says nothing.
    share = 100 * (actual - best) / max(abs(actual), abs(best), 1e-9)
    if share < -0.5:
        return (f"With your limits, the cheapest way to supply every region with {name} costs {_millions(best, m)}. "
                f"The trips of {when} cost {_millions(actual, m)}, but your limits rule them out.{below}{beyond}")
    if share < 0.5:
        return f"In {when} {name} moved about as cheaply as the model can make it: {_millions(actual, m)} for the month.{below}{beyond}"
    less = f"{100 * (actual - best) / actual:.1f}%" if min(actual, best) > 0 else _millions(actual - best, m)
    return f"In {when} the trips that supplied {name} cost about {_millions(actual, m)}. The cheapest pattern the model finds costs {_millions(best, m)}, {less} less.{below}{beyond}"


def _asked(m: Month, at: str | None) -> list[str]:
    """A month that EIA has not published falls back to the latest one. Say so."""
    if not at or pd.Timestamp(at[:7]) + pd.offsets.MonthEnd(0) == m.period:
        return []
    return [f"BARREL has no figures for {pd.Timestamp(at[:7]):%B %Y}, so this shows {m.period:%B %Y}, the closest month before it."]


def _warnings(p: M.Problem, s: M.Solution) -> list[str]:
    out = []
    s_ = p.settings
    dear = [c for c in p.columns if c.arc and c.cost > p.lever_costs["stocks"] and c.high > 0]
    if dear and s_.stocks is not None:
        out.append(f"{len(dear)} trips cost more than your cost of changing stocks, so the model changes stocks before it uses them.")
    if p.lever_costs["unmet"] < max(p.lever_costs[k] for k in M.ABOVE):
        out.append("Your penalty for unmet demand is below another cost, so the model leaves demand unmet instead of paying more.")
    if s_.case != "mid":
        out.append(f"Every cost is at the {s_.case} end of its range.")
    for g in p.groups:
        r = g.id.removeprefix("imports>")
        if g.kind == "imports" and M.held_imports(p.month, r) - g.held >= TRACE:
            out.append(f"Your limit on all imports to {D.in_text(r)} is below the {M.held_imports(p.month, r):,.1f} kb/d that have no public cost. The model replaces those barrels too.")
    if np.any(s.x[[j for j, c in enumerate(p.columns) if c.flex and c.flex.kind == "surplus"]] > SAME):
        out.append("Some barrels have nowhere to go under these limits. Raise a limit on a route out of the region.")
    return out
