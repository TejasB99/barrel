"""Tools about BARREL's own ground: the morning brief, the sources, what EIA publishes and leaves out, and conversions."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import Field

from ..core.taxonomy import CORE_PRODUCTS, DataClass
from ..core.units import GALLONS_PER_BARREL
from ..store.edition import left_out
from ..store.repo import Repo
from . import links
from .answer import AssistantCell, AssistantColumn, AssistantRow, AssistantTable, AssistantWorking, CannotAnswer, Findings, Writer, listed, market_text, place_text, product_text, upper, when
from .endpoints import Page, offered, read
from .phrases import at_place
from .tool import MAIN_REGIONS, Draft, Inputs, ProductChoice, RegionChoice, Tool

BRIEF, SOURCES, COVERAGE = ("brief", "/brief"), ("data", "/data/sources"), ("data", "/data/coverage")


# ---------------------------------------------------------------------------
# The morning brief
# ---------------------------------------------------------------------------
class BriefInputs(Inputs):
    count: Annotated[int, Field(ge=3, le=20)] = 8


def fill_brief(d: Draft) -> None:
    if d.r.count:
        d.put("count", max(3, min(20, d.r.count)))


def brief(repo: Repo, q: BriefInputs) -> Findings:
    """What the latest weekly report changed, most unusual first, in the words of the brief."""
    w, page = Writer(repo), read(repo, *BRIEF)
    x, shown = page.data, page.data.items[:q.count]
    page.quote(w, "headline", lead=True)
    for i in range(min(4, len(shown))):
        page.quote(w, f"items[{i}].sentence")
    said = {i.sentence for i in shown[:4]}
    if (k := next((k for k, a in enumerate(x.alerts) if a.new and a.sentence not in said), None)) is not None:
        page.quote(w, f"alerts[{k}].sentence")
    if x.events:
        page.quote(w, "events[0].title")                                # the sentence alone does not say where
        page.quote(w, "events[0].sentence")
    due = next((r for r in x.releases if r.freq == "W"), None)
    if due:
        w.say(f"The next weekly report is due: {due.next_text}.")
    w.table = AssistantTable(title=f"What changed in {when(x.week, 'W')}, most unusual first", source=page.source(), note="Each line is ranked against its own changes for the time of year, not by barrels.", columns=[
        AssistantColumn(id="theme", label="Subject", kind="text"), AssistantColumn(id="sentence", label="What changed", kind="text"), AssistantColumn(id="odds", label="How unusual", kind="text")],
        rows=[AssistantRow(id=i.id, to=i.link.href, cells=[AssistantCell(text=i.theme_label), AssistantCell(text=i.sentence), AssistantCell(text=i.unusual.odds)]) for i in shown])
    w.limits += [*(g.reason for g in x.left_out[:1]), *x.limitations[:2]]
    w.link("Overview, morning brief", "overview", params={"view": "brief"})
    w.suggestions += ["Which markets experienced the largest changes this week?", "What looks unusual right now?", "What will the next EIA report show?"]
    return w.done()


# ---------------------------------------------------------------------------
# Where the data come from
# ---------------------------------------------------------------------------
class SourcesInputs(Inputs):
    pass


#: How each kind of source reaches the screen, in the order in which a reader cares.
ROLES = {"dataset": "In the dataset", "live": "Asked for live", "reference": "Reference file", "map": "On the map", "optional": "Optional", "planned": "Planned, not in use"}


def fill_sources(d: Draft) -> None:
    return None


def data_sources(repo: Repo, q: SourcesInputs) -> Findings:
    w, page = Writer(repo), read(repo, *SOURCES)
    every = sorted(page.get("sources"), key=lambda s: list(ROLES).index(s.role) if s.role in ROLES else 9)
    held, planned = ([s for s in every if s.role == role] for role in ("dataset", "planned"))
    n = w.figure("Sources in the register", len(every), "", DataClass.DERIVED, source=page.source("sources"), working=AssistantWorking(rule="count", text="A count of the sources in the register", of=[]), digits=0)
    w.lead(f"BARREL's register holds {n} public sources. The balances, stocks, movements and trade come from the U.S. Energy Information Administration (EIA).")
    w.say(f"These are in the dataset itself: {'; '.join(s.name for s in held)}. The rest feed the map, the live weather layer and the reference files.")
    if planned:
        w.say("The table also lists what is planned and not in use yet.")
    prices = next((s for s in every if "spot" in s.id), None)
    if repo.edition == "public":
        w.say(str(left_out()))
    elif prices:
        w.say(f"Spot prices come through EIA from private publishers: {prices.publisher}")
    if refused := page.get("rejected"):
        w.say(f"BARREL also looked at sources that it does not use, such as {refused[0].name}. The reason: {refused[0].reason[0].lower()}{refused[0].reason[1:]}")
    w.table = AssistantTable(title="Every source, with its use and its terms", source=page.source(), columns=[AssistantColumn(id=i, label=label, kind=kind) for i, label, kind in (                                  # type: ignore[arg-type]
        ("name", "Source", "text"), ("publisher", "Publisher", "text"), ("role", "How BARREL uses it", "text"), ("newest", "Figures reach", "text"), ("got", "Last fetched", "date"), ("licence", "Terms", "text"))],
        rows=[AssistantRow(id=s.id, to=links.screen("data", as_of=repo.as_of, params={"source": s.id}), cells=[
            AssistantCell(text=s.name), AssistantCell(text=s.publisher), AssistantCell(text=ROLES.get(s.role, s.role)), AssistantCell(text=s.newest), AssistantCell(text=s.last_retrieved[:10] if s.last_retrieved else None), AssistantCell(text=s.licence)]) for s in every])
    w.limits.append("The list is today's, also when you look at an earlier date.")
    for s in held[:4]:
        if s.url:
            w.refer(f"{s.publisher}, {s.name}", url=s.url)
    w.link("Data and methods", "data")
    w.suggestions += ["How fresh is the data?", "Did all the data checks pass?", "What data is missing for jet fuel in the Rocky Mountains?"]
    return w.done()


# ---------------------------------------------------------------------------
# What EIA publishes, and what it leaves out
# ---------------------------------------------------------------------------
class CoverageInputs(Inputs):
    product: ProductChoice = "DISTILLATE"
    region: RegionChoice | None = None              # None: every region


#: Lines of a balance as they read in a sentence.
LINES = {"stocks_end": "stocks", "refinery_production": "production", "imports": "imports", "exports": "exports", "product_supplied": "implied demand", "days_supply": "days of supply", "net_receipts": "net receipts from other regions", "adjustments": "the supply adjustment",
         "refinery_inputs": "refinery inputs", "field_production": "field production", "biofuel_production": "biofuel production", "yield_pct": "refinery yields"}
OFTEN = {"W": "week", "M": "month"}


def fill_coverage(d: Draft) -> None:
    r = d.r
    d.product(tuple(dict.fromkeys([*CORE_PRODUCTS, *r.products[:1]])), default="DISTILLATE", what="This list")
    if r.regions or r.hubs or d.choices.get("region"):
        from ..core.taxonomy import REGIONS

        d.region(tuple(REGIONS), what="This list")


def coverage(repo: Repo, q: CoverageInputs) -> Findings:
    """Which lines exist for a market, and the reason for every one that does not."""
    w = Writer(repo)
    pages: dict[str, Page] = {f: read(repo, *COVERAGE, product=q.product, freq=f) for f in OFTEN}
    cells = {f: [(i, c) for i, c in enumerate(p.get("cells")) if c.product == q.product and (q.region is None or c.region == q.region)] for f, p in pages.items()}
    if not any(cells.values()):
        raise CannotAnswer(f"EIA publishes nothing about {product_text(q.product)}{f' {at_place(q.region)}' if q.region else ''} that BARREL holds.", ["What data is missing for jet fuel in the Rocky Mountains?"])
    name = lambda c: LINES.get(c.component, c.component_name.lower())
    market = market_text(q.product, q.region) if q.region else product_text(q.product)
    said: list[str] = []
    if q.region:
        for f, unit in OFTEN.items():
            has, none = [name(c) for _, c in cells[f] if c.status != "none"], [name(c) for _, c in cells[f] if c.status == "none"]
            rest = "" if not none else " and little else" if len(none) > 5 else f", but not {listed(none, 'or')}"
            said.append(f"each {unit} EIA publishes {listed(has)}{rest}" if has else f"each {unit} EIA publishes nothing")
        w.lead(f"For {market}, {said[0]}.")
        w.say(f"{upper(said[1])}.")
    else:
        national = [name(c) for _, c in cells["W"] if c.region == "US" and c.status != "none" and any(o.component == c.component and o.status == "none" and o.region in MAIN_REGIONS for _, o in cells["W"])]
        w.lead(f"Each week, EIA publishes {listed(national)} of {market} for the whole country only." if national else f"Each week, EIA publishes every line of {market} for each region.")
        w.say("The monthly report has every line for each of the five regions, about two months later.")
    told: set[str] = set()                                              # why a line does not exist, once each. The table has the reason for every blank
    for f in OFTEN:
        for i, c in cells[f]:
            if c.status == "none" and c.reason and c.reason not in told and len(told) < 5:
                told.add(c.reason)
                pages[f].quote(w, f"cells[{i}].reason")
    status = {"complete": "Complete", "gaps": "Has gaps", "ended": "Ended", "none": "Not published"}
    rows = []
    for f in OFTEN:
        for i, c in cells[f]:
            if q.region is None and c.region not in MAIN_REGIONS:
                continue
            missing = AssistantCell(value=c.missing, data_class=DataClass.DERIVED, field=f"cells[{i}].missing") if c.status != "none" else AssistantCell()
            rows.append(AssistantRow(id=f"{f}.{c.component}.{c.region}", source=pages[f].source(), cells=[
                AssistantCell(text=upper(name(c))), AssistantCell(text=upper(place_text(c.region).removeprefix("the "))), AssistantCell(text={"W": "Weekly", "M": "Monthly"}[f]), AssistantCell(text=status.get(c.status, c.status)),
                AssistantCell(text=c.start), AssistantCell(text=c.end), missing, AssistantCell(text=c.reason)]))
    w.table = AssistantTable(title=f"What EIA publishes about {market}", note="A blank is a period between the first and the last figure for which EIA has no number. BARREL keeps it blank and never fills in a zero.", columns=[
        AssistantColumn(id=i, label=label, kind=kind) for i, label, kind in (("line", "Line", "text"), ("region", "Region", "text"), ("freq", "Report", "text"), ("status", "Status", "text"), ("start", "First figure", "date"), ("end", "Latest figure", "date"),          # type: ignore[arg-type]
                                                                            ("missing", "Blanks", "number"), ("why", "Why", "text"))], rows=rows[:80])
    w.link("Data and methods, coverage", "data", product=q.product, freq="W", params={links.TAB: "coverage"})
    w.suggestions += [f"What are {market} stocks?" if q.region else f"What are US {market} stocks?", "What sources do you use?", "How fresh is the data?"]
    return w.done()


# ---------------------------------------------------------------------------
# Conversions
# ---------------------------------------------------------------------------
Unit = Literal["kb/d", "MMbbl", "gal", "$/bbl", "$/gal", "c/gal"]
PRICES = ("$/bbl", "$/gal", "c/gal")
#: How many of each price unit make a dollar a barrel.
PER_DOLLAR_A_BARREL = {"$/bbl": 1.0, "$/gal": 1 / GALLONS_PER_BARREL, "c/gal": 100 / GALLONS_PER_BARREL}


class ConvertInputs(Inputs):
    amount: Annotated[float, Field(ge=0, le=1e12)] | None = None        # None: how many gallons a barrel holds
    unit: Unit = "MMbbl"
    days: Annotated[int, Field(ge=1, le=3660)] | None = None            # for a rate


def fill_convert(d: Draft) -> None:
    r = d.r
    if size := next((s for s in r.sizes if s.unit in ("kb/d", "MMbbl", "gal", *PRICES)), None):
        d.put("amount", size.value)
        d.put("unit", size.unit)
        if size.unit == "kb/d":
            if r.days or r.ahead_days:
                d.put("days", r.days or r.ahead_days)
            else:
                d.put("days", 1, "default")
                d.assume("The question gave no length, so this is one day.", "days")


def convert(repo: Repo, q: ConvertInputs) -> Findings:
    """Exact arithmetic. One barrel is 42 US gallons."""
    w = Writer(repo)
    gallons = w.given("US gallons in a barrel", GALLONS_PER_BARREL, "gallons", "One barrel is 42 US gallons, by definition", DataClass.DERIVED, digits=0)
    if q.amount is None:
        w.lead(f"One barrel is {gallons}.")
        w.say("BARREL uses thousand barrels a day (kb/d) for flows and million barrels (MMbbl) for stocks.")
    elif q.unit in PRICES:
        size = w.given("Price in the question", q.amount, q.unit, "The price in your question")
        others = [u for u in PRICES if u != q.unit]
        rate = {u: w.given(f"{u} in one {q.unit}", PER_DOLLAR_A_BARREL[u] / PER_DOLLAR_A_BARREL[q.unit], u, "From 42 US gallons in a barrel and 100 cents in a dollar", DataClass.DERIVED) for u in others}
        found = {u: w.work(f"The same price in {u}", "product", [size, rate[u]], u, "The price times the units in one", cls=DataClass.SCENARIO) for u in others}
        w.lead(f"{size} is {listed([str(x) for x in found.values()], 'or')}.")
        w.say(f"One barrel is {gallons}.")
    elif q.unit == "kb/d":
        rate, days = w.given("Rate in the question", q.amount, "kb/d", "The rate in your question"), w.given("Length in the question", q.days or 1, "days", "The length in your question", digits=0)
        total = w.work("Barrels moved", "volume", [rate, days], "MMbbl", "Thousand barrels a day times days, divided by 1,000", cls=DataClass.SCENARIO)
        million = w.given("Million gallons in a million barrels", GALLONS_PER_BARREL, "million gallons", "One barrel is 42 US gallons, by definition", DataClass.DERIVED, digits=0)
        w.lead(f"{upper(rate.typed)} for {days} is {total}.")
        w.say(f"That is {w.work('The same in gallons', 'product', [total, million], 'million gallons', 'Million barrels times 42', cls=DataClass.SCENARIO)}, because one barrel is {gallons}.")
    elif q.unit == "gal":
        size, part = w.given("Gallons in the question", q.amount, "gallons", "The size in your question", digits=0), w.given("Barrels in a gallon", 1 / GALLONS_PER_BARREL, "barrels", "One barrel is 42 US gallons, by definition", DataClass.DERIVED, digits=6)
        w.lead(f"{size} come to {w.work('The same in barrels', 'product', [size, part], 'barrels', 'Gallons divided by 42', cls=DataClass.SCENARIO)}.")
        w.say(f"One barrel is {gallons}.")
    else:
        size = w.given("Barrels in the question", 1e6 * q.amount, "barrels", "The size in your question", digits=0)
        w.lead(f"{size} come to {w.work('The same in gallons', 'product', [size, gallons], 'gallons', 'Barrels times 42', cls=DataClass.SCENARIO)}.")
        w.say(f"One barrel is {gallons}.")
    w.table = AssistantTable(title="How the conversion works", columns=[AssistantColumn(id="what", label="Figure", kind="text"), AssistantColumn(id="value", label="Value"), AssistantColumn(id="how", label="How", kind="text")], rows=[
        AssistantRow(id=f.id, cells=[AssistantCell(text=f.label), AssistantCell(text=f.text, value=f.value, data_class=f.data_class, figure=f.id), AssistantCell(text=f.working.text if f.working else None)]) for f in w.figures.values()])
    w.refer("EIA glossary, barrel", url="https://www.eia.gov/tools/glossary/index.php?id=B")
    w.link("Data and methods", "data", params={links.TAB: "methods"})
    w.suggestions += ["What does kb/d mean?", "What happens if East Coast receipts fall by 100 kb/d?"]
    return w.done()


# ---------------------------------------------------------------------------
# The tools
# ---------------------------------------------------------------------------
def _ready(router: str, path: str, what: str):
    return lambda: None if offered(router, path) else f"The {what} part of BARREL is not available."


def _brief_stamp() -> str:
    """The brief changes with the day, with the event library and with the files behind its scores."""
    from ..analytics import events
    from ..config import get_settings

    files = (get_settings().models_dir / "signals").glob("*")
    return f"{date.today()} {events.stamp()} {[p.stat().st_mtime_ns for p in files]}"


def _registry_stamp() -> str:
    from ..config import get_settings

    path = get_settings().reference_dir / "dataset_registry.json"
    return f"{date.today()} {path.stat().st_mtime_ns if path.exists() else 0}"


TOOLS = (
    Tool("brief", "Show the morning brief", "What the latest weekly report changed, most unusual first, with new alerts and events.", "query", BriefInputs, fill_brief, brief, needs=("barrel.analytics.brief",), ready=_ready(*BRIEF, "morning brief"), stamp=_brief_stamp,
         examples=("Give me the morning brief.",)),
    Tool("data_sources", "List the data sources", "Every public source that BARREL uses, with its publisher, its use, its age and its terms.", "source", SourcesInputs, fill_sources, data_sources, ready=_ready(*SOURCES, "data"), stamp=_registry_stamp,
         examples=("What sources do you use?",)),
    Tool("coverage", "Show what EIA publishes", "Which figures exist for a product and a region, from when to when, and why the others are missing.", "source", CoverageInputs, fill_coverage, coverage, ready=_ready(*COVERAGE, "data"),
         examples=("What data is missing for jet fuel in the Rocky Mountains?",)),
    Tool("convert", "Convert units", "Barrels, gallons, rates over a number of days, and prices for a barrel or a gallon.", "query", ConvertInputs, fill_convert, convert, examples=("Convert 100 kb/d for 14 days to barrels.",)),
)
__all__ = ["TOOLS"]
