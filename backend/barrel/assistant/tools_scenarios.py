"""Tools that run hypothetical changes: what a change does to stocks, and what it takes to replace the barrels.

The scenario engine does the arithmetic. These tools turn a question into its inputs, run it, and
read the answer from its response, so the same scenario on the scenarios screen gives the same numbers.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from typing import Annotated, Any, Literal

import pandas as pd
from pydantic import Field

from ..core.taxonomy import CORE_PRODUCTS, PADDS, REGIONS, DataClass
from ..store.repo import Repo
from . import lexicon as L
from . import links
from ..api.schemas import Line
from .answer import (AssistantBand, AssistantCell, AssistantColumn, AssistantLineChart, AssistantRow, AssistantTable, CannotAnswer, Findings, Shown, Writer, as_typed, day, listed, market_text, place_text,
                     product_text, region_text, upper, with_unit)
from .endpoints import Page, installed, offered, read
from .phrases import is_nil
from .reader import coming
from .tool import PART_OF, Context, CoreProduct, Draft, Inputs, Origin, Padd, RefineryId, Tool

ROUTER, RUN, SHELF = "scenarios", "/scenario/run", "/scenario/templates"
NAME = "Question to the assistant"              # the only name a scenario from a question ever gets
HORIZON, LONGEST = 120, 365
DEFAULT_DAYS = 14
LASTS = 180                         # days of a cut in "how long would stocks last". It is the longest that a shock can take

Change = Literal["receipts", "imports", "late_imports", "exports", "demand", "production", "supply", "outage", "runs", "unit_outage", "hurricane", "cold", "transition"]
CHANGES: dict[str, str] = {
    "receipts": "Less from other regions", "imports": "Lower imports", "exports": "Higher exports", "demand": "Higher demand", "outage": "Refinery outage", "hurricane": "Hurricane", "cold": "Cold snap",
}
ProcessUnit = Literal["FCC", "HCU", "COKER", "REFORMER", "ALKY", "CDU", "VDU", "ISOM", "HDT_DIESEL", "HDT_KERO", "HDT_NAPHTHA", "HDT_GASOIL"]
#: Changes that take one product. The rest act on whole refineries or regions.
ONE_PRODUCT = {"receipts", "imports", "late_imports", "exports", "demand", "production", "supply"}


#: Changes that a question often names together. One of them must not drop out of an answer without a word.
TOGETHER = {"imports": "imports", "receipts": "receipts", "net_receipts": "receipts", "shipments": "receipts", "exports": "exports", "demand": "demand"}
MOST_CHANGES = 3


class ChangeInputs(Inputs):
    """One change of a scenario."""

    change: Change
    region: Padd
    product: CoreProduct | None = None
    origin: Padd | None = None                                          # for less from one region only
    size: Annotated[float, Field(ge=-10_000, le=10_000)] | None = None  # below zero is less, above zero is more
    unit: Literal["kb/d", "%", "points", "degrees", "days"] = "kb/d"
    days: Annotated[int, Field(ge=1, le=180)] = DEFAULT_DAYS
    recovery_days: Annotated[int, Field(ge=0, le=180)] = 0
    start: date | None = None
    process_unit: ProcessUnit | None = None
    refinery: RefineryId | None = None                                  # one plant by name. The size is then a share of it
    by: Literal["pipeline"] | None = None                               # only what moves this way
    same_for: Annotated[tuple[CoreProduct, ...], Field(max_length=2)] = ()          # the same change for these products too, as when a pipeline stops


class ScenarioInputs(ChangeInputs):
    also: Annotated[tuple[ChangeInputs, ...], Field(max_length=MOST_CHANGES - 1)] = ()      # other changes in the same scenario
    cover: bool = False                                                                      # the question asks for days of cover
    lasts: bool = False                                                                      # the question asks how long stocks last
    manages: bool = False                                                                    # the question asks whether stocks can cover it
    asks: Literal["recovery", "worst"] | None = None                                         # what a follow-up wants to know about the result


#: BARREL's own storm and cold snap, by their ids on the scenarios screen. Each has a length, a recovery and a time of year, with the evidence for its size.
OWN = {"hurricane": "hurricane", "cold": "cold-snap"}


def _own(repo: Repo, kind: str | None) -> Any | None:
    """The ready-made storm or cold snap, or None for any other change."""
    if kind not in OWN:
        return None
    from ..scenario import templates

    found = next((t for t in templates.templates(repo) if t.id == OWN[kind] and t.reason is None), None)
    return found.scenarios[0].shocks[0] if found else None


#: Used when a question names a scenario that is not on screen: a cut with a round answer, 1.4 million barrels.
EXAMPLE = dict(change="receipts", region="P1", product="DISTILLATE", size=-100.0, unit="kb/d", days=14)


# ---------------------------------------------------------------------------
# From a question to a scenario
# ---------------------------------------------------------------------------
def fill_scenario(d: Draft) -> None:
    """One change, or up to three in the same scenario when the question names them."""
    from .choose import asks_of_scenario

    if d.context.previous_tool in {"run_scenario", "replacement"} and (asked := asks_of_scenario(d.r)):
        for name, value in d.context.previous.items():
            d.put(name, value, "previous")
        d.put("asks", asked)
        return
    if d.context.previous.get("asks"):                                  # "and for two weeks?" is about the change again
        d.put("asks", None)
    whole, parts, dated = d.r, d.r.parts[:MOST_CHANGES], bool(d.r.periods)
    if ("days_supply" in d.r.measures or d.r.has("how_long") and "stocks" in d.r.measures and d.r.has("stop")) and not d.r.has("replace"):        # "to cover an outage" asks for barrels, not for days
        d.put("cover", True)
    if d.r.has("how_long") and not d.r.days and not d.r.has("replace"):
        d.put("lasts", True)
        d.r.days = LASTS
    elif d.r.has("endure"):
        d.put("manages", True)
    if not parts:
        _one_change(d)
        _rest_of_one(d)
        return
    d.r = replace(parts[0], days=parts[0].days or whole.days, periods=parts[0].periods or whole.periods)
    _one_change(d)
    d.r = whole
    if d.missing:
        return
    also = []
    for part in parts[1:]:                                              # what a later change does not name, it shares with the first one
        shared = [d.values["product"]] if d.values.get("product") and not part.has("colonial") else []          # a pipeline that stops takes every fuel with it
        other = Draft(replace(part, regions=part.regions or [d.values["region"]], products=part.products or shared, days=part.days or whole.days or d.values["days"], periods=part.periods or whole.periods), Context(), {}, d.repo)
        _one_change(other)
        if other.missing:
            raise CannotAnswer(f"One of the changes in the question needs another part. {other.missing[0].question}", ["What happens if East Coast receipts fall by 100 kb/d and imports fall by 50 kb/d?"])
        also.append({k: v for k, v in other.values.items() if v is not None})
        for text in other.assumptions:
            d.assume(text)
        for text in other.caveats:
            d.caution(text)
    if not dated and (start := next((x["start"] for x in (d.values, *also) if x.get("start")), None)):          # a storm has a season, and the other changes happen with it
        d.put("start", start, "default")
        also = [{**x, "start": start} for x in also]
    d.put("also", tuple(also))
    if len(whole.parts) > MOST_CHANGES:
        d.caution(f"One question can hold {MOST_CHANGES} changes. This runs the first {MOST_CHANGES}.")


def _rest_of_one(d: Draft) -> None:
    """Names a second size or a second line that did not become a change of its own."""
    r, kind = d.r, d.values.get("change")
    if d.origins.get("size") == "question" and len(r.sizes) > 1 and kind != "cold":
        d.caution(f"The question has more than one size. This uses the first one: {as_typed(r.sizes[0].value, r.sizes[0].unit)}.")
    if kind in TOGETHER.values() and not (d.values.get("cover") or d.values.get("lasts")) and (rest := [k for k in dict.fromkeys(TOGETHER[m] for m in r.measures if m in TOGETHER) if k != kind]):
        d.caution(f"This changes {kind} only. To change {listed(rest)} as well, give each one a size.")


#: Units with one fuel in their name.
_MAKES = {"HDT_DIESEL": "DISTILLATE", "HDT_KERO": "JET"}


def _one_change(d: Draft) -> None:
    if d.r.has("colonial") or d.r.names.get("line") and d.context.previous.get("by"):
        _colonial(d)
        return
    _one_company(d)
    if d.r.names.get("event") and not d.r.shocks and not d.r.sizes and not d.choices.get("change"):
        _like_event(d)
        return
    before = d.context.previous.get("change") if d.context.previous_tool in {"run_scenario", "replacement"} else None
    kind = d.chosen("change", tuple(CHANGES)) or _change(d) or before
    if kind is None:
        d.ask("change", "What changes?", list(CHANGES.items()))
        return
    d.put("change", kind, "choice" if d.choices.get("change") == kind else "question")
    if kind != before:                                                  # "and a hurricane?" after a pipeline outage is a change of its own
        d.put("by", None)
    if d.context.previous.get("same_for") and (kind != before or d.r.products or d.choices.get("product") or any(s.unit == "kb/d" for s in d.r.sizes) or _pressed_size(d)):
        d.put("same_for", ())                                           # a volume is that of one fuel, and "and for gasoline?" asks about one fuel
    _place_and_product(d, kind)
    _length(d, kind)
    _size(d, kind)
    if kind == "unit_outage":
        unit = next((u for u in d.r.units), None) or d.context.previous.get("process_unit") or "FCC"
        d.put("process_unit", unit)
        if "product" not in d.values and unit in _MAKES:
            d.put("product", _MAKES[unit], "default")                   # "what if Baytown loses its diesel hydrotreater" is about diesel, even if the plant loses more gasoline
        _needs_process_model(d)


def _like_event(d: Draft) -> None:
    """"What if the 2021 freeze happens again": the same fall in refinery utilization, for as long as most of it lasted. Both come from EIA's weekly figures."""
    from ..analytics.events import library

    e = next(e for e in library().events if e.id == d.r.names["event"][0])
    region = next((x for x in (*map(L.padd_of, d.r.regions), *e.regions) if x in PADDS), "P3")
    runs, start = d.repo.get(f"W.utilization.CRUDE.{region}"), pd.Timestamp(e.start) if e.start else None
    before = runs[runs.index < start] if start is not None else runs[:0]
    after = runs[(runs.index >= start) & (runs.index <= start + pd.Timedelta(weeks=6))] if start is not None else runs[:0]
    drop = float(before.iloc[-1] - after.min()) if len(before) and len(after) else 0.0
    if e.category not in {"winter_storm", "refinery", "fire", "outage"} or drop < 5:
        raise CannotAnswer(f"BARREL has no size for {e.name} that it could repeat. Name the change instead, with a size.", ["What would be the impact of a Colonial outage for 10 days?", "What if a hurricane hits the Gulf Coast?"])
    weeks = int((after < before.iloc[-1] - drop / 2).sum())
    d.put("change", "runs")
    d.put("region", region)
    if d.r.products and (product := PART_OF.get(d.r.product, d.r.product)) in CORE_PRODUCTS:
        d.put("product", product)
    d.put("size", -round(drop, 1))
    d.put("unit", "points")
    d.put("days", d.r.days or 7 * weeks)
    from .tools_events import called

    d.assume(f"In {called(e.id, e.name) or e.name}, EIA's weekly utilization of {region_text(region)} refineries fell from {before.iloc[-1]:.1f}% to {after.min():.1f}%. This repeats that fall for {d.values['days']} days"
             + (", about as long as it stayed more than half that far down." if not d.r.days else "."))
    d.assume("This repeats only the loss of refining. The event also changed demand, crude output and transport.")


