"""One refinery, what it makes, and what a barrel of crude earns there.

EIA reports how large each unit of a refinery is. Nobody publishes the crude, the rate or the output of
one site. So each answer says which figures are reported, which are BARREL's estimates and which follow
from a change in the question. A regional average is never given as the site's own figure.
"""

from __future__ import annotations

from datetime import date
import re
from typing import Annotated, Any, Literal

import pandas as pd
from pydantic import Field, model_validator

from ..core.taxonomy import DataClass
from ..store.repo import Repo
from . import lexicon as L
from . import links
from .answer import (AssistantBarChart, AssistantBars, AssistantCell, AssistantColumn, AssistantLineChart, AssistantRow, AssistantTable, AssistantWorking, CannotAnswer, Findings, Shown, Writer, day, listed, region_text,
                     upper, when, with_unit)
from .endpoints import Page, offered, read
from .phrases import at_place, is_nil
from .tool import MAIN_REGIONS, PART_OF, Draft, Inputs, MainRegion, RefineryId, Tool
from .tools_scenarios import ProcessUnit

DIRECTORY, MODEL = "refineries", "refining"
ONE, RUN, MONEY, SIDE_BY_SIDE = "/refineries/{id}", "/refining/run", "/refining/economics", "/refining/compare"
Fuel = Literal["GASOLINE", "DISTILLATE", "JET"]
FUELS = {"GASOLINE": "gasoline", "DISTILLATE": "diesel and heating oil", "JET": "jet fuel"}
Crude = Literal[tuple(L.CRUDE_WORDS)]                       # type: ignore[valid-type]
Kind = Literal[tuple(L.PLANT_WORDS)]                        # type: ignore[valid-type]
#: The average US plant of each kind, as the subject of a sentence.
KINDS = {"complex": "the average US coking refinery", "conversion": "the average US cracking refinery", "simple": "the average US simple refinery", "topping": "the average US topping plant", "us_average": "the average US refinery"}
#: Units by the names of the process model, in words.
UNIT_TEXT = {"FCC": "catalytic cracker", "HCU": "hydrocracker", "COKER": "coker", "REFORMER": "reformer", "ALKY": "alkylation unit", "CDU": "crude unit", "VDU": "vacuum unit",
             "ISOM": "isomerization unit", "HDT_DIESEL": "diesel hydrotreater", "HDT_KERO": "kerosene hydrotreater", "HDT_NAPHTHA": "naphtha hydrotreater", "HDT_GASOIL": "gasoil hydrotreater"}
PER_BARREL = "$/bbl"


# ---------------------------------------------------------------------------
# Which plant the question is about
# ---------------------------------------------------------------------------
def pick_refinery(d: Draft) -> bool:
    """Put the refinery that the question names into the draft. Three refineries stand in Port Arthur, so then the user picks."""
    named = d.r.names.get("refinery", [])
    if owners := d.r.names.get("company"):                              # "Exxon's Baton Rouge refinery"
        from ..refining import directory

        sites = directory.sites(d.repo)
        named = [i for i in named if i in sites and sites[i].parent in owners] or named
    if pressed := d.chosen("refinery", named):
        d.put("refinery", pressed, "choice")
    elif len(named) == 1:
        d.put("refinery", named[0])
    elif named:
        table = d.repo.table("refineries").set_index("refinery_id").name
        d.ask("refinery", "Which refinery?", [(i, table[i]) for i in named[:8]])
        return False
    elif not d.context.previous.get("refinery"):
        return False
    return True


def _fuel(d: Draft) -> None:
    said = next((PART_OF.get(p, p) for p in d.r.products if PART_OF.get(p, p) in FUELS), None)
    if said:
        d.put("product", said)


def _pick_plant(d: Draft, region: str, what: str) -> None:
    """One refinery, a kind of refinery, or all refineries of a region added together."""
    r = d.r
    if r.names.get("refinery") and (r.has("refinery", "owner", "complex") or not r.regions or d.choices.get("refinery")):
        pick_refinery(d)
    elif kind := next(iter(r.names.get("plant_type", [])), None):
        d.put("plant", kind)
    elif not r.regions and (before := next((n for n in ("refinery", "plant", "region") if d.context.previous.get(n)), None)):
        d.put(before, d.context.previous[before], "previous")
    else:
        d.region(MAIN_REGIONS, default=region, what=what)


class _Plant(Inputs):
    """Exactly one plant: a refinery by name, the average US plant of a kind, or a region."""

    refinery: RefineryId | None = None
    plant: Kind | None = None
    region: MainRegion | None = None

    @model_validator(mode="after")
    def _one(self) -> _Plant:
        if sum(x is not None for x in (self.refinery, self.plant, self.region)) != 1:
            raise ValueError("Choose one plant: a refinery, a kind of refinery or a region.")
        return self


def _body(q: _Plant) -> dict[str, Any]:
    return {"refinery": q.refinery} if q.refinery else {"type": q.plant} if q.plant else {"region": q.region}


def _who(q: _Plant, page: Page) -> tuple[str, bool]:
    """The plant as the subject of a sentence, and whether it takes a plural verb."""
    return (page.get("plant.name"), False) if q.refinery else (KINDS[q.plant], False) if q.plant else ("US refineries as a group" if q.region == "US" else f"{region_text(q.region)} refineries as a group", True)


