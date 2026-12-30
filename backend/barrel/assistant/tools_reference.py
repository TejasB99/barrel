"""Tools about the data itself: refineries, release dates, where a figure comes from, what a word means, and what to ask."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

import pandas as pd
from pydantic import AfterValidator, Field, model_validator

from ..analytics import lineage
from ..analytics.lineage import balance_ref, series_ref
from ..core.calendar import BASIS
from ..core.taxonomy import CLASS_DESCRIPTIONS, CORE_PRODUCTS, PADDS, PRODUCTS, REGIONS, SUBPADDS, DataClass
from ..store.edition import left_out
from ..store.repo import Repo
from . import lexicon as L
from . import links
from .answer import (AssistantBarChart, AssistantBars, AssistantCell, AssistantColumn, AssistantRow, AssistantSource, AssistantTable, CannotAnswer, Findings, Shown, Writer, day, listed, market_text,
                     place_text, product_text, upper, when, with_unit)
from .endpoints import offered, read
from .phrases import at_place, in_period, notice_of
from .tool import Draft, FreqChoice, Inputs, ProductChoice, RefineryId, RegionChoice, Tool
from .tools_flows import Place, place_name
from .tools_lines import AnyRegion, MeasureChoice, cell, fill_level
from .tools_markets import PriceId, fill_price_id, price_name
from .tracks import MEASURES, find

EIA = "the U.S. Energy Information Administration (EIA)"
GLOSSARY = "https://www.eia.gov/tools/glossary/"


# ---------------------------------------------------------------------------
# Refineries
# ---------------------------------------------------------------------------
#: Process units: the words for one unit and for several. The names are those of the refinery directory.
UNITS: dict[str, tuple[str, str]] = {
    "FCC": ("catalytic cracker", "catalytic crackers"), "HCU": ("hydrocracker", "hydrocrackers"), "COKER": ("coker", "cokers"), "REFORMER": ("reformer", "reformers"), "ALKY": ("alkylation unit", "alkylation units"),
    "VDU": ("vacuum unit", "vacuum units"), "ISOM": ("isomerization unit", "isomerization units"),
}
StateChoice = Literal[tuple(L.STATE_WORDS)]                 # type: ignore[valid-type]


def _known_company(value: str) -> str:
    """A company that owns a refinery in EIA's list, by the name in the directory. Nothing else is accepted."""
    from ..refining import directory
    from ..store.repo import get_repo

    if any(value == s.parent for s in directory.sites(get_repo()).values()):
        return value
    raise ValueError("That is not a company in the refinery list.")


CompanyName = Annotated[str, AfterValidator(_known_company)]


class RefineryListInputs(Inputs):
    region: RegionChoice = "US"
    state: StateChoice | None = None
    company: CompanyName | None = None
    unit: Literal[tuple(UNITS)] | None = None                                   # type: ignore[valid-type]
    count: Annotated[int, Field(ge=1, le=50)] = 10
    ask: Literal["largest", "smallest", "count", "status", "owners", "complexity"] = "largest"
    only: tuple[RefineryId, ...] = ()                                           # these sites and no others, for "is Garyville bigger than Baytown"


def fill_refineries(d: Draft) -> None:
    r = d.r
    if r.has("compare", "rank") and len(r.names.get("refinery", [])) == 2:
        d.put("only", tuple(r.names["refinery"]))
        if r.has("complex"):
            d.put("ask", "complexity")
        d.covers |= set(r.regions)
        return
    if company := next(iter(r.names.get("company", [])), None):
        d.put("company", company)
        d.others += r.names["company"][1:]
    if r.states:
        d.put("state", r.states[0])
        d.put("region", L.padd_of(L.region_of_state(r.states[0])))
    elif (r.has("down_now") or r.names.get("crude_grade") and r.has("rank")) and not r.regions:          # few sites are down at a time, so the whole country is the useful list
        d.put("region", "US", "default")
    elif r.regions or not company:
        d.region(tuple(REGIONS), default="US", what="The refinery list")
    if (r.names.get("port") or r.names.get("town")) and not r.states and d.values.get("region"):
        d.caution(f"BARREL lists refineries by region or state, so this covers {place_text(d.values['region'])} as a whole.", "region")
    unit = next((u for u in r.units if u in UNITS), None)
    if not unit and "heavy" in "".join(r.names.get("crude_grade", [])):
        unit = "COKER"
        d.assume("A refinery needs a coker to run much heavy crude, so this lists the ones that have one.")
    elif {"production", "runs", "utilization"} & set(r.measures):
        d.caution("EIA does not publish what a single refinery makes or how hard it runs, so this ranks them by size.")
    if unit:
        d.put("unit", unit)
    elif small := [u for u in r.units if u not in UNITS and u != "CDU"]:      # the list holds the main units only
        from .tools_refining import UNIT_TEXT

        d.others += [f"the {UNIT_TEXT[u]}" for u in small]
    if r.count:
        d.put("count", min(50, r.count))
    if r.has("down_now") or r.asks_if and not r.units and (r.has("stop", "outage") or r.direction == "down"):
        d.put("ask", "status")
    elif r.has("refiners") and r.has("rank", "which") and not (company or unit):          # "who is the biggest refiner in the US"
        d.put("ask", "owners")
    elif r.has("how_many"):
        d.put("ask", "count")
    elif r.has("small"):
        d.put("ask", "smallest")


