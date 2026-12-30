"""The months ahead: the balance that BARREL forecasts, with EIA's own outlook beside it.

The numbers belong to ``forecasting.forward``. This tool picks the line and the month that the question
is about, and reads everything else from the endpoint behind the forecasts screen.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal

import pandas as pd

from ..api.schemas import Line
from ..core.taxonomy import DataClass
from ..store.repo import Repo
from . import links
from .answer import (AssistantBand, AssistantCell, AssistantColumn, AssistantLineChart, AssistantRow, AssistantTable, CannotAnswer, Findings, Shown, Writer, day, market_text, place_text, upper)
from .endpoints import Page, offered, read
from .phrases import is_nil, rule_text
from .reader import coming
from .tool import MAIN_REGIONS, CoreProduct, Draft, Inputs, MainRegion, Tool

ROUTER, PATH = "forecasts", "/forecast/forward-balance"
MonthlyLine = Literal["stocks", "demand", "production", "imports", "exports", "net_receipts", "runs"]
#: The measure in the question, and the input that covers it.
LINE_OF = {"stocks": "stocks", "stock_change": "stocks", "demand": "demand", "production": "production", "field_production": "production", "imports": "imports", "exports": "exports", "net_receipts": "net_receipts",
           "receipts": "net_receipts", "runs": "runs"}
#: Rows of the balance. Crude has rows of its own: its stocks leave out the strategic reserve, and refineries are its demand.
ROWS = {"stocks": "stocks_end", "demand": "product_supplied", "production": "refinery_production", "imports": "imports", "exports": "exports", "net_receipts": "net_receipts", "runs": "refinery_inputs"}
CRUDE_ROWS = {**ROWS, "stocks": "stocks_commercial", "demand": "refinery_inputs", "production": "field_production"}
NOUNS = {"stocks_end": "stocks", "stocks_commercial": "commercial stocks", "product_supplied": "demand", "imports": "imports", "exports": "exports", "net_receipts": "net receipts from other regions",
         "refinery_inputs": "runs", "field_production": "field production", "refinery_production": "output from refineries and blenders"}
STOCKS = {"stocks_end", "stocks_commercial"}
AHEAD = {0: "for the current month", 1: "one month ahead", 2: "two months ahead", 3: "three months ahead", 4: "four months ahead", 5: "five months ahead", 6: "six months ahead"}


class ForwardInputs(Inputs):
    product: CoreProduct
    region: MainRegion
    measure: MonthlyLine = "stocks"
    month: date | None = None                           # the last day of the month. None: as far ahead as the forecast goes
    asked: Literal["down", "up"] | None = None          # "will stocks fall in March?"
    eia: bool = False                                   # the question is about EIA's own outlook
    record: bool = False                                # "will stocks run out", "will they hit a record low": sets the lowest level on record beside the forecast
    turn_at: Literal["lowest", "highest"] | None = None # "when will stocks bottom": the month with the lowest, or the highest, stocks ahead


def month_end(d: date) -> date:
    return (pd.Timestamp(d) + pd.offsets.MonthEnd(0)).date()


def fill_forward(d: Draft) -> None:
    r, latest = d.r, d.repo.latest_period("W").date()
    said = next((LINE_OF[m] for m in r.measures if m in LINE_OF), None)
    if r.measures and not said:
        raise CannotAnswer("The monthly forecast covers stocks, demand, production, imports, exports, receipts and crude runs only.", ["Where will East Coast distillate stocks be at the end of March?"])
    d.put("measure", said or "stocks", "question" if said else "default")
    if not said and not r.has("balance"):
        d.assume("The question did not name a figure, so this uses stocks.", "measure")
    if said == "runs" or "field_production" in r.measures:
        d.put("product", "CRUDE")
    else:
        d.product(what="The monthly forecast")
    d.region(MAIN_REGIONS, default="US" if r.has("steo") else None, what="The monthly forecast")
    if r.has("turning"):
        d.put("turn_at", "highest" if r.has("turning_up") or r.standing == "high" else "lowest")
    elif r.direction:
        d.put("asked", r.direction)
    if r.has("steo"):
        d.put("eia", True)
    if d.values["measure"] == "stocks" and (r.has("run_out") or r.has("ever") and r.standing != "high"):
        d.put("record", True)
    _month(d, latest)


def _month(d: Draft, latest: date) -> None:
    r = d.r
    offers = [month_end((pd.Timestamp(latest) + pd.DateOffset(months=n)).date()) for n in range(1, 7)]
    if chosen := d.chosen("month", [x.isoformat() for x in offers]):
        d.put("month", date.fromisoformat(chosen), "choice")
    elif r.period:
        p = coming(r.period, latest)
        d.put("month", month_end(p.end))
        if p.kind != "month" and month_end(p.end) <= offers[-1]:        # a later month gets a note of its own, because the forecast ends before it
            d.assume(f"This shows the last month of the period you named: {p.end:%B %Y}.")
    elif r.ahead_weeks:
        d.put("month", month_end(latest + timedelta(weeks=r.ahead_weeks)))
    else:
        d.assume("The question did not name a month, so this looks as far ahead as the forecast goes.", "month")
        d.ask("month", "Another month?", [(x.isoformat(), f"{x:%B %Y}") for x in offers[:-1]], required=False)


def forward(repo: Repo, q: ForwardInputs) -> Findings:
    page = read(repo, ROUTER, PATH, product=q.product, region=q.region)
    market = market_text(q.product, q.region)
    if not page.get("available"):
        raise CannotAnswer(page.get("reason"), [f"Where will {market} stocks be in four weeks?", f"What are {market} stocks?"])
    w, a, id = Writer(repo), page.data, (CRUDE_ROWS if q.product == "CRUDE" else ROWS)[q.measure]
    row = next((x for x in a.rows if x.id == id), None)
    if row is None:
        raise CannotAnswer(f"The monthly forecast has no such line for {market}.", [f"What will {market} stocks be at the end of {pd.Timestamp(a.months[-1].month):%B}?"])
    noun = NOUNS.get(id) or row.label[0].lower() + row.label[1:]
    ahead = [i for i, m in enumerate(a.months) if m.kind == "forecast" and row.cells[i].value is not None and (q.month is None or m.month <= q.month.isoformat())] if q.turn_at else []
    k = (min if q.turn_at == "lowest" else max)(ahead, key=lambda i: row.cells[i].value) if ahead else _which(w, a, q, market)
    _answer(w, page, q, row, k, f"{market} {noun}")
    if ahead:                                                           # "when will stocks bottom"
        value = page.figure(w, f"{upper(market)} {noun}, forecast", f"rows[id={row.id}].cells[{k}].value", row.unit, row.cells[k].data_class, period=a.months[k].month, freq="M")
        last = k == ahead[-1]
        w.lead(f"BARREL expects {market} {noun} to be {q.turn_at} at the end of {pd.Timestamp(a.months[k].month):%B %Y}, at {value}." + (" That is as far ahead as this looks, so the turn can come later." if last else ""))
        w.assumptions.append("This compares the ends of the months ahead. The turn itself can come inside a month.")
    w.table, chart = _table(page, market), _chart(page, row, f"{market} {noun}")
    w.charts.append(chart)
    w.limits += [a.basis, a.limitations[0], a.limitations[2]]
    main = "stocks_commercial" if any(x.id == "stocks_commercial" for x in a.rows) else "stocks_end"            # the line and the month that the screen shows by itself
    w.link("Forecasts, balance", "forecasts", product=q.product, region=q.region, params={links.TAB: "balance", links.LINE: row.id if row.id != main else "", links.MONTH: str(a.months[k].month) if k != len(a.months) - 1 else ""})
    w.suggestions += [f"Where will {market} stocks be in four weeks?", f"How accurate are the forecasts of {market} stocks?", f"Show the {market} balance."]
    return w.done()


def _which(w: Writer, a: Any, q: ForwardInputs, market: str) -> int:
    """The place of the month in the forecast."""
    months = [m.month for m in a.months]
    if q.month is None:
        return len(months) - 1
    wanted = q.month.isoformat()
    if wanted <= a.last_month:
        raise CannotAnswer(f"{q.month:%B %Y} is over, and EIA has published it. This tool looks at the months after {pd.Timestamp(a.last_month):%B %Y}.", [f"What were {market} stocks in {q.month:%B %Y}?"])
    if wanted > months[-1]:
        w.assumptions.append(f"The monthly forecast ends in {pd.Timestamp(months[-1]):%B %Y}, so this uses that month.")
        return len(months) - 1
    return months.index(wanted)


def _answer(w: Writer, page: Page, q: ForwardInputs, row: Any, k: int, name: str) -> None:
    a, unit, stocks = page.data, row.unit, row.id in STOCKS
    this, cell, at = a.months[k], row.cells[k], f"rows[id={row.id}].cells"
    month = f"{pd.Timestamp(this.month):%B %Y}"

    def fig(label: str, field: str, cls: DataClass | None = None, i: int = k) -> Shown:
        return page.figure(w, f"{upper(name)}, {label}", f"{at}[{i}].{field}", unit, cls or row.cells[i].data_class, period=a.months[i].month, freq="M")

    value, over = fig("forecast" if this.kind == "forecast" else "estimate", "value"), this.kind == "estimated"
    spread = f", with an 80% chance of a figure between {fig('low end of the 80% range', 'low80').bare} and {fig('high end of the 80% range', 'high80')}" if cell.low80 is not None else ""
    theirs = fig("EIA outlook", "steo", DataClass.FORECAST) if cell.steo is not None else None
    when, issued = f"at the end of {month}" if stocks else f"in {month}", f"EIA's outlook of {day(a.steo_issued)}" if a.steo_issued else ""
    change = w.work(f"{upper(name)}, change on the month", "difference", [value, fig("the month before", "value", i=k - 1)], unit, "This month minus the month before") if q.asked else None
    if q.eia and theirs:
        w.lead(f"{issued} puts {name} at {theirs} {when}, against {value} in BARREL's own forecast.")
        w.say(f"BARREL {'estimates' if over else 'expects'} {value} {when}{spread}.")
    elif change and not is_nil(change):
        up = change.value > 0
        if (q.asked == "up") == up:
            w.lead(f"BARREL expects {name} to {'rise' if up else 'fall'} {change.size} in {month}, to {value}{spread}.")
        else:
            w.lead(f"BARREL does not expect a {'rise' if q.asked == 'up' else 'fall'} in {month}: it puts {name} at {value}, {change.size} {'higher' if up else 'lower'} than a month earlier.")
            w.say(f"There is an 80% chance of a figure between {fig('low end of the 80% range', 'low80').bare} and {fig('high end of the 80% range', 'high80')}." if spread else "")
    elif over:
        w.lead(f"BARREL estimates {name} {'of' if stocks else 'averaging'} {value} {when}{spread}.")
        w.say("That month is over, but EIA has not published its monthly balance yet. The estimate comes from the weekly reports.")
    elif stocks:
        w.lead(f"BARREL expects {name} to end {month} at {value}{spread}.")
    else:
        w.lead(f"BARREL expects {name} to average {value} {when}{spread}.")
    if q.measure == "production" and q.product == "GASOLINE":
        w.say("That leaves out the ethanol that blenders add.")
    if q.eia and not theirs:
        w.assumptions.append(f"EIA's outlook has no such figure for {place_text(q.region)}, so this is BARREL's own forecast.")
    elif theirs and not q.eia:
        w.say(f"{issued} has {theirs}.")
    if q.record and stocks:
        from .tracks import find

        t = find(w.repo, q.product, q.region, "stocks", "W")
        w.say(f"The lowest level in EIA's weekly record is {t.figure(w, 'value', t.values.idxmin())}, in the week ending {day(t.values.idxmin())}.")
    _context(w, page, row, k, fig, value, name)
    w.evidence = [e for e in w.evidence if e.parts]


def _context(w: Writer, page: Page, row: Any, k: int, fig: Any, value: Shown, name: str) -> None:
    """Against normal, the lowest month ahead, and how such forecasts turned out."""
    a, unit = page.data, row.unit
    if row.cells[k].normal is not None:
        normal = fig("five-year average for the month", "normal", DataClass.DERIVED)
        gap = w.work(f"{upper(name)}, gap to the five-year average", "difference", [value, normal], unit, "The figure minus the five-year average for the month")
        w.say(f"The five-year average for the month is {normal}" + (", the same." if is_nil(gap) else f", so this is {gap.size} {'above' if gap.value > 0 else 'below'} it."))
    ahead = [i for i, m in enumerate(a.months) if m.kind == "forecast" and row.cells[i].value is not None]
    if row.id in STOCKS and len(ahead) > 2:
        low = min(ahead, key=lambda i: row.cells[i].value)
        if low != k:
            w.say(f"Over the months ahead, stocks are lowest at the end of {pd.Timestamp(a.months[low].month):%B %Y}, at {fig('lowest month-end ahead', 'value', i=low)}.")
    lead = a.months[k].lead
    if row.accuracy and lead is not None and lead >= 0:
        x = min(row.accuracy, key=lambda s: abs(s.lead - lead))
        at = f"rows[id={row.id}].accuracy[lead={x.lead}]"
        miss = page.figure(w, f"{upper(name)}, average miss {AHEAD[x.lead]}", f"{at}.average_miss", unit)
        rule = page.figure(w, f"{upper(name)}, average miss of the best simple rule {AHEAD[x.lead]}", f"{at}.rule_miss", unit)
        did = f"did better: it missed by {rule}" if rule.value < miss.value else f"missed by {rule}"
        w.say(f"Since 2022, forecasts made {AHEAD[x.lead]} have missed by {miss} on average. The best simple rule, {rule_text(x.rule)}, {did}.")


def _table(page: Page, market: str) -> AssistantTable:
    """The balance as in the workbook: a line in each row and a month in each column."""
    a = page.data
    first = max((i for i, m in enumerate(a.months) if m.kind == "reported"), default=0)
    shown = range(first, len(a.months))
    columns = [AssistantColumn(id="line", label="Line", kind="text"), AssistantColumn(id="unit", label="Unit", kind="text"), *(AssistantColumn(id=a.months[i].month, label=f"{pd.Timestamp(a.months[i].month):%b %Y}") for i in shown)]
    rows = [AssistantRow(id=x.id, cells=[AssistantCell(text=x.label), AssistantCell(text=x.unit), *(
        AssistantCell(value=x.cells[i].value, data_class=x.cells[i].data_class, ref=x.cells[i].ref, field=None if x.cells[i].ref else f"rows[id={x.id}].cells[{i}].value") for i in shown)]) for x in a.rows]
    return AssistantTable(title=f"{upper(market)}, balance for the months ahead", columns=columns, rows=rows, source=page.source(),
                          note=f"{pd.Timestamp(a.months[first].month):%B %Y} is the latest month that EIA has published. The later months are BARREL's.")


def _chart(page: Page, row: Any, name: str) -> AssistantLineChart:
    """Reported months, the forecast with its 80% range, the five-year average and EIA's outlook."""
    a, title = page.data, f"{upper(name)}, reported and forecast"
    if row.id in STOCKS:
        by = {x.id: x for x in a.stocks}
        band = [AssistantBand(id="range80", name="80% range", dates=by["low80"].dates, low=by["low80"].values, high=by["high80"].values, data_class=by["low80"].data_class)] if {"low80", "high80"} <= set(by) else []
        return AssistantLineChart(title=title, unit=row.unit, lines=[by[x] for x in ("history", "forecast", "normal", "steo") if x in by], bands=band, source=page.source("stocks"))
    done = [i for i, m in enumerate(a.months) if m.kind == "reported"]
    ahead = [*done[-1:], *(i for i, m in enumerate(a.months) if m.kind != "reported")]
    line = lambda id, label, cls, at, field="value": Line(id=id, name=label, unit=row.unit, data_class=cls, dates=[a.months[i].month for i in at], values=[getattr(row.cells[i], field) for i in at])
    lines = [line("history", "Reported", DataClass.REPORTED, done), line("forecast", "BARREL forecast", DataClass.FORECAST, ahead), line("normal", "Five-year average", DataClass.DERIVED, range(len(a.months)), "normal")]
    if any(c.steo is not None for c in row.cells):
        lines.append(line("steo", "EIA outlook", DataClass.FORECAST, ahead, "steo"))
    held = [i for i in ahead if row.cells[i].low80 is not None]
    band = [AssistantBand(id="range80", name="80% range", dates=[a.months[i].month for i in held], low=[row.cells[i].low80 for i in held], high=[row.cells[i].high80 for i in held], data_class=DataClass.FORECAST)] if held else []
    return AssistantLineChart(title=title, unit=row.unit, lines=lines, bands=band, source=page.source(f"rows[id={row.id}]"))


def _stamp() -> str:
    """Changes when a model is trained, so an old forecast is never served from memory."""
    from ..forecasting.registry import Registry

    return str((Registry("forward").stamp(), Registry().stamp()))


TOOLS = (
    Tool("forward_balance", "Forecast the months ahead", "Stocks, demand and the other lines of the balance up to six months ahead, with ranges and EIA's own outlook where it has one.", "balance", ForwardInputs, fill_forward, forward,
         needs=("barrel.forecasting.forward",), ready=lambda: None if offered(ROUTER, PATH) else "The balance for the months ahead is not available.", stamp=_stamp,
         examples=("What will East Coast distillate stocks be at the end of March?", "When will East Coast distillate stocks bottom?", "What does EIA expect for US gasoline demand in May?")),
)