def _screen(w: Writer, q: _Plant, page: Page, tab: str) -> None:
    """The refinery model on its screen, with the same plant and the same settings."""
    region = page.get("plant.padd") or q.region
    rate, crude, out = (getattr(q, name, None) for name in ("utilization", "crude", "out"))
    settings = [f"pct-{rate:g}" if rate else "", f"crude-{crude}" if crude else "", f"on.{out}-0" if out else ""]
    w.link(f"Refineries, {'process model' if tab == 'process' else 'margin'}", "refineries", region=region if region in MAIN_REGIONS else None, refinery=q.refinery,
           params={links.TAB: tab, links.PLANT: q.refinery or (f"type-{q.plant}" if q.plant else ""), links.RUN: "*".join(x for x in settings if x)})
    w.refer("EIA Refinery Capacity Report", url="https://www.eia.gov/petroleum/refinerycapacity/")


def _crude(name: str) -> str:
    """The name of a crude inside a sentence: "Maya, Mexico", "PADD 3 average crude of 2025"."""
    return re.sub(r",? (?=\d{4}$)", " of ", name.split(" (")[0])


def _cell(value: float | None, field: str, cls: DataClass | str) -> AssistantCell:
    return AssistantCell(value=value, data_class=cls, field=field) if value is not None else AssistantCell()               # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# One refinery: the question
# ---------------------------------------------------------------------------
Ask = Literal["size", "owner", "status", "rate", "output", "nearby", "events"]


class RefineryInputs(Inputs):
    refinery: RefineryId
    ask: Ask = "size"
    product: Fuel | None = None


def fill_refinery(d: Draft) -> None:
    r = d.r
    if not pick_refinery(d):
        return
    measures = set(r.measures)
    happened = r.asks_past and not measures and not r.has("status", "stop", "outage")                    # "what happened at the Baytown refinery"
    about = [("owner", r.has("owner")), ("events", r.has("event") or bool(r.names.get("event_kind")) or happened), ("status", r.has("status", "down_now") or r.asks_if and not measures and (r.has("stop", "outage") or r.direction == "down")), ("nearby", r.has("around", "flow", "by_mode")),
             ("rate", bool(measures & {"runs", "utilization"})), ("output", bool(measures & {"production", "yield", "supply"}) or bool(r.products) and not measures and not r.units)]
    ask = next((name for name, fits in about if fits), None)
    d.put("ask", ask or "size", "question" if ask or "capacity" in measures or r.has("complex", "configured") or r.units else "default")
    if ask == "output":
        _fuel(d)


def refinery(repo: Repo, q: RefineryInputs) -> Findings:
    w, page = Writer(repo), read(repo, DIRECTORY, ONE, id=q.refinery)
    {"size": _size, "owner": _owner, "status": _status, "rate": _rate, "output": _output, "nearby": _nearby, "events": _events}[q.ask](w, page, q)
    x = page.data
    w.link("Refineries", "refineries", region=x.padd, refinery=q.refinery)
    w.refer(x.source, url=x.url)
    if x.edition_note:
        w.limits.append(x.edition_note)
    others = {"status": f"Is the {x.name} refinery running?", "output": f"What does the {x.name} refinery make?", "size": f"How big is the {x.name} refinery?", "owner": f"Who owns the {x.name} refinery?"}
    w.suggestions += [text for ask, text in others.items() if ask != q.ask][:3] + [f"What is the refining margin of the {x.name} refinery?", f"What if the {x.name} refinery closes for a month?"]
    return w.done()


# ---------------------------------------------------------------------------
# One refinery: the answers
# ---------------------------------------------------------------------------
def _capacity(w: Writer, page: Page, label: str = "crude capacity") -> Shown:
    return page.figure(w, f"{page.get('name')}, {label}", "capacity", freq="D", digits=1)


def _size(w: Writer, page: Page, q: RefineryInputs) -> None:
    x = page.data
    w.lead(f"{x.name}, in {L.state_name(x.state)}, can run {_capacity(w, page)} of crude.")
    if x.closure:
        w.say(_closed(w, x))
    if x.share_of_padd.value is not None:
        w.say(f"That is {page.figure(w, f'{x.name}, share of the capacity of its region', 'share_of_padd')} of the crude capacity {at_place(x.padd)} and {page.figure(w, f'{x.name}, share of US capacity', 'share_of_us')} of the US.")
    units = sorted((u for u in x.units if u.id != "CDU" and u.unit == "kb/d" and u.model_id), key=lambda u: -u.capacity)
    if units:
        fig = lambda u: page.figure(w, f"{x.name}, {u.name.lower()}", f"units[id={u.id}].capacity", "kb/d", DataClass.REPORTED, period=x.capacity_date, freq="D", digits=1)
        named = [f"{'an' if u.name[0].lower() in 'aeiou' else 'a'} {u.name.lower()} ({fig(u)})" for u in units[:4]]
        w.say(f"Its main {'units are' if len(named) > 1 else 'unit is'} {listed(named)}.")
    if x.complexity.value is not None:
        index = w.figure(f"{x.name}, Nelson complexity index", x.complexity.value, "", DataClass.ESTIMATED, period=x.capacity_date, freq="D", source=page.source("complexity.value"), digits=1)
        w.say(f"BARREL works out a Nelson complexity of {index}. A plant that only splits crude scores one.")
    w.table = AssistantTable(title=f"{x.name}, units that EIA reports", source=page.source(), note=x.units_note, columns=[
        AssistantColumn(id="unit", label="Unit", kind="text"), AssistantColumn(id="size", label="Capacity"), AssistantColumn(id="measure", label="Measured in", kind="text"),
        AssistantColumn(id="padd", label="Share of its region", unit="%"), AssistantColumn(id="us", label="Share of the US", unit="%")],
        rows=[AssistantRow(id=u.id, cells=[AssistantCell(text=u.name), _cell(u.capacity, f"units[id={u.id}].capacity", DataClass.REPORTED), AssistantCell(text=u.unit), _cell(u.share_of_padd_pct, f"units[id={u.id}].share_of_padd_pct", DataClass.DERIVED),
                                           _cell(u.share_of_us_pct, f"units[id={u.id}].share_of_us_pct", DataClass.DERIVED)]) for u in x.units])
    w.limits += [f"Capacity is from EIA's yearly report and describes {day(x.capacity_date)}. EIA does not publish how hard a single refinery runs."]