def refineries(repo: Repo, q: RefineryListInputs) -> Findings:
    w, page = Writer(repo), read(repo, "refineries", "/refineries")
    where = f"in {L.state_name(q.state)}" if q.state else at_place(q.region)
    states = {q.state} if q.state else set(REGIONS[q.region].states)
    inside = [r for r in page.get("refineries") if (q.state is None and q.region == "US" or r.state in states) and (not q.company or r.parent == q.company) and (not q.only or r.id in q.only)]
    if q.ask == "status":
        return _shut_now(w, page, q, [r for r in inside if r.status in {"partial", "shutdown"}], where)
    if q.ask == "owners":
        return _owners(w, page, q, [r for r in inside if not r.closed and r.capacity_kbd], where)
    one, many = UNITS[q.unit] if q.unit else ("refinery", "refineries")
    found = [r for r in inside if not r.closed and (r.unit_kbd.get(q.unit) if q.unit else r.capacity_kbd)]
    if not found:
        raise CannotAnswer(f"EIA's capacity report lists no {one} {where}{f' that belongs to {q.company}' if q.company else ''}.", ["What is the largest refinery on the Gulf Coast?"])
    if q.only and len(found) < 2:
        raise CannotAnswer("EIA's capacity report has no crude capacity for one of these two sites, so BARREL cannot compare them.", [f"How big is the {found[0].name} refinery?", "What is the largest refinery on the Gulf Coast?"])
    size = (lambda r: r.unit_kbd[q.unit]) if q.unit else (lambda r: r.capacity_kbd)
    found.sort(key=lambda r: size(r) if q.ask == "smallest" else -size(r))
    most = "smallest" if q.ask == "smallest" else "largest"
    field = lambda r: f"refineries[id={r.id}]." + (f"unit_kbd.{q.unit}" if q.unit else "capacity_kbd")
    noun = one if q.unit else "crude capacity"
    title = listed([r.name for r in found]) if q.only else f"{upper(many)} {where}, {most} first"
    figures = [page.figure(w, f"{r.name}, {noun}", field(r), "kb/d", DataClass.REPORTED, period=page.get("capacity_date"), freq="D", digits=1) for r in found]
    count = w.count(f"{upper(many)} {where}", figures, "", f"{upper(many)} in EIA's capacity report")
    total = w.work(f"{upper(noun)} {where}", "sum", figures, "kb/d", f"All {many} {where}, added up", period=page.get("capacity_date"), freq="D")
    top, several = found[0], len(found) > 1
    first = f"{f'The {most}' if several else 'The only'} {one} {where} is {'at ' if q.unit else ''}{top.name}, with {figures[0]}{'' if q.unit else ' of crude capacity'}."
    has = f"{upper(where)}, EIA lists {count} {many if several else one} with {total} of {'capacity' if q.unit else 'crude capacity'}."
    if q.only and several:
        gap = w.work(f"{top.name} minus {found[1].name}", "difference", figures[:2], "kb/d", "The larger one minus the other", period=page.get("capacity_date"), freq="D")
        larger = f"{top.name} is larger: it can run {figures[0]} of crude, against {figures[1]} at {found[1].name}, a difference of {gap}."
        if q.ask == "complexity" and None not in (top.complexity, found[1].complexity):
            index = lambda r: page.figure(w, f"{r.name}, Nelson complexity", f"refineries[id={r.id}].complexity", "", DataClass.ESTIMATED, period=page.get("capacity_date"), freq="D", digits=1)
            more, less = sorted(found[:2], key=lambda r: -r.complexity)
            w.lead(f"{more.name} is the more complex: BARREL works out a Nelson index of {index(more)}, against {index(less)} at {less.name}.")
            w.say(larger)
        else:
            w.lead(larger)
    elif q.company:
        whole = page.figure(w, "Crude capacity of all open US refineries", "total.capacity", freq="D")
        at = "" if q.region == "US" and not q.state else f" {where}"
        share = "" if q.unit else f", which is {w.work(f'{q.company}, share of US crude capacity', 'percent_of', [total, whole], '%', 'This capacity divided by all US capacity', period=page.get('capacity_date'), freq='D')} of all US capacity"
        w.lead(f"{q.company} owns {count} {many if several else one}{at}, with {total} of {'capacity' if q.unit else 'crude capacity'}{share}.")
        w.say(f"The {most} is at {top.name}, with {figures[0]}." if q.unit and several else f"It is at {top.name}." if q.unit else f"The {f'{most} is' if several else 'site is'} {top.name}, with {figures[0]}.")
    else:
        w.lead(has if q.ask == "count" else first)
        w.say(first if q.ask == "count" else has)
    if several and not q.only:
        w.say(f"Next {'come' if len(found) > 2 else 'comes'} {listed([f'{r.name} ({x})' for r, x in zip(found[1:4], figures[1:4])])}.")
    columns = [AssistantColumn(id="name", label="Refinery", kind="text"), AssistantColumn(id="state", label="State", kind="text"), AssistantColumn(id="crude", label="Crude capacity", unit="kb/d")]
    if q.unit:
        columns.append(AssistantColumn(id="unit", label=f"{upper(one)} capacity", unit="kb/d"))
    columns += [AssistantColumn(id="kind", label="Kind", kind="text"), AssistantColumn(id="owner", label="Owner", kind="text")]
    reported, shown = lambda v, f: AssistantCell(value=v, data_class=DataClass.REPORTED, field=f), found[:q.count]
    w.table = AssistantTable(title=title + (f": {q.company}" if q.company else ""), columns=columns, source=page.source(), note=f"The {len(shown)} largest of {len(found)}." if len(shown) < len(found) else None, rows=[AssistantRow(id=r.id, to=links.screen("refineries", as_of=repo.as_of, region=r.padd, refinery=r.id), cells=[
        AssistantCell(text=r.name), AssistantCell(text=r.state), reported(r.capacity_kbd, f"refineries[id={r.id}].capacity_kbd"), *([reported(size(r), field(r))] if q.unit else []), AssistantCell(text=r.kind_name), AssistantCell(text=r.parent)]) for r in shown])
    w.charts.append(AssistantBarChart(title=f"{upper(noun)} {'capacity ' if q.unit else ''}{where}", unit="kb/d", categories=[r.name for r in shown], horizontal=True, source=page.source("refineries"),
                                      series=[AssistantBars(id="capacity", name=upper(noun), values=[size(r) for r in shown])]))
    w.limits += [f"Capacity is from EIA's yearly report and describes {day(page.get('capacity_date'))}. EIA does not publish how hard a single refinery runs.", page.get("note")]
    if q.unit:
        w.limits.append("EIA gives crude capacity as an average over the year, and unit capacity for a day of normal running. The two do not compare exactly.")
    _list_close(w, page, q)
    w.suggestions += [f"What is {REGIONS[q.region].short} refinery utilization?" if q.region in PADDS else "What is Gulf Coast refinery utilization?", f"Who owns the {top.name} refinery?", "Which refineries are down now?"]
    return w.done()


def _owners(w: Writer, page: Any, q: RefineryListInputs, found: list[Any], where: str) -> Findings:
    """The companies with the most crude capacity: their open sites, added up."""
    if not found:
        raise CannotAnswer(f"EIA's capacity report lists no refinery {where}.", ["What is the largest refinery on the Gulf Coast?"])
    dated = dict(period=page.get("capacity_date"), freq="D")
    figures = {r.id: page.figure(w, f"{r.name}, crude capacity", f"refineries[id={r.id}].capacity_kbd", "kb/d", DataClass.REPORTED, digits=1, **dated) for r in found}
    whole = w.work(f"Crude capacity {where}", "sum", list(figures.values()), "kb/d", f"All open refineries {where}, added up", **dated)
    sites: dict[str, list[Any]] = {}
    for r in found:
        sites.setdefault(r.parent, []).append(r)
    ranked = sorted(sites, key=lambda c: -sum(r.capacity_kbd for r in sites[c]))[:q.count]
    own = {c: [figures[r.id] for r in sites[c]] for c in ranked}
    count = {c: w.count(f"{c}, refineries {where}", own[c], "", "Its open refineries in EIA's capacity report") for c in ranked}
    total = {c: w.work(f"{c}, crude capacity {where}", "sum", own[c], "kb/d", f"Its open refineries {where}, added up", **dated) for c in ranked}
    share = {c: w.work(f"{c}, share of the crude capacity {where}", "percent_of", [total[c], whole], "%", "Its capacity divided by the capacity of all open refineries there", **dated) for c in ranked}
    top = ranked[0]
    w.lead(f"{top} is the largest refiner {where}: its {count[top]} {'refinery' if len(sites[top]) == 1 else 'refineries'} can run {total[top]} of crude, {share[top]} of the capacity there.")
    if len(ranked) > 1:
        w.say(f"Next {'come' if len(ranked) > 2 else 'comes'} {listed([f'{c} ({total[c]})' for c in ranked[1:4]])}.")
    cell = lambda x: AssistantCell(value=x.value, data_class=x.figure.data_class, figure=x.figure.id)
    w.table = AssistantTable(title=f"Refiners {where}, largest first", source=page.source(), note="Sites that a joint venture owns count for the venture, not for its partners.", columns=[
        AssistantColumn(id="company", label="Company", kind="text"), AssistantColumn(id="sites", label="Refineries"), AssistantColumn(id="crude", label="Crude capacity", unit="kb/d"), AssistantColumn(id="share", label="Share", unit="%")],
        rows=[AssistantRow(id=c, cells=[AssistantCell(text=c), cell(count[c]), cell(total[c]), cell(share[c])]) for c in ranked])
    w.charts.append(AssistantBarChart(title=f"Crude capacity by company {where}", unit="kb/d", categories=ranked, horizontal=True, series=[AssistantBars(id="capacity", name="Crude capacity", values=[total[c].value for c in ranked])], source=page.source()))
    w.limits.append(f"Capacity is from EIA's yearly report and describes {day(page.get('capacity_date'))}. EIA does not publish how hard a single refinery runs.")
    _list_close(w, page, q)
    w.suggestions += [f"What is the largest refinery {at_place(q.region)}?", "Which refineries are down now?", "Who owns the Whiting refinery?"]
    return w.done()


