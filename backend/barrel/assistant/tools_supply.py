"""Where the next barrel comes from and what it costs when it lands, and the cheapest way to move a month's barrels.

Both are worked examples from public costs. Nobody has offered barrels at these prices, and every
answer says so.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated, Any, Literal

import pandas as pd
from pydantic import AfterValidator, Field

from ..core.taxonomy import PADDS, REGIONS, DataClass
from ..store.repo import Repo
from . import lexicon as L
from . import links
from .answer import (AssistantBarChart, AssistantBars, AssistantCell, AssistantColumn, AssistantRow, AssistantTable, CannotAnswer, Findings, Shown, Writer, listed, place_text, product_text, region_text,
                     upper, when)
from .endpoints import Page, offered, read
from .phrases import at_place, is_nil
from .tool import Draft, Inputs, Padd, Tool

ROUTER, BARREL, NETWORK = "network", "/marginal/run", "/network/optimize"
FUELS = ("GASOLINE", "DISTILLATE", "JET")
Fuel = Literal["GASOLINE", "DISTILLATE", "JET"]


# ---------------------------------------------------------------------------
# The next barrel: from a question to a need
# ---------------------------------------------------------------------------
Grade = Literal["ULSD", "ULSD_CARB", "HEATING_OIL", "GASOLINE_CONV", "RBOB", "CBOB", "JET"]
GRADES = {"ULSD": "ULSD", "GASOLINE_CONV": "conventional gasoline", "JET": "jet fuel", "RBOB": "RBOB", "CBOB": "CBOB", "HEATING_OIL": "heating oil", "ULSD_CARB": "CARB diesel"}
#: The grade behind each product. A trader buys a grade, not "gasoline".
GRADE_OF = {"DISTILLATE": "ULSD", "ULSD": "ULSD", "DIST_HS": "HEATING_OIL", "GASOLINE": "GASOLINE_CONV", "GASOLINE_FIN": "GASOLINE_CONV", "GASOLINE_CONV": "GASOLINE_CONV", "RBOB": "RBOB", "GASOLINE_RFG": "RBOB",
            "CBOB": "CBOB", "JET": "JET"}
#: California sells its own grades.
CALIFORNIA, CALIFORNIA_GRADE = {"los_angeles", "san_francisco"}, {"ULSD": "ULSD_CARB", "GASOLINE_CONV": "RBOB"}
#: The place used when a question names a region. The Lower Atlantic has no single one, so the user picks.
USUAL = {"US": "new_york_harbor", "P1": "new_york_harbor", "P1A": "boston", "P1B": "new_york_harbor", "P2": "chicago", "P3": "houston", "P4": "denver", "P5": "los_angeles"}
#: The place a trader means by a state that has several.
USUAL_IN = {"NY": "new_york_harbor", "NJ": "new_york_harbor", "CA": "los_angeles", "TX": "houston", "IL": "chicago", "PA": "philadelphia"}
VOLUME, WINDOW = 300.0, 30                  # thousand barrels, about one medium-range tanker, and days to lift them


def places() -> dict[str, tuple[str, str]]:
    """Every place that BARREL has a trip cost to: its name, and the smallest region EIA would count it in."""
    from ..scenario import logistics, marginal

    b, out = logistics.book(), {}
    for r in b.routes.values():
        id = marginal.market(r.destination)
        if id not in out and r.destination_region in PADDS and marginal.market(r.origin) != id and set(r.products) & set(FUELS):
            name = b.place_name(id)
            state = name.rsplit(", ", 1)[-1]
            out[id] = (name, L.region_of_state(state) if state in L.STATE_WORDS else L.region_of_state("NY"))
    return out


def _known_place(value: str) -> str:
    """The id of a place in the logistics file. Nothing else is accepted."""
    if value in places():
        return value
    raise ValueError("BARREL has no trip cost to that place.")


#: Where an import cargo starts: the name on the flows screen, and the name that the trip costs use.
ABROAD = {**{x: x for x in ("Eastern Canada", "Western Canada", "Northwest Europe", "Mediterranean", "Middle East", "India", "Singapore and Southeast Asia", "Caribbean", "Mexico")},
          "Northeast Asia": "South Korea and Northeast Asia", "South America": "South and Central America"}
Source = Literal[(*PADDS, *ABROAD.values())]                            # type: ignore[valid-type]


def _abroad(name: str) -> str | None:
    """The part of the world that a cargo comes from. A country stands for the trade region it is in."""
    from ..analytics.flow_data import partner_table

    return ABROAD.get(name) or ABROAD.get(next((p.trade_region for p in partner_table().values() if p.name == name), ""))


class NextBarrelInputs(Inputs):
    place: Annotated[str, AfterValidator(_known_place)]
    grade: Grade
    volume: Annotated[float, Field(gt=0, le=100_000)] = VOLUME          # thousand barrels
    days: Annotated[int, Field(ge=1, le=365)] = WINDOW                  # to lift them
    needed_by: date | None = None
    mode: Literal[tuple(L.MODE_WORDS)] | None = None                    # type: ignore[valid-type]
    origin: Source | None = None                                        # the source the question asks about
    trip: bool = False                                                  # the question asks what the trip costs, not what the barrel costs when it lands
    transit: bool = False                                               # the question asks how long the trip takes


def _today(repo: Repo) -> date:
    return repo.as_of.date() if repo.as_of else date.today()


def fill_next_barrel(d: Draft) -> None:
    r = d.r
    _place(d)
    if d.values.get("place"):
        d.covers.add(places()[d.values["place"]][1])
    _grade(d)
    size = r.size
    if size and size.unit in {"MMbbl", "kb/d"}:
        days = r.days or WINDOW
        d.put("volume", size.value * (1000 if size.unit == "MMbbl" else days))
        if r.days:
            d.put("days", min(365, r.days))
        elif size.unit == "kb/d":
            d.assume("The question did not say for how long, so this covers 30 days.")
    elif r.days:
        d.put("days", min(365, r.days))
    if "volume" not in d.values and not d.context.previous.get("volume"):
        d.put("volume", VOLUME, "default")
        d.assume("The question gave no volume, so this uses 300 thousand barrels, about one medium-range tanker.")
    today = _today(d.repo)
    if r.ahead_days:
        d.put("needed_by", today + timedelta(days=r.ahead_days))
    elif r.period:
        end = r.period.end
        if end < today and (today - end).days <= 366:               # "by 15 January" means the next one
            end = (pd.Timestamp(end) + pd.DateOffset(years=1)).date()
        d.put("needed_by", end)
    ways = r.names.get("mode", [])
    if len(ways) == 1:                                              # "by ship or by pipeline" sets every way side by side
        d.put("mode", ways[0])
    if r.has("how_long"):
        d.put("transit", True)
    elif r.has("trip_cost") and not r.has("landed"):
        d.put("trip", True)
    if r.rivals and r.rivals[0] == "origin":                        # "from Rotterdam or from Houston": every source stands in the table, and the cheapest comes first
        d.covers |= {x[1] for x in r.rivals[1]}
    elif r.origin and r.origin[0] == "region" and L.padd_of(r.origin[1]) in PADDS:
        d.put("origin", L.padd_of(r.origin[1]))
    elif r.origin and r.origin[0] == "country" and (far := _abroad(r.origin[1])):
        d.put("origin", far)
        d.covers.add(r.origin[1])


def _place(d: Draft) -> None:
    """One place to deliver to. A landed cost for a whole region does not exist."""
    r, towns = d.r, places()
    if pressed := d.chosen("place", tuple(towns)):
        d.put("place", pressed, "choice")
        return
    named = [p for p in r.names.get("port", []) if p in towns] or (["new_york_harbor"] if "NYH" in r.hubs else [])
    start = r.origin[1] if r.origin and r.destination else None         # "from Houston to Boston" names two places
    named = [p for p in named if start is None or towns[p][1] != start or r.destination[1] == start] or ([] if start else named)
    region = r.destination[1] if r.destination and r.destination[0] == "region" else next((x for x in r.regions if x != start), None)
    if len(named) > 1 and r.destination:                                # "to Boston from Rotterdam or from Houston" delivers to one of them
        named = [p for p in named if towns[p][1] == r.destination[1]] or named
    if len(named) == 1 or named and region is None:
        d.put("place", named[0])
        return
    states = [s for s in r.states if L.region_of_state(s) == region]
    if named or states:
        found = named or [p for p, (name, _) in towns.items() if name.endswith(f", {states[0]}")]
        if not named and states[0] in USUAL_IN:
            usual = USUAL_IN[states[0]]
            d.put("place", usual)
            d.assume(f"A landed cost needs one place, so this uses {towns[usual][0]}.")
            if others := [p for p in found if p != usual]:
                d.ask("place", "Another place?", [(p, towns[p][0]) for p in others[:8]], required=False)
            return
        if len(found) > 1:
            d.ask("place", "Which place?", [(p, towns[p][0]) for p in found[:8]], named=True)
            return
        if found:
            d.put("place", found[0])
            return
    before, origin = d.context.previous.get("place"), "question"
    if region is None and before:
        d.put("place", before, "previous")
        return
    if region is None:
        region, origin = (d.context.region, "screen") if d.context.region in USUAL else ("P1", "default")
    near = [p for p, (_, inside) in towns.items() if region in {inside, L.padd_of(inside), "US"}]
    if region not in USUAL:
        d.ask("place", "Which place?", [(p, towns[p][0]) for p in near[:8]], named=origin == "question")
        return
    d.put("place", USUAL[region], origin)                                                       # type: ignore[arg-type]
    d.assume(f"A landed cost needs one place, so this uses {towns[USUAL[region]][0]}." if origin == "question" else f"The question did not name a place, so this uses {towns[USUAL[region]][0]}.", "place")
    d.ask("place", "Another place?", [(p, towns[p][0]) for p in ["new_york_harbor", *near] if p != USUAL[region]][:8], required=False)


def _grade(d: Draft) -> None:
    said, before, here = d.r.product, d.context.previous.get("grade"), d.values.get("place") in CALIFORNIA
    if pressed := d.chosen("grade", tuple(GRADES)):
        d.put("grade", pressed, "choice")
        return
    if said and said not in GRADE_OF:
        raise CannotAnswer(f"BARREL has trip costs for gasoline, distillate and jet fuel, not for {product_text(said)}.", list(BARREL_EXAMPLES))
    if said:
        own = d.r.names.get("grade")                                    # heating oil has its own price. In EIA's stocks it counts as distillate
        grade = own[0] if own else GRADE_OF[said]
        if here and grade in CALIFORNIA_GRADE:
            grade = CALIFORNIA_GRADE[grade]
            d.assume(f"California sells its own grades, so this uses {GRADES[grade]}.")
        elif not own and product_text(said) != GRADES[grade]:
            d.assume(f"A price needs one grade, so {product_text(said)} is read as {GRADES[grade]}.")
        d.put("grade", grade)
        return
    if before:
        d.put("grade", before, "previous")
        return
    grade, origin = (GRADE_OF[d.context.product], "screen") if d.context.product in GRADE_OF else ("ULSD", "default")
    grade = CALIFORNIA_GRADE.get(grade, grade) if here else grade
    d.put("grade", grade, origin)                                                                 # type: ignore[arg-type]
    d.assume(f"The question did not name a product, so this uses {GRADES[grade]}.", "grade")
    d.ask("grade", "Another grade?", [(g, upper(text)) for g, text in GRADES.items() if g != grade], required=False)


# ---------------------------------------------------------------------------
# The next barrel: the answer
# ---------------------------------------------------------------------------
def next_barrel(repo: Repo, q: NextBarrelInputs) -> Findings:
    body: dict[str, Any] = {"destination": q.place, "grade": q.grade, "volume_kb": q.volume, "window_days": q.days, "order_date": _today(repo).isoformat()}
    if q.needed_by:
        body["needed_by"] = q.needed_by.isoformat()
    if q.mode:
        body["modes"] = [q.mode]
    w, page = Writer(repo), read(repo, ROUTER, BARREL, body=body)
    x = page.data
    there = x.destination.name
    source = REGIONS[q.origin].short if q.origin in PADDS else q.origin
    i = next((i for i, o in enumerate(x.options) if source is None or o.source_region == source), None)
    waiting = next((k for k, o in enumerate(x.needs_price) if source and o.source_region == source), None)
    if q.origin is None:
        page.quote(w, "headline", lead=True)
    elif i is not None:                                                 # the question names where the barrel starts, so that trip comes first
        o = x.options[i]
        w.lead(f"The trip from {o.source} to {there} costs about {_fig(w, page, o, i, 'trip', 'cost of the trip')} by {_by(o.route, there)}. "
               f"{upper(GRADES[q.grade])} would land there at about {_fig(w, page, o, i, 'landed', 'landed cost')}.")
        page.quote(w, "headline")
    elif waiting is not None:
        w.lead(f"BARREL has no public price for {GRADES[q.grade]} in {x.needs_price[waiting].source}, so it cannot work out a landed cost from there.")
        page.quote(w, f"needs_price[{waiting}].what_changes")
        page.quote(w, "headline")
    else:
        w.lead(f"BARREL has no public trip cost from {place_text(q.origin) if q.origin in PADDS else q.origin} to {there}.")
        page.quote(w, "headline")
    shown = i if i is not None else 0 if x.options else None
    if q.transit and shown is not None:
        o, w.headline, w.evidence = x.options[shown], None, []
        days = lambda f, label: page.figure(w, f"{upper(GRADES[q.grade])} from {o.source}, {label}", f"options[{shown}].timing.{f}", "days", DataClass.SCENARIO)
        w.lead(f"The trip from {o.source} to {there} takes about {days('travel_days', 'days on the way')} by {_by(o.route, there)}, after a wait of about {days('lead_days', 'days before loading')} to load.")
        others = [k for k in range(len(x.options)) if k != shown and (source is None or x.options[k].source == o.source)][:3]
        if others:
            w.say("Other ways: " + "; ".join(f"{page.figure(w, f'{upper(GRADES[q.grade])} from {x.options[k].source}, days on the way', f'options[{k}].timing.travel_days', 'days', DataClass.SCENARIO)} from {x.options[k].source} by {_by(x.options[k].route, there)}" for k in others) + ".")
        page.quote(w, "headline")
    if q.trip and q.origin is None and shown is not None and x.options[shown].trip.value is not None:       # "what does it cost to ship diesel up Colonial"
        o, w.headline = x.options[shown], None
        w.lead(f"The trip from {o.source} to {there} costs about {_fig(w, page, o, shown, 'trip', 'cost of the trip')} by {_by(o.route, there)}.")
        parts = [p for p in range(len(o.parts)) if o.parts[p].part != "origin" and abs(o.parts[p].value) >= 0.005]
        if parts:
            w.say("That is " + listed([f"{page.figure(w, f'{upper(GRADES[q.grade])} from {o.source}, {o.parts[p].label.lower()}', f'options[{shown}].parts[{p}].value', '$/bbl', o.parts[p].data_class if hasattr(o.parts[p], 'data_class') else DataClass.SCENARIO)} for {o.parts[p].label.lower()}" for p in parts]) + ".")
        page.quote(w, "headline")
    if shown is not None and x.options[shown].landed.value is not None:
        o = x.options[shown]
        if q.origin is None or i is None:
            w.say(f"That is {_fig(w, page, o, shown, 'origin_price', 'price at the origin')} for the barrel in {o.source} and {_fig(w, page, o, shown, 'trip', 'cost of the trip')} for the trip.")
        low, high = (page.figure(w, f"{upper(GRADES[q.grade])} from {o.source}, landed cost, {end} end", f"options[{shown}].landed_{end}", "$/bbl", DataClass.SCENARIO) for end in ("low", "high"))
        if low.value is not None and high.value is not None:
            w.say(f"With every cost at the low or the high end of its range, it would land between {low} and {high}.")
        page.quote(w, f"options[{shown}].timing.text")
        page.quote(w, f"options[{shown}].volume.text")
        if len(x.options) > 1:
            page.quote(w, f"options[{shown}].what_changes")
        w.assumptions.append(f"The price is for {when(o.origin_price.period, 'D')}, and the barrel is bought on {when(x.order_date, 'D')}." if o.origin_price.period else f"The barrel is bought on {when(x.order_date, 'D')}.")
    if x.needs_price and waiting is None:
        w.say(f"Barrels can also come from places where BARREL has no public price: {'; '.join(list(dict.fromkeys(o.source for o in x.needs_price))[:4])}. The table shows the price below which each would win.")
    _options_table(w, page)
    _trip_chart(w, page)
    w.limits += [x.statement, *x.notes[:2], x.limitations[1]]
    for s in x.sources[:4]:
        w.refer(f"{s.publisher}, {s.title}", url=s.url)
    w.link("Marginal barrel", "marginal", product=x.product, region=x.destination.region, params={
        links.PLACE: q.place, links.GRADE: q.grade, links.VOLUME: f"{q.volume:g}", links.DAYS: str(q.days), links.NEED: q.needed_by.isoformat() if q.needed_by else "", links.BY: q.mode or ""})
    w.suggestions += [f"How much {product_text(x.product)} moves from the Gulf Coast to the East Coast?" if x.destination.region == "P1" else f"Where does {place_text(x.destination.region)} get its {product_text(x.product)}?",
                      f"What is the cheapest pattern of {product_text(x.product)} movements?", "What does landed cost mean?"]
    return w.done()


def _route(route: str, there: str) -> str:
    """A route where the place is named already: "Colonial Pipeline to Linden, NJ", or "Tanker on a US ship"."""
    return route.replace(f" to {there}", "", 1)


def _by(route: str, there: str) -> str:
    """The same inside a sentence."""
    text = _route(route, there)
    return text[:1].lower() + text[1:] if text.split(" ")[0] in {"Tanker", "Barge", "Train", "Truck", "Pipeline"} else text


def _fig(w: Writer, page: Page, o: Any, i: int, field: str, label: str) -> Shown:
    return page.figure(w, f"{upper(GRADES[page.get('grade.id')])} from {o.source} by {o.mode_name.lower()}, {label}", f"options[{i}].{field}")


def _options_table(w: Writer, page: Page) -> None:
    """Ranked options first, then the origins that need a price."""
    x = page.data
    status = {"in_time": "In time", "at_risk": "Could be late", "late": "Too late", "unknown": "Not known"}
    columns = [AssistantColumn(id="source", label="From", kind="text"), AssistantColumn(id="route", label="Route", kind="text"), AssistantColumn(id="landed", label="Landed cost", unit="$/bbl"), AssistantColumn(id="trip", label="Trip", unit="$/bbl"),
               AssistantColumn(id="below", label="Wins if bought below", unit="$/bbl"), AssistantColumn(id="arrive", label="Arrives", kind="date"), AssistantColumn(id="time", label="Timing", kind="text"),
               AssistantColumn(id="covers", label="Supported by history", unit="%")]
    rows = []
    for group in ("options", "needs_price"):
        for i, o in enumerate(getattr(x, group)[:8]):
            cell = lambda f, v, at=f"{group}[{i}]": AssistantCell(value=v.value, data_class=v.data_class, field=f"{at}.{f}.value") if v and v.value is not None else AssistantCell()
            covers = AssistantCell(value=o.volume.covers_pct, data_class=DataClass.DERIVED, field=f"{group}[{i}].volume.covers_pct") if o.volume.covers_pct is not None else AssistantCell()
            rows.append(AssistantRow(id=f"{group}.{i}", cells=[AssistantCell(text=o.source), AssistantCell(text=_route(o.route, x.destination.name)), cell("landed", o.landed), cell("trip", o.trip), cell("buy_below", o.buy_below), AssistantCell(text=o.timing.arrive),
                                                             AssistantCell(text=status[o.timing.status]), covers]))
    if rows:
        w.table = AssistantTable(title=f"Ways to bring {GRADES[x.grade.id]} to {x.destination.name}", columns=columns, rows=rows, source=page.source(), note="An origin without a public price is not ranked. Supported by history: the share of your volume that fits under the highest month in five years. It is not an offer.")


def _trip_chart(w: Writer, page: Page) -> None:
    """What each trip costs, part by part. The barrel itself is left out, because it would hide the rest."""
    x = page.data
    rows = [*x.options, *x.needs_price][:8]
    parts = list(dict.fromkeys((p.part, p.label) for o in rows for p in o.parts if p.part != "origin" and abs(p.value) >= 0.005))
    if rows and parts:
        w.charts.append(AssistantBarChart(title="What each trip costs", unit="$/bbl", categories=[f"{o.source}: {_by(o.route, x.destination.name)}" for o in rows], horizontal=True, stacked=True, source=page.source(), note="The price of the barrel itself is not included.",
                                          series=[AssistantBars(id=id, name=label, values=[next((p.value for p in o.parts if p.part == id), None) for o in rows]) for id, label in parts]))


# ---------------------------------------------------------------------------
# The cheapest pattern of movements
# ---------------------------------------------------------------------------
class LeastCostInputs(Inputs):
    product: Fuel
    region: Padd | None = None
    look_for: Literal["saving", "limits", "one_more"] = "saving"
    demand: Annotated[float, Field(ge=-5000, le=5000)] | None = None        # kb/d more demand in the region
    at: date | None = None


def fill_least_cost(d: Draft) -> None:
    r = d.r
    d.product(FUELS, default="DISTILLATE", what="The cheapest pattern of movements")
    if r.regions or d.choices.get("region"):
        d.region(PADDS, what="The cheapest pattern of movements")
    size = next((s for s in r.sizes if s.unit == "kb/d"), None)
    if size and "demand" in r.measures and "region" in d.values:
        d.put("demand", -size.value if r.direction == "down" else size.value)
    elif r.has("limit"):
        d.put("look_for", "limits")
    elif r.has("one_more") or "region" in d.values:
        d.put("look_for", "one_more")
    d.at()


def least_cost(repo: Repo, q: LeastCostInputs) -> Findings:
    body: dict[str, Any] = {"product": q.product}
    if q.at:
        body["month"] = f"{q.at:%Y-%m}"
    if q.demand and q.region:
        body["demand"] = [{"region": q.region, "change_kbd": q.demand}]
    w, page = Writer(repo), read(repo, ROUTER, NETWORK, body=body)
    if not page.get("verified"):
        w.limits.append("A check on this result failed, so treat it with care.")
    {"saving": _saving, "limits": _limits, "one_more": _one_more}[q.look_for if not q.demand else "saving"](w, page, q)
    w.limits += [*page.get("notes")[:2], *page.get("limitations")[:2]]
    w.link("Marginal barrel, network", "marginal", product=q.product, region=q.region, at=q.at, params={links.TAB: "network", links.LIST: "limits" if q.look_for == "limits" else ""})
    fuel = product_text(q.product)
    w.suggestions += [x for x in ("" if q.look_for == "limits" else f"Where are the bottlenecks for {fuel}?", "" if q.look_for == "one_more" else f"What is one more barrel of {fuel} worth on the East Coast?",
                                  f"What is the landed cost of {fuel} in New York Harbor?", "What does shadow price mean?") if x][:3]
    return w.done()


def _saving(w: Writer, page: Page, q: LeastCostInputs) -> None:
    """What the month's trips cost, against the cheapest pattern."""
    page.quote(w, "headline", lead=True)
    page.quote(w, "statement")
    flows = page.get("flows")
    order = sorted((i for i, f in enumerate(flows) if not is_nil(f.change.value, "kb/d")), key=lambda i: -abs(flows[i].change.value))
    if order and not q.demand:
        i, month = order[0], page.get("month")
        actual, best = (_flow(w, page, i, f, label) for f, label in (("actual", "in the month"), ("optimised", "in the cheapest pattern")))
        w.say(f"The largest difference is {flows[i].name}: {actual} in {month}, and {best} in the cheapest pattern.")
        page.quote(w, f"flows[{i}].why")
    elif q.demand:
        page.quote(w, f"regions[id={q.region}].one_more.text")
    column = lambda f, i: AssistantCell(value=getattr(flows[i], f).value, data_class=getattr(flows[i], f).data_class, field=f"flows[{i}].{f}.value")
    if order:
        w.table = AssistantTable(title="Where the cheapest pattern differs", source=page.source(), note="Imports and movements between regions, largest difference first.", columns=[
            AssistantColumn(id="name", label="Movement", kind="text"), AssistantColumn(id="actual", label="What happened", unit="kb/d"), AssistantColumn(id="optimised", label="Cheapest pattern", unit="kb/d"),
            AssistantColumn(id="change", label="Difference", unit="kb/d", kind="change"), AssistantColumn(id="cost", label="Trip", unit="$/bbl")],
            rows=[AssistantRow(id=str(i), cells=[AssistantCell(text=flows[i].name), *(column(f, i) for f in ("actual", "optimised", "change", "cost"))]) for i in order[:10]])
        top = order[:8]
        w.charts.append(AssistantBarChart(title="What happened, and the cheapest pattern", unit="kb/d", categories=[flows[i].name for i in top], horizontal=True, source=page.source(), series=[
            AssistantBars(id="actual", name="What happened", values=[flows[i].actual.value for i in top]), AssistantBars(id="optimised", name="Cheapest pattern", values=[flows[i].optimised.value for i in top])]))