def _needs_process_model(d: Draft) -> None:
    """One unit of a plant needs the model of how a refinery works. Without it, the whole plant is the closest question."""
    from ..scenario import evidence

    if not evidence.has_process_model():
        plant, region = d.values.get("refinery"), d.values.get("region") or "P3"
        name = d.repo.table("refineries").set_index("refinery_id").site.get(plant, "").title() if plant else ""
        near = f"What if the {name} refinery closes for two weeks?" if name else f"What happens if {REGIONS[region].short} refineries lose 100 kb/d for two weeks?"
        raise CannotAnswer(evidence.NO_MODEL, [near, "What if a hurricane hits the Gulf Coast?"])


#: What each main line of Colonial carries.
LINES = {"1": ("GASOLINE",), "2": ("DISTILLATE", "JET")}
ON_COLONIAL = ("GASOLINE", "DISTILLATE", "JET")


def _colonial(d: Draft) -> None:
    """Colonial Pipeline runs from the Gulf Coast to the East Coast. EIA does not publish its volume. Without a size in the question, its part of the pipeline capacity between the two regions stands for it."""
    r = d.r
    d.put("change", "receipts")
    d.put("origin", "P3")
    d.put("region", "P1")
    r.sizes = [s for s in r.sizes if s.unit != "%" or s.value < 100]                # "shut" does not mean that every barrel between the regions stops
    line = next(iter(r.names.get("line", [])), None)
    if line in {"3", "4"}:
        raise CannotAnswer(f"Line {line} of Colonial runs from North Carolina to {'New Jersey' if line == '3' else 'Maryland'}, inside the East Coast. BARREL balances the East Coast as one region, so it cannot test that line on its own.",
                           ["What if Colonial goes down for 10 days?", "What if Colonial line 2 goes down for 5 days?"])
    found = None if r.sizes or _pressed_size(d) else _part_of_capacity()
    if found is None:
        d.assume("Colonial Pipeline carries products from the Gulf Coast to the East Coast. EIA does not publish the volume of one pipeline, so this changes the movement between the two regions.")
        d.product(ON_COLONIAL, default="GASOLINE", what="Colonial Pipeline")
        _length(d, "receipts")
        _size(d, "receipts")
        return
    own, whole = found
    share = float(round(100 * own / whole))
    said = PART_OF.get(r.product or "", r.product)
    on_screen = PART_OF.get(d.context.product or "", d.context.product)
    if r.products and said not in ON_COLONIAL:
        raise CannotAnswer(f"Colonial Pipeline carries gasoline, distillate and jet fuel, not {product_text(r.product)}.", ["What if Colonial goes down for 10 days?"])
    carried = (said,) if r.products or d.chosen("product", ON_COLONIAL) else LINES.get(line or "", ON_COLONIAL)
    first = d.chosen("product", ON_COLONIAL) or (on_screen if on_screen in carried else carried[0])
    d.put("product", first, "question" if r.products or line else "choice" if d.chosen("product", ON_COLONIAL) else "default")
    _length(d, "receipts")
    d.put("size", -share, "default")
    d.put("unit", "%")
    d.put("by", "pipeline")
    d.put("same_for", tuple(p for p in carried if p != first), d.origins["product"])
    if line:
        d.assume("Line 1 of Colonial carries gasoline. Line 2 carries diesel, heating oil and jet fuel.")
    d.assume(f"EIA does not publish the volume of one pipeline. Colonial has {own:,.0f} of the {whole:,.0f} kb/d of pipeline capacity from the Gulf Coast to the East Coast, by EIA's figures of 2016 and 2021. So this stops {share:g}% of what moves by pipeline between them. "
             "Products (SE), the former Plantation line, goes on.", "size")
    d.ask("size", "Another size?", SIZE_BUTTONS["kb/d"], required=False)


def _part_of_capacity() -> tuple[float, float] | None:
    """The capacity of Colonial's main lines, and that of every pipeline from the Gulf Coast to the East Coast, in kb/d."""
    try:
        from ..scenario import logistics

        b = logistics.book()
        whole = b.mode("P3", "P1", "pipeline")["published_capacity"]["value_kbd"]
        own = next(x["value"] for x in b.systems["colonial"]["capacity"] if x["segment"] == "Lines 1 and 2 together" and x["unit"] == "kb/d")
    except (ImportError, KeyError, StopIteration, TypeError, OSError):              # without the figures, the reader gives the size
        return None
    return (float(own), float(whole)) if 0 < own <= whole else None


def _one_company(d: Draft) -> None:
    """"What if Motiva loses its hydrocracker": the refinery of that company that has the unit. A size in kb/d counts for the region."""
    r = d.r
    company = next(iter(r.names.get("company", [])), None)
    if company is None or r.names.get("refinery") or any(s.unit == "kb/d" for s in r.sizes) or r.measures or not (r.units or r.has("refinery", "outage", "stop") or r.direction == "down"):
        return
    from ..refining import directory

    unit = next((u for u in r.units if u != "CDU"), None)
    near = {L.padd_of(x) for x in r.regions} - {"US"}
    sites = [s for s in directory.sites(d.repo).values() if s.parent == company and s.open and (not near or s.padd in near) and (unit is None or s.units.get(unit))]
    if not sites:
        from .tools_refining import UNIT_TEXT

        raise CannotAnswer(f"EIA lists no {UNIT_TEXT.get(unit, 'refinery') if unit else 'open refinery'} of {company}{' in that region' if near else ''}.", [f"Which refineries does {company.split()[0]} own?", "What if the Baytown refinery closes for a month?"])
    r.names["refinery"] = [s.id for s in sites]                                     # largest first
    r.names["site"] = r.names["refinery"]
    r.cues.add("refinery")


def _of_one_country(d: Draft, size: Any, kind: str) -> Any:
    """"What if Canada stops sending gasoline", "what if Mexico stops buying it": the volume that EIA last reported, or a part of it. The engine changes the trade of a region, so the size has to say how much of it this is."""
    region, product = d.values.get("region"), d.values.get("product")
    if d.missing or not region or not product or size is None or size.unit != "%":
        return size
    total, month, seen = 0.0, None, []
    for country in d.r.countries:
        page = read(d.repo, "flows", "/flows/corridor", product=product, **({"origin": country, "destination": region} if kind == "imports" else {"origin": region, "destination": country}))
        month = pd.Timestamp(page.get("period"))
        if now := page.get("modes[0].volume.value"):
            total += now
            seen.append(country)
    if not total:
        there = listed(d.r.countries)
        raise CannotAnswer(f"EIA reported no {product_text(product)} from {f'{there} into {place_text(region)}' if kind == 'imports' else f'{place_text(region)} to {there}'} in {month:%B %Y}, the latest month, so there is nothing to lose.",
                           [f"Where do {market_text(product, region)} imports come from?" if kind == "imports" else f"Where do {market_text(product, region)} exports go?"])
    d.covers |= set(d.r.countries)
    lost = total * size.value / 100
    d.assume(f"{upper(place_text(region))} {'imported' if kind == 'imports' else 'exported'} {with_unit(total, 'kb/d')} of {product_text(product)} {'from' if kind == 'imports' else 'to'} {listed([x if x[:3] != 'the' else x for x in seen])} in {month:%B %Y}, the latest month. So this takes {'that much' if size.value >= 100 else with_unit(lost, 'kb/d')} away.")
    return replace(size, value=round(lost, 1), unit="kb/d", to=False)


def _change(d: Draft) -> str | None:
    """Which line of the balance the question changes."""
    r = d.r
    if any(x.startswith("spr-release") for x in r.names.get("event", [])) and r.sizes:             # "what if the SPR releases 1 million barrels a day"
        d.assume("The Strategic Petroleum Reserve is on the Gulf Coast. A release adds crude there as more production would, so this raises Gulf Coast production.")
        d.r.products[:], d.r.regions[:] = ["CRUDE"], ["P3"]
        d.r.direction = "up"
        return "production"
    if "warm" in r.shocks:
        raise CannotAnswer("BARREL measures what cold does to demand, but not what warm weather does. You can lower demand instead.", ["What happens if East Coast distillate demand falls by 5%?"])
    for shock, kind in (("hurricane", "hurricane"), ("cold", "cold"), ("transition", "transition")):
        if shock in r.shocks:
            return kind
    if any(u not in {"CDU"} for u in r.units):
        return "unit_outage"
    if "imports" in r.measures or r.has("cargo") and (r.has("delay") or r.sizes):
        return "late_imports" if r.has("delay") else "imports"
    if r.origin and r.destination and r.origin[0] == r.destination[0] == "region" or {"net_receipts", "receipts", "shipments"} & set(r.measures) or (r.has("flow") and r.regions):
        return "receipts"
    for measure, kind in (("exports", "exports"), ("demand", "demand"), ("runs", "runs"), ("utilization", "runs"), ("capacity", "outage"), ("field_production", "production")):
        if measure in r.measures:
            return kind
    fuel = r.products and r.products[0] != "CRUDE" and not (r.has("refinery") or r.units or r.names.get("refinery"))
    if r.has("outage") and fuel and any(s.unit in {"kb/d", "MMbbl"} for s in r.sizes):     # "a loss of 200 kb/d of distillate" is fuel, not crude that a refinery does not run
        return "supply"
    if r.has("refinery", "outage") or r.units or r.names.get("site") and (r.has("stop") or r.direction == "down" and not r.measures):
        return "outage"
    if "production" in r.measures:
        return "production"
    if r.countries and (r.has("stop") or r.direction or r.sizes):                                   # "what if Canadian crude stops", "what if Mexico stops buying"
        return "exports" if r.has("buyer") else "imports"
    return "supply" if "supply" in r.measures or r.has("replace") and r.sizes else None             # "to cover a 100 kb/d loss"