def _shut_now(w: Writer, page: Any, q: RefineryListInputs, found: list[Any], where: str) -> Findings:
    """The sites that a recent public report calls shut, wholly or in part. Silence about a site is not a status."""
    count = w.count(f"Refineries {where} with a public report of an outage", [page.figure(w, f"{r.name}, crude capacity", f"refineries[id={r.id}].capacity_kbd", "kb/d", DataClass.REPORTED, period=page.get("capacity_date"), freq="D", digits=1) for r in found], "", "Sites that a recent public report calls shut or partly shut")
    if found:
        w.lead(f"BARREL knows of {count} {'refinery' if len(found) == 1 else 'refineries'} {where} that a recent public report calls shut or partly shut: {listed([r.name for r in found])}.")
        for r in found[:4]:
            own = read(w.repo, "refineries", "/refineries/{id}", id=r.id)
            if r.closed:
                w.say(f"{r.name} closed in {pd.Timestamp(r.closed + '-01'):%B %Y}.")
            else:
                w.say(f"{r.name} is {r.status_name.lower()}.")
                own.quote(w, "status.text")
            if s := own.data.status.source:
                w.refer(f"{s.publisher}, {s.title}", url=s.url)
        w.table = AssistantTable(title=f"Refineries {where} with a public report of an outage", source=page.source(), columns=[AssistantColumn(id="name", label="Refinery", kind="text"), AssistantColumn(id="state", label="State", kind="text"),
                                 AssistantColumn(id="status", label="Status", kind="text"), AssistantColumn(id="crude", label="Crude capacity", unit="kb/d"), AssistantColumn(id="owner", label="Owner", kind="text")],
                                 rows=[AssistantRow(id=r.id, to=links.screen("refineries", as_of=w.repo.as_of, region=r.padd, refinery=r.id), cells=[
                                     AssistantCell(text=r.name), AssistantCell(text=r.state), AssistantCell(text=r.status_name), AssistantCell(value=r.capacity_kbd, data_class=DataClass.REPORTED, field=f"refineries[id={r.id}].capacity_kbd"), AssistantCell(text=r.parent)]) for r in found])
    else:
        w.lead(f"No recent public report in BARREL names a refinery {where} that is shut.")
    w.say("EIA does not publish the running status of single refineries, so this list can miss some. BARREL never works out a status from a regional average.")
    w.limits.append(page.get("limitations[0]"))
    _list_close(w, page, q)
    w.suggestions += ["What is Gulf Coast refinery utilization?", "Which refineries closed in 2025?", "What if the Baytown refinery closes for a month?"]
    return w.done()


def _list_close(w: Writer, page: Any, q: RefineryListInputs) -> None:
    w.link("Refineries", "refineries", region=q.region if q.region in PADDS else "US")
    w.refer(page.get("source"), url=page.get("url"))


# ---------------------------------------------------------------------------
# Release dates
# ---------------------------------------------------------------------------
class ReleaseInputs(Inputs):
    ask: Literal["next", "latest"] = "next"
    freq: Literal["W", "M"] = "W"


def fill_releases(d: Draft) -> None:
    if d.r.has("fresh"):
        d.put("ask", "latest")
    if d.r.has("monthly") or "psm" in d.r.terms:
        d.put("freq", "M")


def releases(repo: Repo, q: ReleaseInputs) -> Findings:
    from ..api.routers import core

    w = Writer(repo)
    both = {f: core._release(repo, f) for f in ("W", "M")}
    path = links.api(repo, "/meta")
    r, other = both[q.freq], both["M" if q.freq == "W" else "W"]
    report = {"W": "weekly report", "M": "monthly report"}
    latest = f"The latest {report[q.freq]} in BARREL covers {when(r.period, q.freq)}. EIA released it {_on(r.released_at, r.basis)}."
    if r.overdue:
        coming = f"The {report[q.freq]} for {when(r.next_period, q.freq)} was due {_on(r.next_release_at, r.next_basis)}. Refresh the data to get it."
    else:
        coming = f"The next {report[q.freq]} is due {_on(r.next_release_at, r.next_basis)}. It will cover {when(r.next_period, q.freq)}."
    w.lead(latest if q.ask == "latest" else coming)
    w.say(coming if q.ask == "latest" else latest)
    w.say(f"The latest {report[other.freq]} covers {when(other.period, other.freq)}, and the next one is due {_on(other.next_release_at, other.next_basis)}.")
    if "rule" in {r.next_basis, other.next_basis}:
        w.limits.append(f"A date marked \"{BASIS['rule']}\" follows EIA's normal pattern. EIA has not confirmed it.")
    columns = [AssistantColumn(id=i, label=label, kind=kind) for i, label, kind in (("name", "Report", "text"), ("period", "Latest period", "date"), ("released_at", "Released", "date"), ("next_period", "Next period", "date"),
                                                                                  ("next_release_at", "Due", "date"), ("next_basis", "Basis", "text"))]            # type: ignore[arg-type]
    w.table = AssistantTable(title="Release calendar", columns=columns, source=AssistantSource(path=path), rows=[
        AssistantRow(id=f, cells=[AssistantCell(text=upper(BASIS[x.next_basis]) if c.id == "next_basis" else getattr(x, c.id), field=None if c.id == "next_basis" else f"releases[freq={f}].{c.id}") for c in columns])
        for f, x in both.items()])
    w.refer("EIA Weekly Petroleum Status Report, release schedule", url="https://www.eia.gov/petroleum/supply/weekly/schedule.php")
    w.link("Data", "data")
    w.suggestions += ["Which markets experienced the largest changes this week?", "Where does the East Coast distillate stock figure come from?"]
    return w.done()


def _on(text: str, basis: str) -> str:
    """When a report came out, and no more than is known: "on Wednesday 30 December 2026 at 10:30 a.m. Eastern time"."""
    t = pd.Timestamp(text)
    date_, clock = f"{t:%A} {day(t)}", f"{(t.hour % 12) or 12}:{t.minute:02d} {'a.m.' if t.hour < 12 else 'p.m.'}"
    full = f"on {date_} at {clock} Eastern time"
    return {"hour_assumed": f"on {date_}", "latest": f"on or before {date_}", "news": f"on {date_}, according to news reports", "rule": f"{full}, by its usual schedule"}.get(basis, full)


# ---------------------------------------------------------------------------
# Where a figure comes from
# ---------------------------------------------------------------------------
class SourceInputs(Inputs):
    """A line of data, a movement between two places, or a price."""

    product: ProductChoice | None = None
    region: AnyRegion | None = None
    measure: MeasureChoice | None = None
    origin: Place | None = None
    destination: Place | None = None
    id: PriceId | None = None
    at: date | None = None
    freq: FreqChoice | None = None

    @model_validator(mode="after")
    def _names_a_figure(self) -> SourceInputs:
        if self.id is None and None in (self.product, self.region, self.measure) and None in (self.product, self.origin, self.destination):
            raise ValueError("Name a price, a movement, or a product, a region and a figure.")
        return self