def _owner(w: Writer, page: Page, q: RefineryInputs) -> None:
    x = page.data
    runs = "" if x.operator == x.parent else f", and {x.operator} runs it"
    w.lead(f"{x.name} belongs to {x.parent}{runs}.")
    page.quote(w, "owner_note")
    for i in range(min(3, len(x.sales))):
        page.quote(w, f"sales[{i}].text")
        if s := x.sales[i].source:
            w.refer(f"{s.publisher}, {s.title}", url=s.url)
    w.limits.append(x.sales_note)
    w.say(f"It can run {_capacity(w, page)} of crude.")


def _closed(w: Writer, x: Any) -> str:
    """The month in which a site stopped for good, with its source."""
    if x.closure.source:
        w.refer(f"{x.closure.source.publisher}, {x.closure.source.title}", url=x.closure.source.url)
    return f"It closed in {pd.Timestamp(x.closure.month + '-01'):%B %Y}, after the date of EIA's list. BARREL leaves it out of every total."


def _status(w: Writer, page: Page, q: RefineryInputs) -> None:
    """Only what a recent public report says. BARREL never works out a status from capacity or from a regional average."""
    x, s = page.data, page.data.status
    if s.code == "unknown":
        w.lead(f"No recent public report says whether {x.name} is running.")
    else:
        w.lead(f"{x.name} is {'shut' if s.code == 'shutdown' else 'partly shut' if s.code == 'partial' else 'running normally'}, according to a report by {s.source.publisher}" + (f" of {day(s.source.published)}." if s.source.published else "."))
        w.refer(f"{s.source.publisher}, {s.source.title}", url=s.source.url)
    if x.closure:
        w.say(_closed(w, x))
    else:
        page.quote(w, "status.text")
    if x.estimate.utilization and x.estimate.utilization.value is not None:
        u = x.estimate.utilization
        average = w.figure(f"{region_text(x.padd)} refinery utilization", u.value, "%", u.data_class, period=u.period, freq="W", ref=u.ref, digits=1) if u.ref else page.figure(w, f"{region_text(x.padd)} refinery utilization", "estimate.utilization", digits=1)
        w.say(f"Refineries {at_place(x.padd)} ran at {average} of capacity in {when(u.period, 'W')}. That is the average of the region, not the rate of this site.")
    page.quote(w, "eia_class_note")
    if x.events and x.events[0].timing != "past" and x.events[0].summary:
        page.quote(w, "events[0].summary")


def _rate(w: Writer, page: Page, q: RefineryInputs) -> None:
    x, e = page.data, page.data.estimate
    if e.throughput is None or e.utilization is None:
        raise CannotAnswer(e.reason or "No public source gives the rate of this refinery.", [f"How big is the {x.name} refinery?"])
    average = w.figure(f"{region_text(x.padd)} refinery utilization", e.utilization.value, "%", e.utilization.data_class, period=e.utilization.period, freq="W", ref=e.utilization.ref, digits=1)
    run = page.figure(w, f"{x.name}, crude run at the average rate of its region", "estimate.throughput", freq="W")
    w.lead(f"No public source gives the rate of {x.name}. Refineries {at_place(x.padd)} averaged {average} in {when(e.utilization.period, 'W')}, and at that rate this site would run about {run} of crude.")
    page.quote(w, "estimate.throughput.note")
    page.quote(w, "status.text")