def _plant(d: Draft) -> None:
    """One refinery by name, such as Baytown. A size in kb/d says more than a name, so then only the region counts."""
    named, table = d.r.names.get("refinery", []), d.repo.table("refineries").set_index("refinery_id")
    if d.r.regions and not d.r.has("refinery") and not d.r.names.get("site"):                          # "Houston" on its own means the Gulf Coast
        return
    if any(s.unit == "kb/d" for s in d.r.sizes) or d.choices.get("size"):
        d.put("region", table.padd[named[0]])
        return
    picked = d.chosen("refinery", named) or (named[0] if len(named) == 1 else None)
    if picked is None:
        d.ask("refinery", "Which refinery?", [(i, table.name[i]) for i in named[:8]])
        return
    d.put("refinery", picked, "choice" if d.choices.get("refinery") == picked else "question")
    d.put("region", table.padd[picked])


def _place_and_product(d: Draft, kind: str) -> None:
    r = d.r
    if kind in {"outage", "runs", "unit_outage"} and r.names.get("refinery"):
        _plant(d)
    if "refinery" not in d.values and (r.regions or any(s.unit == "kb/d" for s in r.sizes)):
        d.put("refinery", None)                                         # a new place or size ends the outage at one plant
    usual = {"hurricane": "P3", "cold": "P1", "outage": "P3", "unit_outage": "P3", "runs": "P3"}.get(kind)
    ends = [end for end in (r.origin, r.destination) if end and end[0] == "region"]
    if kind == "receipts" and len(ends) == 2 and not d.chosen("region", tuple(PADDS)):
        origin, destination = L.padd_of(r.origin[1]), L.padd_of(r.destination[1])
        if origin in PADDS and destination in PADDS and origin != destination:
            d.put("origin", origin)
            d.put("region", destination)
    sender = next(iter(r.names.get("sender", [])), None)
    if sender and not r.regions and "region" not in d.values and not d.chosen("region", tuple(PADDS)) and L.padd_of(d.context.region or "US") in {sender, "US"}:       # the region on screen cannot send barrels to itself
        d.ask("region", "Which region loses the barrels?", [(p, upper(place_text(p).removeprefix("the "))) for p in PADDS if p != sender])
    elif "region" not in d.values and kind == "exports" and r.countries and set(r.regions) <= {"US"} and not d.chosen("region", tuple(PADDS)):
        d.put("region", "P3", "default")
        d.assume("The question did not say where the barrels leave from, so this uses the Gulf Coast, which ships most US exports.")
    elif "region" not in d.values:
        said = r.regions[0] if r.regions else None
        if said == "US" and not d.chosen("region", tuple(PADDS)):
            d.ask("region", "Scenarios change one region at a time. Which one?", [(p, upper(place_text(p).removeprefix("the "))) for p in PADDS])
        else:
            d.region(PADDS, default=usual, what="A scenario")
    if kind not in ONE_PRODUCT:
        if r.product in CORE_PRODUCTS or PART_OF.get(r.product or "") in CORE_PRODUCTS:
            d.put("product", r.product if r.product in CORE_PRODUCTS else PART_OF[r.product])
        return
    if kind == "production" and "field_production" in r.measures:
        d.put("product", "CRUDE")
        return
    d.product(default="DISTILLATE", what="A scenario")


def _length(d: Draft, kind: str) -> None:
    """How long the change lasts, how long the recovery takes, and when it starts."""
    r, latest, own, before = d.r, d.repo.latest_period("W").date(), _own(d.repo, kind), d.context.previous
    whole = _whole_month(r, latest, kind)
    usual, alike = own.days if own else DEFAULT_DAYS, OWN.get(before.get("change")) == OWN.get(kind)
    origin: Origin = "default" if alike or "change" not in before else "question"                            # a cut must not take over the length, the recovery or the season of a storm
    if d.choices.get("days", "").isdigit():
        d.put("days", max(1, min(180, int(d.choices["days"]))), "choice")
    elif whole and not (r.days or r.ahead_days):                         # "in January" says when and how long
        d.put("days", whole[1])
        ends = whole[0] + timedelta(days=whole[1] - 1)
        d.assume(f"The question names {whole[0]:%B %Y}, so this lasts from {whole[0].day} to {ends.day} {whole[0]:%B}." if r.period.kind == "month" else f"The question names a season, so this lasts from {day(whole[0])} to {day(ends)}.")
    elif d.values.get("lasts"):
        d.put("days", LASTS, "default")
        d.assume(f"The question asks how long stocks would last, so the change goes on for {LASTS} days, the longest that a scenario can take.", "days")
    elif r.days or r.ahead_days:
        days = r.days or r.ahead_days
        d.put("days", max(1, min(180, days)))
        if days > 180:
            d.assume("A shock can last up to 180 days, so this uses 180.")
    elif before.get("days") and alike:
        d.put("days", before["days"], "previous")
    else:
        d.put("days", usual, origin)
        d.assume(f"The question did not say how long, so this lasts {usual} days.", "days")
        d.ask("days", "Another length?", [(str(n), f"{n} days") for n in (7, 14, 30, 60) if n != usual][:3], required=False)
    if own and own.recovery_days or before.get("recovery_days"):
        d.put("recovery_days", own.recovery_days if own else 0, origin)
    p = None if r.period and r.period.kind == "season" and r.period.start <= latest and not whole else r.period          # a season that has begun does not mean the next one
    if p is None:
        if own and r.has("now"):                                         # "a hurricane now" does not wait for the season
            d.assume("The question says now, so this starts two weeks after the latest stocks.", "start")
        elif own:
            d.put("start", own.start, origin)
            d.assume(f"The question did not say when, so this starts on {day(own.start)}, in the usual season.", "start")
        elif before.get("start") and not alike:
            d.put("start", None)
        return
    start = whole[0] if whole else p.start
    if start <= latest and (latest - start).days <= 366:                # "in January" means the next one
        start = (pd.Timestamp(start) + pd.DateOffset(years=1)).date()
    if latest < start <= latest + timedelta(days=LONGEST - 60):
        d.put("start", start)
    else:
        d.assume(f"A scenario starts from the latest stocks, so it cannot start on {day(p.start)}. This one starts two weeks after them.")


def _whole_month(r: Any, latest: date, kind: str) -> tuple[date, int] | None:
    """The first day and the length of a month ahead that a question names, for a change that goes on day by day. A storm and an outage have lengths of their own."""
    p = r.period
    if p is None or not (p.kind == "month" or p.kind == "season" and kind != "cold") or kind not in {"receipts", "imports", "exports", "demand", "production", "supply", "cold"}:
        return None
    ahead = coming(p, latest)
    first = max(ahead.start, latest + timedelta(days=1))
    return (first, min(180, (ahead.end - first).days + 1)) if ahead.end > latest and (ahead.end - first).days >= 6 else None


def _coldest(repo: Repo, region: str, month: int) -> tuple[float, int] | None:
    """How much colder than normal the coldest month of that name was since 2010, in degrees Fahrenheit, and its year."""
    from ..scenario import evidence

    table = evidence._degree_days(repo)
    if table is None:
        return None
    days = table[(table["region"] == region) & (table["period"] >= "2010-01-01")].set_index("period").sort_index()
    each = (days["hdd"] - days["hdd_normal"]).resample("ME").agg(["mean", "count"])
    each = each[(each["count"] >= 25) & (each.index.month == month)]["mean"]
    return (round(float(each.max()), 1), int(each.idxmax().year)) if len(each) and each.max() >= 1 else None


def _to_a_level(d: Draft, kind: str, size: Any) -> Any:
    """"Runs fall to 80%" names the new level. The scenario needs the change, so this takes the latest figure away from it and says so."""
    from .tracks import find

    region, product = d.values.get("region"), d.values.get("product") or "DISTILLATE"
    if d.missing or region is None:
        return size
    if size.unit == "%" and kind in {"runs", "outage"}:
        runs = d.repo.get(f"W.utilization.CRUDE.{region}")
        gap = size.value - float(runs.iloc[-1])
        d.assume(f"{region_text(region)} refineries ran at {runs.iloc[-1]:.1f}% of capacity in the week ending {day(runs.index[-1])}. So a move to {size.value:g}% is {abs(gap):.1f} points {'less' if gap < 0 else 'more'}.")
        d.put("change", "runs")
        return replace(size, value=round(gap, 1), unit="points", to=False)
    if size.unit == "%":
        d.assume(f"A move to {size.value:g}% is read as {size.value:g}% of the level now, so {abs(size.value - 100):g}% {'less' if size.value < 100 else 'more'}.")
        return replace(size, value=size.value - 100, to=False)
    if size.unit != "kb/d" or kind not in {"receipts", "imports", "exports", "demand", "production", "runs"}:
        return size
    if kind == "receipts" and d.values.get("origin"):
        page = read(d.repo, "flows", "/flows/corridor", product=product, origin=d.values["origin"], destination=region)
        now, month = page.get("modes[0].volume.value"), pd.Timestamp(page.get("period"))
        name = f"{upper(product_text(product))} from {place_text(d.values['origin'])} to {place_text(region)}"
    else:
        t = find(d.repo, "CRUDE" if kind == "runs" else product, region, {"receipts": "net_receipts"}.get(kind, kind), "M")
        now, month, name = float(t.values.iloc[-1]), t.last, upper(t.name)
    if now is None:
        return size
    d.assume(f"{name} came to {with_unit(now, 'kb/d')} in {month:%B %Y}, the latest month. So a move to {with_unit(size.value, 'kb/d')} is {with_unit(abs(size.value - now), 'kb/d')} {'less' if size.value < now else 'more'}.")
    return replace(size, value=round(size.value - now, 1), to=False)


SIZE_BUTTONS = {"kb/d": [(f"{n} kb/d", f"{n} kb/d") for n in (50, 100, 200)], "%": [(f"{n}%", f"{n}%") for n in (5, 10, 20)], "points": [(f"{n} points", f"{n} points") for n in (5, 10, 20)]}
#: The unit in which a question without a size is asked for one.
ASK_IN = {"demand": "%", "runs": "points"}