#: What to say when "that number" was not one published figure.
_WORKED_OUT = {
    **dict.fromkeys(("run_scenario", "replacement", "reverse"), "The figures in the answer before are hypothetical. BARREL worked them out from the inputs you gave and from this line, which is where the scenario starts."),
    "forecast": "The figure in the answer before is a forecast. BARREL made it from the past values of this line.",
    "next_report": "The figure in the answer before is an estimate of a report that is not out yet. BARREL made it from the past values of this line and from other published data.",
    "forward_balance": "The figure in the answer before is a forecast for a month. BARREL made it from the past values of this line and of the rest of the balance.",
    "accuracy": "The answer before compares past forecasts of this line with what EIA then published.",
}
#: Answers about BARREL itself. No line of data stands behind them.
_NO_LINE = {"accuracy": "The answer before sums up many forecasts, so no single line of EIA data stands behind it. Its references open the whole record.",
            "data_checks": "The answer before is about the checks on the dataset, not about one figure. Its references open the full list.",
            **dict.fromkeys(("refinery", "refinery_run", "refinery_margin", "refineries"), "The figures in the answer before come from EIA's yearly list of refineries, from EIA's prices and from BARREL's process model. Open a figure or a reference there to see which."),
            **dict.fromkeys(("gasoline_rules", "blend_check"), "The answer before comes from federal and state rules, not from EIA. Its references open the documents."),
            "convert": "The answer before is arithmetic. One barrel is 42 US gallons, by definition."}
#: For an answer that rests on several sources at once.
_MANY = "The answer before rests on more than one source. Open a figure or a reference in it to see where that one comes from."
#: The names that the weekly forecast has for two lines of the balance.
_LINE_NAMES = {"product_supplied": "demand", "refinery_inputs": "runs"}
_ONE_LINE = {"look_up", "history", "corridor", "price", "fair_value", "source"}


def _line_before(repo: Repo, tool: str | None, p: dict[str, Any]) -> dict[str, Any]:
    """The line of data behind the first figure of the answer before."""
    if p.get("id"):
        return {"id": p["id"]}
    if tool == "arbitrage" and p.get("product"):
        from .tools_arbitrage import PRICE

        return {"id": PRICE[(p["product"], p.get("destination", "NYH"))]}
    if tool == "corridor":
        return {k: p[k] for k in ("product", "origin", "destination", "at") if p.get(k)}
    first = lambda one, several: p.get(one) or next(iter(p.get(several, ())), None)
    product, region, measure, freq = first("product", "products"), first("region", "regions"), first("measure", "measures"), p.get("freq")
    if tool in {"dependency", "destinations", "trade"}:
        measure, freq = p.get("direction") or p.get("supply") or "shipments", "M"
        if measure in {"receipts", "shipments"} and product and region and not _published(repo, product, region, measure):
            measure = "net_receipts"                                 # for gasoline, EIA publishes only the net figure
    line = {"product": product, "region": region, "measure": _LINE_NAMES.get(measure, measure) or "stocks", "at": p.get("at"), "freq": freq}
    return {k: v for k, v in line.items() if v is not None} if product and region else {}


def _published(repo: Repo, product: str, region: str, measure: str) -> bool:
    try:
        return find(repo, product, region, measure, "M") is not None
    except CannotAnswer:
        return False


def fill_source(d: Draft) -> None:
    r, tool = d.r, d.context.previous_tool
    if not r.names_a_line and not d.choices and (before := _line_before(d.repo, tool, d.context.previous)):
        for name, value in before.items():
            d.put(name, value, "previous")
        if tool in _WORKED_OUT:
            d.assume(_WORKED_OUT[tool])
        elif tool not in _ONE_LINE:
            d.assume("The answer before uses more than one line of data. This is the source of one of them. Open any other figure there to see its own source.")
        return
    if not r.names_a_line and not d.choices and tool:
        raise CannotAnswer(_NO_LINE.get(tool, _MANY), ["Where does the East Coast distillate stock figure come from?", "How fresh is the data?"])
    if r.about_prices and "retail" not in r.measures:
        fill_price_id(d)
        return
    fill_level(d)
    d.values.pop("reason", None)
    d.origins.pop("reason", None)


_NATIVE = {"kb": "thousand barrels", "kb/d": "kb/d", "%": "%", "$/gal": "$/gal", "$/bbl": "$/bbl", "days": "days"}


def source(repo: Repo, q: SourceInputs) -> Findings:
    if q.id:
        return _price_source(repo, q.id)
    if q.origin and q.destination:
        return _movement_source(repo, q)
    w, t = Writer(repo), find(repo, q.product, q.region, q.measure, q.freq)
    at = t.on(q.at)
    value = t.figure(w, "value", at)
    ref = series_ref(t.key, at) if t.key else balance_ref(t.balance, t.row, at)
    _trace(w, f"{upper(t.name)} ({value} {in_period(t, at)})", t.plural, value, ref, at, t.freq)
    notice_of(w, t)
    w.link("Data", "data")
    w.suggestions += [f"What are {market_text(t.product, t.region)} stocks?" if t.product in CORE_PRODUCTS and t.region in REGIONS else "How fresh is the data?", "What does product supplied mean?"]
    return w.done()


def _movement_source(repo: Repo, q: SourceInputs) -> Findings:
    """A movement between two places: one EIA series, or several added up."""
    w, page = Writer(repo), read(repo, "flows", "/flows/corridor", product=q.product, origin=q.origin, destination=q.destination, at=q.at)
    at, keys = pd.Timestamp(page.get("period")), page.get("modes[0].keys")
    name = f"{upper(product_text(q.product))} from {place_name(q.origin)} to {place_name(q.destination)}"
    value = page.figure(w, name, "modes[0].volume", freq="M")
    name = f"{name} ({value} in {when(at, 'M')})"
    if len(keys) == 1:
        _trace(w, name, False, value, series_ref(keys[0], at), at, "M")
    elif keys:
        w.lead(f"{name} is worked out by BARREL from {listed([repo.info(k).source_series_id for k in keys])}, published by {EIA}.")
        w.say("BARREL adds these series up. The table shows each one.")
        w.table = AssistantTable(title="Sources", rows=[
            AssistantRow(id=k, cells=[AssistantCell(text=repo.info(k).source_name), AssistantCell(text=repo.info(k).source_series_id), cell(w.observation(k, at))]) for k in keys],
            columns=[AssistantColumn(id="name", label="EIA series", kind="text"), AssistantColumn(id="series", label="Series id", kind="text"), AssistantColumn(id="value", label="Value in BARREL", unit="kb/d")])
    else:
        raise CannotAnswer(f"EIA publishes no {product_text(q.product)} moving from {place_name(q.origin)} to {place_name(q.destination)}.")
    w.link("Flows", "flows", product=q.product, region=q.destination if q.destination in REGIONS else q.origin, params={links.CORRIDOR: f"{q.origin}>{q.destination}"})
    w.suggestions += ["How fresh is the data?", "What does product supplied mean?"]
    return w.done()