def _output(w: Writer, page: Page, q: RefineryInputs) -> None:
    x, e = page.data, page.data.estimate
    if e.reason or not e.products:
        raise CannotAnswer(e.reason or "BARREL has no estimate for this site.", [f"How big is the {x.name} refinery?"])
    fig = lambda p: page.figure(w, f"{x.name}, {FUELS[p]}, estimate", f"estimate.products[id={p}].kbd", "kb/d", DataClass.ESTIMATED, period=e.throughput.period, freq="W")
    if q.product:
        share = page.figure(w, f"{x.name}, {FUELS[q.product]} from a barrel of crude", f"estimate.products[id={q.product}].pct_of_crude", "%", DataClass.ESTIMATED, period=e.throughput.period, freq="W")
        w.lead(f"BARREL estimates that {x.name} makes about {fig(q.product)} of {FUELS[q.product]}, which is {share} of the crude it runs.")
        if (own := page.get(f"estimate.products[id={q.product}].share_of_padd_output_pct")) is not None and own > 0:
            part = page.figure(w, f"{x.name}, share of its region's {FUELS[q.product]}", f"estimate.products[id={q.product}].share_of_padd_output_pct", "%", DataClass.ESTIMATED)
            w.say(f"That is {part} of what the same model gives for all refineries {at_place(x.padd)}.")
    else:
        w.lead(f"BARREL estimates that {x.name} makes about {listed([f'{fig(p)} of {text}' for p, text in FUELS.items()])}.")
    w.say("No public source reports the crude, the rate or the output of one refinery. These figures come from the units that EIA lists and the averages of the region.")
    page.quote(w, "estimate.throughput.note")
    page.quote(w, "estimate.crude_note")
    if x.fit:
        page.quote(w, "fit.text")
    rows = [p for p in e.products if p.kbd > 0]
    w.table = AssistantTable(title=f"What {x.name} makes, by estimate", source=page.source(), note="Shares of output compare with the same model for the whole region. Shares of demand compare with the last year of implied demand.", columns=[
        AssistantColumn(id="product", label="Product", kind="text"), AssistantColumn(id="kbd", label="Output", unit="kb/d"), AssistantColumn(id="pct", label="Share of its crude", unit="%"),
        AssistantColumn(id="padd", label="Share of the region's output", unit="%"), AssistantColumn(id="demand", label="Share of the region's demand", unit="%")],
        rows=[AssistantRow(id=p.id, cells=[AssistantCell(text=p.name), *(_cell(getattr(p, f), f"estimate.products[id={p.id}].{f}", DataClass.ESTIMATED) for f in ("kbd", "pct_of_crude", "share_of_padd_output_pct", "share_of_padd_demand_pct"))]) for p in rows])
    w.charts.append(AssistantBarChart(title=f"What {x.name} makes, by estimate", unit="kb/d", categories=[p.name for p in rows], horizontal=True, source=page.source("estimate.products"), series=[AssistantBars(id="kbd", name="Estimated output", values=[p.kbd for p in rows])]))
    w.limits += [*e.doubts[:1], *x.limitations[:2]]


def _nearby(w: Writer, page: Page, q: RefineryInputs) -> None:
    """What stands around the site. Distance is all that public maps give, so no connection is claimed."""
    x = page.data
    kinds = [n for n in x.nearby if n.count]
    if not kinds:
        w.lead(f"The public maps in BARREL show no pipeline, terminal or port close to {x.name}.")
        w.say(x.nearby_note, page.source("nearby_note"))
        return
    pipes = [n for n in kinds if n.id.endswith("pipelines")] or kinds
    count = lambda n: page.figure(w, f"{n.name} near {x.name}", f"nearby[id={n.id}].count", "", DataClass.DERIVED)
    called = lambda n: f"{count(n)} {n.name.lower() if n.count != 1 else n.name.lower().replace('pipelines', 'pipeline', 1).removesuffix('s') if n.name.endswith('pipelines') else n.name.lower().replace('pipelines', 'pipeline', 1)}"
    reach = page.figure(w, "Distance searched", f"nearby[id={pipes[0].id}].within_miles", "miles", DataClass.DERIVED, digits=0)
    w.lead(f"Within {reach} of {x.name}, public maps show {listed([called(n) for n in pipes[:3]])}.")
    for n in pipes[:2]:
        names = list(dict.fromkeys(f"{p.name}" + (f" ({p.operator})" if p.operator and p.operator.split()[0] not in p.name else "") for p in n.places))
        w.say(f"{upper(n.name)}, nearest first: {listed(names[:6])}.")
    w.say(x.nearby_note, page.source("nearby_note"))
    rows = [(n, i, p) for n in kinds for i, p in enumerate(n.places)]
    w.table = AssistantTable(title=f"What stands near {x.name}", source=page.source(), columns=[AssistantColumn(id="kind", label="Kind", kind="text"), AssistantColumn(id="name", label="Name", kind="text"), AssistantColumn(id="operator", label="Operator", kind="text"),
                                                                                              AssistantColumn(id="miles", label="Distance", unit="miles")],
                             rows=[AssistantRow(id=f"{n.id}-{i}", cells=[AssistantCell(text=n.name), AssistantCell(text=p.name), AssistantCell(text=p.operator), _cell(p.miles, f"nearby[id={n.id}].places[{i}].miles", DataClass.DERIVED)]) for n, i, p in rows[:40]])
    for n in kinds[:4]:
        if n.source and n.url:
            w.refer(n.source, url=n.url)
    if pipes[0].vintage:
        w.limits.append(f"EIA's map of {pipes[0].name.lower()} dates from {pipes[0].vintage} and shows general routes.")


def _events(w: Writer, page: Page, q: RefineryInputs) -> None:
    x = page.data
    if not x.events:
        w.lead(f"BARREL's event library has no event at {x.name}.")
        page.quote(w, "events_note")
        return
    n = w.figure(f"Events at {x.name} in the library", len(x.events), "", DataClass.DERIVED, source=page.source("events"), working=AssistantWorking(rule="count", text="A count of the events on the list", of=[]), digits=0)
    first = x.events[0]
    w.lead(f"BARREL's library has {n} event{'' if len(x.events) == 1 else 's'} at {x.name}. The latest is {first.category_name.lower()}: {first.when}.")
    if first.summary:
        page.quote(w, "events[0].summary")
    page.quote(w, "events_note")
    w.table = AssistantTable(title=f"Events at {x.name}", source=page.source(), columns=[AssistantColumn(id="start", label="Began", kind="date"), AssistantColumn(id="title", label="Event", kind="text"), AssistantColumn(id="kind", label="Kind", kind="text"),
                                                                                       AssistantColumn(id="when", label="When", kind="text")],
                             rows=[AssistantRow(id=e.id, to=links.screen("replay", as_of=w.repo.as_of, region=x.padd, params={links.EVENT: e.id}), cells=[AssistantCell(text=e.start), AssistantCell(text=e.title), AssistantCell(text=e.category_name), AssistantCell(text=e.when)])
                                   for e in x.events[:20]])
    for e in x.events[:3]:
        for f in e.facts[:1]:
            w.refer(f"{f.source.publisher}, {f.source.title}", url=f.source.url)