def _flow(w: Writer, page: Page, i: int, field: str, label: str) -> Shown:
    return page.figure(w, f"{page.get(f'flows[{i}].name')}, {label}", f"flows[{i}].{field}")


def _limits(w: Writer, page: Page, q: LeastCostInputs) -> None:
    """What holds the cheapest pattern back."""
    rows = [(i, b) for i, b in enumerate(page.get("binding")) if b.kind in {"limit", "together"} and (q.region is None or q.region in b.id)]
    fuel, month = product_text(q.product), page.get("month")
    if not rows:
        w.lead(f"No limit holds back the cheapest pattern of {fuel} movements{' ' + at_place(q.region) if q.region else ''} in {month}.")
    else:
        fig = lambda i, f, label: page.figure(w, f"{page.get(f'binding[{i}].name')}, {label}", f"binding[{i}].{f}")
        (i, b), rest = rows[0], rows[1:4]
        w.lead(f"The tightest limit on {fuel} in {month} was {b.name}: one more barrel of room there would have saved {fig(i, 'worth', 'worth of one more barrel of room')}.")
        w.say(f"The model moves {fig(i, 'volume', 'volume at the limit')} on it.")
        page.quote(w, f"binding[{i}].text")
        if rest:
            w.say(f"Next {'come' if len(rest) > 1 else 'comes'} {listed([f'{x.name} ({fig(k, "worth", "worth of one more barrel of room")})' for k, x in rest])}.")
        w.table = AssistantTable(title="Limits that the cheapest pattern reaches", source=page.source(), note="A limit is the highest month in five years. It is not a capacity.", columns=[
            AssistantColumn(id="name", label="Movement", kind="text"), AssistantColumn(id="volume", label="Volume", unit="kb/d"), AssistantColumn(id="worth", label="One more barrel of room saves", unit="$/bbl")],
            rows=[AssistantRow(id=str(i), cells=[AssistantCell(text=b.name), *(AssistantCell(value=getattr(b, f).value, data_class=getattr(b, f).data_class, field=f"binding[{i}].{f}.value") for f in ("volume", "worth"))]) for i, b in rows[:10]])
    page.quote(w, "headline")