def _price_source(repo: Repo, id: str) -> Findings:
    """A price from its own series, or a spread from the prices it is made of."""
    from ..analytics import pricing as P

    w, name = Writer(repo), price_name(id)
    if repo.edition == "public":
        raise left_out()
    if p := P.PRICES.get(id):
        at = repo.get(p.key).index[-1]
        value = w.observation(p.key, at, name)
        _trace(w, f"The price of {name} ({value} on {day(at)})", False, value, series_ref(p.key, at), at, "D")
        if p.note:
            w.limits.append(p.note)
    else:
        spread = P.SPREADS[id]
        page = read(repo, "prices", "/prices/detail", id=id)
        value = page.figure(w, name, "row.value", page.get("row.unit"), DataClass.DERIVED, period=page.get("row.date"), freq="D")
        legs = [(P.PRICES[leg], weight) for leg, weight in spread.legs]
        w.lead(f"{upper(name)} ({value} on {day(page.get('row.date'))}) is worked out by BARREL from {listed([price_name(leg.id) for leg, _ in legs])}, published by {EIA}.")
        w.say(f"The formula is: {spread.formula}.")
        at = pd.Timestamp(page.get("row.date"))
        prices = [w.observation(leg.key, at, price_name(leg.id)) for leg, _ in legs]
        w.say("On that day, " + listed([f"{price_name(leg.id)} was {x}" for (leg, _), x in zip(legs, prices)]) + ".")
        columns = [AssistantColumn(id="name", label="Price", kind="text"), AssistantColumn(id="series", label="Series id", kind="text"), AssistantColumn(id="value", label="Price that day"), AssistantColumn(id="unit", label="Unit", kind="text"),
                   AssistantColumn(id="weight", label="Barrels in the spread", kind="text")]
        w.table = AssistantTable(title="Prices behind the spread", columns=columns, note="A minus sign means the price is taken away.", rows=[
            AssistantRow(id=leg.id, cells=[AssistantCell(text=upper(price_name(leg.id))), AssistantCell(text=repo.info(leg.key).source_series_id), cell(x), AssistantCell(text=leg.unit), AssistantCell(text=with_unit(weight, "", sign=True))])
            for (leg, weight), x in zip(legs, prices)])
        for leg, _ in legs:
            w.refer(f"EIA, {repo.info(leg.key).source_name}", ref=series_ref(leg.key, at))
        if spread.note:
            w.limits.append(spread.note)
    w.link("Prices", "prices", params={links.PRICE: id})
    w.suggestions += ["What is the 3-2-1 crack?" if not id.startswith("CRACK") else "What is the WTI price?", "How fresh is the data?"]
    return w.done()


def _trace(w: Writer, name: str, plural: bool, value: Shown, ref: str, at: pd.Timestamp, freq: str) -> None:
    """The publisher, the series and the arithmetic behind one figure, from the lineage endpoint."""
    d = lineage.explain(w.repo, ref)
    path = links.api(w.repo, "/lineage", ref=ref)
    terms = d["terms"]
    if len(terms) == 1 and d["class"] == "REPORTED":
        o = terms[0]
        w.lead(f"{name} {'come' if plural else 'comes'} from {EIA if 'Energy Information' in o['publisher'] else o['publisher']}, series {o['source_series_id']}.")
        published = w.figure("As EIA published it", o["published_value"], _NATIVE.get(o["published_unit"], o["published_unit"]), DataClass.REPORTED, period=at, freq=freq,
                             source=AssistantSource(path=path, field="terms[0].published_value"))
        on = _on(o["released_at"], o["release_basis"])
        w.say(f"EIA published it as {published} {on}. {'BARREL shows it as published.' if o['conversion'].startswith('None') else 'BARREL changed the unit: ' + o['conversion'][0].lower() + o['conversion'][1:]}")
        w.say(f"EIA's name for the series is \"{o['name']}\".")
    else:
        w.lead(f"{name} {'are' if plural else 'is'} worked out by BARREL from {listed([x['source_series_id'] for x in terms]) if terms else 'other lines of the balance'}, published by {EIA}.")
        if d["formula"]:
            w.say(f"The formula is: {d['formula']}.")
    if d["note"]:
        w.say(d["note"])
    w.say(f"Its class is {d['class'].lower()}: {d['class_meaning'][0].lower()}{d['class_meaning'][1:]}")
    if terms:
        columns = [AssistantColumn(id="name", label="EIA series", kind="text"), AssistantColumn(id="series", label="Series id", kind="text"), AssistantColumn(id="value", label="Value in BARREL", unit=terms[0]["unit"]),
                   AssistantColumn(id="published", label="As published"), AssistantColumn(id="unit", label="Published unit", kind="text"), AssistantColumn(id="released", label="Released", kind="date")]
        w.table = AssistantTable(title="Sources", columns=columns, source=AssistantSource(path=path), rows=[AssistantRow(id=x["key"], cells=[
            AssistantCell(text=x["name"]), AssistantCell(text=x["source_series_id"]), AssistantCell(value=x["value"], data_class=DataClass.UNAVAILABLE if x["value"] is None else DataClass.REPORTED, field=f"terms[{i}].value"),
            AssistantCell(value=x["published_value"], data_class=None if x["published_value"] is None else DataClass.REPORTED, field=f"terms[{i}].published_value"), AssistantCell(text=x["published_unit"]), AssistantCell(text=x["released_at"][:10])])
            for i, x in enumerate(terms)])
        for x in terms[:6]:
            w.refer(f"EIA, {x['name']}", url=x["url"])