# ---------------------------------------------------------------------------
# What a plant makes under other conditions
# ---------------------------------------------------------------------------
class RunInputs(_Plant):
    crude: Crude | None = None                                              # None: what the plant usually runs
    utilization: Annotated[float, Field(gt=0, le=120)] | None = None        # percent of capacity. None: the latest week of the region
    out: ProcessUnit | None = None                                          # a unit that stands still
    product: Fuel | None = None


def fill_run(d: Draft) -> None:
    r = d.r
    d.covers.add("CRUDE")                                               # every refinery runs crude, so naming it leaves nothing out
    _pick_plant(d, "US", "The process model")
    if r.has("crude_used"):
        d.caution("No public source says which crude one refinery runs. The model uses the average crude of its region.")
    if crude := next(iter(r.names.get("crude_grade", [])), None):
        d.put("crude", crude)
        if crude == "heavy_canadian":
            d.assume("Heavy crude is read as Cold Lake Blend from Alberta, the heavy Canadian crude in the process model.", "crude")
    if rate := next((s for s in r.sizes if s.unit == "%"), None):
        d.put("utilization", rate.value if rate.to else max(1.0, 100.0 - rate.value))
        if not rate.to:
            d.assume(f"A cut of {rate.value:g}% is read as a run at {max(1.0, 100.0 - rate.value):g}% of capacity.", "utilization")
    if r.units:
        d.put("out", r.units[0])
    _fuel(d)
    if r.days:
        d.assume("The model gives the output of a day, so the length does not change the answer. The scenarios screen shows what a length does to stocks.")


def model_run(repo: Repo, q: RunInputs) -> Findings:
    body = {**_body(q), **({"crude": q.crude} if q.crude else {}), **({"utilization_pct": q.utilization} if q.utilization else {}), **({"running_pct": {q.out: 0.0}} if q.out else {})}
    w, page = Writer(repo), read(repo, MODEL, RUN, body=body)
    x, (who, plural) = page.data, _who(q, page)
    changed, cls = x.data_class == DataClass.SCENARIO, x.data_class
    fig = lambda p, f, label, unit="kb/d": page.figure(w, f"{upper(who)}, {FUELS[p]}, {label}", f"products[id={p}].{f}", unit, cls)
    if q.product and changed:
        now, gap = fig(q.product, "kbd", "with the change"), fig(q.product, "change_kbd", "against the usual run")
        w.lead(f"{upper(who)} would make {now} of {FUELS[q.product]}, {'the same as' if is_nil(gap) else f'{gap.size} ' + ('more' if gap.value > 0 else 'less') + ' than'} in {'their' if plural else 'its'} usual run.")
    elif q.product:
        share, volume, crude = fig(q.product, "pct_of_crude", "share of the crude", "%"), fig(q.product, "kbd", "usual run"), page.figure(w, f"{upper(who)}, crude run", "crude_kbd", "kb/d", cls)
        w.lead(f"{upper(who)} {'turn' if plural else 'turns'} {share} of the crude into {FUELS[q.product]}, by BARREL's process model: {volume} from {crude}.")
    page.quote(w, "headline", lead=not q.product)
    if q.crude:
        w.say(f"The crude is {_crude(x.crude.name)}, with a gravity of {_plain(w, page, 'Gravity of the crude', 'crude.gravity', 'degrees API')} and {_plain(w, page, 'Sulfur in the crude', 'crude.sulfur', '% sulfur')}.")
    page.quote(w, "balance.text")
    for i, limit in enumerate(x.limits[:4]):
        if limit.new:
            page.quote(w, f"limits[{i}].text")
    for i in range(min(2, len(x.notes))):
        page.quote(w, f"notes[{i}]")
    if x.fit:
        page.quote(w, "fit.text")
    shown = [p for p in x.products if max(p.base_kbd, p.kbd) >= 0.05]
    columns = [AssistantColumn(id="product", label="Product", kind="text"), AssistantColumn(id="kbd", label="Output", unit="kb/d"), AssistantColumn(id="pct", label="Share of the crude", unit="%")]
    fields = ("kbd", "pct_of_crude")
    if changed:
        columns, fields = [columns[0], AssistantColumn(id="base", label="Usual run", unit="kb/d"), AssistantColumn(id="now", label="With the change", unit="kb/d"), AssistantColumn(id="change", label="Difference", unit="kb/d", kind="change"), columns[2]], ("base_kbd", "kbd", "change_kbd", "pct_of_crude")
    w.table = AssistantTable(title=f"What {who} {'make' if plural else 'makes'}", source=page.source(), columns=columns, note="From a model of unit yields. No source reports these flows for one plant.", rows=[
        AssistantRow(id=p.id, cells=[AssistantCell(text=p.name), *(_cell(getattr(p, f), f"products[id={p.id}].{f}", DataClass.ESTIMATED if f == "base_kbd" else cls) for f in fields)]) for p in shown])
    series = [AssistantBars(id="base", name="Usual run", values=[p.base_kbd for p in shown]), *([AssistantBars(id="now", name="With the change", values=[p.kbd for p in shown])] if changed else [])]
    w.charts.append(AssistantBarChart(title=f"What {who} {'make' if plural else 'makes'}", unit="kb/d", categories=[p.name for p in shown], horizontal=True, source=page.source("products"), series=series))
    if q.plant:
        w.assumptions.append(f"This is a plant with {with_unit(x.plant.capacity.value, 'kb/d')} of crude capacity. {x.plant.note}")
    note = x.utilization.note or ""
    w.assumptions.append(f"The plant runs at {x.utilization.value:.1f}% of its crude capacity. {note[:1].upper()}{note[1:]}".strip())
    w.limits += [*x.doubts[:2], *x.limitations[:2]]
    _screen(w, q, page, "process")
    w.suggestions += [f"What if the {x.plant.name} refinery closes for a month?" if q.refinery else "What is the refining margin on the Gulf Coast?", "How good is the refinery model?", "What does a coking refinery make?" if q.plant != "complex" else "What does a simple refinery make?"]
    return w.done()