def _size(d: Draft, kind: str) -> None:
    r = d.r
    if kind in {"hurricane", "transition"}:
        if r.sizes:
            d.assume("BARREL uses its own sizes for each part of a " + ("storm" if kind == "hurricane" else "change of grade") + ". You can change them on the scenarios screen.")
        return
    less = r.direction == "down" or r.has("stop", "outage") or "outage" in r.cues
    more = r.direction == "up"
    sign = -1.0 if kind in {"receipts", "imports", "outage", "runs", "unit_outage"} and not more else 1.0 if kind in {"exports", "demand", "cold", "late_imports"} and not less else -1.0 if less or not more else 1.0
    pressed = _pressed_size(d)
    if kind == "cold":
        degrees = next((s.value for s in r.sizes if s.unit == "degrees"), None)
        month = _whole_month(r, d.repo.latest_period("W").date(), kind)
        coldest = _coldest(d.repo, d.values.get("region") or "P1", month[0].month) if month and not degrees else None
        d.put("size", degrees or (coldest[0] if coldest else 10.0), "question" if degrees else "default")
        d.put("unit", "degrees")
        if coldest:                                                     # ten degrees for ten days is a cold snap. No whole month was that cold
            d.assume(f"The question did not say how cold, so this repeats the coldest {month[0]:%B} since 2010 there: {coldest[0]:g} °F colder than normal on average, in {coldest[1]}.")
        elif not degrees:
            d.assume("The question did not say how cold, so this is 10 °F colder than normal.")
        return
    if kind == "late_imports":
        late = r.days if r.days else 10
        d.put("size", float(late), "question" if r.days else "default")
        d.put("unit", "days")
        d.put("days", DEFAULT_DAYS, "default")
        d.assume(f"This makes every cargo due in 14 days arrive {late} days late.")
        return
    if d.values.get("refinery") or kind in {"outage", "unit_outage"} and d.missing:
        share = next((s.value for s in r.sizes if s.unit == "%"), None)
        d.put("size", -min(100.0, share or 100.0), "question" if share else "default")
        d.put("unit", "%")
        if kind == "runs":
            d.put("change", "outage")
        if share is None and kind == "outage":
            d.assume("The question did not say how much of the plant stops, so all of it does.")
        return
    if kind == "unit_outage":
        size = next((s.value for s in r.sizes if s.unit == "kb/d"), None)
        d.put("size", -(size or 200.0), "question" if size else "default")
        if not size:
            d.assume("The question did not name a plant, so this is a unit at a plant that runs 200 kb/d of crude.")
        return
    size = pressed or r.size
    if kind in {"imports", "exports"} and r.countries:
        size = _of_one_country(d, size, kind)
    before = d.context.previous if d.context.previous_tool in {"run_scenario", "replacement"} else {}
    again = before.get("change") == kind and before.get("size") is not None
    if again and size is not None and not (less or more or r.measures):         # "and at 200 kb/d?" changes the size of the same fall or rise
        size, sign = replace(size, to=False), -1.0 if before["size"] < 0 else 1.0
    if size is None:
        if again:
            d.put("size", before["size"], "previous")
            d.put("unit", before.get("unit", "kb/d"), "previous")
            return
        unit = ASK_IN.get(kind, "kb/d")
        d.ask("size", f"How much {'more' if sign > 0 else 'less'}?", SIZE_BUTTONS[unit])
        return
    if size.to:
        size = _to_a_level(d, kind, size)
        if not size.to:
            sign, kind = (-1.0 if size.value < 0 else 1.0), d.values["change"]
    elif not (less or more or again):
        d.assume(f"The question did not say more or less, so this uses {'more' if sign > 0 else 'less'}.", "size")
    value, unit = size.value, size.unit
    if unit == "":
        unit = ASK_IN.get(kind, "kb/d")
        d.assume(f"The question gave no unit, so this is read as {'percent' if unit == '%' else 'percentage points' if unit == 'points' else 'thousand barrels a day (kb/d)'}.")
    if unit == "MMbbl":
        value, unit = value * 1000 / d.values["days"], "kb/d"
        d.assume(f"The volume is spread evenly over {d.values['days']} days.")
    if unit == "%" and kind in {"outage", "runs"}:
        d.assume("A share of refinery runs is read as the same number of points of utilization.")
        d.put("change", "runs")
        unit = "points"
    if unit == "points" and kind == "outage":
        d.put("change", "runs")
    if unit not in {"kb/d", "%", "points"}:
        raise CannotAnswer("That size does not fit this change. Give it in thousand barrels a day (kb/d) or as a percentage.", ["What happens if East Coast receipts fall by 100 kb/d?"])
    d.put("size", sign * abs(value), "choice" if pressed else "question")
    d.put("unit", unit)


def _pressed_size(d: Draft) -> Any:
    from .reader import Size

    for unit, buttons in SIZE_BUTTONS.items():
        if d.choices.get("size") in [b[0] for b in buttons]:
            return Size(float(d.choices["size"].split()[0].rstrip("%")), unit)
    return None


# ---------------------------------------------------------------------------
# Running it
# ---------------------------------------------------------------------------
def each_fuel(x: ChangeInputs) -> tuple[ChangeInputs, ...]:
    """The change, and the same change for the other products that it names."""
    return (x, *(x.model_copy(update={"product": p, "same_for": ()}) for p in x.same_for))


def changes(q: ScenarioInputs) -> tuple[ChangeInputs, ...]:
    return tuple(one for x in (q, *q.also) for one in each_fuel(x))


def shock_of(repo: Repo, q: ChangeInputs) -> dict[str, Any]:
    """The shock in the engine's own terms."""
    from .tools_refining import UNIT_TEXT

    size, more = abs(q.size or 0.0), (q.size or 0) > 0
    plant = {"refinery_id": q.refinery, "label": f"{repo.table('refineries').set_index('refinery_id').name[q.refinery]}, {UNIT_TEXT.get(q.process_unit or 'FCC', q.process_unit) + ' ' if q.change == 'unit_outage' else ''}outage"[:80]} if q.refinery else None
    timing = {"days": q.days, **({"start": q.start.isoformat()} if q.start else {}), **({"recovery": "gradual", "recovery_days": q.recovery_days} if q.recovery_days else {})}
    product = q.product or "DISTILLATE"
    supply = lambda line: dict(type="supply_change", region=q.region, product=product, size=q.size, unit=q.unit, line=line)
    shock = {
        "receipts": lambda: supply("receipts") if more else dict(type="corridor_cut", destination=q.region, origin=q.origin or "ANY", product=product, size=size, unit=q.unit, **({"mode": q.by} if q.by else {})),
        "imports": lambda: supply("imports") if more else dict(type="import_cut", region=q.region, product=product, size=size, unit=q.unit),
        "late_imports": lambda: dict(type="import_delay", region=q.region, product=product, delay_days=int(size)),
        "exports": lambda: dict(type="export_change", region=q.region, product=product, size=q.size, unit=q.unit),
        "demand": lambda: dict(type="demand_change", region=q.region, product=product, size=q.size, unit=q.unit),
        "production": lambda: supply("production"), "supply": lambda: supply("all"),
        "outage": lambda: dict(type="refinery_outage", region=q.region, **({**plant, "share_pct": size} if plant else {"capacity_kbd": size})),
        "runs": lambda: dict(type="utilization_cut", region=q.region, points=size) if q.unit == "points" else dict(type="refinery_outage", region=q.region, capacity_kbd=size),
        "unit_outage": lambda: dict(type="unit_outage", region=q.region, unit=q.process_unit or "FCC", **(plant or {"capacity_kbd": size})),
        "hurricane": lambda: dict(type="hurricane", region=q.region), "transition": lambda: dict(type="spec_transition", region=q.region),
        "cold": lambda: dict(type="cold_snap", region=q.region, product=product if product == "JET" else "DISTILLATE", degrees=size),
    }[q.change]()
    if more and q.change in {"outage", "runs", "unit_outage"}:
        raise CannotAnswer("BARREL can run less refining in a scenario, but not more. A higher run rate appears as a response to a shortage.", ["What happens if Gulf Coast refineries lose 300 kb/d for two weeks?"])
    return {**shock, **timing}


def run(repo: Repo, q: ScenarioInputs) -> Page:
    """One run of the scenario engine, with the market's own response and without it."""
    from ..scenario.baseline import MAX_DAYS

    latest = repo.latest_period("W").date()
    end = max(((x.start or latest + timedelta(days=14)) - latest).days + x.days + x.recovery_days for x in changes(q))
    body: dict[str, Any] = {"name": NAME, "horizon_days": max(HORIZON, min(MAX_DAYS, end + 60)), "shocks": [shock_of(repo, x) for x in changes(q)]}
    if q.product:
        body["focus"] = {"region": q.region, "product": q.product}
    if offered(ROUTER, RUN, "POST"):
        return read(repo, ROUTER, RUN, body=body)
    from ..scenario import engine, results, shocks             # the engine works before its endpoint is installed

    return Page(repo, results.build(repo, engine.run(repo, shocks.Scenario.model_validate(body))), links.api(repo, RUN), "POST", body)


def _ready_made(repo: Repo, page: Page) -> tuple[Page, str] | None:
    """The ready-made scenario with exactly these inputs, if there is one. The scenarios screen opens it by its id."""
    if not offered(ROUTER, SHELF):
        return None
    bare = lambda s: ([x.model_dump(mode="json", exclude={"id", "label"}) for x in s.shocks], s.share_loss, s.horizon_days)
    shelf, this = read(repo, ROUTER, SHELF), bare(page.get("scenario"))
    return next(((shelf, t.id) for t in shelf.get("templates") if t.available and not t.compare and bare(t.scenarios[0]) == this), None)


# ---------------------------------------------------------------------------
# What happens
# ---------------------------------------------------------------------------
class _Result:
    """The figures of one region and product in a finished run."""

    def __init__(self, w: Writer, page: Page):
        self.w, self.page = w, page
        self.region, self.product = page.get("focus.region"), page.get("focus.product")
        self.cell = f"cells[region={self.region},product={self.product}]"
        self.path = f"paths[region={self.region},product={self.product}]"
        self.name = f"{market_text(self.product, self.region)} stocks"

    def get(self, field: str) -> Any:
        return self.page.get(f"{self.cell}.{field}")

    def fig(self, label: str, field: str, unit: str = "MMbbl", period: Any = None) -> Shown:
        return self.page.figure(self.w, f"{upper(self.name)}, {label}", f"{self.cell}.{field}", unit, DataClass.SCENARIO, period=period, freq="D")

    def on(self, label: str, line: str, when: str) -> Shown:
        """One day of a stock path."""
        i = list(self.page.get("dates")).index(when)
        return self.page.figure(self.w, f"{upper(self.name)}, {label}", f"{self.path}.{line}[{i}]", "MMbbl", DataClass.SCENARIO, period=when, freq="D")