def _one_more(w: Writer, page: Page, q: LeastCostInputs) -> None:
    """What one more barrel would save, by region. A result of the model, not a market price."""
    regions, fuel, month = page.get("regions"), product_text(q.product), page.get("month")
    top = q.region or max(regions, key=lambda r: r.one_more.value.value).id
    field = f"regions[id={top}]"
    value = page.figure(w, f"{region_text(top)} {fuel}, what one more barrel would save", f"{field}.one_more.value")
    where = at_place(top)
    if value.value >= 0:
        w.lead(f"One more barrel of {fuel} {where} would have saved {value.size} in {month}, in the cheapest pattern the model finds." if q.region else
               f"One more barrel of {fuel} is worth most {where}: it would have saved {value.size} in {month}, in the cheapest pattern the model finds.")
    else:
        w.lead(f"One more barrel of {fuel} {where} would have added {value.size} in {month}, in the cheapest pattern the model finds, because it would have to move on.")
    page.quote(w, f"{field}.one_more.text")
    if top != "P3":
        gap, market = page.figure(w, f"{region_text(top)} {fuel}, worth against the Gulf Coast", f"{field}.one_more.versus_gulf"), page.get(f"{field}.one_more.market_gap")
        text = f"That is {gap.size} {'more' if gap.value >= 0 else 'less'} than on the Gulf Coast"
        if market:
            published = page.figure(w, f"{region_text(top)} {fuel}, published price gap to the Gulf Coast", f"{field}.one_more.market_gap")
            text += f". The published price gap was {published.size} {'above' if published.value >= 0 else 'below'} the Gulf Coast in the same month"
        w.say(text + ".")
    options = page.get(f"{field}.options")
    if q.region and options:
        w.table = AssistantTable(title=f"Ways to bring one more barrel to {place_text(top)}", source=page.source(), note="The cost includes what the barrel is worth where it starts.", columns=[
            AssistantColumn(id="name", label="Way", kind="text"), AssistantColumn(id="delivered", label="Cost when it arrives", unit="$/bbl"), AssistantColumn(id="trip", label="Trip", unit="$/bbl"), AssistantColumn(id="room", label="Room left", unit="kb/d")],
            rows=[AssistantRow(id=str(i), cells=[AssistantCell(text=o.name), *(AssistantCell(value=getattr(o, f), data_class=DataClass.SCENARIO, field=f"{field}.options[{i}].{f}") for f in ("delivered", "trip", "room"))]) for i, o in enumerate(options)])
    else:
        cell = lambda r, f, v: AssistantCell(value=v.value, data_class=v.data_class, field=f"regions[id={r.id}].one_more.{f}.value") if v and v.value is not None else AssistantCell()
        w.table = AssistantTable(title="What one more barrel would save", source=page.source(), columns=[AssistantColumn(id="region", label="Region", kind="text"), AssistantColumn(id="value", label="One more barrel saves", unit="$/bbl", kind="change"),
                                 AssistantColumn(id="gulf", label="Against the Gulf Coast", unit="$/bbl", kind="change"), AssistantColumn(id="market", label="Published price gap", unit="$/bbl", kind="change")],
                                 rows=[AssistantRow(id=r.id, cells=[AssistantCell(text=r.name), cell(r, "value", r.one_more.value), cell(r, "versus_gulf", r.one_more.versus_gulf), cell(r, "market_gap", r.one_more.market_gap)]) for r in regions])
    w.charts.append(AssistantBarChart(title="What one more barrel would save", unit="$/bbl", categories=[r.name for r in regions], diverging=True, source=page.source(),
                                      series=[AssistantBars(id="value", name="One more barrel saves", values=[r.one_more.value.value for r in regions])]))
    w.limits.append(page.get("shadow_note"))