# ---------------------------------------------------------------------------
# What a word means
# ---------------------------------------------------------------------------
#: Written for this application. None of these is a data value.
TERMS: dict[str, tuple[str, str]] = {
    "padd": ("PADD", "A PADD is one of the five regions that EIA uses for oil data: East Coast (1), Midwest (2), Gulf Coast (3), Rocky Mountain (4) and West Coast (5). The letters stand for Petroleum Administration for Defense District."),
    "sub_padd": ("Sub-PADD", "A sub-PADD is a part of the East Coast region: New England (1A), Central Atlantic (1B) or Lower Atlantic (1C). EIA publishes stocks, retail prices and receipts by tanker and barge from the Gulf Coast at that level, but no balance."),
    "kbd": ("kb/d", "kb/d means thousand barrels a day. 100 kb/d for 14 days is 1.4 million barrels."),
    "mmbbl": ("MMbbl", "MMbbl means million barrels. One barrel is 42 US gallons."),
    "percentile": ("Percentile", "A percentile says how much of the past was lower. If stocks are at the 10th percentile, they were lower than now in 10% of the earlier years for the same time of year."),
    "z_score": ("Z-score", "A z-score says how far a figure is from normal, counted in standard deviations. Beyond 2 either way is unusual. The robust version uses the middle of the past, so one extreme year counts for less."),
    "attribution": ("Attribution", "Attribution splits a change in stocks into the lines of the balance: production, imports, demand and the rest. It is arithmetic. It shows which lines moved, not why they moved."),
    "steo": ("Short-Term Energy Outlook", "The Short-Term Energy Outlook (STEO) is EIA's own forecast. It comes out once a month and looks one to two years ahead. BARREL shows its figures beside its own forecast of the monthly balance."),
    "adjustment": ("Supply adjustment", "The supply adjustment is a balancing line from EIA. It covers barrels that EIA knows it does not measure well. Nobody observes it."),
    "residual_line": ("Reconciliation residual", "The residual is what is left when the lines of a balance do not add up to the change in stocks. BARREL shows it. It does not spread it over the other lines."),
    "implied_outflow": ("Implied net outflow", "Net outflow is demand plus exports, minus receipts from other regions. EIA does not publish those lines for one region each week, so BARREL works out their sum from stocks, production and imports."),
    "tightness": ("Tightness score", "The tightness score runs from 0 to 100. 50 is normal for the time of year, and higher is tighter. It combines stocks, days of cover, the change in stocks over four weeks, supply and outflow, and shows the points each part adds. It uses no prices and does not predict them."),
    "regime": ("Regime", "A regime is the state a market is in, such as low stocks with weak outflow. A statistical model finds the states in the weekly data."),
    "analog": ("Similar period", "A similar period is an earlier week that looked most like the current one in stocks, flows and prices. It shows what happened then. It does not say it will happen again."),
    "crack": ("Crack spread", "A crack spread is the price of products minus the price of the crude they are made from. It is a rough measure of a refiner's margin before running costs."),
    "crack_321": ("3-2-1 crack", "The 3-2-1 crack takes three barrels of crude against two of gasoline and one of ULSD, and divides by three. The result is in dollars a barrel of crude."),
    "crack_532": ("5-3-2 crack", "The 5-3-2 crack takes five barrels of crude against three of gasoline and two of ULSD, and divides by five. The result is in dollars a barrel of crude."),
    "regrade": ("Regrade", "The regrade is the price of jet fuel minus the price of ULSD at the same place. When it is above zero, a refiner earns more by making jet fuel."),
    "contango": ("Contango", "Contango means that oil for later delivery costs more than oil now, so it can pay to store it. BARREL has no forward curve, because EIA stopped publishing futures prices in April 2024."),
    "backwardation": ("Backwardation", "Backwardation means that oil now costs more than oil for later delivery. It often goes with low stocks. BARREL has no forward curve, because EIA stopped publishing futures prices in April 2024."),
    "rvp": ("Reid vapor pressure (RVP)", "RVP says how easily gasoline evaporates, in pounds per square inch. Rules allow less in summer, because fuel that evaporates forms smog."),
    "ethanol_blend": ("E10 and E15", "E10 is gasoline with 9 to 10% ethanol by volume. E15 has more than 10% and up to 15%. Many areas allow ethanol blends 1.0 psi more pressure in summer, and some do not."),
    "boutique": ("Boutique fuel", "A boutique fuel is a gasoline grade that only one state or a few counties ask for, such as the summer grades of Detroit and El Paso. It cannot be swapped for the grade next door, so a small outage can leave that market short."),
    "arb": ("Arbitrage", "The arbitrage, or arb, is open when the price gap between two places is larger than the full cost of moving oil between them: freight, losses, financing and quality."),
    "wpsr": ("Weekly Petroleum Status Report", "The Weekly Petroleum Status Report is EIA's weekly report on stocks, production, imports and demand. It usually comes out on Wednesday morning, for the week that ended the Friday before."),
    "psm": ("Petroleum Supply Monthly", "The Petroleum Supply Monthly is EIA's full monthly balance by region. It comes out about two months after the month ends, and it replaces the weekly estimates."),
    "driving_season": ("Driving season", "The driving season is the summer, from the end of May to early September, when Americans drive most. Refiners build gasoline stocks before it."),
    "heating_season": ("Heating season", "The heating season runs from October to March. Homes in the Northeast then burn heating oil, so distillate stocks usually build in autumn and fall in winter."),
    "hurricane_season": ("Hurricane season", "The Atlantic hurricane season runs from June to November, and most storms that hit the Gulf Coast come from August to October. They can stop refineries, ports, pipelines and offshore wells."),
    "turnaround": ("Turnaround", "A turnaround is planned maintenance for which a refinery stops some or all of its units. Most of them take place in spring and autumn, when demand is lower."),
    "jones_act": ("Jones Act", "The Jones Act is a US law on ships that carry cargo from one US port to another. They must be built in the US, owned by Americans and crewed by them. Few tankers qualify, so moving products from the Gulf Coast to the East Coast by sea is dear."),
    "demurrage": ("Demurrage", "Demurrage is what a charterer pays the owner of a ship for every day of delay beyond the time agreed for loading and unloading."),
    "line_space": ("Line space", "Line space is the right to ship on a pipeline in one cycle. When a line is full, traders buy and sell that right. BARREL has no price for it, because no free public source does."),
    "medium_range": ("Medium-range tanker", "A medium-range tanker (MR) is the usual ship for gasoline, diesel and jet fuel. It carries about 300 thousand barrels."),
    "complexity": ("Nelson complexity index", "The Nelson complexity index says how much equipment a refinery has beyond its crude unit. A plant that only splits crude scores one. A high score means that it can make light products from heavy crude."),
    "cushing": ("Cushing", "Cushing, Oklahoma, is the pipeline and storage hub where WTI crude is priced and delivered. EIA publishes its crude stocks every week."),
    "nyh": ("New York Harbor", "New York Harbor is the hub for products on the East Coast. Barrels arrive there by pipeline from the Gulf Coast and by tanker, and EIA publishes its spot prices for gasoline, ULSD and heating oil."),
    "marginal_barrel": ("Marginal barrel", "The marginal barrel is the last and dearest one that a market needs. Its landed cost sets how high the price must be for supply to keep coming."),
    "landed_cost": ("Landed cost", "The landed cost is the price of a barrel at its origin plus everything it takes to bring it to one place: transport, terminals, losses, financing, quality, duty and fees."),
    "shadow_price": ("Shadow price", "A shadow price comes from a model of the cheapest way to supply every region. It says how much the total cost would fall with one more barrel in a region. It is not a market price."),
    "stock_change": ("Stock change", "The stock change is closing stocks minus opening stocks. A rise is a build and a fall is a draw. BARREL shows it per day in a balance."),
    "data_class": ("Data class", "Every figure in BARREL has a class that says how far to trust it: " + "; ".join(f"{k.lower()} ({v[0].lower()}{v[1:].rstrip('.')})" for k, v in CLASS_DESCRIPTIONS.items()) + "."),
    "five_year": ("Five-year average", "The five-year average is the mean of the same week, or the same month, in each of the five years before. BARREL uses it as the normal level for the time of year."),
    "deviation": ("Seasonal deviation", "The seasonal deviation is the gap between a figure and its five-year average for the same week or month."),
}
MEASURE_TEXT = {
    "stocks": "Stocks are the barrels in storage at refineries, at terminals and in pipelines when a week or a month ends. Tanks at filling stations and at users are left out.",
    "production": "Production is what refineries and blenders make, minus the same product when they use it as an input. It can be below zero where more is used than made.",
    "field_production": "Field production is the crude oil and condensate that comes out of wells.",
    "demand": "Implied demand, which EIA calls product supplied, is what is left after supply, exports and stock changes. Nobody measures demand directly, so this figure stands in for it.",
    "imports": "Imports are barrels that arrive from outside the 50 states and the District of Columbia.",
    "exports": "Exports are barrels that leave the 50 states and the District of Columbia.",
    "net_receipts": "Net receipts are the barrels a region gets from other US regions, minus the barrels it sends to them. They add up to zero across the five regions.",
    "receipts": "Gross receipts are all the barrels a region gets from other US regions.",
    "shipments": "Gross shipments are all the barrels a region sends to other US regions.",
    "supply": "Total supply is production, imports, net receipts and the supply adjustment, added up. Draws from stock are left out.",
    "stock_change": "The stock change is closing stocks minus opening stocks. A rise is a build and a fall is a draw.",
    "runs": "Refinery runs are the crude oil that refineries put through their units each day.",
    "utilization": "Refinery utilization is how much oil refineries run, as a percentage of the capacity they could use. It is an average for a region. EIA does not publish it for one refinery.",
    "capacity": "Operable capacity is the crude oil that refineries could distil in a day. It includes idle units that could restart soon.",
    "days_supply": "Days of supply is stocks divided by average daily demand. It says how long stocks would last with no new supply. Days of cover with all outflow, at the top of the screen, also counts exports and shipments to other regions, so it is shorter.",
    "yield": "Refinery yield is the share of a refinery's crude and unfinished oil that comes out as one product. Yields add up to more than 100%, because products take up more room than the crude they come from.",
    "ethanol_blended": "This is the fuel ethanol that refiners and blenders mix into gasoline each day.",
    "spr": "The Strategic Petroleum Reserve is crude oil that the US government keeps in salt caverns on the Gulf Coast for emergencies.",
    "retail": "The retail price is what drivers pay at the pump, with taxes. EIA asks filling stations every Monday.",
}
PRODUCT_MEANING = {
    "ULSD": "ULSD is ultra-low sulfur diesel, the grade that trucks in the US must use. It makes up most of the distillate that EIA counts.",
    "DISTILLATE": "Distillate is diesel fuel and heating oil together, in every sulfur grade. ULSD is a part of it.",
    "JET": "Jet fuel here is kerosene-type jet fuel, the kind that airlines use.",
    "RESID": "Residual fuel oil is the heavy oil left after the lighter products are taken out. Ships and some power plants burn it.",
    "RBOB": "RBOB is the gasoline base for reformulated gasoline, before ethanol is blended in.",
    "CBOB": "CBOB is the gasoline base for conventional gasoline, before ethanol is blended in.",
    "GASOLINE_RFG": "Reformulated gasoline is a cleaner grade that the law requires in some areas.",
    "GASOLINE_CONV": "Conventional gasoline is the grade sold where the law does not require reformulated gasoline.",
    "DIST_LS": "This is distillate with 15 to 500 parts per million of sulfur.",
    "ETHANOL": "Fuel ethanol is alcohol, mostly from corn, that is blended into gasoline.",
    "RENEWABLE_DIESEL": "Renewable diesel is made from fats and vegetable oils, and works in any diesel engine.",
    "BIODIESEL": "Biodiesel is made from fats and vegetable oils, and is blended into diesel in small shares.",
    "TOTAL": "Total petroleum is crude oil and all petroleum products together.",
}
#: What each refinery unit does, in the words of the trade.
UNIT_MEANING = {
    "CDU": "The crude unit splits crude oil into streams by boiling range, from light naphtha to residue. Its size is the crude capacity of a refinery.",
    "VDU": "A vacuum unit splits the heavy bottom of the crude unit once more. It makes the feed of the catalytic cracker and the coker.",
    "COKER": "A coker turns heavy residue into lighter streams and petroleum coke. A refinery that has one can run cheap, heavy crude.",
    "FCC": "A catalytic cracker (FCC) turns gasoil into gasoline, light olefins and some distillate. It is the main gasoline unit of most US refineries.",
    "HCU": "A hydrocracker turns gasoil into diesel, jet fuel and naphtha, with hydrogen. It is the main conversion unit for middle distillates.",
    "REFORMER": "A reformer raises the octane of naphtha for gasoline. It also makes hydrogen for other units.",
    "ALKY": "An alkylation unit turns light olefins from the cracker into alkylate, a gasoline part with high octane and low vapor pressure.",
    "ISOM": "An isomerization unit raises the octane of light naphtha for gasoline.",
    "HDT_DIESEL": "A diesel hydrotreater takes sulfur out of diesel with hydrogen. ULSD may hold at most 15 parts per million.",
    "HDT_KERO": "A kerosene hydrotreater takes sulfur out of kerosene with hydrogen, so that it can be sold as jet fuel.",
    "HDT_NAPHTHA": "A naphtha hydrotreater takes sulfur out of naphtha with hydrogen. Sulfur would spoil the catalyst of the reformer.",
    "HDT_GASOIL": "A gasoil hydrotreater takes sulfur out of the feed of the catalytic cracker with hydrogen. The gasoline from the cracker then holds less sulfur.",
}
WORDS = (*(f"term.{k}" for k in TERMS), *(f"measure.{k}" for k in MEASURE_TEXT), *(f"unit.{k}" for k in UNIT_MEANING), *(f"product.{k}" for k in PRODUCTS), *(f"region.{k}" for k in REGIONS), *(f"state.{k}" for k in L.STATE_WORDS))