def what_happens(repo: Repo, q: ScenarioInputs) -> Findings:
    w, page = Writer(repo), run(repo, q)
    r = _Result(w, page)
    words, size, days = _setting(w, page, q, ", for ")
    quiet, when = r.fig("change with no response", "gap_no_response", period=r.get("gap_no_response_date")), r.get("gap_no_response_date")
    setting = f"The scenario: {words}."
    if q.asks:                                                          # the answer before gave the rest of the story
        (_when_back if q.asks == "recovery" else _hit_hardest)(w, page, r)
        w.say(setting)
        _table(w, repo, page)
        _chart(w, r)
        _tail(w, page, q)
        w.suggestions += ["How much replacement supply is required in this scenario?", f"How tight is {market_text(r.product, r.region)}?"]
        return w.done()
    if q.lasts:
        return _how_long(w, repo, page, r, q, setting)
    elif not (q.manages and _on_stocks_alone(w, page, r)) and q.cover:
        _cover_first(w, page, r)
    if is_nil(quiet):
        (w.say if w.headline else w.lead)(f"{upper(r.name)} would stay where they were heading.")
        w.say(setting)
    else:
        (w.say if w.headline else w.lead)(f"{upper(r.name)} would be {quiet.size} {'lower' if quiet.value < 0 else 'higher'} than otherwise by {day(when)}, if {'nobody made up the difference' if quiet.value < 0 else 'nothing else changed'}.")
        w.say(setting)
        if len(changes(q)) == 1 and size is not None and size.figure.unit == "kb/d" and q.change in {"receipts", "imports", "exports", "production", "supply"} and not is_nil(r.get("lost") or 0, "MMbbl"):
            lost = w.work("Barrels lost", "volume", [size, days], "MMbbl", "Thousand barrels a day times days, divided by 1,000", cls=DataClass.SCENARIO)
            w.say(f"The arithmetic is {size.typed} for {days}, which is {lost.size}.")
        level, base = r.on("level with no response", "no_response", when), r.on("baseline", "baseline", when)
        w.say(f"Stocks would be {level} on that day, against {base} in the baseline." if level.figure.text != base.figure.text else f"That is little beside the {base} in the baseline on that day.")
    _others(w, page, q, r)
    if len({x.product for x in changes(q)}) == 1:                       # the engine's sentence adds the volumes of different fuels together
        _cause(w, page)
    if made := _ready_made(repo, page):
        shelf, id = made
        if q.change in OWN:                                             # the name of a storm does not say what it stops
            shelf.quote(w, f"templates[id={id}].about")
        shelf.quote(w, f"templates[id={id}].size")
    _with_responses(w, r)
    if not is_nil(r.get("unmet_no_response"), "MMbbl"):
        w.say(f"With no response, {r.fig('demand that goes unmet with no response', 'unmet_no_response')} of demand would go unmet, because stocks would reach their lowest level on record.")
    cover, before = r.fig("days of cover in the scenario", "cover", "days", r.get("gap_date")), r.fig("days of cover in the baseline", "cover_baseline", "days", r.get("gap_date"))
    if cover.value is not None and before.value is not None and cover.figure.text != before.figure.text and not q.cover:
        w.say(f"With the responses, cover at the widest gap would be {cover.bare} days instead of {before}.")
    _table(w, repo, page)
    _chart(w, r)
    _tail(w, page, q)
    w.suggestions += ["How much replacement supply is required in this scenario?", f"How tight is {market_text(r.product, r.region)}?"]
    return w.done()


def _when_back(w: Writer, page: Page, r: _Result) -> None:
    """When stocks return to where they were heading, for "how long until stocks are back"."""
    last, back = str(list(page.get("dates"))[-1]), r.get("recovery_date")
    if back:
        w.lead(f"With the responses that BARREL assumes, {r.name} would be back at the baseline by {day(back)}.")
        return
    level, base = r.on("level with the market's responses", "scenario", last), r.on("baseline", "baseline", last)
    gap = w.work(f"{upper(r.name)}, gap at the end", "difference", [level, base], "MMbbl", "Scenario minus baseline on the last day", cls=DataClass.SCENARIO)
    w.lead(f"Not before the scenario ends on {day(last)}: even with the responses that BARREL assumes, {r.name} would then still be {gap.size} {'below' if (gap.value or 0) < 0 else 'above'} the baseline.")


def _hit_hardest(w: Writer, page: Page, _: _Result) -> None:
    """The markets that lose most, for "which region is hit hardest"."""
    found = sorted((c for c in page.get("cells") if _of(c, "region") != "US" and (_of(c, "gap_no_response") or 0) < 0 and not is_nil(_of(c, "gap_no_response"), "MMbbl")), key=lambda c: _of(c, "gap_no_response"))
    if not found:
        w.lead("No region would end up with less than it had without the change.")
        return
    name = lambda c: market_text(_of(c, "product"), _of(c, "region"))
    size = lambda c: page.figure(w, f"{upper(name(c))} stocks, change with no response", f"cells[region={_of(c, 'region')},product={_of(c, 'product')}].gap_no_response", "MMbbl", DataClass.SCENARIO, period=_of(c, "gap_no_response_date"), freq="D").size
    first, others = found[0], [f"{name(c)} ({size(c)})" for c in found[1:4]]
    w.lead(f"{upper(name(first))} is hit hardest: stocks would be {size(first)} lower than otherwise by {day(_of(first, 'gap_no_response_date'))}, if nobody made up the difference.")
    if others:
        w.say(f"Next {'come' if len(others) > 1 else 'comes'} {listed(others)}.")


def _cover_first(w: Writer, page: Page, r: _Result) -> bool:
    """Days of cover at the widest gap, for a question that asks how long stocks would last."""
    when = r.get("gap_date")
    cover, before = r.fig("days of cover in the scenario", "cover", "days", when), r.fig("days of cover in the baseline", "cover_baseline", "days", when)
    if cover.value is None or before.value is None:
        return False
    w.lead(f"{upper(r.name)} would cover {cover} of demand at the widest gap, on {day(when)}, {f'instead of {before}' if cover.figure.text != before.figure.text else 'the same as'} without the change. That counts the responses that BARREL assumes.")
    return True


def _floor(w: Writer, page: Page, r: _Result) -> tuple[Shown, int, int | None]:
    """The lowest level on record, the first day of the change, and the first day on which stocks stand at that level if nobody makes up the difference."""
    floor = page.figure(w, f"{upper(r.name)}, lowest level on record", f"assumptions[id=floor.{r.region}.{r.product}].central", "MMbbl", DataClass.DERIVED)
    dates, levels = [str(x) for x in page.get("dates")], page.get(f"{r.path}.no_response")
    start = dates.index(min(str(_of(x, "start")) for x in page.get("shocks")))
    return floor, start, next((i for i in range(start, len(dates)) if levels[i] <= (floor.value or 0) + 0.005), None)


LEAST = "The lowest level on record stands in for the least that tanks need, which is not public. Some of the oil below it can never leave the tanks and the pipelines."


def _how_long(w: Writer, repo: Repo, page: Page, r: _Result, q: ScenarioInputs, setting: str) -> Findings:
    """How long stocks last: up to the day on which they stand at the lowest level on record. The totals of the long scenario behind it would only distract."""
    floor, start, dry = _floor(w, page, r)
    dates = [str(x) for x in page.get("dates")]
    if dry is None:
        w.lead(f"{upper(r.name)} would not fall to the lowest level on record, {floor}, before the scenario ends on {day(dates[-1])}, even if nobody made up the difference.")
        w.say(setting)
    else:
        last = w.given("Days until the lowest level on record", dry - start + 1, "days", f"The days from {day(dates[start])}, when the change starts, to {day(dates[dry])}")
        w.lead(f"{upper(r.name)} would last {last}: if nobody made up the difference from {day(dates[start])}, they would reach the lowest level on record, {floor}, on {day(dates[dry])}.")
        w.say(setting)
        w.say(f"In the baseline, stocks would be {r.on('baseline', 'baseline', dates[dry])} on that day.")
    if dry is not None:
        with_help = page.get(f"{r.path}.scenario")
        low = min(range(start, len(dates)), key=lambda i: with_help[i])
        level = r.on("lowest level with the market's responses", "scenario", dates[low])
        helped = next((i for i in range(start, len(dates)) if with_help[i] <= (floor.value or 0) + 0.005), None)
        w.say(f"If the market responds the way BARREL assumes, the lowest level would be {level}, on {day(dates[low])}." if helped is None else
              f"With the responses that BARREL assumes, stocks would reach that level on {day(dates[helped])}.")
    _table(w, repo, page)
    _chart(w, r)
    _tail(w, page, q)
    w.limits.append(LEAST)
    w.suggestions += [f"How tight is {market_text(r.product, r.region)}?", f"How much {product_text(r.product)} supply can {place_text(r.region)} lose before stocks hit a record low?"]
    return w.done()


def _on_stocks_alone(w: Writer, page: Page, r: _Result) -> bool:
    """Whether stocks can cover the change while it lasts, for "could the East Coast manage without it"."""
    floor, start, dry = _floor(w, page, r)
    dates = [str(x) for x in page.get("dates")]
    end = dates.index(max(str(_of(x, "recovered")) for x in page.get("shocks")))
    w.limits.append(LEAST)
    if dry is not None and dry <= end:
        w.lead(f"Not on stocks alone: {r.name} would reach the lowest level on record, {floor}, on {day(dates[dry])}, before the change ends on {day(dates[end])}.")
        return True
    w.lead(f"Yes, on stocks alone: {r.name} would stand at {r.on('level when the change ends', 'no_response', dates[end])} on {day(dates[end])}, the last day, above the lowest level on record, {floor}.")
    if dry is not None:
        w.say(f"If nobody ever made up the lost barrels, they would reach that level on {day(dates[dry])}.")
    return True


def _setting(w: Writer, page: Page, q: ScenarioInputs, joined: str) -> tuple[str, Shown | None, Shown]:
    """Every change with its length in words, and the size and the length of the first one."""
    stops, said, first, i, alone = [], [], None, 0, len(changes(q)) == 1
    for change in (q, *q.also):
        fuels = each_fuel(change)
        size, length = _set_size(w, page, change, i), page.figure(w, "Length of the shock", f"scenario.shocks[{i}].days", "days", DataClass.SCENARIO)
        first = first or (size, length)
        if change.by and change.origin and size is not None:            # one sentence for every fuel in the pipeline
            stops.append(f"{size.typed} of the {listed([product_text(x.product) for x in fuels])} that moves by {change.by} from {place_text(change.origin)} to {place_text(change.region)} stops for {length}")
        else:
            said += [f"{_label(page, _set_size(w, page, x, i + n) if n else size, i + n)}{joined if alone else ' for '}{length}" for n, x in enumerate(fuels)]
        i += len(fuels)
    rest = " and ".join(said) if len(said) < 3 else listed(said)
    return " and ".join(stops) + (f", with {rest}" if stops and rest else rest), *first


