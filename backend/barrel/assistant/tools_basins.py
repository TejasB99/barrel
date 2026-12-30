"""Crude output by producing area, such as the Permian, from EIA's monthly outlook. The weekly report does not split it that way."""

from __future__ import annotations

from datetime import date

import pandas as pd

from ..core.taxonomy import DataClass
from ..store.repo import Repo
from .answer import AssistantBarChart, AssistantBars, AssistantCell, AssistantColumn, AssistantRow, AssistantTable, CannotAnswer, Findings, Shown, Writer, day, listed, upper, when
from .endpoints import Page, offered, read
from .lexicon import BASIN_TEXT, Basin
from .phrases import is_nil
from .tool import Draft, Inputs, Tool
from .tools_lines import cell

ROUTER, PATH = "map", "/map/basins"


class BasinInputs(Inputs):
    basins: tuple[Basin, ...] = ()                          # none means all of them, the largest first
    at: date | None = None


def fill_basins(d: Draft) -> None:
    if named := d.r.names.get("basin"):
        d.put("basins", tuple(named))
    d.at()
    if d.r.has("forecast") or d.r.ahead_weeks:
        d.caution("BARREL shows EIA's estimate for the last month. It has no forecast of a single area.")
    if d.r.has("why"):
        d.caution("EIA's estimates do not say why an area makes more or less crude.")


def basins(repo: Repo, q: BasinInputs) -> Findings:
    w, page = Writer(repo), read(repo, ROUTER, PATH, at=q.at)
    month = pd.Timestamp(page.get("month"))
    before = read(repo, ROUTER, PATH, at=(month - pd.DateOffset(years=1)).date())
    order = [b.id for b in sorted((b for b in page.get("basins") if b.output is not None), key=lambda b: -b.output)]
    if not order or not set(q.basins) <= set(order):
        raise CannotAnswer(f"EIA gives no crude output for {listed([BASIN_TEXT[b] for b in q.basins]) or 'any producing area'} in {when(month, 'M')}.", ["What is US crude production?"])
    now, then = {b: _output(w, page, b, month) for b in order}, {b: _output(w, before, b, pd.Timestamp(before.get("month"))) for b in order}
    whole = w.work("US crude output, all producing areas", "sum", list(now.values()), "kb/d", "Every producing area added up", cls=DataClass.ESTIMATED)
    share = {b: w.work(f"{upper(BASIN_TEXT[b])}, share of US crude output", "percent_of", [now[b], whole], "%", "Output of the area divided by that of all areas", cls=DataClass.ESTIMATED) for b in order}
    change = {b: w.work(f"{upper(BASIN_TEXT[b])}, crude output against a year earlier", "difference", [now[b], then[b]], "kb/d", "This month minus the same month a year earlier", cls=DataClass.ESTIMATED) for b in order}
    named = list(q.basins) or order[:1]
    first, rest = named[0], named[1:]
    late = f"BARREL has no figure for {when(pd.Timestamp(q.at), 'M')} yet. " if q.at and pd.Timestamp(q.at).to_period("M") > month.to_period("M") else ""
    made = f"produced {now[first]} of crude in {when(month, 'M')}, by EIA's estimate"
    if not q.basins:
        w.lead(f"{late}{upper(BASIN_TEXT[first])} is the largest producing area. It {made}, which is {share[first]} of US output.")
    elif rest:
        w.lead(f"{late}{upper(BASIN_TEXT[first])} {made}, and {listed([f'{BASIN_TEXT[b]} {now[b]}' for b in rest])}.")
    else:
        w.lead(f"{late}{upper(BASIN_TEXT[first])} {made}, which is {share[first]} of US output.")
    for b in named:
        if change[b].value is not None:
            w.say(f"That is {_against(change[b])} a year earlier." if len(named) == 1 else f"For {BASIN_TEXT[b]}, that is {_against(change[b])} a year earlier.")
    if not q.basins:
        w.say(f"Next come {listed([f'{BASIN_TEXT[b]} ({now[b]})' for b in order[1:4]])}.")
    w.table = AssistantTable(title=f"Crude output by producing area, {when(month, 'M')}", source=page.source("basins"), columns=[
        AssistantColumn(id="area", label="Producing area", kind="text"), AssistantColumn(id="output", label="Output", unit="kb/d"), AssistantColumn(id="share", label="Share of US output", unit="%"),
        AssistantColumn(id="yoy", label="On the year", unit="kb/d", kind="change")],
        rows=[AssistantRow(id=b, cells=[AssistantCell(text=upper(BASIN_TEXT[b].removeprefix("the "))), cell(now[b]), cell(share[b]), cell(change[b])]) for b in order])
    w.charts.append(AssistantBarChart(title=f"Crude output, {when(month, 'M')}", unit="kb/d", categories=[upper(BASIN_TEXT[b].removeprefix("the ")) for b in order], horizontal=True, source=page.source("basins"),
                                      series=[AssistantBars(id="output", name="Output", values=[now[b].value for b in order])]))
    w.limits += [x for x in (page.get("note"), f"These are estimates from EIA's Short-Term Energy Outlook of {day(page.get('released'))}. EIA corrects them in later issues. Its weekly report has Alaska and the rest of the country only.") if x]
    w.link("Map", "map", product="CRUDE")
    w.suggestions += ["What is US crude production?", "How much crude does each producing area make?" if q.basins else "How much crude does the Permian produce?", "Why are US crude stocks changing?"]
    return w.done()


def _output(w: Writer, page: Page, basin: str, month: pd.Timestamp) -> Shown:
    return page.figure(w, f"{upper(BASIN_TEXT[basin])}, crude output", f"basins[id={basin}].output", "kb/d", DataClass.ESTIMATED, period=month, freq="M")


def _against(change: Shown) -> str:
    return "the same as" if is_nil(change) else f"{change.size} {'more' if change.value > 0 else 'less'} than"


TOOLS = (
    Tool("basins", "Show crude output by producing area", "How much crude the Permian, the Bakken and the other producing areas made in a month, by EIA's estimate.", "query", BasinInputs, fill_basins, basins,
         needs=("barrel.analytics.map_data",), ready=lambda: None if offered(ROUTER, PATH) else "Crude output by producing area is not available.",
         examples=("How much crude does the Permian produce?",)),
)