def _plain(w: Writer, page: Page, label: str, field: str, unit: str) -> Shown:
    """A property of a crude. Its unit is words, so it follows the number."""
    return w.figure(label, page.get(field), unit, DataClass.DERIVED, source=page.source(field), digits=1)


# ---------------------------------------------------------------------------
# What a barrel earns
# ---------------------------------------------------------------------------
class MarginInputs(_Plant):
    look_for: Literal["margin", "crudes", "kinds", "prices"] = "margin"
    crude: Crude | None = None


def fill_margin(d: Draft) -> None:
    r, kinds = d.r, d.r.names.get("plant_type", [])
    d.covers.add("CRUDE")
    crude = next(iter(r.names.get("crude_grade", [])), None)
    if len(kinds) > 1 or r.has("kinds") or kinds and r.has("compare") or r.has("refinery") and r.has("which", "compare") and not (r.names.get("refinery") or r.has("which_crude") or crude or r.regions):
        d.put("look_for", "kinds")
        d.region(MAIN_REGIONS, default="P3", what="This comparison")
        return
    _pick_plant(d, "P3", "A refining margin")
    if r.has("which_crude") or crude:
        d.put("look_for", "crudes")
        if crude:
            d.put("crude", crude)
    elif r.has("sensitive"):
        d.put("look_for", "prices")


def margin(repo: Repo, q: MarginInputs) -> Findings:
    if q.look_for == "kinds":
        return _kinds(repo, q)
    w, page = Writer(repo), read(repo, MODEL, MONEY, body=_body(q))
    x, (who, plural) = page.data, _who(q, page)
    line = lambda id, label: page.figure(w, f"{upper(who)}, {label}", f"lines[id={id}].now", PER_BARREL, x.data_class, period=x.prices_date, freq=_freq(x))
    {"margin": _margin, "crudes": _crudes, "prices": _prices}[q.look_for](w, page, q, who, plural, line)
    w.limits += list(x.left_out[:2])
    w.assumptions += x.notes[:2]
    _screen(w, q, page, "economics")
    w.suggestions += ["What is the 3-2-1 crack?", "Which crude pays best at Gulf Coast refineries?" if q.look_for != "crudes" else "What is the refining margin on the Gulf Coast?", "Compare the margin of a coking refinery with a simple refinery."]
    return w.done()


def _at_prices(x: Any, kind: str = "spot") -> str:
    """The prices behind a margin: those of a day, or EIA's averages for a month in the public edition."""
    return x.prices_text or f"{kind} prices of {day(x.prices_date)}"


def _freq(x: Any) -> str:
    return "M" if x.prices_text else "D"


def _dated(x: Any) -> str:
    """The time that the prices describe, for a title."""
    return when(x.prices_date, _freq(x))


def _margin(w: Writer, page: Page, q: MarginInputs, who: str, plural: bool, line: Any) -> None:
    x = page.data
    gross, cash = line("gross_margin", "gross margin"), line("cash_margin", "cash margin")
    w.lead(f"At {_at_prices(x)}, {who} {'keep' if plural else 'keeps'} {cash} of crude after cash costs, by BARREL's estimate. The gross margin is {gross}.")
    page.quote(w, "headline")
    if x.percentile is not None:
        above = w.figure("Share of past months with a lower gross margin", x.percentile, "%", DataClass.ESTIMATED, period=x.prices_date, freq=_freq(x), source=page.source("percentile"))
        w.say(f"At the prices of past months, the gross margin of the same output was lower in {above} of the months of the last ten years. That comparison does not take away the cost of renewable fuel credits.")
    w.say(f"Crude could cost up to {page.figure(w, f'{upper(who)}, crude cost at which the cash margin is gone', 'break_even', freq=_freq(x))} at the refinery gate before that margin is gone.")
    if x.sensitivities:
        s = x.sensitivities[0]
        w.say(f"The price that matters most is {s.name}: when it rises by a dollar, the margin moves by {page.figure(w, f'Change of the margin for a dollar more on {s.name}', 'sensitivities[0].per_dollar', PER_BARREL, x.data_class).signed}.")
    page.quote(w, "proxies.text")
    w.table = AssistantTable(title=f"From product worth to cash margin, {_dated(x)}", source=page.source(), note="Costs are shown as positive numbers that are taken away.", columns=[
        AssistantColumn(id="line", label="Line", kind="text"), AssistantColumn(id="now", label="For each barrel of crude", unit=PER_BARREL), AssistantColumn(id="day", label="Thousand dollars a day")],
        rows=[AssistantRow(id=n.id, cells=[AssistantCell(text=n.name), _cell(n.now, f"lines[id={n.id}].now", x.data_class), _cell(n.now_day, f"lines[id={n.id}].now_day", x.data_class)]) for n in x.lines])
    if x.history:
        w.charts.append(AssistantLineChart(title=f"Gross margin of the same output at past prices, {who}", unit=PER_BARREL, lines=[x.history], source=page.source("history"), note=x.history.note))
    w.limits.append("A margin here is a worked estimate from public prices and a model of yields. It is not what the owner earned.")