def _label(page: Page, size: Shown | None, i: int = 0) -> str:
    """The engine's own name for the shock, such as "East Coast distillate receipts 100 kb/d lower", with a reference behind the size."""
    from ..scenario.shocks import show

    text = page.get(f"shocks[{i}].label").rstrip(".")
    if size is None:
        return text
    if size.figure.source.field.endswith("share_pct"):                  # one plant by name, and part of it stops
        return f"{text}, {size.typed} of the plant"
    number, unit = show(abs(size.value)), size.figure.unit
    if unit == "degrees":
        return text.replace(f"{number}°F", f"{size.bare}°F", 1)
    return text.replace(f"{number}{'%' if unit == '%' else f' {unit}'}", size.typed, 1)


def _set_size(w: Writer, page: Page, q: ChangeInputs, i: int = 0) -> Shown | None:
    """The size that the question set, as the engine received it."""
    field, unit = {"outage": ("capacity_kbd", "kb/d"), "runs": ("points", "points") if q.unit == "points" else ("capacity_kbd", "kb/d"), "unit_outage": ("capacity_kbd", "kb/d"), "cold": ("degrees", "degrees"),
                   "late_imports": ("delay_days", "days")}.get(q.change, ("size", q.unit))
    if q.refinery:
        field, unit = "share_pct", "%"
    if q.change in {"hurricane", "transition"} or q.refinery and (q.change == "unit_outage" or q.size == -100):
        return None
    return page.figure(w, "Size of the shock", f"scenario.shocks[{i}].{field}", unit, DataClass.SCENARIO)


def _others(w: Writer, page: Page, q: ScenarioInputs, r: _Result) -> None:
    """The other products that the same change takes away, such as gasoline and jet fuel when Colonial stops."""
    said = []
    for x in changes(q)[1:]:
        if x.region == q.region and x.product and x.product != q.product and x.change == q.change:
            cell = f"cells[region={x.region},product={x.product}]"
            gap = page.figure(w, f"{upper(market_text(x.product, x.region))} stocks, change with no response", f"{cell}.gap_no_response", "MMbbl", DataClass.SCENARIO, period=page.get(f"{cell}.gap_no_response_date"), freq="D")
            if not is_nil(gap):
                said.append(f"{product_text(x.product)} stocks {gap.size} {'lower' if gap.value < 0 else 'higher'}")
    if said:
        w.say(f"The same change leaves {region_text(q.region)} {listed(said)}.")


def _cause(w: Writer, page: Page) -> None:
    """The engine's sentence about what the shock takes away, such as what an outage means for each product."""
    text = page.get("sentences")
    if text and not text[0].startswith(("With no response", "This run assumes", "From ", "Stocks are", "The 80% band")):
        page.quote(w, "sentences[0]")


def _with_responses(w: Writer, r: _Result) -> None:
    gap, page = r.fig("change with the market's response", "gap", period=r.get("gap_date")), r.page
    working = [x for x in page.get("responses") if _of(x, "enabled") and (_of(x, "volume") or 0) > 0.005 and (_of(x, "region"), _of(x, "product")) == (r.region, r.product)]
    if not working or is_nil(gap):
        return
    top = sorted(working, key=lambda x: -_of(x, "volume"))[:2]
    names = listed([_of(x, "label")[0].lower() + _of(x, "label")[1:].split(", for ")[0] for x in top])          # "Higher runs, for distillate": the comma would break the list
    back = r.get("recovery_date")
    w.say(f"If the market responds the way BARREL assumes, the gap would reach {gap.size} on {day(r.get('gap_date'))}" + (f", and close by {day(back)}." if back else ", and it would still be open when the scenario ends.")
          + f" The largest {'responses are' if len(top) > 1 else 'response is'} {names}.")
    low, high = r.fig("low end of the 80% band for the gap", "gap_low", period=r.get("gap_date")), r.fig("high end of the 80% band for the gap", "gap_high", period=r.get("gap_date"))
    if low.value is not None and high.value is not None and not is_nil(high.value - low.value, "MMbbl"):
        near, far = sorted((low, high), key=lambda x: abs(x.value))
        w.say(f"The 80% band for that gap runs from {near.size} to {far.size}.")


def _of(x: Any, name: str) -> Any:
    return x.get(name) if isinstance(x, dict) else getattr(x, name)


def _table(w: Writer, repo: Repo, page: Page) -> None:
    """Every region and product that the scenario changes, largest gap first."""
    cells = [c for c in page.get("cells") if _of(c, "changed") and _of(c, "region") != "US" and not is_nil(_of(c, "gap_no_response"), "MMbbl")]
    cells.sort(key=lambda c: -abs(_of(c, "gap_no_response")))
    columns = [AssistantColumn(id="market", label="Market", kind="text"), AssistantColumn(id="quiet", label="Largest gap, no response", unit="MMbbl", kind="change"), AssistantColumn(id="gap", label="Largest gap, with responses", unit="MMbbl", kind="change"),
               AssistantColumn(id="date", label="On", kind="date"), AssistantColumn(id="baseline", label="Baseline that day", unit="MMbbl"), AssistantColumn(id="level", label="Scenario that day", unit="MMbbl"),
               AssistantColumn(id="back", label="Back at baseline", kind="date")]
    rows = []
    for c in cells[:8]:
        region, product = _of(c, "region"), _of(c, "product")
        num = lambda f, c=c, at=f"cells[region={region},product={product}]": AssistantCell(value=_of(c, f), data_class=DataClass.SCENARIO, field=f"{at}.{f}")
        rows.append(AssistantRow(id=f"{region}.{product}", cells=[AssistantCell(text=upper(market_text(product, region))), num("gap_no_response"), num("gap"), AssistantCell(text=_of(c, "gap_date")), num("gap_baseline"), num("gap_level"),
                                                 AssistantCell(text=_of(c, "recovery_date"))]))
    if rows:
        w.table = AssistantTable(title="What the scenario changes", columns=columns, rows=rows, source=page.source(), note="Gaps are measured from the baseline: where stocks were heading without the shock.")


def _chart(w: Writer, r: _Result) -> None:
    page, path, dates = r.page, r.page.get(r.path), [str(x) for x in r.page.get("dates")]
    line = lambda id, name, cls: dict(id=id, name=name, unit="MMbbl", data_class=cls, dates=dates, values=_of(path, id))
    w.charts.append(AssistantLineChart(title=upper(r.name), unit="MMbbl", source=page.source(r.path), lines=[                                                                         # type: ignore[list-item]
        line("baseline", "Baseline", DataClass.FORECAST), line("no_response", "Scenario, no response", DataClass.SCENARIO), line("scenario", "Scenario, with responses", DataClass.SCENARIO)],
        bands=[AssistantBand(id="normal", name="Five-year range", dates=dates, low=_of(path, "normal_low"), high=_of(path, "normal_high"))]))


def _tail(w: Writer, page: Page, q: ScenarioInputs) -> None:
    times = [_time(x) for x in page.get("shocks")]
    if len(times) == 1:
        w.assumptions.append(f"The shock runs {times[0]}")
    elif len(set(times)) == 1:
        w.assumptions.append(f"{'Both' if len(times) == 2 else 'All'} changes run {times[0].replace('then stops', 'then stop')}")
    else:
        w.assumptions += [f"{_label(page, None, i)}: this change runs {time}" for i, time in enumerate(times)]
    for x in changes(q):
        if x.change == "receipts" and (x.size or 0) < 0:
            w.assumptions.append(f"The barrels stay where they would have come from: {place_text(x.origin) if x.origin else 'every region that ships to ' + place_text(x.region) + ', in proportion to what it sends'}.")
        if x.change in {"receipts", "imports", "production", "supply"} and (x.size or 0) > 0:
            w.assumptions.append(_extra_barrels(page, x))
        if x.change in {"outage", "runs"}:
            w.assumptions.append("Lost crude runs are turned into lost products with the yields that EIA reports for the region.")
    w.assumptions.append("The baseline follows BARREL's weekly forecast, then the usual change for the season.")
    w.limits += [x for x in page.get("warnings")][:2] + list(page.get("limits"))[:2]
    if not offered(ROUTER, RUN, "POST"):
        w.limits.append("The scenarios screen is not installed here, so the figures in this answer do not open one by one.")
    made = _ready_made(w.repo, page)
    plant = q.refinery if q.change == "outage" and not made else None                       # the screen then opens an outage of this refinery
    w.link("Scenarios", "scenarios", product=q.product or page.get("focus.product"), region=q.region, scenario=made and made[1], params={links.OUTAGE: plant or ""})


def _extra_barrels(page: Page, x: ChangeInputs) -> str:
    """Where a rise in supply comes from. Receipts leave the stocks of the regions that send them, and the answer names those."""
    if x.change in {"imports", "production"}:
        return "The extra barrels are not taken from another region."
    there = place_text(x.region)
    routes = [c for c in page.get("corridors") if (_of(c, "destination"), _of(c, "product")) == (x.region, x.product) and (_of(c, "by_shock") or 0) > 0]
    senders = listed([place_text(_of(c, "origin")) for c in sorted(routes, key=lambda c: -_of(c, "by_shock"))]) or f"every region that ships to {there}"
    if x.change == "supply":
        whole = "The extra barrels are spread over production, imports and receipts from other regions, in proportion to their usual size."
        return f"{whole} The receipts come out of the stocks of {senders}." if routes else whole.replace(", imports and receipts from other regions", " and imports")
    share = f", in proportion to what each of them sends to {there}" if len(routes) > 1 else ""
    alone = f" BARREL cannot raise the movement from {place_text(x.origin)} on its own." if x.origin and share else ""
    return f"The extra barrels come out of the stocks of {senders}{share}.{alone}"


def _time(shock: Any) -> str:
    """When a shock is at full size, and how it ends."""
    end, back = _of(shock, "end"), _of(shock, "recovered")
    return f"from {day(_of(shock, 'start'))} to {day(end)}" + (" and then stops at once." if back == end else f" at full size. The recovery ends on {day(back)}.")