class DefineInputs(Inputs):
    word: Literal[WORDS]                                                        # type: ignore[valid-type]
    second: Literal[WORDS] | None = None                                        # type: ignore[valid-type]  # for "the difference between RBOB and CBOB"


def two_words(r: Any) -> tuple[str, str] | None:
    """"The difference between RBOB and CBOB": two words of one kind, and nothing else that would ask for a figure."""
    groups = {"term": [t for t in r.terms if t in TERMS], "unit": r.units, "measure": [m for m in r.measures if m in MEASURE_TEXT], "product": r.products, "region": r.regions}
    named = [(kind, ids) for kind, ids in groups.items() if ids]
    if not r.has("difference") or len(named) != 1 or len(named[0][1]) < 2 or r.about_prices or r.periods or r.countries or r.sizes:
        return None
    kind, ids = named[0]
    return f"{kind}.{ids[0]}", f"{kind}.{ids[1]}"


def fill_define(d: Draft) -> None:
    if pair := two_words(d.r):
        d.put("word", pair[0])
        d.put("second", pair[1])
        return
    word = word_of(d.r)
    if word:
        d.put("word", word)
    else:
        d.ask("word", "Which word?", [(f"term.{k}", TERMS[k][0]) for k in ("padd", "implied_outflow", "tightness", "percentile", "crack", "kbd")] + [("measure.demand", "Product supplied"), ("measure.days_supply", "Days of supply")])


def word_of(r: Any) -> str | None:
    """The word a question asks about: a term of the trade first, then a line of the balance, a place, a product."""
    specific = next((t for t in ("crack_321", "crack_532") if t in r.terms), None) or next((t for t in r.terms if t in TERMS), None)
    if specific:
        return f"term.{specific}"
    if r.units and r.units[0] in UNIT_MEANING and not (r.regions or r.states or r.names.get("refinery") or r.has("rank", "which", "how_many", "whatif", "if", "outage", "stop")):
        return f"unit.{r.units[0]}"
    if r.hubs and r.hubs[0].lower() in TERMS and not (r.products or r.measures or r.regions or r.markets):
        return f"term.{r.hubs[0].lower()}"
    if r.states:
        return f"state.{r.states[0]}"
    if r.measures and r.measures[0] in MEASURE_TEXT:
        return f"measure.{r.measures[0]}"
    if r.has("tight"):
        return "term.tightness"
    if r.has("similar"):
        return "term.analog"
    if r.target == "average" and not (r.products or r.regions):
        return "term.five_year"
    if r.has("deviation", "seasonal"):
        return "term.deviation"
    if r.has("crack"):
        return "term.crack"
    if r.regions:
        return f"region.{r.regions[0]}"
    return f"product.{r.products[0]}" if r.products else None


#: Words with two meanings in this application.
_ALSO = {"product.RESID": "In a balance, the residual is something else: " + TERMS["residual_line"][1].split(". ")[0].removeprefix("The residual is ") + ". The strip at the top of the screen shows it.",
         "term.residual_line": "Residual fuel oil is something else: it is a product."}


def _meaning(word: str) -> str:
    """The text for one word."""
    kind, id = word.split(".", 1)
    if kind == "term":
        text = TERMS[id][1]
    elif kind == "measure":
        text = MEASURE_TEXT[id]
    elif kind == "unit":
        text = UNIT_MEANING[id]
    elif kind == "state":
        region = L.region_of_state(id)
        padd = L.padd_of(region)
        text = f"{L.state_name(id)} is in {place_text(padd)}, which is PADD {padd[1]}."
        if region != padd:
            text += f" Within it, {L.state_name(id)} belongs to {place_text(region)} (PADD {region[1:]})."
    elif kind == "region":
        text = _region_meaning(id)
    else:
        p = PRODUCTS[id]
        text = PRODUCT_MEANING.get(id) or f"{p.name}: {p.note[0].lower() + p.note[1:] if p.note[:4].isalpha() and not p.note[:2].isupper() else p.note}"
    return text