# ---------------------------------------------------------------------------
# The tools
# ---------------------------------------------------------------------------
BARREL_EXAMPLES = ("What is the cheapest way to bring ULSD to New York Harbor?", "Where does the next barrel of jet fuel for Boston come from?")
COST_EXAMPLES = ("What is the cheapest pattern of distillate movements?", "Where are the bottlenecks for gasoline?", "What is one more barrel of distillate worth on the East Coast?")


def _ready(path: str, what: str) -> str | None:
    return None if offered(ROUTER, path, "POST") else f"The {what} part of BARREL is not available."


def _stamp() -> str:
    """The answers change with the day, because a cargo is bought today, and with the file of transport costs."""
    from ..scenario import logistics

    return f"{date.today()} {logistics.book().stamp}"


TOOLS = (
    Tool("next_barrel", "Find the next barrel", "Where the next barrel for a place comes from, what it costs when it lands, and when it arrives.", "query", NextBarrelInputs, fill_next_barrel, next_barrel,
         needs=("barrel.scenario.marginal",), ready=lambda: _ready(BARREL, "marginal barrel"), stamp=_stamp, examples=BARREL_EXAMPLES),
    Tool("least_cost", "Find the cheapest pattern of movements", "What a month's movements and imports cost against the cheapest pattern, which limits bind, and what one more barrel would save.", "balance",
         LeastCostInputs, fill_least_cost, least_cost, needs=("barrel.scenario.network_lp",), ready=lambda: _ready(NETWORK, "least-cost network"), stamp=_stamp, examples=COST_EXAMPLES),
)