# ---------------------------------------------------------------------------
# What it takes to replace the barrels
# ---------------------------------------------------------------------------
def fill_replacement(d: Draft) -> None:
    """Uses the change in the question, the scenario just run, or the example above, in that order."""
    before = d.context.previous if d.context.previous_tool in {"run_scenario", "replacement"} else None
    lines = [m for m in d.r.measures if m not in {"supply", "stocks"}]            # "replacement supply" is what is asked for, not what changes
    named = _change(d) if (lines or d.r.shocks or d.r.units or d.r.sizes or d.r.has("outage", "refinery")) else None
    if named or d.choices.get("change"):
        fill_scenario(d)
        if sender := next(iter(d.r.names.get("sender", [])), None):
            d.covers.add(sender)
            d.assume(f"The question names {place_text(sender)} as the region that sends the barrels, so this looks at a loss elsewhere.")
        return
    for name, value in (before or EXAMPLE).items():
        if value is not None and name != "asks":
            d.put(name, value, "previous" if before else "default")
    if before:
        d.assume("This uses the scenario from the answer before.")
        return
    if d.r.product or d.context.product or d.choices.get("product"):
        d.product(default="DISTILLATE", what="A scenario")
    region = d.r.region or d.context.region
    if region and L.padd_of(region) in PADDS or d.choices.get("region"):
        d.region(PADDS, default="P1", what="A scenario")
    if pressed := _pressed_size(d):
        d.put("size", -pressed.value, "choice")
    d.assume(f"No scenario is open, so this uses a standard example: {market_text(d.values['product'], d.values['region'])} receipts {abs(d.values['size']):g} kb/d lower for {d.values['days']} days.")
    d.ask("size", "Another size?", [b for b in SIZE_BUTTONS["kb/d"] if b[0] != f"{abs(d.values['size']):g} kb/d"], required=False)


def replacement(repo: Repo, q: ScenarioInputs) -> Findings:
    w, page = Writer(repo), run(repo, q)
    r = _Result(w, page)
    setting, size, _ = _setting(w, page, q, " for ")
    need = r.fig("supply needed to return to baseline", "replacement")
    if is_nil(need):
        w.lead(f"This scenario needs no replacement supply, because it does not leave {r.name} short: {setting}.")
        _tail(w, page, q)
        return w.done()
    fixes = page.get("fixes")
    each_day = ""
    if fixes:
        each_day = f", or {page.figure(w, 'Supply needed each day', 'fixes.rate', 'kb/d', DataClass.SCENARIO)} for {page.figure(w, 'Time to make up the gap', 'fixes.days', 'days', DataClass.SCENARIO)}"
    w.lead(f"Replacing the lost barrels would take {need} of {market_text(r.product, r.region)}{each_day}.")
    w.say(f"The scenario: {setting}, with nothing done about it.")
    if len(changes(q)) == 1 and size is not None and size.figure.unit == "kb/d" and q.change in {"receipts", "imports", "exports", "production", "supply"}:
        w.say(f"To keep stocks at baseline during the shock, the full {size.typed} would have to arrive from the first day.")
    if fixes:
        w.say(_which_ways(_of(fixes, "options")))                       # the figures stand in the table
        columns = [AssistantColumn(id="label", label="Way to replace the barrels", kind="text"), AssistantColumn(id="needed", label="Needed each day", unit="kb/d"), AssistantColumn(id="room", label="Room", unit="kb/d"),
                   AssistantColumn(id="baseline", label="Baseline", unit="kb/d"), AssistantColumn(id="best", label="Best month in five years", unit="kb/d"), AssistantColumn(id="enough", label="Enough alone", kind="text")]
        rows = [AssistantRow(id=_of(x, "type"), cells=[AssistantCell(text=_of(x, "label")), *[AssistantCell(value=_of(x, f), data_class=DataClass.SCENARIO, field=f"fixes.options[{i}].{f}") for f in ("needed", "room", "baseline", "best")],
                                                       AssistantCell(text="Yes" if _of(x, "enough") else "No")]) for i, x in enumerate(_of(fixes, "options"))]
        w.table = AssistantTable(title="Ways to replace the barrels, each on its own", columns=columns, rows=rows, source=page.source(), note=_of(fixes, "note"))
    _with_responses(w, r)
    _chart(w, r)
    _tail(w, page, q)
    w.suggestions += [f"What happens if {region_text(r.region)} {product_text(r.product)} receipts fall by 200 kb/d?", f"Where does {place_text(r.region)} get its {product_text(r.product)}?"]
    return w.done()


def _which_ways(options: Any) -> str:
    """"More imports or fewer exports could each cover it alone. Higher refinery runs could not." """
    names = {enough: [_of(x, "label")[0].lower() + _of(x, "label")[1:] for x in options if bool(_of(x, "enough")) == enough] for enough in (True, False)}
    yes, no = names[True], names[False]
    if not yes:
        return f"Judged by the last five years, none of these could cover it alone: {listed(no, 'or')}."
    return f"Judged by the last five years, {listed(yes, 'or')} could {'each ' if len(yes) > 1 else ''}cover it alone." + (f" {upper(listed(no, 'or'))} could not." if no else "")


# ---------------------------------------------------------------------------
# How large a change it takes
# ---------------------------------------------------------------------------
REVERSE = "/scenario/reverse"


class ReverseInputs(Inputs):
    question: Literal["loss", "supply", "demand", "imports", "production"]
    region: Padd
    product: CoreProduct
    target: Literal["five_year_low", "five_year_average", "record_low", "level", "cover", "start"]
    value: Annotated[float, Field(gt=0, le=1000)] | None = None         # MMbbl for a level, days for cover
    days: Annotated[int, Field(ge=1, le=180)]


def fill_reverse(d: Draft) -> None:
    from ..scenario.reverse import QUESTIONS
    from .tracks import find

    r = d.r
    if r.has("how_long"):
        raise CannotAnswer("BARREL works out how large a change has to be, not how long it takes. Give a length and it works out the size.", list(REVERSE_EXAMPLES))
    before = d.context.previous.get("question")
    says = r.direction or r.goal or r.has("restore", "stop", "outage", "reach") or "demand" in r.measures
    kind = before if before and not says else _what_changes(r)
    d.put("question", kind, "previous" if kind == before and not says else "question")
    d.product(default="DISTILLATE", what="A stress test")
    if r.stocks_of:                                                     # "what can the Gulf Coast lose before East Coast stocks hit a record low" is about the East Coast
        r.regions.sort(key=lambda x: x != r.stocks_of)
    d.region(PADDS, what="A stress test")
    if d.values.get("region") and len({L.padd_of(x) for x in r.regions} - {"US"}) > 1:
        d.caution(f"A stress test covers one region: what it loses or gains, against its own stocks. This one tests {place_text(d.values['region'])}.", "region")
    level = next((s.value for s in r.sizes if s.unit == "MMbbl"), None)
    if level and kind == "loss" and not (r.direction or r.has("stop", "outage")) and {"product", "region"} <= set(d.values):
        if level > find(d.repo, d.values["product"], d.values["region"], "stocks", "W").values.iloc[-1]:                # "how can we get stocks to 30 million barrels" when they are at 27
            kind = "supply"
            d.put("question", kind)
    target = "cover" if r.cover else "level" if level else "record_low" if r.standing == "low" and r.has("ever") else {"low": "five_year_low", "average": "five_year_average"}.get(r.target or "") or ("five_year_average" if r.has("seasonal") else None)
    if target:
        d.put("target", target)
        if value := r.cover or level:
            d.put("value", value)
    else:
        d.put("target", QUESTIONS[kind].target, "default")
        d.assume("The question did not name a level, so this uses " + {"five_year_low": "the five-year low", "five_year_average": "the five-year average", "cover": "20 days of cover", "start": "the level when the change starts"}[QUESTIONS[kind].target] + ".")
    days = r.days or r.ahead_days or _until(d)
    d.put("days", max(1, min(180, days)) if days else QUESTIONS[kind].days, "question" if days else "default")
    if not days:
        d.assume(f"The question did not say how long, so the change lasts {QUESTIONS[kind].days} days.")


def _until(d: Draft) -> int | None:
    """"By March" sets the last day of the change. It starts two weeks after the latest stocks, as every scenario does."""
    p, latest = d.r.period, d.repo.latest_period("W").date()
    if p is None or p.kind not in {"day", "month"}:
        return None
    ahead, start = coming(p, latest), latest + timedelta(days=14)
    end = ahead.end if p.kind == "day" or d.r.has("month_end") else ahead.start
    days = (end - start).days + 1
    d.r.periods = [ahead]
    if not 7 <= days <= 180:
        return None
    d.assume(f"The question says by {ahead.text if p.kind == 'day' else ('the end of ' if d.r.has('month_end') else '') + ahead.text}, so the change lasts {days} days, from {day(start)} to {day(end)}.")
    return days


def _what_changes(r: Any) -> str:
    """The question behind "what would it take": a loss that brings stocks down, or barrels that bring them up."""
    losing = r.direction == "down" or r.has("stop", "outage")
    if "demand" in r.measures and not r.has("restore"):
        return "demand"
    if losing or r.standing == "low" and r.has("ever") and not r.has("restore"):
        return "loss"
    if r.has("restore") or r.direction == "up":
        return "imports" if "imports" in r.measures else "production" if "production" in r.measures else "supply"
    return "loss"


def reverse(repo: Repo, q: ReverseInputs) -> Findings:
    page = read(repo, ROUTER, REVERSE, body=q.model_dump(exclude_none=True))
    w, answer = Writer(repo), page.get("answer")
    page.quote(w, "headline", lead=True)
    for i in range(len(page.get("sentences"))):
        page.quote(w, f"sentences[{i}]")
    size = page.figure(w, answer.label, "answer.value", "kb/d", DataClass.SCENARIO)
    for label, name, unit in (("low end of the 80% range", "low", "kb/d"), ("high end of the 80% range", "high", "kb/d"), ("in total", "volume", "MMbbl")):
        page.figure(w, f"{answer.label}, {label}", f"answer.{name}", unit, DataClass.SCENARIO)
    w.table = AssistantTable(title="The arithmetic", source=page.source(), note=f"{page.get('equation.lines[0].words')}. {page.get('equation.explanation')}",
                             columns=[AssistantColumn(id="label", label="Part", kind="text"), AssistantColumn(id="value", label="Value"), AssistantColumn(id="unit", label="Unit", kind="text")],
                             rows=[AssistantRow(id=str(i), cells=[AssistantCell(text=x.label), AssistantCell(value=x.value, data_class=DataClass.SCENARIO, field=f"equation.terms[{i}].value"), AssistantCell(text=x.unit)])
                                   for i, x in enumerate(page.get("equation.terms"))])
    paths, name = page.get("paths"), f"{market_text(q.product, q.region)} stocks"
    line = lambda id, label, cls: dict(id=id, name=label, unit="MMbbl", data_class=cls, dates=paths.dates, values=getattr(paths, id))
    lines = [line("start", "Baseline", DataClass.FORECAST), line("result", "With the change", DataClass.SCENARIO), line("target", "Level to reach", DataClass.SCENARIO)]
    if paths.with_responses:
        lines.insert(2, line("with_responses", "With the change and responses", DataClass.SCENARIO))
    w.charts.append(AssistantLineChart(title=upper(name), unit="MMbbl", lines=lines, source=page.source("paths")))                                                                     # type: ignore[arg-type]
    w.assumptions += [page.get("timing.note"), "The baseline follows BARREL's weekly forecast, then the usual change for the season."]
    w.limits += list(page.get("warnings"))[:2] + list(page.get("limits"))[:2]
    w.link("Scenarios, reverse stress test", "scenarios", product=q.product, region=q.region, params={
        links.VIEW: "reverse", links.QUESTION: q.question if q.question != "loss" else "", links.TARGET: q.target, links.VALUE: f"{q.value:g}" if q.value else "", links.DAYS: str(q.days)})
    if q.question == "loss" and size.value:
        w.suggestions.append(f"What happens if {market_text(q.product, q.region)} supply falls by {round(size.value)} kb/d for {q.days} days?")
    w.suggestions += [x for x in ("How much replacement supply is required in this scenario?", f"How tight is {market_text(q.product, q.region)}?") if x]
    return w.done()