def _crudes(w: Writer, page: Page, q: MarginInputs, who: str, plural: bool, line: Any) -> None:
    x, own = page.data, "their" if plural else "its"
    fig = lambda c, f, label: page.figure(w, f"{c.name} at {who}, {label}", f"crudes[id={c.id}].{f}", PER_BARREL, x.data_class, period=x.prices_date, freq=_freq(x))
    ranked = sorted(x.crudes, key=lambda c: -c.worth)
    if not ranked:
        raise CannotAnswer("BARREL cannot compare crudes for that plant.", ["What is the refining margin on the Gulf Coast?"])
    pick = next((c for c in ranked if c.id == q.crude), None)
    c = pick or ranked[0]
    worth = fig(c, "worth", "worth against the usual crude")
    if pick:
        w.lead(f"A barrel of {_crude(c.name)} is worth {'the same as' if is_nil(worth) else f'{worth.size} ' + ('more' if worth.value > 0 else 'less') + ' than'} {own} usual crude to {who}, at {_at_prices(x, 'product')}.")
    else:
        w.lead(f"At the same price for every crude, {_crude(c.name)} is worth most to {who}: {worth.size} {'more' if worth.value >= 0 else 'less'} than {own} usual crude, at {_at_prices(x, 'product')}.")
    priced = [c for c in ranked if c.margin_paid is not None]
    if priced:
        best = max(priced, key=lambda c: c.margin_paid)
        shown = pick if pick and pick.margin_paid is not None else best
        w.say(f"Crudes do not cost the same. At the discounts that importers paid for each gravity, {'the widest gross margin comes from ' + _crude(best.name) + ', at ' + str(fig(best, 'margin_paid', 'gross margin at the price that importers paid')) if shown is best else _crude(shown.name) + ' would leave a gross margin of ' + str(fig(shown, 'margin_paid', 'gross margin at the price that importers paid'))}.")
    page.quote(w, "crudes_note")
    w.table = AssistantTable(title=f"What each crude is worth to {who}", source=page.source(), note="Worth is the most that the plant can pay for a barrel against its usual crude. An empty cell means that EIA has no import price for that gravity.", columns=[
        AssistantColumn(id="crude", label="Crude", kind="text"), AssistantColumn(id="gravity", label="Gravity, degrees API"), AssistantColumn(id="sulfur", label="Sulfur", unit="%"), AssistantColumn(id="worth", label="Worth against the usual crude", unit=PER_BARREL, kind="change"),
        AssistantColumn(id="paid", label="What importers paid against it", unit=PER_BARREL, kind="change"), AssistantColumn(id="margin", label="Gross margin at the price they paid", unit=PER_BARREL)],
        rows=[AssistantRow(id=c.id, cells=[AssistantCell(text=c.name), *(_cell(getattr(c, f), f"crudes[id={c.id}].{f}", DataClass.DERIVED if f in {"gravity", "sulfur"} else x.data_class) for f in ("gravity", "sulfur", "worth", "paid", "margin_paid"))]) for c in ranked])
    w.charts.append(AssistantBarChart(title=f"Worth of each crude to {who}, against {own} usual crude", unit=PER_BARREL, categories=[c.name for c in ranked], horizontal=True, diverging=True, source=page.source("crudes"),
                                      series=[AssistantBars(id="worth", name="Worth", values=[c.worth for c in ranked])]))


def _prices(w: Writer, page: Page, q: MarginInputs, who: str, plural: bool, line: Any) -> None:
    x = page.data
    fig = lambda i, f, label: page.figure(w, f"{upper(who)}, {label} {x.sensitivities[i].name}", f"sensitivities[{i}].{f}", PER_BARREL, x.data_class, period=x.prices_date, freq=_freq(x))
    moved = [i for i, s in enumerate(x.sensitivities) if s.effect is not None]
    if not moved:
        raise CannotAnswer("BARREL cannot say how prices move this margin.", ["What is the refining margin on the Gulf Coast?"])
    top = max(moved, key=lambda i: abs(x.sensitivities[i].effect))
    w.lead(f"{upper(x.sensitivities[top].name)} moves the margin of {who} most: a normal monthly rise of {fig(top, 'usual_move', 'normal move of')} changes it by {fig(top, 'effect', 'effect of a normal move of').signed}.")
    w.say(f"The cash margin now is {line('cash_margin', 'cash margin')}, at {_at_prices(x)}.")
    w.table = AssistantTable(title="How far each price moves the margin", source=page.source(), columns=[AssistantColumn(id="price", label="Price", kind="text"), AssistantColumn(id="per", label="For each dollar more", unit=PER_BARREL, kind="change"),
                             AssistantColumn(id="usual", label="Normal move in a month", unit=PER_BARREL), AssistantColumn(id="effect", label="Effect of that move", unit=PER_BARREL, kind="change")],
                             rows=[AssistantRow(id=s.id, cells=[AssistantCell(text=s.name), *(_cell(getattr(s, f), f"sensitivities[{i}].{f}", x.data_class) for f in ("per_dollar", "usual_move", "effect"))]) for i, s in enumerate(x.sensitivities)])
    w.charts.append(AssistantBarChart(title=f"Effect of a normal monthly move on the margin of {who}", unit=PER_BARREL, categories=[x.sensitivities[i].name for i in moved], horizontal=True, diverging=True, source=page.source("sensitivities"),
                                      series=[AssistantBars(id="effect", name="Effect on the margin", values=[x.sensitivities[i].effect for i in moved])]))