def define(repo: Repo, q: DefineInputs) -> Findings:
    w = Writer(repo)
    kind, id = q.word.split(".", 1)
    first, _, rest = _meaning(q.word).partition(". ")
    w.lead(first if first.endswith(".") else f"{first}.")
    if rest:
        w.say(rest)
    if q.second:
        w.say(_meaning(q.second))
    if q.word in _ALSO:                                                 # the strip above every screen has a residual, and it is no fuel
        w.say(_ALSO[q.word])
    if kind == "measure" and id in {"utilization", "capacity", "runs", "field_production", "spr", "retail"}:
        t = find(repo, "GASOLINE" if id == "retail" else "CRUDE", "US", id)
        w.say(f"The latest US figure is {t.figure(w, 'value', t.last)}, {'on ' + day(t.last) if id == 'retail' else 'for ' + when(t.last, t.freq)}.")
    w.refer("EIA glossary", url=GLOSSARY)
    if kind == "measure":
        w.suggestions += [{"utilization": "What is Gulf Coast refinery utilization?", "capacity": "What is US refinery capacity?", "runs": "What are US refinery runs?", "field_production": "What is US crude production?",
                           "spr": "How much crude is in the SPR?", "retail": "What is the US retail gasoline price?", "yield": "What is the Gulf Coast distillate yield?"}.get(id, f"What {'are' if MEASURES[id].plural else 'is'} East Coast distillate {MEASURES[id].noun}?")]
    elif kind == "product":
        w.suggestions += [f"What are US {product_text(id)} stocks?"]
    elif kind == "region":
        w.suggestions += [f"What are {REGIONS[id].short} gasoline stocks?", f"What is the largest refinery {at_place(id)}?"]
    elif kind == "unit":
        w.suggestions += [*([f"What is the largest {UNITS[id][0]} on the Gulf Coast?"] if id in UNITS else ["What is the largest refinery on the Gulf Coast?"]), "What does a coking refinery make?"]
    elif kind == "state":
        w.suggestions += [f"List the refineries in {L.state_name(id)}.", f"What are {REGIONS[L.region_of_state(id)].short} gasoline stocks?"]
    else:
        w.suggestions += _TERM_NEXT.get(id, ["What can you do?"])
    return w.done()


_TERM_NEXT = {
    "driving_season": ["What usually happens to US gasoline stocks at this time of year?"], "heating_season": ["What usually happens to East Coast distillate stocks at this time of year?"], "hurricane_season": ["What if a hurricane hits the Gulf Coast?", "Show me past hurricanes."],
    "turnaround": ["What is Gulf Coast refinery utilization?"], "jones_act": ["What is the cheapest way to bring ULSD to New York Harbor?"], "demurrage": ["What is the cheapest way to bring ULSD to New York Harbor?"], "line_space": ["Is the ULSD arb from the Gulf Coast to New York Harbor open?"],
    "medium_range": ["What is the cheapest way to bring ULSD to New York Harbor?"], "complexity": ["How big is the Baytown refinery?", "What does a coking refinery make?"], "cushing": ["What are Cushing crude stocks?", "What is the WTI price?"], "nyh": ["What is the New York Harbor ULSD price?"],
    "tightness": ["Which markets are tightest?"], "regime": ["What regime is East Coast distillate in?"], "analog": ["Find historical periods similar to current conditions."], "crack": ["What is the 3-2-1 crack?"],
    "crack_321": ["What is the 3-2-1 crack?"], "crack_532": ["What is the 5-3-2 crack?"], "regrade": ["What is the jet regrade?"], "arb": ["How wide is the New York Harbor ULSD premium over the Gulf Coast?"],
    "wpsr": ["When is the next EIA report?"], "psm": ["When is the next monthly report?"], "deviation": ["Show me the largest seasonal inventory deviations."], "five_year": ["Show me the largest seasonal inventory deviations."], "percentile": ["Show me the largest seasonal inventory deviations."],
    "z_score": ["What looks unusual right now?"], "implied_outflow": ["Why are East Coast distillate inventories declining?"], "attribution": ["Why are East Coast distillate inventories declining?"],
    "rvp": ["What is the RVP limit in Houston in July?", "When does summer gasoline start?"], "ethanol_blend": ["Can I sell E15 in Iowa in July?", "What is the RVP limit in Houston in July?"],
    "boutique": ["How many gasoline grades does the Midwest need?", "Which region needs the most gasoline grades?"],
    "marginal_barrel": ["What is the cheapest way to bring ULSD to New York Harbor?"], "landed_cost": ["What is the cheapest way to bring ULSD to New York Harbor?"], "shadow_price": ["What is one more barrel of distillate worth on the East Coast?"],
    "padd": ["What states are in PADD 1?"], "sub_padd": ["What states are in PADD 1A?"], "contango": ["What is the WTI price?"], "backwardation": ["What is the WTI price?"], "data_class": ["Where does the East Coast distillate stock figure come from?"],
}


def _region_meaning(id: str) -> str:
    if id == "US":
        return "US figures cover the 50 states and the District of Columbia. EIA splits them into five regions: " + listed([f"{REGIONS[p].short} (PADD {p[1]})" for p in PADDS]) + "."
    r = REGIONS[id]
    states = listed([("the " if s == "DC" else "") + L.state_name(s) for s in r.states])
    text = f"PADD {id[1:]} is {place_text(id)}: {states}."
    if id == "P1":
        text += " It has three parts: " + listed([f"{REGIONS[s].short} (PADD {s[1:]})" for s in SUBPADDS]) + "."
    elif id in SUBPADDS:
        text += " It is a part of the East Coast (PADD 1). EIA publishes its stocks, its retail prices and what arrives by tanker and barge from the Gulf Coast, but no balance."
    return text


# ---------------------------------------------------------------------------
# What to ask
# ---------------------------------------------------------------------------
class HelpInputs(Inputs):
    pass


def fill_help(d: Draft) -> None:
    return None


def help_(repo: Repo, q: HelpInputs) -> Findings:
    from .registry import EXAMPLES, tools

    w = Writer(repo)
    w.lead("I answer questions about US petroleum markets from the data in BARREL, and I show where every figure comes from.")
    w.say("Name a product, a place and a figure, such as East Coast distillate stocks. If something is missing, I ask for it.")
    w.say("I do not forecast prices, give trading advice or follow ships. I know the status of a refinery only from public reports.")
    columns = [AssistantColumn(id="what", label="What I can do", kind="text"), AssistantColumn(id="about", label="What you get", kind="text"), AssistantColumn(id="example", label="Example", kind="text")]
    offer = [t for t in tools() if t.id != "help" and t.missing() is None and t.asks()]
    w.table = AssistantTable(title="What you can ask", columns=columns, rows=[AssistantRow(id=t.id, cells=[AssistantCell(text=t.title), AssistantCell(text=t.about), AssistantCell(text=t.asks()[0])]) for t in offer])
    w.suggestions += list(EXAMPLES)
    return w.done()


def _refineries_ready() -> str | None:
    return None if offered("refineries", "/refineries") else "The refinery list is not available."


def _today() -> str:
    """A public status report expires after some weeks, so a kept answer lasts a day at most."""
    from ..analytics import events

    return f"{date.today()} {events.stamp()}"


TOOLS = (
    Tool("refineries", "List refineries", "Refineries by crude capacity or by process unit, for a region, a state or a company, and the ones that a recent public report calls shut.", "query", RefineryListInputs, fill_refineries, refineries,
         needs=("barrel.refining.directory",), ready=_refineries_ready, stamp=_today, examples=("What is the largest refinery on the Gulf Coast?", "How many refineries are in Texas?", "Which refineries does Valero own?", "Which refineries are down now?")),
    Tool("releases", "Show release dates", "The latest reports in BARREL, and when EIA publishes the next ones.", "source", ReleaseInputs, fill_releases, releases, examples=("When is the next EIA report?", "How fresh is the data?")),
    Tool("source", "Show where a figure comes from", "The publisher, the series, the published value and the arithmetic behind one figure.", "source", SourceInputs, fill_source, source,
         examples=("Where does the East Coast distillate stock figure come from?",)),
    Tool("define", "Explain a word", "What a term, a line of a balance, a region or a product means.", "source", DefineInputs, fill_define, define, examples=("What does product supplied mean?", "What states are in PADD 2?")),
    Tool("help", "Say what I can do", "The kinds of question BARREL can answer, with an example of each.", "source", HelpInputs, fill_help, help_, examples=("What can you do?",)),
)
__all__ = ["TOOLS", "word_of"]