REVERSE_EXAMPLES = ("How much distillate supply can the East Coast lose before stocks hit a record low?", "How much extra supply does the East Coast need to keep gasoline at 25 days of cover?")


# ---------------------------------------------------------------------------
# Scenarios side by side
# ---------------------------------------------------------------------------
SIDE = "/scenario/compare"
#: What a scenario with one change is called beside another one.
SHORT = {"receipts": "receipts cut", "imports": "import cut", "late_imports": "late cargoes", "exports": "change in exports", "demand": "change in demand", "production": "change in production", "supply": "change in supply", "outage": "refinery outage",
         "runs": "lower refinery runs", "unit_outage": "unit outage", "hurricane": "hurricane", "cold": "cold snap", "transition": "grade change"}


class SideInputs(Inputs):
    changes: Annotated[tuple[ChangeInputs, ...], Field(min_length=2, max_length=MOST_CHANGES)]      # one scenario each
    product: CoreProduct | None = None                                                              # the market to compare them on
    region: Padd | None = None


def _called(x: ChangeInputs) -> str:
    """The name of a scenario with one change, for the columns of a comparison."""
    return "Colonial outage" if x.by else f"{region_text(x.region)} {SHORT[x.change]}"


def fill_side(d: Draft) -> None:
    """Every change becomes a scenario of its own. Together in one scenario they would answer another question."""
    whole, found = d.r, []
    for part in whole.parts[:MOST_CHANGES]:
        other = Draft(replace(part, days=part.days or whole.days, products=part.products or whole.products[:1]), Context(), {}, d.repo)
        _one_change(other)
        if other.missing:
            raise CannotAnswer(f"One of the scenarios needs another part. {other.missing[0].question}", ["Compare a hurricane with a cold snap."])
        found.append({k: v for k, v in other.values.items() if v is not None})
        for text in other.assumptions:                                  # what the question left open stands in one line for each scenario, below
            if not text.startswith("The question did not"):
                d.assume(f"{upper(_called(ChangeInputs.model_validate(found[-1])))}: {text if text[:2].isupper() else text[0].lower() + text[1:]}")
        for text in other.caveats:
            d.caution(text)
    d.put("changes", tuple(found))
    if (product := PART_OF.get(whole.product or "", whole.product)) in CORE_PRODUCTS:
        d.put("product", product)
        if (region := next((L.padd_of(x) for x in whole.regions if L.padd_of(x) in PADDS), None)):
            d.put("region", region)


def side_by_side(repo: Repo, q: SideInputs) -> Findings:
    from ..scenario.baseline import MAX_DAYS

    latest = repo.latest_period("W").date()
    end = max(((x.start or latest + timedelta(days=14)) - latest).days + x.days + x.recovery_days for x in q.changes)
    horizon = max(HORIZON, min(MAX_DAYS, end + 60))
    body: dict[str, Any] = {"scenarios": [{"name": _called(x), "horizon_days": horizon, "shocks": [shock_of(repo, one) for one in each_fuel(x)]} for x in q.changes]}
    if q.product and q.region:
        body["focus"] = {"region": q.region, "product": q.product}
    w, page = Writer(repo), read(repo, ROUTER, SIDE, body=body)
    x = page.data
    market = market_text(x.focus.product, x.focus.region)
    names = [f"{'an' if s.name[0] in 'AEIOU' else 'a'} {s.name}" for s in x.scenarios]
    lettered = [f"{name} ({s.letter})" for name, s in zip(names, x.scenarios)]                                  # the engine's own sentences speak of A and B
    gaps = {i: page.figure(w, f"{upper(market)} stocks, {s.name}, largest gap to the baseline", f"table[id=gap].numbers[{i}]", "MMbbl", DataClass.SCENARIO) for i, s in enumerate(x.scenarios)}
    ranked = sorted(gaps, key=lambda i: gaps[i].value or 0.0)
    does = lambda i: f"would leave {market} stocks at the baseline" if is_nil(gaps[i]) else f"would take {market} stocks {gaps[i].size} {'below' if gaps[i].value < 0 else 'above'} the baseline"
    w.lead(f"{upper(lettered[ranked[0]])} {does(ranked[0])}, and " + " and ".join(f"{lettered[i]} {does(i)}" for i in ranked[1:]) + ".")
    for i, s in enumerate(x.scenarios):                                 # the market above is the one that suffers most in all of them. Each scenario may hit another one harder
        worst = min(s.cells, key=lambda c: c.gap or 0.0, default=None)
        if worst is not None and (worst.gap or 0.0) < -0.005:
            gap = page.figure(w, f"{upper(market_text(worst.product, worst.region))} stocks, {s.name}, largest gap", f"scenarios[{i}].cells[region={worst.region},product={worst.product}].gap", "MMbbl", DataClass.SCENARIO)
            w.say(f"In {names[i]}, {market_text(worst.product, worst.region)} stocks fall furthest: {gap.size} below the baseline.")
    for i in range(1, min(4, len(x.sentences))):
        page.quote(w, f"sentences[{i}]")
    for c, s in zip(q.changes, x.scenarios):
        size = f", {as_typed(c.size, c.unit)}" if c.size is not None else ""
        w.assumptions.append(f"{s.letter} is {'an' if s.name[0] in 'AEIOU' else 'a'} {s.name}{size}, for {c.days} days from {day(c.start or latest + timedelta(days=14))}" + (f", with {c.recovery_days} days of recovery." if c.recovery_days else "."))
    columns = [AssistantColumn(id="what", label="Measure", kind="text"), *(AssistantColumn(id=s.letter, label=f"{s.letter}: {s.name}") for s in x.scenarios)]
    w.table = AssistantTable(title=f"{upper(market)} in each scenario", columns=columns, source=page.source(), note=x.note, rows=[AssistantRow(id=r.id, cells=[AssistantCell(text=r.label), *(
        AssistantCell(text=r.dates[i]) if r.kind == "date" else AssistantCell(text=with_unit(r.numbers[i], r.unit), value=r.numbers[i], data_class=DataClass.SCENARIO, field=f"table[id={r.id}].numbers[{i}]") if r.numbers[i] is not None else AssistantCell()
        for i in range(len(x.scenarios)))]) for r in x.table])
    here = lambda rows: next((r for r in rows if (r.region, r.product) == (x.focus.region, x.focus.product)), None)
    lines = [Line(id="baseline", name="Baseline", unit="MMbbl", data_class=x.data_class, dates=x.dates, values=base.values)] if (base := here(x.baseline)) else []
    lines += [Line(id=s.letter, name=f"{s.letter}: {s.name}", unit="MMbbl", data_class=x.data_class, dates=x.dates, values=path.scenario) for s in x.scenarios if (path := here(s.paths))]
    if lines:
        w.charts.append(AssistantLineChart(title=f"{upper(market)} stocks in each scenario", unit="MMbbl", lines=lines, source=page.source("dates")))
    w.limits += list(dict.fromkeys(t for s in x.scenarios for t in s.warnings))[:3]
    w.limits.append("BARREL does not model prices. In a real shortage, prices would change demand, imports and refinery runs.")
    ready = [OWN.get(c.change) for c in q.changes]
    w.link("Scenarios, compare", "scenarios", product=x.focus.product, region=x.focus.region, params={"view": "compare", **({"ids": ",".join(ready)} if all(ready) else {})})                               # type: ignore[arg-type]
    w.suggestions += ["What if a hurricane hits the Gulf Coast?", "How much replacement supply is required in this scenario?"]
    return w.done()


def _ready() -> str | None:
    return None if installed("barrel.scenario.engine") and installed("barrel.scenario.results") else "The scenario engine is not available."


def _trained() -> str:
    from .tools_markets import _trained as forecasts_trained

    try:
        return forecasts_trained()
    except Exception:  # the engine falls back to seasonal averages without trained models
        return ""


TOOLS = (
    Tool("run_scenario", "Run a scenario", "What a cut, an outage, a storm or a change in demand does to stocks, day by day.", "scenario", ScenarioInputs, fill_scenario, what_happens,
         needs=("barrel.scenario.engine",), ready=_ready, stamp=_trained, examples=("What happens if East Coast receipts fall by 100 kb/d?", "What if a hurricane hits the Gulf Coast?", "What if Colonial goes down for 5 days?", "How long would East Coast distillate stocks last without imports?", "What happens if East Coast receipts fall by 100 kb/d and imports fall by 50 kb/d?")),
    Tool("compare_scenarios", "Compare scenarios", "Two or three changes, each in a scenario of its own, from the same start and in one table.", "scenario", SideInputs, fill_side, side_by_side,
         needs=("barrel.scenario.engine", "barrel.scenario.compare"), ready=lambda: _ready() or (None if offered(ROUTER, SIDE, "POST") else "The comparison of scenarios is not available."), stamp=_trained, examples=("Compare a hurricane with a cold snap.",)),
    Tool("replacement", "Work out replacement supply", "How much supply a scenario takes away, and whether imports, exports, other regions or refinery runs could replace it.", "scenario", ScenarioInputs, fill_replacement, replacement,
         needs=("barrel.scenario.engine",), ready=_ready, stamp=_trained, examples=("How much replacement supply is required in this scenario?",)),
    Tool("reverse", "Run a reverse stress test", "How large a loss, or how much extra supply, it takes for stocks to reach a level you choose.", "scenario", ReverseInputs, fill_reverse, reverse,
         needs=("barrel.scenario.reverse",), ready=lambda: None if offered(ROUTER, REVERSE, "POST") else "The reverse stress test is not available.", stamp=_trained, examples=REVERSE_EXAMPLES),
)