def _kinds(repo: Repo, q: MarginInputs) -> Findings:
    """Simple, cracking and coking plants side by side, on the same crude and prices."""
    w, page = Writer(repo), read(repo, MODEL, SIDE_BY_SIDE, body={"region": q.region})
    x = page.data
    page.quote(w, "headline", lead=True)
    rows = {r.id: r for r in x.margin}
    for i, p in enumerate(x.plants):
        low, high = (page.figure(w, f"{p.name}, cash margin, {end} end", f"margin[id=cash_{end}].values[{i}]", PER_BARREL, x.data_class, period=x.prices_date, freq=_freq(x)) for end in ("low", "high"))
        cash = page.figure(w, f"{p.name}, cash margin", f"margin[id=cash_margin].values[{i}]", PER_BARREL, x.data_class, period=x.prices_date, freq=_freq(x))
        w.say(f"{p.name}: {cash}. With stand-in prices at one end of their range, it could be {low} or {high}.")
    w.say(f"All of them run {_crude(x.crude.name)} at {page.figure(w, 'Utilization of every plant', 'utilization_pct', '%', DataClass.ESTIMATED, digits=1)} of capacity, with prices {at_place(q.region) if q.region != 'US' else 'of the United States'}.")
    order = [r for r in x.margin if r.id in {"product_worth", "crude", "transport", "feeds", "gross_margin", "variable_cost", "fixed_cost", "cash_margin"}]
    w.table = AssistantTable(title=f"Margin by kind of refinery, {_dated(x)}", source=page.source(), note="For each barrel of crude. Costs are positive numbers that are taken away.", columns=[
        AssistantColumn(id="line", label="Line", kind="text"), *(AssistantColumn(id=p.id, label=p.name, unit=PER_BARREL) for p in x.plants)],
        rows=[AssistantRow(id=r.id, cells=[AssistantCell(text=r.name), *(_cell(v, f"margin[id={r.id}].values[{i}]", x.data_class) for i, v in enumerate(r.values))]) for r in order])
    w.charts.append(AssistantBarChart(title="Cash margin by kind of refinery", unit=PER_BARREL, categories=[p.name for p in x.plants], source=page.source("margin"), series=[AssistantBars(id="cash", name="Cash margin", values=rows["cash_margin"].values)]))
    makes = [r for r in x.yields if r.id in FUELS]
    w.charts.append(AssistantBarChart(title="What each kind makes from its crude", unit="%", categories=[p.name for p in x.plants], source=page.source("yields"), series=[AssistantBars(id=r.id, name=r.name, values=r.values) for r in makes]))
    w.limits += [*x.notes[:2], *x.left_out[:2]]
    w.link("Refineries", "refineries", region=q.region)
    w.refer("EIA Refinery Capacity Report", url="https://www.eia.gov/petroleum/refinerycapacity/")
    w.suggestions += ["What is the refining margin on the Gulf Coast?", "What does a coking refinery make?", "What is the 3-2-1 crack?"]
    return w.done()


# ---------------------------------------------------------------------------
# The tools
# ---------------------------------------------------------------------------
def _ready(router: str, path: str, method: str = "GET"):
    return lambda: None if offered(router, path, method) else "The refining part of BARREL is not available."


def _stamp() -> str:
    """The answers change with the day, because a status report expires, and with the files behind the model and the events."""
    from ..analytics import events
    from ..config import get_settings

    files = [get_settings().reference_dir / "refining_process.json", *(get_settings().models_dir / "refining").glob("*")]
    return f"{date.today()} {events.stamp()} {[p.stat().st_mtime_ns for p in files if p.exists()]}"


NEEDS = ("barrel.refining.directory", "barrel.refining.process")
TOOLS = (
    Tool("refinery", "Describe one refinery", "One refinery: its units, its owner, its public status, what BARREL estimates it makes, and what stands nearby.", "query", RefineryInputs, fill_refinery, refinery, needs=NEEDS, ready=_ready(DIRECTORY, ONE), stamp=_stamp,
         examples=("How big is the Baytown refinery?", "Who owns the Whiting refinery?", "Is the Baytown refinery running?")),
    Tool("refinery_run", "Run the refinery model", "What a refinery, a kind of refinery or a region makes from its crude, and what changes with another crude, rate or a unit that is out.", "scenario", RunInputs, fill_run, model_run, needs=NEEDS,
         ready=_ready(MODEL, RUN, "POST"), stamp=_stamp, examples=("What does the Baytown refinery make from heavy Canadian crude?", "What does a coking refinery make?")),
    Tool("refinery_margin", "Work out a refining margin", "What a barrel of crude earns at a refinery, in a region or by kind of plant, which crude is worth most, and which price matters most.", "query", MarginInputs, fill_margin, margin, needs=NEEDS,
         ready=_ready(MODEL, MONEY, "POST"), stamp=_stamp, examples=("What is the refining margin on the Gulf Coast?", "Which crude pays best at the Baytown refinery?", "Compare the margin of a coking refinery with a simple refinery.")),
)
__all__ = ["TOOLS", "pick_refinery"]
