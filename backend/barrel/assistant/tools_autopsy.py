"""What one event did to the market, and the largest moves on record.

The autopsy belongs to ``analytics.autopsy``. It measures each line against the path that the season
explains, and it keeps three things apart: what the data show, what they may mean, and what supports a
cause. This tool quotes it word for word, so an answer never claims more than the autopsy does.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal, Sequence, get_args

import pandas as pd
from pydantic import Field

from ..analytics.anomalies import HISTORY_START
from ..api.schemas import Line
from ..core.taxonomy import CORE_PRODUCTS, REGIONS, DataClass
from ..store.repo import Repo
from . import links
from .answer import (AssistantBand, AssistantCell, AssistantColumn, AssistantLineChart, AssistantRow, AssistantTable, CannotAnswer, Findings, Writer, day, in_place, listed, market_text, place_text, product_text, when,
                     with_unit)
from .endpoints import NotThere, Page, offered, read
from .tool import CoreProduct, Draft, Inputs, Tool
from .tools_events import COLONIAL, ROUTER, EventId, called, one_event
from .tracks import find

AUTOPSY, MOVES = "/autopsy/{event_id}", "/events/moves"
Covered = Literal["GASOLINE", "DISTILLATE", "JET", "CRUDE", "ULSD", "RESID"]
Place = Literal[(*REGIONS, "CUSHING")]                      # type: ignore[valid-type]
Part = Literal["before", "shock", "production", "movements", "stocks", "prices", "comparison", "order", "signals", "recovery"]
#: Events to offer when the question names none.
CASES = ("hurricane-harvey-2017", "texas-freeze-2021-02", "distillate-shortage-2022", "colonial-ransomware-2021", "covid-demand-collapse-2020", "iran-war-hormuz-2026")
STORMS = ("hurricane-harvey-2017", "hurricane-ida-2021", "hurricane-laura-2020", "hurricane-beryl-2024", "hurricane-ike-2008", "hurricane-katrina-2005")
#: The step that answers each kind of question.
_CUES = {"recover": "recovery", "how_long": "recovery", "foresee": "signals", "alert": "signals", "order": "order", "elsewhere": "comparison", "eve": "before"}
#: For each measure, the autopsy's own name for the line and the step that is about it.
_LINES = {"stocks": ("stocks", "stocks"), "stock_change": ("stocks", "stocks"), "days_supply": ("stocks", "stocks"), "production": ("production", "production"), "field_production": ("production", "production"),
          "runs": ("utilization", "production"), "utilization": ("utilization", "production"), "capacity": ("utilization", "production"), "imports": ("imports", "movements"), "exports": ("exports", "movements"),
          "demand": ("demand", None)}
_ROUTES = {"receipts", "net_receipts", "shipments"}
#: These steps look at the whole market, so a measure in the question does not narrow them.
_WHOLE = {"before", "signals", "order", "comparison"}
#: Where else a source may name the cause, when the step itself has none.
_NEAR = {"stocks": ("production", "movements"), "shock": ("production", "movements"), "recovery": ("production", "movements")}
MOST = 200                                                  # the longest list of moves that the endpoint gives
SHOWN = 10


# ---------------------------------------------------------------------------
# One event
# ---------------------------------------------------------------------------
class AutopsyInputs(Inputs):
    event: EventId
    product: Covered | None = None                          # None: the product that shows the event best
    region: Place | None = None                             # None: the region that the event hit first
    part: Part | None = None                                # one of the ten steps. None: the whole story
    measure: Literal["stocks", "production", "utilization", "imports", "exports", "demand"] | None = None           # the line to speak about


def fill_autopsy(d: Draft) -> None:
    r, before = d.r, d.context.previous.get("event")
    if before and not r.names.get("event") and "event" not in d.choices:             # "how long did it take to recover?" after an answer about Harvey
        d.put("event", before, "previous")
    elif not one_event(d, COLONIAL if r.has("colonial") else STORMS if r.shocks else CASES):
        return
    if r.products:                                          # "refinery runs" speaks about crude, but the story of a storm is better told by gasoline
        d.product(get_args(Covered), optional=True, what="An autopsy")
    _place(d, "An autopsy")
    line, part = next((_LINES[m] for m in r.measures if m in _LINES), (None, None))
    if r.about_prices:
        part = "prices"
    elif not part:
        part = "movements" if r.has("flow") or _ROUTES & set(r.measures) else "production" if r.has("refinery") or r.units else None
    if part := next((step for cue, step in _CUES.items() if r.has(cue)), part):
        d.put("part", part)
    if line and part not in _WHOLE | {"prices"}:
        d.put("measure", line)


def _place(d: Draft, what: str) -> None:
    """The region, if the question names one. Cushing has crude stocks of its own."""
    if d.r.hubs == ["CUSHING"] and d.r.product in {None, "CRUDE"}:
        d.put("region", "CUSHING")
        d.put("product", "CRUDE")
    else:
        d.region(tuple(REGIONS), optional=True, what=what)


def autopsy(repo: Repo, q: AutopsyInputs) -> Findings:
    try:
        page = read(repo, ROUTER, AUTOPSY, event_id=q.event, product=q.product, region=q.region)
    except ValueError as e:                                 # "EIA publishes no weekly stocks of jet fuel for New England. Choose from P1, P2."
        if " Choose from " not in str(e):
            raise
        raise CannotAnswer(str(e).split(" Choose from ")[0], ["What was the effect of Hurricane Harvey?"]) from e
    w, a = Writer(repo), page.data
    line = _line(w, a, q) if q.measure else None
    step = next((s for s in a.steps if s.id == q.part), None)
    if line:
        _one_line(w, page, line, q)
    if step:
        at = f"steps[id={step.id}]"
        page.quote(w, f"{at}.finding", lead=not line)
        for i in range(min(2, len(step.meaning))):
            page.quote(w, f"{at}.meaning[{i}]")
        _causes(w, page, step.id, _NEAR.get(step.id, ()))
    else:
        if not line:
            page.quote(w, "headline", lead=True)
            page.quote(w, "steps[id=recovery].finding")
        _causes(w, page, "shock", ("production", "movements", "stocks", "prices"))
    w.table = _table(page, step) if step and step.tables and step.tables[0].rows else _steps(page)
    w.limits += [a.hindsight, a.revised_note, a.limitations[0]]
    if a.also:
        w.limits.append(f"Other documented events of the same weeks: {listed([x.title for x in a.also[:3]])}. The data cannot separate their effects.")
    _chart(w, page, line.id if line else step.lines[0] if step and step.lines else f"stocks.{a.product}.{a.region}")
    w.link("Replay", "replay", product=a.product, region=a.region, params={links.EVENT: a.id, links.TAB: "autopsy"})
    if name := called(a.id, a.title):
        w.suggestions += [text for part, text in (("recovery", f"How long did it take to recover from {name}?"), ("prices", f"What did {name} do to prices?"), ("stocks", f"What was the effect of {name} on stocks?")) if part != q.part]
        w.suggestions.append(f"What happened during {name}?")
    w.suggestions.append("What were the largest stock moves since 2010?")
    return w.done()


def _line(w: Writer, a: Any, q: AutopsyInputs) -> Any:
    """The line closest to what was asked. EIA reports weekly exports and demand for the whole country only."""
    product = "CRUDE" if q.measure == "utilization" else a.product
    found = min((x for x in a.lines if x.measure == q.measure), key=lambda x: (x.product != product, x.region != a.region, x.region != a.area, x.region != "US"), default=None)
    if found is None:
        w.assumptions.append("The autopsy has no weekly line for that measure, so this shows the closest part of it.")
    elif q.region and found.region != q.region:
        w.assumptions.append(f"The autopsy has no such weekly line for {place_text(q.region)}, so this shows {found.label}.")
    return found


def _one_line(w: Writer, page: Page, x: Any, q: AutopsyInputs) -> None:
    """One weekly line against its expected path: when it left, how far it went and when it came back."""
    were, their = ("were", "their") if x.label.endswith("s") else ("was", "its")
    if x.expected is None:
        w.lead(f"BARREL has no expected path for {x.label}, because the earlier record is too short.")
        return
    if x.first is None:
        w.lead(f"{x.label} {were} never far enough from {their} expected path to call it unusual.")
        return
    at, k = f"lines[id={x.id}]", page.get("dates").index(x.worst)
    value = page.figure(w, x.label, f"{at}.values[{k}]", x.unit, x.data_class, period=x.worst, freq="W", digits=1 if x.unit == "%" else None)
    path = page.figure(w, f"{x.label}, expected path", f"{at}.expected[{k}]", x.unit, DataClass.ESTIMATED, period=x.worst, freq="W", digits=1 if x.unit == "%" else None)
    gap = w.work(f"{x.label}, gap to the expected path", "difference", [value, path], "points" if x.unit == "%" else x.unit, "The figure minus its expected path", cls=DataClass.ESTIMATED)
    furthest = f"{x.label} {were} furthest from {their} expected path in {when(x.worst, 'W')}: {value}, which is {gap.size} {'below' if gap.value < 0 else 'above'} it."
    left = f"{x.label} left {their} expected path in {when(x.first, 'W')}"
    if x.back is None:
        back = f"{left} and had not come back by {when(page.get('last_week'), 'W')}."
    else:
        weeks = _weeks_away(w, page, x)
        back = f"{left} and came back in {when(x.back, 'W')}{f', {weeks} later' if weeks else ''}."
    first, second = (back, furthest) if q.part == "recovery" else (furthest, back)
    w.lead(first)
    w.say(second)


def _weeks_away(w: Writer, page: Page, x: Any) -> Any:
    """How many weeks one line stayed away, from the table in the last step. It lists the main lines only."""
    try:
        table = page.get("steps[id=recovery].tables[0]")
        column = next(i for i, c in enumerate(table.columns) if c.unit == "weeks")
        found = page.figure(w, f"{x.label}, weeks until the gap closed", f"steps[id=recovery].tables[0].rows[line={x.id}].cells[{column}].value", "weeks", period=x.back, freq="W")
    except (NotThere, StopIteration):
        return None
    return found if found.value is not None else None


def _causes(w: Writer, page: Page, own: str, near: Sequence[str]) -> None:
    """What supports a cause, in the autopsy's own words: up to two statements, or the sentence that says there is none.

    Statements come from the step itself, then from the steps near it. From those, only a source that names a cause counts.
    """
    said: set[str] = set()
    for id in (own, *near):
        for i, p in enumerate(page.get(f"steps[id={id}].cause")):
            if len(said) < 2 and p.text not in said and (id == own or p.basis == "source"):
                page.quote(w, f"steps[id={id}].cause[{i}].text")
                said.add(p.text)
                if p.source:
                    w.refer(f"{p.source.publisher}, {p.source.title}", url=p.source.url)
    if not said:
        page.quote(w, f"steps[id={own}].no_cause")


def _steps(page: Page) -> AssistantTable:
    """The whole autopsy: one line for each of its ten questions."""
    return AssistantTable(title="The autopsy in ten steps", source=page.source(), columns=[
        AssistantColumn(id="step", label="Step", kind="text"), AssistantColumn(id="question", label="Question", kind="text"), AssistantColumn(id="finding", label="Finding", kind="text")],
        rows=[AssistantRow(id=s.id, cells=[AssistantCell(text=s.title), AssistantCell(text=s.question), AssistantCell(text=s.finding)]) for s in page.get("steps")])


def _table(page: Page, step: Any) -> AssistantTable:
    """The table behind one step. In some columns each row has its own unit, so there the cell names it."""
    t = step.tables[0]
    numbers = [any(r.cells[j].value is not None for r in t.rows) for j in range(len(t.columns))]
    signed = [any((r.cells[j].value or 0) < 0 for r in t.rows) for j in range(len(t.columns))]

    def cell(i: int, j: int) -> AssistantCell:
        row, c = t.rows[i], t.rows[i].cells[j]
        if c.value is None:
            return AssistantCell(text=c.text)
        unit = t.columns[j].unit or ("points" if row.unit == "%" and signed[j] else row.unit)
        return AssistantCell(text=c.text or (None if t.columns[j].unit else with_unit(c.value, unit or "", sign=signed[j])), value=c.value, data_class=c.data_class or DataClass.DERIVED, ref=c.ref,
                             field=f"steps[id={step.id}].tables[0].rows[{i}].cells[{j}].value")

    columns = [AssistantColumn(id=f"c{j}", label=c.label, unit=c.unit, kind="text" if not numbers[j] else "change" if signed[j] else "number") for j, c in enumerate(t.columns)]
    return AssistantTable(title=t.title, source=page.source(), columns=[AssistantColumn(id="name", label="Line", kind="text"), *columns],
                          rows=[AssistantRow(id=r.line or str(i), cells=[AssistantCell(text=r.name), *(cell(i, j) for j in range(len(t.columns)))]) for i, r in enumerate(t.rows)])


def _chart(w: Writer, page: Page, id: str) -> None:
    """One line around the event, with the path that the season explains."""
    a, note = page.data, f"The event began on {day(page.get('start'))}."
    if x := next((x for x in a.lines if x.id == id), None):
        line = lambda key, name, cls, values, series=None: Line(id=key, name=name, unit=x.unit, data_class=cls, dates=a.dates, values=values, key=series)
        lines, bands = [line("actual", x.label, x.data_class, x.values, x.key)], []
        if x.expected is not None:
            lines.append(line("expected", "Expected path", DataClass.ESTIMATED, x.expected))
            bands = [AssistantBand(id="range", name="Range that held 80% of earlier misses", dates=a.dates, low=x.low, high=x.high, data_class=DataClass.ESTIMATED)]
            note += " The expected path uses only data from before it."
        w.charts.append(AssistantLineChart(title=x.label, unit=x.unit, lines=lines, bands=bands, source=page.source(f"lines[id={id}]"), note=note))
    elif x := next((x for x in a.price_lines if x.id == id), None):
        w.charts.append(AssistantLineChart(title=x.name, unit=x.unit, source=page.source(f"price_lines[id={id}]"), note=note,
                                           lines=[Line(id="price", name=x.name, unit=x.unit, data_class=x.data_class, dates=x.days, values=x.values, key=x.key)]))


# ---------------------------------------------------------------------------
# The largest moves on record
# ---------------------------------------------------------------------------
class MoveInputs(Inputs):
    moves_of: Literal["stocks", "prices"] = "stocks"
    product: CoreProduct | None = None
    region: Place | None = None
    direction: Literal["up", "down"] | None = None
    start: date | None = None
    end: date | None = None
    count: Annotated[int, Field(ge=1, le=50)] | None = None


def fill_moves(d: Draft) -> None:
    from .reader import back_to

    r = d.r
    if r.about_prices:
        d.put("moves_of", "prices")
    elif r.measures or r.direction:                         # a build or a draw is always about stocks
        d.put("moves_of", "stocks")
    else:
        d.assume("The question did not say stocks or prices, so this shows stocks.")
    if r.has("weekly"):
        d.assume("BARREL keeps this record for changes over four weeks, not over one week.")
    d.product(tuple(CORE_PRODUCTS), optional=True, what="The record of large moves")
    if d.values["moves_of"] == "stocks":
        _place(d, "The record of large moves")
    elif r.hubs[:1] == ["NYH"]:
        d.put("region", "P1")
    elif r.region != "US":                                  # the prices of fuels belong to three places, and the country is all of them
        d.region(("P1", "P3", "P5"), optional=True, what="The record of large price moves")
    if r.direction:
        d.put("direction", r.direction)
    if r.since or r.periods:
        d.put("start", d.start(d.repo.latest_period("W").date()) or r.periods[0].start)
        if r.periods:
            d.put("end", r.periods[-1].end)
    elif r.back:
        d.put("start", back_to(r.back, d.repo.latest_period("W").date()))
    if d.values["moves_of"] == "stocks" and (first := d.values.get("start")) and first < HISTORY_START.date():
        d.caution(f"BARREL's list of unusual stock moves starts in {HISTORY_START.year}, so it cannot rank earlier ones.")
    if r.count:
        d.put("count", max(1, min(50, r.count)))


def past_moves(repo: Repo, q: MoveInputs) -> Findings:
    w, prices = Writer(repo), q.moves_of == "prices"
    page = read(repo, ROUTER, MOVES, product=q.product, region=q.region, kind="price" if prices else "stocks", limit=MOST)
    fits = lambda m: (q.direction is None or (m.change > 0) == (q.direction == "up")) and (q.start is None or m.week >= q.start.isoformat()) and (q.end is None or m.week <= q.end.isoformat())
    found = [(i, m) for i, m in enumerate(page.get("moves")) if fits(m)]
    listed_from = None if prices else HISTORY_START.date()
    start = max(filter(None, (q.start, listed_from)), default=None)
    span = f" from {day(start)} to {day(q.end)}" if q.end and start else f" since {listed_from.year}" if start and start == listed_from else f" since {day(start)}" if start else " in BARREL's list"
    what = {"up": "rise" if prices else "build", "down": "fall" if prices else "draw", None: "move"}[q.direction]
    one = bool(q.region and q.product) and not prices       # the question names the stocks, so the answer need not
    where = f" in {market_text(q.product, q.region)} stocks" if one else (f" for {product_text(q.product)}" if q.product else "") + (f" {in_place(q.region)}" if q.region else "")
    if not found:
        none, others = f"No {what}{where}{span if start else ''} was large enough to enter BARREL's list of unusual moves.", ["What were the largest stock moves since 2010?", "Which markets experienced the largest changes this week?"]
        if not (one and (largest := _in_barrels(w, repo, q, ""))):
            raise CannotAnswer(none, others)
        w.lead(none + largest)
        w.link("Inventories", "inventories", product=q.product, region=q.region)
        w.suggestions += others
        return w.done()
    i, top = found[0]
    change = page.figure(w, f"{top.name}, change over four weeks", f"moves[{i}].change", top.unit, top.data_class, period=top.week, freq="W")
    usual = page.figure(w, f"{top.name}, usual change over four weeks", f"moves[{i}].usual", top.unit, top.data_class, period=top.week, freq="W")
    size = page.figure(w, f"{top.name}, size against the usual", f"moves[{i}].size", "times" if prices else "%", top.data_class, period=top.week, freq="W", digits=0)
    n, most = max(found, key=lambda x: abs(x[1].change))
    largest = _in_barrels(w, repo, q, top.week) if one else ""              # "the biggest draw" may mean the most barrels
    if not one and most is not top and len({m.unit for _, m in found}) == 1:
        amount = page.figure(w, f"{most.name}, change over four weeks", f"moves[{n}].change", most.unit, most.data_class, period=most.week, freq="W")
        largest = f"Of the unusual {what}s, the largest in {'¢/gal' if most.unit == 'c/gal' else most.unit if prices else 'barrels'} was {amount.signed} in {most.name}, in the four weeks to {day(most.week)}."
    w.lead(f"The most unusual {what}{where}{span} was {'' if one else f'in {top.name}: '}{change.signed} in the four weeks to {day(top.week)}.{largest if one else ''}")
    w.say(f"That is {size} the usual size of a change over four weeks, which is {usual}." if prices else f"The usual change in those weeks is {usual.signed}. The surprise came to {size} of normal stocks.")
    if largest and not one:
        w.say(largest)
    if top.events:
        w.say(f"Documented events of the same weeks: {listed([e.title for e in top.events])}. They may have nothing to do with the move.")
    w.table = _moves_table(page, found[:q.count or SHOWN], prices)
    w.limits += [page.get("note"), "The list covers price differences between places, crude grades and products. It does not cover single prices." if prices else
                 "BARREL ranks these moves by the part that the season does not explain, as a percent of normal stocks. The largest move in barrels can be another one."]
    w.link("Replay", "replay", product=top.product, region=top.region, params={links.EVENT: top.id, links.TAB: "autopsy"})
    if name := next((name for _, m in found[:SHOWN] for e in m.events if (name := called(e.id, e.title))), None):
        w.suggestions.append(f"What was the effect of {name}?")
    w.suggestions += ["What were the largest stock moves since 2010?" if prices else "What were the largest price moves since 2010?", "Which markets experienced the largest changes this week?"]
    return w.done()


def _in_barrels(w: Writer, repo: Repo, q: MoveInputs, week: str) -> str:
    """The largest change over four weeks in barrels, from the weekly figures themselves. The list leaves out a large change that is usual for the season."""
    t = find(repo, q.product, q.region, "stocks", "W")
    first = t.values.index[0].date()
    moves = (t.values - t.values.shift(4, freq="7D")).dropna()
    moves = moves[(moves.index >= pd.Timestamp(q.start or first)) & (moves.index <= pd.Timestamp(q.end or t.last))]
    moves = {"up": moves, "down": -moves, None: moves.abs()}[q.direction]
    if moves.empty or moves.max() <= 0:
        return ""
    at, since = moves.idxmax(), "" if q.start and q.start >= HISTORY_START.date() else f" since {day(q.start) if q.start else first.year}"
    return f" It was also the largest in barrels{since}." if at.date().isoformat() == week else f" The largest in barrels{since} was {t.figure(w, 'change_4', at).signed}, in the four weeks to {day(at)}."


def _moves_table(page: Page, found: list[tuple[int, Any]], prices: bool) -> AssistantTable:
    """The largest surprise first. Prices come in two units, so their cells name the unit."""
    unit = None if prices else "MMbbl"
    amount = lambda i, m, name, sign: AssistantCell(text=with_unit(getattr(m, name), m.unit, sign=sign) if prices else None, value=getattr(m, name), data_class=m.data_class, field=f"moves[{i}].{name}")
    return AssistantTable(title="The most unusual moves over four weeks", source=page.source(), note=page.get("method"), columns=[
        AssistantColumn(id="week", label="Week ending", kind="date"), AssistantColumn(id="name", label="Price difference" if prices else "Stocks", kind="text"), AssistantColumn(id="change", label="Change", unit=unit, kind="change"),
        AssistantColumn(id="usual", label="Usual size" if prices else "Usual change", unit=unit, kind="number" if prices else "change"),
        AssistantColumn(id="size", label="Times the usual size" if prices else "Surprise, share of normal stocks", unit="times" if prices else "%"), AssistantColumn(id="events", label="Documented events of the same weeks", kind="text")],
        rows=[AssistantRow(id=m.id, to=links.screen("replay", as_of=page.repo.as_of, product=m.product, region=m.region, params={links.EVENT: m.id, links.TAB: "autopsy"}), cells=[
            AssistantCell(text=m.week), AssistantCell(text=m.name), amount(i, m, "change", True), amount(i, m, "usual", not prices), AssistantCell(value=m.size, data_class=m.data_class, field=f"moves[{i}].size"),
            AssistantCell(text=listed([e.title for e in m.events]) or None)]) for i, m in found])


TOOLS = (
    Tool("autopsy", "Show what an event did", "What stocks, refineries, trade and prices did around one event, against the path the season explains, and how long it took to pass.", "history", AutopsyInputs, fill_autopsy, autopsy,
         needs=("barrel.analytics.autopsy",), ready=lambda: None if offered(ROUTER, AUTOPSY) else "The autopsy is not available.",
         examples=("What was the effect of Hurricane Harvey?", "How long did it take to recover from the February 2021 freeze?")),
    Tool("past_moves", "List the largest moves on record", "The most unusual four-week moves of stocks or price differences, with the events of the same weeks.", "history", MoveInputs, fill_moves, past_moves,
         needs=("barrel.analytics.moves",), ready=lambda: None if offered(ROUTER, MOVES) else "The list of large moves is not available.",
         examples=("What were the largest stock moves since 2010?",)),
)
